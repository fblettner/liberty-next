"""Interfaces (liberty.etl.interfaces): a source read — a table and its joins, or a query —, transformed by rules,
written to a target added to, replaced or merged on keys, in one transaction. SQLite here."""
from __future__ import annotations

import asyncio
from datetime import date

import pytest
from sqlalchemy import text

from liberty.connectors.config import ConnectorsFile, PoolConfig
from liberty.connectors.registry import ConnectorRegistry
from liberty.etl import interfaces as itf


@pytest.fixture
def registry(tmp_path):
    reg = ConnectorRegistry(ConnectorsFile(pools={
        "src": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'src.db'}"),
        "dst": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'dst.db'}"),
    }))

    async def seed():
        async with reg.pools.engine("src").begin() as c:
            await c.execute(text("CREATE TABLE f0101 (aban8 INTEGER, abalph VARCHAR(40), abat1 VARCHAR(3), abupmj INTEGER)"))
            await c.execute(text("CREATE TABLE f0116 (alan8 INTEGER, alcty1 VARCHAR(25))"))
            await c.execute(text("INSERT INTO f0101 VALUES (1, ' Acme ', 'C', 126333), (2, 'Bolt', 'V', 0), (3, 'Cogs', 'E', 125001)"))
            await c.execute(text("INSERT INTO f0116 VALUES (1, 'Lyon'), (2, 'Paris')"))
    asyncio.run(seed())
    yield reg
    asyncio.run(reg.aclose())


def _iface(**over) -> itf.Interface:
    body = {
        "source": {"pool": "src", "table": "f0101", "joins": [{"table": "f0116", "alias": "a", "type": "left", "on": ["a.alan8 = t.aban8"]}],
                   "columns": ["t.aban8", "t.abalph", "t.abat1", "t.abupmj", "a.alcty1"], "filter": "t.abat1 <> 'E'"},
        "mapping": [
            {"target": "id", "source": "aban8", "type": "integer"},
            {"target": "name", "source": "abalph", "rule": "trim", "type": "text", "size": 40},
            {"target": "kind", "source": "abat1", "rule": "map", "args": {"values": {"C": "customer", "V": "supplier"}}, "type": "text"},
            {"target": "city", "source": "alcty1", "rule": "default", "args": {"value": "?"}, "type": "text"},
            {"target": "changed", "source": "abupmj", "rule": "jde_date", "type": "date"},
        ],
        "target": {"pool": "dst", "table": "partners", "mode": "append", "create": True},
    }
    for k, v in over.items():
        body[k] = {**body[k], **v} if isinstance(v, dict) else v
    return itf.Interface.model_validate(body)


async def _rows(reg) -> list[tuple]:
    async with reg.pools.engine("dst").connect() as c:
        return [tuple(r) for r in (await c.execute(text("SELECT id, name, kind, city, changed FROM partners ORDER BY id"))).all()]


def test_a_join_transformed_into_a_new_table_then_appended_replaced_merged(registry) -> None:
    assert itf.source_sql(_iface().source) == (
        "SELECT t.aban8, t.abalph, t.abat1, t.abupmj, a.alcty1 FROM f0101 t LEFT JOIN f0116 a ON (a.alan8 = t.aban8) WHERE t.abat1 <> 'E'")
    done = asyncio.run(itf.run(registry, _iface(), name="partners"))
    assert (done["read"], done["written"]) == (2, 2)
    assert asyncio.run(_rows(registry)) == [(1, "Acme", "customer", "Lyon", "2026-11-29"), (2, "Bolt", "supplier", "Paris", None)]
    asyncio.run(itf.run(registry, _iface()))                                        # append: twice the rows
    assert len(asyncio.run(_rows(registry))) == 4
    asyncio.run(itf.run(registry, _iface(target={"mode": "replace"})))              # replace: as the source says
    assert len(asyncio.run(_rows(registry))) == 2
    asyncio.run(itf.run(registry, _iface(target={"mode": "merge", "keys": ["id"]}, source={"filter": None})))   # merge on id: 1, 2 replaced, 3 added
    assert [r[0] for r in asyncio.run(_rows(registry))] == [1, 2, 3]


def test_a_row_a_rule_cannot_read_stops_everything(registry) -> None:
    asyncio.run(itf.run(registry, _iface()))
    bad = _iface(target={"mode": "replace"}, mapping=[{"target": "id", "source": "aban8"}, {"target": "changed", "source": "abalph", "rule": "jde_date"}])
    with pytest.raises(itf.InterfaceError, match="abalph|Acme|changed"):
        asyncio.run(itf.run(registry, bad))
    assert len(asyncio.run(_rows(registry))) == 2                                   # the replace was rolled back


def test_preview_writes_nothing_and_a_copy_needs_no_mapping(registry) -> None:
    p = asyncio.run(itf.preview(registry, _iface()))
    assert p["columns"] == ["id", "name", "kind", "city", "changed"] and p["rows"][0]["changed"] == date(2026, 11, 29).isoformat()
    assert p["target_exists"] is False
    copy = _iface(mapping=[], source={"joins": [], "columns": ["aban8", "abalph"], "filter": None}, target={"table": "f0101_copy", "keys": []})
    assert asyncio.run(itf.run(registry, copy))["written"] == 3


def test_the_rules() -> None:
    row = {"a": " x ", "b": "Y"}
    assert itf.RULES["concat"](None, row, {"columns": ["a", "b"], "separator": "-"}) == "x-Y"
    # a blank part left out with its separator (an account without its subsidiary)
    acct = {"mcu": "  D30", "obj": "5010", "sub": " "}
    assert itf.RULES["concat"](None, acct, {"columns": ["mcu", "obj", "sub"], "separator": "."}) == "D30.5010."
    assert itf.RULES["concat"](None, acct, {"columns": ["mcu", "obj", "sub"], "separator": ".", "skip_blank": True}) == "D30.5010"
    assert itf.RULES["concat"](None, acct, {"columns": ["mcu", "obj", "sub"], "separator": ".", "skip_blank": "yes"}) == "D30.5010"
    assert itf.RULES["concat"](None, acct, {"columns": ["mcu", "obj", "sub"], "separator": ".", "skip_blank": "no"}) == "D30.5010."
    assert itf.RULES["substring"]("ABCDEF", row, {"start": 2, "length": 3}) == "BCD"
    assert str(itf.RULES["divide"](12345, row, {"decimals": 2})) == "123.45"
    assert str(itf.RULES["number"]("1 234,5", row, {"decimal": ","})) == "1234.5"
    assert itf.RULES["date"]("29/11/2026", row, {"format": "%d/%m/%Y"}) == date(2026, 11, 29)
    assert itf._jde_date(126333) == date(2026, 11, 29) and itf._jde_date(0) is None
    with pytest.raises(ValueError, match="unknown rule"):
        _iface(mapping=[{"target": "x", "source": "a", "rule": "eval"}])
    with pytest.raises(ValueError, match="names the keys"):
        _iface(target={"mode": "merge"})


def test_a_job_step_runs_an_interface_of_the_file(registry, tmp_path) -> None:
    """A nomaflow step of type ``interface`` runs the interface as interfaces.toml says it (read at each run)."""
    from types import SimpleNamespace

    import tomli_w

    from liberty.jobs import ManualTrigger, RunContext
    from liberty.jobs.schema import Step
    from liberty.jobs.steps.base import StepFailed
    from liberty.jobs.steps.interface_step import InterfaceStepExecutor

    path = tmp_path / "interfaces.toml"
    path.write_text(tomli_w.dumps({"interfaces": {"partners": _iface().model_dump(exclude_defaults=True, exclude_none=True)}}))
    executor = InterfaceStepExecutor(registry, settings=SimpleNamespace(interfaces=SimpleNamespace(config_path=path)))
    ctx = RunContext(run_id="r1", job_id="j1", trigger=ManualTrigger(triggered_by="tests"))
    result = asyncio.run(executor.execute(Step.model_validate({"type": "interface", "name": "load", "interface": "partners"}), ctx))
    assert result.rows_affected == 2 and result.extras["read"] == 2
    with pytest.raises(StepFailed, match="no interface 'ghost'"):
        asyncio.run(executor.execute(Step.model_validate({"type": "interface", "name": "x", "interface": "ghost"}), ctx))
    with pytest.raises(ValueError):
        Step.model_validate({"type": "interface", "name": "x"})                       # the interface is named


def test_the_studio_routes(tmp_path) -> None:
    """Superuser: the file saved and read back, a draft previewed, a saved one run, the pools / tables / columns."""
    from fastapi.testclient import TestClient
    from _apps import superuser_app

    app = superuser_app(tmp_path)
    conn = tmp_path / "connectors.toml"          # a connector that says what its table is: the table picker shows it
    conn.write_text(conn.read_text() + '\n[[connectors.myapp.tables]]\nname = "items"\nlabel = "Items"\ndescription = "What is sold"\n')
    with TestClient(app) as client:
        def h(user: str) -> dict:
            tok = client.post("/auth/login", json={"username": user, "password": f"{user}pw"}).json()["access_token"]
            return {"Authorization": f"Bearer {tok}"}
        admin = h("admin")
        client.post("/admin/config/tables/apply", headers=admin, json={"connector": "myapp", "table": {"name": "items", "structure": {
            "columns": [{"name": "id", "type": "integer", "key": True}, {"name": "label", "type": "text"}]}}})
        client.post("/admin/config/tables/load", headers=admin, data={"connector": "myapp", "table": "items"},
                    files={"file": ("i.csv", b"id;label\n1;a\n2;b\n", "text/csv")})
        iface = {"label": "Items copy", "source": {"pool": "default", "table": "items"},
                 "mapping": [{"target": "id", "source": "id", "type": "integer"}, {"target": "label", "source": "label", "rule": "upper"}],
                 "target": {"pool": "default", "table": "items_copy", "create": True}}
        assert client.put("/admin/config/interfaces/parsed", json={"interfaces": {"copy": iface}}, headers=h("reader")).status_code == 403
        assert client.put("/admin/config/interfaces/parsed", json={"interfaces": {"copy": iface}}, headers=admin).status_code == 200
        assert client.get("/admin/config/interfaces/parsed", headers=admin).json()["interfaces"]["copy"]["label"] == "Items copy"
        p = client.post("/admin/interfaces/preview", json={"interface": iface}, headers=admin).json()
        assert [r["label"] for r in p["rows"]] == ["A", "B"] and p["target_exists"] is False
        done = client.post("/admin/interfaces/run", json={"id": "copy"}, headers=admin).json()
        assert done["written"] == 2, done
        assert client.post("/admin/interfaces/run", json={"interface": iface}, headers=admin).status_code == 422   # a draft is saved first
        assert {"name": "default", "dialect": "sqlite", "dblinks": {}} in client.get("/admin/interfaces/pools", headers=admin).json()["pools"]
        tables = {t["name"]: t for t in client.get("/admin/interfaces/tables?pool=default", headers=admin).json()["tables"]}
        assert "items_copy" in tables and tables["items"]["label"] == "Items" and tables["items"]["description"] == "What is sold"
        cols = client.post("/admin/interfaces/source-columns", json={"interface": {**iface, "source": {"pool": "default", "table": "items",
                           "columns": ["t.id", "t.label AS name"]}}}, headers=admin).json()
        assert [c.lower() for c in cols["columns"]] == ["id", "name"], cols
        assert [c["name"] for c in client.get("/admin/interfaces/columns?pool=default&table=items", headers=admin).json()["columns"]] == ["id", "label"]
        bad = client.put("/admin/config/interfaces/parsed", json={"interfaces": {"x": {**iface, "target": {"pool": "default", "table": "t", "mode": "merge"}}}}, headers=admin)
        assert bad.status_code == 422 and "keys" in bad.json()["detail"]


def test_the_studio_previews_on_the_environment_picked(tmp_path) -> None:
    """The connectors on several pools are listed (what ``#ENVIRONMENT.<connector>#`` may stand for); a preview sent
    with ``X-Liberty-Pool`` puts that environment in the token, without it the connector's own pool."""
    import re

    from fastapi.testclient import TestClient
    from _apps import superuser_app

    app = superuser_app(tmp_path)
    conn = tmp_path / "connectors.toml"
    url = re.search(r'url = "([^"]+)"', conn.read_text()).group(1)
    conn.write_text(conn.read_text() + f'\n[pools.other]\nurl = "{url}"\n\n[connectors.multi]\ntype = "sql"\npool = "default"\npools = ["other"]\n')
    with TestClient(app) as client:
        tok = client.post("/auth/login", json={"username": "admin", "password": "adminpw"}).json()["access_token"]
        admin = {"Authorization": f"Bearer {tok}"}
        assert client.get("/admin/interfaces/environments", headers=admin).json() == {
            "connectors": [{"name": "multi", "own": "default", "environments": ["default", "other"]}]}
        iface = {"source": {"pool": "default", "kind": "query", "query": "SELECT 1 AS id"},
                 "mapping": [{"target": "id", "source": "id", "type": "integer"},
                             {"target": "env", "rule": "constant", "args": {"value": "#ENVIRONMENT.multi#"}, "type": "text", "size": 20}],
                 "target": {"pool": "default", "table": "envs", "create": True}}
        on = client.post("/admin/interfaces/preview", json={"interface": iface}, headers={**admin, "X-Liberty-Pool": "other"}).json()
        assert [r["env"] for r in on["rows"]] == ["other"], on
        own = client.post("/admin/interfaces/preview", json={"interface": iface}, headers=admin).json()
        assert [r["env"] for r in own["rows"]] == ["default"], own


def test_a_schema_token_follows_the_pool() -> None:
    """``#SCHEMA.DTA#.F0101`` read in the pool's schemas — the source's in its tables, query and filter, the target's in its
    table; a key the pool does not map is said."""
    import pytest

    class Pools:
        def names(self): return ["jde", "lib"]
        def schemas(self, name): return {"DTA": "PRODDTA", "CTL": "PRODCTL"} if name == "jde" else {"": "public"}

    class Reg:
        pools = Pools()

    iface = itf.Interface.model_validate({
        "source": {"pool": "jde", "table": "#SCHEMA.DTA#.F0101", "joins": [{"table": "#schema.ctl#.F0005", "alias": "u", "on": ["u.DRKY = t.ABAT1"]}],
                   "filter": "t.ABAN8 IN (SELECT x FROM #SCHEMA.DTA#.F0116)"},
        "target": {"pool": "lib", "table": "#SCHEMA#.partners"}})
    placed = itf.placed(Reg(), iface)
    assert placed.source.table == "PRODDTA.F0101" and placed.source.joins[0].table == "PRODCTL.F0005"
    assert "PRODDTA.F0116" in placed.source.filter and placed.target.table == "public.partners"
    assert itf.source_sql(placed.source).startswith("SELECT * FROM PRODDTA.F0101 t JOIN PRODCTL.F0005 u ON (u.DRKY = t.ABAT1)")
    with pytest.raises(itf.InterfaceError, match="SY"):
        itf.placed(Reg(), iface.model_copy(update={"source": iface.source.model_copy(update={"table": "#SCHEMA.SY#.F9860"})}))


def test_a_copy_creates_its_table_typed_by_the_rows_and_fits_each_value(registry) -> None:
    """A plain copy into a table not there yet: the numbers make numeric columns, the texts text columns; a value is
    fitted to the column it goes into (a number into a text column as its text, a text kept as read — leading spaces
    included, as a JD Edwards code right-justified)."""
    from decimal import Decimal

    from sqlalchemy import Integer, Numeric, String
    from liberty.jobs.steps.file_load import coerce_cell

    copy = _iface(source={"pool": "src", "table": "f0101"}, mapping=[], target={"pool": "dst", "table": "f0101_copy", "create": True})
    assert asyncio.run(itf.run(registry, copy))["written"] == 2      # the filter kept by _iface: abat1 <> E
    cols = {c.name: c.type for c in asyncio.run(itf._target_columns(registry.pools.engine("dst"), "f0101_copy"))}
    assert isinstance(cols["aban8"], Numeric) and isinstance(cols["abalph"], String), cols

    assert itf._fit(5, String(10), coerce_cell) == "5" and itf._fit(Decimal("12.50"), String(10), coerce_cell) == "12.50"
    assert itf._fit("   01", String(12), coerce_cell) == "   01"
    assert itf._fit(Decimal("7"), Integer(), coerce_cell) == 7 and itf._fit("42", Integer(), coerce_cell) == 42
    assert itf._fit(None, Integer(), coerce_cell) is None


def test_recreate_drops_the_table_and_makes_it_anew_never_one_that_is_owned(registry) -> None:
    """``recreate``: a table made wrong (every column text) dropped and created from the rows read; a table of Liberty's
    own is never dropped."""
    from sqlalchemy import Numeric

    async def wrong() -> None:
        async with registry.pools.engine("dst").begin() as c:
            await c.execute(text("CREATE TABLE f0101_copy (aban8 VARCHAR(4000), abalph VARCHAR(4000))"))
    asyncio.run(wrong())
    copy = _iface(source={"pool": "src", "table": "f0101"}, mapping=[], target={"pool": "dst", "table": "f0101_copy", "mode": "recreate"})
    assert asyncio.run(itf.run(registry, copy))["written"] == 2
    assert asyncio.run(itf.run(registry, copy))["written"] == 2          # again: dropped, so never twice the rows
    cols = {c.name: c.type for c in asyncio.run(itf._target_columns(registry.pools.engine("dst"), "f0101_copy"))}
    assert isinstance(cols["aban8"], Numeric) and "abupmj" in cols, cols

    async def own() -> None:
        async with registry.pools.engine("dst").begin() as c:
            await c.execute(text("CREATE TABLE ly2_users (id INTEGER)"))
    asyncio.run(own())
    with pytest.raises(itf.InterfaceError, match="never drops"):
        asyncio.run(itf.run(registry, copy.model_copy(update={"target": copy.target.model_copy(update={"table": "ly2_users"})})))


def test_an_interface_a_job_runs_is_kept_and_an_owned_table_never_recreated(tmp_path) -> None:
    """The job editors list the interfaces (their own route); deleting one a job runs is refused, naming the job; the
    mode recreate on Liberty's own table is refused at the save and at the preview."""
    from fastapi.testclient import TestClient
    from _apps import superuser_app

    app = superuser_app(tmp_path)
    (tmp_path / "jobs.toml").write_text('[[jobs]]\nid = "copy-job"\nlabel = "Copy"\n\n[[jobs.steps]]\ntype = "interface"\nname = "run"\ninterface = "copy"\n')
    with TestClient(app) as client:
        def h(user: str) -> dict:
            tok = client.post("/auth/login", json={"username": user, "password": f"{user}pw"}).json()["access_token"]
            return {"Authorization": f"Bearer {tok}"}
        admin = h("admin")
        iface = {"label": "Copy", "source": {"pool": "default", "table": "ly2_users"}, "target": {"pool": "default", "table": "users_copy", "create": True}}
        assert client.put("/admin/config/interfaces/parsed", json={"interfaces": {"copy": iface}}, headers=admin).status_code == 200
        listed = client.get("/admin/jobs/interfaces", headers=admin).json()["interfaces"]
        assert listed["copy"]["target"] == {"pool": "default", "table": "users_copy"}
        assert client.get("/admin/jobs/interfaces", headers=h("reader")).status_code == 403
        assert client.get("/admin/interfaces/usages", headers=admin).json()["usages"]["copy"] == [{"id": "copy-job", "label": "Copy"}]
        gone = client.put("/admin/config/interfaces/parsed", json={"interfaces": {}}, headers=admin)
        assert gone.status_code == 409 and "copy-job" in gone.json()["detail"]
        mine = {**iface, "target": {"pool": "default", "table": "ly2_users", "mode": "recreate"}}
        refused = client.put("/admin/config/interfaces/parsed", json={"interfaces": {"copy": iface, "x": mine}}, headers=admin)
        assert refused.status_code == 422 and "liberty" in refused.json()["detail"]
        assert client.post("/admin/interfaces/preview", json={"interface": mine}, headers=admin).status_code == 422


def test_a_tables_columns_say_their_dictionary_label(registry) -> None:
    """The Interfaces page lists a table's columns with their label: the dictionary entry named like the column, else —
    on a connector with a data-item prefix (JD Edwards) — like the column minus its prefix; the application's section
    first, then the section of a connector that reads the pool. Unknown columns have none."""
    from liberty.connectors.dictionary import DictionaryFile
    from liberty.web.admin.interfaces import column_labels

    cfg = ConnectorsFile.model_validate({
        "pools": {"src": {"url": "sqlite+aiosqlite://"}, "dst": {"url": "sqlite+aiosqlite://"}},
        "connectors": {"jde": {"type": "sql", "pool": "src", "dd_prefix": 2}, "other": {"type": "sql", "pool": "dst"}},
    })
    dictionary = DictionaryFile.model_validate({
        "entries": {"UPMJ": {"label": "Date Updated", "l": {"fr": "Date de mise à jour"}}},
        "connectors": {"jde": {"entries": {"AN8": {"label": "Address Number"}, "ALPH": {"label": "Alpha Name"}}},
                       "myapp": {"entries": {"ALPH": {"label": "Customer name"}}}},
    })
    reg = ConnectorRegistry(cfg, dictionary=dictionary)
    names = ["ABAN8", "ABALPH", "ABUPMJ", "ABUSER"]
    assert column_labels(reg, "src", names, "en") == {"ABAN8": "Address Number", "ABALPH": "Alpha Name", "ABUPMJ": "Date Updated"}
    assert column_labels(reg, "src", names, "fr")["ABUPMJ"] == "Date de mise à jour"
    assert column_labels(reg, "src", names, "en", app="myapp")["ABALPH"] == "Customer name"        # the application's own word
    assert column_labels(reg, "dst", names, "en") == {}                                               # no prefix there: no item named so
    # the items filed under the application whose screens read the connector (JD Edwards': nomajde's screens on jdedwards)
    from liberty.screens.config import ScreensFile
    dictionary.connectors["nomajde"] = dictionary.connectors.pop("jde")
    screens = ScreensFile.model_validate({"screens": {"nomajde": {"f0101": {"id": "f0101", "connector": "jde", "read_query": "f0101_get"}}}})
    assert column_labels(reg, "src", names, "en") == {"ABUPMJ": "Date Updated"}                       # not found without the screens
    assert column_labels(reg, "src", names, "en", screens=screens)["ABAN8"] == "Address Number"


def test_a_merge_keeps_what_it_does_not_write(registry) -> None:
    """A column the interface does not write — set by hand on a synced row — keeps its value through a merge; a row the
    merge adds gets the table's default for it, not a NULL forced in."""
    async def setup() -> None:
        async with registry.pools.engine("dst").begin() as c:
            await c.execute(text("CREATE TABLE partners (id INTEGER PRIMARY KEY, name VARCHAR(40), kind VARCHAR(20), city VARCHAR(25), "
                                 "changed DATE, note VARCHAR(20) DEFAULT 'none')"))
            await c.execute(text("INSERT INTO partners (id, name, note) VALUES (1, 'Old name', 'set by hand')"))
    asyncio.run(setup())
    asyncio.run(itf.run(registry, _iface(target={"mode": "merge", "keys": ["id"], "create": False})))

    async def notes() -> list[tuple]:
        async with registry.pools.engine("dst").connect() as c:
            return [tuple(r) for r in (await c.execute(text("SELECT id, name, note FROM partners ORDER BY id"))).all()]
    assert asyncio.run(notes()) == [(1, "Acme", "set by hand"), (2, "Bolt", "none")]


def test_an_interface_writes_the_environment_the_job_runs_on(tmp_path) -> None:
    """``#ENVIRONMENT.<connector>#``: the environment the run is on when it is one of that connector's, else its own pool —
    one interface syncs an application's rows per environment; the rows gone are checked within that environment."""
    from liberty.connectors.api import current_pool
    from liberty.connectors.config import parse_connectors

    reg = ConnectorRegistry(parse_connectors({
        "pools": {"src": {"url": f"sqlite+aiosqlite:///{tmp_path / 'src.db'}"}, "dst": {"url": f"sqlite+aiosqlite:///{tmp_path / 'dst.db'}"},
                  "ubl": {"url": "http://u@ubl.test"}, "ubl_bcs": {"url": "http://u@ubl-bcs.test"}},
        "connectors": {"ubl": {"type": "api", "server": "ubl", "pool": "ubl", "targets": {"ubl_bcs": {"server": "ubl_bcs"}}}}}))
    iface = itf.Interface.model_validate({
        "source": {"pool": "src", "table": "f0101"},
        "mapping": [{"target": "env", "rule": "constant", "args": {"value": "#ENVIRONMENT.ubl#"}, "type": "text", "size": 20},
                    {"target": "id", "source": "aban8", "type": "integer"}, {"target": "name", "source": "abalph", "rule": "trim", "type": "text"}],
        "target": {"pool": "dst", "table": "partners", "mode": "merge", "keys": ["env", "id"], "create": True,
                   "missing": "delete", "missing_where": "env = '#ENVIRONMENT.ubl#'"}})

    async def go(pool: str | None) -> dict:
        token = current_pool.set(pool)
        try:
            return await itf.run(reg, iface, name="partners")
        finally:
            current_pool.reset(token)

    async def scenario() -> None:
        async with reg.pools.engine("src").begin() as c:
            await c.execute(text("CREATE TABLE f0101 (aban8 INTEGER, abalph VARCHAR(40))"))
            await c.execute(text("INSERT INTO f0101 VALUES (1, 'Acme'), (2, 'Bolt'), (3, 'Cogs')"))
        assert "environment" in await go(None)                                   # no environment: the connector's own
        assert (await go("ubl_bcs"))["environment"] == "ubl_bcs"
        async with reg.pools.engine("src").begin() as c:
            await c.execute(text("DELETE FROM f0101 WHERE aban8 = 3"))
        await go("ubl_bcs")                                                      # 3 gone from that environment only
        await go("dst")                                                          # a pool not of the connector: its own
        async with reg.pools.engine("dst").connect() as c:
            rows = [tuple(r) for r in (await c.execute(text("SELECT env, id FROM partners ORDER BY env, id"))).all()]
        assert rows == [("ubl", 1), ("ubl", 2), ("ubl_bcs", 1), ("ubl_bcs", 2)]
        await reg.aclose()
    asyncio.run(scenario())

    # a delta's watermark: under its name on the connector's own environment, per environment on another
    assert itf.mark_key("ar", {"ubl": ("ubl", True)}) == "ar"
    assert itf.mark_key("ar", {"ubl": ("ubl_bcs", False)}) == "ar@ubl_bcs"
    assert itf.mark_key("ar", {}) == "ar"
    with pytest.raises(itf.InterfaceError, match="no connector 'nope'"):
        itf.environment_of(ConnectorRegistry(ConnectorsFile()), "nope")
