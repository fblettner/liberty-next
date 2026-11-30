"""An API endpoint taking a file as its raw body (bytes a plugin hands over) and an endpoint with a timeout of its
own — a server that answers only when its work is done (NomaUBL's upload and processing runs)."""
from __future__ import annotations

import httpx
import pytest

from liberty.connectors.api import APIConnector
from liberty.connectors.config import ApiConnectorConfig, EndpointDef, ParamDef

CFG = ApiConnectorConfig(type="api", base_url="https://srv.test", timeout=30, endpoints=[
    EndpointDef(name="upload", method="POST", path="/upload", body="{{FILE}}", content_type="application/octet-stream",
                params=[ParamDef(name="FILE", required=True)]),
    EndpointDef(name="process", method="POST", path="/process", body='{"file": "{{NAME}}"}', timeout=900, params=[ParamDef(name="NAME")]),
])


def _conn(seen: list) -> APIConnector:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, request.content, request.headers.get("content-type"), request.extensions.get("timeout", {}).get("read")))
        return httpx.Response(200, json={"success": True})
    return APIConnector("srv", CFG, client=httpx.AsyncClient(transport=httpx.MockTransport(handler), timeout=CFG.timeout))


@pytest.mark.asyncio
async def test_bytes_go_as_the_raw_body_and_an_endpoint_may_wait_longer() -> None:
    seen: list = []
    conn = _conn(seen)
    pdf = b"%PDF-1.7\x00\xff\x10binary"
    assert (await conn.call("upload", {"FILE": pdf})).success
    assert seen[-1][:3] == ("/upload", pdf, "application/octet-stream")
    assert seen[-1][3] == 30                                   # the connector's timeout
    assert (await conn.call("upload", {"FILE": "text"})).success
    assert seen[-1][1] == b"text"                              # text is still a template's text
    assert (await conn.call("process", {"NAME": "a.xml"})).success
    assert seen[-1][1] == b'{"file": "a.xml"}' and seen[-1][3] == 900
