"""A session on an API connector's server (``session_start`` / ``session_field`` / ``session_end``): an endpoint that names
``{{session}}`` is made in one — one per run of a shared action, ended when the run ends whatever happened; one for the
call when called on its own. Made for JD Edwards' AIS, whose form stack lives in a session (the form a button opened, the
next call acting on it)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from liberty.config import (
    ActionSettings, AISettings, AppSettings, AuthSettings, ChartSettings, ConnectorSettings, DashboardSettings, JobsSettings,
    MenuSettings, ScreenSettings, Settings,
)
from liberty.connectors.api import APIConnector, api_session_scope
from liberty.connectors.config import ApiConnectorConfig
from liberty.main import create_app
from tests.test_web_plugins import JWT_SECRET, _h, _seed_db


class Server:
    """A server that keeps a form stack per session: ``login`` answers a new session, ``open`` / ``act`` move the form on
    top of THAT session (refused without one), ``logout`` ends it."""

    def __init__(self, *, refuse_login: bool = False) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.sessions: dict[str, list[str]] = {}
        self.refuse_login = refuse_login
        self.never_warns = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.strip("/")
        body = json.loads(request.content or b"{}")
        self.calls.append((path, body))
        if path == "login":
            if self.refuse_login:
                return httpx.Response(401, json={"message": "bad password"})
            sid = f"S{len(self.sessions) + 1}"
            self.sessions[sid] = []
            return httpx.Response(200, json={"userInfo": {"token": sid}})
        sid = body.get("token", "")
        if path == "logout":
            self.sessions.pop(sid, None)
            return httpx.Response(200, json={})
        if sid not in self.sessions:
            return httpx.Response(200, json={"errors": ["no such session"]})
        stack = self.sessions[sid]
        if path == "open":
            stack.append(body["form"])
        elif path == "act":
            stack.append(body["button"])
        warn = "Date in a future year" if body.get("button") == "OK" and not self.never_warns else ""
        return httpx.Response(200, json={"form": stack[-1], "depth": len(stack), "warnings": [warn] if warn else []})

    @property
    def paths(self) -> list[str]:
        return [p for p, _ in self.calls]


CONFIG = {
    "type": "api",
    "base_url": "https://ais.test",
    "auth_type": "basic", "auth_username": "jde", "auth_password": "pw",
    "session_start": "login", "session_field": "userInfo.token", "session_end": "logout",
    "endpoints": [
        {"name": "login", "method": "POST", "path": "/login", "body": '{"username": "{{username}}", "password": "{{password}}"}',
         "error_fields": ["message"]},
        {"name": "logout", "method": "POST", "path": "/logout", "body": '{"token": "{{session}}"}'},
        {"name": "open", "method": "POST", "path": "/open", "body": '{"token": "{{session}}", "form": "{{FORM}}"}',
         "error_fields": ["errors"], "warning_fields": ["warnings"]},
        {"name": "act", "method": "POST", "path": "/act", "body": '{"token": "{{session}}", "button": "{{BUTTON}}"}',
         "error_fields": ["errors"], "warning_fields": ["warnings"], "writable": True},
        {"name": "ping", "method": "GET", "path": "/ping"},
    ],
}


def _connector(server: Server, **changes) -> APIConnector:
    cfg = ApiConnectorConfig.model_validate({**CONFIG, **changes})
    return APIConnector("ais", cfg, client=httpx.AsyncClient(transport=httpx.MockTransport(server)))


@pytest.mark.asyncio
async def test_a_run_keeps_one_session_and_ends_it() -> None:
    server = Server()
    ais = _connector(server)
    async with api_session_scope() as scope:
        first = await ais.call("open", {"FORM": "W03B2002A"})
        second = await ais.call("act", {"BUTTON": "Add", "session": "STOLEN"})     # a session a caller types is not used
        assert scope.opened == 1
    assert first.json == {"form": "W03B2002A", "depth": 1, "warnings": []}
    assert second.json["form"] == "Add" and second.json["depth"] == 2               # the same stack: the same session
    assert server.paths == ["login", "open", "act", "logout"]
    assert [b.get("token") for _, b in server.calls[1:]] == ["S1", "S1", "S1"]
    assert server.calls[0][1] == {"username": "jde", "password": "pw"}              # started with the connector's account
    assert server.sessions == {}                                                    # ended
    # an endpoint without {{session}} does not start one
    async with api_session_scope() as scope:
        await ais.call("ping")
        assert scope.opened == 0


@pytest.mark.asyncio
async def test_called_on_its_own_an_endpoint_gets_a_session_for_that_call() -> None:
    server = Server()
    ais = _connector(server)
    await ais.call("open", {"FORM": "A"})
    await ais.call("open", {"FORM": "B"})
    assert server.paths == ["login", "open", "logout", "login", "open", "logout"]
    assert server.sessions == {}


@pytest.mark.asyncio
async def test_a_session_is_ended_when_the_run_fails_and_a_refused_start_is_the_calls_error() -> None:
    server = Server()
    ais = _connector(server)
    with pytest.raises(RuntimeError, match="boom"):
        async with api_session_scope():
            await ais.call("open", {"FORM": "A"})
            raise RuntimeError("boom")
    assert server.paths[-1] == "logout" and server.sessions == {}
    # the server refuses the sign-in: the call fails with why, nothing else is sent
    refused = Server(refuse_login=True)
    r = await _connector(refused).call("open", {"FORM": "A"})
    assert r.success is False and "the session could not be started (login)" in r.error and "bad password" in r.error
    assert refused.paths == ["login"]
    # no end endpoint: the server ends it at its timeout — nothing sent at the end
    server = Server()
    await _connector(server, session_end=None).call("open", {"FORM": "A"})
    assert server.paths == ["login", "open"]


@pytest.mark.asyncio
async def test_a_session_keeps_what_each_answer_gives_for_the_next_call() -> None:
    """AIS: every answer moves the form stack on (``stateId``); the next call must send the last one back — kept by the
    session, whichever step made the call (a step pressed again after a warning included)."""
    sent: list[dict] = []

    def server(request: httpx.Request) -> httpx.Response:
        path, body = request.url.path.strip("/"), json.loads(request.content or b"{}")
        if path == "login":
            return httpx.Response(200, json={"userInfo": {"token": "S1"}})
        sent.append(body)
        if path == "step" and body["state"] not in ("", str(len(sent) - 1)):
            return httpx.Response(200, json={"errors": ["stale state"]})
        return httpx.Response(200, json={"stack": {"stateId": len(sent), "id": 7}})

    cfg = {**CONFIG, "session_end": None, "session_keep": {"state": "stack.stateId", "stack": "stack.id"},
           "endpoints": [*CONFIG["endpoints"], {"name": "step", "method": "POST", "path": "/step", "error_fields": ["errors"],
                                                "body": '{"token": "{{session}}", "stack": "{{session.stack}}", "state": "{{session.state}}"}'}]}
    ais = APIConnector("ais", ApiConnectorConfig.model_validate(cfg), client=httpx.AsyncClient(transport=httpx.MockTransport(server)))
    async with api_session_scope():
        results = [await ais.call("step", {"session.state": "99"}) for _ in range(3)]   # a kept value a caller types is not used
    assert [r.success for r in results] == [True, True, True]
    assert [(b["stack"], b["state"]) for b in sent] == [("", ""), ("7", "1"), ("7", "2")]


def test_the_configuration_is_checked() -> None:
    with pytest.raises(ValueError, match=r"open.*name \{\{session\}\}: set session_start"):
        ApiConnectorConfig.model_validate({**CONFIG, "session_start": None, "session_end": None})
    with pytest.raises(ValueError, match="session_start needs session_field"):
        ApiConnectorConfig.model_validate({**CONFIG, "session_field": ""})
    with pytest.raises(ValueError, match="session_end 'bye' is not an endpoint"):
        ApiConnectorConfig.model_validate({**CONFIG, "session_end": "bye"})
    cfg = ApiConnectorConfig.model_validate(CONFIG)
    assert [e.name for e in cfg.endpoints if e.uses_session] == ["logout", "open", "act"]


# ── a shared action: one session for its whole run, from an endpoint it serves and from the browser ──────────────────

_CONNECTORS_TOML = """
[pools.default]
url = "{db_url}"

[connectors.ais]
type = "api"
base_url = "https://ais.test"
auth_type = "basic"
auth_username = "jde"
auth_password = "pw"
session_start = "login"
session_field = "userInfo.token"
session_end = "logout"

[[connectors.ais.endpoints]]
name = "login"
method = "POST"
path = "/login"
body = '{{"username": "{{{{username}}}}", "password": "{{{{password}}}}"}}'

[[connectors.ais.endpoints]]
name = "logout"
method = "POST"
path = "/logout"
body = '{{"token": "{{{{session}}}}"}}'

[[connectors.ais.endpoints]]
name = "open"
method = "POST"
path = "/open"
body = '{{"token": "{{{{session}}}}", "form": "{{{{FORM}}}}"}}'
error_fields = ["errors"]
warning_fields = ["warnings"]

[[connectors.ais.endpoints]]
name = "act"
method = "POST"
path = "/act"
body = '{{"token": "{{{{session}}}}", "button": "{{{{BUTTON}}}}"}}'
error_fields = ["errors"]
warning_fields = ["warnings"]
writable = true

[[connectors.ais.endpoints]]
name = "enter"
method = "POST"
action = "enter"
body = '{{"form": "{{{{FORM}}}}"}}'
writable = true
"""

# the form opened, Add, OK — pressed again while a warning held the form on top (the server's 2nd form warns on OK)
_ACTIONS_TOML = """
[actions.enter]
label = "Enter a record"
params = [{ name = "form" }]

[[actions.enter.steps]]
id = "list"
type = "call_api"
connector = "ais"
endpoint = "open"
param_binds = [{ param = "FORM", source = "INPUT.form" }]
bind_result = true

[[actions.enter.steps]]
id = "add"
type = "call_api"
connector = "ais"
endpoint = "act"
param_binds = [{ param = "BUTTON", value = "Add" }]
bind_result = true

[[actions.enter.steps]]
id = "ok"
type = "call_api"
connector = "ais"
endpoint = "act"
param_binds = [{ param = "BUTTON", value = "OK" }]
bind_result = true

[[actions.enter.steps]]
id = "warned"
type = "if"
condition = { source = "ok.warnings", operator = "contains", value = "future" }
[[actions.enter.steps.then_steps]]
id = "again"
type = "call_api"
connector = "ais"
endpoint = "act"
param_binds = [{ param = "BUTTON", value = "OK again" }]
bind_result = true

[[actions.enter.steps]]
id = "done"
type = "return"
bindings = { depth = "again.first_row.depth", form = "again.first_row.form", warned = "ok.warnings" }

# the same, said on the step itself: called again while a warning holds it, then what must hold
[actions.enter_short]
params = [{ name = "form" }]

[[actions.enter_short.steps]]
id = "list"
type = "call_api"
connector = "ais"
endpoint = "open"
param_binds = [{ param = "FORM", source = "INPUT.form" }]

[[actions.enter_short.steps]]
id = "add"
type = "call_api"
connector = "ais"
endpoint = "act"
param_binds = [{ param = "BUTTON", value = "Add" }]

[[actions.enter_short.steps]]
id = "ok"
type = "call_api"
connector = "ais"
endpoint = "act"
param_binds = [{ param = "BUTTON", value = "OK" }]
again_when = { source = "this.warnings", operator = "contains", value = "future" }
again_endpoint = "act"
again_binds = [{ param = "BUTTON", value = "OK again" }]
expect = { source = "this.first_row.form", operator = "equals", value = "OK again" }
expect_message = "{INPUT.form}: still {this.first_row.form} ({this.warnings})"

[[actions.enter_short.steps]]
id = "check"
type = "call_api"
connector = "ais"
endpoint = "act"
param_binds = [{ param = "BUTTON", value = "Look" }]
expect = { source = "this.first_row.depth", operator = "equals", value = "5" }

[[actions.enter_short.steps]]
id = "done"
type = "return"
bindings = { depth = "ok.first_row.depth", warned = "ok.warnings" }
"""


@pytest.fixture
def app(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(tmp_path / "config"))
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    (tmp_path / "connectors.toml").write_text(_CONNECTORS_TOML.format(db_url=db_url))
    (tmp_path / "actions.toml").write_text(_ACTIONS_TOML)
    (tmp_path / "jobs.toml").write_text("")
    _seed_db(db_url)
    return create_app(Settings(
        app=AppSettings(static_dir=""),
        connectors=ConnectorSettings(config_path=Path(tmp_path / "connectors.toml")),
        menus=MenuSettings(config_path=tmp_path / "menus.toml"),
        screens=ScreenSettings(config_path=tmp_path / "screens.toml"),
        charts=ChartSettings(config_path=tmp_path / "charts.toml"),
        dashboards=DashboardSettings(config_path=tmp_path / "dashboards.toml"),
        actions=ActionSettings(config_path=tmp_path / "actions.toml"),
        auth=AuthSettings(backend="db", jwt_secret=JWT_SECRET, pool="default"),
        ai=AISettings(enabled=False),
        jobs=JobsSettings(config_path=tmp_path / "jobs.toml", pool="default"),
    ))


def _served_by(client: TestClient, server: Server) -> None:
    client.app.state.connectors.api("ais")._client = httpx.AsyncClient(transport=httpx.MockTransport(server))


def test_a_shared_action_runs_in_one_session_and_reads_the_warning(app) -> None:
    with TestClient(app) as client:
        server = Server()
        _served_by(client, server)
        out = client.post("/api/http/ais/enter", headers=_h(client, "admin"), json={"FORM": "W03B2002A"}).json()
        assert out["success"] is True, out
        # one session from the first step to the last; the warning read by the ``if``, which pressed OK again
        assert out["json"] == {"depth": 4, "form": "OK again", "warned": "Date in a future year"}
        assert server.paths == ["login", "open", "act", "act", "act", "logout"]
        assert {b.get("token") for p, b in server.calls if p != "login"} == {"S1"}


def test_the_browser_hands_such_an_action_to_the_server(app) -> None:
    with TestClient(app) as client:
        server = Server()
        _served_by(client, server)
        listed = {a["id"]: a for a in client.get("/api/actions", headers=_h(client, "admin")).json()["actions"]}
        assert listed["enter"].get("runs_on_server") is True
        assert client.get("/api/actions/enter", headers=_h(client, "admin")).json()["runs_on_server"] is True
        out = client.post("/api/actions/enter/run", headers=_h(client, "admin"), json={"inputs": {"form": "W03B2002A"}}).json()
        assert out["ok"] is True and out["returned"] == {"depth": 4, "form": "OK again", "warned": "Date in a future year"}
        # what the steps bound, for the chain that goes on in the browser
        assert out["context"]["add"]["first_row"] == {"form": "Add", "depth": 2, "warnings": []}
        assert server.paths == ["login", "open", "act", "act", "act", "logout"]
        assert client.post("/api/actions/nope/run", headers=_h(client, "admin"), json={"inputs": {}}).status_code == 404


def test_a_failed_check_stops_the_run_with_its_error(app) -> None:
    """A ``fail`` step (after an ``if``): the run stops there and fails with its message — the session still ended."""
    import tomllib

    from liberty.actions import parse_actions

    with TestClient(app) as client:
        server = Server()
        _served_by(client, server)
        data = tomllib.loads(_ACTIONS_TOML)
        data["actions"]["enter"]["steps"].insert(3, {
            "id": "still", "type": "if", "condition": {"source": "ok.first_row.form", "operator": "contains", "value": "ok"},
            "then_steps": [{"id": "stop", "type": "fail", "message": "{INPUT.form} stayed on {ok.first_row.form}"}]})
        client.app.state.actions = parse_actions(data)
        out = client.post("/api/actions/enter/run", headers=_h(client, "admin"), json={"inputs": {"form": "W03B2002A"}}).json()
        assert out["ok"] is False and out["error"] == "W03B2002A stayed on OK"
        assert server.paths == ["login", "open", "act", "act", "logout"]


def test_each_step_is_checked_against_the_caller(app) -> None:
    with TestClient(app) as client:
        server = Server()
        _served_by(client, server)
        # "reader" (tests.test_web_plugins) holds no permission: the first step is refused, nothing is sent
        out = client.post("/api/actions/enter/run", headers=_h(client, "reader"), json={"inputs": {"form": "W03B2002A"}}).json()
        assert out["ok"] is False and "api:ais:open" in out["error"]
        assert server.paths == []


def test_a_step_called_again_and_what_it_expects(app) -> None:
    """``again_when`` / ``expect`` on the endpoint step: the same entry in four steps — a warning holds the form, the
    step calls again and its answer is the step's (the warning kept); what does not hold stops the run with its words."""
    with TestClient(app) as client:
        server = Server()
        _served_by(client, server)
        run = lambda **inputs: client.post("/api/actions/enter_short/run", headers=_h(client, "admin"), json={"inputs": inputs}).json()  # noqa: E731
        out = run(form="W03B2002A")
        assert out["ok"] is True, out
        assert out["returned"] == {"depth": 4, "warned": "Date in a future year"}
        assert server.paths == ["login", "open", "act", "act", "act", "act", "logout"]
        assert [b.get("button") for p, b in server.calls if p == "act"] == ["Add", "OK", "OK again", "Look"]
        # no warning: not called again — and what it expects does not hold: the run stops there, with its words
        server = Server()
        server.never_warns = True
        _served_by(client, server)
        out = run(form="W03B2002A")
        assert out["ok"] is False and out["error"] == "W03B2002A: still OK ()"
        assert server.paths == ["login", "open", "act", "act", "logout"]
