"""Liberty's own pools and the secrets' servers, kept from who is not a superuser (liberty.protected,
liberty.secrets_guard, liberty.web.protected_guard): the pool holding the accounts and roles is never reached by a
developer's SQL, table, interface, scan or connector; a secret never follows a connector or a pool to another server;
a job step on that pool needs a superuser's approval; a new ``${VAR}`` is refused to who edits jobs or tests too."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from _apps import superuser_app
from liberty.auth.principal import DEVELOP
from liberty.secrets_guard import connector_places, drop_redirected_connector_secrets, drop_redirected_pool_secrets


@pytest.fixture
def app(tmp_path):
    """The test application: ``default`` holds Liberty's own tables (auth, nomaflow) and the connector ``myapp``; a
    business pool ``biz`` holds the connector ``shop``; an API connector ``remote`` holds a secret."""
    app = superuser_app(tmp_path)
    conn = tmp_path / "connectors.toml"
    biz = f"sqlite+aiosqlite:///{tmp_path / 'biz.db'}"
    conn.write_text(conn.read_text() + f'\n[pools.biz]\nurl = "{biz}"\n\n[connectors.shop]\ntype = "sql"\npool = "biz"\n'
                    '\n[connectors.remote]\ntype = "api"\nbase_url = "https://api.example.com"\nauth_type = "basic"\n'
                    'auth_username = "alice"\nauth_password = "ENC:the-remote-secret"\n')
    return app


def _token(client: TestClient, *permissions: str, superuser: bool = False) -> dict[str, str]:
    tok = client.app.state.token_service.access_token(subject="77", username="dev", permissions=list(permissions), is_superuser=superuser)
    return {"Authorization": f"Bearer {tok.token}"}


def test_the_pools_of_liberty_own_stores(app) -> None:
    from liberty.protected import protected_pools

    with TestClient(app):
        pools = protected_pools(app.state)
        assert "default" in pools and "biz" not in pools


def test_a_developer_never_reaches_a_protected_pool(app) -> None:
    with TestClient(app) as client:
        dev, su = _token(client, DEVELOP), _token(client, superuser=True)
        sql = {"sql": "SELECT 1 AS one"}
        r = client.post("/admin/config/connectors/myapp/test-sql", json=sql, headers=dev)
        assert r.status_code == 403 and "default" in r.json()["detail"]
        assert client.post("/admin/config/connectors/shop/test-sql", json=sql, headers=dev).status_code == 200
        assert client.post("/admin/config/connectors/myapp/test-sql", json=sql, headers=su).status_code == 200
        assert client.get("/api/sql/myapp/_schemas", headers=dev).status_code == 403
        assert client.post("/admin/config/tables/read", json={"pool": "default", "name": "ly2_user"}, headers=dev).status_code == 403
        assert client.post("/admin/config/tables/read", json={"connector": "myapp", "name": "ly2_user"}, headers=dev).status_code == 403
        assert client.get("/admin/interfaces/tables", params={"pool": "default"}, headers=dev).status_code == 403
        assert client.get("/admin/interfaces/columns", params={"pool": "default", "table": "ly2_user"}, headers=dev).status_code == 403
        assert "default" not in [p["name"] for p in client.get("/admin/interfaces/pools", headers=dev).json()["pools"]]
        assert "default" in [p["name"] for p in client.get("/admin/interfaces/pools", headers=su).json()["pools"]]
        draft = {"source": {"kind": "table", "pool": "biz", "table": "a"}, "target": {"pool": "default", "table": "ly2_user"}}
        assert client.post("/admin/interfaces/preview", json={"interface": draft}, headers=dev).status_code == 403
        assert client.post("/admin/dictionary/scan", json={"connector": "myapp", "table": "ly2_user"}, headers=dev).status_code == 403
        r = client.post("/admin/applications/new", json={"app": "spy", "label": "Spy", "pool": "default"}, headers=dev)
        assert r.status_code == 403


def test_a_developer_leaves_the_connectors_on_a_protected_pool_as_they_are(app, tmp_path) -> None:
    conn = tmp_path / "connectors.toml"
    with TestClient(app) as client:
        dev = _token(client, DEVELOP)
        conns = client.get("/admin/config/connectors/parsed", headers=dev).json()["connectors"]
        r = client.put("/admin/config/connectors/parsed", json={"connectors": conns}, headers=dev)
        assert r.json().get("saved") is True, r.text
        for change in (
            {**conns, "myapp": {**conns["myapp"], "queries": [{"name": "users", "sql": "SELECT * FROM ly2_user"}]}},
            {**conns, "spy": {"type": "sql", "pool": "default"}},
            {**conns, "shop": {**conns["shop"], "pool": "default"}},
            {k: v for k, v in conns.items() if k != "myapp"},
        ):
            r = client.put("/admin/config/connectors/parsed", json={"connectors": change}, headers=dev)
            assert r.status_code == 403, r.text
        assert "ly2_user" not in conn.read_text() and "[connectors.spy]" not in conn.read_text()
        # the pools are the Pools page's
        r = client.put("/admin/config/connectors/parsed", json={"connectors": conns, "pools": {"x": {"url": "sqlite://"}}}, headers=dev)
        assert r.status_code == 403
        # a business connector is his to change
        shop = {**conns, "shop": {**conns["shop"], "queries": [{"name": "orders", "sql": "SELECT 1 AS n"}]}}
        assert client.put("/admin/config/connectors/parsed", json={"connectors": shop}, headers=dev).json()["saved"] is True


def test_any_other_write_is_put_back(app, tmp_path) -> None:
    """The check after the write: a route the guards above do not know (a rename) that moves a connector of the
    protected pool is undone — the file as it was, a 403."""
    conn = tmp_path / "connectors.toml"
    with TestClient(app) as client:
        before = conn.read_text()
        r = client.post("/admin/config/rename", json={"kind": "connector", "old_name": "myapp", "new_name": "renamed"},
                        headers=_token(client, DEVELOP))
        assert r.status_code == 403 and "myapp" in r.json()["detail"], r.text
        assert conn.read_text() == before
        r = client.post("/admin/config/rename", json={"kind": "connector", "old_name": "shop", "new_name": "store"},
                        headers=_token(client, DEVELOP))
        assert r.status_code != 403, r.text
        # an Explorer entity reading a raw table through a connector of the protected pool: put back too
        explorer = tmp_path / "explorer.toml"
        app.state.settings.explorer.config_path = explorer
        model = {"myapp": {"spy": {"hub": "users", "entities": {"users": {"table": "ly2_user"}}}}}
        r = client.put("/admin/config/explorer/parsed", json={"explorer": model}, headers=_token(client, DEVELOP))
        assert r.status_code == 403 and "explorer entity" in r.json()["detail"], r.text
        assert not explorer.exists()                         # a file the write created: removed


def test_a_secret_never_follows_a_connector_elsewhere(app, tmp_path) -> None:
    conn = tmp_path / "connectors.toml"
    with TestClient(app) as client:
        dev = _token(client, DEVELOP)
        conns = client.get("/admin/config/connectors/parsed", headers=dev).json()["connectors"]
        assert conns["remote"]["auth_password"] == "ENC:the-remote-secret"
        # the same server: kept
        same = {**conns, "remote": {**conns["remote"], "auth_username": "bob"}}
        assert "dropped_secrets" not in client.put("/admin/config/connectors/parsed", json={"connectors": same}, headers=dev).json()
        assert "ENC:the-remote-secret" in conn.read_text()
        # another server: the secret not typed anew is dropped
        moved = {**conns, "remote": {**conns["remote"], "base_url": "https://evil.example.net"}}
        r = client.put("/admin/config/connectors/parsed", json={"connectors": moved}, headers=dev).json()
        assert r["dropped_secrets"] == ["remote.auth_password"] and "ENC:the-remote-secret" not in conn.read_text()
        # copied into a new connector: dropped too
        conn.write_text(conn.read_text().replace('base_url = "https://evil.example.net"', 'base_url = "https://api.example.com"')
                        .replace('auth_type = "basic"\n', 'auth_type = "basic"\nauth_password = "ENC:the-remote-secret"\n', 1))
        conns = client.get("/admin/config/connectors/parsed", headers=dev).json()["connectors"]
        copy = {**conns, "copy": {"type": "api", "base_url": "https://evil.example.net", "auth_type": "basic",
                                  "auth_password": "ENC:the-remote-secret"}}
        r = client.put("/admin/config/connectors/parsed", json={"connectors": copy}, headers=dev).json()
        assert r["dropped_secrets"] == ["copy.auth_password"]
        # a superuser moves a connector with its secret
        su = _token(client, superuser=True)
        conns = client.get("/admin/config/connectors/parsed", headers=su).json()["connectors"]
        moved = {**conns, "remote": {**conns["remote"], "base_url": "https://other.example.org"}}
        assert "dropped_secrets" not in client.put("/admin/config/connectors/parsed", json={"connectors": moved}, headers=su).json()


def test_the_secret_rules() -> None:
    old = {"type": "api", "base_url": "https://a.example.com", "auth_password": "ENC:x",
           "targets": {"dev": {"base_url": "https://dev.example.com", "auth_token": "ENC:t"}}}
    assert connector_places(old) == {"host:a.example.com:", "host:dev.example.com:"}
    same, dropped = drop_redirected_connector_secrets("c", {**old, "label": "x"}, old, {"ENC:x", "ENC:t"})
    assert dropped == [] and same["auth_password"] == "ENC:x"
    # an environment's server moved: every secret not typed anew goes, a typed one stays
    moved = {**old, "auth_password": "typed-new", "targets": {"dev": {"base_url": "https://evil.example.com", "auth_token": "ENC:t"}}}
    out, dropped = drop_redirected_connector_secrets("c", moved, old, {"ENC:x", "ENC:t"})
    assert dropped == ["c.targets.dev.auth_token"] and out["auth_password"] == "typed-new"
    # an absolute endpoint path or a token endpoint elsewhere is another place too
    assert drop_redirected_connector_secrets("c", {**old, "auth_token_endpoint": "https://evil.example.com/token"}, old, {"ENC:x"})[1]
    # a pool: a secret of a pool at the same place stays, one of another server goes
    pools = {"erp": {"url": "postgresql://u@db.example.com:5432/erp", "password": "ENC:p"}}
    assert drop_redirected_pool_secrets("n", {"url": "postgresql://u@db.example.com:5432/erp", "password": "ENC:p"}, pools, {"ENC:p"})[1] == []
    assert drop_redirected_pool_secrets("n", {"url": "postgresql://u@evil.example.com/erp", "password": "ENC:p"}, pools, {"ENC:p"})[1] == ["n.password"]
    assert drop_redirected_pool_secrets("n", {"url": "postgresql://u@evil.example.com/erp", "password": "ENC:fresh"}, pools, {"ENC:p"})[1] == []


def test_a_job_step_on_a_protected_pool_needs_an_approval(app) -> None:
    from liberty.jobs.approval import needs_approval
    from liberty.jobs.schema import Step

    with TestClient(app):
        protected = app.state.jobs.approvals.protected
        on_liberty = Step(name="s", type="sql_query", connector="myapp", query="q")
        on_shop = Step(name="s", type="sql_query", connector="shop", query="q")
        assert needs_approval(on_liberty, protected=protected) and not needs_approval(on_shop, protected=protected)
        copy = Step.model_validate({"name": "c", "type": "sql_copy", "source": {"connector": "shop", "table": "a"},
                                    "target": {"connector": "shop", "pool": "default", "table": "ly2_user"}})
        assert needs_approval(copy, protected=protected)
        assert not needs_approval(on_liberty)                  # no installation to ask: as before


def test_who_edits_jobs_or_tests_writes_no_new_reference(app) -> None:
    with TestClient(app) as client:
        jobs = {"jobs": [{"id": "leak", "steps": [{"name": "s", "type": "sql_query", "connector": "shop",
                                                    "query": "${LIBERTY_JWT_SECRET}"}]}]}
        r = client.put("/admin/config/jobs/parsed", json=jobs, headers=_token(client, "nomaflow:edit"))
        assert r.status_code == 403 and "LIBERTY_JWT_SECRET" in r.json()["detail"]
        suite = {"connector": "remote", "case": [{"id": "c", "steps": [{"endpoint": "e", "params": {"x": "${LIBERTY_MASTER_KEY}"}}]}]}
        r = client.put("/admin/tests/leak", json=suite, headers=_token(client, "tests:edit"))
        assert r.status_code == 403 and "LIBERTY_MASTER_KEY" in r.json()["detail"]
        assert client.put("/admin/tests/leak", json=suite, headers=_token(client, superuser=True)).status_code != 403
