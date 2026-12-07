"""OIDC sign-in: the account created at the first sign-in (``[oidc] auto_create``, ``allowed_domains``,
``default_roles``) and the roles the identity provider sends (``roles_claim`` → ``role_map`` /
``match_role_names``), on both auth backends and through the callback route with a faked provider."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient

from liberty.auth import oidc_roles
from liberty.auth.authstore import AuthBackend, DbAuthBackend, TomlAuthBackend, load_auth
from liberty.auth.db import AuthDatabase
from liberty.auth.oidc_roles import (
    AMBIGUOUS,
    DOMAIN_REFUSED,
    LINKED_ELSEWHERE,
    NO_ACCOUNT,
    OIDCRefused,
    claim_list,
    claim_value,
    creation_refused,
    roles_from_claims,
    sync_roles,
)
from liberty.auth.service import AuthService
from liberty.config import AppSettings, AuthSettings, ConnectorSettings, OIDCSettings, Settings
from liberty.connectors.config import PoolConfig
from liberty.connectors.db import PoolRegistry
from liberty.main import create_app

KNOWN = {"admin", "reader", "writer", "auditor"}


# ── the pure helpers ──────────────────────────────────────────────────────────────────────


def test_claim_value_flat_nested_and_dotted_name() -> None:
    claims = {"realm_access": {"roles": ["a", "b"]}, "http://x.test/claims/group": "g1", "groups": ["x"]}
    assert claim_value(claims, "groups") == ["x"]
    assert claim_value(claims, "realm_access.roles") == ["a", "b"]
    assert claim_value(claims, "http://x.test/claims/group") == "g1"      # a name with dots, read as it is
    assert claim_value(claims, "realm_access.missing") is None
    assert claim_value(claims, "") is None


def test_claim_list_list_or_string() -> None:
    assert claim_list(["a", " b ", "", "a"]) == ["a", "b"]
    assert claim_list("a b,c ,  d") == ["a", "b", "c", "d"]
    assert claim_list(42) == ["42"]
    assert claim_list(None) == [] and claim_list({"a": 1}) == []


def test_roles_from_claims_map_names_unknown_and_off(caplog) -> None:
    s = OIDCSettings(roles_claim="groups", role_map={"Liberty-Admins": ["admin", "ghost"], "Readers": "reader"})
    oidc_roles._warned.clear()
    with caplog.at_level(logging.WARNING, logger="liberty.auth.oidc_roles"):
        assert roles_from_claims({"groups": ["Liberty-Admins", "Readers", "writer", "Other"]}, s, KNOWN) == {"admin", "reader"}
        roles_from_claims({"groups": ["Liberty-Admins"]}, s, KNOWN)
    assert sum("ghost" in r.getMessage() for r in caplog.records) == 1          # logged once
    # a value equal to a role's id, without an entry
    s2 = s.model_copy(update={"match_role_names": True})
    assert roles_from_claims({"groups": "writer Other"}, s2, KNOWN) == {"writer"}
    # the claim absent → the provider gives none (the roles it gave go)
    assert roles_from_claims({}, s, KNOWN) == set()
    # no roles_claim → roles left as they are
    assert roles_from_claims({"groups": ["Readers"]}, OIDCSettings(), KNOWN) is None
    # Entra ID's group overage: the claim left out of the token → roles left as they are
    assert roles_from_claims({"_claim_names": {"groups": "src1"}}, s, KNOWN) is None


def test_role_map_setting_reads_one_role_or_many() -> None:
    s = OIDCSettings.model_validate({"role_map": {"A": "admin", "B": ["reader", " "], " ": ["x"]}, "allowed_domains": ["corp.test", ""]})
    assert s.role_map == {"A": ["admin"], "B": ["reader"]} and s.allowed_domains == ["corp.test"]
    assert OIDCSettings().auto_create is True                     # accounts are created at first sign-in, as before


def test_sync_roles_rules() -> None:
    # added, removed when no longer sent, hand-given kept
    assert sync_roles(["manual", "old"], ["old"], {"new"}) == (["manual", "new"], ["new"])
    # a role held by hand that the provider also sends stays the operator's: kept when the provider stops
    roles, idp = sync_roles(["manual"], [], {"manual"})
    assert roles == ["manual"] and idp == []
    assert sync_roles(roles, idp, set()) == (["manual"], [])


def test_creation_refused_by_domain() -> None:
    assert creation_refused({}, "a@corp.test", []) is None
    assert creation_refused({}, "a@Corp.Test", ["@corp.test"]) is None
    assert "not among" in (creation_refused({}, "a@evil.test", ["corp.test"]) or "")
    assert creation_refused({}, None, ["corp.test"])
    assert creation_refused({"email_verified": False}, "a@corp.test", ["corp.test"])


# ── both backends ─────────────────────────────────────────────────────────────────────────


@pytest_asyncio.fixture(params=["toml", "db"])
async def backend(request, tmp_path) -> AsyncIterator[AuthBackend]:
    if request.param == "toml":
        b: AuthBackend = TomlAuthBackend(tmp_path / "auth.toml")
        await b.ready()
        pools = None
    else:
        pools = PoolRegistry({"default": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'auth.db'}")})
        b = DbAuthBackend(AuthDatabase(pools, "default"))
        await b.ready()
    for name in sorted(KNOWN):
        await b.get_or_create_role(name, permissions=[f"x:{name}"])
    yield b
    if pools is not None:
        await pools.dispose()


async def test_auto_create_off_refuses_an_unknown_person(backend: AuthBackend) -> None:
    with pytest.raises(OIDCRefused) as exc:
        await backend.provision_oidc_user({"sub": "s1", "preferred_username": "jane"}, create=False)
    assert exc.value.code == NO_ACCOUNT
    assert await backend.get_by_username("jane") is None


async def test_auto_create_on_creates_without_password(backend: AuthBackend) -> None:
    u = await backend.provision_oidc_user(
        {"sub": "s1", "preferred_username": "jane", "email": "jane@corp.test", "name": "Jane"},
        create=True, allowed_domains=["corp.test"], default_roles=["reader"], idp_roles={"writer"},
    )
    assert u.username == "jane" and u.provider == "oidc" and u.password_hash is None
    assert u.email == "jane@corp.test" and u.full_name == "Jane"
    assert u.roles == ["reader", "writer"] and u.idp_roles == ["writer"]
    assert await backend.authenticate("jane", "anything") is None
    # signed in again with create off: the account exists, found by its subject
    again = await backend.provision_oidc_user({"sub": "s1", "preferred_username": "jane"}, create=False)
    assert again.username == "jane"


async def test_domain_refused(backend: AuthBackend) -> None:
    with pytest.raises(OIDCRefused) as exc:
        await backend.provision_oidc_user(
            {"sub": "s2", "preferred_username": "eve", "email": "eve@evil.test"}, create=True, allowed_domains=["corp.test"],
        )
    assert exc.value.code == DOMAIN_REFUSED
    assert await backend.get_by_username("eve") is None


async def test_roles_synced_hand_given_kept(backend: AuthBackend) -> None:
    claims = {"sub": "s3", "preferred_username": "max"}
    await backend.provision_oidc_user(claims, idp_roles={"writer", "auditor"})
    await backend.assign_roles("max", ["reader"])                                 # given by hand in Liberty
    u = await backend.provision_oidc_user(claims, idp_roles={"writer"})           # auditor no longer sent
    assert u.roles == ["reader", "writer"] and u.idp_roles == ["writer"]
    u = await backend.provision_oidc_user(claims, idp_roles=set())                # nothing sent
    assert u.roles == ["reader"] and u.idp_roles == []
    u = await backend.provision_oidc_user(claims, idp_roles=None)                 # roles not taken from the provider
    assert u.roles == ["reader"]
    assert (await backend.get_by_username("max")).public_dict()["idp_roles"] == []


async def test_existing_account_is_linked_by_username(backend: AuthBackend) -> None:
    # an account made in Liberty without a password: the first sign-in of that username takes it
    await backend.create_user("sso", roles=["reader"])
    u = await backend.provision_oidc_user({"sub": "s4", "preferred_username": "sso"}, create=False, idp_roles={"writer"})
    assert u.username == "sso" and u.provider == "oidc" and u.provider_subject == "s4"
    assert u.roles == ["reader", "writer"] and u.idp_roles == ["writer"]
    # an account with a local password is linked too (even with auto-create on: never a second account): it signs in
    # through the SSO only from then on — its local password goes (it could no longer be changed)
    await backend.create_user("pw", password="local-password", roles=["auditor"])
    u = await backend.provision_oidc_user({"sub": "s5", "preferred_username": "pw"}, create=True)
    assert u.username == "pw" and u.provider_subject == "s5" and u.roles == ["auditor"]
    assert await backend.authenticate("pw", "local-password") is None
    assert len(await backend.list_users()) == 2
    # a third identity with that username: the account is linked to another one → refused
    with pytest.raises(OIDCRefused) as exc:
        await backend.provision_oidc_user({"sub": "s5-other", "preferred_username": "pw"}, create=True)
    assert exc.value.code == LINKED_ELSEWHERE


async def test_existing_account_is_linked_by_verified_email(backend: AuthBackend) -> None:
    await backend.create_user("jdoe", password="local-password", email="John.Doe@Corp.test")
    claims = {"sub": "e1", "preferred_username": "john.doe@corp.test", "email": "john.doe@corp.test"}
    # unverified: not matched (with auto-create off, refused; nothing linked)
    with pytest.raises(OIDCRefused) as exc:
        await backend.provision_oidc_user({**claims, "email_verified": False}, create=False)
    assert exc.value.code == NO_ACCOUNT
    assert (await backend.get_by_username("jdoe")).provider_subject is None
    # verified (case-insensitive): linked
    u = await backend.provision_oidc_user({**claims, "email_verified": True}, create=True)
    assert u.username == "jdoe" and u.provider == "oidc" and u.provider_subject == "e1"
    assert len(await backend.list_users()) == 1


async def test_two_accounts_with_the_email_refused(backend: AuthBackend) -> None:
    await backend.create_user("a1", password="local-password", email="dup@corp.test")
    await backend.create_user("a2", password="local-password", email="DUP@corp.test")
    with pytest.raises(OIDCRefused) as exc:
        await backend.provision_oidc_user({"sub": "d1", "preferred_username": "dupe", "email": "dup@corp.test"}, create=True)
    assert exc.value.code == AMBIGUOUS
    assert len(await backend.list_users()) == 2


async def test_account_linked_elsewhere_by_email_refused(backend: AuthBackend) -> None:
    await backend.provision_oidc_user({"sub": "first", "preferred_username": "lee", "email": "lee@corp.test"})
    with pytest.raises(OIDCRefused) as exc:
        await backend.provision_oidc_user({"sub": "second", "preferred_username": "lee2", "email": "lee@corp.test"})
    assert exc.value.code == LINKED_ELSEWHERE


async def test_disabled_account_left_as_it_is(backend: AuthBackend) -> None:
    claims = {"sub": "s6", "preferred_username": "off"}
    await backend.provision_oidc_user(claims, idp_roles={"writer"})
    await backend.set_active("off", False)
    u = await backend.provision_oidc_user(claims, idp_roles={"admin"})
    assert not u.is_active and u.roles == ["writer"]


async def test_nested_claims_for_username_and_attributes(backend: AuthBackend) -> None:
    u = await backend.provision_oidc_user(
        {"sub": "s7", "profile": {"login": "nest"}, "org": {"company": "00050"}},
        username_claim="profile.login", attribute_claims={"company": "org.company"},
    )
    assert u.username == "nest" and u.attributes == {"company": "00050"}


def test_toml_keeps_idp_roles_in_the_file(tmp_path) -> None:
    b = TomlAuthBackend(tmp_path / "auth.toml")
    asyncio.run(b.get_or_create_role("writer"))
    asyncio.run(b.provision_oidc_user({"sub": "s", "preferred_username": "t"}, idp_roles={"writer", "ghost"}))
    u = load_auth(b.path).users["t"]
    assert u.roles == ["writer"] and u.idp_roles == ["writer"]                    # a role Liberty lacks is not given


# ── the callback route, with a faked provider ─────────────────────────────────────────────


class _FakeOIDC:
    def __init__(self, settings: OIDCSettings) -> None:
        self.settings = settings
        self.claims: dict[str, Any] = {}

    async def authorize_access_token(self, request) -> dict[str, Any]:
        return {"userinfo": dict(self.claims)}

    def redirect_uri(self, request) -> str:  # pragma: no cover — not reached
        return "http://test/auth/oidc/callback"


@pytest.fixture
def oidc_app(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'auth.db'}"

    async def seed() -> None:
        pools = PoolRegistry({"default": PoolConfig(url=db_url)})
        db = AuthDatabase(pools, "default")
        await db.create_schema()
        async with db.session() as s:
            svc = AuthService(s)
            for name in ("admin", "reader", "writer"):
                await svc.get_or_create_role(name, permissions=[f"x:{name}"])
            await svc.create_user("off", is_active=False, provider="oidc", provider_subject="s-off")
        await pools.dispose()

    asyncio.run(seed())
    conn_toml = tmp_path / "connectors.toml"
    conn_toml.write_text(f'[pools.default]\nurl = "{db_url}"\n')
    settings = Settings(
        app=AppSettings(static_dir=""), connectors=ConnectorSettings(config_path=Path(conn_toml)),
        auth=AuthSettings(backend="db", jwt_secret="oidc-sync-test-secret-key-32-bytes!", pool="default"),
    )
    return create_app(settings)


def _me(client: TestClient, token: str) -> dict[str, Any]:
    return client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).json()


def test_callback_creates_maps_roles_and_refuses(oidc_app) -> None:
    s = OIDCSettings(
        enabled=True, discovery_url="https://idp.test/.well-known", allowed_domains=["corp.test"],   # auto_create: on by default
        default_roles=["reader", "ghost"], roles_claim="realm_access.roles", role_map={"lib-admins": ["admin"]},
        match_role_names=True,
    )
    fake = _FakeOIDC(s)
    with TestClient(oidc_app) as client:
        oidc_app.state.oidc = fake
        fake.claims = {"sub": "k1", "preferred_username": "kim", "email": "kim@corp.test",
                       "realm_access": {"roles": ["lib-admins", "writer", "offline_access"]}}
        r = client.get("/auth/oidc/callback")
        assert r.status_code == 200, r.text
        me = _me(client, r.json()["access_token"])                  # the roles are in this very session
        assert me["username"] == "kim" and sorted(me["roles"]) == ["admin", "reader", "writer"]
        # next sign-in: writer no longer sent → gone; reader (a default role, given by Liberty) kept
        fake.claims["realm_access"] = {"roles": ["lib-admins"]}
        me = _me(client, client.get("/auth/oidc/callback").json()["access_token"])
        assert sorted(me["roles"]) == ["admin", "reader"]
        # a domain outside the list → 403
        fake.claims = {"sub": "k2", "preferred_username": "out", "email": "out@evil.test"}
        assert client.get("/auth/oidc/callback").status_code == 403
        # a disabled account → 403; the SPA gets the reason in the fragment
        fake.claims = {"sub": "s-off", "preferred_username": "off"}
        assert client.get("/auth/oidc/callback").status_code == 403
        fake.settings = s.model_copy(update={"frontend_redirect": "https://app.test/oidc/callback"})
        r = client.get("/auth/oidc/callback", follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].endswith("#error=disabled")
        # auto-create off: an unknown person is refused
        fake.settings = s.model_copy(update={"auto_create": False, "frontend_redirect": "https://app.test/oidc/callback"})
        fake.claims = {"sub": "k3", "preferred_username": "new", "email": "new@corp.test"}
        r = client.get("/auth/oidc/callback", follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].endswith("#error=no_account")
