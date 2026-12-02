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
