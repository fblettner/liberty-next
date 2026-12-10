"""An ``oauth2`` connector signing in with its credentials in a body and sending the token in the server's own header —
JD Edwards AIS when its WebLogic refuses HTTP Basic: ``/tokenrequest`` with ``username`` / ``password``, the token in
``jde-AIS-Auth``, 444 when the session has ended. The mock server behaves as the demo AIS did when tried (2026-12-10):
a sign-in sent WITH a token gives that same session back, the token in a body wins over the one in the header."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from liberty.connectors.api import APIConnector, api_session_scope
from liberty.connectors.config import ApiConnectorConfig


class Ais:
    def __init__(self) -> None:
        self.sessions: set[str] = set()
        self.signins: list[dict] = []
        self.calls: list[tuple[str, dict, dict]] = []
        self.signin_delay = 0.0

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/jderest/v2/")
        body = json.loads(request.content or b"{}")
        headers = {k.lower(): v for k, v in request.headers.items()}
        self.calls.append((path, body, headers))
        if path == "tokenrequest":
            given = headers.get("jde-ais-auth")
            if given in self.sessions:                              # AIS: the session of the token sent
                return httpx.Response(200, json={"userInfo": {"token": given}})
            if (body.get("username"), body.get("password")) != ("JDE", 'p"w'):
                return httpx.Response(403, json={"message": "Authorization Failure"})
            self.signins.append(body)
            if self.signin_delay:
                await asyncio.sleep(self.signin_delay)
            token = f"T{len(self.signins)}"
            self.sessions.add(token)
            return httpx.Response(200, json={"userInfo": {"token": token}})
        if path == "tokenrequest/logout":
            self.sessions.discard(body.get("token"))
            return httpx.Response(200, json={})
        token = body.get("token") or headers.get("jde-ais-auth")     # the body's wins
        if token not in self.sessions:
            return httpx.Response(444, json={"message": "Invalid Token: Please Request a New Token"})
        return httpx.Response(200, json={"rows": 1, "session": token})


CONFIG = {
    "type": "api",
    "base_url": "https://ais.test/jderest/v2",
    "auth_type": "oauth2",
    "auth_username": "JDE", "auth_password": 'p"w',
    "auth_token_endpoint": "/tokenrequest",
    "auth_token_body": '{"deviceName": "liberty", "username": "{{username}}", "password": "{{password}}"}',
    "auth_token_field": "userInfo.token",
    "auth_token_header": "jde-AIS-Auth",
    "auth_token_refresh_on": [444],
    "default_headers": {"jde-AIS-Auth-Device": "liberty"},
    "session_start": "session_in", "session_field": "userInfo.token", "session_end": "session_out",
    "endpoints": [
        {"name": "data", "method": "POST", "path": "/dataservice", "body": '{"targetName": "F0101"}'},
        {"name": "session_in", "method": "POST", "path": "/tokenrequest",
         "body": '{"deviceName": "liberty", "username": "{{username}}", "password": "{{password}}"}'},
        {"name": "session_out", "method": "POST", "path": "/tokenrequest/logout", "body": '{"token": "{{session}}"}'},
        {"name": "stack", "method": "POST", "path": "/appstack", "body": '{"token": "{{session}}"}'},
    ],
}


def _ais(server: Ais, **changes) -> APIConnector:
    cfg = ApiConnectorConfig.model_validate({**CONFIG, **changes})
    return APIConnector("ais", cfg, client=httpx.AsyncClient(transport=httpx.MockTransport(server)))


@pytest.mark.asyncio
async def test_the_token_goes_in_the_servers_header_never_basic() -> None:
    server = Ais()
    ais = _ais(server)
    try:
        first, second = await ais.call("data"), await ais.call("data")
        assert first.success and second.success and first.json["session"] == "T1"
        assert len(server.signins) == 1                                  # kept between calls
        # the sign-in: the credentials in its body, a quote in the password kept inside its string
        assert server.signins[0] == {"deviceName": "liberty", "username": "JDE", "password": 'p"w'}
        for _, _, headers in server.calls:
            assert "authorization" not in headers                        # never Basic, never Bearer
        _, _, headers = server.calls[-1]
        assert headers["jde-ais-auth"] == "T1" and headers["jde-ais-auth-device"] == "liberty"
    finally:
        await ais.aclose()


@pytest.mark.asyncio
async def test_an_ended_session_is_signed_in_again_once() -> None:
    server = Ais()
    ais = _ais(server)
    try:
        assert (await ais.call("data")).success
        server.sessions.clear()                                          # its timeout on the server
        again = await ais.call("data")
        assert again.success and again.json["session"] == "T2"
        assert len(server.signins) == 2
        # a 444 is not a refresh unless it is said: the default (401) leaves the answer as it is
        plain = _ais(Ais(), auth_token_refresh_on=[401])
        await plain.call("data")
        plain_server = plain._client._transport.handler                  # type: ignore[attr-defined]
        plain_server.sessions.clear()
        refused = await plain.call("data")
        assert refused.status_code == 444 and len(plain_server.signins) == 1
        await plain.aclose()
    finally:
        await ais.aclose()


@pytest.mark.asyncio
async def test_calls_that_start_together_share_one_sign_in() -> None:
    server = Ais()
    server.signin_delay = 0.05
    ais = _ais(server)
    try:
        results = await asyncio.gather(*(ais.call("data") for _ in range(6)))
        assert all(r.success for r in results) and len(server.signins) == 1
        server.sessions.clear()                                          # all refused together: one new sign-in
        results = await asyncio.gather(*(ais.call("data") for _ in range(6)))
        assert all(r.success for r in results) and len(server.signins) == 2
    finally:
        await ais.aclose()


@pytest.mark.asyncio
async def test_a_runs_session_is_its_own_and_its_sign_out_leaves_the_shared_one() -> None:
    server = Ais()
    ais = _ais(server)
    try:
        assert (await ais.call("data")).json["session"] == "T1"          # the connector's token
        async with api_session_scope():
            inside = await ais.call("stack")
        assert inside.success and inside.json["session"] == "T2"         # a session of its own, not T1 given back
        session_calls = [(p, h) for p, _, h in server.calls if p.startswith("tokenrequest")]
        assert all("jde-ais-auth" not in h for _, h in session_calls)    # started and ended without the shared token
        assert server.sessions == {"T1"}                                 # T2 ended, T1 untouched
        after = await ais.call("data")
        assert after.success and after.json["session"] == "T1" and len(server.signins) == 2
    finally:
        await ais.aclose()


@pytest.mark.asyncio
async def test_a_refused_sign_in_sends_nothing_and_says_why() -> None:
    server = Ais()
    ais = _ais(server, auth_password="wrong")
    try:
        result = await ais.call("data")
        assert not result.success and result.status_code == 0
        assert "refused (HTTP 403)" in result.error and "Authorization Failure" in result.error
        assert [p for p, _, _ in server.calls] == ["tokenrequest"]       # the data call was not sent
    finally:
        await ais.aclose()


@pytest.mark.asyncio
async def test_without_a_header_the_token_stays_a_bearer() -> None:
    server = Ais()
    ais = _ais(server, auth_token_header=None)
    try:
        await ais.call("data")
        path, _, headers = server.calls[1]                               # the call after the sign-in
        assert path == "dataservice"
        assert headers["authorization"] == "Bearer T1" and "jde-ais-auth" not in headers
    finally:
        await ais.aclose()
