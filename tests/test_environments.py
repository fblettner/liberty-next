"""An application's environments: what one is made of (plugins/<app>/environment.toml), which are set up (read from
the connectors), and what adding or removing one writes — pools where the Pools editor writes them, secrets encrypted,
the bindings in connectors.toml — then the reload."""
from __future__ import annotations

import asyncio
import tomllib

import pytest
from fastapi.testclient import TestClient

from liberty.auth.db import AuthDatabase
from liberty.auth.service import AuthService
from liberty.config import AppSettings, AuthSettings, ConnectorSettings, CryptoSettings, Settings
from liberty.connectors.config import PoolConfig, parse_connectors
from liberty.connectors.db import PoolRegistry
from liberty.environments import EnvModel, environments, plan, unbind_plan
from liberty.main import create_app

JDE = EnvModel.model_validate({"label": "JD Edwards environment", "parts": [
    {"id": "database", "kind": "database", "label": "Database", "pool": "jdedwards", "connectors": ["jdedwards"], "main": True},
    {"id": "ais", "kind": "server", "label": "AIS", "pool": "jde_ais", "connectors": ["ais"], "signing_key": True},
]})
UBL = EnvModel.model_validate({"label": "NomaUBL environment", "parts": [
    {"id": "server", "kind": "server", "label": "NomaUBL", "pool": "nomaubl", "connectors": ["nomaubl"], "main": True, "signing_key": True},
]})
CONNECTORS = {
    "pools": {"jdedwards": {"url": "sqlite+aiosqlite://"}, "jde_ais": {"url": "https://ais.test/jderest"}, "nomaubl": {"url": "http://u@ubl.test"}},
    "connectors": {"jdedwards": {"type": "sql", "pool": "jdedwards"}, "ais": {"type": "api", "server": "jde_ais"},
                   "nomaubl": {"type": "api", "server": "nomaubl", "pool": "nomaubl"}},
}


def test_the_first_environment_is_read_from_the_connectors() -> None:
    cfg = parse_connectors(CONNECTORS)
    assert environments(JDE, cfg) == [{"name": "", "main_pool": "jdedwards", "parts": {"database": "jdedwards", "ais": "jde_ais"}}]
    assert environments(UBL, cfg) == [{"name": "", "main_pool": "nomaubl", "parts": {"server": "nomaubl"}}]


def test_another_environment_adds_the_database_to_the_pools_and_each_server_as_a_target() -> None:
    cfg = parse_connectors(CONNECTORS)
    p = plan(JDE, "py", cfg)
    assert p["pools"] == {"database": "jdedwards_py", "ais": "jde_ais_py"} and p["key"] == "jdedwards_py"
    assert p["connectors"] == {"jdedwards": {"add_pool": "jdedwards_py"}, "ais": {"pool": "jdedwards", "target": ("jdedwards_py", "jde_ais_py")}}
    bound = {"pools": {**CONNECTORS["pools"], "jdedwards_py": {"url": "sqlite+aiosqlite://"}, "jde_ais_py": {"url": "https://ais-py.test"}},
             "connectors": {**CONNECTORS["connectors"], "jdedwards": {"type": "sql", "pool": "jdedwards", "pools": ["jdedwards_py"]},
                            "ais": {"type": "api", "server": "jde_ais", "pool": "jdedwards", "targets": {"jdedwards_py": {"server": "jde_ais_py"}}}}}
    cfg2 = parse_connectors(bound)
    assert [e["name"] for e in environments(JDE, cfg2)] == ["", "py"]
    assert environments(JDE, cfg2)[1]["parts"] == {"database": "jdedwards_py", "ais": "jde_ais_py"}
    assert plan(JDE, "py", cfg2)["connectors"] == {}                       # bound already: nothing to change
    assert unbind_plan(JDE, "py", cfg2)["connectors"] == {"jdedwards": {"remove_pool": "jdedwards_py"}, "ais": {"remove_target": "jdedwards_py"}}
    with pytest.raises(ValueError):
        unbind_plan(JDE, "", cfg2)                                         # the first one stays
    with pytest.raises(ValueError):
        plan(JDE, "Bad Name", cfg2)


def test_an_application_with_one_instance_is_changed_never_added() -> None:
    own = EnvModel.model_validate({"label": "Own database", "single": True, "parts": [
        {"id": "database", "kind": "database", "label": "DB", "pool": "jdedwards", "connectors": ["jdedwards"], "main": True}]})
    cfg = parse_connectors(CONNECTORS)
    assert plan(own, "", cfg)["pools"] == {"database": "jdedwards"}
    with pytest.raises(ValueError):
        plan(own, "py", cfg)


def test_a_server_application_keys_its_environments_by_their_server_pool() -> None:
    p = plan(UBL, "bcs", parse_connectors(CONNECTORS))
    assert p["connectors"] == {"nomaubl": {"target": ("nomaubl_bcs", "nomaubl_bcs")}}


# ── the routes, on an installation in a folder ──
MASTER = "environments-test-master-key-0123456789abcdef"


def _seed(db_url: str) -> None:
    async def go() -> None:
        pools = PoolRegistry({"default": PoolConfig(url=db_url)})
        db = AuthDatabase(pools, "default")
        await db.create_schema()
        async with db.session() as s:
            svc = AuthService(s)
            await svc.get_or_create_role("admin", permissions=["*"])
            await svc.create_user("admin", password="adminpw", is_superuser=True, roles=["admin"])
        await pools.dispose()
    asyncio.run(go())


@pytest.fixture
def install(tmp_path, monkeypatch):
    config = tmp_path / "config"
    config.mkdir()
    (tmp_path / "plugins" / "jde").mkdir(parents=True)
    (tmp_path / "plugins" / "jde" / "environment.toml").write_text('''label = "JD Edwards environment"
[[parts]]
id = "database"
kind = "database"
label = "Database"
pool = "jdedwards"
connectors = ["jdedwards"]
main = true
[[parts]]
id = "ais"
kind = "server"
label = "AIS"
pool = "jde_ais"
connectors = ["ais"]
signing_key = true
''')
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'auth.db'}"
    (config / "connectors.toml").write_text(f'''# the installation's connectors
[pools.default]
url = "{db_url}"

[pools.jdedwards]
url = "sqlite+aiosqlite://"

[pools.jde_ais]
url = "https://liberty@ais.test/jderest"

[connectors.jdedwards]
type = "sql"
pool = "jdedwards"

[connectors.ais]
type = "api"
server = "jde_ais"
''')
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(config))
    _seed(db_url)
    app = create_app(Settings(
        app=AppSettings(static_dir=""), crypto=CryptoSettings(master_key=MASTER),
        connectors=ConnectorSettings(config_path=config / "connectors.toml", pools_path=config / "pools.local.toml"),
        auth=AuthSettings(backend="db", jwt_secret="environments-test-secret-0123456789", pool="default"),
    ))
    return app, config


def test_an_environment_is_added_listed_and_removed_from_the_form(install) -> None:
    app, config = install
    with TestClient(app) as client:
        tok = client.post("/auth/login", json={"username": "admin", "password": "adminpw"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        got = client.get("/admin/environments", headers=h).json()["applications"]
        assert [(a["app"], [e["name"] for e in a["environments"]]) for a in got] == [("jde", [""])]
        r = client.put("/admin/environments/jde", headers=h, json={"name": "py", "parts": {
            "database": {"url": "sqlite+aiosqlite://"},
            "ais": {"url": "https://liberty@ais-py.test/jderest", "password": "s3cret", "signing_key": "KEY-PEM"}}})
        assert r.status_code == 200, r.text
        local = tomllib.loads((config / "pools.local.toml").read_text())["pools"]      # where the Pools editor writes
        assert local["jde_ais_py"]["password"].startswith("ENC:") and local["jde_ais_py"]["signing_key"].startswith("ENC:")
        conn = (config / "connectors.toml").read_text()
        assert conn.startswith("# the installation's connectors")                     # comments kept
        c = tomllib.loads(conn)["connectors"]
        assert c["jdedwards"]["pools"] == ["jdedwards_py"] and c["ais"]["pool"] == "jdedwards"
        assert c["ais"]["targets"] == {"jdedwards_py": {"server": "jde_ais_py"}}
        envs = client.get("/admin/environments", headers=h).json()["applications"][0]["environments"]
        py = next(e for e in envs if e["name"] == "py")
        assert py["parts"]["ais"]["has_password"] and py["parts"]["ais"]["has_key"] and "s3cret" not in str(envs)
        # the whole pool, as the Pools editor edits it: its schemas and tuning written, a blank password keeps the one set
        r = client.put("/admin/environments/jde", headers=h, json={"name": "py", "parts": {
            "database": {"pool": {"url": "sqlite+aiosqlite://", "schemas": {"DTA": "CRPDTA"}, "pool_size": 3}},
            "ais": {"pool": {"url": "https://liberty@ais-py.test/jderest", "password": ""}}}})
        assert r.status_code == 200, r.text
        local = tomllib.loads((config / "pools.local.toml").read_text())["pools"]
        assert local["jdedwards_py"]["schemas"] == {"DTA": "CRPDTA"} and local["jdedwards_py"]["pool_size"] == 3
        assert local["jde_ais_py"]["password"].startswith("ENC:")
        r = client.delete("/admin/environments/jde/py?drop_pools=true", headers=h)
        assert r.status_code == 200, r.text
        c = tomllib.loads((config / "connectors.toml").read_text())["connectors"]
        assert not c["jdedwards"].get("pools") and not c["ais"].get("targets")
        assert "jde_ais_py" not in tomllib.loads((config / "pools.local.toml").read_text()).get("pools", {})
        assert client.delete("/admin/environments/jde/x", headers=h).status_code == 200  # nothing bound: nothing changes
        one = client.get("/admin/environments/jde", headers=h).json()
        assert one["app"] == "jde" and [e["name"] for e in one["environments"]] == [""] and one["single"] is False
        assert client.get("/admin/environments/nothing", headers=h).status_code == 404


def test_a_pool_written_with_references_keeps_them_when_its_environment_is_saved(install, monkeypatch) -> None:
    """A shipped pool writes its certificate check as ``"${X_VERIFY_SSL:-true}"``: saving its environment by its address
    alone must neither refuse it (the reference is not a boolean until resolved) nor lose the reference (it resolves to
    the model's default, which a save leaves out)."""
    app, config = install
    conn = config / "connectors.toml"
    conn.write_text(conn.read_text().replace('url = "https://liberty@ais.test/jderest"',
                                             'url = "${AIS_URL:-https://liberty@ais.test/jderest}"\nverify_ssl = "${AIS_VERIFY_SSL:-true}"'))
    with TestClient(app) as client:
        tok = client.post("/auth/login", json={"username": "admin", "password": "adminpw"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        r = client.put("/admin/environments/jde", headers=h, json={"name": "", "parts": {
            "database": {"url": "sqlite+aiosqlite://"}, "ais": {"url": "https://liberty@ais.test/jderest", "password": "s3cret"}}})
        assert r.status_code == 200, r.text
        ais = tomllib.loads((config / "pools.local.toml").read_text())["pools"]["jde_ais"]
        assert ais["verify_ssl"] == "${AIS_VERIFY_SSL:-true}"                       # the reference, not dropped with the defaults
        assert ais["url"] == "${AIS_URL:-https://liberty@ais.test/jderest}"         # unchanged: still the reference
        assert ais["password"].startswith("ENC:")
        # a value really changed is written as given
        r = client.put("/admin/environments/jde", headers=h, json={"name": "", "parts": {
            "database": {"url": "sqlite+aiosqlite://"}, "ais": {"url": "https://liberty@ais.test/jderest", "verify_ssl": False}}})
        assert r.status_code == 200, r.text
        assert tomllib.loads((config / "pools.local.toml").read_text())["pools"]["jde_ais"]["verify_ssl"] is False
