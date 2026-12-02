"""What an application gives a screen at run time (liberty/screens/app_hooks.py): its default view (``view_from``) and
the user's rights on its actions (``rights_from`` + ``right`` / ``add_right`` / ``edit_right`` / ``delete_right``) —
the contracts normalised, and the screen route answering with them (a tiny application under a tmp ``plugins/``)."""

from __future__ import annotations

import asyncio
import textwrap
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from liberty.auth.db import AuthDatabase
from liberty.auth.service import AuthService
from liberty.config import AISettings, AppSettings, AuthSettings, ConnectorSettings, ScreenSettings, Settings
from liberty.connectors.config import PoolConfig
from liberty.connectors.db import PoolRegistry
from liberty.main import create_app
from liberty.screens import Screen, app_hooks
from liberty.screens.app_hooks import HookError, apply_rights, denied_operations, normalise_rights, normalise_view

JWT_SECRET = "screen-app-hooks-test-secret"


# ── the view contract ────────────────────────────────────────────────────────────────────────────────────────────────

def test_view_is_normalised_against_the_screen_columns() -> None:
    raw = {"name": " NomaUBL ", "columns": [
        {"name": "doc", "label": "Document", "l": {"fr": "N° document"}, "width": 90.0, "align": "right", "wrap": 1},
        {"name": "GHOST"},                                      # not on the screen: left out, said
        {"name": "STATUS", "hidden": True, "align": "middle"},  # an unknown alignment is dropped
        {"name": "Doc"},                                        # twice: the first stands
        "KCO",                                                  # a bare name is a column too
        {"label": "nameless"},
    ], "sort": {"column": "kco", "dir": "ASC"}, "max_rows": "750"}
    view, ignored = normalise_view(raw, ["DOC", "KCO", "STATUS"], language="fr-FR")
    assert ignored == ["GHOST"]
    assert view == {
        "name": "NomaUBL",
        "columns": [
            {"name": "DOC", "hidden": False, "label": "N° document", "width": 90, "wrap": True, "align": "right"},
            {"name": "STATUS", "hidden": True},
            {"name": "KCO", "hidden": False},
        ],
        "sort": {"column": "KCO", "dir": "asc"},
        "max_rows": 750,
    }
    # in English the default label; a sort on an unknown column, a bad row cap: left out
    view, _ = normalise_view({"columns": [{"name": "DOC", "label": "Document", "l": {"fr": "N°"}}], "sort": {"column": "X"}, "max_rows": -3},
                             ["DOC"], language="en")
    assert view == {"columns": [{"name": "DOC", "hidden": False, "label": "Document"}]}


def test_view_without_screen_columns_takes_every_name_and_nothing_applicable_is_none() -> None:
    view, ignored = normalise_view({"columns": [{"name": "a"}, {"name": "b", "width": 0}]}, [])
    assert view == {"columns": [{"name": "a", "hidden": False}, {"name": "b", "hidden": False}]} and ignored == []
    assert normalise_view({"columns": [{"name": "zz"}]}, ["DOC"]) == (None, ["zz"])
    with pytest.raises(HookError):
        normalise_view({"cols": []}, ["DOC"])
    with pytest.raises(HookError):
        normalise_view(["DOC"], ["DOC"])


# ── the rights contract ──────────────────────────────────────────────────────────────────────────────────────────────

def test_rights_contract() -> None:
    assert normalise_rights({"rights": ["invoice.create", " invoice.edit ", "", 3]}) == frozenset({"invoice.create", "invoice.edit"})
    assert normalise_rights({"rights": []}) == frozenset()
    for bad in ({"granted": ["x"]}, ["x"], {"rights": "x"}, None):
        with pytest.raises(HookError):
            normalise_rights(bad)


def _screen(**extra: object) -> Screen:
    return Screen(id="s", read_query="q", insert_query="q_post", update_query="q_put", delete_query="q_delete", **extra)  # type: ignore[arg-type]


def test_apply_rights_hides_what_is_not_granted() -> None:
    sc = _screen(rights_from="app.m:j_rights", add_right="r.add", edit_right="r.edit", delete_right="r.delete")
    body = {
        "insert_query": "q_post", "update_query": "q_put", "delete_query": "q_delete", "editable": True,
        "actions": [{"id": "a", "right": "r.run"}, {"id": "b"}, {"id": "c", "right": "r.other"}],
        "row_menu": [{"id": "m", "right": "r.run"}],
        "selection_actions": [{"id": "s", "right": "r.other"}],
        "dialog": {"tabs": [{"id": "t", "actions": [{"id": "x", "right": "r.other"}, {"id": "y"}]}, {"id": "u"}]},
    }
    out = apply_rights(body, sc, frozenset({"r.run", "r.edit"}))
    assert [a["id"] for a in out["actions"]] == ["a", "b"]
    assert [a["id"] for a in out["row_menu"]] == ["m"] and out["selection_actions"] == []
    assert [a["id"] for a in out["dialog"]["tabs"][0]["actions"]] == ["y"] and out["dialog"]["tabs"][1] == {"id": "u"}
    assert out["rights_denied"] == ["add", "delete"]
    assert out["insert_query"] is None and out["delete_query"] is None and out["update_query"] == "q_put"
    assert out["disable_add"] is True and out["editable"] is True
    assert body["actions"][2]["id"] == "c"                                  # the body handed in is left as it was
    # the rights could not be read: whatever asks one goes
    out = apply_rights(body, sc, None)
    assert [a["id"] for a in out["actions"]] == ["b"] and out["row_menu"] == []
    assert out["rights_denied"] == ["add", "edit", "delete"] and out["editable"] is False
    assert denied_operations(_screen(), None) == []


def test_rights_are_kept_a_while_per_user_and_environment(monkeypatch) -> None:
    from liberty.connectors.api import current_pool

    app_hooks.forget_rights()
    calls: list[str] = []

    async def fake(state, principal, connectors, ref, **kw):  # noqa: ANN001
        calls.append(principal.username)
        if ref == "down:j":
            raise HookError("unreachable")
        return {"rights": [f"for.{principal.username}"]}

    monkeypatch.setattr(app_hooks, "run_hook", fake)

    class P:
        def __init__(self, name: str) -> None:
            self.username = name

    async def go() -> None:
        assert await app_hooks.rights_of(None, P("ann"), None, "m:j", app="a", screen="s") == frozenset({"for.ann"})
        assert await app_hooks.rights_of(None, P("ann"), None, "m:j", app="a", screen="other") == frozenset({"for.ann"})
        assert await app_hooks.rights_of(None, P("bob"), None, "m:j", app="a", screen="s") == frozenset({"for.bob"})
        token = current_pool.set("test")
        try:
            await app_hooks.rights_of(None, P("ann"), None, "m:j", app="a", screen="s")
        finally:
            current_pool.reset(token)
        assert await app_hooks.rights_of(None, P("ann"), None, "down:j", app="a", screen="s") is None
        assert await app_hooks.rights_of(None, P("ann"), None, "down:j", app="a", screen="s") is None

    asyncio.run(go())
    assert calls == ["ann", "bob", "ann", "ann"]          # kept per user and environment; a failure kept a little too
    app_hooks.forget_rights()


# ── the screen route, end to end ─────────────────────────────────────────────────────────────────────────────────────

_PLUGIN = '''
CALLS = []


async def j_view(*, screen: str = "", language: str = "", **_):
    if screen == "down":
        raise RuntimeError("the application is unreachable")
    return {"name": "From the application", "sort": {"column": "NAME", "dir": "asc"}, "max_rows": 40,
            "columns": [{"name": "NAME", "label": "Name", "l": {"fr": "Nom"}, "width": 140}, {"name": "id"}, {"name": "ghost"}]}


async def j_rights(*, connectors, screen: str = ""):
    CALLS.append(screen)
    return {"rights": ["item.run", "item.edit"]}


def j_rights_down(**_):
    raise RuntimeError("the application is unreachable")
'''

_SCREENS = """
[screens.app1.items]
label = "Items"
read_query = "items_get"
insert_query = "items_put"
update_query = "items_put"
delete_query = "items_put"
view_from = "hooksapp.hooks:j_view"
rights_from = "hooksapp.hooks:j_rights"
add_right = "item.add"
edit_right = "item.edit"
columns = [{ name = "ID" }, { name = "NAME" }]

[[screens.app1.items.actions]]
id = "run"
type = "refresh"
right = "item.run"

[[screens.app1.items.actions]]
id = "drop"
type = "refresh"
right = "item.drop"

[[screens.app1.items.actions]]
id = "plain"
type = "refresh"

[screens.app1.down]
label = "Down"
read_query = "items_get"
delete_query = "items_put"
view_from = "hooksapp.hooks:j_view"
rights_from = "hooksapp.hooks:j_rights_down"
delete_right = "item.delete"
columns = [{ name = "ID" }, { name = "NAME" }]

[[screens.app1.down.row_menu]]
id = "run"
type = "refresh"
right = "item.run"

[[screens.app1.down.row_menu]]
id = "plain"
type = "refresh"

[screens.app1.bare]
read_query = "items_get"
"""


@pytest.fixture
def env(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    pkg = tmp_path / "plugins" / "hooksapp"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "hooks.py").write_text(textwrap.dedent(_PLUGIN))
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(tmp_path / "config"))
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    (tmp_path / "connectors.toml").write_text(textwrap.dedent(f"""
        [pools.default]
        url = "{db_url}"

        [connectors.app1]
        type = "sql"
        pool = "default"
        [[connectors.app1.queries]]
        name = "items_get"
        sql = "SELECT 1 AS ID, 'a' AS NAME"
        [[connectors.app1.queries]]
        name = "items_put"
        sql = "SELECT 1 AS ID"
        writable = true
        """))
    (tmp_path / "screens.toml").write_text(_SCREENS)

    async def seed() -> None:
        pools = PoolRegistry({"default": PoolConfig(url=db_url)})
        db = AuthDatabase(pools, "default")
        await db.create_schema()
        async with db.session() as s:
            svc = AuthService(s)
            await svc.get_or_create_role("admin", permissions=["*"])
            await svc.get_or_create_role("reader", permissions=["sql:app1:items_get"])     # no plugin: permission
            await svc.create_user("admin", password="adminpw", is_superuser=True, roles=["admin"])
            await svc.create_user("reader", password="readerpw", roles=["reader"])
            await svc.create_user("nobody", password="nobodypw")
        await pools.dispose()

    asyncio.run(seed())
    app_hooks.forget_rights()
    settings = Settings(
        app=AppSettings(static_dir=""),
        connectors=ConnectorSettings(config_path=Path(tmp_path / "connectors.toml")),
        screens=ScreenSettings(config_path=Path(tmp_path / "screens.toml")),
        auth=AuthSettings(backend="db", jwt_secret=JWT_SECRET, pool="default"),
        ai=AISettings(enabled=False),
    )
    yield create_app(settings)
    app_hooks.forget_rights()


def _h(client: TestClient, username: str, lang: str = "en") -> dict[str, str]:
    tok = client.post("/auth/login", json={"username": username, "password": f"{username}pw"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}", "X-Liberty-Lang": lang}


def test_screen_carries_the_application_view_and_the_rights(env) -> None:
    with TestClient(env) as client:
        for user in ("reader", "admin"):                     # the rights are the application's: a superuser too
            r = client.get("/api/screens/app1/items", headers=_h(client, user, "fr"))
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["app_view"] == {"name": "From the application", "max_rows": 40, "sort": {"column": "NAME", "dir": "asc"},
                                        "columns": [{"name": "NAME", "hidden": False, "label": "Nom", "width": 140},
                                                    {"name": "ID", "hidden": False}]}
            assert "app_view_problem" not in body
            assert [a["id"] for a in body["actions"]] == ["run", "plain"]
            assert body["rights_denied"] == ["add"] and body["insert_query"] is None and body["disable_add"] is True
            assert body["update_query"] == "items_put" and body["delete_query"] == "items_put"
        # the page's question: the same rights
        r = client.get("/api/screens/app1/items/rights", headers=_h(client, "reader"))
        assert r.status_code == 200 and r.json() == {"granted": ["item.edit", "item.run"]}
        # kept a minute: asked once per user
        import hooksapp.hooks as hooks  # type: ignore[import-not-found]
        assert hooks.CALLS == ["items", "items"]


def test_a_failing_application_leaves_the_screen_whole(env) -> None:
    with TestClient(env) as client:
        r = client.get("/api/screens/app1/down", headers=_h(client, "reader"))
        assert r.status_code == 200, r.text
        body = r.json()
        assert "app_view" not in body and "unreachable" in body["app_view_problem"]
        assert [a["id"] for a in body["row_menu"]] == ["plain"]           # the safe side
        assert body["rights_denied"] == ["delete"] and body["delete_query"] is None
        assert client.get("/api/screens/app1/down/rights", headers=_h(client, "reader")).json() == {"granted": None}


def test_rights_route_is_gated_by_the_screen(env) -> None:
    with TestClient(env) as client:
        assert client.get("/api/screens/app1/items/rights", headers=_h(client, "nobody")).status_code == 404
        assert client.get("/api/screens/app1/bare/rights", headers=_h(client, "admin")).status_code == 404
        bare = client.get("/api/screens/app1/bare", headers=_h(client, "admin")).json()
        assert "app_view" not in bare and "rights_denied" not in bare
