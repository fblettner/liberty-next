"""Route-level tests for the admin write paths that had none (A7.1): find-usages /
find-dependencies / build-package → import-package round trip / clone-with-deps /
delete-with-deps / config move / the API-connector test harness / apply-proposal / the
change-package routes / nomaflow retention / the shared-actions catalog / the
``X-Liberty-Pool`` multi-pool header.

Every route also gets its auth gate pinned (401 anonymous, 403 non-superuser) — these are
the operator-facing write paths with the biggest blast radius, and the engines behind
them were tested while the HTTP layer was not (that's how the import-package upload
stayed broken for months).
"""

from __future__ import annotations

import asyncio
import json
import io
import sqlite3
import textwrap
import tomllib
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from liberty.auth.db import AuthDatabase
from liberty.auth.service import AuthService
from liberty.config import (
    ActionSettings,
    AISettings,
    AppSettings,
    AuthSettings,
    ChartSettings,
    ConnectorSettings,
    CryptoSettings,
    DashboardSettings,
    JobsSettings,
    MenuSettings,
    ScreenSettings,
    Settings,
    ThemeSettings,
)
from liberty.connectors.config import PoolConfig
from liberty.connectors.db import PoolRegistry
from liberty.main import create_app

JWT_SECRET = "route-tests-secret-long-enough-for-hs256"


def _write(p: Path, body: str) -> None:
    p.write_text(textwrap.dedent(body).lstrip(), encoding="utf-8")


def _seed_auth(db_url: str) -> None:
    async def go() -> None:
        pools = PoolRegistry({"default": PoolConfig(url=db_url)})
        db = AuthDatabase(pools, "default")
        await db.create_schema()
        async with db.session() as s:
            svc = AuthService(s)
            await svc.get_or_create_role("admin", permissions=["*"])
            await svc.get_or_create_role("reader", permissions=["sql:foo:*", "api:*"])
            await svc.create_user("admin", password="adminpw", is_superuser=True, roles=["admin"])
            await svc.create_user("reader", password="readerpw", roles=["reader"])
        await pools.dispose()

    asyncio.run(go())


@pytest.fixture
def env(tmp_path: Path):
    return make_env(tmp_path)


def make_env(tmp_path: Path):
    """A small but complete config tree on two SQLite pools: connector ``foo`` (default pool,
    may also run on ``alt``), a screen + chart + dashboard + menu + dictionary scope + a
    shared action, nomaflow on the default pool (scheduler off)."""
    default_db = tmp_path / "default.db"
    alt_db = tmp_path / "alt.db"
    with sqlite3.connect(alt_db) as c:  # a marker table that exists ONLY on the alt pool
        c.execute("CREATE TABLE marker (x INTEGER)")
    db_url = f"sqlite+aiosqlite:///{default_db}"
    _seed_auth(db_url)
    _write(tmp_path / "connectors.toml", f"""
        [pools.default]
        url = "{db_url}"
        [pools.alt]
        url = "sqlite+aiosqlite:///{alt_db}"

        [connectors.foo]
        type = "sql"
        pool = "default"
        pools = ["alt"]

        [[connectors.foo.queries]]
        name = "users_get"
        sql = "SELECT 1 AS id, 'ann' AS usr_name"

        [[connectors.foo.queries]]
        name = "users_put"
        sql = "UPDATE sqlite_master SET name = :USR_NAME WHERE 1 = 0"
        writable = true

        [[connectors.foo.queries]]
        name = "markers_get"
        sql = "SELECT count(*) AS n FROM sqlite_master WHERE name = 'marker'"

        [connectors.foo2]
        type = "sql"
        pool = "default"

        [[connectors.foo2.queries]]
        name = "other_get"
        sql = "SELECT 2 AS two"
    """)
    _write(tmp_path / "dictionary.toml", """
        default_language = "en"
        [connectors.foo.entries.USR_NAME]
        label = "Username"
    """)
    _write(tmp_path / "screens.toml", """
        [screens.foo.users]
        connector = "foo"
        read_query = "users_get"
        update_query = "users_put"
        [[screens.foo.users.columns]]
        name = "usr_name"
        dd = "USR_NAME"
    """)
    _write(tmp_path / "menus.toml", """
        [menus.foo]
        label = "Foo"
        [[menus.foo.items]]
        id = "u"
        label = "Users"
        type = "query"
        connector = "foo"
        target = "users_get"
    """)
    _write(tmp_path / "charts.toml", """
        [charts.foo.users_chart]
        label = "Users"
        query = "users_get"
        [charts.foo.users_chart.spec]
        type = "bar"
        x = "usr_name"
        y = ["id"]
    """)
    _write(tmp_path / "dashboards.toml", """
        [dashboards.foo.overview]
        label = "Overview"
        [[dashboards.foo.overview.widgets]]
        type = "chart"
        chart = "users_chart"
    """)
    _write(tmp_path / "actions.toml", """
        [actions.ping]
        label = "Ping"
        [[actions.ping.steps]]
        id = "q"
        type = "run_query"
        connector = "foo"
        query = "users_get"
    """)
    (tmp_path / "jobs.toml").write_text("")
    settings = Settings(
        app=AppSettings(static_dir=""),
        connectors=ConnectorSettings(config_path=tmp_path / "connectors.toml"),
        menus=MenuSettings(config_path=tmp_path / "menus.toml"),
        screens=ScreenSettings(config_path=tmp_path / "screens.toml"),
        charts=ChartSettings(config_path=tmp_path / "charts.toml"),
        actions=ActionSettings(config_path=tmp_path / "actions.toml"),
        dashboards=DashboardSettings(config_path=tmp_path / "dashboards.toml"),
        theme=ThemeSettings(config_path=tmp_path / "theme.toml"),
        auth=AuthSettings(backend="db", jwt_secret=JWT_SECRET, pool="default"),
        ai=AISettings(enabled=False),
        jobs=JobsSettings(config_path=tmp_path / "jobs.toml", enabled=False),
        crypto=CryptoSettings(master_key="route-tests-master-key"),
    )
    return create_app(settings), tmp_path


def _h(client: TestClient, user: str) -> dict[str, str]:
    tok = client.post("/auth/login", json={"username": user, "password": f"{user}pw"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


# ── auth gates ──────────────────────────────────────────────────────────────────────


GATED_POSTS = [
    ("/admin/find-usages", {"kind": "query", "name": "users_get", "scope": "foo"}),
    ("/admin/find-dependencies", {"seeds": [{"kind": "screen", "name": "users", "scope": "foo"}]}),
    ("/admin/build-package", {"seeds": [{"kind": "screen", "name": "users", "scope": "foo"}]}),
    ("/admin/clone-with-deps", {"kind": "screen", "name": "users", "scope": "foo", "new_name": "x"}),
    ("/admin/delete-with-deps/preview", {"kind": "screen", "name": "users", "scope": "foo"}),
    ("/admin/delete-with-deps", {"kind": "screen", "name": "users", "scope": "foo"}),
    ("/admin/config/move", {"kind": "query", "name": "users_get", "from_connector": "foo", "to_connector": "foo2"}),
    ("/admin/config/api/test", {"config": {"type": "api", "base_url": "http://x", "auth_type": "none"}}),
    ("/admin/config/apply-proposal", {"kind": "dictionary_entries", "payload": {"scope": "foo", "entries": {}}}),
    ("/admin/changesets", {"application": "foo", "name": "p"}),
    ("/admin/changesets/apply", {"bundle": {}}),
    ("/admin/jobs/retention/sweep", None),
]


@pytest.mark.parametrize("path,body", GATED_POSTS, ids=[p for p, _ in GATED_POSTS])
def test_admin_write_routes_are_superuser_only(env, path, body) -> None:
    app, _ = env
    with TestClient(app) as client:
        assert client.post(path, json=body).status_code == 401
        assert client.post(path, json=body, headers=_h(client, "reader")).status_code == 403


def test_admin_read_routes_are_superuser_only(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        for path in ("/admin/changesets", "/admin/jobs/retention"):
            assert client.get(path).status_code == 401
            assert client.get(path, headers=_h(client, "reader")).status_code == 403


# ── usages / dependencies / packages ───────────────────────────────────────────────


def test_find_usages_lists_every_reference_to_a_query(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        r = client.post("/admin/find-usages", json={"kind": "query", "name": "users_get", "scope": "foo"}, headers=_h(client, "admin"))
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["count"] == len(body["usages"]) >= 3  # screen + menu item + chart (+ action)
        text = str(body["usages"])
        assert "users" in text and "users_chart" in text


def test_find_usages_rejects_unknown_kind(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        r = client.post("/admin/find-usages", json={"kind": "nope", "name": "x"}, headers=_h(client, "admin"))
        assert r.status_code == 400


def test_find_dependencies_walks_the_closure(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        r = client.post("/admin/find-dependencies", json={"seeds": [{"kind": "dashboard", "name": "overview", "scope": "foo"}]},
                        headers=_h(client, "admin"))
        assert r.status_code == 200, r.text
        text = str(r.json())
        # dashboard → chart → query → connector
        assert "users_chart" in text and "users_get" in text


def test_build_package_then_import_round_trips(env) -> None:
    app, tmp = env
    with TestClient(app) as client:
        h = _h(client, "admin")
        r = client.post("/admin/build-package", json={"seeds": [{"kind": "screen", "name": "users", "scope": "foo"}]}, headers=h)
        assert r.status_code == 200, r.text
        assert r.headers["content-type"].startswith("application/zip")
        names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
        assert "screens.toml" in names
        # Delete the screen, then import the package back → the screen is restored.
        d = client.post("/admin/delete-with-deps", json={"kind": "screen", "name": "users", "scope": "foo"}, headers=h)
        assert d.status_code == 200, d.text
        assert "users" not in app.state.screens.screens.get("foo", {})
        imp = client.post("/admin/import-package?strategy=overwrite", headers=h,
                          files={"package": ("p.zip", r.content, "application/zip")})
        assert imp.status_code == 200, imp.text
        report = imp.json()["report"]
        assert report["reloaded"] is True and not any(f["errors"] for f in report["files"])
        assert "users" in app.state.screens.screens["foo"]


def test_package_is_built_from_the_files_and_previews_identical(env) -> None:
    """C11 1a: the package carries what the files say (no model defaults), a connector left out of the
    selection still ships the queries the screen uses, and previewing it here changes nothing."""
    import tomllib
    app, tmp = env
    with TestClient(app) as client:
        h = _h(client, "admin")
        seeds = [{"kind": "screen", "name": "users", "scope": "foo"}]
        deps = client.post("/admin/find-dependencies", json={"seeds": seeds}, headers=h).json()["deps"]
        include = [{"kind": d["kind"], "scope": d["scope"], "name": d["name"]} for d in deps if d["kind"] not in ("connector", "pool")]
        r = client.post("/admin/build-package", json={"seeds": seeds, "include": include}, headers=h)
        assert r.status_code == 200, r.text
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        screens = tomllib.loads(zf.read("screens.toml").decode())
        assert screens == {"screens": {"foo": {"users": tomllib.loads((tmp / "screens.toml").read_text())["screens"]["foo"]["users"]}}}
        conns = tomllib.loads(zf.read("connectors.toml").decode())
        assert set(conns["connectors"]["foo"]) == {"queries"}            # items only, no header
        assert {q["name"] for q in conns["connectors"]["foo"]["queries"]} == {"users_get", "users_put"}
        assert json.loads(zf.read("manifest.json"))["source"]["version"]
        before = (tmp / "connectors.toml").read_text()
        prev = client.post("/admin/import-package?strategy=overwrite&dry_run=true", headers=h,
                           files={"package": ("p.zip", r.content, "application/zip")})
        assert prev.status_code == 200, prev.text
        rep = prev.json()["report"]
        assert rep["dry_run"] is True and rep["reloaded"] is False and not rep["warnings"]
        assert rep["summary"]["identical"] >= 4 and rep["summary"]["new"] == 0 and rep["summary"]["changed"] == 0
        assert (tmp / "connectors.toml").read_text() == before


def test_a_job_is_a_seed_with_its_queries_and_called_jobs(env) -> None:
    import tomllib
    app, tmp = env
    _write(tmp / "jobs.toml", """
        [[jobs]]
        id = "nightly"
        schedule = "0 2 * * *"
        [[jobs.steps]]
        name = "load"
        type = "sql_query"
        connector = "foo"
        query = "users_get"
        [[jobs.steps]]
        name = "next"
        type = "call_job"
        target_job_id = "ghost"
    """)
    with TestClient(app) as client:
        h = _h(client, "admin")
        seeds = [{"kind": "job", "name": "nightly"}]
        m = client.post("/admin/find-dependencies", json={"seeds": seeds}, headers=h).json()
        assert {(d["kind"], d["name"]) for d in m["deps"]} >= {("job", "nightly"), ("query", "users_get"), ("connector", "foo")}
        assert [x["name"] for x in m["missing"]] == ["ghost"]
        r = client.post("/admin/build-package", json={"seeds": seeds}, headers=h)
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        jobs = tomllib.loads(zf.read("jobs.toml").decode())["jobs"]
        assert [j["id"] for j in jobs] == ["nightly"] and jobs[0]["schedule"] == "0 2 * * *"


# ── clone / delete with dependencies ───────────────────────────────────────────────


def test_clone_with_deps_forks_the_screen_and_its_queries(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        h = _h(client, "admin")
        r = client.post("/admin/clone-with-deps", headers=h, json={
            "kind": "screen", "name": "users", "scope": "foo", "new_name": "users_copy",
            "suffix": "copy", "options": {"clone_queries": True},
        })
        assert r.status_code == 200, r.text
        assert "users_copy" in app.state.screens.screens["foo"]
        cloned = app.state.screens.screens["foo"]["users_copy"]
        # the base name takes the suffix, the CRUD slot stays: users_copy_get / users_copy_put
        assert cloned.read_query == "users_copy_get" and cloned.update_query == "users_copy_put"
        names = {q["name"] for q in client.get("/api/connectors/foo", headers=h).json()["queries"]}
        assert {"users_get", "users_copy_get", "users_copy_put"} <= names


def test_clone_with_deps_rejects_unknown_kind(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        r = client.post("/admin/clone-with-deps", headers=_h(client, "admin"),
                        json={"kind": "menu", "name": "x", "new_name": "y"})
        assert r.status_code == 400


def test_delete_with_deps_preserves_queries_still_in_use(env) -> None:
    """Clone ``users`` (sharing nothing), then delete the clone with ``delete_queries``: its own
    cloned queries go, the original ``users_get`` (still used by the original screen, the menu
    and the chart) stays."""
    app, _ = env
    with TestClient(app) as client:
        h = _h(client, "admin")
        assert client.post("/admin/clone-with-deps", headers=h, json={
            "kind": "screen", "name": "users", "scope": "foo", "new_name": "users_copy",
            "suffix": "copy", "options": {"clone_queries": True},
        }).status_code == 200
        preview = client.post("/admin/delete-with-deps/preview", headers=h,
                              json={"kind": "screen", "name": "users_copy", "scope": "foo", "options": {"delete_queries": True}})
        assert preview.status_code == 200, preview.text
        plan = preview.json()
        assert {q["name"] for q in plan["delete_queries"]} == {"users_copy_get", "users_copy_put"}
        assert plan["preserved_queries"] == []
        d = client.post("/admin/delete-with-deps", headers=h,
                        json={"kind": "screen", "name": "users_copy", "scope": "foo", "options": {"delete_queries": True}})
        assert d.status_code == 200, d.text
        assert "users_copy" not in app.state.screens.screens["foo"]
        names = {q["name"] for q in client.get("/api/connectors/foo", headers=h).json()["queries"]}
        assert "users_copy_get" not in names and "users_get" in names


def test_delete_keeps_the_rest_of_the_file_as_written(env, tmp_path: Path) -> None:
    """A dashboard deleted beside one whose widget is of its kind's default (``type = "chart"``): the delete used to
    rewrite the file from the model, dropping every default — the discriminator with it — and refused ("delete leaves
    dashboards invalid"). The entry now goes from the file as written; the others stay exactly as they were. Same for
    a screen: nothing it did not say is written out."""
    import tomllib

    app, _ = env
    dash = tmp_path / "dashboards.toml"
    dash.write_text(dash.read_text() + '[dashboards.foo.spare]\nlabel = "Spare"\n', encoding="utf-8")
    scr = tmp_path / "screens.toml"
    before = tomllib.loads(scr.read_text())["screens"]["foo"]
    with TestClient(app) as client:
        h = _h(client, "admin")
        assert client.post("/admin/clone-with-deps", headers=h, json={
            "kind": "screen", "name": "users", "scope": "foo", "new_name": "users_copy", "suffix": "copy",
            "options": {"clone_queries": False}}).status_code == 200
        before = tomllib.loads(scr.read_text())["screens"]["foo"]
        d = client.post("/admin/delete-with-deps", headers=h, json={"kind": "dashboard", "name": "spare", "scope": "foo"})
        assert d.status_code == 200, d.text
        left = tomllib.loads(dash.read_text())["dashboards"]["foo"]
        assert list(left) == ["overview"] and left["overview"]["widgets"] == [{"type": "chart", "chart": "users_chart"}]
        d = client.post("/admin/delete-with-deps", headers=h, json={"kind": "screen", "name": "users_copy", "scope": "foo"})
        assert d.status_code == 200, d.text
        assert tomllib.loads(scr.read_text())["screens"]["foo"] == {k: v for k, v in before.items() if k != "users_copy"}
        missing = client.post("/admin/delete-with-deps", headers=h, json={"kind": "dashboard", "name": "nope", "scope": "foo"})
        assert missing.status_code == 404
        # a dashboard cloned beside it: the same rule (the clone used to rewrite the others from the model too)
        c = client.post("/admin/clone-with-deps", headers=h, json={"kind": "dashboard", "name": "overview", "scope": "foo",
                                                                    "new_name": "overview_copy", "suffix": "copy"})
        assert c.status_code == 200, c.text
        left = tomllib.loads(dash.read_text())["dashboards"]["foo"]
        assert left["overview"]["widgets"] == [{"type": "chart", "chart": "users_chart"}] and "overview_copy" in left


# ── move between connectors ────────────────────────────────────────────────────────


def test_move_query_between_connectors(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        h = _h(client, "admin")
        r = client.post("/admin/config/move", headers=h,
                        json={"kind": "query", "name": "markers_get", "from_connector": "foo", "to_connector": "foo2"})
        assert r.status_code == 200, r.text
        assert client.post("/admin/reload", headers=h).status_code == 200  # move doesn't reload by itself
        foo = {q["name"] for q in client.get("/api/connectors/foo", headers=h).json()["queries"]}
        foo2 = {q["name"] for q in client.get("/api/connectors/foo2", headers=h).json()["queries"]}
        assert "markers_get" not in foo and "markers_get" in foo2


def test_move_rejects_unknown_target_connector(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        r = client.post("/admin/config/move", headers=_h(client, "admin"),
                        json={"kind": "query", "name": "markers_get", "from_connector": "foo", "to_connector": "nope"})
        assert r.status_code == 422


# ── API connector test harness ─────────────────────────────────────────────────────


def test_api_connector_test_harness_with_no_auth_succeeds_without_network(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        r = client.post("/admin/config/api/test", headers=_h(client, "admin"),
                        json={"config": {"type": "api", "base_url": "http://127.0.0.1:9", "auth_type": "none"}})
        assert r.status_code == 200, r.text
        assert isinstance(r.json(), dict)


def test_api_connector_test_harness_signs_in_then_runs_the_endpoint(env, monkeypatch) -> None:
    """``oauth2`` with an endpoint picked: the sign-in (its credentials in the body), then the call with the token — the
    Test tab used to stop at the token. A refused sign-in says what the server answered."""
    import httpx

    sent: list[tuple[str, dict, dict]] = []

    async def fake_request(self, method, url, **kwargs):          # the test connector's own client: nothing leaves
        body = json.loads(kwargs.get("content") or "{}")
        sent.append((str(url), body, dict(kwargs.get("headers") or {})))
        if str(url).endswith("/tokenrequest"):
            if body.get("password") != "pw":
                return httpx.Response(403, json={"message": "Authorization Failure"}, request=httpx.Request(method, url))
            return httpx.Response(200, json={"userInfo": {"token": "T1"}}, request=httpx.Request(method, url))
        return httpx.Response(200, json={"rows": 1}, request=httpx.Request(method, url))

    monkeypatch.setattr(httpx.AsyncClient, "request", fake_request)
    config = {"type": "api", "base_url": "https://ais.test", "auth_type": "oauth2", "auth_username": "JDE", "auth_password": "pw",
              "auth_token_endpoint": "/tokenrequest", "auth_token_field": "userInfo.token", "auth_token_header": "jde-AIS-Auth",
              "auth_token_body": '{"username": "{{username}}", "password": "{{password}}"}',
              "endpoints": [{"name": "data", "method": "POST", "path": "/dataservice", "body": "{}"}]}
    app, _ = env
    with TestClient(app) as client:
        h = _h(client, "admin")
        out = client.post("/admin/config/api/test", headers=h, json={"config": config, "test_endpoint": "data"}).json()
        assert out["kind"] == "smoke_call" and out["success"] is True
        assert sent[0][1] == {"username": "JDE", "password": "pw"}
        assert sent[1][2]["jde-AIS-Auth"] == "T1"
        refused = client.post("/admin/config/api/test", headers=h,
                              json={"config": {**config, "auth_password": "bad"}, "test_endpoint": "data"}).json()
        assert refused["kind"] == "oauth2_token" and refused["success"] is False
        assert "refused (HTTP 403)" in refused["error"] and "Authorization Failure" in refused["error"]


def test_api_connector_test_harness_rejects_an_invalid_config(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        r = client.post("/admin/config/api/test", headers=_h(client, "admin"),
                        json={"config": {"type": "api", "auth_type": "no-such-auth"}})
        assert r.status_code in (400, 422)


# ── AI proposal apply ──────────────────────────────────────────────────────────────


def test_apply_proposal_merges_dictionary_entries_and_reloads(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        h = _h(client, "admin")
        r = client.post("/admin/config/apply-proposal", headers=h, json={
            "kind": "dictionary_entries",
            "payload": {"scope": "foo", "entries": {"USR_EMAIL": {"label": "E-mail", "format": "text"}}},
        })
        assert r.status_code == 200, r.text
        assert r.json()["applied"] is True
        entries = client.get("/admin/config/dictionary/parsed", headers=h).json()["dictionary"]["connectors"]["foo"]["entries"]
        assert entries["USR_EMAIL"]["label"] == "E-mail"


def test_apply_proposal_screen_and_menu_keep_the_rest_as_written(env, tmp_path) -> None:
    """A screen or a menu entry the assistant proposed is added to the file as it is written: the other entries keep
    their text (rewritten from the loaded model, every default spelled out, nothing shipped looked untouched at the
    next upgrade — config_merge compares the files as written — and nothing was refreshed)."""
    app, _ = env
    screens_before = tomllib.loads((tmp_path / "screens.toml").read_text())["screens"]["foo"]["users"]
    menus_before = tomllib.loads((tmp_path / "menus.toml").read_text())["menus"]["foo"]
    with TestClient(app) as client:
        h = _h(client, "admin")
        r = client.post("/admin/config/apply-proposal", headers=h, json={"kind": "screen", "payload": {
            "app": "foo", "screen_id": "people", "screen": {"connector": "foo", "read_query": "users_get"}}})
        assert r.status_code == 200, r.text
        r = client.post("/admin/config/apply-proposal", headers=h, json={"kind": "menu_item", "payload": {
            "app": "foo", "item": {"id": "p", "label": "People", "type": "query", "connector": "foo", "target": "users_get"}}})
        assert r.status_code == 200, r.text
        # The same id again replaces the entry, it is not added twice.
        r = client.post("/admin/config/apply-proposal", headers=h, json={"kind": "menu_item", "payload": {
            "app": "foo", "item": {"id": "p", "label": "Persons", "type": "query", "connector": "foo", "target": "users_get"}}})
        assert r.status_code == 200, r.text
        # An invalid screen is refused, the file left alone.
        bad = client.post("/admin/config/apply-proposal", headers=h, json={"kind": "screen", "payload": {
            "app": "foo", "screen_id": "bad", "screen": {"connector": "foo", "no_such_field": 1}}})
        assert bad.status_code == 422, bad.text
    screens = tomllib.loads((tmp_path / "screens.toml").read_text())["screens"]["foo"]
    assert screens["users"] == screens_before
    assert screens["people"] == {"connector": "foo", "read_query": "users_get"}
    assert "bad" not in screens
    menus = tomllib.loads((tmp_path / "menus.toml").read_text())["menus"]["foo"]
    assert menus["items"][0] == menus_before["items"][0] and menus["label"] == "Foo"
    assert [(i["id"], i["label"]) for i in menus["items"]] == [("u", "Users"), ("p", "Persons")]


def test_apply_proposal_rejects_unknown_kind_and_bad_payload(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        h = _h(client, "admin")
        assert client.post("/admin/config/apply-proposal", headers=h, json={"kind": "nope", "payload": {}}).status_code == 400
        r = client.post("/admin/config/apply-proposal", headers=h, json={"kind": "dictionary_entries", "payload": {"scope": "foo"}})
        assert r.status_code == 422


# ── change packages ────────────────────────────────────────────────────────────────


def test_changeset_lifecycle_create_submit_reject_delete(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        h = _h(client, "admin")
        assert client.get("/admin/changesets", headers=h).status_code == 200
        r = client.post("/admin/changesets", headers=h, json={"application": "foo", "name": "parked work"})
        assert r.status_code == 200, r.text
        pkg = r.json(); pid = pkg["id"]
        assert pkg["entries"] == []
        assert client.get(f"/admin/changesets/{pid}", headers=h).status_code == 200
        # An empty package can't enter the approval flow — an invalid transition is a 409, not a 500.
        sub = client.post(f"/admin/changesets/{pid}/submit", headers=h)
        assert sub.status_code == 409, sub.text
        assert client.post(f"/admin/changesets/{pid}/reject", headers=h).status_code == 409  # not pending either
        assert client.delete(f"/admin/changesets/{pid}", headers=h).status_code == 200
        assert client.get(f"/admin/changesets/{pid}", headers=h).status_code == 404


def test_changeset_create_validates_input(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        assert client.post("/admin/changesets", headers=_h(client, "admin"), json={"application": " ", "name": ""}).status_code == 422


def test_changeset_apply_rejects_a_foreign_bundle(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        h = _h(client, "admin")
        assert client.post("/admin/changesets/apply", headers=h, json={"bundle": {"format": "something-else"}}).status_code == 400
        assert client.post("/admin/changesets/apply", headers=h, json={"bundle": {"format": "liberty-changeset/1"}}).status_code == 400


# ── nomaflow retention ─────────────────────────────────────────────────────────────


def test_retention_status_and_manual_sweep(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        h = _h(client, "admin")
        st = client.get("/admin/jobs/retention", headers=h)
        assert st.status_code == 200, st.text
        assert "policy" in st.json() and st.json()["last_sweep"] is None
        sw = client.post("/admin/jobs/retention/sweep", headers=h)
        assert sw.status_code == 200, sw.text
        assert client.get("/admin/jobs/retention", headers=h).json()["last_sweep"] is not None


# ── shared actions catalog ─────────────────────────────────────────────────────────


def test_shared_actions_catalog(env) -> None:
    app, _ = env
    with TestClient(app) as client:
        assert client.get("/api/actions").status_code == 401
        h = _h(client, "reader")  # any authenticated user
        ids = {a["id"] for a in client.get("/api/actions", headers=h).json()["actions"]}
        assert ids == {"ping"}
        assert client.get("/api/actions/ping", headers=h).json()["steps"][0]["query"] == "users_get"
        assert client.get("/api/actions/nope", headers=h).status_code == 404


# ── X-Liberty-Pool: multi-pool connectors ──────────────────────────────────────────


def test_x_liberty_pool_rebinds_a_multi_pool_connector(env) -> None:
    """``markers_get`` counts a table that exists only on the ``alt`` pool: 0 on the default
    pool, 1 when the header picks ``alt``; an unknown pool name is ignored (default)."""
    app, _ = env
    with TestClient(app) as client:
        h = _h(client, "reader")
        base = client.get("/api/sql/foo/markers_get", headers=h)
        assert base.status_code == 200, base.text
        assert base.json()["rows"][0]["n"] == 0
        alt = client.get("/api/sql/foo/markers_get", headers={**h, "X-Liberty-Pool": "alt"})
        assert alt.status_code == 200, alt.text
        assert alt.json()["rows"][0]["n"] == 1
        nope = client.get("/api/sql/foo/markers_get", headers={**h, "X-Liberty-Pool": "nope"})
        assert nope.status_code == 200 and nope.json()["rows"][0]["n"] == 0
        # the connector list names its pools and the default one (the environment a screen on it runs on
        # when none is picked — what a confirm message's #POOL# names)
        foo = next(c for c in client.get("/api/connectors", headers=h).json()["connectors"] if c["name"] == "foo")
        assert "alt" in foo["pools"] and foo["pool"] not in (None, "alt")
