"""Users duplicated, disabled / enabled and removed — the store (both backends), the ``/admin/access`` routes,
``liberty-admin``, and every way in refusing a disabled account."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from liberty.admin_cli import main as admin_main
from liberty.auth.authstore import DbAuthBackend, TomlAuthBackend, duplicate_user, is_last_superuser, load_auth, save_auth
from liberty.auth.db import AuthDatabase
from liberty.auth.dependencies import get_oidc
from liberty.auth.oauth import OAUTH_REFRESH, _client_tag
from liberty.auth.routes import _password_fingerprint, principal_from_api_token, principal_from_personal_token
from liberty.auth.service import AuthError, AuthService
from liberty.auth.tokens import TokenError
from liberty.config import AISettings, AppSettings, AuthSettings, ConnectorSettings, OIDCSettings, Settings
from liberty.connectors.config import PoolConfig
from liberty.connectors.db import PoolRegistry
from liberty.main import create_app


# ── the store, both backends ───────────────────────────────────────────────────────────────


@pytest.fixture(params=["toml", "db"])
async def backend(request, tmp_path):
    if request.param == "toml":
        yield TomlAuthBackend(tmp_path / "auth.toml")
        return
    pools = PoolRegistry({"default": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'auth.db'}")})
    b = DbAuthBackend(AuthDatabase(pools, "default"))
    await b.ready()
    yield b
    await pools.dispose()


async def _seed(b) -> None:
    await b.get_or_create_role("admin", permissions=["*"])
    await b.get_or_create_role("reader", permissions=["sql:shop:orders"])
    await b.get_or_create_role("dev", permissions=["liberty:develop"])
    await b.create_user("root", password="rootpw-123", is_superuser=True, roles=["admin"])
    await b.create_user("alice", password="alicepw-123", email="alice@x.test", full_name="Alice", roles=["reader", "dev"],
                        attributes={"company": ["00001", "00050"], "jde_user": "ALICE"}, must_change_password=True)


async def test_a_duplicate_holds_the_security_of_the_original(backend) -> None:
    await _seed(backend)
    await backend.set_active("alice", False)                       # the original disabled: the copy is enabled
    bob = await duplicate_user(backend, "alice", "bob", password="bobpw-1234", email="bob@x.test", full_name="Bob")
    assert bob.username == "bob" and bob.email == "bob@x.test" and bob.full_name == "Bob" and bob.provider == "local"
    assert bob.roles == ["dev", "reader"] and bob.attributes == {"company": ["00001", "00050"], "jde_user": "ALICE"}
    assert set(bob.permissions) == {"liberty:develop", "sql:shop:orders"} and not bob.is_superuser
    assert bob.is_active and not bob.must_change_password and bob.provider_subject is None
    # its own password, not the original's
    assert await backend.authenticate("bob", "bobpw-1234") is not None
    assert await backend.authenticate("bob", "alicepw-123") is None
    # the superuser flag is copied; no password: no local sign-in, as an account added without one
    root2 = await duplicate_user(backend, "root", "root2")
    assert root2.is_superuser and root2.roles == ["admin"] and root2.password_hash is None
    assert await backend.authenticate("root2", "") is None
    # a temporary password
    assert (await duplicate_user(backend, "alice", "carol", password="carolpw-123", must_change_password=True)).must_change_password
    with pytest.raises(AuthError, match="already exists"):
        await duplicate_user(backend, "alice", "bob", password="whatever-123")
    with pytest.raises(AuthError, match="unknown user"):
        await duplicate_user(backend, "ghost", "dan")


async def test_a_role_gone_from_the_file_is_left_out(tmp_path) -> None:
    b = TomlAuthBackend(tmp_path / "auth.toml")
    await _seed(b)
    f = load_auth(b.path)
    f.users["alice"].roles.append("gone")                           # a hand edit naming a role that is not there
    save_auth(b.path, f)
    assert (await duplicate_user(b, "alice", "bob")).roles == ["dev", "reader"]


async def test_a_removed_account_is_gone_and_its_roles_stay(backend) -> None:
    await _seed(backend)
    gone = await backend.delete_user("alice")
    assert gone.username == "alice"
    assert await backend.get_by_username("alice") is None
    assert await backend.authenticate("alice", "alicepw-123") is None
    assert [u.username for u in await backend.list_users()] == ["root"]
    assert {n for n, *_ in await backend.list_roles()} == {"admin", "dev", "reader"}
    await backend.delete_role("reader")                             # nobody holds it any more (the role links went)
    with pytest.raises(AuthError, match="unknown user"):
        await backend.delete_user("alice")
    # the name can be taken again: a new account
    assert (await backend.create_user("alice", password="other-pw-123")).roles == []


async def test_the_last_enabled_superuser(backend) -> None:
    await _seed(backend)
    assert await is_last_superuser(backend, "root")
    assert not await is_last_superuser(backend, "alice") and not await is_last_superuser(backend, "ghost")
    await duplicate_user(backend, "root", "root2", password="root2pw-123")
    assert not await is_last_superuser(backend, "root")
    await backend.set_active("root2", False)                       # a disabled superuser does not count
    assert await is_last_superuser(backend, "root")


# ── the routes ──────────────────────────────────────────────────────────────────────────────

SECRET = "access-users-test-secret-0123456789abcdef"


def _app(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'auth.db'}"
    conn_toml = tmp_path / "connectors.toml"
    conn_toml.write_text(f'[pools.default]\nurl = "{db_url}"\n')

    async def seed() -> None:
        pools = PoolRegistry({"default": PoolConfig(url=db_url)})
        db = AuthDatabase(pools, "default")
        await db.create_schema()
        async with db.session() as s:
            svc = AuthService(s)
            await svc.get_or_create_role("admin", permissions=["*"])
            await svc.get_or_create_role("mcp", permissions=["mcp:use", "token:api", "sql:shop:orders"])
            await svc.create_user("admin", password="adminpw-123", is_superuser=True, roles=["admin"])
            await svc.create_user("bob", password="bobpw-123", roles=["mcp"], attributes={"company": ["00001"]})
        await pools.dispose()

    asyncio.run(seed())
    return create_app(Settings(
        app=AppSettings(static_dir=""), connectors=ConnectorSettings(config_path=Path(conn_toml)),
        auth=AuthSettings(backend="db", jwt_secret=SECRET, pool="default"),
        ai=AISettings(enabled=True, api_key="", config_path=tmp_path / "ai.toml", mcp_enabled=True),
    ))


@pytest.fixture
def app(tmp_path):
    return _app(tmp_path)


def _login(client: TestClient, user: str, password: str) -> dict:
    r = client.post("/auth/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def _h(pair: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {pair['access_token']}"}


def _sync(coro):
    async def go():
        return await coro
    return asyncio.run(go())


def test_duplicate_route(app) -> None:
    with TestClient(app) as client:
        h = _h(_login(client, "admin", "adminpw-123"))
        r = client.post("/admin/access/users/bob/duplicate", json={"username": " carol ", "password": "carolpw-123", "email": "c@x.test",
                                                                  "full_name": "Carol", "must_change_password": True}, headers=h)
        assert r.status_code == 201, r.text
        carol = r.json()
        assert carol["username"] == "carol" and carol["roles"] == ["mcp"] and carol["attributes"] == {"company": ["00001"]}
        assert carol["email"] == "c@x.test" and carol["must_change_password"] is True and carol["is_active"] is True
        assert client.post("/auth/login", json={"username": "carol", "password": "carolpw-123"}).status_code == 200
        # no password: an account that does not sign in here
        r = client.post("/admin/access/users/bob/duplicate", json={"username": "dan"}, headers=h)
        assert r.status_code == 201 and r.json()["must_change_password"] is False
        assert client.post("/admin/access/users/bob/duplicate", json={"username": "carol"}, headers=h).status_code == 409
        assert client.post("/admin/access/users/ghost/duplicate", json={"username": "eve"}, headers=h).status_code == 404
        assert client.post("/admin/access/users/bob/duplicate", json={"username": "eve", "password": "short"}, headers=h).status_code == 422
        # a superuser's route
        assert client.post("/admin/access/users/bob/duplicate", json={"username": "eve"},
                           headers=_h(_login(client, "bob", "bobpw-123"))).status_code == 403


def test_delete_route(app) -> None:
    with TestClient(app) as client:
        h = _h(_login(client, "admin", "adminpw-123"))
        assert client.delete("/admin/access/users/admin", headers=h).status_code == 400              # yourself
        assert client.delete("/admin/access/users/ghost", headers=h).status_code == 404
        assert client.delete("/admin/access/users/bob", headers=_h(_login(client, "bob", "bobpw-123"))).status_code == 403

        # what bob holds when he is removed: a session, a personal token, an API token, a client connected through OAuth
        bob = _login(client, "bob", "bobpw-123")
        personal = client.post("/auth/tokens", json={"days": 1}, headers=_h(bob)).json()["token"]
        api_token = client.post("/auth/tokens", json={"days": 1, "use": "api"}, headers=_h(bob)).json()["token"]
        bob_id = _sync(app.state.auth_backend.get_by_username("bob")).id
        grant = _sync(app.state.oauth_grants.create(user_id=bob_id, username="bob", client_name="Claude", expires_at=2_000_000_000))
        assert _sync(app.state.oauth_grants.list_for(bob_id))

        r = client.delete("/admin/access/users/bob", headers=h)
        assert r.status_code == 200 and r.json() == {"ok": True, "clients": 1}
        assert "bob" not in [u["username"] for u in client.get("/admin/access/users", headers=h).json()["users"]]
        assert client.post("/auth/login", json={"username": "bob", "password": "bobpw-123"}).status_code == 401
        assert client.post("/auth/refresh", json={"refresh_token": bob["refresh_token"]}).status_code == 401
        with pytest.raises(TokenError, match="inactive or gone"):
            _sync(principal_from_personal_token(personal, app.state.token_service, app.state.auth_backend))
        with pytest.raises(TokenError, match="inactive or gone"):
            _sync(principal_from_api_token(api_token, app.state.token_service, app.state.auth_backend))
        assert _sync(app.state.oauth_grants.list_for(bob_id)) == [] and not _sync(app.state.oauth_grants.active(grant))


def test_the_last_enabled_superuser_stays(app) -> None:
    with TestClient(app) as client:
        h = _h(_login(client, "admin", "adminpw-123"))
        client.post("/admin/access/users/admin/duplicate", json={"username": "root", "password": "rootpw-123"}, headers=h)
        # admin is no longer a superuser in the store (his token still says so): root is the last one
        _sync(app.state.auth_backend.set_superuser("admin", False))
        for call in (lambda: client.delete("/admin/access/users/root", headers=h),
                     lambda: client.patch("/admin/access/users/root", json={"is_active": False}, headers=h),
                     lambda: client.patch("/admin/access/users/root", json={"is_superuser": False}, headers=h)):
            r = call()
            assert r.status_code == 400 and "last enabled superuser" in r.json()["detail"]
        _sync(app.state.auth_backend.set_superuser("admin", True))
        assert client.delete("/admin/access/users/root", headers=h).status_code == 200


def test_a_disabled_user_cannot_get_in(app) -> None:
    """Every way in: the password, a refresh token, a personal token (MCP), an API token, the OAuth sign-in's
    refresh, OIDC. A session's refresh and its tokens are refused at their next use; enabled again, it all works."""
    with TestClient(app) as client:
        h = _h(_login(client, "admin", "adminpw-123"))
        bob = _login(client, "bob", "bobpw-123")
        personal = client.post("/auth/tokens", json={"days": 1}, headers=_h(bob)).json()["token"]
        api_token = client.post("/auth/tokens", json={"days": 1, "use": "api"}, headers=_h(bob)).json()["token"]
        oauth_client = client.post("/oauth/register", json={"client_name": "Claude", "redirect_uris": ["https://claude.ai/cb"]}).json()["client_id"]
        record = _sync(app.state.auth_backend.get_by_username("bob"))
        oauth_refresh = app.state.token_service.mint(OAUTH_REFRESH, {      # what the OAuth sign-in gave a client
            "sub": record.id, "pwf": _password_fingerprint(record.password_hash), "cid": _client_tag(oauth_client), "dl": 2_000_000_000,
        }, 3600).token

        r = client.patch("/admin/access/users/bob", json={"is_active": False}, headers=h)
        assert r.status_code == 200 and r.json()["is_active"] is False
        assert client.post("/auth/login", json={"username": "bob", "password": "bobpw-123"}).status_code == 401
        assert client.post("/auth/refresh", json={"refresh_token": bob["refresh_token"]}).status_code == 401
        with pytest.raises(TokenError, match="inactive"):
            _sync(principal_from_personal_token(personal, app.state.token_service, app.state.auth_backend))
        assert client.get("/api/connectors", headers={"Authorization": f"Bearer {api_token}"}).status_code == 401
        r = client.post("/oauth/token", data={"grant_type": "refresh_token", "client_id": oauth_client, "refresh_token": oauth_refresh})
        assert r.json()["error"] == "invalid_grant" and "inactive" in r.json()["error_description"]

        # OIDC: the provider vouches for him, Liberty does not let him in
        _sync(_link_oidc(app, "bob", "sub-bob"))

        class FakeOidc:
            settings = OIDCSettings(enabled=True)

            async def authorize_access_token(self, request):
                return {"userinfo": {"sub": "sub-bob", "preferred_username": "bob"}}

        app.dependency_overrides[get_oidc] = FakeOidc
        assert client.get("/auth/oidc/callback").status_code == 403

        # enabled again: everything works
        assert client.patch("/admin/access/users/bob", json={"is_active": True}, headers=h).json()["is_active"] is True
        assert client.post("/auth/login", json={"username": "bob", "password": "bobpw-123"}).status_code == 200
        assert _sync(principal_from_personal_token(personal, app.state.token_service, app.state.auth_backend)).username == "bob"
        assert client.get("/auth/oidc/callback").status_code == 200
        app.dependency_overrides.clear()


async def _link_oidc(app, username: str, sub: str) -> None:
    """Make *username* the account of an OIDC subject (as a first OIDC sign-in would have)."""
    from sqlalchemy import update

    from liberty.auth.models import User
    async with app.state.auth_backend.db.session() as s:
        await s.execute(update(User).where(User.username == username).values(provider="oidc", provider_subject=sub))


# ── an account made again under the same name is another account ─────────────────────────────


async def test_every_new_account_has_its_own_key(backend) -> None:
    await _seed(backend)
    keys = [(await backend.get_by_username(n)).account_key for n in ("root", "alice")]
    keys.append((await duplicate_user(backend, "alice", "bob")).account_key)
    assert all(keys) and len(set(keys)) == 3
    assert "account_key" not in (await backend.get_by_username("bob")).public_dict()
    # kept as it is by every change
    await backend.set_active("bob", False)
    await backend.set_attributes("bob", {"pole": "x"})
    assert (await backend.get_by_username("bob")).account_key == keys[2]


def test_a_user_of_the_file_without_a_key_stays_without(tmp_path) -> None:
    """auth.toml written before keys existed (or by hand): read without one, written back without one."""
    path = tmp_path / "auth.toml"
    path.write_text('[roles.admin]\npermissions = ["*"]\n\n[users.old]\nroles = ["admin"]\nsuperuser = true\n')
    b = TomlAuthBackend(path)
    assert _sync(b.get_by_username("old")).account_key is None
    _sync(b.set_active("old", True))
    _sync(b.create_user("new", password="newpw-1234"))
    f = load_auth(path)
    assert f.users["old"].account_key is None and f.users["new"].account_key
    assert "account_key" not in path.read_text().split("[users.new]")[0]


def _keys_app(tmp_path, kind: str):
    """An application on the TOML or the DB store, with ``admin`` and ``bob`` — bob without a password (an SSO
    account: his personal tokens' fingerprint is that of no password, the same for the account made again)."""
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'auth.db'}"
    conn_toml = tmp_path / "connectors.toml"
    conn_toml.write_text(f'[pools.default]\nurl = "{db_url}"\n')
    if kind == "toml":
        auth = AuthSettings(backend="toml", toml_path=tmp_path / "auth.toml", jwt_secret=SECRET)
        b = TomlAuthBackend(tmp_path / "auth.toml")
    else:
        auth = AuthSettings(backend="db", jwt_secret=SECRET, pool="default")
        pools = PoolRegistry({"default": PoolConfig(url=db_url)})
        b = DbAuthBackend(AuthDatabase(pools, "default"))

    async def seed() -> None:
        await b.ready()
        await b.get_or_create_role("admin", permissions=["*"])
        await b.get_or_create_role("mcp", permissions=["mcp:use", "sql:shop:orders"])
        await b.create_user("admin", password="adminpw-123", is_superuser=True, roles=["admin"])
        await b.create_user("bob", roles=["mcp"])
        if kind == "db":
            await pools.dispose()

    asyncio.run(seed())
    return create_app(Settings(
        app=AppSettings(static_dir=""), connectors=ConnectorSettings(config_path=Path(conn_toml)), auth=auth,
        ai=AISettings(enabled=True, api_key="", config_path=tmp_path / "ai.toml", mcp_enabled=True),
    ))


def _bob_tokens(app, client: TestClient) -> dict[str, str]:
    """What bob holds, minted as the routes mint them: a refresh token, a personal token, an OAuth refresh token."""
    tokens = app.state.token_service
    rec = _sync(app.state.auth_backend.get_by_username("bob"))
    pwf = _password_fingerprint(rec.password_hash)
    oauth_client = client.post("/oauth/register", json={"client_name": "Claude", "redirect_uris": ["https://claude.ai/cb"]}).json()["client_id"]
    ak = {"ak": rec.account_key} if rec.account_key else {}
    return {
        "refresh": tokens.refresh_token(subject=rec.id, account_key=rec.account_key).token,
        "personal": tokens.personal_token(subject=rec.id, password_fingerprint=pwf, ttl=3600, account_key=rec.account_key).token,
        "oauth": tokens.mint(OAUTH_REFRESH, {"sub": rec.id, "pwf": pwf, "cid": _client_tag(oauth_client), "dl": 2_000_000_000, **ak}, 3600).token,
        "client": oauth_client,
    }


def _bob_gets_in(app, client: TestClient, held: dict[str, str]) -> dict[str, bool]:
    personal = True
    try:
        _sync(principal_from_personal_token(held["personal"], app.state.token_service, app.state.auth_backend))
    except TokenError as exc:
        assert "inactive or gone" in str(exc)
        personal = False
    oauth = client.post("/oauth/token", data={"grant_type": "refresh_token", "client_id": held["client"], "refresh_token": held["oauth"]})
    return {
        "refresh": client.post("/auth/refresh", json={"refresh_token": held["refresh"]}).status_code == 200,
        "personal": personal,
        "oauth": oauth.status_code == 200,
    }


@pytest.mark.parametrize("kind", ["toml", "db"])
def test_the_tokens_of_a_removed_account_never_open_the_one_made_again(tmp_path, kind) -> None:
    app = _keys_app(tmp_path, kind)
    with TestClient(app) as client:
        h = _h(_login(client, "admin", "adminpw-123"))
        held = _bob_tokens(app, client)
        assert _bob_gets_in(app, client, held) == {"refresh": True, "personal": True, "oauth": True}
        assert client.delete("/admin/access/users/bob", headers=h).status_code == 200
        r = client.post("/admin/access/users", json={"username": "bob", "roles": ["mcp"]}, headers=h)
        assert r.status_code == 201
        # the same name, the same roles, no password either — another account: nothing of the first one opens it
        assert _bob_gets_in(app, client, held) == {"refresh": False, "personal": False, "oauth": False}
        # his own tokens do
        assert _bob_gets_in(app, client, _bob_tokens(app, client)) == {"refresh": True, "personal": True, "oauth": True}


@pytest.mark.parametrize("kind", ["toml", "db"])
def test_an_account_made_before_keys_keeps_its_tokens(tmp_path, kind) -> None:
    app = _keys_app(tmp_path, kind)
    with TestClient(app) as client:
        h = _h(_login(client, "admin", "adminpw-123"))
        _sync(_forget_key(app, kind, "bob"))                   # as an account made before this release
        held = _bob_tokens(app, client)                     # … holding tokens without a key
        assert "ak" not in app.state.token_service.decode(held["refresh"])
        assert _bob_gets_in(app, client, held) == {"refresh": True, "personal": True, "oauth": True}
        # removed and made again: they stop
        client.delete("/admin/access/users/bob", headers=h)
        client.post("/admin/access/users", json={"username": "bob", "roles": ["mcp"]}, headers=h)
        assert _bob_gets_in(app, client, held) == {"refresh": False, "personal": False, "oauth": False}


async def _forget_key(app, kind: str, username: str) -> None:
    backend = app.state.auth_backend
    if kind == "toml":
        f = load_auth(backend.path)
        f.users[username].account_key = None
        save_auth(backend.path, f)
        return
    from sqlalchemy import update

    from liberty.auth.models import User
    async with backend.db.session() as s:
        await s.execute(update(User).where(User.username == username).values(account_key=None))


def test_the_routes_put_the_key_in_the_tokens(app) -> None:
    with TestClient(app) as client:
        key = _sync(app.state.auth_backend.get_by_username("bob")).account_key
        pair = _login(client, "bob", "bobpw-123")
        decode = app.state.token_service.decode
        assert decode(pair["refresh_token"])["ak"] == key
        assert decode(client.post("/auth/refresh", json={"refresh_token": pair["refresh_token"]}).json()["refresh_token"])["ak"] == key
        assert decode(client.post("/auth/tokens", json={"days": 1}, headers=_h(pair)).json()["token"])["ak"] == key


# ── liberty-admin ───────────────────────────────────────────────────────────────────────────


def test_admin_cli_commands(tmp_path, capsys) -> None:
    app_toml = tmp_path / "app.toml"
    app_toml.write_text(f'[auth]\nbackend = "toml"\ntoml_path = "{tmp_path / "auth.toml"}"\n')
    conn_toml = tmp_path / "connectors.toml"
    conn_toml.write_text("")
    base = ["--config-app", str(app_toml), "--config-connectors", str(conn_toml)]

    def run(*args: str):
        rc = admin_main([*base, *args])
        out = capsys.readouterr().out
        return rc, (json.loads(out) if out.strip() else None)

    assert run("create-user", "root", "--password", "rootpw-123", "--superuser")[0] == 0
    assert run("create-role", "reader", "--permission", "sql:shop:orders")[0] == 0
    assert run("create-user", "alice", "--password", "alicepw-123", "--role", "reader", "--attribute", "company=00001,00050")[0] == 0

    rc, out = run("duplicate-user", "alice", "bob", "--email", "bob@x.test", "--must-change")
    assert rc == 0 and out["copied_from"] == "alice" and out["generated_password"]
    assert out["user"]["roles"] == ["reader"] and out["user"]["attributes"] == {"company": ["00001", "00050"]}
    assert out["user"]["must_change_password"] is True
    rc, out = run("duplicate-user", "alice", "carol", "--no-password")
    assert rc == 0 and "generated_password" not in out and out["user"]["roles"] == ["reader"]

    assert run("disable-user", "bob")[1]["user"]["is_active"] is False
    assert run("enable-user", "bob")[1]["user"]["is_active"] is True
    assert run("disable-user", "root")[0] == 2                    # the last enabled superuser
    assert run("delete-user", "root")[0] == 2
    rc, out = run("delete-user", "carol")
    assert rc == 0 and out["deleted"] == "carol"
    assert run("delete-user", "carol")[0] == 2
    assert sorted(u["username"] for u in run("list-users")[1]) == ["alice", "bob", "root"]
