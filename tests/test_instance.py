"""liberty.web.instance: the licence key and a pool's secret set by an application's function — through the code
behind the Settings pages (encrypted, snapshotted, the runtime rebuilt), a superuser's or the server's own."""
from __future__ import annotations

import asyncio
import base64
import json
import time
import tomllib
from typing import Any

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi.testclient import TestClient

import liberty.licensing as licensing
from liberty.auth.db import AuthDatabase
from liberty.auth.principal import Principal, current_principal
from liberty.auth.service import AuthService
from liberty.config import load_settings
from liberty.connectors.config import PoolConfig
from liberty.connectors.db import PoolRegistry
from liberty.crypto import decrypt
from liberty.main import create_app
from liberty.plugins.invoke import build_kwargs

MASTER = "instance-test-master-key"
ADMIN = Principal(id="1", username="admin", is_superuser=True)
USER = Principal(id="2", username="user", permissions=("plugin:*",))


def _b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _key(priv: Any, payload: dict[str, Any]) -> str:
    signed = f"{_b64u(json.dumps({'alg': 'RS256', 'typ': 'JWT'}).encode())}.{_b64u(json.dumps(payload).encode())}"
    return signed + "." + _b64u(priv.sign(signed.encode(), padding.PKCS1v15(), hashes.SHA256()))


@pytest.fixture
def install(tmp_path, monkeypatch):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'auth.db'}"
    (tmp_path / "connectors.toml").write_text(f'''# the installation's connectors
[pools.default]
url = "{db_url}"

[pools.portal]
url = "${{PORTAL_URL:-https://portal.test}}"
password = "${{PORTAL_TOKEN:-}}"

[connectors.portal]
type = "api"
server = "portal"
auth_type = "bearer"
''')
    (tmp_path / "app.toml").write_text(f'''# the installation's settings
[app]
static_dir = ""

[crypto]
master_key = "{MASTER}"

[connectors]
config_path = "{tmp_path / 'connectors.toml'}"
pools_path = "{tmp_path / 'pools.local.toml'}"

[auth]
backend = "db"
jwt_secret = "instance-test-secret-0123456789abcdef"
pool = "default"

[ai]
enabled = false

[license]
key = "${{LIBERTY_LICENSE_KEY}}"
''')
    monkeypatch.setenv("LIBERTY_APP_CONFIG", str(tmp_path / "app.toml"))
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(tmp_path))
    monkeypatch.delenv("LIBERTY_LICENSE_KEY", raising=False)
    monkeypatch.delenv("PORTAL_TOKEN", raising=False)

    async def seed() -> None:
        pools = PoolRegistry({"default": PoolConfig(url=db_url)})
        db = AuthDatabase(pools, "default")
        await db.create_schema()
        async with db.session() as s:
            await AuthService(s).create_user("admin", password="adminpw", is_superuser=True)
        await pools.dispose()
    asyncio.run(seed())
    return create_app(load_settings()), tmp_path


def _as(principal: Principal | None, make: Any) -> Any:
    async def go() -> Any:
        token = current_principal.set(principal)
        try:
            return await make()
        finally:
            current_principal.reset(token)
    return go


def test_a_pools_secret_is_saved_encrypted_and_the_connector_follows(install) -> None:
    app, folder = install
    with TestClient(app) as client:
        instance = app.state.instance
        assert not instance.pool_has_secret("portal") and not app.state.connectors.api("portal").auth_token
        with pytest.raises(PermissionError):
            client.portal.call(_as(USER, lambda: instance.set_pool_secret("portal", "tok-1")))
        with pytest.raises(ValueError):
            client.portal.call(_as(ADMIN, lambda: instance.set_pool_secret("nowhere", "tok-1")))
        with pytest.raises(ValueError):
            client.portal.call(_as(ADMIN, lambda: instance.set_pool_secret("portal", " ")))
        assert not (folder / "pools.local.toml").exists()
        client.portal.call(_as(ADMIN, lambda: instance.set_pool_secret("portal", "tok-1")))
        saved = tomllib.loads((folder / "pools.local.toml").read_text())["pools"]["portal"]   # where the Pools editor writes
        assert saved["url"] == "${PORTAL_URL:-https://portal.test}"                          # the reference kept
        assert saved["password"].startswith("ENC:") and decrypt(saved["password"], MASTER) == "tok-1"
        assert "tok-1" not in (folder / "pools.local.toml").read_text()
        assert instance.pool_has_secret("portal") and app.state.connectors.api("portal").auth_token == "tok-1"   # reloaded
        # the server's own code (a job: nobody signed in) may
        client.portal.call(_as(None, lambda: instance.set_pool_secret("portal", "tok-2")))
        assert app.state.connectors.api("portal").auth_token == "tok-2"
        assert tomllib.loads((folder / "pools.local.toml").read_text())["pools"]["portal"]["url"] == "${PORTAL_URL:-https://portal.test}"
        # its address with it, when it changes (the same one keeps the reference)
        client.portal.call(_as(ADMIN, lambda: instance.set_pool_secret("portal", "tok-3", url="https://portal.test")))
        assert tomllib.loads((folder / "pools.local.toml").read_text())["pools"]["portal"]["url"] == "${PORTAL_URL:-https://portal.test}"
        client.portal.call(_as(ADMIN, lambda: instance.set_pool_secret("portal", "tok-3", url="https://other.test")))
        assert app.state.connectors.api("portal").config.base_url == "https://other.test"


def test_the_licence_key_is_verified_then_set_as_the_settings_page_does(install, monkeypatch) -> None:
    app, folder = install
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(licensing, "_cached_key", priv.public_key())
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    good = _key(priv, {"customer": "Acme", "exp": int(time.time()) + 3600})
    before = (folder / "app.toml").read_text()
    with TestClient(app) as client:
        instance = app.state.instance
        assert not instance.license().valid
        for bad in ("", "not-a-key", _key(other, {"customer": "Acme"}), _key(priv, {"customer": "Acme", "exp": int(time.time()) - 60})):
            with pytest.raises(ValueError):
                client.portal.call(_as(ADMIN, lambda bad=bad: instance.set_license_key(bad)))
        with pytest.raises(PermissionError):
            client.portal.call(_as(USER, lambda: instance.set_license_key(good)))
        assert (folder / "app.toml").read_text() == before and not app.state.license.valid   # nothing written
        got = client.portal.call(_as(ADMIN, lambda: instance.set_license_key(good)))
        assert got.valid and got.customer == "Acme" and app.state.license is got
        text = (folder / "app.toml").read_text()
        stored = tomllib.loads(text)["license"]["key"]
        assert stored.startswith("ENC:") and decrypt(stored, MASTER) == good and good not in text
        assert text.startswith("# the installation's settings")                              # comments kept
        tok = client.post("/auth/login", json={"username": "admin", "password": "adminpw"}).json()["access_token"]
        assert client.get("/api/license", headers={"Authorization": f"Bearer {tok}"}).json()["customer"] == "Acme"


def test_a_function_is_handed_the_instance_when_it_asks() -> None:
    def asks(*, instance: Any, name: str = "") -> None: ...
    def does_not(*, name: str = "") -> None: ...

    marker = object()
    assert build_kwargs(asks, {}, injections=(("instance", marker),))["instance"] is marker
    assert "instance" not in build_kwargs(does_not, {}, injections=(("instance", marker),))


def test_a_licence_key_is_added_beside_the_others(install, monkeypatch) -> None:
    """One key per application sold apart: add_license_key keeps the others (the first one, when there is none, is
    the [license] key — as set_license_key sets it), a renewal replaces the key it renews."""
    app, folder = install
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(licensing, "_cached_key", priv.public_key())
    now = int(time.time())
    sx1 = _key(priv, {"customer": "Acme", "apps": ["sx1"], "jti": "S", "exp": now + 3600})
    jde = _key(priv, {"customer": "Acme", "apps": ["jde"], "jti": "J", "exp": now + 3600})
    jde_renewed = _key(priv, {"customer": "Acme", "apps": ["jde"], "jti": "J", "exp": now + 400 * 86400})
    with TestClient(app) as client:
        instance = app.state.instance
        with pytest.raises(PermissionError):
            client.portal.call(_as(USER, lambda: instance.add_license_key(sx1)))
        for k in (sx1, jde):
            client.portal.call(_as(ADMIN, lambda k=k: instance.add_license_key(k)))
        lic = instance.license()
        assert lic.valid and lic.apps == ["sx1", "jde"] and [k.licence_id for k in lic.keys] == ["S", "J"]
        got = client.portal.call(_as(ADMIN, lambda: instance.add_license_key(jde_renewed)))
        assert [k.licence_id for k in got.keys] == ["S", "J"] and got.keys[1].expires_at == now + 400 * 86400
        saved = tomllib.loads((folder / "app.toml").read_text())["license"]
        assert decrypt(saved["key"], MASTER) == sx1 and [decrypt(k, MASTER) for k in saved["keys"]] == [jde_renewed]
        with pytest.raises(ValueError):
            client.portal.call(_as(ADMIN, lambda: instance.add_license_key("not-a-key")))


def test_the_settings_save_encrypts_each_key_and_keeps_one_per_licence(install, monkeypatch) -> None:
    app, folder = install
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(licensing, "_cached_key", priv.public_key())
    now = int(time.time())
    sx1_old = _key(priv, {"customer": "Acme", "apps": ["sx1"], "jti": "S", "exp": now - 60})
    sx1_new = _key(priv, {"customer": "Acme", "apps": ["sx1"], "jti": "S", "exp": now + 200 * 86400})
    jde = _key(priv, {"customer": "Acme", "apps": ["jde"], "jti": "J", "exp": now + 3600})
    with TestClient(app) as client:
        tok = client.post("/auth/login", json={"username": "admin", "password": "adminpw"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        r = client.put("/admin/config/app/parsed", json={"license": {"key": sx1_old, "keys": [jde, sx1_new, ""]}}, headers=h)
        assert r.status_code == 200, r.text
        text = (folder / "app.toml").read_text()
        saved = tomllib.loads(text)["license"]
        assert decrypt(saved["key"], MASTER) == sx1_new and [decrypt(k, MASTER) for k in saved["keys"]] == [jde]
        assert all(k not in text for k in (sx1_old, sx1_new, jde))                              # never in the clear
        status = client.get("/api/license", headers=h).json()
        assert status["valid"] and status["apps"] == ["sx1", "jde"]
        assert [k["licence_id"] for k in status["keys"]] == ["S", "J"]                           # the renewal in its place
        # the form saved again untouched (the ciphertext round-trips): the keys do not change
        got = client.get("/admin/config/app/parsed", headers=h).json()["license"]
        assert got["keys"] == saved["keys"]
        assert client.put("/admin/config/app/parsed", json={"license": got}, headers=h).status_code == 200
        again = tomllib.loads((folder / "app.toml").read_text())["license"]
        assert (again["key"], again["keys"]) == (saved["key"], saved["keys"])
        # every key removed: restricted, nothing left
        assert client.put("/admin/config/app/parsed", json={"license": {"key": "", "keys": []}}, headers=h).status_code == 200
        assert "keys" not in tomllib.loads((folder / "app.toml").read_text())["license"] and not app.state.license.valid
