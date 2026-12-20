"""Liberty → New application: the base of an application (pool, connector, menu) written in one pass and reloaded; the
scaffold's additions it uses (a table's structure, lists of values / from a table, a table without a screen, a menu
entry's languages); a table read on a pool no connector uses yet; the database of a pool that exists created."""
from __future__ import annotations

import asyncio
import textwrap
import tomllib
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from liberty.auth.db import AuthDatabase
from liberty.auth.service import AuthService
from liberty.config import (
    AISettings,
    AppSettings,
    AuthSettings,
    ChartSettings,
    ConnectorSettings,
    CryptoSettings,
    DashboardSettings,
    MenuSettings,
    NotifySettings,
    ScreenSettings,
    Settings,
)
from liberty.connectors.config import PoolConfig
from liberty.connectors.db import PoolRegistry
from liberty.crypto import decrypt, encrypt
from liberty.main import create_app

KEY = "test-master-key-for-new-applications"


def _seed(db_url: str) -> None:
    async def go() -> None:
        pools = PoolRegistry({"default": PoolConfig(url=db_url)})
        db = AuthDatabase(pools, "default")
        await db.create_schema()
        async with db.session() as s:
            svc = AuthService(s)
            await svc.create_user("admin", password="adminpw", is_superuser=True)
            await svc.create_user("reader", password="readerpw")
        await pools.dispose()
    asyncio.run(go())


@pytest.fixture
def env(tmp_path: Path) -> tuple[Any, Path]:
    tmp_path = tmp_path / "config"         # the configuration in its folder, the applications' plugins/ beside it
    tmp_path.mkdir()
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    conn = tmp_path / "connectors.toml"
    conn.write_text(textwrap.dedent(f"""
        # the installation's pools — a comment the new application keeps
        [pools.default]
        url = "{db_url}"

        [pools.pgadmin]
        url = "postgresql+asyncpg://admin@dbhost:5432/postgres"
        password = "adminpw"

        [pools.orders]
        url = "postgresql+asyncpg://orders@DBHOST/orders"
        password = "{encrypt('orderspw', KEY)}"

        [pools.elsewhere]
        url = "postgresql+asyncpg://other@otherhost:5432/other"
        password = "x"

        [connectors.db]
        type = "sql"
        pool = "default"
        """))
    _seed(db_url)
    settings = Settings(
        app=AppSettings(static_dir=""),
        connectors=ConnectorSettings(config_path=conn, dictionary_path=tmp_path / "dictionary.toml"),
        menus=MenuSettings(config_path=tmp_path / "menus.toml"),
        screens=ScreenSettings(config_path=tmp_path / "screens.toml"),
        charts=ChartSettings(config_path=tmp_path / "charts.toml"),
        dashboards=DashboardSettings(config_path=tmp_path / "dashboards.toml"),
        notify=NotifySettings(config_path=tmp_path / "notifications.toml"),
        auth=AuthSettings(backend="db", jwt_secret="new-application-test-secret-0123456789", pool="default"),
        ai=AISettings(enabled=False),
        crypto=CryptoSettings(master_key=KEY),
    )
    return create_app(settings), tmp_path


def _h(client: TestClient, user: str) -> dict[str, str]:
    token = client.post("/auth/login", json={"username": user, "password": f"{user}pw"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_the_base_on_a_pool_that_exists(env) -> None:
    app, folder = env
    body = {"app": "orders_app", "label": "Orders", "l": {"fr": "Commandes"}, "pool": "default",
            "folders": [{"id": "sales", "label": "Sales", "l": {"fr": "Ventes"}}]}
    with TestClient(app) as client:
        assert client.post("/admin/applications/new", json=body, headers=_h(client, "reader")).status_code == 403
        h = _h(client, "admin")
        r = client.post("/admin/applications/new", json=body, headers=h)
        assert r.status_code == 200, r.text
        assert r.json()["created"]["pool"] == "default" and r.json()["created"]["pool_added"] is False
        text = (folder / "connectors.toml").read_text()
        assert "# the installation's pools" in text                     # tomlkit: the comments are kept
        assert tomllib.loads(text)["connectors"]["orders_app"] == {"type": "sql", "pool": "default"}
        menu = tomllib.loads((folder / "menus.toml").read_text())["menus"]["orders_app"]
        assert menu["label"] == "Orders" and menu["l"] == {"fr": "Commandes"}
        assert menu["items"] == [{"id": "sales", "label": "Sales", "l": {"fr": "Ventes"}}]
        # its folder, so it is a package from its first day: its manifest (its names, who made it), its catalogue
        made = Path(r.json()["created"]["folder"])
        assert made == folder.parent / "plugins" / "orders_app"
        manifest = tomllib.loads((made / "manifest.toml").read_text())
        assert manifest["id"] == "orders_app" and manifest["label"] == "Orders" and manifest["l"] == {"fr": "Commandes"}
        assert manifest["author"] == "admin" and (made / "catalog" / "catalog.toml").is_file()
        # reloaded: the connector is live
        assert "orders_app" in r.json()["reload"]["connectors"]
        assert client.get("/admin/config/menus/parsed", headers=h).json()["menus"]["orders_app"]["label"] == "Orders"
        # once there, the id is taken
        again = client.post("/admin/applications/new", json=body, headers=h)
        assert again.status_code == 409 and "already" in again.json()["detail"]


def test_the_base_refuses_before_writing_anything(env) -> None:
    app, folder = env
    before = (folder / "connectors.toml").read_text()
    with TestClient(app) as client:
        h = _h(client, "admin")
        post = lambda b: client.post("/admin/applications/new", json={"label": "X", "pool": "default", **b}, headers=h)  # noqa: E731
        assert post({"app": "Bad-Id"}).status_code == 422
        assert post({"app": "db"}).status_code == 409                        # a connector has the name
        assert post({"app": "json"}).status_code == 409                      # a Python module has the name
        assert post({"app": "ok", "pool": "nowhere"}).status_code == 404
        assert post({"app": "ok", "pool": {"name": "default", "config": {"url": "sqlite+aiosqlite://"}}}).status_code == 409
        assert post({"app": "ok", "folders": [{"id": "a", "label": "A"}, {"id": "a", "label": "B"}]}).status_code == 422
        assert post({"app": "ok", "label": " "}).status_code == 422
    assert (folder / "connectors.toml").read_text() == before
    assert not (folder / "menus.toml").exists()
    assert not (folder.parent / "plugins").exists()


def test_the_base_with_a_new_pool_encrypts_its_password(env) -> None:
    app, folder = env
    url = f"sqlite+aiosqlite:///{folder / 'stock.db'}"
    body = {"app": "stock", "label": "Stock", "pool": {"name": "stock", "config": {"url": url, "password": "s3cret"}}}
    with TestClient(app) as client:
        r = client.post("/admin/applications/new", json=body, headers=_h(client, "admin"))
        assert r.status_code == 200, r.text
        assert r.json()["created"]["pool_added"] is True and "stock" in r.json()["reload"]["pools"]
    data = tomllib.loads((folder / "connectors.toml").read_text())
    assert data["pools"]["stock"]["url"] == url and decrypt(data["pools"]["stock"]["password"], KEY) == "s3cret"
    assert data["connectors"]["stock"] == {"type": "sql", "pool": "stock"}


def test_the_scaffold_takes_a_structure_lists_a_table_without_screen_and_menu_languages(env) -> None:
    app, folder = env
    with TestClient(app) as client:
        h = _h(client, "admin")
        assert client.post("/admin/applications/new", json={"app": "shop", "label": "Shop", "pool": "default"}, headers=h).status_code == 200
        structure = {"columns": [{"name": "code", "type": "text", "size": 10, "key": True}, {"name": "name", "type": "text"}]}
        r = client.post("/admin/assistant/scaffold", headers=h, json={
            "connector": "shop", "app": "shop", "dictionary_scope": "shop",
            "table": {"name": "customer", "get_sql": "SELECT CODE, NAME FROM customer", "structure": structure},
            "dictionary": [{"id": "CODE", "label": "Customer"}], "screen": None, "menu": None,
        })
        assert r.status_code == 200, r.text
        assert r.json()["created"]["screen"] is None
        r = client.post("/admin/assistant/scaffold", headers=h, json={
            "connector": "shop", "app": "shop", "dictionary_scope": "shop",
            "table": {"name": "orders", "get_sql": "SELECT ID, CUSTOMER, STATUS FROM orders"},
            "dictionary": [{"id": "CUSTOMER", "label": "Customer", "l": {"fr": "Client"}, "rules": "LOOKUP", "rules_values": "customer"},
                           {"id": "STATUS", "label": "Status", "rules": "ENUM", "rules_values": "ORDERS_STATUS"}],
            "enums": {"ORDERS_STATUS": {"values": [{"value": "open"}, {"value": "closed"}]}},
            "lookups": {"customer": {"query": "customer_get", "value": "CODE", "label": "NAME"}},
            "screen": {"id": "orders", "label": "Orders", "connector": "shop", "read_query": "orders_get", "read_only": True,
                       "columns": [{"name": "ID", "key": True}]},
            "menu": {"app": "shop", "id": "orders", "label": "Orders", "l": {"fr": "Commandes"}, "target": "orders", "connector": "shop"},
        })
        assert r.status_code == 200, r.text
    conn = tomllib.loads((folder / "connectors.toml").read_text())["connectors"]["shop"]
    assert conn["tables"][0]["structure"]["columns"][0] == {"name": "code", "size": 10, "key": True}   # "text": the default, not written
    dic = tomllib.loads((folder / "dictionary.toml").read_text())["connectors"]["shop"]
    assert dic["entries"]["CODE"]["label"] == "Customer" and dic["entries"]["CUSTOMER"]["l"] == {"fr": "Client"}
    assert dic["enums"]["ORDERS_STATUS"]["values"][1]["value"] == "closed" and dic["lookups"]["customer"]["query"] == "customer_get"
    items = tomllib.loads((folder / "menus.toml").read_text())["menus"]["shop"]["items"]
    assert items[0]["l"] == {"fr": "Commandes"}
    assert list(tomllib.loads((folder / "screens.toml").read_text())["screens"]["shop"]) == ["orders"]


def test_a_table_is_read_on_a_pool_alone(env) -> None:
    app, folder = env

    async def make() -> None:
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import create_async_engine
        engine = create_async_engine(f"sqlite+aiosqlite:///{folder / 'app.db'}")
        async with engine.begin() as c:
            await c.execute(text("CREATE TABLE things (id INTEGER PRIMARY KEY, label VARCHAR(30))"))
        await engine.dispose()
    asyncio.run(make())
    with TestClient(app) as client:
        h = _h(client, "admin")
        r = client.post("/admin/config/tables/read", json={"pool": "default", "name": "things"}, headers=h)
        assert r.status_code == 200, r.text
        assert [c["name"] for c in r.json()["columns"]] == ["id", "label"]
        assert client.post("/admin/config/tables/read", json={"pool": "nowhere", "name": "things"}, headers=h).status_code == 404


def test_the_database_of_a_pool_that_exists(env, monkeypatch) -> None:
    app, _ = env
    calls: list[dict[str, Any]] = []

    async def fake(engine: Any, **kw: Any) -> dict[str, Any]:
        calls.append({"admin": engine.url.host, **kw})
        return {"steps": [f"database {kw['database']}: created, owned by {kw['owner']}"], "url": "ignored"}
    monkeypatch.setattr("liberty.connectors.provision.create_postgres_database", fake)
    with TestClient(app) as client:
        h = _h(client, "admin")
        post = lambda pool, **b: client.post(f"/admin/config/pools/{pool}/create-database", json={"admin_pool": "pgadmin", **b}, headers=h)  # noqa: E731
        r = post("orders", readonly="orders_read", readonly_password="ro")
        assert r.status_code == 200, r.text
        assert r.json()["steps"] == ["database orders: created, owned by orders"]
        # the account, the database and the decrypted password come from the pool itself; the server is the pool's
        assert calls == [{"admin": "dbhost", "database": "orders", "owner": "orders", "password": "orderspw",
                          "readonly": "orders_read", "readonly_password": "ro"}]
        assert post("default").status_code == 422                       # not PostgreSQL
        assert "otherhost" in post("elsewhere").json()["detail"]        # another server than the admin pool's
        assert post("pgadmin").status_code == 422                       # the admin pool itself
        assert post("nowhere").status_code == 404
        assert client.post("/admin/config/pools/orders/create-database", json={"admin_pool": "pgadmin"}, headers=_h(client, "reader")).status_code == 403
        assert len(calls) == 1
