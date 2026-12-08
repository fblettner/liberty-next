"""``liberty.databases`` — the platform's PostgreSQL databases read as an analysis, and their daily snapshot.

* every PostgreSQL pool is found, pools pointing at the same database are one database, other pools are left out;
* the rules: autovacuum behind or off, a table never analysed, an old transaction, the connections, the growth, the
  jobs that failed — and a database with nothing to flag says so;
* the snapshot keeps one line per database and day (run again, it replaces the day's line) and drops the old ones;
  the jobs summary counts the runs by state. Both on SQLite: nothing here needs a live Postgres.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from liberty import databases as m
from liberty.connectors.config import PoolConfig
from liberty.connectors.db import PoolRegistry

PG = "postgresql+asyncpg://u@{host}:5432/{db}"


def _registry(pools: dict[str, str]) -> SimpleNamespace:
    dialect = {n: ("postgresql" if u.startswith("postgresql") else "oracle" if u.startswith("oracle") else "sqlite") for n, u in pools.items()}
    return SimpleNamespace(pools=PoolRegistry({n: PoolConfig(url=u, dialect=dialect[n]) for n, u in pools.items()}))


def test_postgres_databases_are_found_once() -> None:
    reg = _registry({"default": PG.format(host="pg", db="liberty"), "nomasx1": PG.format(host="pg", db="nomasx1"),
                     "nomasx1_ro": PG.format(host="pg", db="nomasx1"), "jdedwards": "oracle+oracledb://u@ora:1521/?service_name=JDE",
                     "jde_ais": "https://ais.example:9200"})
    found = m.postgres_databases(reg)
    assert [(d["database"], d["pools"]) for d in found] == [("liberty", ["default"]), ("nomasx1", ["nomasx1", "nomasx1_ro"])]


def _db(**reading) -> dict:
    base = {"autovacuum": "on", "behind": [], "xid_age": 1000, "oldest_transaction_s": None, "long_queries": 0,
            "max_connections": 100, "server_connections": 10, "blks_hit": 0, "blks_read": 0, "cache_hit": None}
    return {"database": "nomasx1", "pools": ["nomasx1"], "reading": {**base, **reading}, "growth": None}


def test_a_quiet_database_says_so() -> None:
    assert [f["code"] for f in m.analyse([_db()])] == ["database_ok"]


def test_the_rules() -> None:
    d = _db(autovacuum="off", oldest_transaction_s=7200, server_connections=90, xid_age=1_200_000_000,
            blks_hit=90_000, blks_read=20_000, cache_hit=0.818,
            behind=[{"schema": "public", "name": "jde_xref_uses", "dead_rows": 400_000, "live_rows": 1_000_000, "last_vacuum": None},
                    {"schema": "public", "name": "license_jde_out", "dead_rows": 0, "live_rows": 50_000}])
    d["growth"] = {"since": "2026-10-29", "before": 100, "now": 200, "share": 1.0}
    codes = [(f["level"], f["code"]) for f in m.analyse([d, {"database": "nomajde", "pools": ["nomajde"], "error": "connection refused"}])]
    assert ("warn", "autovacuum_off") in codes and ("warn", "vacuum_behind") in codes and ("info", "never_analyzed") in codes
    assert ("warn", "old_transaction") in codes and ("warn", "connections") in codes and ("warn", "xid_age") in codes
    assert ("info", "cache_hit") in codes and ("info", "growth") in codes and ("warn", "not_read") in codes
    assert ("ok", "database_ok") not in codes
    assert [lvl for lvl, _c in codes] == sorted((lvl for lvl, _c in codes), key=["warn", "info", "ok"].index)


def test_the_connections_are_said_once_per_server_and_the_hidden_sessions_are_said() -> None:
    a = {**_db(server_connections=90, hidden_sessions=3), "host": "pg", "port": 5432}
    b = {**_db(server_connections=90), "database": "nomajde", "host": "pg", "port": 5432}
    c = {**_db(server_connections=95), "database": "other", "host": "pg2", "port": 5432}
    found = m.analyse([a, b, c])
    conns = [f["database"] for f in found if f["code"] == "connections"]
    assert conns == ["nomasx1, nomajde", "other"]                                                   # one per server, its databases named
    assert [(f["database"], f["n"]) for f in found if f["code"] == "hidden_sessions"] == [("nomasx1", 3)]


def test_growth_compares_with_the_first_snapshot_of_the_window() -> None:
    today = date(2026, 11, 28)
    history = [{"day": "2026-10-01", "size_bytes": 50}, {"day": "2026-11-01", "size_bytes": 100}, {"day": "2026-11-20", "size_bytes": 150}]
    assert m.growth(history, 200, today=today) == {"since": "2026-11-01", "days": 27, "before": 100, "now": 200, "share": 1.0}
    assert m.growth([{"day": "2026-11-23", "size_bytes": 100}], 150, today=today)["days"] == 5              # a shorter history: its own span
    assert m.growth([], 200, today=today) is None
    assert m.growth([{"day": "2026-11-28", "size_bytes": 190}], 200, today=today) is None       # today's own line is not a "before"


# The SQLite registries opened by the tests, closed after each test (a connection left open is one the SQLite driver
# warns about when it is collected).
_REGISTRIES: list = []


@pytest.fixture(autouse=True)
def _close_pools():
    yield
    while _REGISTRIES:
        asyncio.run(_REGISTRIES.pop().dispose())


def _sqlite(tmp_path) -> tuple[SimpleNamespace, SimpleNamespace]:
    reg = SimpleNamespace(pools=PoolRegistry({"default": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path}/jobs.db", dialect="sqlite")}))
    _REGISTRIES.append(reg.pools)
    return reg, SimpleNamespace(jobs=SimpleNamespace(pool="default"))


def test_the_jobs_summary(tmp_path) -> None:
    reg, _settings = _sqlite(tmp_path)
    now = datetime.now(UTC)

    async def go():
        async with reg.pools.engine("default").begin() as conn:
            await conn.execute(text("CREATE TABLE nomaflow_job_runs (id TEXT, job_id TEXT, state TEXT, started_at TIMESTAMP)"))
            for i, (job, state, ago) in enumerate([("a", "SUCCEEDED", 1), ("a", "FAILED", 2), ("a", "FAILED", 3), ("b", "SUCCEEDED", 1),
                                                   ("b", "MISSED", 1), ("c", "FAILED", 90)]):
                await conn.execute(text("INSERT INTO nomaflow_job_runs VALUES (:i, :j, :s, :t)"), {"i": str(i), "j": job, "s": state, "t": now - timedelta(days=ago)})
        return await m.jobs_summary(reg, "default")

    s = asyncio.run(go())
    assert s["runs"] == 5 and s["jobs"] == 2 and s["missed"] == 1
    assert s["failing"] == [{"job_id": "a", "failed": 2, "runs": 3}]                              # c failed 90 days ago: not in the window


def test_the_snapshot_keeps_one_line_a_day(tmp_path, monkeypatch) -> None:
    reg, settings = _sqlite(tmp_path)
    reg.pools._configs["nomasx1"] = PoolConfig(url=PG.format(host="pg", db="nomasx1"), dialect="postgresql")
    sizes = iter([1000, 1200])

    async def reading(_connectors, pool):
        return {"size_bytes": next(sizes), "tables": 3, "live_rows": 10, "dead_rows": 1, "connections": 2}

    monkeypatch.setattr(m, "read_database", reading)

    async def go():
        async with reg.pools.engine("default").begin() as conn:
            await conn.run_sync(lambda sync: m._meta.create_all(sync, tables=[m.SNAPSHOT]))
            await conn.execute(m.SNAPSHOT.insert(), [{"day": date(2020, 1, 1), "host": "pg", "port": 5432, "database": "nomasx1", "size_bytes": 1}])
        assert await m.j_snapshot(connectors=reg, settings=settings) == 1
        assert await m.j_snapshot(connectors=reg, settings=settings) == 1                        # the same day: replaced
        async with reg.pools.engine("default").connect() as conn:
            return (await conn.execute(text("SELECT day, database, size_bytes FROM nomaflow_db_snapshot"))).all()

    rows = asyncio.run(go())
    assert len(rows) == 1 and rows[0][1] == "nomasx1" and rows[0][2] == 1200                       # 2020's line is beyond KEEP_DAYS


def test_the_snapshot_is_a_builtin_job_of_every_installation() -> None:
    """The page's growth comes from a daily line per database: the framework's own job, licensed or not."""
    from liberty.jobs.builtin import DATABASES_JOB_ID, builtin_jobs

    jobs = {j.id: j for j in builtin_jobs(SimpleNamespace(license=SimpleNamespace(key="", usage_url="")))}
    assert jobs[DATABASES_JOB_ID].steps[0].callable == "liberty.databases:j_snapshot"
    assert jobs[DATABASES_JOB_ID].active_schedules()
