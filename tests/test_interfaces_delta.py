"""Interfaces read in full or in delta (liberty.etl.interfaces ``load`` / ``delta``, the watermark of liberty.etl.marks),
the target's rows no longer in the source kept, deleted or flagged (``missing``), a source table through a database link
(``#DBLINK.<KEY>#``), ``{{TODAY}}`` / ``{{SINCE}}`` bound in a SQL source. SQLite source, target and watermark pool."""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import text

from liberty.connectors.config import ConnectorsFile, PoolConfig
from liberty.connectors.registry import ConnectorRegistry
from liberty.etl import interfaces as itf
from liberty.etl.marks import MarkStore

# F03B11-like rows: document, amount, last update date (JD Edwards Julian CYYDDD) and time (HHMMSS)
ROWS = [(1, 10, 126333, 93000),      # 2026-11-29 09:30:00
        (2, 20, 126333, 103000),     # 2026-11-29 10:30:00
        (3, 30, 126334, 10000),      # 2026-11-30 01:00:00
        (4, 40, 126332, 235959)]     # 2026-11-28 23:59:59


@pytest.fixture
def reg(tmp_path):
    r = ConnectorRegistry(ConnectorsFile(pools={
        "src": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'src.db'}", dblinks={"DTA": "@JDEPROD", "CTL": ""}),
        "dst": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'dst.db'}"),
        "default": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'fw.db'}"),     # the watermarks' pool
    }))

    async def seed():
        async with r.pools.engine("src").begin() as c:
            await c.execute(text("CREATE TABLE f03b11 (rpdoc INTEGER, rpag INTEGER, rpupmj INTEGER, rpupmt INTEGER)"))
            await c.execute(text("INSERT INTO f03b11 VALUES (:d, :a, :j, :t)"), [dict(zip("dajt", row, strict=True)) for row in ROWS])
            await c.execute(text("CREATE TABLE stamped (id INTEGER, changed TIMESTAMP, day DATE)"))
            await c.execute(text("INSERT INTO stamped VALUES (1, '2026-11-29 09:30:00', '2026-11-28'), (2, '2026-11-29 10:30:00', '2026-11-29'),"
                                 " (3, '2026-11-30 01:00:00', '2026-11-30')"))
    asyncio.run(seed())
    yield r
    asyncio.run(r.aclose())


def _iface(**over) -> itf.Interface:
    body = {"source": {"pool": "src", "table": "f03b11"},
            "target": {"pool": "dst", "table": "f03b11", "mode": "merge", "keys": ["rpdoc"], "create": True},
            "load": "delta", "delta": {"column": "rpupmj", "kind": "jdedate", "time_column": "rpupmt"}}
    for k, v in over.items():
        body[k] = {**body[k], **v} if isinstance(v, dict) and isinstance(body.get(k), dict) else v
    return itf.Interface.model_validate(body)


async def _sql(r, pool: str, sql: str, params: dict | None = None) -> list[tuple]:
    async with r.pools.engine(pool).begin() as c:
        res = await c.execute(text(sql), params or {})
        return [tuple(x) for x in res.all()] if res.returns_rows else []


def _mark(r, name: str, at: datetime) -> None:
    asyncio.run(MarkStore(r.pools, "default").put(name, at, load="delta", read=0, written=0))


def test_a_delta_reads_the_rows_changed_since_its_last_run_jde_date_and_time(reg) -> None:
    iface = _iface()
    # first run: no watermark — every row, and the watermark is this run's start
    before = datetime.now().replace(microsecond=0)
    done = asyncio.run(itf.run(reg, iface, name="ar"))
    assert (done["read"], done["load"], done["since"]) == (4, "full", None)
    kept = asyncio.run(MarkStore.of(reg).get("ar"))
    assert kept["mark"] >= before and kept["load"] == "full" and done["mark"] == kept["mark"].isoformat(sep=" ")
    # the watermark at 2026-11-29 10:00: the rows of that day changed from 10:00 on, and those of the days after
    _mark(reg, "ar", datetime(2026, 11, 29, 10, 0))
    asyncio.run(_sql(reg, "src", "UPDATE f03b11 SET rpag = rpag + 1"))
    done = asyncio.run(itf.run(reg, iface, name="ar"))
    assert (done["read"], done["written"], done["load"], done["since"]) == (2, 2, "delta", "2026-11-29 10:00:00")
    assert asyncio.run(_sql(reg, "dst", "SELECT rpdoc, rpag FROM f03b11 ORDER BY rpdoc")) == [(1, 10), (2, 21), (3, 31), (4, 40)]
    assert asyncio.run(MarkStore.of(reg).get("ar"))["mark"] >= before                 # moved on to this run's start
    sql, binds = itf.source_statement(iface, datetime(2026, 11, 29, 10, 0))
    assert sql == ("SELECT * FROM f03b11 t WHERE (t.rpupmj > :liberty_since_day OR (t.rpupmj = :liberty_since_day "
                   "AND t.rpupmt >= :liberty_since_time))")
    assert binds == {"liberty_since_day": 126333, "liberty_since_time": 100000}


def test_the_overlap_reads_a_little_before_and_full_resets_the_watermark(reg) -> None:
    iface = _iface(delta={"overlap_minutes": 60})
    _mark(reg, "ar", datetime(2026, 11, 29, 10, 0))
    done = asyncio.run(itf.run(reg, iface, name="ar"))
    assert (done["read"], done["since"]) == (3, "2026-11-29 09:00:00")              # 09:30 too
    # a full run (Run full now, a step's full = true): every row, the watermark set anew
    _mark(reg, "ar", datetime(2026, 11, 29, 10, 0))
    done = asyncio.run(itf.run(reg, iface, name="ar", full=True))
    assert (done["read"], done["load"], done["since"]) == (4, "full", None)
    assert asyncio.run(MarkStore.of(reg).get("ar"))["mark"].date() == date.today()


def test_a_date_or_a_timestamp_and_a_query_source(reg) -> None:
    """A timestamp is compared with the watermark itself, a date with its day; a query is wrapped to say it."""
    target = {"pool": "dst", "table": "stamped", "mode": "merge", "keys": ["id"], "create": True}
    ts = itf.Interface.model_validate({"source": {"pool": "src", "kind": "query", "query": "SELECT id, changed FROM stamped;"}, "target": target,
                                       "load": "delta", "delta": {"column": "changed", "kind": "timestamp"}})
    _mark(reg, "ts", datetime(2026, 11, 29, 10, 0))
    assert asyncio.run(itf.run(reg, ts, name="ts"))["read"] == 2
    assert itf.source_statement(ts, datetime(2026, 11, 29, 10, 0))[0] == "SELECT * FROM (SELECT id, changed FROM stamped) lib_delta WHERE changed >= :liberty_since"
    day = _iface(source={"table": "stamped"}, target=target, delta={"column": "t.day", "kind": "date", "time_column": None})
    _mark(reg, "day", datetime(2026, 11, 29, 10, 0))
    assert asyncio.run(itf.run(reg, day, name="day"))["read"] == 2                  # the whole day of the watermark
    # the preview of a delta reads as its next run does, and says from when
    p = asyncio.run(itf.preview(reg, day, name="day"))
    assert p["load"] == "delta" and p["binds"] == {"liberty_since_date": p["since"][:10]} and "t.day >= :liberty_since_date" in p["sql"]


def test_what_a_delta_or_a_removal_cannot_be_is_said() -> None:
    target = {"pool": "dst", "table": "x", "mode": "merge", "keys": ["id"]}
    for body, said in [
        ({"target": {**target, "mode": "replace"}}, "never 'replace'"),
        ({"target": {**target, "mode": "recreate"}}, "never 'recreate'"),
        ({"delta": None}, "names the column"),
        ({"delta": {"column": "a", "kind": "timestamp", "time_column": "b"}}, "no time column"),
        ({"delta": {"column": "a; DROP TABLE x"}}, "a column's name"),
        ({"source": {"pool": "src", "kind": "query", "query": "SELECT 1"}, "delta": {"column": "t.a"}}, "no t."),
        ({"source": {"kind": "api", "connector": "c", "endpoint": "e"}, "delta": None}, "through {{SINCE}}"),
        ({"source": {"kind": "api", "connector": "c", "endpoint": "e", "params": {"FROM": "{{SINCE}}"}}, "delta": {"column": "a"}}, "no delta column"),
        ({"target": {**target, "mode": "append", "missing": "delete"}, "load": "full", "delta": None}, "needs the merge"),
        ({"target": {**target, "missing": "flag", "missing_column": "x; DROP"}}, "a column's name"),
    ]:
        full = {"source": {"pool": "src", "table": "t"}, "target": target, "load": "delta", **body}
        with pytest.raises(ValueError, match=said.replace("{", r"\{").replace("}", r"\}")):
            itf.Interface.model_validate(full)
    # a delta that says {{SINCE}} in its own condition needs no column; an API one with {{SINCE}} in a parameter
    itf.Interface.model_validate({"source": {"pool": "src", "table": "t", "filter": "t.d >= {{SINCE}}"}, "target": target, "load": "delta"})
    itf.Interface.model_validate({"source": {"kind": "api", "connector": "c", "endpoint": "e", "params": {"FROM": "{{SINCE}}"}}, "target": target, "load": "delta"})


def test_the_rows_deleted_at_the_source_are_removed_and_only_those(reg) -> None:
    mirror = _iface(load="full", delta=None, target={"missing": "delete"})
    assert asyncio.run(itf.run(reg, mirror, name="mirror"))["written"] == 4
    asyncio.run(_sql(reg, "src", "DELETE FROM f03b11 WHERE rpdoc IN (2, 4)"))
    asyncio.run(_sql(reg, "src", "UPDATE f03b11 SET rpag = 99 WHERE rpdoc = 1"))
    done = asyncio.run(itf.run(reg, mirror, name="mirror"))
    assert (done["read"], done["written"], done["deleted"]) == (2, 2, 2)
    assert asyncio.run(_sql(reg, "dst", "SELECT rpdoc, rpag FROM f03b11 ORDER BY rpdoc")) == [(1, 99), (3, 30)]
    # the work table of the keys is gone
    assert asyncio.run(_sql(reg, "dst", "SELECT name FROM sqlite_master WHERE name LIKE 'lib_keys_%'")) == []
    # a source that gives nothing never empties the target; a run that fails removes nothing (one transaction)
    asyncio.run(_sql(reg, "src", "DELETE FROM f03b11"))
    done = asyncio.run(itf.run(reg, mirror, name="mirror"))
    assert done["read"] == 0 and "deleted" not in done and "nothing was removed" in done["note"]
    assert len(asyncio.run(_sql(reg, "dst", "SELECT * FROM f03b11"))) == 2
    asyncio.run(_sql(reg, "src", "INSERT INTO f03b11 VALUES (1, 5, 0, 0), (7, 70, 0, 0)"))
    bad = mirror.model_copy(update={"mapping": [itf.MapDef(target="rpdoc", source="rpdoc"), itf.MapDef(target="rpag", source="rpag", rule="date")]})
    with pytest.raises(itf.InterfaceError):
        asyncio.run(itf.run(reg, bad, name="mirror"))
    assert asyncio.run(_sql(reg, "dst", "SELECT rpdoc, rpag FROM f03b11 ORDER BY rpdoc")) == [(1, 99), (3, 30)]
    assert asyncio.run(_sql(reg, "dst", "SELECT name FROM sqlite_master WHERE name LIKE 'lib_keys_%'")) == []


def test_a_source_table_through_a_database_link(reg) -> None:
    """``#DBLINK.<KEY>#`` after a table's name: the source pool's link (``@JDEPROD``); a key it leaves blank or does not
    map is dropped (the table read locally); a target never goes through a link; the name check takes ``@LINK``."""
    class Pools:
        def names(self): return ["jde", "lib"]
        def schemas(self, name): return {"DTA": "PRODDTA", "CTL": "PRODCTL"}
        def dblinks(self, name): return {"DTA": "@JDEPROD", "CTL": "", "BAD": "x; DROP"}

    class Reg:
        pools = Pools()

    iface = itf.Interface.model_validate({
        "source": {"pool": "jde", "table": "#SCHEMA.DTA#.F03B11#DBLINK.DTA#",
                   "joins": [{"table": "#SCHEMA.CTL#.F0005#DBLINK.CTL#", "alias": "u", "on": ["u.DRKY = t.RPDCT"]}],
                   "filter": "t.RPAN8 IN (SELECT ABAN8 FROM #SCHEMA.DTA#.F0101#DBLINK.DTA#)"},
        "target": {"pool": "lib", "table": "f03b11"}})
    placed = itf.placed(Reg(), iface)
    assert placed.source.table == "PRODDTA.F03B11@JDEPROD" and placed.source.joins[0].table == "PRODCTL.F0005"
    assert "PRODDTA.F0101@JDEPROD" in placed.source.filter
    assert itf.source_sql(placed.source).startswith("SELECT * FROM PRODDTA.F03B11@JDEPROD t JOIN PRODCTL.F0005 u")
    with pytest.raises(itf.InterfaceError, match="bare DB-link"):
        itf.placed(Reg(), iface.model_copy(update={"source": iface.source.model_copy(update={"table": "F03B11#DBLINK.BAD#"})}))
    for target in ("f03b11@JDEPROD", "f03b11#DBLINK.DTA#"):
        with pytest.raises(itf.InterfaceError, match="never written"):
            itf._checked(target, "target")
    assert itf._checked("PRODDTA.F0101@JDEPROD.WORLD", "table", link=True) == "PRODDTA.F0101@JDEPROD.WORLD"
    with pytest.raises(itf.InterfaceError, match="schema.table"):
        itf._checked("F0101 t; DROP TABLE x", "table", link=True)
    # on a real pool: the source pool's links (SQLite has none — a blank one reads locally)
    local = _iface(source={"table": "f03b11#DBLINK.CTL#"}, load="full", delta=None)
    assert itf.placed(reg, local).source.table == "f03b11"
    assert asyncio.run(itf.run(reg, local, name="local"))["read"] == 4


def test_relative_days_and_the_watermark_are_bound_in_a_sql_source(reg) -> None:
    sql, binds = itf.bound("SELECT * FROM t WHERE d >= {{TODAY-7}} AND d < '{{ today + 1 }}' AND u >= {{SINCE}}", today=date(2026, 12, 2))
    assert sql == "SELECT * FROM t WHERE d >= :liberty_today_m7 AND d < :liberty_today_p1 AND u >= :liberty_since"
    assert binds == {"liberty_today_m7": date(2026, 11, 25), "liberty_today_p1": date(2026, 12, 3), "liberty_since": itf.EPOCH}
    # a condition on the day, on a real source; {{SINCE}} in a delta's own condition is its watermark
    today = _iface(source={"table": "stamped", "filter": "t.day >= {{TODAY-10000}}"}, target={"table": "stamped", "keys": ["id"]},
                   load="full", delta=None)
    assert asyncio.run(itf.run(reg, today, name="today"))["read"] == 3
    since = _iface(source={"table": "stamped", "filter": "t.changed >= {{SINCE}}"}, target={"table": "stamped2", "keys": ["id"]}, delta=None)
    _mark(reg, "since", datetime(2026, 11, 29, 10, 0))
    done = asyncio.run(itf.run(reg, since, name="since"))
    assert (done["read"], done["load"]) == (2, "delta")
    # a query source too, and the columns the studio offers (read with the tokens bound)
    q = _iface(source={"kind": "query", "query": "SELECT id FROM stamped WHERE day <= {{TODAY}}"}, load="full", delta=None)
    assert asyncio.run(itf.source_columns(reg, q)) == ["id"]


def test_a_job_step_may_read_a_delta_in_full(reg, tmp_path) -> None:
    from types import SimpleNamespace

    import tomli_w

    from liberty.jobs import ManualTrigger, RunContext
    from liberty.jobs.schema import Step
    from liberty.jobs.steps.interface_step import InterfaceStepExecutor

    path = tmp_path / "interfaces.toml"
    path.write_text(tomli_w.dumps({"interfaces": {"ar": _iface().model_dump(exclude_defaults=True, exclude_none=True)}}))
    executor = InterfaceStepExecutor(reg, settings=SimpleNamespace(interfaces=SimpleNamespace(config_path=path)))
    ctx = RunContext(run_id="r1", job_id="j1", trigger=ManualTrigger(triggered_by="tests"))
    _mark(reg, "ar", datetime(2026, 11, 29, 10, 0))
    delta = asyncio.run(executor.execute(Step.model_validate({"type": "interface", "name": "nightly", "interface": "ar"}), ctx))
    assert delta.rows_affected == 2 and "(delta since 2026-11-29 10:00:00)" in delta.log_excerpt
    full = asyncio.run(executor.execute(Step.model_validate({"type": "interface", "name": "weekly", "interface": "ar", "full": True}), ctx))
    assert full.rows_affected == 4 and "(full)" in full.log_excerpt and full.extras["load"] == "full"


def test_the_api_source_reads_since_its_watermark(reg) -> None:
    """``{{SINCE}}`` in an API source's parameter: 1900-01-01 on its first run (everything), the watermark's day after."""
    assert itf.dated("{{SINCE}}") == "1900-01-01"
    assert itf.dated("from {{SINCE}}", since=datetime(2026, 11, 29, 22, 15)) == "from 2026-11-29"
    assert itf.dated("{{SINCE-1}}", since=datetime(2026, 11, 29, 22, 15)) == "2026-11-28"


def test_the_studio_runs_full_and_shows_the_watermarks(tmp_path) -> None:
    from fastapi.testclient import TestClient
    from _apps import superuser_app

    app = superuser_app(tmp_path)
    with TestClient(app) as client:
        tok = client.post("/auth/login", json={"username": "admin", "password": "adminpw"}).json()["access_token"]
        admin = {"Authorization": f"Bearer {tok}"}
        client.post("/admin/config/tables/apply", headers=admin, json={"connector": "myapp", "table": {"name": "docs", "structure": {
            "columns": [{"name": "id", "type": "integer", "key": True}, {"name": "upmj", "type": "integer"}, {"name": "upmt", "type": "integer"}]}}})
        client.post("/admin/config/tables/load", headers=admin, data={"connector": "myapp", "table": "docs"},
                    files={"file": ("d.csv", b"id;upmj;upmt\n1;126333;93000\n2;126334;10000\n", "text/csv")})
        iface = {"label": "Docs", "source": {"pool": "default", "table": "docs"}, "load": "delta",
                 "delta": {"column": "upmj", "kind": "jdedate", "time_column": "upmt"},
                 "target": {"pool": "default", "table": "docs_copy", "mode": "merge", "keys": ["id"], "create": True}}
        assert client.put("/admin/config/interfaces/parsed", json={"interfaces": {"docs": iface}}, headers=admin).status_code == 200
        assert client.get("/admin/config/interfaces/parsed", headers=admin).json()["interfaces"]["docs"]["delta"]["kind"] == "jdedate"
        assert client.get("/admin/interfaces/marks", headers=admin).json()["marks"] == {}
        first = client.post("/admin/interfaces/run", json={"id": "docs"}, headers=admin).json()
        assert (first["read"], first["load"]) == (2, "full"), first
        marks = client.get("/admin/interfaces/marks", headers=admin).json()["marks"]
        assert marks["docs"]["load"] == "full" and marks["docs"]["read"] == 2 and marks["docs"]["mark"].startswith(date.today().isoformat())
        assert client.post("/admin/interfaces/run", json={"id": "docs"}, headers=admin).json()["load"] == "delta"
        again = client.post("/admin/interfaces/run", json={"id": "docs", "full": True}, headers=admin).json()
        assert (again["read"], again["load"]) == (2, "full")
        p = client.post("/admin/interfaces/preview", json={"id": "docs", "interface": iface}, headers=admin).json()
        assert p["load"] == "delta" and set(p["binds"]) == {"liberty_since_day", "liberty_since_time"} and p["rows"] == []
        assert client.get("/admin/interfaces/marks", headers=_reader(client)).status_code == 403


def _reader(client) -> dict:
    tok = client.post("/auth/login", json={"username": "reader", "password": "readerpw"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_the_watermark_is_kept_in_its_own_table(reg) -> None:
    store = MarkStore.of(reg)
    asyncio.run(store.put("a", datetime(2026, 1, 1, 8, 0), load="delta", read=5, written=4))
    asyncio.run(store.put("a", datetime(2026, 1, 2, 8, 0), load="delta", read=1, written=1))
    assert asyncio.run(store.get("a"))["mark"] == datetime(2026, 1, 2, 8, 0) and asyncio.run(store.get("b")) is None
    assert set(asyncio.run(store.all())) == {"a"}
    with pytest.raises(LookupError, match="no pool 'nowhere'"):
        asyncio.run(MarkStore(reg.pools, "nowhere").get("a"))
    assert timedelta(0) <= datetime.now() - asyncio.run(store.all())["a"]["at"] < timedelta(minutes=1)


def test_the_rows_no_longer_in_the_source_kept_or_flagged(reg) -> None:
    """``missing``: kept (the default — a source purged, the target keeps its rows), or flagged — the date-time column
    added when the target lacks it, set once to the moment the row went, emptied when the row comes back."""
    kept = _iface(load="full", delta=None)
    assert kept.target.missing == "keep"
    assert itf.Interface.model_validate({**kept.model_dump(), "target": {**kept.target.model_dump(exclude={"missing"}), "delete_missing": True}}).target.missing == "delete"
    asyncio.run(itf.run(reg, kept, name="kept"))
    asyncio.run(_sql(reg, "src", "DELETE FROM f03b11 WHERE rpdoc = 2"))
    done = asyncio.run(itf.run(reg, kept, name="kept"))
    assert "deleted" not in done and "flagged" not in done
    assert len(asyncio.run(_sql(reg, "dst", "SELECT * FROM f03b11"))) == 4                     # purged at the source, kept here

    flag = _iface(load="full", delta=None, target={"missing": "flag", "table": "flagged"})
    assert asyncio.run(itf.run(reg, flag, name="flag"))["written"] == 3                         # made with its flag column
    asyncio.run(_sql(reg, "src", "DELETE FROM f03b11 WHERE rpdoc = 3"))
    done = asyncio.run(itf.run(reg, flag, name="flag"))
    assert (done["read"], done["flagged"]) == (2, 1) and "deleted" not in done
    rows = asyncio.run(_sql(reg, "dst", "SELECT rpdoc, deleted_at FROM flagged ORDER BY rpdoc"))
    assert [(d, at is not None) for d, at in rows] == [(1, False), (3, True), (4, False)]
    first = rows[1][1]
    assert asyncio.run(itf.run(reg, flag, name="flag"))["flagged"] == 0                        # flagged once: its moment kept
    assert asyncio.run(_sql(reg, "dst", "SELECT deleted_at FROM flagged WHERE rpdoc = 3")) == [(first,)]
    asyncio.run(_sql(reg, "src", "INSERT INTO f03b11 VALUES (3, 33, 126334, 10000)"))
    asyncio.run(itf.run(reg, flag, name="flag"))
    assert asyncio.run(_sql(reg, "dst", "SELECT rpag, deleted_at FROM flagged WHERE rpdoc = 3")) == [(33, None)]   # back: no flag

    # a target that lacks the column, not created by the interface: said, nothing written
    asyncio.run(_sql(reg, "dst", "CREATE TABLE bare (rpdoc INTEGER, rpag INTEGER, rpupmj INTEGER, rpupmt INTEGER)"))
    with pytest.raises(itf.InterfaceError, match="no column deleted_at"):
        asyncio.run(itf.run(reg, _iface(load="full", delta=None, target={"missing": "flag", "table": "bare", "create": False}), name="bare"))


def test_the_rows_gone_checked_among_the_interfaces_own_rows_and_flagged_as_a_julian_date(reg) -> None:
    """``missing_where``: a table that also holds rows typed by hand (or another environment's) — only the rows the
    condition names are checked; ``missing_kind = "jdedate"``: the flag is the day as JD Edwards' Julian date (a table
    that follows JD Edwards' rules has no date-time column)."""
    asyncio.run(_sql(reg, "dst", "CREATE TABLE ref (rpdoc INTEGER, rpag INTEGER, rpupmj INTEGER, rpupmt INTEGER, origin TEXT, gone INTEGER)"))
    asyncio.run(_sql(reg, "dst", "INSERT INTO ref (rpdoc, rpag, origin) VALUES (90, 1, 'manual')"))
    iface = _iface(load="full", delta=None, mapping=[
        {"target": "rpdoc", "source": "rpdoc"}, {"target": "rpag", "source": "rpag"},
        {"target": "origin", "rule": "constant", "args": {"value": "jde"}}],
        target={"table": "ref", "create": False, "missing": "flag", "missing_column": "gone", "missing_kind": "jdedate",
                "missing_where": "origin = 'jde'"})
    asyncio.run(itf.run(reg, iface, name="ref"))
    asyncio.run(_sql(reg, "src", "DELETE FROM f03b11 WHERE rpdoc = 2"))
    done = asyncio.run(itf.run(reg, iface, name="ref"))
    assert done["flagged"] == 1                                             # the row typed by hand is not the source's
    today = date.today()
    julian = (today.year - 1900) * 1000 + today.timetuple().tm_yday
    assert asyncio.run(_sql(reg, "dst", "SELECT rpdoc, origin, gone FROM ref ORDER BY rpdoc")) == [
        (1, "jde", None), (2, "jde", julian), (3, "jde", None), (4, "jde", None), (90, "manual", None)]
    for bad in ("origin = 'jde'; DROP TABLE ref", "origin = :X", "1 = 1 -- all", "rpdoc IN (SELECT 1)"):
        with pytest.raises(ValueError, match="missing_where"):
            _iface(target={"missing": "delete", "missing_where": bad})


def test_a_delta_checks_the_rows_gone_on_its_full_runs_only(reg) -> None:
    """A delta does not read the rows that did not change: its own runs leave the target's other rows; its full runs (the
    first, a 'Run full now', a job step marked full) delete or flag the rows no longer in the source."""
    iface = _iface(target={"missing": "delete"})
    first = asyncio.run(itf.run(reg, iface, name="d"))
    assert first["load"] == "full" and "deleted" not in first             # the table made by this run: nothing to compare
    asyncio.run(_sql(reg, "src", "DELETE FROM f03b11 WHERE rpdoc = 4"))
    done = asyncio.run(itf.run(reg, iface, name="d"))
    assert done["load"] == "delta" and "deleted" not in done
    assert len(asyncio.run(_sql(reg, "dst", "SELECT * FROM f03b11"))) == 4
    done = asyncio.run(itf.run(reg, iface, name="d", full=True))
    assert done["load"] == "full" and done["deleted"] == 1
    assert [r[0] for r in asyncio.run(_sql(reg, "dst", "SELECT rpdoc FROM f03b11 ORDER BY rpdoc"))] == [1, 2, 3]
