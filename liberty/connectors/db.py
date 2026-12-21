"""Database pool registry — v1's multi-tenant ``apps_pool`` concept, minus the
metadata tables.

One :class:`~sqlalchemy.ext.asyncio.AsyncEngine` per named pool, created lazily
on first use so an unreachable database in the config never blocks startup and
test configs never open real connections. SQL connectors reference pools by
name; the registry owns their lifecycle.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import logging
import os
import sqlite3
import time
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from liberty.connectors.base import ConnectorError, UnknownPoolError
from liberty.connectors.config import PoolConfig
from liberty.connectors.directory import DirectoryTarget, directory_target, is_directory_url, try_directory
from liberty.connectors.thick_engine import ThickAsyncEngine
from liberty.crypto import decrypt_or_keep, is_encrypted

_log = logging.getLogger(__name__)

# SQLite stores a date / datetime bound to a statement as text, through the sqlite3 module's adapters. Python 3.12
# deprecated the implicit default ones; the same two are registered here, explicitly — the same text as before
# (``2026-12-08``, ``2026-12-08 14:03:00``), so what an SQLite database already holds reads back unchanged.
sqlite3.register_adapter(_dt.date, lambda d: d.isoformat())
sqlite3.register_adapter(_dt.datetime, lambda d: d.isoformat(" "))

#: the optional extra that brings the driver of a database Liberty does not install by default
# A driver's own dialect name → the database's name, the one a URL gives (``db2+ibm_db://`` → ``db2``) and a query's
# per-database variant is written under: IBM's dialects name themselves after their package.
DIALECT_NAMES = {"ibm_db_sa": "db2", "sqlalchemy_ibmi": "ibmi"}
DRIVER_EXTRAS = {"mssql": "mssql", "db2": "db2", "ibm_db_sa": "db2", "ibmi": "ibmi"}

#: the smallest statement each database accepts (DB2 and Oracle want a FROM)
_PINGS = {"oracle": "SELECT 1 FROM DUAL", "db2": "SELECT 1 FROM SYSIBM.SYSDUMMY1", "ibm_db_sa": "SELECT 1 FROM SYSIBM.SYSDUMMY1",
          "ibmi": "SELECT 1 FROM SYSIBM.SYSDUMMY1"}


def ping_sql(backend: str) -> str:
    """The statement that only checks a connection, for the database *backend* names."""
    return _PINGS.get((backend or "").lower(), "SELECT 1")


def driver_is_async(url: Any) -> bool:
    """Whether the driver *url* names speaks asyncio (asyncpg, oracledb, aiosqlite, aioodbc…). The
    others (SQL Server through pymssql, DB2, IBM i through ODBC) are run in threads behind the same
    interface. A :class:`ConnectorError` that names the extra to install when the driver is not there."""
    try:
        # the dialect an ASYNC engine would run on: a driver that speaks both (oracledb, psycopg) answers
        # its asyncio one here, a driver that does not answers its only one — which says it is not
        return bool(getattr(url.get_dialect(_is_async=True), "is_async", False))
    except Exception as exc:  # noqa: BLE001 — NoSuchModuleError, or the dialect's own import failing
        raise ConnectorError(missing_driver(url, exc)) from exc


def missing_driver(url: Any, exc: BaseException) -> str:
    """What to say when the driver *url* names is not installed: the extra that brings it."""
    extra = DRIVER_EXTRAS.get(url.get_backend_name())
    hint = f" — install it with: pip install 'liberty-next[{extra}]'" if extra else ""
    return f"no driver for a {url.drivername!r} database is installed{hint} ({type(exc).__name__}: {str(exc).splitlines()[0][:200]})"


# ``init_oracle_client()`` is process-global and may only be called once. Guarded so the first
# thick Oracle pool built anywhere in the process initialises the client and the rest reuse it.
_thick_client_ready = False


def _ensure_thick_client() -> None:
    """Enable python-oracledb thick mode (OCI) for the whole process, once. Requires the Instant
    Client — its path comes from ``LIBERTY_ORACLE_CLIENT_LIB`` (set in the Docker image), else the
    driver searches the default locations. Raises if the client can't be found."""
    global _thick_client_ready
    if _thick_client_ready:
        return
    import oracledb  # local import: only needed when a thick pool is actually used

    lib_dir = os.environ.get("LIBERTY_ORACLE_CLIENT_LIB") or None
    oracledb.init_oracle_client(lib_dir=lib_dir)
    _thick_client_ready = True
    _log.info("oracledb thick mode enabled (lib_dir=%s)", lib_dir or "<default search>")


class PoolRegistryClosedError(ConnectorError):
    """The registry was disposed (replaced by a reload) and can't hand out engines any more.

    Raised instead of silently recreating an engine from the *old* config — the bug that
    let change packages / saved views / nomaflow keep running on stale pool credentials
    after a reload. Whoever hits this holds a stale reference: re-resolve the registry
    from ``app.state.connectors``."""


class PoolRegistry:
    """Holds pool configs and lazily materialises one engine per pool."""

    def __init__(
        self,
        configs: dict[str, PoolConfig] | None = None,
        *,
        master_key: str = "",
        oracle_thick: bool = False,
    ) -> None:
        self._configs: dict[str, PoolConfig] = dict(configs or {})
        self._engines: dict[str, AsyncEngine] = {}
        self._closed = False
        self._master_key = master_key
        # Thick mode is process-global (``init_oracle_client``) — an all-or-nothing choice for the
        # whole process, set once app-wide via ``[app] oracle_thick`` (a thin Oracle engine can't
        # coexist once the client is loaded). When on, EVERY Oracle pool runs thick.
        self._oracle_thick = oracle_thick

    @property
    def master_key(self) -> str:
        """The AES-GCM master key used for ``ENC:`` secrets — pool / API auth
        passwords and the write-side PASSWORD dictionary rule. Empty when none
        is configured (callers then store / read plaintext)."""
        return self._master_key

    def names(self) -> list[str]:
        return list(self._configs)

    def has(self, name: str) -> bool:
        return name in self._configs

    def is_set(self, name: str) -> bool:
        """Whether pool *name* is defined AND has an address (a pool the delivery declares and the installation never
        set up has an empty url: nothing can run on it)."""
        cfg = self._configs.get(name)
        return cfg is not None and bool(cfg.url.strip())

    def _config(self, name: str) -> PoolConfig:
        cfg = self._configs.get(name)
        if cfg is None:
            raise UnknownPoolError(f"Unknown pool {name!r}. Defined: {sorted(self._configs) or '(none)'}.")
        if not cfg.url.strip():
            raise UnknownPoolError(
                f"Pool {name!r} has an empty url — set the referenced env var "
                "(e.g. LIBERTY_DB_URL) or edit config/connectors.toml."
            )
        return cfg

    def schemas(self, name: str) -> dict[str, str]:
        """The ``[pools.<name>] schemas`` map (``#SCHEMA.<NAME>#`` placeholder → real schema name);
        empty when the pool doesn't define any (or doesn't exist)."""
        cfg = self._configs.get(name)
        return dict(cfg.schemas) if cfg else {}

    def dblinks(self, name: str) -> dict[str, str]:
        """The ``[pools.<name>] dblinks`` map (``#DBLINK.<NAME>#`` placeholder → a DB-link suffix
        like ``@ORCLPROD``); empty when the pool doesn't define any (or doesn't exist). Unlike
        ``schemas``, an unmapped / empty token resolves to ``""`` — the placeholder is dropped."""
        cfg = self._configs.get(name)
        return dict(cfg.dblinks) if cfg else {}

    def dialect(self, name: str) -> str:
        """The SQLAlchemy backend name for pool *name* (``postgresql`` / ``oracle`` / …) —
        a live engine's own dialect if one is registered, else the explicit
        ``[pools.<name>] dialect``, else derived from the URL."""
        engine = self._engines.get(name)
        if engine is not None:
            return DIALECT_NAMES.get(engine.dialect.name, engine.dialect.name)
        cfg = self._config(name)
        if cfg.dialect:
            return DIALECT_NAMES.get(cfg.dialect, cfg.dialect)
        return make_url(cfg.url).get_backend_name()

    def trim_strings(self, name: str) -> bool:
        """Whether the SQL connector should strip trailing whitespace from string cells on this
        pool's reads. Returns the pool's explicit ``trim_strings`` flag (off by default —
        operator opts in per pool, typically for Oracle pools with CHAR / NCHAR space-padded
        columns like JD Edwards). Unknown pools default to off."""
        cfg = self._configs.get(name)
        return bool(cfg.trim_strings) if cfg is not None else False

    def coalesce_nulls(self, name: str) -> bool:
        """Whether the SQL connector should replace empty bind values (``None`` *or* ``""``)
        with type-appropriate sentinels (``" "`` — a single space — for char columns, ``0`` for
        number columns) on INSERT / UPDATE / MERGE against this pool. Returns the pool's explicit
        ``coalesce_nulls`` flag (off by default — operator opts in per pool, typically for Oracle
        pools whose NOT-NULL string columns can't accept ``''``). Unknown pools default to off."""
        cfg = self._configs.get(name)
        return bool(cfg.coalesce_nulls) if cfg is not None else False

    def debug_sql(self, name: str) -> bool:
        """Whether the SQL connector should log the resolved statement + final binds for every
        execution on this pool. Returns the pool's explicit ``debug_sql`` flag (off by default —
        operator opts in per pool to debug e.g. writes that affect 0 rows). Unknown pools default
        to off."""
        cfg = self._configs.get(name)
        return bool(cfg.debug_sql) if cfg is not None else False


    def _resolved_url(self, name: str, cfg: PoolConfig):
        """The pool's URL with its password resolved: a separate ``password`` (or an ``ENC:``
        password embedded in the URL) is decrypted via the crypto master key and re-set on the URL
        object (which escapes it properly — so ``@`` / ``/`` / ``:`` in the password are safe). A
        wrong/missing key leaves the ``ENC:`` value as-is (a logged warning, not a crash — the
        connection will then fail loudly with bad credentials, like v1)."""
        url = make_url(cfg.url)
        raw_pw = cfg.password if cfg.password is not None else url.password
        if raw_pw is None or not is_encrypted(raw_pw) and cfg.password is None:
            return url  # nothing to substitute (URL used as-is)
        pw, err = decrypt_or_keep(raw_pw, self._master_key)
        if err:
            _log.warning("pool %r: %s — connecting with the configured value as-is", name, err)
        return url.set(password=pw)

    def resolved_url(self, name: str) -> Any:
        """Pool *name*'s URL as a connection uses it: its account, its server, its database, its password decrypted
        (an ``ENC:`` value through the master key). For a route that must act with the pool's own account (create the
        database the pool names). Raises :class:`UnknownPoolError` for a pool not defined."""
        return self._resolved_url(name, self._config(name))

    def oracle_connect_params(self, name: str) -> dict[str, str]:
        """Plain oracledb connect kwargs (``user`` / ``password`` / ``dsn``) for pool *name*,
        derived from its resolved (decrypted) URL. For code that must open a **synchronous**
        oracledb connection *outside* the async engine — specifically the thick-mode
        LOB-over-dblink subprocess (see :mod:`liberty.connectors.thick`), since python-oracledb
        only supports asyncio in thin mode. Builds an EZ-connect DSN ``host:port/service`` from
        the URL's ``service_name`` query arg (else its database/SID). Oracle pools only."""
        cfg = self._config(name)
        url = self._resolved_url(name, cfg)
        if url.get_backend_name() != "oracle":
            raise ConnectorError(
                f"pool {name!r}: thick connect params requested but backend is "
                f"{url.get_backend_name()!r}, not oracle"
            )
        service = url.query.get("service_name") if url.query else None
        if isinstance(service, (tuple, list)):
            service = service[0] if service else None
        service = service or url.database
        if not (url.host and service):
            raise ConnectorError(
                f"pool {name!r}: cannot derive host/service from its URL for a thick connection"
            )
        return {
            "user": url.username or "",
            "password": url.password or "",
            "dsn": f"{url.host}:{url.port or 1521}/{service}",
        }

    @property
    def closed(self) -> bool:
        """True once :meth:`dispose` ran — the registry is terminal from then on."""
        return self._closed

    def where(self, name: str) -> dict[str, Any]:
        """Where pool *name* points, without its account: ``{dialect, host, port, database}`` — the
        database being the service name for Oracle when the URL gives one, the base for a
        directory. For what names a system to a reader (a report's cover, a list of pools):
        nothing here is a secret. A :class:`UnknownPoolError` when there is no such pool."""
        url = make_url(self._config(name).url)
        service = url.query.get("service_name")
        if isinstance(service, (list, tuple)):
            service = service[0] if service else None
        return {"dialect": self.dialect(name), "host": url.host or None, "port": url.port, "database": service or url.database or None}

    def is_server(self, name: str) -> bool:
        """Whether pool *name* is an HTTP server (``http://`` / ``https://``): what an API connector names as its ``server``."""
        from liberty.connectors.server import is_server_url

        cfg = self._configs.get(name)
        return cfg is not None and is_server_url(cfg.url)

    def is_directory(self, name: str) -> bool:
        """Whether pool *name* is an LDAP directory (``ldap://`` / ``ldaps://``), not a database."""
        cfg = self._configs.get(name)
        return cfg is not None and is_directory_url(cfg.url)

    def directory(self, name: str) -> DirectoryTarget:
        """What it takes to bind to the directory pool *name*: host, port, TLS, the account and
        its password (decrypted like a database's), the base. A :class:`ConnectorError` when the
        pool is a database — the caller named the wrong pool."""
        cfg = self._config(name)
        if not is_directory_url(cfg.url):
            raise ConnectorError(f"pool {name!r} is a database, not an LDAP directory (its URL does not start with ldap:// or ldaps://)")
        try:
            return directory_target(self._resolved_url(name, cfg))
        except ValueError as exc:
            raise ConnectorError(f"pool {name!r}: {exc}") from exc

    def engine(self, name: str) -> AsyncEngine:
        """Return (creating on first call) the engine for pool *name*."""
        if self._closed:
            raise PoolRegistryClosedError(
                f"pool registry is closed (replaced by a reload) — can't open pool {name!r}; "
                "re-resolve the registry from app.state.connectors"
            )
        engine = self._engines.get(name)
        if engine is not None:
            return engine
        cfg = self._config(name)
        if is_directory_url(cfg.url):
            raise ConnectorError(f"pool {name!r} is an LDAP directory: it runs no SQL (a query, a screen or a copy needs a database pool)")
        if self.is_server(name):
            raise ConnectorError(f"pool {name!r} is an HTTP server: it runs no SQL (a query, a screen or a copy needs a database pool)")
        url = self._resolved_url(name, cfg)
        kwargs: dict[str, object] = {
            "echo": cfg.echo,
            "pool_pre_ping": cfg.pool_pre_ping,
            "pool_recycle": cfg.pool_recycle,
        }
        # SQLite uses StaticPool/NullPool, which reject QueuePool sizing args.
        if url.get_backend_name() != "sqlite":
            kwargs["pool_size"] = cfg.pool_size
            kwargs["max_overflow"] = cfg.max_overflow
        # Oracle fetch batch — the oracledb driver defaults cursor.arraysize to 100, which means
        # ~10x more DB round-trips than asyncpg on a large read. The oracledb dialect accepts
        # ``arraysize`` as a create_engine kwarg (sets the default for every cursor, streaming
        # included), so raising it here speeds up big tables. Oracle only; other backends ignore it.
        if cfg.arraysize and url.get_backend_name() == "oracle":
            kwargs["arraysize"] = int(cfg.arraysize)
        # PostgreSQL compiles (JIT) a query whose ESTIMATED cost is high, at every execution. On the short
        # queries Liberty runs, an over-estimate is common (a sub-query counted once per row) and the
        # compilation then costs far more than the query: each session of the pool turns it off, unless the
        # pool asks to keep the database's setting (``jit = true``). asyncpg takes session settings this way.
        if url.get_backend_name() == "postgresql" and url.get_driver_name() == "asyncpg" and not cfg.jit:
            kwargs["connect_args"] = {"server_settings": {"jit": "off"}}
        # THICK Oracle pool (Native Network Encryption): python-oracledb thick mode is sync-only,
        # so build a SYNC engine and wrap it in an async-over-sync adapter (see thick_engine).
        # ``init_oracle_client`` is process-global → every Oracle pool takes this path once any
        # pool sets ``oracle_thick`` (self._oracle_thick), so no thin Oracle engine is ever built.
        if url.get_backend_name() == "oracle" and self._oracle_thick:
            _ensure_thick_client()
            sync_engine = create_engine(url, **kwargs)
            engine = ThickAsyncEngine(sync_engine)
            self._engines[name] = engine
            return engine
        if not driver_is_async(url):
            # a driver with no asyncio (SQL Server through pymssql, DB2, IBM i through ODBC, …): a SYNC
            # engine behind the same interface, each connection on a thread of its own — what the
            # thick Oracle pools already run on (see thick_engine)
            try:
                sync_engine = create_engine(url, **kwargs)
            except ImportError as exc:                       # the dialect is known, its driver is not installed
                raise ConnectorError(f"pool {name!r}: {missing_driver(url, exc)}") from exc
            engine = ThickAsyncEngine(sync_engine, thread_name=f"pool-{url.get_backend_name()}")
            self._engines[name] = engine
            return engine
        engine = create_async_engine(url, **kwargs)
        # SQLite ships with FK enforcement OFF by default — without ``PRAGMA
        # foreign_keys=ON`` per-connection, ON DELETE CASCADE silently no-ops on
        # the test fixture + any tiny SQLite deployment, leaving orphan rows in
        # nomaflow_step_runs / nomaflow_run_logs when the parent JobRun is
        # deleted (retention sweep, manual cleanup). Postgres + Oracle enforce
        # FKs by default so the listener is a no-op there. Registered through
        # SQLAlchemy's ``connect`` event so it fires on every new connection
        # the pool hands out, not just the first.
        if url.get_backend_name() == "sqlite":
            from sqlalchemy import event

            @event.listens_for(engine.sync_engine, "connect")
            def _enable_sqlite_fk(dbapi_conn, _connection_record):  # type: ignore[no-untyped-def]
                cursor = dbapi_conn.cursor()
                try:
                    cursor.execute("PRAGMA foreign_keys=ON")
                finally:
                    cursor.close()
        self._engines[name] = engine
        return engine

    def register_engine(self, name: str, engine: AsyncEngine) -> None:
        """Inject a pre-built engine (used by tests against in-memory SQLite)."""
        self._engines[name] = engine

    async def release(self, name: str) -> None:
        """Close pool *name*'s connections (its engine is made anew at the next use) — before its database is dropped."""
        engine = self._engines.pop(name, None)
        if engine is not None:
            await engine.dispose()

    async def dispose(self) -> None:
        """Dispose every materialised engine and mark the registry **closed**.

        Terminal: after this, :meth:`engine` raises :class:`PoolRegistryClosedError`
        instead of lazily rebuilding an engine from the (now superseded) config."""
        self._closed = True
        for engine in self._engines.values():
            await engine.dispose()
        self._engines.clear()


async def try_pool(cfg: PoolConfig, *, master_key: str = "", oracle_thick: bool = False, timeout: float = 10.0) -> dict[str, Any]:
    """Open ONE connection with *cfg* — a pool as an editor holds it, saved or not — run the smallest query,
    close everything. Never raises: ``{ok, dialect, duration_ms, version | error}``. The pool is built the way
    the registry builds it (the password decrypted, thick mode followed), on a registry of its own, disposed."""
    probe = cfg.model_copy(update={"pool_size": 1, "max_overflow": 0, "pool_pre_ping": False, "echo": False})
    registry = PoolRegistry({"probe": probe}, master_key=master_key, oracle_thick=oracle_thick)
    from liberty.connectors.server import is_server_url, server_target, try_server

    if is_server_url(cfg.url):
        # an HTTP server: one request to its address
        try:
            return await try_server(server_target(cfg), master_key=master_key, timeout=timeout)
        except ValueError as exc:
            return {"ok": False, "dialect": "http", "duration_ms": 0.0, "error": str(exc)}
    if is_directory_url(cfg.url):
        # a directory: one bind with the pool's account, nothing else
        try:
            return await try_directory(registry.directory("probe"), timeout=timeout)
        except ConnectorError as exc:
            return {"ok": False, "dialect": "ldap", "duration_ms": 0.0, "error": str(exc)}
    started = time.perf_counter()
    backend = ""

    def _answer(**extra: Any) -> dict[str, Any]:
        return {"dialect": backend, "duration_ms": round((time.perf_counter() - started) * 1000, 1), **extra}

    async def _probe() -> str:
        async with registry.engine("probe").connect() as conn:
            await conn.execute(text(ping_sql(backend)))
            info = getattr(getattr(conn, "dialect", None), "server_version_info", None)
            return ".".join(str(n) for n in info) if info else ""

    try:
        backend = make_url(cfg.url).get_backend_name()
        version = await asyncio.wait_for(_probe(), timeout)
        return _answer(ok=True, version=version)
    except asyncio.TimeoutError:
        return _answer(ok=False, error=f"no answer after {timeout:g} s")
    except Exception as exc:  # noqa: BLE001 — a test reports the failure, whatever it is
        # the driver's own words, without SQLAlchemy's "Background on this error" trailer
        lines = [ln.strip() for ln in str(exc).splitlines() if ln.strip() and not ln.strip().startswith("(Background on this error")]
        return _answer(ok=False, error=(" ".join(lines) or type(exc).__name__)[:600])
    finally:
        try:
            await registry.dispose()
        except Exception:  # noqa: BLE001 — a probe that never connected has nothing to close
            pass
