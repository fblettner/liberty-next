"""Tests for ``/api/plugins`` — list + invoke plugin callables from a ``call_plugin`` action.

Same TestClient + DB-auth pattern as test_web_jobs.py. A tiny plugin package is written under a
tmp ``plugins/`` dir (pointed at via ``LIBERTY_APPS_DIR``) so discovery + real invocation run
end-to-end against the actual wiring (connector injection, kwarg coercion, permission gate)."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import textwrap
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from liberty.auth.db import AuthDatabase
from liberty.auth.service import AuthService
from liberty.config import (
    AISettings,
    AppSettings,
    AuthSettings,
    ChartSettings,
    ConnectorSettings,
    DashboardSettings,
    JobsSettings,
    MenuSettings,
    ScreenSettings,
    Settings,
)
from liberty.connectors.config import PoolConfig
from liberty.connectors.db import PoolRegistry
from liberty.jobs import JobDatabase
from liberty.main import create_app

JWT_SECRET = "web-plugins-test-secret"

_CONNECTORS_TOML = """
[pools.default]
url = "{db_url}"

[connectors.db]
type = "sql"
pool = "default"

[[connectors.db.queries]]
name = "answer"
sql = "SELECT 42 AS answer"

[connectors.other]
type = "sql"
pool = "default"

[[connectors.other.queries]]
name = "answer"
sql = "SELECT 43 AS answer"
"""

# A tiny plugin module: one ``j_*`` callable that exercises connector injection, str→int
# coercion (role_id), and a dict return (→ extras / first_row).
_PLUGIN_MODULE = '''
async def j_echo_merge(*, connectors, role_id: int, note: str = "") -> dict:
    return {"role_id": role_id, "note": note, "got_connectors": connectors is not None}


import os, shutil


async def j_take(*, uploads, into: str = "") -> dict:
    """keeps the files sent (a drop zone's upload) under *into*, as each one's relative path says"""
    out = []
    for u in uploads:
        dest = os.path.join(into, u["rel"])
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(u["path"], dest)
        out.append([u["name"], u["rel"], u["size"], u["content_type"]])
    return {"kept": out}


async def j_give(*, path: str = "", gone: str = "") -> dict:
    return {"path": path, "filename": "report.txt", "delete_after": gone == "yes"}


async def j_people(*, instance) -> dict:
    return await instance.people()


async def j_folder(*, path: str = "") -> dict:
    """a place of its own (a folder made in a space): a path that is data, not a file to send"""
    return {"path": path}


async def j_pointed(*, connectors, connector: str = "db", **_: object) -> dict:
    return {"connector": connector}
'''


def _seed_db(db_url: str) -> None:
    async def go() -> None:
        pools = PoolRegistry({"default": PoolConfig(url=db_url)})
        auth = AuthDatabase(pools, "default")
        await auth.create_schema()
        jobs = JobDatabase(pools, "default")
        await jobs.create_schema()
        async with auth.session() as s:
            svc = AuthService(s)
            await svc.get_or_create_role("admin", permissions=["*"])
            # A non-superuser who may run any plugin, and one who may not.
            await svc.get_or_create_role("plugins", permissions=["plugin:*"])
            # a role that may open one page an application ships
            await svc.get_or_create_role("pages", permissions=["page:plg:browse"])
            # may run any function and read the connector `other`
            await svc.get_or_create_role("others", permissions=["plugin:*", "sql:other:answer"])
            await svc.create_user("admin", password="adminpw", is_superuser=True, roles=["admin"])
            await svc.create_user("merger", password="mergerpw", roles=["plugins"])
            await svc.create_user("reader", password="readerpw")
            await svc.create_user("browser", password="browserpw", roles=["pages"])
            await svc.create_user("pointer", password="pointerpw", roles=["others"])
        await pools.dispose()
    asyncio.run(go())


@pytest.fixture
def env(tmp_path, monkeypatch):
    # plugins/ lives at ${LIBERTY_APPS_DIR}/../plugins — point the env var at tmp/config so the
    # plugins root resolves to tmp/plugins (the same resolution the endpoint + sys-path hook use).
    (tmp_path / "config").mkdir()
    pkg = tmp_path / "plugins" / "plg"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "merge.py").write_text(textwrap.dedent(_PLUGIN_MODULE))
    # two pages the application ships (liberty/web/app_pages.py), and files that are not pages
    (pkg / "pages").mkdir()
    (pkg / "pages" / "browse.js").write_text("export default () => null\n")
    (pkg / "pages" / "other.js").write_text("export default () => 1\n")
    (pkg / "pages" / "Bad-Name.js").write_text("nope")
    (pkg / "pages" / "source.tsx").write_text("nope")
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(tmp_path / "config"))

    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    conn_toml = tmp_path / "connectors.toml"
    conn_toml.write_text(_CONNECTORS_TOML.format(db_url=db_url))
    jobs_toml = tmp_path / "jobs.toml"
    jobs_toml.write_text("")
    _seed_db(db_url)
    settings = Settings(
        app=AppSettings(static_dir=""),
        connectors=ConnectorSettings(config_path=Path(conn_toml)),
        menus=MenuSettings(config_path=tmp_path / "menus.toml"),
        screens=ScreenSettings(config_path=tmp_path / "screens.toml"),
        charts=ChartSettings(config_path=tmp_path / "charts.toml"),
        dashboards=DashboardSettings(config_path=tmp_path / "dashboards.toml"),
        auth=AuthSettings(backend="db", jwt_secret=JWT_SECRET, pool="default"),
        ai=AISettings(enabled=False),
        jobs=JobsSettings(config_path=Path(jobs_toml), pool="default"),
    )
    return create_app(settings)


def _h(client: TestClient, username: str) -> dict[str, str]:
    r = client.post("/auth/login", json={"username": username, "password": f"{username}pw"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


CALLABLE = "plg.merge:j_echo_merge"


# ── GET /api/plugins/callables ────────────────────────────────────────────────────────────────
def test_callables_listed_for_who_may_run_them(env) -> None:
    """A developer (or superuser) gets every function and where the plugins live; anyone else only the functions
    they may run, and never the server's path — a signed-in customer used to read every application's functions."""
    with TestClient(env) as client:
        assert client.get("/api/plugins/callables").status_code == 401   # unauthenticated
        r = client.get("/api/plugins/callables", headers=_h(client, "reader"))
        assert r.status_code == 200 and r.json() == {"plugins_root": None, "callables": []}    # holds no plugin: permission
        merger = client.get("/api/plugins/callables", headers=_h(client, "merger")).json()
        assert CALLABLE in {c["callable"] for c in merger["callables"]} and merger["plugins_root"] is None
        admin = client.get("/api/plugins/callables", headers=_h(client, "admin")).json()
        assert CALLABLE in {c["callable"] for c in admin["callables"]} and admin["plugins_root"]


# ── POST /api/plugins/run ─────────────────────────────────────────────────────────────────────
def test_run_invokes_callable_with_injection_and_coercion(env) -> None:
    with TestClient(env) as client:
        r = client.post(
            "/api/plugins/run",
            headers=_h(client, "merger"),
            json={"callable": CALLABLE, "params": {"role_id": "7", "note": "hi"}},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["success"] is True
        # role_id coerced str→int, connectors injected, dict return surfaced as extras/first_row.
        assert body["extras"] == {"role_id": 7, "note": "hi", "got_connectors": True}
        assert body["first_row"]["role_id"] == 7
        assert body["rows"] == [body["extras"]]


def test_run_requires_authentication(env) -> None:
    with TestClient(env) as client:
        assert client.post("/api/plugins/run", json={"callable": CALLABLE}).status_code == 401


def test_run_requires_plugin_permission(env) -> None:
    with TestClient(env) as client:
        r = client.post(
            "/api/plugins/run",
            headers=_h(client, "reader"),   # no plugin:* permission
            json={"callable": CALLABLE, "params": {"role_id": "1"}},
        )
        assert r.status_code == 403
        assert "plugin:" in r.json()["detail"]


def test_run_unknown_callable_is_404(env) -> None:
    with TestClient(env) as client:
        r = client.post(
            "/api/plugins/run",
            headers=_h(client, "merger"),
            json={"callable": "plg.merge:j_not_real", "params": {}},
        )
        assert r.status_code == 404
        assert "Unknown plugin callable" in r.json()["detail"]


def test_run_rejects_malformed_callable(env) -> None:
    with TestClient(env) as client:
        r = client.post(
            "/api/plugins/run",
            headers=_h(client, "merger"),
            json={"callable": "no_colon_here"},
        )
        assert r.status_code == 422


def test_run_bad_kwarg_coercion_is_400(env) -> None:
    with TestClient(env) as client:
        r = client.post(
            "/api/plugins/run",
            headers=_h(client, "merger"),
            json={"callable": CALLABLE, "params": {"role_id": "not-an-int"}},
        )
        assert r.status_code == 400
        assert "coerced" in r.json()["detail"]


# ── /api/pages — the pages an application ships ───────────────────────────────────────────────
def test_pages_are_listed_and_read_by_who_may_open_them(env) -> None:
    with TestClient(env) as client:
        assert client.get("/api/pages").status_code == 401 and client.get("/api/pages/plg/browse").status_code == 401
        admin, browser, reader = _h(client, "admin"), _h(client, "browser"), _h(client, "reader")
        # a superuser sees every page; a role, the ones it holds; the files that are not pages are not listed
        assert client.get("/api/pages", headers=admin).json()["pages"] == [
            {"app": "plg", "page": "browse", "route": "/app/plg/browse"}, {"app": "plg", "page": "other", "route": "/app/plg/other"}]
        assert [p["page"] for p in client.get("/api/pages", headers=browser).json()["pages"]] == ["browse"]
        assert client.get("/api/pages", headers=reader).json()["pages"] == []
        r = client.get("/api/pages/plg/browse", headers=browser)
        assert r.status_code == 200 and r.text == "export default () => null\n"
        assert r.headers["content-type"].startswith("text/javascript") and r.headers["cache-control"] == "no-store"


def test_a_page_is_refused_before_it_is_looked_up(env) -> None:
    with TestClient(env) as client:
        browser, admin = _h(client, "browser"), _h(client, "admin")
        # no permission: 403 whether the page exists or not (no name told apart)
        assert client.get("/api/pages/plg/other", headers=browser).status_code == 403
        assert client.get("/api/pages/plg/nothing", headers=browser).status_code == 403
        # with it: 404 for what is not a page — a missing one, a name that is not an identifier, a path
        assert client.get("/api/pages/plg/nothing", headers=admin).status_code == 404
        assert client.get("/api/pages/plg/Bad-Name", headers=admin).status_code == 404
        assert client.get("/api/pages/plg/..%2Fmerge", headers=admin).status_code in (404, 422)
        assert client.get("/api/pages/nope/browse", headers=admin).status_code == 404


def test_the_menu_entry_of_a_page_asks_its_permission() -> None:
    from liberty.web.app_pages import route_permission
    from liberty.web.menus import page_permission

    assert page_permission("/app/nomajde/crossref") == "page:nomajde:crossref" == route_permission("/app/nomajde/crossref")
    assert page_permission("/app/nomajde") is None and page_permission("/app/Bad/x") is None and page_permission("/explorer") is None
    assert page_permission("/nomaflow/runs") == "nomaflow:view"



# ── the licence: nothing of an application the key does not cover ─────────────────────────────
def test_an_application_the_licence_does_not_cover_offers_no_function_and_no_page(env) -> None:
    with TestClient(env) as client:
        admin = _h(client, "admin")
        client.app.state.connectors.unlicensed = frozenset({"plg"})
        r = client.post("/api/plugins/run", headers=admin, json={"callable": CALLABLE, "params": {"role_id": "7"}})
        assert r.status_code == 403 and "licence" in r.json()["detail"]
        assert CALLABLE not in {c["callable"] for c in client.get("/api/plugins/callables", headers=admin).json()["callables"]}
        assert client.get("/api/pages", headers=admin).json()["pages"] == []
        assert client.get("/api/pages/plg/browse", headers=admin).status_code == 403
        client.app.state.connectors.unlicensed = frozenset()
        assert client.post("/api/plugins/run", headers=admin, json={"callable": CALLABLE, "params": {"role_id": "7"}}).status_code == 200
        assert client.get("/api/pages/plg/browse", headers=admin).status_code == 200



# ── files to and from a function ──────────────────────────────────────────────────────────────
def test_files_dropped_reach_the_function_with_their_folders_made_safe(env, tmp_path) -> None:
    into = tmp_path / "kept"
    with TestClient(env) as client:
        files = [("files", ("a.txt", b"hello", "text/plain")), ("files", ("b.pdf", b"%PDF-1.4", "application/pdf")),
                 ("files", ("c.txt", b"x", "text/plain"))]
        data = {"callable": "plg.merge:j_take", "params": json.dumps({"into": str(into)}), "paths": json.dumps(["docs/a.txt", "../../etc/b.pdf", ""])}
        assert client.post("/api/plugins/upload", data=data, files=files).status_code == 401
        assert client.post("/api/plugins/upload", data=data, files=files, headers=_h(client, "reader")).status_code == 403
        r = client.post("/api/plugins/upload", data=data, files=files, headers=_h(client, "merger"))
        assert r.status_code == 200, r.text
        # a folder dropped keeps its folders; a path climbing out is just the file's name
        assert r.json()["extras"]["kept"] == [["a.txt", "docs/a.txt", 5, "text/plain"], ["b.pdf", "b.pdf", 8, "application/pdf"], ["c.txt", "c.txt", 1, "text/plain"]]
        assert (into / "docs" / "a.txt").read_bytes() == b"hello" and (into / "b.pdf").exists()
        # an unknown function is refused before a byte is written
        assert client.post("/api/plugins/upload", data={**data, "callable": "plg.merge:j_nope"}, files=files, headers=_h(client, "merger")).status_code == 404


def test_an_upload_larger_than_the_limit_is_refused(env, tmp_path) -> None:
    with TestClient(env) as client:
        client.app.state.settings.app.upload_max_mb = 1
        files = [("files", ("big.bin", b"x" * (1024 * 1024 + 1), "application/octet-stream"))]
        r = client.post("/api/plugins/upload", data={"callable": "plg.merge:j_take", "params": json.dumps({"into": str(tmp_path / "k")})},
                        files=files, headers=_h(client, "merger"))
        assert r.status_code == 413 and "upload_max_mb" in r.json()["detail"]
        assert not (tmp_path / "k").exists()


def test_a_function_answers_a_file_to_download_or_to_show(env, tmp_path) -> None:
    # not in tmp_path: the test's connectors.toml is there — one of the installation's own folders, never sent
    f = Path(tempfile.mkdtemp(prefix="liberty-test-")) / "out.txt"
    f.write_text("the report")
    with TestClient(env) as client:
        h = _h(client, "merger")
        r = client.post("/api/plugins/file", json={"callable": "plg.merge:j_give", "params": {"path": str(f)}}, headers=h)
        assert r.status_code == 200 and r.text == "the report"
        assert r.headers["content-disposition"].startswith("attachment") and 'filename="report.txt"' in r.headers["content-disposition"]
        assert r.headers["x-content-type-options"] == "nosniff" and r.headers["content-security-policy"] == "sandbox"
        r = client.post("/api/plugins/file", json={"callable": "plg.merge:j_give", "params": {"path": str(f), "gone": "yes"}, "inline": True}, headers=h)
        assert r.headers["content-disposition"].startswith("inline")
        assert not f.exists()                                  # a file made for the answer goes once sent
        assert client.post("/api/plugins/file", json={"callable": "plg.merge:j_give", "params": {"path": str(f)}}, headers=h).status_code == 404
        assert client.post("/api/plugins/file", json={"callable": "plg.merge:j_give", "params": {}}, headers=_h(client, "reader")).status_code == 403


def test_a_function_reads_the_people_never_their_secrets(env) -> None:
    with TestClient(env) as client:
        r = client.post("/api/plugins/run", json={"callable": "plg.merge:j_people", "params": {}}, headers=_h(client, "merger"))
        out = r.json()["extras"]
        assert {u["username"] for u in out["users"]} >= {"admin", "merger", "reader"}
        assert set(out["users"][0]) == {"username", "full_name", "roles", "has_email"}
        assert "plugins" in {x["name"] for x in out["roles"]}


def test_a_caller_never_sends_what_the_server_hands_a_function(env, tmp_path) -> None:
    """``uploads`` is the files the SERVER received: given in ``params`` (``/run``, ``/upload``, ``/file``) it is
    refused — else a caller would name any file of the server as his (nomafile's j_upload copies it into his folder)."""
    secret = tmp_path / "secret.txt"
    secret.write_text("not yours")
    into = tmp_path / "kept"
    forged = {"into": str(into), "uploads": [{"name": "x", "rel": "x", "path": str(secret), "size": 9, "content_type": ""}]}
    with TestClient(env) as client:
        h = _h(client, "merger")
        r = client.post("/api/plugins/run", json={"callable": "plg.merge:j_take", "params": forged}, headers=h)
        assert r.status_code == 400 and "uploads: handed to the function by the server" in r.json()["detail"]
        r = client.post("/api/plugins/run", json={"callable": "plg.merge:j_take", "params": {**forged, "uploads": None, "UPLOADS": forged["uploads"]}}, headers=h)
        assert r.status_code == 400
        files = [("files", ("a.txt", b"hello", "text/plain"))]
        r = client.post("/api/plugins/upload", data={"callable": "plg.merge:j_take", "params": json.dumps(forged)}, files=files, headers=h)
        assert r.status_code == 400
        r = client.post("/api/plugins/run", json={"callable": CALLABLE, "params": {"role_id": "1", "connectors": "mine"}}, headers=h)
        assert r.status_code == 400
        assert not into.exists()


def test_a_file_is_sent_only_when_the_answer_names_one_outside_the_installation(env, tmp_path) -> None:
    """``/file`` sends an absolute path the answer names WITH its file name, links followed, outside the installation's
    own folders (its configuration, the folder it runs in): a relative path (read from the server's folder:
    config/app.toml, liberty.db) and a bare ``{path}`` (a place of the function's own) are not files to send."""
    with TestClient(env) as client:
        h = _h(client, "admin")
        here = Path.cwd() / "pyproject.toml"                                # the folder the server runs in
        for params in ({"path": "pyproject.toml"}, {"path": str(here)}, {"path": str(tmp_path / "connectors.toml")}):
            r = client.post("/api/plugins/file", json={"callable": "plg.merge:j_give", "params": params}, headers=h)
            assert r.status_code == 404, params
        outside = Path(tempfile.mkdtemp(prefix="liberty-test-"))
        link = outside / "link.txt"
        os.symlink(here, link)                                               # a link leading in is followed
        assert client.post("/api/plugins/file", json={"callable": "plg.merge:j_give", "params": {"path": str(link)}}, headers=h).status_code == 404
        real = outside / "real.txt"
        real.write_text("ok")
        assert client.post("/api/plugins/file", json={"callable": "plg.merge:j_folder", "params": {"path": str(real)}}, headers=h).status_code == 404
        r = client.post("/api/plugins/file", json={"callable": "plg.merge:j_give", "params": {"path": str(real)}}, headers=h)
        assert r.status_code == 200 and r.text == "ok"


def test_a_function_pointed_at_another_connector_asks_that_connectors_grant(env) -> None:
    """``connector`` given to a function, other than its own: the caller must be allowed that connector — the
    function's ``plugin:`` permission covers its own connector only. A superuser may; its own connector needs nothing."""
    with TestClient(env) as client:
        run = lambda who, params: client.post("/api/plugins/run", json={"callable": "plg.merge:j_pointed", "params": params}, headers=_h(client, who))  # noqa: E731
        assert run("merger", {}).json()["extras"] == {"connector": "db"}
        assert run("merger", {"connector": "db"}).status_code == 200
        r = run("merger", {"connector": "other"})
        assert r.status_code == 403 and "other" in r.json()["detail"]
        assert run("merger", {"CONNECTOR": "other"}).status_code == 403
        assert run("pointer", {"connector": "other"}).json()["extras"] == {"connector": "other"}
        assert run("admin", {"connector": "other"}).status_code == 200


def test_the_licence_details_are_a_superuser_s(env) -> None:
    """``GET /api/license``: whether the licensed applications run is everyone's (the banner); who holds the licence,
    its e-mail, plan, applications and expiry are a superuser's — a signed-in customer used to read them."""
    from liberty.licensing import LicenseResult

    with TestClient(env) as client:
        client.app.state.license = LicenseResult(mode="full", customer="Acme", email="it@acme.test", plan="pro", apps=["plg"], expires_at=2_000_000_000)
        assert client.get("/api/license", headers=_h(client, "reader")).json() == {"mode": "full", "valid": True}
        full = client.get("/api/license", headers=_h(client, "admin")).json()
        assert (full["customer"], full["email"], full["plan"], full["apps"], full["expires_at"]) == ("Acme", "it@acme.test", "pro", ["plg"], 2_000_000_000)
        client.app.state.license = LicenseResult(mode="restricted", error="License key expired")
        assert client.get("/api/license", headers=_h(client, "reader")).json() == {"mode": "restricted", "valid": False, "error": "License key expired"}
