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


# ── the date format detected on the server (date_format_from) ────────────────────────────────────────────────

import textwrap  # noqa: E402

import httpx  # noqa: E402

from liberty.connectors.api import current_language, date_refusal_hint, valid_date_pattern  # noqa: E402

_PLUGIN = '''
CALLS = []


async def j_date_format(*, connectors, connector, pool=None, **_):
    CALLS.append((connector, pool, connectors.api(connector).config.pool))
    if connector == "broken":
        raise RuntimeError("AIS refused the sign-in")
    if connector == "odd":
        return "MMM d, yyyy"
    return {"date_format": "dd.MM.yyyy" if pool == "JDE_PY" else "MM/dd/yyyy"}
'''


@pytest.fixture
def date_plugin(tmp_path, monkeypatch):
    pkg = tmp_path / "plugins" / "dateplg"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "fmt.py").write_text(textwrap.dedent(_PLUGIN))
    (tmp_path / "config").mkdir()
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(tmp_path / "config"))
    monkeypatch.syspath_prepend(str(tmp_path / "plugins"))
    import importlib
    import sys
    sys.modules.pop("dateplg.fmt", None)
    sys.modules.pop("dateplg", None)
    module = importlib.import_module("dateplg.fmt")
    return module


def _ais(name: str = "ais", *, fmt: str | None = None, detect: str | None = "dateplg.fmt:j_date_format",
         handler=None, targets: dict | None = None, pool: str | None = None) -> ConnectorRegistry:
    ep = EndpointDef(name="add", method="POST", path="/formservice", writable=True,
                     body='{"date": "{{TRDJ}}", "ref": "{{VR01}}"}', error_fields=["errors"],
                     params=[ParamDef(name="TRDJ", label="Date - Order/Transaction", type="date"), ParamDef(name="VR01")])
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler)) if handler else None
    return ConnectorRegistry(ConnectorsFile(connectors={name: ApiConnectorConfig(
        type="api", base_url="https://jde.example", date_format=fmt, date_format_from=detect, endpoints=[ep],
        pool=pool, targets=targets or {})}), http_client=client)


@pytest.mark.asyncio
async def test_a_blank_date_format_is_detected_once_and_used(date_plugin) -> None:
    sent: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request.content)
        return httpx.Response(200, json={})

    reg = _ais(handler=handler)
    try:
        conn = reg.api("ais")
        assert conn.date_pattern() is None                       # not asked yet: the preview sends it as given
        for _ in range(3):
            assert (await conn.call("add", {"TRDJ": "2026-12-07", "VR01": "x"})).success
        assert sent[0] == b'{"date": "12/07/2026", "ref": "x"}'
        assert len(date_plugin.CALLS) == 1                       # asked once, kept
        assert date_plugin.CALLS[0][0] == "ais" and conn.date_pattern() == "MM/dd/yyyy"
        assert conn.preview("add", {"TRDJ": "2026-12-07"})["params"]["TRDJ"] == "12/07/2026"
        assert await conn.detect_date_format(force=True) == "MM/dd/yyyy" and len(date_plugin.CALLS) == 2
    finally:
        await reg.aclose()


@pytest.mark.asyncio
async def test_a_written_date_format_wins_and_nothing_is_asked(date_plugin) -> None:
    reg = _ais(fmt="yyyy/MM/dd", handler=lambda r: httpx.Response(200, json={}))
    try:
        conn = reg.api("ais")
        assert (await conn.call("add", {"TRDJ": "2026-12-07"})).success
        assert date_plugin.CALLS == [] and conn.date_pattern() == "yyyy/MM/dd"
    finally:
        await reg.aclose()


@pytest.mark.asyncio
async def test_each_environment_asks_its_own_server(date_plugin) -> None:
    from liberty.connectors.api import current_pool
    reg = _ais(pool="JDE_DV", targets={"JDE_PY": {"base_url": "https://py.example"}}, handler=lambda r: httpx.Response(200, json={}))
    try:
        token = current_pool.set("JDE_PY")
        try:
            py = reg.api("ais")
            assert (await py.call("add", {"TRDJ": "2026-12-07"})).success
        finally:
            current_pool.reset(token)
        dv = reg.api("ais", pool="JDE_DV")
        assert (await dv.call("add", {"TRDJ": "2026-12-07"})).success
        # the function reached the server of the environment asking — each kept on its own connector
        assert [(c[1], c[2]) for c in date_plugin.CALLS] == [("JDE_PY", "JDE_PY"), ("JDE_DV", "JDE_DV")]
        assert py.date_pattern() == "dd.MM.yyyy" and dv.date_pattern() == "MM/dd/yyyy"
    finally:
        await reg.aclose()


@pytest.mark.asyncio
async def test_a_failed_detection_sends_as_given_says_why_and_asks_again_later(date_plugin, monkeypatch) -> None:
    sent: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request.content)
        return httpx.Response(200, json={"errors": [{"TITLE": "Date - Order/Transaction is invalid.", "CONTROLTITLE": "Order Date"}]})

    reg = _ais("broken", handler=handler)
    try:
        conn = reg.api("broken")
        out = await conn.call("add", {"TRDJ": "2026-12-07", "VR01": "x"})
        assert sent[0] == b'{"date": "2026-12-07", "ref": "x"}'
        assert conn.date_format_problem == "dateplg.fmt:j_date_format: AIS refused the sign-in"
        assert not out.success and out.error.startswith("Date - Order/Transaction is invalid. (Order Date) — The dates were sent as given (TRDJ = 2026-12-07)")
        assert '"Date format" of the connector \'broken\'' in out.error and "AIS refused the sign-in" in out.error
        await conn.call("add", {"TRDJ": "2026-12-07"})
        assert len(date_plugin.CALLS) == 1                      # not asked again at once…
        monkeypatch.setattr("liberty.connectors.api.DATE_DETECT_RETRY_S", 0.0)
        await conn.call("add", {"TRDJ": "2026-12-07"})
        assert len(date_plugin.CALLS) == 2                      # …but after a while
    finally:
        await reg.aclose()


@pytest.mark.asyncio
async def test_an_answer_that_is_no_date_pattern_is_refused(date_plugin) -> None:
    reg = _ais("odd", handler=lambda r: httpx.Response(200, json={}))
    try:
        conn = reg.api("odd")
        assert await conn.detect_date_format() is None
        assert "not a date pattern" in (conn.date_format_problem or "")
    finally:
        await reg.aclose()


def test_valid_date_patterns() -> None:
    assert valid_date_pattern("MM/dd/yyyy") and valid_date_pattern("dd.MM.yy") and valid_date_pattern("yyyy-M-d")
    assert not valid_date_pattern("MMM d, yyyy") and not valid_date_pattern("MM/dd") and not valid_date_pattern(None)


def test_the_refusal_hint_says_how_the_dates_went_in_the_user_language() -> None:
    sent = [("TRDJ", "Date - Order/Transaction", "12/07/2026")]
    # nothing about a date: nothing added
    assert date_refusal_hint("Customer 4242 not found", sent, connector="ais", pattern="MM/dd/yyyy") is None
    assert date_refusal_hint("Date is invalid", [], connector="ais", pattern=None) is None
    # the variable named, or its label: about a date
    assert date_refusal_hint("TRDJ refused", sent, connector="ais", pattern="MM/dd/yyyy") is not None
    detected = date_refusal_hint("Date - Order/Transaction is invalid.", sent, connector="ais", pattern="MM/dd/yyyy", detected=True)
    assert detected == ("The dates were sent in the format MM/dd/yyyy (detected from the server): TRDJ = 12/07/2026. If the server reads "
                        "another one (JD Edwards: the date format of the account the calls are made as), set the \"Date format\" of the "
                        "connector 'ais'.")
    fr = date_refusal_hint("Date invalide", [("TRDJ", None, "2026-12-07")], connector="ais", pattern=None, language="fr-FR")
    assert fr == ("Les dates ont été envoyées telles quelles (TRDJ = 2026-12-07) : ce serveur ne lit une date que dans son propre "
                  "format (JD Edwards : le format de date du compte qui fait les appels). Renseignez le « Format de date » du "
                  "connecteur « ais » (par ex. MM/dd/yyyy) ou « Format de date détecté par ».")


@pytest.mark.asyncio
async def test_the_refusal_is_explained_in_the_request_language() -> None:
    reg = _ais(detect=None, handler=lambda r: httpx.Response(200, json={"errors": [{"TITLE": "Date - Requested is invalid."}]}))
    token = current_language.set("fr")
    try:
        out = await reg.api("ais").call("add", {"TRDJ": "2026-12-07"})
        assert out.error.startswith("Date - Requested is invalid. — Les dates ont été envoyées telles quelles (TRDJ = 2026-12-07)")
        # a refusal of something else, or no date given: the server's words alone
        out = await reg.api("ais").call("add", {"VR01": "x"})
        assert out.error == "Date - Requested is invalid."
    finally:
        current_language.reset(token)
        await reg.aclose()


def test_date_format_from_names_a_function() -> None:
    with pytest.raises(ValidationError, match="a plugin function"):
        ApiConnectorConfig(type="api", base_url="https://x", date_format_from="not a function")
    assert ApiConnectorConfig(type="api", base_url="https://x", date_format_from=" ").date_format_from is None


def test_a_refusal_of_something_else_is_left_alone() -> None:
    sent = [("D", None, "2026-12-07")]
    # a short variable name is matched as a word, never inside one; "data" is not "date"
    assert date_refusal_hint("Duplicate record", sent, connector="x", pattern=None) is None
    assert date_refusal_hint("Data invalid", sent, connector="x", pattern=None) is None
    assert date_refusal_hint("D is required", sent, connector="x", pattern=None) is not None
