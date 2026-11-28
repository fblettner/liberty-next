"""``/api/cutover/{app}`` — the routes over :mod:`liberty.cutover`, through the real application.

* who reads holds ``cutover:<app>``, who changes ``cutover:<app>:change`` (which reads too); nobody else;
* the environment is the database picked (``X-Liberty-Pool``): each keeps its own plans;
* a run task done tells the owner of the task it frees, when a Liberty user, through the notifications dispatcher;
* a menu entry of type page targeting ``/cutover/<app>`` gives the read permission with a read grant and the change
  permission with a change grant.
"""

from __future__ import annotations

import asyncio
import textwrap
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from liberty.auth.db import AuthDatabase
from liberty.auth.service import AuthService
from liberty.config import AISettings, AppSettings, AuthSettings, ChartSettings, ConnectorSettings, DashboardSettings, JobsSettings, MenuSettings, ScreenSettings, Settings
from liberty.connectors.config import PoolConfig
from liberty.connectors.db import PoolRegistry
from liberty.main import create_app

JWT_SECRET = "web-cutover-test-secret"
TEMPLATE = """
id = "tiny"
label = "Tiny"
[[phases]]
label = "Freeze"
when = "window"
[[phases.sections]]
label = "F"
tasks = [["CNC", 30, "manual", "stop", "arrêt"], ["DBA", 60, "manual", "backup", "sauvegarde"]]
"""


def _seed(db_url: str) -> None:
    async def go() -> None:
        pools = PoolRegistry({"default": PoolConfig(url=db_url)})
        auth = AuthDatabase(pools, "default")
        await auth.create_schema()
        async with auth.session() as s:
            svc = AuthService(s)
            await svc.get_or_create_role("read", permissions=["cutover:erp"])
            await svc.get_or_create_role("change", permissions=["cutover:erp:change"])
            await svc.create_user("reader", password="readerpw", roles=["read"])
            await svc.create_user("changer", password="changerpw", roles=["change"])
            await svc.create_user("nobody", password="nobodypw")
        await pools.dispose()
    asyncio.run(go())


@pytest.fixture
def app(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    folder = tmp_path / "plugins" / "erp" / "cutover"
    folder.mkdir(parents=True)
    (folder / "tiny.toml").write_text(textwrap.dedent(TEMPLATE))
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(tmp_path / "config"))
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    conn = tmp_path / "connectors.toml"
    conn.write_text(f'[pools.default]\nurl = "{db_url}"\n')
    jobs = tmp_path / "jobs.toml"
    jobs.write_text("")
    _seed(db_url)
    return create_app(Settings(
        app=AppSettings(static_dir=""), connectors=ConnectorSettings(config_path=Path(conn)),
        menus=MenuSettings(config_path=tmp_path / "menus.toml"), screens=ScreenSettings(config_path=tmp_path / "screens.toml"),
        charts=ChartSettings(config_path=tmp_path / "charts.toml"), dashboards=DashboardSettings(config_path=tmp_path / "dashboards.toml"),
        auth=AuthSettings(backend="db", jwt_secret=JWT_SECRET, pool="default"), ai=AISettings(enabled=False),
        jobs=JobsSettings(config_path=Path(jobs), pool="default"),
    ))


def _h(client: TestClient, username: str, pool: str | None = None) -> dict[str, str]:
    r = client.post("/auth/login", json={"username": username, "password": f"{username}pw"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    if pool:
        h["X-Liberty-Pool"] = pool
    return h


def test_who_reads_who_changes(app) -> None:
    with TestClient(app) as client:
        changer, reader, nobody = _h(client, "changer"), _h(client, "reader"), _h(client, "nobody")
        assert client.get("/api/cutover/erp/templates", headers=reader).json()["templates"][0]["id"] == "tiny"
        assert client.get("/api/cutover/erp/plans", headers=nobody).status_code == 403
        assert client.post("/api/cutover/erp/plans", headers=reader, json={"name": "x"}).status_code == 403
        made = client.post("/api/cutover/erp/plans", headers=changer, json={"name": "Go-live", "template": "tiny"})
        assert made.status_code == 200, made.text
        pid = made.json()["id"]
        assert [p["name"] for p in client.get("/api/cutover/erp/plans", headers=reader).json()["plans"]] == ["Go-live"]
        assert client.get("/api/cutover/erp/plans", headers=changer).status_code == 200        # who changes reads too
        assert client.get(f"/api/cutover/erp/plans/{pid}", headers=reader).json()["progress"]["total"] == 2
        assert client.get("/api/cutover/erp/plans", headers=_h(client, "reader", "other_db")).json()["plans"] == []   # another environment
        assert client.get(f"/api/cutover/erp/plans/{pid}", headers=_h(client, "reader", "other_db")).status_code == 404
        assert client.post("/api/cutover/erp/plans", headers=changer, json={"name": " "}).status_code == 422
        assert client.get("/api/cutover/crm/plans", headers=changer).status_code == 403          # another application


def test_a_freed_task_tells_its_owner(app) -> None:
    sent: list = []

    async def dispatch(message, *, channels, recipients):
        sent.append((message.subject, message.link, recipients))

    with TestClient(app) as client:
        app.state.notify = SimpleNamespace(dispatch=dispatch)
        h = _h(client, "changer")
        pid = client.post("/api/cutover/erp/plans", headers=h, json={"name": "Go-live", "template": "tiny"}).json()["id"]
        plan = client.get(f"/api/cutover/erp/plans/{pid}", headers=h).json()
        second = next(t for t in plan["tasks"] if t["code"] == "1.1.02")
        assert client.post(f"/api/cutover/erp/plans/{pid}/tasks", headers=h, json={**second, "owner": "reader"}).status_code == 200
        run_id = client.post(f"/api/cutover/erp/plans/{pid}/runs", headers=h, json={"kind": "rehearsal", "target": "PY"}).json()["id"]
        live = client.get(f"/api/cutover/erp/runs/{run_id}", headers=h).json()
        first = next(t for t in live["tasks"] if t["code"] == "1.1.01")
        r = client.post(f"/api/cutover/erp/runs/{run_id}/tasks/{first['id']}/status", headers=h, json={"status": "done"})
        assert r.json()["freed"] == ["1.1.02"] and r.json()["notified"] == ["reader (1.1.02)"]
        assert sent[0][2] == ["user:reader"] and sent[0][1] == f"/cutover/erp?run={run_id}"
        log = client.get(f"/api/cutover/erp/runs/{run_id}", headers=h).json()["events"]
        assert log[0]["event"] == "notified" and log[0]["detail"] == "reader (1.1.02)"
        assert client.get("/api/cutover/erp/people", headers=h).json()["people"][0]["username"] == "changer"
        assert client.post(f"/api/cutover/erp/runs/{run_id}/notes", headers=h, json={"text": "late"}).status_code == 200
        assert client.post(f"/api/cutover/erp/runs/{run_id}/end", headers=h, json={"state": "done"}).status_code == 200
        cmp_ = client.get(f"/api/cutover/erp/plans/{pid}/compare", headers=h).json()
        assert cmp_["runs"][0]["lessons"] == [{"code": "", "comments": "late"}]


def test_the_menu_entry_gives_read_and_change() -> None:
    from liberty.web.menu_access import build
    from liberty.web.menus import page_permission

    assert page_permission("/cutover/erp") == "cutover:erp" and page_permission("/cutover/erp/x") is None
    item = SimpleNamespace(id="plans", parent=None, type="page", target="/cutover/erp", screens=[])
    state = SimpleNamespace(menus=SimpleNamespace(menus={"erp": SimpleNamespace(items=[item])}), explorer=None)
    access = build(state)
    assert access.needs[("erp", "plans")] == {"read": ("cutover:erp",), "change": ("cutover:erp:change",)}
