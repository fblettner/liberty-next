"""``/api/cutover/{app}`` — the routes over :mod:`liberty.cutover`, through the real application.

* who reads holds ``cutover:<app>``, who changes ``cutover:<app>:change`` (which reads too); nobody else;
* the environment is the database picked (``X-Liberty-Pool``): each keeps its own plans;
* a plan exported (read) and imported as a new plan (change), in the environment of the request;
* a run task done tells the owner and the contributors of the task it frees, when Liberty users, through the
  notifications dispatcher — each once; through the plan's people (resources): a person linked to a user as that user,
  a person with an e-mail alone by e-mail;
* a plan's people listed (read), added, changed — a rename reaches the tasks —, removed, taken from the tasks (change);
* a menu entry of type page targeting ``/cutover/<app>`` gives the read permission with a read grant and the change
  permission with a change grant.
"""

from __future__ import annotations

import asyncio
import json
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


def test_a_freed_task_tells_its_contributors_once(app) -> None:
    sent: list = []

    async def dispatch(message, *, channels, recipients):
        sent.append(recipients)

    with TestClient(app) as client:
        app.state.notify = SimpleNamespace(dispatch=dispatch)
        h = _h(client, "changer")
        pid = client.post("/api/cutover/erp/plans", headers=h, json={"name": "Go-live", "template": "tiny"}).json()["id"]
        second = next(t for t in client.get(f"/api/cutover/erp/plans/{pid}", headers=h).json()["tasks"] if t["code"] == "1.1.02")
        body = {**second, "owner": "reader", "contributors": "nobody; reader / Jean Dupont, changer", "application": "JDE", "entity": "ALL"}
        assert client.post(f"/api/cutover/erp/plans/{pid}/tasks", headers=h, json=body).status_code == 200
        run_id = client.post(f"/api/cutover/erp/plans/{pid}/runs", headers=h, json={"kind": "rehearsal"}).json()["id"]
        live = client.get(f"/api/cutover/erp/runs/{run_id}", headers=h).json()
        copied = next(t for t in live["tasks"] if t["code"] == "1.1.02")
        assert (copied["application"], copied["entity"], copied["contributors"]) == ("JDE", "ALL", "nobody; reader / Jean Dupont, changer")
        first = next(t for t in live["tasks"] if t["code"] == "1.1.01")
        r = client.post(f"/api/cutover/erp/runs/{run_id}/tasks/{first['id']}/status", headers=h, json={"status": "done"})
        # the owner first, a contributor who is the owner told once, a name that is no Liberty user skipped
        assert r.json()["notified"] == ["reader (1.1.02)", "nobody (1.1.02)", "changer (1.1.02)"]
        assert sent == [["user:reader"], ["user:nobody"], ["user:changer"]]


def test_the_menu_entry_gives_read_and_change() -> None:
    from liberty.web.menu_access import build
    from liberty.web.menus import page_permission

    assert page_permission("/cutover/erp") == "cutover:erp" and page_permission("/cutover/erp/x") is None
    item = SimpleNamespace(id="plans", parent=None, type="page", target="/cutover/erp", screens=[])
    state = SimpleNamespace(menus=SimpleNamespace(menus={"erp": SimpleNamespace(items=[item])}), explorer=None)
    access = build(state)
    assert access.needs[("erp", "plans")] == {"read": ("cutover:erp",), "change": ("cutover:erp:change",)}


def test_a_plan_exported_and_imported(app) -> None:
    """``GET …/plans/{id}/export`` (read) gives the file; ``POST …/plans/import`` (change) makes a new plan of it in the
    environment of the request — uploaded or as the JSON body, its statuses back to do unless ``reset=false``."""
    with TestClient(app) as client:
        changer, reader, nobody = _h(client, "changer"), _h(client, "reader"), _h(client, "nobody")
        pid = client.post("/api/cutover/erp/plans", headers=changer, json={"name": "Bascule été", "template": "tiny"}).json()["id"]
        plan = client.get(f"/api/cutover/erp/plans/{pid}", headers=changer).json()
        second = next(t for t in plan["tasks"] if t["code"] == "1.1.02")
        client.post(f"/api/cutover/erp/plans/{pid}/tasks", headers=changer, json={**second, "owner": "reader", "comments": "check the backup", "status": "done"})
        assert client.get(f"/api/cutover/erp/plans/{pid}/export", headers=nobody).status_code == 403
        r = client.get(f"/api/cutover/erp/plans/{pid}/export", headers=reader)
        assert r.status_code == 200, r.text
        assert "filename*=UTF-8''Bascule%20%C3%A9t%C3%A9.cutover.json" in r.headers["content-disposition"]
        data = r.json()
        assert data["format"] == "liberty-cutover-plan" and data["app"] == "erp" and [t["code"] for t in data["tasks"]] == ["1.1.01", "1.1.02"]
        assert client.get(f"/api/cutover/erp/plans/{pid}/export", headers=_h(client, "reader", "other_db")).status_code == 404
        book = client.get(f"/api/cutover/erp/plans/{pid}/runbook?lang=fr&tz=Europe/Paris", headers=reader)   # the Excel runbook (read)
        assert book.status_code == 200, book.text
        assert book.headers["content-type"].startswith("application/vnd.openxmlformats") and ".runbook.xlsx" in book.headers["content-disposition"]
        assert client.get(f"/api/cutover/erp/plans/{pid}/runbook", headers=nobody).status_code == 403

        assert client.post("/api/cutover/erp/plans/import", headers=reader, json=data).status_code == 403       # importing changes
        other = _h(client, "changer", "other_db")
        made = client.post("/api/cutover/erp/plans/import?reset=false", headers=other, json=data)
        assert made.status_code == 200, made.text
        assert made.json()["tasks"] == 2 and made.json()["name"] == "Bascule été"
        moved = client.get(f"/api/cutover/erp/plans/{made.json()['id']}", headers=other).json()
        task = next(t for t in moved["tasks"] if t["code"] == "1.1.02")
        assert (task["owner"], task["comments"], task["status"], task["after"]) == ("reader", "check the backup", "done", "1.1.01")
        assert [p["name"] for p in client.get("/api/cutover/erp/plans", headers=other).json()["plans"]] == ["Bascule été"]

        files = {"file": ("plan.cutover.json", json.dumps(data).encode(), "application/json")}
        up = client.post("/api/cutover/erp/plans/import", headers=changer, files=files, data={"name": "Copy"})
        assert up.status_code == 200, up.text
        copy_ = client.get(f"/api/cutover/erp/plans/{up.json()['id']}", headers=changer).json()
        assert copy_["plan"]["name"] == "Copy" and {t["status"] for t in copy_["tasks"]} == {"todo"}            # reset by default

        wrong = client.post("/api/cutover/crm/plans/import", headers=changer, json=data)
        assert wrong.status_code == 403                                                    # no right on that application
        assert "not of erp" in client.post("/api/cutover/erp/plans/import", headers=changer, json={**data, "app": "crm"}).json()["detail"]
        bad = {**data, "tasks": [{**data["tasks"][0]}, {**data["tasks"][1], "after": "9.9.99"}]}
        r = client.post("/api/cutover/erp/plans/import", headers=changer, json=bad)
        assert r.status_code == 422 and "task 1.1.02" in r.json()["detail"] and "9.9.99" in r.json()["detail"]
        assert client.post("/api/cutover/erp/plans/import", headers={**changer, "Content-Type": "application/json"}, content=b"{not json").status_code == 422
        assert client.post("/api/cutover/erp/plans/import", headers=changer, json={"format": "x"}).status_code == 422


def _filled(body: bytes, values: dict[str, dict[str, object]], extra: list[str] | None = None) -> bytes:
    """A runbook as it comes back from Excel: *values* typed on the task rows (code → header → value)."""
    import io

    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(body))
    ws = wb["Runbook"]
    head = {c.value: c.column for c in ws[4]}
    for r in range(5, ws.max_row + 1):
        for header, value in values.get(ws.cell(row=r, column=1).value, {}).items():
            ws.cell(row=r, column=head[header]).value = value
    for code in extra or []:
        row = ws.max_row + 1
        ws.cell(row=row, column=1, value=code)
        ws.cell(row=row, column=2, value="typed in Excel")
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def test_a_filled_runbook_brought_back(app) -> None:
    """``POST …/runbook/preview`` (change) says what a filled runbook changes, nothing written; ``…/runbook/apply``
    writes it — refused while a cell cannot be read, a runbook of another plan only when confirmed, one of another
    application never."""
    xlsx = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    with TestClient(app) as client:
        changer, reader = _h(client, "changer"), _h(client, "reader")
        pid = client.post("/api/cutover/erp/plans", headers=changer, json={"name": "Go-live", "template": "tiny", "t0": "2026-10-02T16:00:00Z"}).json()["id"]
        book = client.get(f"/api/cutover/erp/plans/{pid}/runbook?lang=fr&tz=Europe/Paris", headers=reader).content
        filled = _filled(book, {"1.1.01": {"Statut": "Faite", "Commencée": "02/10/2026 18:00", "Terminée": "02/10/2026 18:40", "Responsable": "reader",
                                           "Commentaires": "ok"},
                                "1.1.02": {"Durée": "1:15"}}, extra=["9.9.99"])
        files = {"file": ("plan.runbook.xlsx", filled, xlsx)}
        assert client.post(f"/api/cutover/erp/plans/{pid}/runbook/preview", headers=reader, files=files).status_code == 403
        r = client.post(f"/api/cutover/erp/plans/{pid}/runbook/preview", headers=changer, files=files)
        assert r.status_code == 200, r.text
        p = r.json()
        assert (p["meta"]["app"], p["meta"]["plan"], p["meta"]["lang"], p["meta"]["tz"], p["other_plan"]) == ("erp", pid, "fr", "Europe/Paris", False)
        assert "statuses" not in p["meta"]
        assert {(c["code"], c["field"], c["after"]) for c in p["changes"]} == {
            ("1.1.01", "status", "done"), ("1.1.01", "started_at", "2026-10-02T16:00:00Z"), ("1.1.01", "finished_at", "2026-10-02T16:40:00Z"),
            ("1.1.01", "owner", "reader"), ("1.1.01", "comments", "ok"), ("1.1.02", "minutes", 75)}
        assert (p["tasks"], p["blocking"], p["unknown"]) == (2, 0, ["9.9.99"])
        assert client.get(f"/api/cutover/erp/plans/{pid}", headers=changer).json()["progress"]["done"] == 0          # nothing written yet

        assert client.post(f"/api/cutover/erp/plans/{pid}/runbook/apply", headers=reader, files=files).status_code == 403
        done = client.post(f"/api/cutover/erp/plans/{pid}/runbook/apply", headers=changer, files=files)
        assert done.status_code == 200, done.text
        assert done.json() == {"tasks": 2, "changes": 6, "rows": 2, "ignored": 0, "unknown": ["9.9.99"]}
        tasks = {t["code"]: t for t in client.get(f"/api/cutover/erp/plans/{pid}", headers=changer).json()["tasks"]}
        first = tasks["1.1.01"]
        assert (first["status"], first["started_at"], first["finished_at"], first["owner"], first["comments"]) == (
            "done", "2026-10-02T16:00:00Z", "2026-10-02T16:40:00Z", "reader", "ok")
        assert tasks["1.1.02"]["minutes"] == 75
        again = client.post(f"/api/cutover/erp/plans/{pid}/runbook/preview", headers=changer, files=files).json()
        assert again["changes"] == []                                                         # applied: nothing left to change

        bad = {"file": ("x.xlsx", _filled(book, {"1.1.02": {"Statut": "Finie"}}), xlsx)}
        r = client.post(f"/api/cutover/erp/plans/{pid}/runbook/apply", headers=changer, files=bad)
        assert r.status_code == 422 and "Finie" in r.json()["detail"]
        assert client.post(f"/api/cutover/erp/plans/{pid}/runbook/preview", headers=changer, files=bad).json()["blocking"] == 1

        other = client.post("/api/cutover/erp/plans", headers=changer, json={"name": "Rehearsal", "template": "tiny"}).json()["id"]
        r = client.post(f"/api/cutover/erp/plans/{other}/runbook/preview", headers=changer, files=files)
        assert r.json()["other_plan"] is True
        r = client.post(f"/api/cutover/erp/plans/{other}/runbook/apply", headers=changer, files=files)
        assert r.status_code == 422 and "another plan" in r.json()["detail"]
        r = client.post(f"/api/cutover/erp/plans/{other}/runbook/apply", headers=changer, files=files, data={"other": "true"})
        assert r.status_code == 200 and r.json()["tasks"] == 2

        assert client.post(f"/api/cutover/erp/plans/{pid}/runbook/preview", headers=changer,
                           files={"file": ("x.xlsx", b"not a workbook", xlsx)}).status_code == 422
        import io

        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(book))
        wb["Listes"]["D3"] = "crm"                                                            # the marker's application
        crm = io.BytesIO()
        wb.save(crm)
        r = client.post(f"/api/cutover/erp/plans/{pid}/runbook/preview", headers=changer, files={"file": ("x.xlsx", crm.getvalue(), xlsx)})
        assert r.status_code == 422 and "application crm, not of erp" in r.json()["detail"]
        r = client.post(f"/api/cutover/erp/plans/{pid}/runbook/preview", headers=changer, json={})
        assert r.status_code == 422


def test_a_plan_s_people(app) -> None:
    """``…/plans/{id}/resources``: read lists them with their uses, how each is told and the user it may be; change
    adds, changes (a rename reaches the tasks), removes (asked first while tasks name it), takes them from the tasks."""
    with TestClient(app) as client:
        changer, reader = _h(client, "changer"), _h(client, "reader")
        pid = client.post("/api/cutover/erp/plans", headers=changer, json={"name": "Go-live", "template": "tiny"}).json()["id"]
        tasks = {t["code"]: t for t in client.get(f"/api/cutover/erp/plans/{pid}", headers=changer).json()["tasks"]}
        client.post(f"/api/cutover/erp/plans/{pid}/tasks", headers=changer, json={**tasks["1.1.01"], "owner": "Reader", "contributors": "Jean Dupont; Zoe"})
        client.post(f"/api/cutover/erp/plans/{pid}/tasks", headers=changer, json={**tasks["1.1.02"], "owner": "Jean Dupont", "referent": "nobody"})
        base = f"/api/cutover/erp/plans/{pid}/resources"
        assert client.get(f"{base}/from-tasks", headers=reader).json()["names"] == ["Reader", "Jean Dupont", "Zoe", "nobody"]
        assert client.post(f"{base}/from-tasks", headers=reader).status_code == 403
        assert client.post(base, headers=reader, json={"name": "x"}).status_code == 403
        made = client.post(base, headers=changer, json={"name": "Jean Dupont", "organisation": "ACME", "role": "Key user", "email": "jean@acme.example"})
        assert made.status_code == 200, made.text
        jean = made.json()["id"]
        assert client.post(base, headers=changer, json={"name": "jean dupont"}).status_code == 422
        assert client.post(base, headers=changer, json={"name": "Ghost", "username": "ghost"}).json()["detail"] == "no Liberty user ghost"
        listed = client.get(base, headers=reader).json()
        assert listed["from_tasks"] == 3
        one = listed["resources"][0]
        assert (one["name"], one["told"], one["uses"]) == ("Jean Dupont", "email", {"owner": 1, "referent": 0, "contributor": 1, "tasks": ["1.1.01", "1.1.02"]})
        taken = client.post(f"{base}/from-tasks", headers=changer).json()
        assert (taken["created"], taken["linked"]) == (3, 2)                              # Reader → reader, nobody → nobody
        people = {r["name"]: r for r in client.get(base, headers=reader).json()["resources"]}
        assert (people["Reader"]["username"], people["nobody"]["username"], people["Zoe"]["told"], people["Reader"]["told"]) == ("reader", "nobody", "none", "liberty")
        r = client.put(f"{base}/{jean}", headers=changer, json={"name": "Jean D.", "email": "jean@acme.example", "username": "CHANGER"})
        assert r.json() == {"id": jean, "renamed": 2}
        moved = {t["code"]: t for t in client.get(f"/api/cutover/erp/plans/{pid}", headers=changer).json()["tasks"]}
        assert (moved["1.1.01"]["contributors"], moved["1.1.02"]["owner"]) == ("Jean D.; Zoe", "Jean D.")
        assert next(r for r in client.get(base, headers=reader).json()["resources"] if r["id"] == jean)["username"] == "changer"
        zoe = people["Zoe"]["id"]
        assert client.delete(f"{base}/{zoe}", headers=changer).status_code == 409        # a task names her: asked first
        assert client.delete(f"{base}/{zoe}?force=true", headers=changer).json() == {"deleted": zoe, "tasks": 1}
        assert client.delete(f"{base}/{zoe}?force=true", headers=changer).status_code == 404

        data = client.get(f"/api/cutover/erp/plans/{pid}/export", headers=reader).json()   # the people travel with the plan
        assert [r["name"] for r in data["resources"]] == ["Jean D.", "nobody", "Reader"]          # by name, whatever the case
        data["resources"].append({"name": "Elsewhere", "username": "someone_else"})
        made = client.post("/api/cutover/erp/plans/import", headers=_h(client, "changer", "other_db"), json=data)
        assert made.status_code == 200, made.text
        assert made.json()["resources"] == 4
        there = client.get(f"/api/cutover/erp/plans/{made.json()['id']}/resources", headers=_h(client, "reader", "other_db")).json()["resources"]
        assert {r["name"]: r["username"] for r in there} == {"Elsewhere": None, "Jean D.": "changer", "nobody": "nobody", "Reader": "reader"}

        book = client.get(f"/api/cutover/erp/plans/{pid}/runbook", headers=reader).content    # the runbook lists them, its import ignores them
        import io

        from openpyxl import load_workbook
        assert load_workbook(io.BytesIO(book)).sheetnames == ["Runbook", "Summary", "Resources", "Lists"]
        xlsx = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        p = client.post(f"/api/cutover/erp/plans/{pid}/runbook/preview", headers=changer, files={"file": ("x.xlsx", _filled(book, {"1.1.01": {"Status": "Done"}}), xlsx)})
        assert p.status_code == 200 and [(c["code"], c["field"]) for c in p.json()["changes"]][0] == ("1.1.01", "status")
        assert client.delete(f"/api/cutover/erp/plans/{pid}", headers=changer).status_code == 200
        assert client.get(base, headers=reader).status_code == 404


def test_a_freed_task_tells_its_people_through_the_resources(app) -> None:
    """A person linked to a user is told as that user; a person with an e-mail and no user, by e-mail alone; a name
    that is a user name, as that user; anyone else not at all — each recipient once per task."""
    sent: list = []

    async def dispatch(message, *, channels, recipients):
        sent.append((recipients, channels))

    with TestClient(app) as client:
        app.state.notify = SimpleNamespace(dispatch=dispatch)
        h = _h(client, "changer")
        pid = client.post("/api/cutover/erp/plans", headers=h, json={"name": "Go-live", "template": "tiny"}).json()["id"]
        second = next(t for t in client.get(f"/api/cutover/erp/plans/{pid}", headers=h).json()["tasks"] if t["code"] == "1.1.02")
        body = {**second, "owner": "Jean Dupont", "contributors": "Marie Curie, nobody, Zoe, jean dupont, Readers", "referent": "Anne"}
        assert client.post(f"/api/cutover/erp/plans/{pid}/tasks", headers=h, json=body).status_code == 200
        base = f"/api/cutover/erp/plans/{pid}/resources"
        client.post(base, headers=h, json={"name": "Jean Dupont", "username": "reader", "email": "jean@acme.example"})
        client.post(base, headers=h, json={"name": "Marie Curie", "email": "marie@acme.example"})
        client.post(base, headers=h, json={"name": "Anne", "email": "anne@acme.example"})          # a referent: not told
        run_id = client.post(f"/api/cutover/erp/plans/{pid}/runs", headers=h, json={"kind": "rehearsal"}).json()["id"]
        first = next(t for t in client.get(f"/api/cutover/erp/runs/{run_id}", headers=h).json()["tasks"] if t["code"] == "1.1.01")
        r = client.post(f"/api/cutover/erp/runs/{run_id}/tasks/{first['id']}/status", headers=h, json={"status": "done"})
        assert r.json()["notified"] == ["Jean Dupont (1.1.02)", "Marie Curie (1.1.02)", "nobody (1.1.02)"]
        assert sent == [(["user:reader"], ["portal", "email"]), (["email:marie@acme.example"], ["email"]), (["user:nobody"], ["portal", "email"])]
