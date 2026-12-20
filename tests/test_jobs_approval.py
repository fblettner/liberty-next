"""A superuser's approval of the job steps that reach the server (liberty.jobs.approval), the python step's
allow-list (liberty.jobs.allowed), the jobs shown with their ``${VAR}`` unresolved, and the admin run route's
overrides kept for who edits jobs."""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from liberty.auth.db import AuthDatabase
from liberty.auth.service import AuthService
from liberty.connectors.config import PoolConfig
from liberty.connectors.db import PoolRegistry
from liberty.jobs import JobDatabase, JobRun, RunState
from liberty.jobs.allowed import FRAMEWORK_JOB_CALLABLES, callable_refusal, module_refusal
from liberty.jobs.approval import (
    SEEDED_BY,
    JobApprovals,
    JobNotApproved,
    approval_digest,
    needs_approval,
    steps_to_approve,
)
from liberty.jobs.schema import Job, Step
from tests.test_web_jobs import _h, env  # noqa: F401 — the app with nomaflow wired (fixture)

ECHO = "tests.test_web_jobs:_record_kwargs"


def _job(steps: list[dict], **kw) -> Job:
    return Job.model_validate({"id": kw.pop("id", "j"), "steps": steps, **kw})


def _py(name: str = "py", **kw) -> dict:
    return {"type": "python", "name": name, "callable": kw.pop("callable", ECHO), **kw}


def _sql(name: str = "q", **kw) -> dict:
    return {"type": "sql_query", "name": name, "connector": "db", "query": kw.pop("query", "answer"), **kw}


# ── which steps, the digest ───────────────────────────────────────────────────────────────────────────


def test_needs_approval(tmp_path: Path) -> None:
    area = tmp_path / "files"
    target = {"connector": "db", "table": "t"}
    assert needs_approval(Step.model_validate(_py()))
    assert not needs_approval(Step.model_validate(_sql()))
    load = {"type": "file_load", "name": "l", "target": target}
    assert not needs_approval(Step.model_validate(load), work_area=area)                    # the user uploads the file
    assert not needs_approval(Step.model_validate({**load, "path": str(area / "x" / "a.csv")}), work_area=area)
    assert needs_approval(Step.model_validate({**load, "path": "/etc/a.csv"}), work_area=area)
    assert needs_approval(Step.model_validate({**load, "watch_dir": str(area / ".." / "out")}), work_area=area)
    assert needs_approval(Step.model_validate({**load, "path": "${params.dir}/a.csv"}), work_area=area)   # cannot be told
    assert needs_approval(Step.model_validate({**load, "path": str(area / "a.csv")}), work_area=None)


def test_digest_follows_only_the_steps_that_need_approval() -> None:
    base = _job([_sql(), _py(op_kwargs={"a": 1, "b": 2})])
    d = approval_digest(base)
    assert d and len(d) == 64
    assert approval_digest(_job([_sql(), _py(op_kwargs={"b": 2, "a": 1})])) == d                # key order
    assert approval_digest(_job([_sql(query="other"), _py(op_kwargs={"a": 1, "b": 2})])) == d   # an SQL step changed
    assert approval_digest(_job([_py(op_kwargs={"a": 1, "b": 2})], id="other")) == d            # the steps, not the job
    assert approval_digest(_job([_sql(), _py(op_kwargs={"a": 1, "b": 2}, enabled=False)])) == d  # a switch, not a change
    assert approval_digest(_job([_sql(), _py(op_kwargs={"a": 1, "b": 3})])) != d
    assert approval_digest(_job([_sql(), _py(callable="nomasx1.security:j_users", op_kwargs={"a": 1, "b": 2})])) != d
    assert approval_digest(_job([_sql(), _py(op_kwargs={"a": 1, "b": 2}, timeout_seconds=5)])) != d
    assert approval_digest(_job([_sql()])) is None
    shown = steps_to_approve(_job([_sql(), _py(op_kwargs={"a": 1})], params={"x": 1}))
    assert shown == [{"name": "py", "type": "python", "callable": ECHO, "op_kwargs": {"a": 1}, "job_params": {"x": 1},
                      "definition": {"type": "python", "name": "py", "callable": ECHO, "op_kwargs": {"a": 1}}}]


# ── the store ─────────────────────────────────────────────────────────────────────────────────────────


def _db(tmp_path: Path) -> tuple[PoolRegistry, JobDatabase]:
    pools = PoolRegistry({"default": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'jobs.db'}")})
    db = JobDatabase(pools, "default")
    return pools, db


async def test_store_seeds_once_then_tracks_changes(tmp_path: Path) -> None:
    pools, db = _db(tmp_path)
    await db.create_schema()
    before = _job([_py(op_kwargs={"a": 1})], id="old")
    store = JobApprovals(db)
    await store.load([before, _job([_sql()], id="plain")])
    assert store.state_of(before) == {"status": "approved", "source": "approval", "by": SEEDED_BY, "at": store.state_of(before)["at"], "steps": ["py"]}
    assert store.state_of(_job([_sql()], id="plain")) is None
    # a change made after: awaiting, with who changed it
    changed = _job([_py(op_kwargs={"a": 2})], id="old")
    assert store.refusal(changed) and "'py' (python: tests.test_web_jobs:_record_kwargs)" in store.refusal(changed)
    assert await store.record_change(changed, "dev") is True
    assert await store.record_change(changed, "dev") is False                     # told once per change
    st = store.state_of(changed)
    assert st["status"] == "awaiting" and st["changed_by"] == "dev" and "changed by dev" in store.refusal(changed)
    # read again (another process): the seed is not made twice — a new job stays awaiting
    again = JobApprovals(db)
    await again.load([changed, _job([_py()], id="new")])
    assert again.state_of(changed)["status"] == "awaiting" and again.state_of(_job([_py()], id="new"))["status"] == "awaiting"
    assert (await again.approve(changed, "boss"))["by"] == "boss"
    assert again.refusal(changed) is None
    assert await again.record_change(changed, "dev") is False                     # approved as it is: nothing to tell
    # the change back to what was approved earlier is not approved any more (one digest per job)
    assert again.state_of(before)["status"] == "awaiting"
    await pools.dispose()


async def test_trusted_framework_and_delivered_jobs(tmp_path: Path) -> None:
    pools, db = _db(tmp_path)
    await db.create_schema()
    store = JobApprovals(db)
    await store.load([])
    shipped = _job([_py(op_kwargs={"x": 1})], id="shipped")
    builtin = _job([_py(callable="liberty.databases:j_snapshot")], id="liberty-databases-snapshot")
    store.set_trusted(builtins=[builtin], delivered=[shipped])
    assert store.state_of(shipped) == {"status": "approved", "source": "delivered", "steps": ["py"]}
    assert store.state_of(builtin)["source"] == "framework"
    assert store.state_of(_job([_sql(), _py(op_kwargs={"x": 1})], id="shipped"))["source"] == "delivered"   # SQL added: still
    assert store.state_of(_job([_py(op_kwargs={"x": 2})], id="shipped"))["status"] == "awaiting"
    await pools.dispose()


async def test_trust_from_reads_the_last_shipment(tmp_path: Path) -> None:
    pools, db = _db(tmp_path)
    await db.create_schema()
    config = tmp_path / "config"
    shipped = config / ".bundled" / "plugins" / "nomaflow" / "jobs.toml"
    shipped.parent.mkdir(parents=True)
    shipped.write_text(f'[[jobs]]\nid = "ship"\n[[jobs.steps]]\ntype = "python"\nname = "go"\ncallable = "{ECHO}"\n')
    settings = SimpleNamespace(connectors=SimpleNamespace(config_path=config / "connectors.toml"),
                               jobs=SimpleNamespace(config_path=tmp_path / "plugins" / "nomaflow" / "jobs.toml"), license=None)
    store = JobApprovals(db)
    store.trust_from(settings)
    assert store.state_of(_job([_py("go")], id="ship"))["source"] == "delivered"
    assert store.state_of(_job([_py("go", op_kwargs={"a": 1})], id="ship"))["status"] == "awaiting"
    assert store.state_of(_job([_py(callable="liberty.databases:j_snapshot", name="snapshot")], id="liberty-databases-snapshot")) is not None
    # a package a superuser imported (liberty.app_package): its jobs are delivered by them — trusted as they came
    imported = config / ".bundled" / "apps" / "demo" / "config" / "jobs.toml"
    imported.parent.mkdir(parents=True)
    imported.write_text(f'[[jobs]]\nid = "demo-load"\napplications = ["demo"]\n[[jobs.steps]]\ntype = "python"\nname = "go"\ncallable = "{ECHO}"\n')
    store.trust_from(settings)
    assert store.state_of(_job([_py("go")], id="demo-load"))["source"] == "delivered"
    assert store.state_of(_job([_py("go", op_kwargs={"a": 1})], id="demo-load"))["status"] == "awaiting"   # edited since
    assert store.state_of(_job([_py("go")], id="ship"))["source"] == "delivered"                           # still
    await pools.dispose()


# ── the runner, call_job, the scheduler, the missed / late checks ─────────────────────────────────────


class _Echo:
    def __init__(self) -> None:
        self.calls = 0

    async def execute(self, step, ctx):
        from liberty.jobs.steps.base import StepResult

        self.calls += 1
        return StepResult(rows_affected=1)


async def test_runner_scheduler_and_call_job_refuse(tmp_path: Path) -> None:
    from liberty.jobs.registry import JobRegistry
    from liberty.jobs.runner import JobRunner
    from liberty.jobs.scheduler import JobScheduler
    from liberty.jobs.schema import JobsFile, MissedPolicy, StepType
    from liberty.jobs.steps.call_job import CallJobExecutor
    from liberty.jobs.missed import check_missed
    from liberty.jobs.sla import check_late
    from liberty.jobs.triggers import ManualTrigger

    pools, db = _db(tmp_path)
    await db.create_schema()
    store = JobApprovals(db)
    await store.load([])                                        # nothing in place: every python step awaits
    held = _job([_py()], id="held", schedules=[{"name": "nightly", "schedule": "*/1 * * * *"}],
                alerts={"finish_by": "00:00"})
    parent = _job([{"type": "call_job", "name": "child", "target_job_id": "held"}], id="parent")
    registry = JobRegistry(JobsFile(jobs=[held, parent]))
    echo = _Echo()
    call = CallJobExecutor(registry)
    runner = JobRunner(db, {StepType.PYTHON: echo, StepType.CALL_JOB: call})
    call.attach_runner(runner)
    runner.refusal = store.refusal

    with pytest.raises(JobNotApproved) as caught:
        await runner.create_run(held, ManualTrigger(triggered_by="me"))
    assert "'held'" in caught.value.reason and "'py' (python" in caught.value.reason
    # call_job: the step fails, naming itself and the child's steps
    run = await runner.run(parent, ManualTrigger(triggered_by="me"))
    assert run.state == RunState.FAILED.value and "call_job step 'child'" in run.error_message and "awaiting" in run.error_message
    assert echo.calls == 0
    # the scheduler: the fire is recorded as not run, with the reason; nothing executed
    scheduler = JobScheduler(registry, runner)
    await scheduler._run_or_drop("held", "nightly")
    async with db.session() as s:
        rows = (await s.execute(select(JobRun).where(JobRun.job_id == "held"))).scalars().all()
    assert [(r.state, r.trigger_kind) for r in rows] == [(RunState.CANCELED.value, "scheduled")]
    assert rows[0].error_message.startswith("not run (the schedule 'nightly')") and echo.calls == 0
    # the missed-schedule check blames no fire on it, nor the deadline check
    now = datetime.now(timezone.utc)
    report = await check_missed(db, registry, MissedPolicy(), watermarks={}, started_at=now - timedelta(hours=2), now=now, skip=scheduler.held)
    assert report.missed == []
    late = await check_late(db, registry, judged=set(), now=now.replace(hour=0, minute=30), skip=scheduler.held)
    assert late.jobs == 0
    # approved: it runs
    await store.approve(held, "boss")
    assert (await runner.run(held, ManualTrigger(triggered_by="me"))).state == RunState.SUCCEEDED.value
    await pools.dispose()


async def test_an_application_install_job_awaiting_approval_is_not_run(tmp_path: Path) -> None:
    from liberty.jobs.applications import _check_and_install
    from liberty.jobs.steps.base import StepFailed

    job = _job([_py()], id="demo-init", applications=["demo"], tags=["install"])

    class _Runner:
        async def create_run(self, j, trigger):
            raise JobNotApproved(j.id, f"the job {j.id!r} is awaiting a superuser's approval")

    comps = SimpleNamespace(registry=SimpleNamespace(jobs=lambda: [job]), runner=_Runner())
    parts = SimpleNamespace(entities={})
    settings = SimpleNamespace(connectors=SimpleNamespace(config_path=tmp_path / "connectors.toml", dictionary_path=None))
    state = SimpleNamespace(connectors=SimpleNamespace(pools=SimpleNamespace(has=lambda p: False)), jobs=comps)
    with pytest.raises(StepFailed, match="install job demo-init of demo is not run: .*awaiting"):
        await _check_and_install("demo", parts, settings=settings, ctx=SimpleNamespace(run_id="r", job_id="liberty-app-add"), app_state=state)


# ── the web routes, the editor, the assistant ─────────────────────────────────────────────────────────


def _add_user(tmp_path: Path, name: str, permissions: list[str]) -> None:
    async def go() -> None:
        pools = PoolRegistry({"default": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'app.db'}")})
        auth = AuthDatabase(pools, "default")
        async with auth.session() as s:
            svc = AuthService(s)
            await svc.get_or_create_role(name, permissions=permissions)
            await svc.create_user(name, password=f"{name}pw", roles=[name])
        await pools.dispose()
    asyncio.run(go())


def _change_echo(client: TestClient, h: dict[str, str], *, value: int = 11) -> dict:
    jobs = client.get("/admin/config/jobs/parsed", headers=h).json()["jobs"]
    for j in jobs:
        if j["id"] == "load-file":
            j["steps"][2]["op_kwargs"] = {"apps_id": value}
    r = client.put("/admin/config/jobs/parsed", json={"jobs": jobs}, headers=h)
    assert r.status_code == 200, r.text
    assert client.post("/admin/jobs/reload", headers=h).status_code == 200
    return r.json()


def test_a_developer_change_awaits_a_superusers_approval(env, tmp_path) -> None:  # noqa: F811
    app, _ = env
    with TestClient(app) as client:
        admin, dev, loader = _h(client, "admin"), _h(client, "jobeditor"), _h(client, "loader")
        listed = {j["id"]: j for j in client.get("/admin/jobs", headers=admin).json()["jobs"]}
        assert listed["load-file"]["approval"]["status"] == "approved"          # in place before: taken as approved
        # SQL on the pool that holds Liberty's own tables (the test's one pool): it needs an approval too
        # (liberty.protected) — in place before, taken as approved
        assert listed["ping"]["approval"]["status"] == "approved"
        assert client.get("/admin/jobs/approvals", headers=admin).json() == {"approvals": []}

        saved = _change_echo(client, dev)
        assert saved["approvals"]["load-file"]["status"] == "awaiting" and saved["approvals"]["load-file"]["changed_by"] == "jobeditor"
        # the superusers are told, in their inbox
        inbox = client.get("/api/notifications", headers=admin).json()
        assert any("load-file" in (n.get("subject") or "") for n in inbox["notifications"])
        # every way of running it is refused, saying why
        r = client.post("/admin/jobs/load-file/run", headers=admin)
        assert r.status_code == 409 and "awaiting a superuser's approval" in r.json()["detail"] and "'after'" in r.json()["detail"]
        assert client.post("/admin/jobs/load-file/run", headers=dev).status_code in (403, 409)
        page = client.get("/api/jobs/load-file", headers=loader).json()["job"]
        assert "awaiting" in page["awaiting_approval"]
        assert client.post("/api/jobs/load-file/run", json={}, headers=loader).status_code == 409
        # the editor and the list say it
        parsed = client.get("/admin/config/jobs/parsed", headers=dev).json()
        assert parsed["approvals"]["load-file"]["status"] == "awaiting"
        listed = {j["id"]: j for j in client.get("/admin/jobs", headers=dev).json()["jobs"]}
        assert listed["load-file"]["approval"]["changed_by"] == "jobeditor"

        # what to approve: superuser only, with the steps' functions and arguments
        assert client.get("/admin/jobs/approvals", headers=dev).status_code == 403
        assert client.post("/admin/jobs/load-file/approve", headers=dev).status_code == 403
        pending = client.get("/admin/jobs/approvals", headers=admin).json()["approvals"]
        assert [p["job_id"] for p in pending] == ["load-file"]
        after = next(s for s in pending[0]["steps"] if s["name"] == "after")
        assert after["callable"] == "tests.test_web_jobs:_record_kwargs" and after["op_kwargs"] == {"apps_id": 11}
        # the server path too — and the file load into a table of the pool holding Liberty's own tables (liberty.protected)
        assert {s["name"] for s in pending[0]["steps"]} == {"bundled", "after", "load"}
        # a digest that is not the job's any more: refused, look again
        assert client.post("/admin/jobs/load-file/approve", json={"digest": "0" * 64}, headers=admin).status_code == 409
        r = client.post("/admin/jobs/load-file/approve", json={"digest": pending[0]["digest"]}, headers=admin)
        assert r.status_code == 200 and r.json()["approval"]["by"] == "admin"
        assert client.post("/api/jobs/load-file/run", json={}, headers=loader).status_code == 200

        # a superuser's own change is approved at once
        saved = _change_echo(client, admin, value=12)
        assert saved["approvals"]["load-file"] == {**saved["approvals"]["load-file"], "status": "approved", "by": "admin"}
        assert client.get("/admin/jobs/approvals", headers=admin).json() == {"approvals": []}


def test_the_assistant_and_the_scheduler_see_the_wait(env) -> None:  # noqa: F811
    from liberty.ai.write_tools import ScreenWriteError, perform_job_run

    app, _ = env
    with TestClient(app) as client:
        _change_echo(client, _h(client, "jobeditor"))
        principal = SimpleNamespace(username="admin", is_superuser=True, has_permission=lambda p: True)

        async def go() -> None:
            with pytest.raises(ScreenWriteError, match="awaiting a superuser's approval"):
                await perform_job_run(app.state, principal, job="load-file", dry_run=True)
        asyncio.run(go())


# ── the python step's allow-list ──────────────────────────────────────────────────────────────────────


def test_callable_allow_list() -> None:
    for bad in ("os:system", "subprocess:run", "shutil:rmtree", "builtins:eval", "importlib:import_module",
                "liberty.crypto:decrypt", "liberty.jobs.runner:JobRunner", "sqlalchemy:text", "pydantic:BaseModel",
                "nomasx1.security:__init__"):
        assert callable_refusal(bad), bad
    for good in ("nomasx1.security:j_users", "nomajde.db:create_databases", "tests.test_web_jobs:_record_kwargs", *FRAMEWORK_JOB_CALLABLES):
        assert callable_refusal(good) is None, good
    # the built-in jobs' functions are among the framework's
    from liberty.jobs.builtin import builtin_jobs

    settings = SimpleNamespace(license=SimpleNamespace(key="k", usage_url="https://x"))
    assert {s.callable for j in builtin_jobs(settings) for s in j.steps} <= FRAMEWORK_JOB_CALLABLES
    # at run time: a module of the standard library or an installed package is refused, a plugin's is not
    import json as stdlib_json

    assert module_refusal("json:loads", stdlib_json.__file__)
    assert module_refusal("tests.test_web_jobs:_record_kwargs", __file__) is None
    assert module_refusal("os:system", None)


def test_the_shipped_jobs_name_allowed_functions() -> None:
    """Every python step of the applications' jobs (when the apps repo sits beside this one) names an allowed function."""
    import tomllib

    root = Path(__file__).resolve().parents[2] / "liberty-apps" / "plugins"
    files = sorted(root.glob("*/jobs.toml")) if root.is_dir() else []
    if not files:
        pytest.skip("the applications' repository is not beside this one")
    for f in files:
        for job in tomllib.loads(f.read_text(encoding="utf-8")).get("jobs") or []:
            for step in job.get("steps") or []:
                if step.get("type") == "python" and "${" not in str(step.get("callable")):
                    assert callable_refusal(step["callable"]) is None, (f.name, job.get("id"), step["callable"])


def test_saving_refuses_a_forbidden_callable_loading_keeps_the_file() -> None:
    raw = {"id": "x", "steps": [_py(callable="os:system")]}
    with pytest.raises(ValidationError, match="standard library"):
        Job.model_validate(raw, context={"saving": True})
    assert Job.model_validate(raw).steps[0].callable == "os:system"      # a file on disk still loads; the run refuses


async def test_the_python_step_refuses_at_run_time() -> None:
    from liberty.jobs.steps.base import RunContext, StepFailed
    from liberty.jobs.steps.python_step import PythonStepExecutor
    from liberty.jobs.triggers import ManualTrigger

    ex = PythonStepExecutor(connectors=None)
    ctx = RunContext(run_id="r", job_id="j", trigger=ManualTrigger(triggered_by="t"))
    for ref in ("os:getcwd", "json:dumps", "liberty.crypto:encrypt"):
        with pytest.raises(StepFailed, match="python step 'py'"):
            await ex.execute(Step.model_validate(_py(callable=ref)), ctx)


def test_the_editor_refuses_a_forbidden_callable(env) -> None:  # noqa: F811
    app, _ = env
    with TestClient(app) as client:
        h = _h(client, "admin")
        jobs = client.get("/admin/config/jobs/parsed", headers=h).json()["jobs"]
        jobs.append({"id": "evil", "steps": [_py(callable="os:system", op_kwargs={"command": "id"})]})
        r = client.put("/admin/config/jobs/parsed", json={"jobs": jobs}, headers=h)
        assert r.status_code == 422 and "standard library" in r.text


# ── ${VAR} never sent resolved ───────────────────────────────────────────────────────────────────────


def test_jobs_are_shown_with_their_references_unresolved(env, monkeypatch) -> None:  # noqa: F811
    app, jobs_toml = env
    monkeypatch.setenv("FAKE_SECRET_FOR_TEST", "s3cr3t-value")
    jobs_toml.write_text(jobs_toml.read_text().replace('description = "Trivial cron job"', 'description = "key ${FAKE_SECRET_FOR_TEST}"'))
    with TestClient(app) as client:
        h = _h(client, "admin")
        for url in ("/admin/config/jobs/parsed", "/admin/jobs/ping/definition", "/admin/jobs", "/api/jobs/ping"):
            text = client.get(url, headers=h).text
            assert "s3cr3t-value" not in text, url
            assert "${FAKE_SECRET_FOR_TEST}" in text, url
        # the editor sends it back as written: the file keeps the reference, the runner resolves it
        jobs = client.get("/admin/config/jobs/parsed", headers=h).json()["jobs"]
        next(j for j in jobs if j["id"] == "ping")["schedules"][0]["schedule"] = "0 6 * * *"
        assert client.put("/admin/config/jobs/parsed", json={"jobs": jobs}, headers=h).status_code == 200
        assert "${FAKE_SECRET_FOR_TEST}" in jobs_toml.read_text() and "s3cr3t-value" not in jobs_toml.read_text()
        assert client.post("/admin/jobs/reload", headers=h).status_code == 200
        assert app.state.jobs.registry.get("ping").description == "key s3cr3t-value"
    assert os.environ["FAKE_SECRET_FOR_TEST"] == "s3cr3t-value"


# ── the admin run route: overrides for who edits jobs ─────────────────────────────────────────────────


def test_run_overrides_are_for_who_edits_jobs(env, tmp_path) -> None:  # noqa: F811
    app, _ = env
    _add_user(tmp_path, "runner", ["job:load-file", "job:echo-kwargs"])
    with TestClient(app) as client:
        h = _h(client, "runner")
        # what the job declares, within its choices: allowed (the user route's rules)
        r = client.post("/admin/jobs/load-file/run", json={"op_kwargs": {"after": {"mode": "delta"}}}, headers=h)
        assert r.status_code == 200, r.text
        assert client.post("/admin/jobs/load-file/run", json={"op_kwargs": {"after": {"mode": "nope"}}}, headers=h).status_code == 422
        # a saved value sent back unchanged is no change
        assert client.post("/admin/jobs/echo-kwargs/run", json={"op_kwargs": {"echo": {"apps_id": 10}}}, headers=h).status_code == 200
        # anything else is refused
        for body in ({"op_kwargs": {"echo": {"apps_id": 99}}}, {"op_kwargs": {"echo": {"sql": "drop"}}}, {"params": {"anything": 1}},
                     {"step_enabled": {"echo": False}}, {"log_level": "DEBUG"}):
            r = client.post("/admin/jobs/echo-kwargs/run", json=body, headers=h)
            assert r.status_code == 403 and "nomaflow:edit" in r.json()["detail"], body
        # a file path only from the job's uploads
        assert client.post("/admin/jobs/load-file/run", json={"op_kwargs": {"load": {"file": "/etc/passwd"}}}, headers=h).status_code == 422
        # who edits jobs keeps every override
        r = client.post("/admin/jobs/echo-kwargs/run", json={"op_kwargs": {"echo": {"apps_id": 99}}, "log_level": "DEBUG"}, headers=_h(client, "jobeditor"))
        assert r.status_code == 403        # nomaflow:edit without job:echo-kwargs: not his to run
        r = client.post("/admin/jobs/echo-kwargs/run", json={"op_kwargs": {"echo": {"apps_id": 99}}, "log_level": "DEBUG"}, headers=_h(client, "admin"))
        assert r.status_code == 200
