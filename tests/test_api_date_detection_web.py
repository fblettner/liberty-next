"""An API connector's date format detected on its server (``date_format_from``), over HTTP: what the connector
editor shows beside a blank "Date format" (``POST /admin/config/api/date-format``), the Test tab's call, and a
refusal of a date explained in the user's language. Same app fixture pattern as test_admin_api_generate.py."""

from __future__ import annotations

import json
import textwrap
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from liberty.config import (
    AISettings, AppSettings, AuthSettings, ChartSettings, ConnectorSettings, DashboardSettings, JobsSettings,
    MenuSettings, ScreenSettings, Settings,
)
from liberty.main import create_app
from tests.test_web_plugins import JWT_SECRET, _h, _seed_db

_CONNECTORS_TOML = """
[pools.default]
url = "{db_url}"

[connectors.jde]
type = "api"
base_url = "https://jde.test/jderest/v2"
date_format_from = "dateweb.fmt:j_date_format"

[[connectors.jde.endpoints]]
name = "add"
method = "POST"
path = "/formservice"
writable = true
body = '{{"order": "{{{{TRDJ}}}}"}}'
params = [ {{ name = "TRDJ", label = "Date - Order/Transaction", type = "date" }} ]
error_fields = ["errors"]

[[connectors.jde.endpoints]]
name = "orders"
path = "/orders"
rows_field = "rows"

[connectors.bare]
type = "api"
base_url = "https://bare.test"

[[connectors.bare.endpoints]]
name = "add"
method = "POST"
path = "/add"
writable = true
body = '{{"order": "{{{{TRDJ}}}}"}}'
params = [ {{ name = "TRDJ", type = "date" }} ]
error_fields = ["errors"]
"""

_SCREENS_TOML = """
[screens.jde.orders]
label = "Sales orders"
read_query = "orders"
insert_query = "add"

[[screens.jde.orders.columns]]
name = "DOCO"
key = true

[[screens.jde.orders.columns]]
name = "TRDJ"
label = "Order date"
"""

_PLUGIN = '''
ASKED = []


async def j_date_format(*, connectors, connector, **_):
    assert connectors.api(connector).name == connector          # the saved connector, by its name
    ASKED.append(connector)
    return {"date_format": "dd/MM/yyyy"}
'''


@pytest.fixture
def env(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    pkg = tmp_path / "plugins" / "dateweb"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "fmt.py").write_text(textwrap.dedent(_PLUGIN))
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(tmp_path / "config"))
    monkeypatch.syspath_prepend(str(tmp_path / "plugins"))
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    conn_toml = tmp_path / "connectors.toml"
    conn_toml.write_text(_CONNECTORS_TOML.format(db_url=db_url))
    (tmp_path / "jobs.toml").write_text("")
    (tmp_path / "screens.toml").write_text(_SCREENS_TOML)
    _seed_db(db_url)
    return create_app(Settings(
        app=AppSettings(static_dir=""),
        connectors=ConnectorSettings(config_path=Path(conn_toml)),
        menus=MenuSettings(config_path=tmp_path / "menus.toml"),
        screens=ScreenSettings(config_path=tmp_path / "screens.toml"),
        charts=ChartSettings(config_path=tmp_path / "charts.toml"),
        dashboards=DashboardSettings(config_path=tmp_path / "dashboards.toml"),
        auth=AuthSettings(backend="db", jwt_secret=JWT_SECRET, pool="default"),
        ai=AISettings(enabled=False),
        jobs=JobsSettings(config_path=tmp_path / "jobs.toml", pool="default"),
    ))


def _refusing(sent: list) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"errors": [{"TITLE": "Date - Order/Transaction is invalid.", "CONTROLTITLE": "Order Date"}]})
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_the_editor_is_told_the_detected_format(env) -> None:
    with TestClient(env) as client:
        h = _h(client, "admin")
        ask = lambda **body: client.post("/admin/config/api/date-format", headers=h, json=body)  # noqa: E731
        out = ask(connector="jde").json()
        assert out == {"connector": "jde", "pool": None, "configured": None, "from": "dateweb.fmt:j_date_format",
                       "detected": "dd/MM/yyyy", "problem": None}
        import dateweb.fmt as plugin
        ask(connector="jde")
        assert plugin.ASKED == ["jde"]                           # kept on the server once asked…
        ask(connector="jde", refresh=True)
        assert plugin.ASKED == ["jde", "jde"]                    # …asked again on demand
        assert ask(connector="bare").json()["from"] is None and ask(connector="bare").json()["detected"] is None
        assert ask(connector="nope").status_code == 404
        assert client.post("/admin/config/api/date-format", headers=_h(client, "reader"), json={"connector": "jde"}).status_code == 403


def test_a_refused_date_is_explained_in_the_user_language(env) -> None:
    with TestClient(env) as client:
        h = _h(client, "admin")
        sent: list = []
        client.app.state.connectors.get("jde")._client = _refusing(sent)
        client.app.state.connectors.get("bare")._client = _refusing(sent)
        out = client.post("/api/http/jde/add", headers={**h, "X-Liberty-Lang": "fr"}, json={"TRDJ": "2026-12-07"}).json()
        # written in the detected format; refused all the same: said how, and what decides it
        assert sent[-1] == {"order": "07/12/2026"}
        assert out["success"] is False and out["error"] == (
            "Date - Order/Transaction is invalid. (Order Date) — Les dates ont été envoyées au format dd/MM/yyyy (détecté sur le "
            "serveur) : TRDJ = 07/12/2026. Si le serveur en lit un autre (JD Edwards : le format de date du compte qui fait "
            "les appels), renseignez le « Format de date » du connecteur « jde ».")
        out = client.post("/api/http/bare/add", headers=h, json={"TRDJ": "2026-12-07"}).json()
        assert sent[-1] == {"order": "2026-12-07"}
        assert out["error"].startswith("Date - Order/Transaction is invalid. (Order Date) — The dates were sent as given "
                                       "(TRDJ = 2026-12-07): this server reads a date only in its own format")


def test_the_test_tab_detects_it_for_a_saved_connector(env, monkeypatch) -> None:
    sent: list = []

    async def fake_request(self, method, url, **kwargs):          # the test connector's own client: nothing leaves
        sent.append(json.loads(kwargs["content"]))
        return httpx.Response(200, json={}, request=httpx.Request(method, url))

    monkeypatch.setattr(httpx.AsyncClient, "request", fake_request)
    with TestClient(env) as client:
        h = _h(client, "admin")
        config = client.get("/admin/config/connectors/parsed", headers=h).json()["connectors"]["jde"]
        out = client.post("/admin/config/api/test", headers=h, json={"config": config, "name": "jde", "test_endpoint": "add",
                                                                    "params": {"TRDJ": "2026-12-07"}}).json()
        assert out["success"] is True and sent[-1] == {"order": "07/12/2026"}
        assert out["date_format"] == "dd/MM/yyyy" and out["date_format_problem"] is None
        unsaved = client.post("/admin/config/api/test", headers=h, json={"config": config, "test_endpoint": "add",
                                                                        "params": {"TRDJ": "2026-12-07"}}).json()
        assert sent[-1] == {"order": "2026-12-07"}
        assert unsaved["date_format"] is None and "no connector registry" in (unsaved["date_format_problem"] or "")


def test_the_assistant_write_returns_the_explanation(env) -> None:
    """The assistant's screen_write (liberty.screens.save through the screen's insert endpoint): JD Edwards refused the
    order date — the tool's error carries how the date was sent and the setting that decides it, so the assistant
    explains instead of trying again."""
    from liberty.ai.write_tools import perform, write_context
    from liberty.auth.principal import Principal
    from liberty.screens.save import ScreenWriteError

    with TestClient(env) as client:
        sent: list = []
        client.app.state.connectors.get("jde")._client = _refusing(sent)
        who = Principal(id="1", username="admin", is_superuser=True)

        async def go() -> str:
            try:
                await perform(write_context(client.app.state, who, language="en"), app="jde", screen="orders", operation="insert",
                              values={"TRDJ": "2026-12-07"})
            except ScreenWriteError as exc:
                return str(exc)
            return "written"

        said = client.portal.call(go)
        assert sent[-1] == {"order": "07/12/2026"}
        assert said.startswith("jde.add: Date - Order/Transaction is invalid. (Order Date) — The dates were sent in the format "
                               "dd/MM/yyyy (detected from the server): TRDJ = 07/12/2026.")
