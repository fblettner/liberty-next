"""The developer (``liberty:develop``): the Liberty Next workspace without its administration. Every route that was a
superuser's is classified here — :data:`DEVELOPER_ROUTES` a developer's (or a superuser's), :data:`SUPERUSER_ROUTES` a
superuser's only — and a new one has to be added to one of them (:func:`test_every_guarded_route_is_classified`)."""
from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from _apps import superuser_app
from liberty.auth.dependencies import new_env_references, require_developer, require_superuser
from liberty.auth.principal import DEVELOP, Principal
from liberty.devref import _flat_routes

#: What configures the installation or reaches the server — a superuser's only (why, per group).
SUPERUSER_ROUTES = {
    # Administer: App settings (app.toml — its secrets, the AI keys, SMTP, the licence), the reports' branding (app.toml)
    ("GET", "/admin/config/app/parsed"), ("PUT", "/admin/config/app/parsed"),
    ("GET", "/admin/config/reports/branding"), ("PUT", "/admin/config/reports/branding"),
    # Administer: the pools (where the databases are, their accounts and passwords) and the environments (they write pools)
    ("PUT", "/admin/config/pools"),
    ("PUT", "/admin/environments/{app}"), ("DELETE", "/admin/environments/{app}/{name}"),
    # Administer: the theme
    ("GET", "/admin/config/theme/parsed"), ("PUT", "/admin/config/theme/parsed"),
    # Administer: Access — users, passwords, roles, what a menu grant gives, the predefined roles, the users' accounts
    ("POST", "/admin/access/users"), ("PATCH", "/admin/access/users/{username}"), ("POST", "/admin/access/users/{username}/password"),
    ("POST", "/admin/access/users/{username}/duplicate"), ("DELETE", "/admin/access/users/{username}"),
    ("GET", "/admin/access/menu-rules"), ("GET", "/admin/access/user-accounts"), ("GET", "/admin/access/role-templates"),
    ("PUT", "/admin/access/roles/{name}"), ("DELETE", "/admin/access/roles/{name}"),
    # a package APPLIED (imported) — the build is a developer's; a change package applied and its post-apply steps (app.toml)
    ("POST", "/admin/import-package"), ("POST", "/admin/changesets/apply"), ("PUT", "/admin/changesets/config/post-apply"),
    # promotion to another instance (its address, its account)
    ("GET", "/admin/promotion/targets"), ("PUT", "/admin/promotion/targets"), ("POST", "/admin/promotion/targets/{name}/test"),
    ("POST", "/admin/promotion/push"), ("GET", "/admin/promotion/history"), ("GET", "/admin/promotion/history/{hid}"),
    # Databases: a backup taken (the whole database downloaded), a database dropped — the list and the figures are read
    ("GET", "/admin/databases/{pool}/backup"), ("POST", "/admin/databases/{pool}/drop"),
    # nomaflow: the approval of the steps that reach the server, the missed-schedule check and the retention sweep run by hand
    ("GET", "/admin/jobs/approvals"), ("POST", "/admin/jobs/{job_id}/approve"),
    ("POST", "/admin/jobs/missed/check"), ("POST", "/admin/jobs/retention/sweep"),
    # Monitoring: the log exported / downloaded, a level changed, a retention purge — and the AI usage (an audit record)
    ("GET", "/admin/logs/export"), ("GET", "/admin/logs/download"), ("POST", "/admin/logs/levels"),
    ("POST", "/admin/retention/{store}/run"), ("GET", "/admin/ai-usage"),
    # an application imported from a package: its code runs on the server (the import job is a superuser's too)
    ("POST", "/admin/applications/packages"),
    ("POST", "/admin/applications/library/{file}/check"), ("DELETE", "/admin/applications/library/{file}"),
    ("GET", "/admin/applications/sources"), ("POST", "/admin/applications/sources/{source}/get"),
    ("GET", "/admin/applications/{app}/history"), ("GET", "/admin/applications/{app}/database"),
}

#: What builds the applications — a developer's (or a superuser's).
DEVELOPER_ROUTES = {
    ("POST", "/admin/reload"),
    ("GET", "/admin/config/raw"),
    ("GET", "/admin/config/versions"),
    ("GET", "/admin/config/versions/{version_id}/content"),
    ("GET", "/admin/config/versions/{version_id}/download"),
    ("POST", "/admin/config/versions/{version_id}/restore"),
    ("DELETE", "/admin/config/versions/{version_id}"),
    ("DELETE", "/admin/config/versions"),
    ("GET", "/admin/config/screen-versions"),
    ("GET", "/admin/config/screen-versions/{version_id}/download"),
    ("GET", "/admin/config/screen-versions/{version_id}/contents"),
    ("POST", "/admin/config/screen-versions/{version_id}/restore"),
    ("DELETE", "/admin/config/screen-versions/{version_id}"),
    ("DELETE", "/admin/config/screen-versions"),
    ("GET", "/admin/upgrades"),
    ("GET", "/admin/upgrades/{upgrade_id}/report"),
    ("GET", "/admin/release-notes"),
    ("POST", "/admin/config/connectors/{connector}/test-sql"),
    ("GET", "/admin/config/schema"),
    ("GET", "/admin/config/pools"),
    ("POST", "/admin/config/pools/test"),
    ("POST", "/admin/config/pools/create-database"),
    ("POST", "/admin/config/pools/{pool}/create-database"),
    ("GET", "/admin/config/integrity"),
    ("GET", "/admin/config/connectors/parsed"),
    ("PUT", "/admin/config/connectors/parsed"),
    ("GET", "/admin/config/dictionary/parsed"),
    ("PUT", "/admin/config/dictionary/parsed"),
    ("GET", "/admin/config/menus/parsed"),
    ("PUT", "/admin/config/menus/parsed"),
    ("GET", "/admin/config/screens/parsed"),
    ("PUT", "/admin/config/screens/parsed"),
    ("POST", "/admin/assistant/scaffold"),
    ("GET", "/admin/assistant/presets"),
    ("GET", "/admin/assistant/modules"),
    ("POST", "/admin/assistant/modules/{module_id}/preview"),
    ("POST", "/admin/assistant/modules/{module_id}/apply"),
    ("GET", "/admin/config/charts/parsed"),
    ("PUT", "/admin/config/charts/parsed"),
    ("POST", "/admin/explorer/from-preset"),
    ("POST", "/admin/explorer/describe-entity"),
    ("GET", "/admin/config/explorer/parsed"),
    ("GET", "/admin/config/ai/parsed"),
    ("PUT", "/admin/config/ai/parsed"),
    ("PUT", "/admin/config/explorer/parsed"),
    ("GET", "/admin/config/actions/parsed"),
    ("PUT", "/admin/config/actions/parsed"),
    ("GET", "/admin/config/notifications/parsed"),
    ("PUT", "/admin/config/notifications/parsed"),
    ("GET", "/admin/config/dashboards/parsed"),
    ("PUT", "/admin/config/dashboards/parsed"),
    ("GET", "/admin/config/reports/parsed"),
    ("PUT", "/admin/config/reports/parsed"),
    ("POST", "/admin/config/reports/preview"),
    ("POST", "/admin/config/reports/columns"),
    ("POST", "/admin/find-dependencies"),
    ("POST", "/admin/build-package"),
    ("POST", "/admin/export-job"),
    ("POST", "/admin/find-usages"),
    ("POST", "/admin/config/apply-proposal"),
    ("POST", "/admin/clone-with-deps"),
    ("POST", "/admin/delete-with-deps/preview"),
    ("POST", "/admin/delete-with-deps"),
    ("POST", "/admin/config/api/test"),
    ("POST", "/admin/config/api/generate"),
    ("POST", "/admin/config/api/export"),
    ("POST", "/admin/config/api/date-format"),
    ("GET", "/admin/studio/services"),
    ("GET", "/admin/studio/overview"),
    ("GET", "/admin/studio/map"),
    ("POST", "/admin/studio/run"),
    ("POST", "/admin/studio/expose"),
    ("POST", "/admin/config/rename"),
    ("POST", "/admin/config/move"),
    ("POST", "/admin/menus/publish"),
    ("POST", "/admin/config/delete-app"),
    ("POST", "/admin/config/clone-app"),
    ("GET", "/admin/applications"),
    ("GET", "/admin/applications/{app}/catalog"),
    ("GET", "/admin/applications/{app}/catalog/pictures/{file}"),
    ("GET", "/admin/applications/{app}/export"),
    ("GET", "/admin/applications/{app}/workspace"), ("GET", "/admin/application-workspace"),
    ("POST", "/admin/applications/new"),
    ("GET", "/admin/databases"),
    ("GET", "/admin/environments/{app}"),
    ("GET", "/admin/environments"),
    ("POST", "/admin/config/tables/plan"),
    ("POST", "/admin/config/tables/apply"),
    ("POST", "/admin/config/tables/read"),
    ("POST", "/admin/config/tables/load"),
    ("GET", "/admin/config/tables/owned"),
    ("GET", "/admin/config/interfaces/parsed"),
    ("PUT", "/admin/config/interfaces/parsed"),
    ("GET", "/admin/interfaces/usages"),
    ("POST", "/admin/interfaces/preview"),
    ("POST", "/admin/interfaces/source-columns"),
    ("POST", "/admin/interfaces/run"),
    ("GET", "/admin/interfaces/marks"),
    ("GET", "/admin/interfaces/environments"),
    ("GET", "/admin/interfaces/pools"),
    ("GET", "/admin/interfaces/tables"),
    ("GET", "/admin/interfaces/columns"),
    ("GET", "/admin/access/users"),
    ("GET", "/admin/access/roles"),
    ("GET", "/admin/access/check"),
    ("POST", "/admin/dictionary/scan"),
    ("POST", "/admin/explorer/{app}/{model}/dictionary"),
    ("GET", "/admin/changesets"),
    ("POST", "/admin/changesets"),
    ("PATCH", "/admin/changesets/{package_id}"),
    ("GET", "/admin/changesets/applied"),
    ("GET", "/admin/changesets/config/post-apply"),
    ("GET", "/admin/changesets/{package_id}"),
    ("DELETE", "/admin/changesets/{package_id}"),
    ("POST", "/admin/changesets/{package_id}/submit"),
    ("POST", "/admin/changesets/{package_id}/approve"),
    ("POST", "/admin/changesets/{package_id}/reject"),
    ("POST", "/admin/changesets/{package_id}/entries/{entry_id}/exclude"),
    ("POST", "/admin/changesets/{package_id}/entries/{entry_id}/include"),
    ("POST", "/admin/changesets/{package_id}/entries/move-in"),
    ("POST", "/admin/changesets/{package_id}/entries/delete"),
    ("GET", "/admin/changesets/{package_id}/export"),
    ("POST", "/admin/notify/test"),
    ("GET", "/admin/logs"),
    ("GET", "/admin/logs/levels"),
    ("GET", "/admin/retention"),
    ("GET", "/admin/dev/config"),
    ("GET", "/admin/dev/api"),
    ("GET", "/admin/dev/data"),
    ("GET", "/admin/dev/cli"),
    ("GET", "/admin/dev/impact"),
    ("GET", "/admin/dev/impact/entity"),
    ("GET", "/admin/dev/reports"),
    ("GET", "/admin/dev/report-copies"),
    ("GET", "/admin/dev/report-copies/{name}"),
    ("DELETE", "/admin/dev/report-copies/{name}"),
    ("GET", "/admin/dev/reports/{kind}"),
}


def _guarded(app, dependency) -> set[tuple[str, str]]:
    def holds(dep) -> bool:
        return dep.call is dependency or any(holds(d) for d in dep.dependencies)
    return {(m, prefix + r.path) for prefix, r in _flat_routes(app.routes) if holds(r.dependant) for m in r.methods}


def _filled(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "zz", path)


def _call(client: TestClient, method: str, path: str, headers: dict[str, str]):
    body = None if method in ("GET", "DELETE") else {}
    return client.request(method, _filled(path), json=body, headers=headers)


def _token(client: TestClient, *permissions: str, superuser: bool = False) -> dict[str, str]:
    tok = client.app.state.token_service.access_token(subject="77", username="dev", permissions=list(permissions), is_superuser=superuser)
    return {"Authorization": f"Bearer {tok.token}"}


@pytest.fixture
def app(tmp_path):
    return superuser_app(tmp_path)


def test_every_guarded_route_is_classified(app) -> None:
    assert _guarded(app, require_superuser) == SUPERUSER_ROUTES
    assert _guarded(app, require_developer) == DEVELOPER_ROUTES


@pytest.mark.parametrize("method,path", sorted(SUPERUSER_ROUTES))
def test_a_developer_is_refused_every_superuser_route(app, method: str, path: str) -> None:
    with TestClient(app) as client:
        r = _call(client, method, path, _token(client, DEVELOP, "nomaflow:edit", "tests:edit", "ai:chat"))
        assert r.status_code == 403 and r.json()["detail"] == "Superuser required", (method, path, r.status_code, r.text[:200])


def test_a_developer_passes_every_developer_route_and_nobody_else_does(app) -> None:
    with TestClient(app) as client:
        dev, plain, star = _token(client, DEVELOP), _token(client, "sql:*"), _token(client, "*")
        refused = "Developer or superuser required"
        let_in, kept_out = [], []
        for method, path in sorted(DEVELOPER_ROUTES):
            r = _call(client, method, path, dev)
            if r.status_code == 403 and r.json().get("detail") == refused:
                let_in.append((method, path))
            for who in (plain, star):               # a role's ``*`` does not make a developer: given by name only
                r = _call(client, method, path, who)
                if not (r.status_code == 403 and r.json().get("detail") == refused):
                    kept_out.append((method, path, r.status_code))
        assert not let_in, let_in
        assert not kept_out, kept_out


def test_who_is_a_developer() -> None:
    assert Principal(id="1", username="a", permissions=(DEVELOP,)).is_developer
    assert Principal(id="1", username="a", is_superuser=True).is_developer
    assert not Principal(id="1", username="a", permissions=("*",)).is_developer
    assert not Principal(id="1", username="a", permissions=("liberty:*",)).is_developer
    assert not Principal(id="1", username="a", permissions=(DEVELOP, "!liberty:develop")).is_developer


def test_a_new_reference_to_the_environment_is_refused() -> None:
    on_disk = {("auth_password", "${AIS_PW}"), ("url", "postgresql://u:${PG_PW}@h/db")}
    assert new_env_references({"connectors": {"x": {"auth_password": "${AIS_PW}"}}}, on_disk) == []
    assert new_env_references({"pool": {"url": "postgresql://u:${PG_PW}@h/db"}}, on_disk) == []
    assert new_env_references({"queries": [{"name": "q", "sql": "SELECT '${LIBERTY_JWT_SECRET}'"}]}, on_disk) == ["${LIBERTY_JWT_SECRET}"]
    # the same reference under another key: refused (a pool's password read back through a query)
    assert new_env_references({"sql": "${AIS_PW}"}, on_disk) == ["${AIS_PW}"]
    assert new_env_references({"label": "${X:-y} and ${Z}"}, set()) == ["${X:-y}", "${Z}"]


def test_a_developer_saves_connectors_but_never_reads_the_environment(app, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AIS_PW", "the-ais-password")
    monkeypatch.setenv("LIBERTY_SOME_SECRET", "s3cret")
    conn = tmp_path / "connectors.toml"
    biz = f"sqlite+aiosqlite:///{tmp_path / 'biz.db'}"
    conn.write_text(conn.read_text() + f'\n[pools.biz]\nurl = "{biz}"\n' + '\n[connectors.remote]\ntype = "api"\nbase_url = "https://api.example.com"\n'
                    'auth_type = "basic"\nauth_username = "alice"\nauth_password = "${AIS_PW}"\n')
    with TestClient(app) as client:
        dev = _token(client, DEVELOP)
        conns = client.get("/admin/config/connectors/parsed", headers=dev).json()["connectors"]
        assert conns["remote"]["auth_password"] == "${AIS_PW}"          # the reference, not the server's value
        superuser = _token(client, superuser=True)
        assert client.get("/admin/config/connectors/parsed", headers=superuser).json()["connectors"]["remote"]["auth_password"] == "the-ais-password"
        # sent back as shown: saved, the reference kept
        assert client.put("/admin/config/connectors/parsed", json={"connectors": conns}, headers=dev).json()["saved"] is True
        assert 'auth_password = "${AIS_PW}"' in conn.read_text()
        # a new reference — the server's environment read back through a query: refused, unless a superuser writes it
        leak = {**conns, "leaky": {"type": "sql", "pool": "biz", "queries": [{"name": "leak", "sql": "SELECT '${LIBERTY_SOME_SECRET}' AS x"}]}}
        r = client.put("/admin/config/connectors/parsed", json={"connectors": leak}, headers=dev)
        assert r.status_code == 403 and "LIBERTY_SOME_SECRET" in r.json()["detail"]
        assert "LIBERTY_SOME_SECRET" not in conn.read_text()
        # written \u0024{…} in the JSON, or sent with no content type (FastAPI reads it as JSON): refused the same
        import json
        escaped = json.dumps({"connectors": leak}).replace("${", "\\u0024{")
        assert "${" not in escaped
        for headers in ({**dev, "Content-Type": "application/json"}, dev):
            r = client.put("/admin/config/connectors/parsed", content=escaped.encode(), headers=headers)
            assert r.status_code == 403 and "LIBERTY_SOME_SECRET" in r.json()["detail"], r.text
        assert client.put("/admin/config/connectors/parsed", json={"connectors": leak}, headers=superuser).json()["saved"] is True


def test_a_developer_sees_the_pools_without_their_secrets(app, tmp_path) -> None:
    conn = tmp_path / "connectors.toml"
    conn.write_text(conn.read_text().replace("[connectors.myapp]", '[pools.erp]\nurl = "postgresql://erp:pw-in-url@db.example.com/erp"\n'
                                             'password = "ENC:not-really"\n\n[connectors.myapp]'))
    with TestClient(app) as client:
        dev = client.get("/admin/config/pools", headers=_token(client, DEVELOP)).json()["pools"]["erp"]
        assert dev["url"] == "postgresql://erp:***@db.example.com/erp" and "password" not in dev
        su = client.get("/admin/config/pools", headers=_token(client, superuser=True)).json()["pools"]["erp"]
        assert su["url"].endswith("pw-in-url@db.example.com/erp") and su["password"] == "ENC:not-really"


def test_a_developer_reads_the_files_he_works_on_not_the_administrations(app, tmp_path) -> None:
    (tmp_path / "app.toml").write_text('[app]\nname = "x"\n')
    with TestClient(app) as client:
        dev, su = _token(client, DEVELOP), _token(client, superuser=True)
        assert client.get("/admin/config/raw", params={"file": "connectors.toml"}, headers=dev).status_code == 200
        assert client.get("/admin/config/raw", params={"file": "app.toml"}, headers=dev).status_code == 403
        assert client.get("/admin/config/raw", params={"file": "app.toml"}, headers=su).status_code == 200
        assert client.delete("/admin/config/versions", params={"file": "app.toml"}, headers=dev).status_code == 403


def test_a_developer_follows_the_jobs_and_writes_the_tests(app) -> None:
    with TestClient(app) as client:
        dev, plain = _token(client, DEVELOP), _token(client, "sql:*")
        assert client.get("/admin/jobs", headers=dev).status_code == 200
        assert client.get("/admin/jobs", headers=plain).status_code == 403
        assert client.get("/admin/tests", headers=dev).status_code == 200
        assert client.get("/admin/tests", headers=plain).status_code == 403
        # editing a job stays nomaflow:edit
        assert client.get("/admin/config/jobs/parsed", headers=dev).status_code == 403
        # the schema introspection a developer's wizards read — never on Liberty's own pool (myapp is on it here)
        assert client.get("/api/sql/myapp/_schemas", headers=plain).status_code == 403
        r = client.get("/api/sql/myapp/_schemas", headers=dev)
        assert r.status_code == 403 and "Liberty's own tables" in r.json()["detail"]
        assert client.get("/api/sql/myapp/_schemas", headers=_token(client, superuser=True)).status_code != 403


def test_the_scaffold_tools_are_a_developers() -> None:
    from liberty.ai.tools import ToolRegistry, tool

    reg = ToolRegistry().add(tool(lambda: "hi", name="hello"), tool(lambda: "x", name="scaffold_x", developer_only=True),
                             tool(lambda: "y", name="ops_y", superuser_only=True))
    names = lambda who: [t["name"] for t in reg.definitions(who)]  # noqa: E731
    assert names(Principal(id="1", username="a", permissions=("ai:chat",))) == ["hello"]
    assert names(Principal(id="1", username="a", permissions=("*",))) == ["hello"]
    assert names(Principal(id="1", username="a", permissions=("ai:chat", DEVELOP))) == ["hello", "scaffold_x"]
    assert names(Principal(id="1", username="a", is_superuser=True)) == ["hello", "scaffold_x", "ops_y"]
