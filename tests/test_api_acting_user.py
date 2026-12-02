"""The acting user: an API connector signs in with its own account and names the signed-in user in a header, as a
short-lived signed token, on the endpoints marked for it (NomaUBL's X-Acting-User on its notification inbox)."""
from __future__ import annotations

import httpx
import jwt
import pytest

from liberty.auth.principal import Principal, current_principal
from liberty.connectors.api import APIConnector
from liberty.connectors.config import ApiConnectorConfig, EndpointDef, PoolConfig
from liberty.connectors.server import with_servers

SECRET = "a-secret-both-servers-share-0123456789"


def _cfg(**over) -> ApiConnectorConfig:
    fields = {"type": "api", "base_url": "https://srv.test", "auth_type": "bearer", "auth_token": "svc",
              "acting_user_header": "X-Acting-User", "acting_user_key": SECRET,
              "endpoints": [EndpointDef(name="inbox", path="/api/notifications", acting_user=True),
                            EndpointDef(name="invoices", path="/api/invoices")]}
    return ApiConnectorConfig(**{**fields, **over})


def _conn(cfg: ApiConnectorConfig, seen: list) -> APIConnector:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers)
        return httpx.Response(200, json={"success": True})
    return APIConnector("srv", cfg, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


@pytest.mark.asyncio
async def test_the_marked_endpoints_name_the_signed_in_user_beside_the_connectors_sign_in() -> None:
    seen: list = []
    conn = _conn(_cfg(), seen)
    token = current_principal.set(Principal(id="1", username="marie", attributes={"nomaubl_user": "mdupont"}))
    try:
        assert (await conn.call("inbox")).success
        h = seen[-1]
        assert h["authorization"] == "Bearer svc"                       # the connector's own account still signs in
        claims = jwt.decode(h["x-acting-user"], SECRET, algorithms=["HS256"])
        assert claims["sub"] == "marie" and 0 < claims["exp"] - claims["iat"] <= 300
        assert (await conn.call("invoices")).success
        assert "x-acting-user" not in seen[-1]                          # only where the endpoint asks for it
    finally:
        current_principal.reset(token)


@pytest.mark.asyncio
async def test_the_name_may_come_from_an_attribute_and_a_job_acts_as_the_connector() -> None:
    seen: list = []
    conn = _conn(_cfg(acting_user_attribute="nomaubl_user", acting_user_uppercase=True), seen)
    token = current_principal.set(Principal(id="1", username="marie", attributes={"nomaubl_user": "mdupont"}))
    try:
        await conn.call("inbox")
        assert jwt.decode(seen[-1]["x-acting-user"], SECRET, algorithms=["HS256"])["sub"] == "MDUPONT"
        assert conn.acting_name() == "MDUPONT"                          # what an application asks: whose rights to read
    finally:
        current_principal.reset(token)
    token = current_principal.set(Principal(id="2", username="paul"))   # no account set: his Liberty name
    try:
        await conn.call("inbox")
        assert jwt.decode(seen[-1]["x-acting-user"], SECRET, algorithms=["HS256"])["sub"] == "PAUL"
    finally:
        current_principal.reset(token)
    await conn.call("inbox")                                            # nobody signed in: no header
    assert "x-acting-user" not in seen[-1] and conn.acting_name() is None


@pytest.mark.asyncio
async def test_no_key_yet_the_connector_acts_and_the_server_pool_gives_the_key() -> None:
    seen: list = []
    conn = _conn(_cfg(acting_user_key=None), seen)
    token = current_principal.set(Principal(id="1", username="marie"))
    try:
        assert (await conn.call("inbox")).success
        assert "x-acting-user" not in seen[-1]                          # not set up yet: as before the header existed
    finally:
        current_principal.reset(token)
    cfg, problem = with_servers(_cfg(acting_user_key=None, server="nomaubl"),
                                {"nomaubl": PoolConfig(url="https://svc@nomaubl.test/", signing_key=SECRET)})
    assert problem is None and cfg.acting_user_key == SECRET


@pytest.mark.asyncio
async def test_acting_user_all_names_the_user_on_every_call_but_an_endpoint_may_opt_out() -> None:
    """``acting_user_all``: every endpoint names the signed-in user, unless it says ``acting_user = false`` (a call
    that must stay the connector's own — a job keeping accounts in step); nobody signed in: no header anywhere."""
    seen: list = []
    endpoints = [EndpointDef(name="invoices", path="/api/invoices"),
                 EndpointDef(name="users", path="/api/auth/users", acting_user=False),
                 EndpointDef(name="inbox", path="/api/notifications", acting_user=True)]
    conn = _conn(_cfg(acting_user_all=True, endpoints=endpoints), seen)
    assert conn.acts_for_user(endpoints[0]) and not conn.acts_for_user(endpoints[1]) and conn.acts_for_user(endpoints[2])
    token = current_principal.set(Principal(id="1", username="marie"))
    try:
        await conn.call("invoices")
        assert jwt.decode(seen[-1]["x-acting-user"], SECRET, algorithms=["HS256"])["sub"] == "marie"
        await conn.call("users")
        assert "x-acting-user" not in seen[-1] and seen[-1]["authorization"] == "Bearer svc"
        await conn.call("inbox")
        assert "x-acting-user" in seen[-1]
    finally:
        current_principal.reset(token)
    for name in ("invoices", "inbox"):                                  # a job, a server-side check: the connector acts
        await conn.call(name)
        assert "x-acting-user" not in seen[-1]
    off = _conn(_cfg(endpoints=endpoints), seen)                        # off (the default): only the endpoints marked
    assert not off.acts_for_user(endpoints[0]) and off.acts_for_user(endpoints[2])



def test_a_users_account_on_the_server_is_one_rule_for_every_caller() -> None:
    """``account_name``: what the acting-user header names — the attribute, else the Liberty name — for a job too."""
    conn = _conn(_cfg(acting_user_attribute="nomaubl_user"), [])
    assert conn.account_name("marie", {"nomaubl_user": "mdupont"}) == "mdupont"
    assert conn.account_name("marie", {"nomaubl_user": ["md2", "x"]}) == "md2"
    assert conn.account_name("paul", {}) == "paul" and conn.account_name("paul", None) == "paul"
    assert conn.account_name("  ", {"nomaubl_user": " "}) is None
    assert _conn(_cfg(acting_user_uppercase=True), []).account_name("paul") == "PAUL"


@pytest.mark.asyncio
async def test_a_skipped_role_or_a_superuser_is_never_named_even_where_an_endpoint_asks() -> None:
    """``acting_user_skip_roles`` / ``acting_user_skip_superusers``: those users' calls go as the connector's own account,
    on every endpoint — an endpoint's ``acting_user = true`` included (a server that refuses to be acted as an
    administrator); the others are still named."""
    seen: list = []
    conn = _conn(_cfg(acting_user_all=True, acting_user_skip_roles=["NomaUBL_Admin"], acting_user_skip_superusers=True), seen)
    for who in (Principal(id="1", username="ana", roles=("viewer", "nomaubl_admin")),
                Principal(id="2", username="root", is_superuser=True)):
        token = current_principal.set(who)
        try:
            for name in ("inbox", "invoices"):                          # "inbox" says acting_user = true: the skip wins
                assert (await conn.call(name)).success
                assert "x-acting-user" not in seen[-1] and seen[-1]["authorization"] == "Bearer svc"
            assert conn.acting_name() is None and conn.acting_user_token() is None
        finally:
            current_principal.reset(token)
    token = current_principal.set(Principal(id="3", username="marie", roles=("viewer",)))
    try:
        await conn.call("invoices")
        assert jwt.decode(seen[-1]["x-acting-user"], SECRET, algorithms=["HS256"])["sub"] == "marie"
    finally:
        current_principal.reset(token)
    assert conn.never_acts_for(["NOMAUBL_ADMIN"]) and conn.never_acts_for([], is_superuser=True)
    assert not conn.never_acts_for(["viewer"]) and not conn.never_acts_for(None)
    plain = _conn(_cfg(), seen)                                         # nothing set (the default): a superuser is named
    assert not plain.never_acts_for(["nomaubl_admin"], is_superuser=True)
    token = current_principal.set(Principal(id="2", username="root", is_superuser=True))
    try:
        await plain.call("inbox")
        assert jwt.decode(seen[-1]["x-acting-user"], SECRET, algorithms=["HS256"])["sub"] == "root"
    finally:
        current_principal.reset(token)
