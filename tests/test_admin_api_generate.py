"""``POST /admin/config/api/generate`` — the endpoint editor's "Create from…": a connector's
generator (a plugin function) run step by step against the saved connector, its built endpoint
validated before the editor adds it. Same app fixture pattern as test_web_plugins.py."""

from __future__ import annotations

import json
import textwrap
from pathlib import Path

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

[connectors.remote]
type = "api"
base_url = "https://remote.test/rest"

[[connectors.remote.generators]]
id = "thing"
label = "A thing"
callable = "genplg.make:j_thing_endpoint"

[[connectors.remote.generators]]
id = "screen"
label = "A screen"
callable = "genplg.make:j_thing_screen"

[[connectors.remote.generators]]
id = "broken"
label = "A broken one"
callable = "genplg.make:j_broken_endpoint"

[[connectors.remote.generators]]
id = "elsewhere"
label = "Not a plugin entry point"
callable = "os:getcwd"

[[connectors.remote.exports]]
id = "files"
label = "As files"
callable = "genplg.make:j_thing_files"

[[connectors.remote.exports]]
id = "elsewhere"
label = "Not a plugin entry point"
callable = "os:getcwd"

[[connectors.remote.exports]]
id = "delivered"
label = "As files, imported"
callable = "genplg.make:j_thing_files"
deliver = true

[[connectors.remote.endpoints]]
name = "ping"
path = "/ping"
"""

_PLUGIN = '''
async def j_thing_endpoint(*, connectors, connector, step, query="", candidate="", options=None, **_):
    assert connectors.api(connector).name == connector          # the saved connector, by its name
    if step == "search":
        if not query:
            raise ValueError("type something")
        return {"candidates": [{"id": "T1", "label": "Thing one", "description": query}, {"label": "no id: dropped"}]}
    if step == "options":
        return {"options": [{"name": "fields", "label": "Fields", "kind": "multi", "choices": [{"value": "a"}, {"value": "b"}]}],
                "note": f"about {candidate}"}
    wanted = (options or {}).get("fields") or []
    return {"endpoint": {"name": f"thing_{candidate}", "method": "POST", "path": "/things",
                         "body": "{" + ", ".join(f'"{f}": "{{{{{f.upper()}}}}}"' for f in wanted) + "}",
                         "params": [{"name": f.upper(), "label": f, "help": "Required."} for f in wanted]}}


async def j_thing_screen(*, step, candidate="", **_):
    if step != "build":
        return {"candidates": [{"id": "T1"}], "options": []}
    read = {"name": f"{candidate}_rows", "path": "/things", "rows_field": "items", "params": [{"name": "KIND", "required": True}],
            "source": {"generator": "thing", "candidate": candidate, "options": {}}}
    save = {"name": f"{candidate}_save", "method": "POST", "path": "/things", "writable": True,
            "body": '{"id": "{{ID}}", "kind": "{{KIND}}"}', "params": [{"name": "ID"}, {"name": "KIND", "required": True}]}
    return {"endpoints": [read, save], "app": "remote", "note": "read + save",
            "screen": {"id": f"{candidate}_screen", "label": "Things", "connector": "remote", "read_query": read["name"],
                       "update_query": save["name"], "insert_query": save["name"], "columns": [{"name": "ID", "key": True}]}}


async def j_thing_files(*, connectors, connector, step, endpoint, definition, options=None, **_):
    assert connectors.api(connector).name == connector
    if step == "options":
        return {"options": [{"name": "name", "label": "Name", "default": endpoint}, {"label": "no name: dropped"}], "note": f"about {endpoint}"}
    name = (options or {}).get("name") or endpoint
    if step in ("check", "deliver"):
        rows = [{"name": f"{name}.txt", "object": "OBJ1", "kind": "T", "state": "done" if step == "deliver" else "new", "message": "m"},
                {"name": "b.bin", "state": "weird", "message": "x" * 900, "extra": "dropped"}, "not a row"]
        return {"rows": rows, "ready": True, "done": step == "deliver", "note": f"{step} {name}"}
    bad = {"up": [{"path": "../x.txt", "content": "a"}], "root": [{"path": "/etc/x", "content": "a"}],
           "big": [{"path": "a.txt", "content": "x" * (5 * 1024 * 1024 + 1)}],
           "b64": [{"path": "a.zip", "content": "not base64!", "encoding": "base64"}],
           "twice": [{"path": "a.txt", "content": ""}, {"path": "a.txt", "content": ""}], "none": []}
    if name in bad:
        return {"files": bad[name]}
    if name == "boom":
        raise ValueError("cannot write this one")
    return {"files": [{"path": f"Folder/{name}.txt", "content": definition["path"]}, {"path": "b.bin", "content": "aGk=", "encoding": "base64"}],
            "note": "import Folder first", "deliver": {"label": "Import into Thing", "help": "an undocumented service"}}


async def j_broken_endpoint(*, step, **_):
    return {"endpoint": {"name": "x", "method": "FETCH", "path": "/"}} if step == "build" else {"candidates": [{"id": "1"}]}
'''


@pytest.fixture
def env(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    pkg = tmp_path / "plugins" / "genplg"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "make.py").write_text(textwrap.dedent(_PLUGIN))
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(tmp_path / "config"))
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    conn_toml = tmp_path / "connectors.toml"
    conn_toml.write_text(_CONNECTORS_TOML.format(db_url=db_url))
    (tmp_path / "jobs.toml").write_text("")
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


def _gen(client: TestClient, user: str = "admin", **body):
    return client.post("/admin/config/api/generate", headers=_h(client, user), json={"connector": "remote", "generator": "thing", **body})


def test_the_three_steps_build_an_endpoint_the_editor_can_add(env) -> None:
    with TestClient(env) as client:
        found = _gen(client, step="search", query="one")
        assert found.status_code == 200, found.text
        assert found.json() == {"candidates": [{"id": "T1", "label": "Thing one", "description": "one"}]}
        asked = _gen(client, step="options", candidate="T1").json()
        assert asked["note"] == "about T1" and asked["options"][0]["name"] == "fields"
        built = _gen(client, step="build", candidate="T1", options={"fields": ["a", "b"]})
        assert built.status_code == 200, built.text
        endpoint = built.json()["endpoint"]
        # validated against the endpoint model; defaults left out, as the editor saves them
        assert endpoint["name"] == "thing_T1" and endpoint["method"] == "POST" and endpoint["path"] == "/things"
        assert endpoint["body"] == '{"a": "{{A}}", "b": "{{B}}"}' and [p["name"] for p in endpoint["params"]] == ["A", "B"]
        assert "content_type" not in endpoint
        # where it comes from is kept on it, for "Refresh"
        assert endpoint["source"] == {"generator": "thing", "candidate": "T1", "options": {"fields": ["a", "b"]}}


def test_a_generated_endpoint_whose_generator_is_gone_is_reported(env) -> None:
    from liberty.connectors.config import EndpointDef, EndpointSource
    from liberty.web.integrity import check_integrity

    with TestClient(env) as client:
        cfg = client.app.state.connectors.api("remote").config
        cfg.endpoints.append(EndpointDef(name="ok", path="/a", source=EndpointSource(generator="thing", candidate="T1")))
        cfg.endpoints.append(EndpointDef(name="orphan", path="/b", source=EndpointSource(generator="removed", candidate="T9")))
        found = [i.message for i in check_integrity(client.app.state) if i.category == "Generated endpoint without its generator"]
        assert len(found) == 1 and "remote.orphan" in found[0] and "'removed'" in found[0]


def test_it_is_for_superusers_and_says_what_went_wrong(env) -> None:
    with TestClient(env) as client:
        assert client.post("/admin/config/api/generate", json={}).status_code == 401
        assert _gen(client, "merger", step="search", query="x").status_code == 403
        # the generator's own error, as its message
        r = _gen(client, step="search", query="")
        assert r.status_code == 400 and "type something" in r.json()["detail"]
        assert _gen(client, step="delete").status_code == 422
        h = _h(client, "admin")
        post = lambda **b: client.post("/admin/config/api/generate", headers=h, json=b)  # noqa: E731
        assert post(connector="nope", generator="thing", step="search").status_code == 404
        assert post(connector="remote", generator="nope", step="search").status_code == 404
        # a callable that is not a plugin entry point is never imported
        r = post(connector="remote", generator="elsewhere", step="search")
        assert r.status_code == 404 and "Unknown plugin callable" in r.json()["detail"]
        # an endpoint the model refuses is not handed to the editor
        r = post(connector="remote", generator="broken", step="build", candidate="1")
        assert r.status_code == 400 and "invalid endpoint" in r.json()["detail"]


def test_a_generator_builds_a_whole_screen_and_the_scaffold_creates_it(env) -> None:
    import httpx

    with TestClient(env) as client:
        h = _h(client, "admin")
        built = client.post("/admin/config/api/generate", headers=h, json={"connector": "remote", "generator": "screen", "step": "build", "candidate": "T1"})
        assert built.status_code == 200, built.text
        bundle = built.json()
        assert [e["name"] for e in bundle["endpoints"]] == ["T1_rows", "T1_save"] and bundle["screen"]["read_query"] == "T1_rows"
        assert bundle["endpoints"][0]["source"]["generator"] == "thing" and bundle["app"] == "remote"
        # one validated pass: the endpoints on the connector, the screen, a menu item; then a reload
        made = client.post("/admin/assistant/scaffold", headers=h, json={
            "connector": "remote", "app": "remote", "endpoints": bundle["endpoints"], "screen": bundle["screen"],
            "menu": {"app": "remote", "id": "t1", "label": "Things", "target": "T1_screen", "connector": "remote"}})
        assert made.status_code == 200, made.text
        assert made.json()["created"]["endpoints"] == ["T1_rows", "T1_save"] and made.json()["created"]["screen"] == "remote.T1_screen"
        # a second time: the endpoints exist
        again = client.post("/admin/assistant/scaffold", headers=h, json={"connector": "remote", "app": "remote", "endpoints": bundle["endpoints"],
                                                                         "screen": {**bundle["screen"], "id": "other"}})
        assert again.status_code == 409 and "T1_rows" in again.json()["detail"]
        # … unless told what to do with them: kept as they are (another screen on the same endpoints), or written again in place
        changed = [{**bundle["endpoints"][0], "label": "Rows, built again"}, bundle["endpoints"][1]]
        kept = client.post("/admin/assistant/scaffold", headers=h, json={
            "connector": "remote", "app": "remote", "endpoints": changed, "screen": {**bundle["screen"], "id": "other"}, "existing_endpoints": "keep"})
        assert kept.status_code == 200, kept.text
        names = lambda: [(e["name"], e.get("label")) for e in client.app.state.connectors.get("remote").describe()["endpoints"] if e["name"].startswith("T1_")]  # noqa: E731
        before = names()
        assert ("T1_rows", "Rows, built again") not in before and len(before) == 2
        replaced = client.post("/admin/assistant/scaffold", headers=h, json={
            "connector": "remote", "app": "remote", "endpoints": changed, "screen": {**bundle["screen"], "id": "third"}, "existing_endpoints": "replace"})
        assert replaced.status_code == 200, replaced.text
        assert names() == [("T1_rows", "Rows, built again"), before[1]]               # same place in the list, the new definition
        # the screen works: it reads, it saves with the parameters it was read with, a required one cannot be left out
        sent: list = []

        def handler(request: httpx.Request) -> httpx.Response:
            sent.append((request.method, json.loads(request.content) if request.content else dict(request.url.params)))
            return httpx.Response(200, json={"items": [{"ID": 1}]})

        client.app.state.connectors.get("remote")._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        assert client.get("/api/sql/remote/T1_rows?KIND=a", headers=h).json()["rows"] == [{"ID": 1}]
        missing = client.get("/api/sql/remote/T1_rows", headers=h)
        assert missing.status_code == 502 and "'KIND'" in missing.json()["detail"] and "required" in missing.json()["detail"]
        saved = client.post("/api/sql/remote/T1_save", headers=h, json={"params": {"KIND": "a", "ID": 7}})
        assert saved.status_code == 200 and sent[-1] == ("POST", {"id": "7", "kind": "a"})
        assert client.post("/api/sql/remote/T1_save", headers=h, json={"params": {"ID": 7}}).status_code == 502
        assert len(sent) == 2                                    # refused before anything was sent


def test_the_assistant_creates_from_the_server_and_the_card_applies_it(env) -> None:
    """The assistant's create_from_server: the same generators, step by step, read-only until "build",
    which proposes the endpoints, the screen and its menu entry in one card — applied by
    /admin/config/apply-proposal through the editor's own one-pass route."""
    import asyncio

    from liberty.ai.scaffold_tools import build_scaffold_tools
    from liberty.auth.principal import Principal, current_principal

    with TestClient(env) as client:
        st = client.app.state
        make = next(t for t in build_scaffold_tools(st.connectors, settings=lambda: st.settings) if t.name == "create_from_server")
        token = current_principal.set(Principal(id="1", username="admin", is_superuser=True))
        try:
            run = lambda **kw: asyncio.run(make.func(**kw))  # noqa: E731
            listed = run(step="generators")["connectors"]
            assert listed[0]["connector"] == "remote" and {g["id"] for g in listed[0]["generators"]} >= {"thing", "screen"}
            assert run(step="search", connector="remote", generator="thing", query="pump")["candidates"][0]["id"] == "T1"
            assert run(step="options", connector="remote", generator="thing", candidate="T1")["note"] == "about T1"
            with pytest.raises(Exception, match="connector and generator are required"):
                run(step="search")
            # endpoints only: a card that adds them
            one = run(step="build", connector="remote", generator="thing", candidate="T1", options={"fields": ["a"]})["proposal"]
            assert one["kind"] == "api_build" and [e["name"] for e in one["payload"]["endpoints"]] == ["thing_T1"]
            # a screen: the menu entry comes with it, in the generator's own application unless told another
            card = run(step="build", connector="remote", generator="screen", candidate="T1", screen_id="things", label="Things")["proposal"]
        finally:
            current_principal.reset(token)                              # never left set for the tests that follow
        assert card["payload"]["screen"]["id"] == "things" and card["payload"]["menu"]["target"] == "things"
        assert card["payload"]["app"] == "remote"

        h = _h(client, "admin")
        applied = client.post("/admin/config/apply-proposal", headers=h, json=card)
        assert applied.status_code == 200, applied.text
        assert "things" in st.screens.screens["remote"]
        assert {"T1_rows", "T1_save"} <= {e["name"] for e in st.connectors.get("remote").describe()["endpoints"]}
        assert any(i.id == "things" for i in st.menus.menus["remote"].items)
        # applied again: the screen exists, nothing is written
        assert client.post("/admin/config/apply-proposal", headers=h, json=card).status_code == 409

        # what exists is changed, the rest kept: the save endpoint's variable renamed to the screen's column,
        # then the screen given that column and no update
        tools = {t.name: t for t in build_scaffold_tools(st.connectors, settings=lambda: st.settings)}
        token = current_principal.set(Principal(id="1", username="admin", is_superuser=True))
        try:
            renamed = tools["change_endpoint"].func(connector="remote", endpoint="T1_save", rename_variables={"ID": "CODE"})["proposal"]
            changed = tools["change_screen"].func(app="remote", screen_id="things", set={"update_query": None},
                                                  columns={"CODE": {"label": "Code"}, "ID": {"hidden": True}})["proposal"]
            with pytest.raises(Exception, match="no variable 'NOPE'"):
                tools["change_endpoint"].func(connector="remote", endpoint="T1_save", rename_variables={"NOPE": "X"})
            with pytest.raises(Exception, match="remote has no T9_save"):
                tools["change_screen"].func(app="remote", screen_id="things", set={"insert_query": "T9_save"})
            with pytest.raises(Exception, match="no screen remote.ghost"):
                tools["change_screen"].func(app="remote", screen_id="ghost", set={"label": "x"})
        finally:
            current_principal.reset(token)
        assert renamed["kind"] == "endpoint_change" and changed["kind"] == "screen_change"
        for c in (renamed, changed):
            r = client.post("/admin/config/apply-proposal", headers=h, json=c)
            assert r.status_code == 200, r.text
        save = next(e for e in st.connectors.get("remote").config.endpoints if e.name == "T1_save")
        assert save.body == '{"id": "{{CODE}}", "kind": "{{KIND}}"}' and [p.name for p in save.params] == ["CODE", "KIND"]
        things = st.screens.screens["remote"]["things"]
        assert things.update_query is None and things.insert_query == "T1_save" and things.label == "Things"
        cols = {c.name: c for c in things.columns}
        assert cols["CODE"].label == "Code" and cols["ID"].hidden and cols["ID"].key       # the rest of a column kept


# ── exports: an endpoint written as files another tool imports ─────────────────────────────


def _export(client: TestClient, user: str = "admin", **body):
    return client.post("/admin/config/api/export", headers=_h(client, user), json={"connector": "remote", "export": "files", **body})


def test_an_endpoint_is_exported_as_files_saved_or_as_edited(env) -> None:
    with TestClient(env) as client:
        asked = _export(client, step="options", endpoint="ping")
        assert asked.status_code == 200, asked.text
        assert asked.json() == {"options": [{"name": "name", "label": "Name", "default": "ping"}], "note": "about ping"}
        built = _export(client, step="build", endpoint="ping").json()
        assert built == {"files": [{"path": "Folder/ping.txt", "content": "/ping", "encoding": "text"},
                                   {"path": "b.bin", "content": "aGk=", "encoding": "base64"}], "note": "import Folder first"}
        # the endpoint as the editor has it, not saved: validated, then handed over
        draft = _export(client, step="build", definition={"name": "draft", "path": "/draft"}, options={"name": "d"}).json()
        assert draft["files"][0] == {"path": "Folder/d.txt", "content": "/draft", "encoding": "text"}
        r = _export(client, step="build", definition={"name": "x", "method": "FETCH", "path": "/"})
        assert r.status_code == 400 and "not valid" in r.json()["detail"]


def test_an_export_s_files_are_checked_and_its_refusal_said(env) -> None:
    with TestClient(env) as client:
        assert client.post("/admin/config/api/export", json={}).status_code == 401
        assert _export(client, "merger", step="options", endpoint="ping").status_code == 403
        said = {name: _export(client, step="build", endpoint="ping", options={"name": name}) for name in
                ("up", "root", "big", "b64", "twice", "none", "boom")}
        assert {n: r.status_code for n, r in said.items()} == dict.fromkeys(said, 400)
        assert "not a file name" in said["up"].json()["detail"] and "not a file name" in said["root"].json()["detail"]
        assert "more than" in said["big"].json()["detail"] and "not base64" in said["b64"].json()["detail"]
        assert "same path" in said["twice"].json()["detail"] and "no file" in said["none"].json()["detail"]
        assert said["boom"].json()["detail"] == "As files: cannot write this one"
        assert _export(client, step="build").status_code == 422                            # no endpoint, no definition
        assert _export(client, step="delete", endpoint="ping").status_code == 422
        assert _export(client, step="build", endpoint="ghost").status_code == 404
        assert _export(client, step="build", endpoint="ping", export="nope").status_code == 404
        r = _export(client, step="build", endpoint="ping", export="elsewhere")              # never imported
        assert r.status_code == 404 and "Unknown plugin callable" in r.json()["detail"]


def test_an_export_imports_into_the_other_tool_only_when_the_connector_turned_it_on(env) -> None:
    with TestClient(env) as client:
        # off (the default): no import offered, the steps refused
        assert "deliver" not in _export(client, step="build", endpoint="ping").json()
        for step in ("check", "deliver"):
            r = _export(client, step=step, endpoint="ping")
            assert r.status_code == 403 and "not turned on" in r.json()["detail"]
        # on: offered after the build, checked, then imported — what the function says kept short and plain
        built = _export(client, step="build", endpoint="ping", export="delivered").json()
        assert built["deliver"] == {"label": "Import into Thing", "help": "an undocumented service"}
        checked = _export(client, step="check", endpoint="ping", export="delivered").json()
        assert checked["ready"] is True and checked["done"] is False and checked["note"] == "check ping"
        assert checked["rows"][0] == {"name": "ping.txt", "object": "OBJ1", "kind": "T", "state": "new", "message": "m"}
        assert checked["rows"][1]["state"] == "failed" and len(checked["rows"][1]["message"]) == 400 and len(checked["rows"]) == 2
        done = _export(client, step="deliver", endpoint="ping", export="delivered").json()
        assert done["done"] is True and done["rows"][0]["state"] == "done"
        assert _export(client, "merger", step="deliver", endpoint="ping", export="delivered").status_code == 403


def test_the_assistant_exports_an_endpoint_as_a_card_that_downloads_the_files(env) -> None:
    import asyncio

    from liberty.ai.scaffold_tools import build_scaffold_tools
    from liberty.auth.principal import Principal, current_principal

    with TestClient(env) as client:
        st = client.app.state
        export = next(t for t in build_scaffold_tools(st.connectors, settings=lambda: st.settings) if t.name == "export_endpoint")
        token = current_principal.set(Principal(id="1", username="admin", is_superuser=True))
        try:
            run = lambda **kw: asyncio.run(export.func(**kw))  # noqa: E731
            listed = run(step="exports")["connectors"]
            assert listed == [{"connector": "remote", "exports": [{"id": "files", "label": "As files"},
                                                                  {"id": "elsewhere", "label": "Not a plugin entry point"},
                                                                  {"id": "delivered", "label": "As files, imported"}]}]
            with pytest.raises(Exception, match="say which export"):
                run(step="options", connector="remote", endpoint="ping")                     # two exports: one must be named
            assert run(step="options", connector="remote", endpoint="ping", export="files")["note"] == "about ping"
            card = run(step="build", connector="remote", endpoint="ping", export="files")
            with pytest.raises(Exception, match="cannot write this one"):
                run(step="build", connector="remote", endpoint="ping", export="files", options={"name": "boom"})
        finally:
            current_principal.reset(token)
        proposal = card["proposal"]
        assert proposal["kind"] == "files" and proposal["target_path"] == "Folder/ping.txt, b.bin"
        assert proposal["payload"]["files"][0]["content"] == "/ping" and proposal["notes"] == ["import Folder first"]
        assert "downloads them" in card["message"]


# ── what exists, changed or deleted by the assistant — and an apply that changes nothing says so ──────


_FORM_ENDPOINT = '''
# hand-written: kept when another endpoint is changed
[[connectors.remote.endpoints]]
name = "form_add"
method = "POST"
writable = true
path = "/formservice"
body = '{"a": "{{ALKY}}", "m": "{{MCU}}", "m2": "{{MCU_2}}", "x": "{{OLD}}"}'
params = [
    { name = "ALKY", label = "Sold To" },
    { name = "MCU", label = "Branch" },
    { name = "MCU_2", label = "Branch again" },
    { name = "OLD" },
]
label = "Add a row"
'''


def _tools(st):
    from liberty.ai.scaffold_tools import build_scaffold_tools
    return {t.name: t for t in build_scaffold_tools(st.connectors, settings=lambda: st.settings, state=lambda: st)}


def _as_admin():
    from liberty.auth.principal import Principal, current_principal
    return current_principal.set(Principal(id="1", username="admin", is_superuser=True))


def _apply(client: TestClient, card: dict, headers: dict | None = None):
    return client.post("/admin/config/apply-proposal", headers=headers or _h(client, "admin"), json=card)


def test_an_endpoint_built_again_replaces_the_one_there_only_when_asked(env) -> None:
    """The operator's case: the assistant built a form endpoint again with one more input and the card, applied,
    kept the endpoint already there — nothing changed while the card said "applied"."""
    import asyncio

    from liberty.auth.principal import current_principal

    with TestClient(env) as client:
        st = client.app.state
        # the tools as the assistant has them after each reload (built on the registry of the moment)
        run = lambda **kw: asyncio.run(_tools(st)["create_from_server"].func(step="build", connector="remote", generator="thing", candidate="T1", **kw))  # noqa: E731
        token = _as_admin()
        try:
            first = run(options={"fields": ["a"]})["proposal"]
        finally:
            current_principal.reset(token)
        r = _apply(client, first)
        assert r.status_code == 200 and r.json()["applied"] is True and "added thing_T1" in r.json()["summary"], r.text

        token = _as_admin()
        try:
            # built again with another input: refused without replace_existing, saying what would change
            with pytest.raises(Exception, match=r"already on remote.*variable\(s\) added: B.*replace_existing=true"):
                run(options={"fields": ["a", "b"]})
            again = run(options={"fields": ["a", "b"]}, replace_existing=True)["proposal"]
            with pytest.raises(Exception, match="exactly as this build makes it"):
                run(options={"fields": ["a"]})
        finally:
            current_principal.reset(token)
        assert again["payload"]["existing_endpoints"] == "replace" and "replace thing_T1" in again["summary"]
        assert any("REPLACED" in n and "variable(s) added: B" in n for n in again["notes"])
        r = _apply(client, again)
        assert r.status_code == 200 and r.json()["applied"] is True and "replaced thing_T1" in r.json()["summary"], r.text
        ep = next(e for e in st.connectors.get("remote").config.endpoints if e.name == "thing_T1")
        assert [p.name for p in ep.params] == ["A", "B"] and ep.body == '{"a": "{{A}}", "b": "{{B}}"}'

        # a card that keeps the endpoint there (what was applied in the operator's case): never "applied"
        kept = {**first, "payload": {**first["payload"], "endpoints": [{**first["payload"]["endpoints"][0], "label": "other"}]}}
        r = _apply(client, kept)
        assert r.status_code == 200 and r.json()["applied"] is False and r.json()["changed"] is False
        assert r.json()["summary"].startswith("Nothing changed") and "KEPT" in r.json()["summary"]
        assert next(e for e in st.connectors.get("remote").config.endpoints if e.name == "thing_T1").label is None


def test_an_endpoint_change_replaces_it_in_the_file_as_written(env, tmp_path) -> None:
    from liberty.auth.principal import current_principal

    conn_toml = tmp_path / "connectors.toml"
    conn_toml.write_text(conn_toml.read_text() + _FORM_ENDPOINT)
    with TestClient(env) as client:
        st = client.app.state
        tools = _tools(st)
        token = _as_admin()
        try:
            card = tools["change_endpoint"].func(
                connector="remote", endpoint="form_add", rename_variables={"MCU_2": "MCU"},
                params={"LNTY": {"label": "Line type"}, "ALKY": {"help": "The customer"}}, remove_params=["OLD"],
                set={"body": '{"a": "{{ALKY}}", "m": "{{MCU}}", "m2": "{{MCU}}", "t": "{{LNTY}}"}', "label": "Add a sales line"})["proposal"]
            with pytest.raises(Exception, match="no variable 'GHOST' to remove"):
                tools["change_endpoint"].func(connector="remote", endpoint="form_add", remove_params=["GHOST"])
            with pytest.raises(Exception, match="nothing would change"):
                tools["change_endpoint"].func(connector="remote", endpoint="form_add", set={"label": "Add a row"})
            with pytest.raises(Exception, match="'name' is not changed"):
                tools["change_endpoint"].func(connector="remote", endpoint="form_add", set={"name": "x"})
        finally:
            current_principal.reset(token)
        assert card["kind"] == "endpoint_change"
        assert "variable(s) added: LNTY" in card["summary"] and "variable(s) removed: MCU_2, OLD" in card["summary"]
        assert "variable(s) changed: ALKY" in card["summary"] and "label: 'Add a row' → 'Add a sales line'" in card["summary"]

        r = _apply(client, card)
        assert r.status_code == 200, r.text
        assert r.json()["applied"] is True and r.json()["files"] == ["connectors.toml"] and "variable(s) added: LNTY" in r.json()["summary"]
        # the file: only that endpoint rewritten — the comment, the other endpoints and the inline variables kept
        text = conn_toml.read_text()
        assert "# hand-written: kept when another endpoint is changed" in text and '[[connectors.remote.endpoints]]\nname = "ping"' in text
        assert '{name = "LNTY", label = "Line type"}' in text and "MCU_2" not in text and "OLD" not in text
        import tomllib
        written = next(e for e in tomllib.loads(text)["connectors"]["remote"]["endpoints"] if e["name"] == "form_add")
        assert [p["name"] for p in written["params"]] == ["ALKY", "MCU", "LNTY"] and written["params"][0]["help"] == "The customer"
        assert written["body"] == '{"a": "{{ALKY}}", "m": "{{MCU}}", "m2": "{{MCU}}", "t": "{{LNTY}}"}'
        # live after the reload, and kept in the configuration's history
        live = next(e for e in st.connectors.get("remote").config.endpoints if e.name == "form_add")
        assert [p.name for p in live.params] == ["ALKY", "MCU", "LNTY"] and live.label == "Add a sales line"
        if st.config_versions is not None:
            assert any("MCU_2" in (st.config_versions.content(v.id) or b"").decode() for v in st.config_versions.list_versions(conn_toml))

        # the same card again: its variables are gone — refused, nothing written
        assert _apply(client, card).status_code == 422
        # a change already made: said, never "applied"
        same = {**card, "payload": {"connector": "remote", "endpoint": "form_add", "set": {"label": "Add a sales line"}}}
        r = _apply(client, same)
        assert r.status_code == 200 and r.json()["applied"] is False and "already reads so" in r.json()["summary"]


def test_a_screen_change_that_changes_nothing_says_so(env) -> None:
    import asyncio

    from liberty.auth.principal import current_principal

    with TestClient(env) as client:
        st = client.app.state
        tools = _tools(st)
        token = _as_admin()
        try:
            card = asyncio.run(tools["create_from_server"].func(step="build", connector="remote", generator="screen", candidate="T1",
                                                                screen_id="things", label="Things"))["proposal"]
        finally:
            current_principal.reset(token)
        assert _apply(client, card).json()["applied"] is True
        tools = _tools(st)
        token = _as_admin()
        try:
            relabel = tools["change_screen"].func(app="remote", screen_id="things", set={"label": "Things"})["proposal"]
        finally:
            current_principal.reset(token)
        r = _apply(client, relabel)
        assert r.status_code == 200 and r.json() == {"applied": False, "changed": False, "kind": "screen_change",
                                                     "summary": "Nothing changed — the configuration reads as it did: changed the screen remote.things"}


def test_the_assistant_deletes_an_endpoint_nothing_uses(env, tmp_path) -> None:
    import asyncio

    from liberty.ai.tools import ToolRegistry
    from liberty.auth.principal import Principal, current_principal

    conn_toml = tmp_path / "connectors.toml"
    conn_toml.write_text(conn_toml.read_text() + _FORM_ENDPOINT)
    (tmp_path / "tests").mkdir()
    suite = tmp_path / "tests" / "smoke.toml"
    suite.write_text('connector = "remote"\n\n[[case]]\nid = "c1"\n\n[[case.steps]]\nname = "s1"\nendpoint = "form_add"\n')
    with TestClient(env) as client:
        st = client.app.state
        tools = _tools(st)
        token = _as_admin()
        try:
            card = asyncio.run(tools["create_from_server"].func(step="build", connector="remote", generator="screen", candidate="T1",
                                                                screen_id="things", label="Things"))["proposal"]
        finally:
            current_principal.reset(token)
        assert _apply(client, card).json()["applied"] is True
        tools = _tools(st)
        delete = tools["delete_endpoint"].func
        token = _as_admin()
        try:
            # used: refused, with what uses it
            with pytest.raises(Exception, match=r"remote\.T1_rows is not deleted: it is used by remote\.things · read"):
                delete(connector="remote", endpoint="T1_rows")
            with pytest.raises(Exception, match="used by test suite smoke · case c1"):
                delete(connector="remote", endpoint="form_add")
            with pytest.raises(Exception, match="has no endpoint 'ghost'"):
                delete(connector="remote", endpoint="ghost")
            suite.unlink()
            proposal = delete(connector="remote", endpoint="form_add")["proposal"]
            used = delete(connector="remote", endpoint="ping")["proposal"]             # unused now…
        finally:
            current_principal.reset(token)
        assert proposal["kind"] == "endpoint_delete" and proposal["summary"] == "Delete the endpoint form_add of remote (Add a row)"
        assert proposal["payload"] == {"connector": "remote", "endpoint": "form_add"}

        # permissions: a developer's tool that needs ai:write too; the apply checks ai:write as well
        registry = ToolRegistry().add(tools["delete_endpoint"])
        dev = Principal(id="7", username="dev", permissions=("liberty:develop",))
        assert registry.offered(dev) == [] and registry.offered(Principal(id="8", username="u", permissions=("ai:write",))) == []
        assert [t.name for t in registry.offered(Principal(id="9", username="w", permissions=("liberty:develop", "ai:write")))] == ["delete_endpoint"]
        token = current_principal.set(dev)
        try:
            out, failed = asyncio.run(registry.execute("delete_endpoint", {"connector": "remote", "endpoint": "form_add"}))
        finally:
            current_principal.reset(token)
        assert failed and "missing ai:write" in out
        dev_h = {"Authorization": "Bearer " + st.token_service.access_token(subject="77", username="dev", permissions=["liberty:develop"], is_superuser=False).token}
        refused = _apply(client, proposal, dev_h)
        assert refused.status_code == 403 and "ai:write" in refused.json()["detail"]

        # … used since the card was made (a test suite calls it): checked again when applied, refused
        suite.write_text('connector = "remote"\n\n[[case]]\nid = "c2"\n\n[[case.steps]]\nname = "s1"\nendpoint = "ping"\n')
        r = _apply(client, used)
        assert r.status_code == 409 and "test suite smoke · case c2" in r.json()["detail"]
        r = _apply(client, proposal)
        assert r.status_code == 200 and r.json()["applied"] is True and r.json()["summary"] == "deleted the endpoint remote.form_add", r.text
        text = conn_toml.read_text()
        assert "form_add" not in text and '[[connectors.remote.endpoints]]\nname = "ping"' in text and "[pools.default]" in text
        assert "form_add" not in {e.name for e in st.connectors.get("remote").config.endpoints}
        assert _apply(client, proposal).status_code == 404                                  # gone: nothing more to delete
