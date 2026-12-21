"""A new database for an application, made from Liberty Next (Administer → Pools → New database).

PostgreSQL — what every database Liberty owns runs on. Through an *admin* pool (an account with ``CREATEROLE`` and
``CREATEDB``, the ``default`` pool of an installation made by ``liberty-admin init-db``), on that pool's server:

* the application's account (``LOGIN``, its password) — an existing one gets the password given;
* the database, owned by that account (it creates its tables in ``public``, as Liberty's applications do);
* optionally a read-only account: it may connect and read every table of the database, those created later included
  (``ALTER DEFAULT PRIVILEGES`` of the owner) — for a reporting tool or a person who must not change anything.

Every name is checked (a plain lower-case identifier) before it reaches a statement: ``CREATE ROLE`` / ``CREATE
DATABASE`` take no bound parameters. A password is written as a quoted literal. Creating drops nothing: what exists
is said and kept. Returns what was done, step by step, and the pool that reaches the new database.

:func:`drop_postgres_database` is the other way (Liberty Next → Operate → Databases → Drop): the database a pool reaches,
dropped from the server's maintenance database, its sessions ended first. The accounts are kept (another database may
use them); the route refuses Liberty's own databases.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

_NAME = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


class ProvisionError(ValueError):
    """What cannot be done, said to the operator as it is."""


def checked_name(value: str, what: str) -> str:
    """*value* when it is a plain PostgreSQL identifier (lower case, digits, ``_``; 63 at most), else refused."""
    name = str(value or "").strip()
    if not _NAME.match(name):
        raise ProvisionError(f"{what} {value!r}: lower-case letters, digits and _ only, starting with a letter (63 at most)")
    return name


def _literal(value: str) -> str:
    """A password as a SQL string literal (its quotes doubled); one with a NUL is refused."""
    if "\x00" in value:
        raise ProvisionError("a password cannot hold a NUL character")
    return "'" + value.replace("'", "''") + "'"


async def _role_exists(conn: Any, role: str) -> bool:
    return (await conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": role})).first() is not None


async def _database_exists(conn: Any, database: str) -> bool:
    return (await conn.execute(text("SELECT 1 FROM pg_database WHERE datname = :d"), {"d": database})).first() is not None


async def create_postgres_database(admin: AsyncEngine, *, database: str, owner: str, password: str,
                                   readonly: str | None = None, readonly_password: str | None = None) -> dict[str, Any]:
    """Create (or complete) the account *owner* and the database *database* it owns, on *admin*'s server — and the
    read-only account *readonly* when given. Returns ``{steps: [...], url: <the new database's URL, no password>}``."""
    if admin.dialect.name != "postgresql":
        raise ProvisionError("a database is created on PostgreSQL only: the admin pool is not PostgreSQL")
    database, owner = checked_name(database, "database"), checked_name(owner, "account")
    if not password:
        raise ProvisionError("the account needs a password")
    if readonly:
        readonly = checked_name(readonly, "read-only account")
        if readonly == owner:
            raise ProvisionError("the read-only account must be another account than the owner")
        if not readonly_password:
            raise ProvisionError("the read-only account needs a password")
    steps: list[str] = []
    auto = admin.execution_options(isolation_level="AUTOCOMMIT")
    async with auto.connect() as conn:
        for role, pw in ((owner, password), *(((readonly, readonly_password),) if readonly else ())):
            if await _role_exists(conn, role):
                await conn.execute(text(f"ALTER ROLE {role} WITH LOGIN PASSWORD {_literal(pw or '')}"))
                steps.append(f"account {role}: existed, password set")
            else:
                await conn.execute(text(f"CREATE ROLE {role} WITH LOGIN PASSWORD {_literal(pw or '')}"))
                steps.append(f"account {role}: created")
        if await _database_exists(conn, database):
            steps.append(f"database {database}: existed, kept as it is")
        else:
            await conn.execute(text(f"CREATE DATABASE {database} OWNER {owner}"))
            steps.append(f"database {database}: created, owned by {owner}")
    # the new pool's URL: the admin's server and driver, the new account and database — never a password (it goes in the
    # pool's own field, encrypted); URL.set() ignores None, so the URL is made anew
    base = admin.url
    url = URL.create(base.drivername, username=owner, host=base.host, port=base.port, database=database, query=base.query)
    if readonly:
        # the grants are given inside the new database: a connection to it, as the admin account
        inside = create_async_engine(admin.url.set(database=database), poolclass=NullPool)
        try:
            async with inside.execution_options(isolation_level="AUTOCOMMIT").connect() as conn:
                await conn.execute(text(f"GRANT CONNECT ON DATABASE {database} TO {readonly}"))
                await conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {readonly}"))
                await conn.execute(text(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {readonly}"))
                await conn.execute(text(f"ALTER DEFAULT PRIVILEGES FOR ROLE {owner} IN SCHEMA public GRANT SELECT ON TABLES TO {readonly}"))
        finally:
            await inside.dispose()
        steps.append(f"account {readonly}: reads every table of {database}, those created later too")
    return {"steps": steps, "url": _url_text(url)}


MAINTENANCE = ("postgres", "template1")      # where a DROP DATABASE is run from: never dropped themselves
_NEVER = frozenset((*MAINTENANCE, "template0"))


async def drop_postgres_database(engine: AsyncEngine, *, database: str) -> dict[str, Any]:
    """Drop *database* on *engine*'s server, as *engine*'s account (its owner, or a superuser): from the maintenance
    database (``postgres``, else ``template1``), the other sessions on it ended — ``WITH (FORCE)`` from PostgreSQL 13,
    ``pg_terminate_backend`` before. Returns ``{steps}``; a database already gone is said, not an error."""
    if engine.dialect.name != "postgresql":
        raise ProvisionError("a database is dropped on PostgreSQL only")
    if not database or database in _NEVER:
        raise ProvisionError(f"{database or 'this database'} is the server's own: it is never dropped")
    quoted = engine.dialect.identifier_preparer.quote(database)
    steps: list[str] = []
    last: Exception | None = None
    for maintenance in MAINTENANCE:
        outside = create_async_engine(engine.url.set(database=maintenance), poolclass=NullPool)
        try:
            async with outside.execution_options(isolation_level="AUTOCOMMIT").connect() as conn:
                if not await _database_exists(conn, database):
                    return {"steps": [f"database {database}: not on the server (already dropped)"]}
                version = int((await conn.execute(text("SHOW server_version_num"))).scalar() or 0)
                if version >= 130000:
                    await conn.execute(text(f"DROP DATABASE {quoted} WITH (FORCE)"))
                else:
                    ended = (await conn.execute(text(
                        "SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity WHERE datname = :d AND pid <> pg_backend_pid()"),
                        {"d": database})).scalar()
                    steps.append(f"{ended or 0} session(s) on {database} ended")
                    await conn.execute(text(f"DROP DATABASE {quoted}"))
                steps.append(f"database {database}: dropped")
                return {"steps": steps}
        except OSError as exc:                  # the server itself unreachable: the next maintenance database will not do better
            raise ProvisionError(f"the server cannot be reached: {exc}") from exc
        except Exception as exc:  # noqa: BLE001 — a maintenance database we may not connect to: try the next one
            if "does not exist" in str(exc) or "permission denied for database" in str(exc):
                last = exc
                continue
            raise
        finally:
            await outside.dispose()
    raise ProvisionError(f"no maintenance database to drop {database} from: {last}")


def _url_text(url: URL) -> str:
    """The URL as a pool holds it: the driver, the account, the server and the database — no password."""
    return url.render_as_string(hide_password=False)


async def j_create_database(*, connectors: Any, pool: str, admin_connector: str = "default", **_: object) -> dict[str, Any]:
    """Job step (an application's install job): the account and the database the pool *pool* reaches — its URL's
    account, password and database —, created (or completed) on the server of the admin pool *admin_connector*. What
    exists is kept; nothing is dropped. The way an application installed from its package creates its own database,
    with no other application's code."""
    if not connectors.pools.has(pool):
        raise ProvisionError(f"there is no pool {pool!r}")
    url = connectors.pools.resolved_url(pool)
    if url.get_backend_name() != "postgresql":
        return {"skipped": f"pool {pool} is not PostgreSQL: its database is created by whoever runs that server"}
    if not url.database or not url.username:
        raise ProvisionError(f"pool {pool}: its address names no database or no account")
    return await create_postgres_database(connectors.pools.engine(admin_connector), database=url.database,
                                          owner=url.username, password=url.password or "")
