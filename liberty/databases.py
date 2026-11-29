"""The Liberty platform's own databases, read as an analysis: what PostgreSQL says of each one, what a rule says of it.

The applications' databases (liberty — the framework's tables and the job history —, nomasx1, nomajde…) are PostgreSQL.
Postgres maintains them itself (autovacuum vacuums and analyses each table as it changes): nothing is scheduled here
to do it. What is worth having is the reading — each database's size and growth, its largest tables, whether
autovacuum keeps up, the connections, a transaction left open — so that a problem is seen, not guessed.

:func:`j_databases` finds every PostgreSQL pool of the installation (pools pointing at the same database are one
database), reads each from Postgres's statistics views — reading only, every database side by side — and turns the
figures into findings (:func:`analyse`): a code and its figures; the page words it. The thresholds are the constants
below. It adds the jobs of the last days, from the run history.

:func:`j_snapshot` (the framework's daily job ``liberty-databases-snapshot``, :mod:`liberty.jobs.builtin`) keeps one
line per database and day in ``nomaflow_db_snapshot``, next to the job history: what the growth is read from. It keeps
:data:`KEEP_DAYS` days. (The page and the job were nomaflow's until 7.0.104; the table kept its name, and its history.)

The page: Liberty Next → Operate → Databases (``GET /admin/databases``, :mod:`liberty.web.admin.databases`).

What a pool's account may not see is said, not guessed: another session's transaction start is shown by Postgres only
to its own user, a superuser or a member of ``pg_read_all_stats``.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import (
    BigInteger,
    Column,
    Date,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    and_,
    delete,
    select,
    text,
)
from sqlalchemy.exc import DBAPIError

from liberty.connectors import ConnectorRegistry

_log = logging.getLogger(__name__)

DEAD_SHARE_WARN = 0.20          # dead rows above this share of the live ones…
DEAD_MIN_WARN = 10_000          # …and at least this many: autovacuum is behind on the table
NEVER_ANALYZED_MIN = 10_000     # a table this large never analysed: its query plans are guessed
OLD_TRANSACTION_S = 3600        # a transaction open this long holds back what vacuum may clean
LONG_QUERY_MIN = 5              # a query running for more minutes than this
XID_AGE_WARN = 1_000_000_000    # transaction ids since the last freeze: half way to the 2^31 wraparound limit
CONNECTIONS_WARN = 0.80         # the server's connections above this share of max_connections
CACHE_HIT_INFO = 0.95           # reads served from memory below this share…
CACHE_MIN_BLOCKS = 100_000      # …over at least this many block reads
GROWTH_INFO = 0.50              # a database grown by more than this share…
GROWTH_DAYS = 30                # …over these days
JOB_DAYS = 30                   # the jobs summary covers these days
KEEP_DAYS = 400                 # the snapshots kept

_DATABASE = text("""
SELECT current_database() AS database,
       current_setting('server_version') AS version,
       pg_database_size(current_database()) AS size_bytes,
       current_setting('autovacuum') AS autovacuum,
       CAST(current_setting('max_connections') AS integer) AS max_connections,
       (SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()) AS connections,
       (SELECT count(*) FROM pg_stat_activity WHERE backend_type = 'client backend') AS server_connections,
       (SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid()
                                                AND backend_type = 'client backend' AND xact_start IS NULL
                                                AND state IS NULL) AS hidden_sessions,
       (SELECT CAST(EXTRACT(EPOCH FROM now() - min(xact_start)) AS integer) FROM pg_stat_activity
         WHERE datname = current_database() AND pid <> pg_backend_pid() AND xact_start IS NOT NULL) AS oldest_transaction_s,
       (SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid()
                                                AND state = 'active' AND now() - query_start > make_interval(mins => :long_min)) AS long_queries,
       age(d.datfrozenxid) AS xid_age,
       s.blks_hit, s.blks_read, s.deadlocks, s.temp_bytes, s.xact_commit, s.xact_rollback, s.stats_reset
FROM pg_database d JOIN pg_stat_database s ON s.datid = d.oid
WHERE d.datname = current_database()
""")

_TOTALS = text("SELECT count(*) AS tables, COALESCE(sum(n_live_tup), 0) AS live_rows, COALESCE(sum(n_dead_tup), 0) AS dead_rows FROM pg_stat_user_tables")

_TABLES = text("""
SELECT schemaname AS schema, relname AS name, pg_total_relation_size(relid) AS size_bytes,
       n_live_tup AS live_rows, n_dead_tup AS dead_rows, n_mod_since_analyze AS changed_since_analyze,
       GREATEST(last_vacuum, last_autovacuum) AS last_vacuum, GREATEST(last_analyze, last_autoanalyze) AS last_analyze
FROM pg_stat_user_tables
ORDER BY pg_total_relation_size(relid) DESC
LIMIT 15
""")

_BEHIND = text("""
SELECT schemaname AS schema, relname AS name, n_live_tup AS live_rows, n_dead_tup AS dead_rows,
       GREATEST(last_vacuum, last_autovacuum) AS last_vacuum, GREATEST(last_analyze, last_autoanalyze) AS last_analyze
FROM pg_stat_user_tables
WHERE (n_dead_tup >= :dead_min AND n_dead_tup > :share * GREATEST(n_live_tup, 1))
   OR (n_live_tup >= :never_min AND last_analyze IS NULL AND last_autoanalyze IS NULL)
ORDER BY n_dead_tup DESC
LIMIT 20
""")

_meta = MetaData()
SNAPSHOT = Table(
    "nomaflow_db_snapshot", _meta,
    Column("day", Date, primary_key=True),
    Column("host", String(255), primary_key=True),
    Column("port", Integer, primary_key=True),
    Column("database", String(128), primary_key=True),
    Column("pools", String(500)),
    Column("size_bytes", BigInteger),
    Column("tables", Integer),
    Column("live_rows", BigInteger),
    Column("dead_rows", BigInteger),
    Column("connections", Integer),
    Column("taken_at", DateTime(timezone=True)),
)


# ── which databases ─────────────────────────────────────────────────────────────────────────────

def postgres_databases(connectors: ConnectorRegistry) -> list[dict[str, Any]]:
    """Every PostgreSQL database the installation's pools point at, once: ``{key, host, port, database, pools}``, the
    pools that share it sorted by name — the database's name to a reader is its own, the pools say how it is reached."""
    pools = connectors.pools
    found: dict[tuple[str, int, str], dict[str, Any]] = {}
    for name in sorted(pools.names()):
        try:
            if pools.is_server(name) or pools.is_directory(name) or pools.dialect(name) != "postgresql":
                continue
            where = pools.where(name)
        except Exception as exc:  # noqa: BLE001 — a pool that cannot be read is not a database to list
            _log.warning("liberty.databases: pool %r left out (%s)", name, exc)
            continue
        key = (where.get("host") or "", int(where.get("port") or 5432), where.get("database") or "")
        entry = found.setdefault(key, {"key": "|".join(map(str, key)), "host": key[0], "port": key[1], "database": key[2], "pools": []})
        entry["pools"].append(name)
    return sorted(found.values(), key=lambda d: (d["database"], d["host"], d["port"]))


def framework_pools(settings: Any) -> set[str]:
    """The pools Liberty keeps its own tables on — ``default`` and each section's ``pool`` (the accounts, the job
    history, the notifications, the change packages): their databases are never dropped from the Databases page."""
    out = {"default"}
    for name in getattr(type(settings), "model_fields", {}) if settings is not None else ():
        p = getattr(getattr(settings, name, None), "pool", None)
        if isinstance(p, str) and p:
            out.add(p)
    return out


def _row(result: Any) -> dict[str, Any]:
    m = result.mappings().first()
    return {k: _plain(v) for k, v in dict(m).items()} if m else {}


def _rows(result: Any) -> list[dict[str, Any]]:
    return [{k: _plain(v) for k, v in dict(m).items()} for m in result.mappings().all()]


def _plain(v: Any) -> Any:
    """A value the page reads as it is: numbers as numbers, moments as ISO text."""
    if isinstance(v, datetime | date):
        return v.isoformat()
    if v is not None and not isinstance(v, bool | int | float | str):
        try:
            return int(v) if float(v).is_integer() else float(v)
        except (TypeError, ValueError):
            return str(v)
    return v


async def read_database(connectors: ConnectorRegistry, pool: str) -> dict[str, Any]:
    """One database as Postgres sees it now, through *pool*: its figures, its totals, its largest tables and the
    tables autovacuum is behind on. Reading only."""
    async with connectors.pools.engine(pool).connect() as conn:
        figures = _row(await conn.execute(_DATABASE, {"long_min": LONG_QUERY_MIN}))
        totals = _row(await conn.execute(_TOTALS))
        tables = _rows(await conn.execute(_TABLES))
        behind = _rows(await conn.execute(_BEHIND, {"dead_min": DEAD_MIN_WARN, "share": DEAD_SHARE_WARN, "never_min": NEVER_ANALYZED_MIN}))
    hit, read = figures.get("blks_hit") or 0, figures.get("blks_read") or 0
    figures["cache_hit"] = round(hit / (hit + read), 4) if hit + read else None
    return {**figures, **totals, "largest": tables, "behind": behind}


# ── what the figures say ────────────────────────────────────────────────────────────────────────

def growth(history: list[dict[str, Any]], size_now: int | None, days: int = GROWTH_DAYS, today: date | None = None) -> dict[str, Any] | None:
    """The size *days* ago (the first snapshot on or after that day) against now: ``{since, days, before, now, share}``
    — ``days``: how many days it covers, fewer than *days* while the history is shorter; None without a snapshot
    before today."""
    if not size_now:
        return None
    today = today or datetime.now(UTC).date()
    since = today - timedelta(days=days)
    older = sorted((h for h in history if h.get("size_bytes") and str(h["day"]) >= since.isoformat() and str(h["day"]) < today.isoformat()),
                   key=lambda h: str(h["day"]))
    if not older:
        return None
    before = int(older[0]["size_bytes"])
    first = date.fromisoformat(str(older[0]["day"])[:10])
    return {"since": str(older[0]["day"]), "days": (today - first).days, "before": before, "now": int(size_now), "share": round((size_now - before) / before, 4) if before else None}


def analyse(databases: list[dict[str, Any]], jobs: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The findings: ``{level: 'warn' | 'info' | 'ok', area, code, database, …figures}``, the warnings first. A database
    read with nothing to flag says so (``ok``). The connections are the server's: said once per server, with its
    databases."""
    out: list[dict[str, Any]] = []
    servers: dict[tuple[str, int], dict[str, Any]] = {}
    for d in databases:
        name = d.get("database") or d.get("key")
        if d.get("error"):
            out.append({"level": "warn", "area": "databases", "code": "not_read", "database": name, "pools": ", ".join(d.get("pools") or []), "error": d["error"]})
            continue
        r = d.get("reading") or {}
        found = len(out)
        if str(r.get("autovacuum") or "").lower() != "on":
            out.append({"level": "warn", "area": "maintenance", "code": "autovacuum_off", "database": name})
        for t in r.get("behind") or []:
            if (t.get("dead_rows") or 0) >= DEAD_MIN_WARN:
                out.append({"level": "warn", "area": "maintenance", "code": "vacuum_behind", "database": name, "table": f"{t['schema']}.{t['name']}",
                            "dead": t.get("dead_rows"), "live": t.get("live_rows"), "last": (t.get("last_vacuum") or "")[:16].replace("T", " ") or "—"})
            else:
                out.append({"level": "info", "area": "maintenance", "code": "never_analyzed", "database": name, "table": f"{t['schema']}.{t['name']}", "live": t.get("live_rows")})
        if (r.get("xid_age") or 0) >= XID_AGE_WARN:
            out.append({"level": "warn", "area": "maintenance", "code": "xid_age", "database": name, "age": r.get("xid_age")})
        if (r.get("oldest_transaction_s") or 0) >= OLD_TRANSACTION_S:
            out.append({"level": "warn", "area": "activity", "code": "old_transaction", "database": name, "minutes": int(r["oldest_transaction_s"] // 60)})
        if r.get("long_queries"):
            out.append({"level": "info", "area": "activity", "code": "long_queries", "database": name, "n": r["long_queries"], "minutes": LONG_QUERY_MIN})
        if r.get("max_connections") and (r.get("server_connections") or 0) >= CONNECTIONS_WARN * r["max_connections"]:
            server = servers.get((d.get("host") or "", int(d.get("port") or 0)))
            if server is None:
                server = {"level": "warn", "area": "activity", "code": "connections", "database": name, "n": r.get("server_connections"), "max": r["max_connections"]}
                servers[(d.get("host") or "", int(d.get("port") or 0))] = server
                out.append(server)
            else:
                server["database"] = f"{server['database']}, {name}"
        if r.get("hidden_sessions"):
            out.append({"level": "info", "area": "activity", "code": "hidden_sessions", "database": name, "n": r["hidden_sessions"]})
        hit, read = r.get("blks_hit") or 0, r.get("blks_read") or 0
        if hit + read >= CACHE_MIN_BLOCKS and r.get("cache_hit") is not None and r["cache_hit"] < CACHE_HIT_INFO:
            out.append({"level": "info", "area": "activity", "code": "cache_hit", "database": name, "pct": round(100 * r["cache_hit"], 1)})
        g = d.get("growth")
        if g and g.get("share") is not None and g["share"] >= GROWTH_INFO:
            out.append({"level": "info", "area": "size", "code": "growth", "database": name, "pct": round(100 * g["share"]), "days": g.get("days") or GROWTH_DAYS,
                        "before": g["before"], "now": g["now"]})
        if len(out) == found:
            out.append({"level": "ok", "area": "databases", "code": "database_ok", "database": name})
    if jobs:
        for j in jobs.get("failing") or []:
            out.append({"level": "warn", "area": "jobs", "code": "job_failed", "job": j.get("label") or j["job_id"], "job_fr": j.get("label_fr") or j.get("label") or j["job_id"], "n": j["failed"], "runs": j["runs"], "days": jobs.get("days")})
        if jobs.get("missed"):
            out.append({"level": "warn", "area": "jobs", "code": "jobs_missed", "n": jobs["missed"], "days": jobs.get("days")})
        if jobs.get("runs") and not jobs.get("failing") and not jobs.get("missed"):
            out.append({"level": "ok", "area": "jobs", "code": "jobs_ok", "n": jobs["runs"], "days": jobs.get("days")})
    rank = {"warn": 0, "info": 1, "ok": 2}
    return sorted(out, key=lambda f: rank[f["level"]])


# ── the job history and the snapshots, in the jobs' database ────────────────────────────────────

def _jobs_pool(settings: Any) -> str:
    return getattr(getattr(settings, "jobs", None), "pool", None) or "default"


def job_names(settings: Any) -> dict[str, tuple[str | None, str | None]]:
    """Each job's name, in English and in French (``label``, ``l.fr``): what the page shows of a failed job rather than
    its id. Empty when the jobs cannot be read."""
    try:
        from liberty.jobs import load_jobs
        from liberty.jobs.builtin import builtin_jobs

        jobs = load_jobs(settings.jobs.config_path, builtins=builtin_jobs(settings)).jobs()
    except Exception:  # noqa: BLE001 — without the names, the ids
        return {}
    return {j.id: (j.label, (j.l or {}).get("fr") or j.label) for j in jobs}


async def jobs_summary(connectors: ConnectorRegistry, pool: str, days: int = JOB_DAYS) -> dict[str, Any]:
    """The runs of the last *days*: how many, by state, the jobs that failed (most failures first)."""
    since = datetime.now(UTC) - timedelta(days=days)
    async with connectors.pools.engine(pool).connect() as conn:
        rows = _rows(await conn.execute(text(
            "SELECT job_id, state, count(*) AS n FROM nomaflow_job_runs WHERE started_at >= :since GROUP BY job_id, state"), {"since": since}))
    per: dict[str, dict[str, int]] = {}
    for r in rows:
        per.setdefault(r["job_id"], {})[r["state"]] = int(r["n"])
    runs = sum(sum(s.values()) for s in per.values())
    by_state: dict[str, int] = {}
    for states in per.values():
        for s, n in states.items():
            by_state[s] = by_state.get(s, 0) + n
    failing = sorted(({"job_id": j, "failed": s.get("FAILED", 0), "runs": sum(s.values())} for j, s in per.items() if s.get("FAILED")),
                     key=lambda x: (-x["failed"], x["job_id"]))[:8]
    return {"days": days, "runs": runs, "jobs": len(per), "by_state": by_state, "failing": failing, "missed": by_state.get("MISSED", 0)}


async def _history(connectors: ConnectorRegistry, pool: str, days: int) -> list[dict[str, Any]]:
    since = datetime.now(UTC).date() - timedelta(days=days)
    try:
        async with connectors.pools.engine(pool).connect() as conn:
            result = await conn.execute(select(SNAPSHOT).where(SNAPSHOT.c.day >= since).order_by(SNAPSHOT.c.day))
            return _rows(result)
    except DBAPIError:            # no snapshot yet (the table is made by the first one): no history, nothing wrong
        return []


async def j_databases(*, connectors: ConnectorRegistry, settings: Any = None, history_days: int = 90, **_: object) -> dict[str, Any]:
    """The platform's databases now: each one read (side by side), its growth from the snapshots, the jobs of the last
    days, and the findings. A database that cannot be read is said and the others are still read."""
    databases = postgres_databases(connectors)
    pool = _jobs_pool(settings)
    own = framework_pools(settings)
    for d in databases:
        d["framework"] = any(p in own for p in d["pools"])

    async def one(d: dict[str, Any]) -> dict[str, Any]:
        error = ""
        for p in d["pools"]:                    # the first pool that answers reads it
            try:
                return {**d, "read_by": p, "reading": await read_database(connectors, p)}
            except Exception as exc:  # noqa: BLE001 — one database failing must not hide the others
                error = str(getattr(exc, "orig", exc)).splitlines()[0][:300]
        return {**d, "error": error}

    read, history, jobs = await asyncio.gather(
        asyncio.gather(*(one(d) for d in databases)),
        _history(connectors, pool, history_days),
        _safe_jobs(connectors, pool),
    )
    for d in read:
        mine = [h for h in history if (h.get("host") or "", int(h.get("port") or 0), h.get("database") or "") == (d["host"], d["port"], d["database"])]
        d["history"] = [{"day": h["day"], "size_bytes": h.get("size_bytes"), "dead_rows": h.get("dead_rows"), "connections": h.get("connections")} for h in mine]
        d["growth"] = growth(mine, (d.get("reading") or {}).get("size_bytes"))
    if jobs:
        names = job_names(settings)
        for j in jobs.get("failing") or []:
            j["label"], j["label_fr"] = names.get(j["job_id"], (None, None))
    ok = [d["reading"] for d in read if d.get("reading")]
    figures = {
        "databases": len(read), "read": len(ok),
        "size_bytes": sum(r.get("size_bytes") or 0 for r in ok),
        "tables": sum(r.get("tables") or 0 for r in ok),
        "connections": max((r.get("server_connections") or 0 for r in ok), default=0),
        "max_connections": max((r.get("max_connections") or 0 for r in ok), default=0),
        "snapshots": len({h["day"] for h in history}),
    }
    return {"databases": read, "jobs": jobs, "figures": figures, "findings": analyse(read, jobs)}


async def _safe_jobs(connectors: ConnectorRegistry, pool: str) -> dict[str, Any] | None:
    try:
        return await jobs_summary(connectors, pool)
    except Exception:  # noqa: BLE001 — the databases are still read when the job history is not
        return None


async def j_snapshot(*, connectors: ConnectorRegistry, settings: Any = None, keep_days: int = KEEP_DAYS, **_: object) -> int:
    """Keep today's line for each database (size, tables, rows, dead rows, connections) in ``nomaflow_db_snapshot``,
    in the jobs' database; run again the same day, it replaces the day's line. Lines older than *keep_days* go.
    Returns the lines written."""
    pool = _jobs_pool(settings)
    engine = connectors.pools.engine(pool)
    async with engine.begin() as conn:
        await conn.run_sync(lambda sync: _meta.create_all(sync, tables=[SNAPSHOT]))
    today, now = datetime.now(UTC).date(), datetime.now(UTC)
    lines: list[dict[str, Any]] = []
    for d in postgres_databases(connectors):
        for p in d["pools"]:
            try:
                r = await read_database(connectors, p)
            except Exception as exc:  # noqa: BLE001 — a database that does not answer has no line today
                _log.warning("liberty.databases: %s not read through pool %r for the snapshot (%s)", d["database"], p, str(exc).splitlines()[0][:200])
                continue
            lines.append({"day": today, "host": d["host"], "port": d["port"], "database": d["database"], "pools": ", ".join(d["pools"])[:500],
                          "size_bytes": r.get("size_bytes"), "tables": r.get("tables"), "live_rows": r.get("live_rows"),
                          "dead_rows": r.get("dead_rows"), "connections": r.get("connections"), "taken_at": now})
            break
    async with engine.begin() as conn:
        for line in lines:
            await conn.execute(delete(SNAPSHOT).where(and_(SNAPSHOT.c.day == today, SNAPSHOT.c.host == line["host"],
                                                         SNAPSHOT.c.port == line["port"], SNAPSHOT.c.database == line["database"])))
        if lines:
            await conn.execute(SNAPSHOT.insert(), lines)
        await conn.execute(delete(SNAPSHOT).where(SNAPSHOT.c.day < today - timedelta(days=keep_days)))
    return len(lines)
