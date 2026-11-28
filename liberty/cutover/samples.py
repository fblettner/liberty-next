"""Sample cutover plans: one per template an application ships, alive enough to look at — for a demonstration, a test,
a new installation.

:func:`j_sample_plans` (a job step: ``liberty.cutover.samples:j_sample_plans``) makes, for each template of the
application, a plan named after it (``<template> — sample``), its go-live *days_ahead* days from now at 20:00 UTC and its end a quarter after the window's length. The tasks before
the go-live whose due date has passed are done. With *rehearsal*, a rehearsal is under way: started a few hours ago,
its first window tasks done with their real times (a bit over or under the plan, so the comparison has something to
say), the next one running. Run again, it replaces the sample plans it made — and nothing else.

The environment is the one the step runs on (the job's or the step's pool): the plans show on the page for that
database.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import update

from liberty.cutover import engine as e
from liberty.cutover.store import CutoverEvent, CutoverRunTask, CutoverTask
from liberty.cutover.templates import templates_for

SUFFIX = " — sample"
# the first window tasks of the rehearsal: how long each really took, against its plan (a ratio)
_TOOK = (0.8, 1.3, 1.0, 1.6, 0.9)


def _env() -> str:
    from liberty.connectors.api import current_pool
    return (current_pool.get() or "").strip()


async def j_sample_plans(*, app_state: Any = None, app: str = "", days_ahead: int = 14, rehearsal: bool = True, **_: object) -> dict[str, Any]:
    """One sample plan per template of *app* — see the module. Returns the plans made."""
    store = getattr(app_state, "cutover", None)
    if store is None:
        raise RuntimeError("cutover plans are unavailable on this server (the framework pool could not be used)")
    if not app:
        raise ValueError("name the application whose templates the sample plans come from (app)")
    templates = templates_for(app)
    if not templates:
        raise ValueError(f"the application {app!r} ships no cutover template (plugins/{app}/cutover/*.toml)")
    env, now = _env(), datetime.now(UTC)
    t0 = (now + timedelta(days=int(days_ahead))).replace(hour=20, minute=0, second=0, microsecond=0)
    names = {e.text_in(t, "en") + SUFFIX for t in templates}
    for p in await store.plans(app, env):                          # run again: the samples it made are replaced
        if p["name"] in names:
            await store.delete_plan(app, env, p["id"])
    made = []
    for t in templates:
        window = e.template_summary(t, "en")["window_minutes"]
        end_by = t0 + timedelta(minutes=max(60, -(-int(window * 1.25) // 60) * 60))
        name = e.text_in(t, "en") + SUFFIX
        plan_id = await store.create(app, env, "sample", name=name, template_id=t["id"], t0=t0.isoformat(), end_by=end_by.isoformat())
        await store.save_plan(app, env, plan_id, {"state": "planned"})
        await _past_due_done(store, plan_id, now)
        run_id = await _rehearsal(store, app, env, plan_id, now) if rehearsal else None
        made.append({"plan": plan_id, "name": name, "template": t["id"], "rehearsal": run_id})
    return {"app": app, "environment": env, "plans": made}


async def _past_due_done(store: Any, plan_id: int, now: datetime) -> None:
    """The tasks before the go-live already past due: done, a day after their due date at the latest."""
    async with store._engine().begin() as c:
        for task in await store._tasks(c, plan_id):
            due = e.when(task["due"])
            if due and due < now:
                finished = min(due, now)
                await c.execute(update(CutoverTask).where(CutoverTask.id == task["id"]).values(
                    status="done", started_at=finished - timedelta(minutes=task["minutes"] or 30), finished_at=finished))


async def _rehearsal(store: Any, app: str, env: str, plan_id: int, now: datetime) -> int | None:
    """A rehearsal under way: its first window tasks done with their real times, the next one running."""
    plan = await store.plan(app, env, plan_id)
    window = sorted((x for x in plan["tasks"] if x.get("timeline")), key=lambda x: (x["timeline"]["start"], x["seq"]))
    if not window:
        return None                                                  # no task in the window: nothing to rehearse
    took = [max(5, int((x["minutes"] or 0) * _TOOK[i % len(_TOOK)])) for i, x in enumerate(window[:len(_TOOK)])]
    start = now - timedelta(minutes=sum(took) + 20)
    run_id = await store.run_start(app, env, "sample", plan_id, kind="rehearsal", name="Rehearsal 1", target="sample environment", t0=start.isoformat())
    async with store._engine().begin() as c:
        await c.execute(update(CutoverEvent).where(CutoverEvent.run_id == run_id, CutoverEvent.event == "run_started").values(at=start))   # it started then
        tasks = {x["code"]: x for x in await store._run_tasks(c, run_id)}
        at = start
        for i, x in enumerate(window[:len(took)]):
            rt = tasks.get(x["code"])
            if rt is None:
                continue
            end = at + timedelta(minutes=took[i])
            await c.execute(update(CutoverRunTask).where(CutoverRunTask.id == rt["id"]).values(status="done", started_at=at, finished_at=end, by="sample"))
            await c.execute(CutoverEvent.__table__.insert().values(run_id=run_id, at=end, user="sample", code=x["code"], event="done", detail=None))
            at = end
        if len(window) > len(took) and (rt := tasks.get(window[len(took)]["code"])):
            await c.execute(update(CutoverRunTask).where(CutoverRunTask.id == rt["id"]).values(status="in_progress", started_at=at, by="sample"))
            await c.execute(CutoverEvent.__table__.insert().values(run_id=run_id, at=at, user="sample", code=rt["code"], event="in_progress", detail=None))
        await c.execute(CutoverEvent.__table__.insert().values(run_id=run_id, at=at, user="sample", code=None, event="note",
                                                              detail="Sample rehearsal: the first tasks are done, one is running."))
    return run_id
