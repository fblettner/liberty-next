"""The notices an application keeps itself, in the bell: ``[sources.<app>]`` of notifications.toml
(:class:`liberty.notify.rules.NoticeSource`), the answer's contract (:mod:`liberty.notify.sources`), the routes
``/api/notifications/sources`` and the file's merge at an upgrade."""

from __future__ import annotations

import asyncio
import json
import textwrap
import tomllib
from pathlib import Path

import pytest
import tomli_w
from fastapi.testclient import TestClient

from liberty.applications import application_parts
from liberty.auth.db import AuthDatabase
from liberty.auth.service import AuthService
from liberty.config import AISettings, AppSettings, AuthSettings, ConnectorSettings, NotifySettings, Settings
from liberty.config_merge import BUNDLED_DIR, merge_config_dir, merge_file, resolve_path
from liberty.connectors.config import PoolConfig
from liberty.connectors.db import PoolRegistry
from liberty.main import create_app
from liberty.notify.rules import NotificationsFile, parse_notification_rules
from liberty.notify.sources import clamp_limit, normalise_answer, safe_link

JWT_SECRET = "notice-sources-test-secret-0123456789"


# ── the answer's contract ─────────────────────────────────────────────────────────────────────
def test_an_answer_is_put_in_the_bells_shape() -> None:
    got = normalise_answer({"items": [
        {"id": 12, "subject": "Rejected", "body": "line 1\nline 2", "at": "2026-12-02T09:14:00", "read": "false",
         "link": "/app/nomaubl/invoices?doc=1", "meta": ["1002 · RI · 00001"], "failed": 1, "ran": 2},
        {"id": "13"},                                   # every other field missing: defaulted
        {"subject": "no id"},                           # not a notice: left out
        "noise",
    ], "next_before": 11})
    first, second = got["items"]
    assert first == {"id": "12", "subject": "Rejected", "body": "line 1\nline 2", "at": "2026-12-02T09:14:00", "read": False,
                     "link": "/app/nomaubl/invoices?doc=1", "meta": ["1002 · RI · 00001"], "failed": 1, "ran": 2}
    assert second == {"id": "13", "subject": "", "body": "", "at": "", "read": False, "link": None, "meta": [], "failed": 0, "ran": 0}
    # no count given: the unread items'; the cursor as text, empty when there is no more
    assert got["unread"] == 2 and got["next_before"] == "11"
    assert normalise_answer({"items": [], "unread": "5"}) == {"items": [], "unread": 5, "next_before": ""}
    assert normalise_answer(None) == {"items": [], "unread": 0, "next_before": ""}
    # a failed action ran: never fewer ran than failed
    assert normalise_answer({"items": [{"id": "1", "failed": 3}]})["items"][0]["ran"] == 3


def test_a_link_is_a_route_of_liberty_only() -> None:
    assert safe_link("/screen/nomaubl/notifications") == "/screen/nomaubl/notifications"
    for bad in ("https://evil.test", "//evil.test/x", "javascript:alert(1)", "app/x", "/\\evil", "", None):
        assert safe_link(bad) is None
    assert (clamp_limit("7"), clamp_limit(0), clamp_limit(10_000), clamp_limit("x")) == (7, 1, 100, 10)


def test_a_source_is_declared_with_functions() -> None:
    cfg = parse_notification_rules({"sources": {"nomaubl": {"label": "NomaUBL", "l": {"fr": "NomaUBL"}, "list": "nomaubl.notifications:j_bell",
                                                            "read": "nomaubl.notifications:j_read", "inbox": "/screen/nomaubl/notifications"}}})
    src = cfg.sources["nomaubl"]
    assert (src.list, src.read, src.read_all, src.enabled) == ("nomaubl.notifications:j_bell", "nomaubl.notifications:j_read", None, True)
    with pytest.raises(ValueError):
        parse_notification_rules({"sources": {"x": {"list": "not a function"}}})
    with pytest.raises(ValueError):
        parse_notification_rules({"sources": {"x": {"list": "a.b:c", "unknown": 1}}})
    assert NotificationsFile().sources == {}


# ── the routes ────────────────────────────────────────────────────────────────────────────────
_PLUGIN = '''
CALLS = []


async def j_list(*, connectors, limit: int = 10, before: str = "", lang: str = "en") -> dict:
    CALLS.append({"limit": limit, "before": before, "lang": lang})
    items = [{"id": "2", "subject": "Second", "at": "2026-12-02T10:00:00", "link": "https://evil.test"},
             {"id": "1", "subject": "First", "at": "2026-12-01T10:00:00", "read": True}]
    return {"items": items if not before else [], "next_before": "1" if not before else ""}


async def j_read(*, id: str) -> dict:
    CALLS.append({"read": id})
    return {"read": True}


async def j_read_all() -> dict:
    CALLS.append({"read_all": True})
    return {"updated": 2}


async def j_boom(**_) -> dict:
    raise RuntimeError("the application cannot be reached")
'''

_SOURCES = """
[sources.bellsrc]
label = "Source"
l = { fr = "La source" }
list = "bellsrc.bell:j_list"
read = "bellsrc.bell:j_read"
read_all = "bellsrc.bell:j_read_all"
inbox = "/screen/bellsrc/inbox"

[sources.broken]
list = "bellsrc.bell:j_boom"

[sources.off]
enabled = false
list = "bellsrc.bell:j_list"
"""


def _seed(db_url: str) -> None:
    async def go() -> None:
        pools = PoolRegistry({"default": PoolConfig(url=db_url)})
        auth = AuthDatabase(pools, "default")
        await auth.create_schema()
        async with auth.session() as s:
            svc = AuthService(s)
            await svc.get_or_create_role("admin", permissions=["*"])
            await svc.get_or_create_role("bell", permissions=["plugin:bellsrc.bell:j_list"])
            await svc.create_user("admin", password="adminpw", is_superuser=True, roles=["admin"])
            await svc.create_user("bellman", password="bellmanpw", roles=["bell"])
            await svc.create_user("reader", password="readerpw")
        await pools.dispose()
    asyncio.run(go())


@pytest.fixture
def env(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    pkg = tmp_path / "plugins" / "bellsrc"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "bell.py").write_text(textwrap.dedent(_PLUGIN))
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(tmp_path / "config"))
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    (tmp_path / "connectors.toml").write_text(f'[pools.default]\nurl = "{db_url}"\n')
    (tmp_path / "notifications.toml").write_text(_SOURCES)
    _seed(db_url)
    settings = Settings(
        app=AppSettings(static_dir=""),
        connectors=ConnectorSettings(config_path=Path(tmp_path / "connectors.toml")),
        auth=AuthSettings(backend="db", jwt_secret=JWT_SECRET, pool="default"),
        ai=AISettings(enabled=False),
        notify=NotifySettings(config_path=tmp_path / "notifications.toml"),
    )
    return create_app(settings)


def _h(client: TestClient, username: str, **extra: str) -> dict[str, str]:
    r = client.post("/auth/login", json={"username": username, "password": f"{username}pw"})
    return {"Authorization": f"Bearer {r.json()['access_token']}", **extra}


def _calls() -> list[dict]:
    import bellsrc.bell  # type: ignore[import-not-found]   # the plugin written by the fixture

    return bellsrc.bell.CALLS


def test_the_sources_a_user_may_read(env) -> None:
    with TestClient(env) as client:
        assert client.get("/api/notifications/sources").status_code == 401
        assert client.get("/api/notifications/sources", headers=_h(client, "reader")).json() == {"sources": []}
        # the list function's permission alone: the source, its notices not markable
        got = client.get("/api/notifications/sources", headers=_h(client, "bellman", **{"X-Liberty-Lang": "fr"})).json()["sources"]
        assert got == [{"app": "bellsrc", "label": "La source", "inbox": "/screen/bellsrc/inbox", "read": False, "read_all": False}]
        # a superuser: every source on (not the one turned off), the label in his language
        admin = client.get("/api/notifications/sources", headers=_h(client, "admin")).json()["sources"]
        assert [(s["app"], s["label"], s["read"]) for s in admin] == [("bellsrc", "Source", True), ("broken", "broken", False)]


def test_a_sources_notices_follow_the_contract_and_its_paging(env) -> None:
    with TestClient(env) as client:
        h = _h(client, "bellman", **{"X-Liberty-Lang": "fr-FR"})
        r = client.get("/api/notifications/sources/bellsrc?limit=5", headers=h)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["app"] == "bellsrc" and [i["id"] for i in body["items"]] == ["2", "1"]
        assert body["items"][0]["link"] is None and body["items"][1]["read"] is True     # another site's link dropped
        assert body["unread"] == 1 and body["next_before"] == "1"
        assert _calls()[-1] == {"limit": 5, "before": "", "lang": "fr"}
        # the cursor handed back is passed through
        assert client.get("/api/notifications/sources/bellsrc?limit=500&before=1", headers=h).json()["items"] == []
        assert _calls()[-1] == {"limit": 100, "before": "1", "lang": "fr"}


def test_a_source_is_refused_to_who_may_not_call_it(env) -> None:
    with TestClient(env) as client:
        reader = _h(client, "reader")
        r = client.get("/api/notifications/sources/bellsrc", headers=reader)
        assert r.status_code == 403 and "plugin:bellsrc.bell:j_list" in r.json()["detail"]
        # marking read needs the read function's permission
        bellman = _h(client, "bellman")
        assert client.post("/api/notifications/sources/bellsrc/read", json={"id": "2"}, headers=bellman).status_code == 403
        # unknown, or turned off: not named
        assert client.get("/api/notifications/sources/nope", headers=reader).status_code == 404
        assert client.get("/api/notifications/sources/off", headers=_h(client, "admin")).status_code == 404


def test_an_application_the_licence_does_not_cover_has_no_source(env) -> None:
    with TestClient(env) as client:
        admin = _h(client, "admin")
        client.app.state.connectors.unlicensed = frozenset({"bellsrc"})
        # its own source, and another one whose functions are the application's
        assert client.get("/api/notifications/sources", headers=admin).json()["sources"] == []
        assert client.get("/api/notifications/sources/bellsrc", headers=admin).status_code == 404
        assert client.post("/api/notifications/sources/bellsrc/read_all", headers=admin).status_code == 404
        client.app.state.connectors.unlicensed = frozenset()
        assert client.get("/api/notifications/sources/bellsrc", headers=admin).status_code == 200


def test_a_notice_is_marked_read_in_its_application(env) -> None:
    with TestClient(env) as client:
        admin = _h(client, "admin")
        r = client.post("/api/notifications/sources/bellsrc/read", json={"id": "2"}, headers=admin)
        assert r.status_code == 200 and r.json() == {"app": "bellsrc", "answer": {"read": True}}
        assert _calls()[-1] == {"read": "2"}
        assert client.post("/api/notifications/sources/bellsrc/read_all", headers=admin).json()["answer"] == {"updated": 2}
        # a source without read functions says so
        assert client.post("/api/notifications/sources/broken/read", json={"id": "1"}, headers=admin).status_code == 404
        assert client.post("/api/notifications/sources/bellsrc/read", json={}, headers=admin).status_code == 422


def test_a_source_that_fails_answers_its_error(env) -> None:
    with TestClient(env) as client:
        r = client.get("/api/notifications/sources/broken", headers=_h(client, "admin"))
        assert r.status_code == 400 and "cannot be reached" in r.json()["detail"]


def test_the_builder_saves_rules_and_sources_apart(env, tmp_path) -> None:
    with TestClient(env) as client:
        admin = _h(client, "admin")
        got = client.get("/admin/config/notifications/parsed", headers=admin).json()
        assert set(got["sources"]) == {"bellsrc", "broken", "off"} and got["notifications"] == {}
        # the rules alone: the sources stay
        rule = {"trigger": {"kind": "action"}, "subject": "Hi"}
        assert client.put("/admin/config/notifications/parsed", json={"notifications": {"hi": rule}}, headers=admin).status_code == 200
        saved = tomllib.loads((tmp_path / "notifications.toml").read_text())
        assert set(saved["sources"]) == {"bellsrc", "broken", "off"} and "hi" in saved["notifications"]
        # the sources alone: the rules stay, and the bell reads the new table at once
        r = client.put("/admin/config/notifications/parsed", json={"sources": {"bellsrc": got["sources"]["bellsrc"]}}, headers=admin)
        assert r.status_code == 200, r.text
        saved = tomllib.loads((tmp_path / "notifications.toml").read_text())
        assert set(saved["sources"]) == {"bellsrc"} and "hi" in saved["notifications"]
        assert [s["app"] for s in client.get("/api/notifications/sources", headers=admin).json()["sources"]] == ["bellsrc"]
        bad = client.put("/admin/config/notifications/parsed", json={"sources": {"x": {"list": "nope"}}}, headers=admin)
        assert bad.status_code == 422


# ── the file at an upgrade, and with its application ──────────────────────────────────────────
def _src(ref: str, **kw) -> dict:
    return {"label": "NomaUBL", "list": ref, **kw}


def test_sources_merge_per_application() -> None:
    prev = {"sources": {"nomaubl": _src("nomaubl.notifications:j_list"), "old": _src("old.n:j_list")}}
    live = {"notifications": {"mine": {"trigger": {"kind": "action"}, "subject": "x"}},
            "sources": {"nomaubl": _src("nomaubl.notifications:j_list"), "old": _src("old.n:j_list"), "own": _src("own.n:j_list")}}
    wheel = {"sources": {"nomaubl": _src("nomaubl.notifications:j_bell"), "nomajde": _src("nomajde.n:j_bell")}}
    merged, rep = merge_file("notifications.toml", wheel, live, prev)
    assert merged["sources"]["nomaubl"]["list"] == "nomaubl.notifications:j_bell" and rep.refreshed == ["notice_source: nomaubl"]
    assert rep.added == ["notice_source: nomajde"] and rep.removed == ["notice_source: old"]
    assert "own" in merged["sources"] and "mine" in merged["notifications"]
    assert resolve_path("notice_source", "nomaubl", "notifications.toml") == (["sources"], "nomaubl")
    assert resolve_path("notification_rule", "mine", "notifications.toml") == (["notifications"], "mine")
    parse_notification_rules(merged)


def test_the_notifications_file_is_merged_by_the_installer(tmp_path: Path) -> None:
    wheel, live = tmp_path / "wheel", tmp_path / "live"
    for d in (wheel, live):
        d.mkdir()
    (wheel / "notifications.toml").write_text(tomli_w.dumps({"sources": {"nomaubl": _src("nomaubl.notifications:j_bell")}}))
    # the operator's file holds a rule of his own: kept, the shipment's source added
    (live / "notifications.toml").write_text(tomli_w.dumps({"notifications": {"mine": {"trigger": {"kind": "action"}, "subject": "x"}}}))
    rep = merge_config_dir(wheel, live, version="2")
    assert "notifications.toml" not in rep.preserved
    got = tomllib.loads((live / "notifications.toml").read_text())
    assert set(got["sources"]) == {"nomaubl"} and set(got["notifications"]) == {"mine"}
    assert json.loads((live / BUNDLED_DIR / "manifest.json").read_text())["files"] == ["notifications.toml"]


def test_a_source_goes_with_its_application() -> None:
    docs = {"notifications.toml": {"sources": {"demo": _src("demo.n:j_bell"), "main": _src("main.n:j_bell")}}}
    assert application_parts(docs, "demo").keys("notifications.toml") == {("notice_source", "demo")}
