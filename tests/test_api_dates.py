from __future__ import annotations

import pytest
from pydantic import ValidationError

from liberty.connectors.api import server_date
from liberty.connectors.config import ApiConnectorConfig, ConnectorsFile, EndpointDef, ParamDef
from liberty.connectors.registry import ConnectorRegistry


def test_an_iso_date_in_the_server_pattern_anything_else_as_given() -> None:
    assert server_date("2026-12-04", "MM/dd/yyyy") == "12/04/2026"
    assert server_date("2026-12-04T10:30:00", "dd.MM.yy") == "04.12.26"          # a time after it dropped
    assert server_date("2026-01-05", "M/d/yyyy") == "1/5/2026"
    assert server_date("12/04/2026", "MM/dd/yyyy") == "12/04/2026"                # already the server's way
    assert server_date("tomorrow", "MM/dd/yyyy") == "tomorrow"


@pytest.mark.asyncio
async def test_a_date_variable_is_sent_in_the_connector_date_format() -> None:
    """JD Edwards refused "2026-12-04" (the assistant's ISO date) for the order date: a variable of type
    date is written in the connector's date_format; a text one, or a connector without it, as given."""
    def registry(fmt: str | None) -> ConnectorRegistry:
        ep = EndpointDef(name="add", method="POST", path="/formservice", writable=True,
                         body='{"date": "{{TRDJ}}", "ref": "{{VR01}}"}',
                         params=[ParamDef(name="TRDJ", type="date"), ParamDef(name="VR01")])
        return ConnectorRegistry(ConnectorsFile(connectors={"ais": ApiConnectorConfig(
            type="api", base_url="https://jde.example", date_format=fmt, endpoints=[ep])}))

    reg = registry("MM/dd/yyyy")
    try:
        sent = reg.api("ais").preview("add", {"TRDJ": "2026-12-04", "VR01": "2026-12-04"})["params"]
        assert sent == {"TRDJ": "12/04/2026", "VR01": "2026-12-04"}
    finally:
        await reg.aclose()
    plain = registry(None)
    try:
        assert plain.api("ais").preview("add", {"TRDJ": "2026-12-04"})["params"]["TRDJ"] == "2026-12-04"
    finally:
        await plain.aclose()


def test_a_date_format_needs_the_year() -> None:
    with pytest.raises(ValidationError, match="a pattern with the year"):
        ApiConnectorConfig(type="api", base_url="https://x", date_format="MM/dd")
    assert ApiConnectorConfig(type="api", base_url="https://x", date_format="  ").date_format is None
