"""The tools the applications ship (PLAN G2): `[ai.<app>.tools.<id>]` of ai.toml — a plugin
function each, offered as `<app>_<id>`, bounded by the plugins allow-list and the caller's
permission, the framework's objects injected and never the model's to give."""

from __future__ import annotations

import sys
import textwrap
from types import SimpleNamespace

import pytest

from liberty.ai.app_tools import app_tools_provider, build_app_tools
from liberty.ai.appconfig import parse_ai_config
from liberty.ai.assistant import build_assistant
from liberty.ai.tools import ToolRegistry
from liberty.auth.principal import Principal, current_principal
from liberty.config import AISettings

PLUGIN = '''
from liberty.jobs.steps.base import StepResult


async def j_object_access(*, connectors, object_name: str, role: str = "*ALL", limit: int = 20, **_: object) -> dict:
    """Who can run a JDE object.

    Args:
        object_name: the object, e.g. P4210.
        role: one role only.
        limit: how many lines at most.
    """
    return {"object": object_name, "role": role, "limit": limit, "apps": sorted(connectors.names()), "given": type(connectors).__name__}


def j_count(*, settings, ctx, table: str) -> StepResult:
    """Count a table (a job-style result)."""
    return StepResult(rows_affected=42, extras={"table": table, "by": ctx.trigger.triggered_by, "run": ctx.run_id})


def helper(x: str) -> str:
    return x


def j_broken(*, table: str) -> dict:
    raise RuntimeError("the database said no")
'''


@pytest.fixture
def plugins(tmp_path, monkeypatch):
    root = tmp_path / "plugins"
    (root / "shop").mkdir(parents=True)
    (root / "shop" / "__init__.py").write_text("")
    (root / "shop" / "lookup.py").write_text(textwrap.dedent(PLUGIN))
    monkeypatch.syspath_prepend(str(root))
    for mod in [m for m in sys.modules if m == "shop" or m.startswith("shop.")]:
        monkeypatch.delitem(sys.modules, mod)
    yield root
    for mod in [m for m in sys.modules if m == "shop" or m.startswith("shop.")]:
        sys.modules.pop(mod, None)


@pytest.fixture(autouse=True)
def _no_caller():
    token = current_principal.set(None)
    yield
    current_principal.reset(token)


def _cfg(tools: dict, app: str = "shop"):
    return parse_ai_config({"ai": {app: {"tools": tools}}})


def _state(cfg, apps=("shop", "other")):
    connectors = SimpleNamespace(names=lambda: list(apps))
    return SimpleNamespace(ai_config=cfg, connectors=connectors, settings=SimpleNamespace(name="settings"))


ACCESS = {"callable": "shop.lookup:j_object_access", "description": "Who can run a JDE object, or what a role can do."}


def test_the_model_reads_what_the_app_wrote(plugins) -> None:
    st = _state(_cfg({"object_access": ACCESS}))
    (t,) = build_app_tools(st.ai_config, state=lambda: st, root=plugins)
    assert t.name == "shop_object_access" and t.description == "Who can run a JDE object, or what a role can do."
    assert t.permission == "plugin:shop.lookup:j_object_access"
    # the function's own parameters — never what the framework injects, nor **kwargs
    assert t.input_schema == {"type": "object", "required": ["object_name"], "properties": {
        "object_name": {"type": "string", "description": "the object, e.g. P4210."},
        "role": {"type": "string", "description": "one role only."},
        "limit": {"type": "integer", "description": "how many lines at most."},
    }}
    assert t.summary_keys == ("object_name", "role")


@pytest.mark.asyncio
async def test_the_call_injects_the_framework_objects(plugins) -> None:
    st = _state(_cfg({"object_access": ACCESS, "count": {"callable": "shop.lookup:j_count", "description": "Count a table."}}))
    tools = {t.name: t for t in build_app_tools(st.ai_config, state=lambda: st, root=plugins)}
    out = await tools["shop_object_access"].run({"object_name": "P4210", "limit": "5", "connectors": "mine!", "settings": "x"})
    assert out == {"object": "P4210", "role": "*ALL", "limit": 5, "apps": ["other", "shop"], "given": "SimpleNamespace"}   # coerced; the injected names ignored
    current_principal.set(Principal(id="1", username="bob", permissions=("plugin:*",)))
    assert await tools["shop_count"].run({"table": "F0101"}) == {"rows_affected": 42, "table": "F0101", "by": "bob", "run": "ai:bob"}


def test_what_is_left_out(plugins, caplog) -> None:
    cfg = parse_ai_config({"ai": {
        "shop": {"tools": {
            "ok": ACCESS,
            "not_an_entry_point": {"callable": "shop.lookup:helper", "description": "x"},        # not a j_ function
            "elsewhere": {"callable": "os:system", "description": "x"},                          # not under plugins/
            "ghost": {"callable": "shop.nowhere:j_x", "description": "x"},
        }},
        "licensed": {"tools": {"t": ACCESS}},                                                    # its connector is not loaded
        "other": {"tools": {"t": ACCESS}},
    }})
    st = _state(cfg)
    assert [t.name for t in build_app_tools(cfg, state=lambda: st, root=plugins)] == ["shop_ok", "other_t"]
    assert "os:system is not a plugin entry point" in caplog.text and "shop.lookup:helper is not a plugin entry point" in caplog.text
    assert [t.name for t in build_app_tools(cfg, state=lambda: st, allowed=["other"], root=plugins)] == ["other_t"]
    assert build_app_tools(None, state=lambda: st, root=plugins) == []


def test_the_config_refuses_a_bad_tool() -> None:
    for bad in ({"Bad-Id": ACCESS}, {"t": {"callable": "no_colon", "description": "x"}}, {"t": {"callable": "a:b"}},
                {"t": {**ACCESS, "kind": "action"}}):
        with pytest.raises(ValueError):
            _cfg(bad)
    assert _cfg({"t": {**ACCESS, "permission": "sql:shop:*"}}).ai["shop"].tools["t"].required_permission() == "sql:shop:*"


@pytest.mark.asyncio
async def test_offered_and_run_by_permission(plugins, monkeypatch) -> None:
    monkeypatch.setattr("liberty.ai.app_tools.plugins_root", lambda: plugins)
    st = _state(_cfg({"object_access": ACCESS, "open": {**ACCESS, "permission": "sql:shop:orders"}}))
    reg = ToolRegistry(provider=app_tools_provider(lambda: st))
    assert reg.names() == ["shop_object_access", "shop_open"] and "shop_open" in reg and len(reg) == 2
    reader = Principal(id="1", username="bob", permissions=("sql:shop:orders",))
    assert [t["name"] for t in reg.definitions(reader)] == ["shop_open"]
    assert [t["name"] for t in reg.definitions(Principal(id="1", username="a", is_superuser=True))] == ["shop_object_access", "shop_open"]
    current_principal.set(reader)
    content, is_error = await reg.execute("shop_object_access", {"object_name": "P4210"})
    assert is_error and "missing plugin:shop.lookup:j_object_access" in content
    content, is_error = await reg.execute("shop_open", {"object_name": "P4210"})
    assert not is_error and '"object": "P4210"' in content


@pytest.mark.asyncio
async def test_a_failing_function_is_an_error_result(plugins, monkeypatch) -> None:
    monkeypatch.setattr("liberty.ai.app_tools.plugins_root", lambda: plugins)
    st = _state(_cfg({"broken": {"callable": "shop.lookup:j_broken", "description": "x"}}))
    content, is_error = await ToolRegistry(provider=app_tools_provider(lambda: st)).execute("shop_broken", {"table": "T"})
    assert is_error and "the database said no" in content


def test_a_reload_is_seen_without_rebuilding_the_assistant(plugins, monkeypatch) -> None:
    monkeypatch.setattr("liberty.ai.app_tools.plugins_root", lambda: plugins)
    st = _state(None)
    a = build_assistant(AISettings(enabled=True, api_key="", connector_tools=False, explorer_tools=False), SimpleNamespace(), state=lambda: st)
    builtin = a.tools.names()
    assert "describe_instance" in builtin and not any(n.startswith("shop_") for n in builtin)
    st.ai_config = _cfg({"object_access": ACCESS})                         # ai.toml reloaded
    assert a.tools.names() == [*builtin, "shop_object_access"]             # after the built-in ones
    assert [t["name"] for t in a._request_kwargs(model=None)["tools"]][-1] == "shop_object_access"
    st.ai_config = _cfg({})
    assert a.tools.names() == builtin
    # the operator can switch the applications' tools off
    off = build_assistant(AISettings(enabled=True, api_key="", app_tools=False), SimpleNamespace(), state=lambda: _state(_cfg({"object_access": ACCESS})))
    assert not any(n.startswith("shop_") for n in off.tools.names())


def test_a_built_in_name_wins(plugins, monkeypatch) -> None:
    from liberty.ai.tools import tool

    monkeypatch.setattr("liberty.ai.app_tools.plugins_root", lambda: plugins)
    st = _state(_cfg({"object_access": ACCESS}))
    reg = ToolRegistry(provider=app_tools_provider(lambda: st)).add(tool(lambda: "built-in", name="shop_object_access"))
    assert reg.names() == ["shop_object_access"] and reg.get("shop_object_access").permission is None


# ── a tool that changes something (`writes`): proposed in the chat, applied by the card ──────────

WRITER = '''
DONE: list = []


async def j_close(*, connectors, app_state=None, order: str, apply: bool = False, **_: object) -> dict:
    """Close an order.

    Args:
        order: the order number.
    """
    if not apply:
        return {"summary": f"Close the order {order}", "target": "orders", "notes": ["It cannot be reopened."], "order": order}
    if order == "BAD":
        return {"ok": False, "error": "the order is locked"}
    DONE.append((order, app_state is not None))
    return {"ok": True, "closed": order}


def j_forgets_apply(*, order: str) -> dict:
    return {"order": order}


async def j_files(*, order: str, apply: bool = False) -> dict:
    from liberty.ai.proposal import Proposal, wrap
    return wrap(Proposal(kind="files", summary=f"files of {order}", target_path="a.txt",
                         payload={"files": [{"path": "a.txt", "content": order, "encoding": "text"}]}))
'''

CLOSE = {"callable": "shop.orders:j_close", "description": "Close an order.", "writes": True}


@pytest.fixture
def writer(plugins):
    (plugins / "shop" / "orders.py").write_text(textwrap.dedent(WRITER))
    yield plugins


def _wstate(cfg, *, write_tools: bool = True):
    connectors = SimpleNamespace(names=lambda: ["shop"])
    return SimpleNamespace(ai_config=cfg, connectors=connectors, settings=SimpleNamespace(ai=SimpleNamespace(write_tools=write_tools)))


def test_a_writing_tool_needs_the_switch_and_its_apply(writer, caplog) -> None:
    cfg = _cfg({"close": CLOSE, "forgets": {**CLOSE, "callable": "shop.orders:j_forgets_apply"},
                "files": {**CLOSE, "callable": "shop.orders:j_files"}, "read": ACCESS})
    off = _wstate(cfg, write_tools=False)
    assert [t.name for t in build_app_tools(cfg, state=lambda: off, root=writer)] == ["shop_read"]     # [ai] write_tools off
    on = _wstate(cfg)
    tools = {t.name: t for t in build_app_tools(cfg, state=lambda: on, root=writer)}
    assert list(tools) == ["shop_close", "shop_files", "shop_read"] and "must take `apply: bool`" in caplog.text
    close = tools["shop_close"]
    assert close.read_only is False and close.permission == "plugin:shop.orders:j_close" and close.permissions == ("ai:write",)
    assert close.input_schema == {"type": "object", "required": ["order"], "properties": {"order": {"type": "string", "description": "the order number."}}}
    assert tools["shop_read"].read_only is True and tools["shop_read"].permissions == ()


@pytest.mark.asyncio
async def test_the_chat_proposes_the_card_applies_and_mcp_acts(writer, monkeypatch) -> None:
    import json

    from liberty.ai.app_tools import applying
    from liberty.ai.tools import current_channel

    monkeypatch.setattr("liberty.ai.app_tools.plugins_root", lambda: writer)
    st = _wstate(_cfg({"close": CLOSE, "files": {**CLOSE, "callable": "shop.orders:j_files"}}))
    reg = ToolRegistry(provider=app_tools_provider(lambda: st))
    current_principal.set(Principal(id="1", username="bob", permissions=("plugin:*", "ai:write")))
    # in the chat: checked, proposed — the model's `apply` is never taken
    content, is_error = await reg.execute("shop_close", {"order": "A1", "apply": True})
    out = json.loads(content)
    done = sys.modules["shop.orders"].DONE
    assert not is_error and done == [] and "Stop here and wait" in out["message"]
    assert out["proposal"] == {"kind": "app_tool", "summary": "Close the order A1", "target_path": "orders", "app": "shop",
                               "payload": {"tool": "shop_close", "arguments": {"order": "A1"},
                                           "preview": {"summary": "Close the order A1", "target": "orders", "notes": ["It cannot be reopened."], "order": "A1"}},
                               "notes": ["It cannot be reopened."]}
    # the card applied: the same arguments, done
    token = applying.set(True)
    try:
        content, is_error = await reg.execute("shop_close", {"order": "A1"})
    finally:
        applying.reset(token)
    assert not is_error and json.loads(content) == {"ok": True, "closed": "A1"} and done == [("A1", True)]
    # over MCP (the client asked its own user): done at once
    token = current_channel.set("mcp")
    try:
        await reg.execute("shop_close", {"order": "A2"})
    finally:
        current_channel.reset(token)
    assert done == [("A1", True), ("A2", True)]
    # a function that proposes its own card (files to download): passed on as it is
    out = json.loads((await reg.execute("shop_files", {"order": "A3"}))[0])
    assert out["proposal"]["kind"] == "files" and out["proposal"]["payload"]["files"][0]["content"] == "A3"


@pytest.mark.asyncio
async def test_a_writing_tool_asks_ai_write_and_its_own_permission(writer, monkeypatch) -> None:
    import json

    monkeypatch.setattr("liberty.ai.app_tools.plugins_root", lambda: writer)
    st = _wstate(_cfg({"close": CLOSE, "build": {**CLOSE, "permission": "liberty:develop"}}))
    reg = ToolRegistry(provider=app_tools_provider(lambda: st))
    names = lambda *perms: [t["name"] for t in reg.definitions(Principal(id="1", username="u", permissions=perms))]  # noqa: E731
    assert names("plugin:*") == []                                              # no ai:write
    assert names("plugin:*", "ai:write") == ["shop_close"]                      # the builders' tool is a developer's
    assert names("*", "ai:write") == ["shop_close"]                             # `*` does not make a developer
    assert names("liberty:develop", "ai:write") == ["shop_build"]
    build = reg.get("shop_build")
    assert build.developer_only and build.permission is None and build.permissions == ("ai:write",)
    current_principal.set(Principal(id="1", username="u", permissions=("plugin:*",)))
    content, is_error = await reg.execute("shop_close", {"order": "A1"})
    assert is_error and "missing ai:write" in content
    current_principal.set(Principal(id="1", username="u", permissions=("*", "ai:write")))
    content, is_error = await reg.execute("shop_build", {"order": "A1"})
    assert is_error and "liberty:develop" in content
    current_principal.set(Principal(id="1", username="u", permissions=("liberty:develop", "ai:write")))
    content, is_error = await reg.execute("shop_build", {"order": "A1"})
    assert not is_error and json.loads(content)["proposal"]["kind"] == "app_tool"
    assert sys.modules["shop.orders"].DONE == []
    # the switch turned off after the tool was built: refused when it runs
    st.settings.ai.write_tools = False
    content, is_error = await reg.execute("shop_build", {"order": "A1"})
    assert is_error and "write_tools" in content


ROUTE_PLUGIN = '''
DONE: list = []


async def j_close(*, app_state=None, order: str, apply: bool = False) -> dict:
    """Close an order.

    Args:
        order: the order number.
    """
    if not apply:
        return {"summary": f"Close the order {order}", "notes": ["It cannot be reopened."]}
    if order == "BAD":
        return {"ok": False, "error": "the order is locked"}
    DONE.append((order, app_state is not None))
    return {"ok": True, "closed": order}


def j_read(*, order: str) -> dict:
    return {"order": order}
'''


def test_the_card_is_applied_by_its_route(tmp_path, monkeypatch) -> None:
    """POST /ai/app-tool calls the function again with apply = true — ai:write and the tool's own
    permission checked again; only a tool that writes, only with the write tools on."""
    from fastapi.testclient import TestClient

    from tests.test_ai_write_tools import _app, _h, _principal, _tool

    (tmp_path / "config").mkdir()
    pkg = tmp_path / "plugins" / "wapp"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "orders.py").write_text(ROUTE_PLUGIN)
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(tmp_path / "config"))
    monkeypatch.syspath_prepend(str(tmp_path / "plugins"))
    for mod in [m for m in sys.modules if m == "wapp" or m.startswith("wapp.")]:
        monkeypatch.delitem(sys.modules, mod)
    (tmp_path / "ai.toml").write_text(textwrap.dedent('''
        [ai.shop.tools.close]
        callable = "wapp.orders:j_close"
        description = "Close an order."
        writes = true
        permission = "sql:shop:*"

        [ai.shop.tools.read]
        callable = "wapp.orders:j_read"
        description = "Read an order."
        permission = "sql:shop:*"
    '''))
    app = _app(tmp_path)
    try:
        with TestClient(app) as client:
            done = __import__("wapp.orders", fromlist=["DONE"]).DONE
            assert "shop_close" in {t.name for t in app.state.ai.tools.offered(_principal(client, "writer"))}
            assert "shop_close" not in {t.name for t in app.state.ai.tools.offered(_principal(client, "nowrite"))}
            out, err = _tool(client, "writer", "shop_close", {"order": "A1"})
            assert not err and out["proposal"]["payload"] == {"tool": "shop_close", "arguments": {"order": "A1"},
                                                              "preview": {"summary": "Close the order A1", "notes": ["It cannot be reopened."]}}
            assert done == []

            def apply(user: str, tool: str = "shop_close", **arguments):
                return client.post("/ai/app-tool", json={"tool": tool, "arguments": arguments}, headers=_h(client, user))

            assert apply("nowrite", order="A1").status_code == 403                                   # no ai:write
            r = apply("reader", order="A1")                                                          # ai:write, not the tool's own
            assert r.status_code == 403 and "sql:shop:*" in r.json()["detail"]
            assert client.post("/ai/app-tool", json={"tool": "shop_close", "arguments": {}}).status_code == 401
            assert done == []
            r = apply("writer", order="A1")
            assert r.status_code == 200 and r.json() == {"ok": True, "closed": "A1"} and done == [("A1", True)]
            assert apply("writer", order="BAD").json() == {"ok": False, "error": "the order is locked"}   # said, not raised
            assert apply("writer", tool="shop_read", order="A1").status_code == 404                     # a read-only tool
            assert apply("writer", tool="sql_query").status_code == 404                                  # not an application's
            r = apply("writer")                                                                          # the function refuses
            assert r.status_code == 409 and "order" in r.json()["detail"]
    finally:
        for mod in [m for m in sys.modules if m == "wapp" or m.startswith("wapp.")]:
            sys.modules.pop(mod, None)
    off = _app(tmp_path / "off", write_tools=False) if (tmp_path / "off").mkdir() is None else None
    (tmp_path / "off" / "ai.toml").write_text((tmp_path / "ai.toml").read_text())
    with TestClient(off) as client:
        assert client.post("/ai/app-tool", json={"tool": "shop_close", "arguments": {"order": "A1"}}, headers=_h(client, "writer")).status_code == 404


@pytest.mark.asyncio
async def test_an_applications_function_replaces_one_endpoint_in_place(tmp_path, monkeypatch) -> None:
    """`replace_endpoint`: only that endpoint rewritten in connectors.toml (the rest as written, comments kept),
    validated, snapshotted, then reloaded — a developer's; unchanged, nothing written and no reload."""
    from fastapi import HTTPException

    from liberty.web.admin import assistant as admin_assistant

    path = tmp_path / "connectors.toml"
    path.write_text(textwrap.dedent('''
        # the operator's comment
        [connectors.erp]
        type = "api"
        base_url = "https://erp.test"

        [[connectors.erp.endpoints]]
        name = "keep"
        path = "/keep"

        [[connectors.erp.endpoints]]
        name = "run"
        method = "POST"
        path = "/run"
        body = '{"A": "{{A}}"}'
        params = [{ name = "A", help = "mine" }]
    '''))
    snaps: list = []
    reloads: list = []
    state = SimpleNamespace(settings=SimpleNamespace(connectors=SimpleNamespace(config_path=path)),
                            config_versions=SimpleNamespace(snapshot=lambda p, source: snaps.append(p)))

    async def reload(request, principal):
        reloads.append(request.app.state is state)
        return {}
    monkeypatch.setattr(admin_assistant, "reload_connectors", reload)
    dev = Principal(id="1", username="dev", permissions=("liberty:develop",))

    def change(before: dict) -> dict:
        return {**before, "body": '{"A": "{{A}}", "B": "{{B}}"}', "params": [*before["params"], {"name": "B"}]}

    out = await admin_assistant.replace_endpoint(state, dev, connector="erp", name="run", change=change)
    assert out["changed"] is True and reloads == [True] and snaps == [path]
    text = path.read_text()
    assert "# the operator's comment" in text and 'name = "keep"' in text and "{{B}}" in text
    out = await admin_assistant.replace_endpoint(state, dev, connector="erp", name="run", change=lambda before: before)
    assert out["changed"] is False and reloads == [True]                          # unchanged: nothing written, no reload
    with pytest.raises(HTTPException) as refused:
        await admin_assistant.replace_endpoint(state, Principal(id="2", username="u", permissions=("*",)), connector="erp", name="run", change=change)
    assert refused.value.status_code == 403
