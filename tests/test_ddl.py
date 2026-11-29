"""Tables an application owns (TableDef.structure, liberty.connectors.ddl): created, completed, widened — never
narrowed, retyped or dropped by themselves. SQLite here; PostgreSQL was checked on a throwaway server."""
from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from liberty.connectors import ddl
from liberty.connectors.config import TableDef


def _td(columns, indexes=()) -> TableDef:
    return TableDef.model_validate({"name": "items", "structure": {"columns": list(columns), "indexes": list(indexes)}})


BASE = [{"name": "id", "type": "integer", "key": True}, {"name": "label", "type": "text", "size": 40, "nullable": False, "default": "x"}]


def test_a_missing_table_is_created_then_completed(tmp_path) -> None:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'a.db'}")

    async def go():
        first = await ddl.apply(engine, _td(BASE, [{"name": "items_label", "columns": ["label"]}]))
        assert first["exists"] is False and first["statements"][0].startswith("CREATE TABLE") and len(first["statements"]) == 2
        async with engine.begin() as c:
            await c.execute(text("INSERT INTO items (id, label) VALUES (1, 'a')"))
        assert (await ddl.plan(engine, _td(BASE, [{"name": "items_label", "columns": ["label"]}])))["statements"] == []   # in step
        more = _td([*BASE, {"name": "price", "type": "number", "precision": 12, "scale": 2},
                    {"name": "code", "type": "text", "size": 10, "nullable": False}], [{"name": "items_label", "columns": ["label"]}])
        done = await ddl.apply(engine, more)
        assert any("ADD" in s and "price" in s for s in done["statements"])
        assert any(r.startswith("code:") for r in done["refused"])                     # required, no default: refused
        async with engine.connect() as c:
            assert (await c.execute(text("SELECT price FROM items"))).scalar() is None
    asyncio.run(go())
    asyncio.run(engine.dispose())


def test_what_would_lose_data_is_refused_and_what_exists_is_kept(tmp_path) -> None:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'b.db'}")

    async def go():
        async with engine.begin() as c:
            await c.execute(text("CREATE TABLE items (id INTEGER PRIMARY KEY, label VARCHAR(40), extra VARCHAR(5))"))
        p = await ddl.plan(engine, _td([{"name": "id", "type": "integer", "key": True}, {"name": "label", "type": "text", "size": 20}]))
        assert any(r.startswith("label:") and "narrowed" in r for r in p["refused"]) and p["kept"] == ["extra"]
        p = await ddl.plan(engine, _td([{"name": "id", "type": "integer", "key": True}, {"name": "label", "type": "date"}]))
        assert any("type is not changed" in r for r in p["refused"])
        read = await ddl.structure_from_database(engine, "items")
        assert [c["name"] for c in read["columns"]] == ["id", "label", "extra"] and read["columns"][0]["key"] is True
        assert read["columns"][1] == {"name": "label", "type": "text", "size": 40}
    asyncio.run(go())
    asyncio.run(engine.dispose())


def test_a_declaration_that_cannot_be_a_table_is_said() -> None:
    with pytest.raises(ddl.DdlError, match="declares no column"):
        ddl.sa_table(TableDef.model_validate({"name": "t", "structure": {"columns": []}}))
    with pytest.raises(ddl.DdlError, match="names a column"):
        ddl.sa_table(_td(BASE, [{"name": "ix", "columns": ["nope"]}]))


def _app(tmp_path):
    from _apps import superuser_app

    return superuser_app(tmp_path)


def test_the_routes_preview_apply_and_read(tmp_path) -> None:
    """Superuser only; the declaration as the editor holds it; applying changes the database, never the file."""
    from fastapi.testclient import TestClient

    with TestClient(_app(tmp_path)) as client:
        def h(user: str) -> dict:
            tok = client.post("/auth/login", json={"username": user, "password": f"{user}pw"}).json()["access_token"]
            return {"Authorization": f"Bearer {tok}"}
        body = {"connector": "myapp", "table": {"name": "items", "structure": {"columns": BASE}}}
        assert client.post("/admin/config/tables/plan", json=body, headers=h("reader")).status_code == 403
        p = client.post("/admin/config/tables/plan", json=body, headers=h("admin")).json()
        assert p["exists"] is False and p["statements"][0].startswith("CREATE TABLE")
        assert client.post("/admin/config/tables/apply", json=body, headers=h("admin")).json()["statements"]
        assert client.post("/admin/config/tables/plan", json=body, headers=h("admin")).json()["statements"] == []
        read = client.post("/admin/config/tables/read", json={"connector": "myapp", "name": "items"}, headers=h("admin")).json()
        assert [c["name"] for c in read["columns"]] == ["id", "label"]
        assert client.post("/admin/config/tables/plan", json={**body, "connector": "ghost"}, headers=h("admin")).status_code == 404
        # seed data: a csv loaded into the table, all or nothing
        csv = "id;label\n1;first\n2;second\n"
        r = client.post("/admin/config/tables/load", data={"connector": "myapp", "table": "items", "replace": "true"},
                        files={"file": ("items.csv", csv.encode(), "text/csv")}, headers=h("admin"))
        assert r.status_code == 200 and r.json()["rows"] == 2, r.text
        bad = client.post("/admin/config/tables/load", data={"connector": "myapp", "table": "items"},
                          files={"file": ("items.csv", b"id;label\n3;ok\nnot-a-number;x\n", "text/csv")}, headers=h("admin"))
        assert bad.status_code == 422 and "line 3" in bad.json()["detail"] and "nothing was loaded" in bad.json()["detail"]
        assert client.post("/admin/config/tables/load", data={"connector": "myapp", "table": "items"},
                           files={"file": ("items.csv", csv.encode(), "text/csv")}, headers=h("reader")).status_code == 403


def test_a_backup_is_of_a_postgresql_database_and_says_what_it_needs(tmp_path, monkeypatch) -> None:
    from fastapi.testclient import TestClient

    with TestClient(_app(tmp_path)) as client:
        tok = client.post("/auth/login", json={"username": "admin", "password": "adminpw"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        assert client.get("/admin/databases/ghost/backup", headers=h).status_code == 404
        assert client.get("/admin/databases/default/backup", headers=h).status_code == 422          # SQLite: not a PostgreSQL database
        tok = client.post("/auth/login", json={"username": "reader", "password": "readerpw"}).json()["access_token"]
        assert client.get("/admin/databases/default/backup", headers={"Authorization": f"Bearer {tok}"}).status_code == 403


def test_a_drop_is_of_a_postgresql_database_its_name_typed(tmp_path) -> None:
    from fastapi.testclient import TestClient

    with TestClient(_app(tmp_path)) as client:
        tok = client.post("/auth/login", json={"username": "admin", "password": "adminpw"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        assert client.post("/admin/databases/ghost/drop", json={"confirm": "x"}, headers=h).status_code == 404
        assert client.post("/admin/databases/default/drop", json={"confirm": "app"}, headers=h).status_code == 422   # SQLite
        tok = client.post("/auth/login", json={"username": "reader", "password": "readerpw"}).json()["access_token"]
        assert client.post("/admin/databases/default/drop", json={"confirm": "app"},
                           headers={"Authorization": f"Bearer {tok}"}).status_code == 403


def test_liberty_s_own_pools_are_never_dropped() -> None:
    from liberty.config import ChangeSetsSettings, JobsSettings, NotifySettings, Settings
    from liberty.databases import framework_pools

    assert framework_pools(None) == {"default"}
    s = Settings(jobs=JobsSettings(pool="jobs"), notify=NotifySettings(pool="inbox"), changesets=ChangeSetsSettings(pool="control"))
    assert {"default", "jobs", "inbox", "control"} <= framework_pools(s)


async def test_a_drop_refuses_the_server_s_own_databases() -> None:
    import pytest
    from sqlalchemy.ext.asyncio import create_async_engine

    from liberty.connectors.provision import ProvisionError, drop_postgres_database

    sqlite = create_async_engine("sqlite+aiosqlite://")
    with pytest.raises(ProvisionError):
        await drop_postgres_database(sqlite, database="x")
    pg = create_async_engine("postgresql+asyncpg://u:p@localhost:1/app")       # never connected: refused before
    for name in ("postgres", "template0", "template1", ""):
        with pytest.raises(ProvisionError, match="never dropped"):
            await drop_postgres_database(pg, database=name)
    await sqlite.dispose()
    await pg.dispose()


def test_an_application_s_own_tables_are_its_models(tmp_path, monkeypatch) -> None:
    """A connector on the database an application's models live on shows them (Structure, read-only): the columns,
    their key, the model's own type; another connector shows none."""
    import sys

    from fastapi.testclient import TestClient

    plugins = tmp_path / "plugins"
    (plugins / "shopapp" / "db").mkdir(parents=True)
    (plugins / "shopapp" / "__init__.py").write_text("")
    (plugins / "shopapp" / "db" / "__init__.py").write_text(
        "from sqlalchemy import Column, Integer, String, Text, Index\n"
        "from sqlalchemy.orm import declarative_base\n"
        "Base = declarative_base()\n"
        "DEFAULT_TARGET_CONNECTOR = 'myapp'\n"
        "class Item(Base):\n"
        "    __tablename__ = 'shop_items'\n"
        "    id = Column(Integer, primary_key=True)\n"
        "    label = Column(String(80), nullable=False)\n"
        "    note = Column(Text)\n"
        "    __table_args__ = (Index('shop_items_label', 'label'),)\n"
        "async def upgrade_schema(**_):\n"
        "    return 0\n")
    (tmp_path / "config").mkdir()
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(tmp_path / "config"))
    monkeypatch.syspath_prepend(str(plugins))
    sys.modules.pop("shopapp", None)
    sys.modules.pop("shopapp.db", None)

    with TestClient(_app(tmp_path)) as client:
        tok = client.post("/auth/login", json={"username": "admin", "password": "adminpw"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        owned = client.get("/admin/config/tables/owned?connector=myapp", headers=h).json()
        assert owned["app"] == "shopapp"
        st = owned["tables"]["shop_items"]
        assert [(c["name"], c["type"], c.get("key", False), c.get("nullable", True)) for c in st["columns"]] == [
            ("id", "integer", True, True), ("label", "text", False, False), ("note", "clob", False, True)]
        assert st["columns"][1]["size"] == 80 and st["columns"][1]["model_type"] == "VARCHAR(80)"
        assert st["indexes"] == [{"name": "shop_items_label", "columns": ["label"]}]
        assert client.get("/admin/config/tables/owned?connector=ghost", headers=h).json() == {"app": None, "tables": {}}
