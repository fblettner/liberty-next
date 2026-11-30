"""The users' accounts on the applications' servers: the user attribute an API connector reads to name the signed-in
user there (its acting-user header, or a token per user), listed for the Access user form by the application's name."""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from liberty.auth.db import AuthDatabase
from liberty.auth.service import AuthService
from liberty.config import AppSettings, AuthSettings, ConnectorSettings, MenuSettings, Settings
from liberty.connectors.config import PoolConfig
from liberty.connectors.db import PoolRegistry
from liberty.main import create_app


def _seed(db_url: str) -> None:
    async def go() -> None:
        pools = PoolRegistry({"default": PoolConfig(url=db_url)})
        db = AuthDatabase(pools, "default")
        await db.create_schema()
        async with db.session() as s:
            svc = AuthService(s)
            await svc.get_or_create_role("admin", permissions=["*"])
            await svc.create_user("admin", password="adminpw", is_superuser=True, roles=["admin"])
            await svc.create_user("alice", password="alicepw")
        await pools.dispose()
    asyncio.run(go())


@pytest.fixture
def app(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'auth.db'}"
    (tmp_path / "connectors.toml").write_text(f'''[pools.default]
url = "{db_url}"

[connectors.einv]
type = "api"
base_url = "https://einv.test"
acting_user_header = "X-Acting-User"
acting_user_attribute = "einv_user"

[connectors.erp]
type = "api"
base_url = "https://erp.test"
auth_type = "user_jwt"
auth_jwt_user_attribute = "erp_user"

[connectors.plain]
type = "api"
base_url = "https://plain.test"
acting_user_header = "X-Acting-User"
''')
    (tmp_path / "menus.toml").write_text('[menus.einv]\nlabel = "E-invoicing"\n')
    _seed(db_url)
    return create_app(Settings(
        app=AppSettings(static_dir=""),
        connectors=ConnectorSettings(config_path=Path(tmp_path / "connectors.toml")),
        menus=MenuSettings(config_path=Path(tmp_path / "menus.toml")),
        auth=AuthSettings(backend="db", jwt_secret="user-accounts-test-secret-0123456789", pool="default"),
    ))


def _h(client: TestClient, username: str) -> dict[str, str]:
    tok = client.post("/auth/login", json={"username": username, "password": f"{username}pw"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_each_application_naming_its_users_gives_a_field_of_the_user_form(app) -> None:
    with TestClient(app) as client:
        assert client.get("/admin/access/user-accounts", headers=_h(client, "alice")).status_code == 403
        got = client.get("/admin/access/user-accounts", headers=_h(client, "admin")).json()["accounts"]
        assert [(a["attribute"], a["label"], a["connectors"], a["fallback"]) for a in got] == [
            ("einv_user", "E-invoicing", ["einv"], "username"),      # an acting-user header: empty = the Liberty name
            ("erp_user", "erp", ["erp"], "none"),                    # a token per user: empty = nobody on the server
        ]                                                            # a blank attribute: the Liberty name, nothing to set
