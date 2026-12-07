"""Cutover plans and their runs, kept on the framework's own pool (the auth pool, like the saved views).

A plan belongs to an APPLICATION and an ENVIRONMENT — the database picked on the page (``X-Liberty-Pool``; blank = the
application's main one): two environments of the same application keep their own plans. A plan is made from one of the
application's templates (:mod:`liberty.cutover.templates`) or empty, then is its own: phases (``[{label, fr, when}]``),
tasks in English and French, each with a team, an owner, a kind, minutes, what it waits for, a due date before or after
the window, a status — and its details: the application it touches, its referent, its contributors, the entity, a file
(:data:`liberty.cutover.engine.DETAILS`). A RUN (a rehearsal, the go-live) copies the plan's window tasks when it
starts, so the plan changed afterwards does not change it; its tasks are followed live and every change is logged (``ly2_cutover_event``).
A plan's RESOURCES are the project's people (``ly2_cutover_resource``, :mod:`liberty.cutover.resources`): who the tasks
name, with their organisation, role, e-mail, phone and the Liberty user each is — how a task's people are told.

Self-bootstrapping like the other stores: :meth:`CutoverStore.create_schema` (idempotent, forward-adds columns) is
called from the lifespan. Every method checks the plan or run belongs to the application and environment asked —
``ValueError`` otherwise (the route answers 404 / 422).
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, Integer, String, Text, delete, func, select, update
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from liberty.connectors.db import PoolRegistry
from liberty.cutover import engine as e
from liberty.cutover import resources as res
from liberty.schema_sync import SchemaChange, sync_tables

_PK = BigInteger().with_variant(Integer, "sqlite")


class Base(DeclarativeBase):
    """Own metadata: ``create_all`` touches only the cutover tables."""


class CutoverPlan(Base):
    __tablename__ = "ly2_cutover_plan"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    app: Mapped[str] = mapped_column(String(64), index=True)
    environment: Mapped[str] = mapped_column(String(128), default="", server_default="", index=True)
    name: Mapped[str] = mapped_column(String(200))
    template: Mapped[str | None] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(20), default="draft")      # draft | planned | running | done | cancelled
    t0: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    phases: Mapped[str] = mapped_column(Text, default="[]")
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class _TaskColumns:
    seq: Mapped[int] = mapped_column(Integer)
    code: Mapped[str] = mapped_column(String(20))
    phase: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(200), default="")
    section_fr: Mapped[str | None] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(Text)
    title_fr: Mapped[str | None] = mapped_column(Text)
    team: Mapped[str | None] = mapped_column(String(60))
    owner: Mapped[str | None] = mapped_column(String(128))
    kind: Mapped[str] = mapped_column(String(12), default="manual")       # manual | check | job | decision
    minutes: Mapped[int] = mapped_column(Integer, default=0)
    after: Mapped[str | None] = mapped_column(String(400))
    status: Mapped[str] = mapped_column(String(12), default="todo")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    comments: Mapped[str | None] = mapped_column(Text)
    application: Mapped[str | None] = mapped_column(String(120))         # the system it touches (JDE, Excel…)
    referent: Mapped[str | None] = mapped_column(String(200))            # who validates it
    contributors: Mapped[str | None] = mapped_column(String(400))        # who works on it beside the owner
    entity: Mapped[str | None] = mapped_column(String(120))              # the company / entity concerned
    file: Mapped[str | None] = mapped_column(Text)                       # a setup file or script it uses


class CutoverTask(_TaskColumns, Base):
    __tablename__ = "ly2_cutover_task"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(_PK, index=True)
    due: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CutoverRun(Base):
    __tablename__ = "ly2_cutover_run"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(_PK, index=True)
    kind: Mapped[str] = mapped_column(String(12), default="rehearsal")   # rehearsal | golive
    name: Mapped[str] = mapped_column(String(200))
    target: Mapped[str | None] = mapped_column(String(120))
    state: Mapped[str] = mapped_column(String(12), default="running")    # running | done | cancelled
    t0: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_by: Mapped[str | None] = mapped_column(String(128))
    notes: Mapped[str | None] = mapped_column(Text)


class CutoverRunTask(_TaskColumns, Base):
    __tablename__ = "ly2_cutover_run_task"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(_PK, index=True)
    task_id: Mapped[int | None] = mapped_column(_PK)
    by: Mapped[str | None] = mapped_column(String(128))


class CutoverResource(Base):
    """A person of a plan's project (:mod:`liberty.cutover.resources`): its name unique in the plan whatever its case
    (checked by the store), the Liberty user it is when it is one."""

    __tablename__ = "ly2_cutover_resource"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(_PK, index=True)
    name: Mapped[str] = mapped_column(String(128))
    organisation: Mapped[str | None] = mapped_column(String(120))
    role: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(60))
    username: Mapped[str | None] = mapped_column(String(128))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CutoverEvent(Base):
    __tablename__ = "ly2_cutover_event"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(_PK, index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    user: Mapped[str | None] = mapped_column(String(128))
    code: Mapped[str | None] = mapped_column(String(20))
    event: Mapped[str] = mapped_column(String(20))      # a status | note | notified | run_started | run_ended
    detail: Mapped[str | None] = mapped_column(Text)


_TASK_FIELDS = ("seq", "code", "phase", "section", "section_fr", "title", "title_fr", "team", "owner", "kind", "minutes", "after",
                "status", "started_at", "finished_at", "comments", *e.DETAILS)


def _plan_row(r: Any) -> dict[str, Any]:
    return {"id": r["id"], "app": r["app"], "environment": r["environment"], "name": r["name"], "template": r["template"], "state": r["state"],
            "t0": e.iso(r["t0"]), "end_by": e.iso(r["end_by"]), "phases": json.loads(r["phases"] or "[]"), "notes": r["notes"],
            "created_by": r["created_by"], "created_at": e.iso(r["created_at"]), "updated_at": e.iso(r["updated_at"])}


def _task_row(r: Any, extra: tuple[str, ...] = ("due",)) -> dict[str, Any]:
    out = {"id": r["id"], **{k: r[k] for k in _TASK_FIELDS}}
    out["after"] = out["after"] or ""
    for k in ("started_at", "finished_at", *(x for x in extra if x == "due")):
        out[k] = e.iso(r[k])
    for k in extra:
        if k != "due":
            out[k] = r[k]
    return out


def _resource_row(r: Any) -> dict[str, Any]:
    return {"id": r["id"], **{k: r[k] for k in res.FIELDS}, "created_at": e.iso(r["created_at"]), "updated_at": e.iso(r["updated_at"])}


def _run_row(r: Any) -> dict[str, Any]:
    return {"id": r["id"], "plan_id": r["plan_id"], "kind": r["kind"], "name": r["name"], "target": r["target"], "state": r["state"],
            "t0": e.iso(r["t0"]), "ended_at": e.iso(r["ended_at"]), "started_by": r["started_by"], "notes": r["notes"]}


class CutoverStore:
    """The plans and runs of every application, on one pool."""

    def __init__(self, pools: PoolRegistry, pool_name: str = "default", templates: Any = None) -> None:
        self._pools = pools
        self._pool_name = pool_name
        from liberty.cutover.templates import template_of
        self._template_of = templates or template_of

    @property
    def pool_name(self) -> str:
        return self._pool_name

    def rebind(self, pools: PoolRegistry) -> None:
        self._pools = pools

    def _engine(self) -> Any:
        return self._pools.engine(self._pool_name)

    async def create_schema(self) -> list[SchemaChange]:
        async with self._engine().begin() as conn:
            return await conn.run_sync(sync_tables, Base.metadata)

    # ── reading ─────────────────────────────────────────────────────────────────────────────────
    async def _plan(self, conn: Any, app: str, env: str, plan_id: int) -> dict[str, Any]:
        r = (await conn.execute(select(CutoverPlan.__table__).where(CutoverPlan.id == int(plan_id), CutoverPlan.app == app,
                                                                    CutoverPlan.environment == env))).mappings().first()
        if not r:
            raise LookupError(f"no plan {plan_id} in this application and environment")
        return _plan_row(r)

    async def _tasks(self, conn: Any, plan_id: int) -> list[dict[str, Any]]:
        rows = (await conn.execute(select(CutoverTask.__table__).where(CutoverTask.plan_id == int(plan_id))
                                   .order_by(CutoverTask.seq, CutoverTask.id))).mappings().all()
        return [_task_row(r) for r in rows]

    async def _resources(self, conn: Any, plan_id: int) -> list[dict[str, Any]]:
        rows = (await conn.execute(select(CutoverResource.__table__).where(CutoverResource.plan_id == int(plan_id)))).mappings().all()
        return sorted((_resource_row(r) for r in rows), key=lambda r: (res.key(r["name"]), r["id"]))

    async def _run(self, conn: Any, app: str, env: str, run_id: int) -> tuple[dict[str, Any], dict[str, Any]]:
        r = (await conn.execute(select(CutoverRun.__table__).where(CutoverRun.id == int(run_id)))).mappings().first()
        if not r:
            raise LookupError(f"no run {run_id}")
        return _run_row(r), await self._plan(conn, app, env, r["plan_id"])

    async def _run_tasks(self, conn: Any, run_id: int) -> list[dict[str, Any]]:
        rows = (await conn.execute(select(CutoverRunTask.__table__).where(CutoverRunTask.run_id == int(run_id))
                                   .order_by(CutoverRunTask.seq, CutoverRunTask.id))).mappings().all()
        return [_task_row(r, extra=("task_id", "by")) for r in rows]

    async def _event(self, conn: Any, run_id: int, user: str | None, event: str, code: str | None = None, detail: str | None = None) -> None:
        await conn.execute(CutoverEvent.__table__.insert().values(run_id=int(run_id), at=e.utcnow(), user=user, code=code, event=event, detail=detail))

    async def _touch(self, conn: Any, plan_id: int) -> None:
        await conn.execute(update(CutoverPlan).where(CutoverPlan.id == int(plan_id)).values(updated_at=e.utcnow()))

    # ── plans ───────────────────────────────────────────────────────────────────────────────────
    async def plans(self, app: str, env: str) -> list[dict[str, Any]]:
        """The plans of an application and environment, the latest T0 first, with their tasks counted."""
        async with self._engine().connect() as c:
            plans = [_plan_row(r) for r in (await c.execute(select(CutoverPlan.__table__).where(CutoverPlan.app == app, CutoverPlan.environment == env)
                                                             .order_by(CutoverPlan.t0.desc().nullslast(), CutoverPlan.id.desc()))).mappings().all()]
            counts = (await c.execute(select(CutoverTask.plan_id, CutoverTask.status, func.count())
                                      .where(CutoverTask.plan_id.in_([p["id"] for p in plans] or [0]))
                                      .group_by(CutoverTask.plan_id, CutoverTask.status))).all()
        per: dict[int, dict[str, int]] = {}
        for plan_id, status, n in counts:
            per.setdefault(plan_id, {})[status] = int(n)
        for p in plans:
            s = per.get(p["id"], {})
            p["tasks"] = sum(s.values())
            p["done"] = sum(n for k, n in s.items() if k in e.CLOSED)
            p["review"] = s.get("review", 0) + s.get("failed", 0)
        return plans

    async def create(self, app: str, env: str, user: str | None, *, name: str, template_id: str = "", t0: Any = None, end_by: Any = None) -> int:
        name = (name or "").strip()
        if not name:
            raise ValueError("a plan needs a name")
        start, stop = e.when(t0), e.when(end_by)
        if start and stop and stop <= start:
            raise ValueError("the go-live must end after it starts")
        if template_id:
            t = self._template_of(app, template_id)
            if not t:
                raise ValueError(f"no template {template_id!r} for {app}")
            phases = [{"label": e.text_in(p, "en"), "fr": e.text_in(p, "fr"), "when": p.get("when") if p.get("when") in e.WHEN else "window"}
                      for p in t.get("phases") or []]
            tasks = e.tasks_from_template(t, start)
        else:
            phases = [{"label": "Preparation", "fr": "Préparation", "when": "before"}, {"label": "Cutover", "fr": "Bascule", "when": "window"},
                      {"label": "Hypercare", "fr": "Hypercare", "when": "after"}]
            tasks = []
        now = e.utcnow()
        async with self._engine().begin() as c:
            plan_id = (await c.execute(CutoverPlan.__table__.insert().values(
                app=app, environment=env, name=name[:200], template=template_id or None, state="draft", t0=start, end_by=stop,
                phases=json.dumps(phases, ensure_ascii=False), created_by=user, created_at=now, updated_at=now).returning(CutoverPlan.id))).scalar_one()
            if tasks:
                await c.execute(CutoverTask.__table__.insert(), [
                    {"plan_id": plan_id, "seq": (i + 1) * 10, "code": t["code"], "phase": t["phase"], "section": t["section"][:200],
                     "section_fr": (t["section_fr"] or "")[:200], "title": t["title"], "title_fr": t["title_fr"], "team": t["team"], "owner": None,
                     "kind": t["kind"], "minutes": t["minutes"], "after": t["after"] or None, "due": t["due"], "status": "todo", "comments": None,
                     **e.details_of(t)}
                    for i, t in enumerate(tasks)])
        return plan_id

    async def import_plan(self, app: str, env: str, user: str | None, plan: dict[str, Any], tasks: list[dict[str, Any]]) -> int:
        """A NEW plan of *app* in *env* from a file's plan and tasks (:func:`liberty.cutover.transfer.plan_from_file`,
        already checked): one transaction, in the file's order, with its resources (``plan["resources"]``, a file
        without them: none). When its tasks were started or finished is not known."""
        if plan.get("app") != app:
            raise ValueError(f"the file holds a plan of the application {plan.get('app')!r}, not of {app!r}")
        now = e.utcnow()
        async with self._engine().begin() as c:
            plan_id = (await c.execute(CutoverPlan.__table__.insert().values(
                app=app, environment=env, name=str(plan["name"])[:200], template=plan.get("template") or None, state="draft",
                t0=plan.get("t0"), end_by=plan.get("end_by"), phases=json.dumps(plan["phases"], ensure_ascii=False), notes=plan.get("notes"),
                created_by=user, created_at=now, updated_at=now).returning(CutoverPlan.id))).scalar_one()
            if tasks:
                await c.execute(CutoverTask.__table__.insert(), [
                    {"plan_id": plan_id, "seq": (i + 1) * 10, "code": t["code"], "phase": t["phase"], "section": (t["section"] or "")[:200],
                     "section_fr": (t["section_fr"] or "")[:200] or None, "title": t["title"], "title_fr": t["title_fr"], "team": t["team"],
                     "owner": t["owner"], "kind": t["kind"], "minutes": t["minutes"], "after": t["after"] or None, "due": t["due"],
                     "status": t["status"], "started_at": None, "finished_at": None, "comments": t["comments"], **e.details_of(t)}
                    for i, t in enumerate(tasks)])
            if plan.get("resources"):
                await c.execute(CutoverResource.__table__.insert(), [
                    {"plan_id": plan_id, **{k: r.get(k) for k in res.FIELDS}, "created_at": now, "updated_at": now} for r in plan["resources"]])
        return plan_id

    async def plan(self, app: str, env: str, plan_id: int) -> dict[str, Any]:
        """A plan whole: its phases, its tasks with the window's timeline, where it stands."""
        async with self._engine().connect() as c:
            plan = await self._plan(c, app, env, plan_id)
            tasks = await self._tasks(c, plan_id)
            resources = await self._resources(c, plan_id)
        e.with_languages(plan, tasks, self._template_of(app, plan.get("template")))
        timeline = e.schedule(e.when(plan["t0"]), e.when(plan["end_by"]), plan["phases"], tasks)
        for t in tasks:
            t["timeline"] = timeline["tasks"].get(t["code"])
        return {"plan": plan, "tasks": tasks, "phases": timeline["phases"], "summary": timeline["summary"], "progress": e.progress(tasks),
                "teams": sorted({t["team"] for t in tasks if t.get("team")}), "resources": resources}

    async def save_plan(self, app: str, env: str, plan_id: int, values: dict[str, Any]) -> None:
        """Change a plan's name, T0, end, state, notes, phases (as many or more: a phase goes with its tasks, not here).
        T0 moved alone moves the end and the due dates with it."""
        async with self._engine().begin() as c:
            plan = await self._plan(c, app, env, plan_id)
            out: dict[str, Any] = {"updated_at": e.utcnow()}
            if str(values.get("name") or "").strip():
                out["name"] = str(values["name"]).strip()[:200]
            if values.get("state"):
                if values["state"] not in e.STATES:
                    raise ValueError(f"unknown state {values['state']!r}")
                out["state"] = values["state"]
            if values.get("notes") is not None:
                out["notes"] = values["notes"]
            if values.get("phases"):
                new = [{"label": str(p.get("label") or "").strip()[:120], "fr": str(p.get("fr") or p.get("label") or "").strip()[:120],
                        "when": p.get("when") if p.get("when") in e.WHEN else "window"} for p in values["phases"]]
                if len(new) < len(plan["phases"]):
                    raise ValueError("a phase is removed with its tasks, not here")
                out["phases"] = json.dumps(new, ensure_ascii=False)
            old_t0 = e.when(plan["t0"])
            if values.get("t0"):
                out["t0"] = e.when(values["t0"])
            if values.get("end_by"):
                out["end_by"] = e.when(values["end_by"])
            elif out.get("t0") and old_t0 and plan["end_by"]:
                out["end_by"] = e.when(plan["end_by"]) + (out["t0"] - old_t0)
            stop = out.get("end_by", e.when(plan["end_by"]))
            if out.get("t0") and stop and stop <= out["t0"]:
                raise ValueError("the go-live must end after it starts")
            await c.execute(update(CutoverPlan).where(CutoverPlan.id == int(plan_id)).values(**out))
            if old_t0 and out.get("t0") and out["t0"] != old_t0:
                shift = out["t0"] - old_t0
                for t in await self._tasks(c, plan_id):
                    if t["due"]:
                        await c.execute(update(CutoverTask).where(CutoverTask.id == t["id"]).values(due=e.when(t["due"]) + shift))

    async def delete_plan(self, app: str, env: str, plan_id: int) -> None:
        async with self._engine().begin() as c:
            await self._plan(c, app, env, plan_id)
            runs = [r for (r,) in (await c.execute(select(CutoverRun.id).where(CutoverRun.plan_id == int(plan_id)))).all()]
            if runs:
                await c.execute(delete(CutoverEvent).where(CutoverEvent.run_id.in_(runs)))
                await c.execute(delete(CutoverRunTask).where(CutoverRunTask.run_id.in_(runs)))
                await c.execute(delete(CutoverRun).where(CutoverRun.id.in_(runs)))
            await c.execute(delete(CutoverTask).where(CutoverTask.plan_id == int(plan_id)))
            await c.execute(delete(CutoverResource).where(CutoverResource.plan_id == int(plan_id)))
            await c.execute(delete(CutoverPlan).where(CutoverPlan.id == int(plan_id)))

    # ── tasks ───────────────────────────────────────────────────────────────────────────────────
    async def save_task(self, app: str, env: str, plan_id: int, t: dict[str, Any]) -> int:
        """Add (no ``id``: at the end of its section) or change a task. Its ``after`` must name tasks of the plan."""
        async with self._engine().begin() as c:
            plan = await self._plan(c, app, env, plan_id)
            tasks = await self._tasks(c, plan_id)
            phase = int(t.get("phase") or 0)
            if not 0 <= phase < len(plan["phases"]):
                raise ValueError("no such phase in the plan")
            title, title_fr = str(t.get("title") or "").strip(), str(t.get("title_fr") or "").strip()
            if not (title or title_fr):
                raise ValueError("a task needs what is to be done")
            section = str(t.get("section") or t.get("section_fr") or "").strip()[:200]
            codes = {x["code"] for x in tasks}
            unknown = [x for x in e.codes_of(t.get("after")) if x not in codes]
            if unknown:
                raise ValueError(f"no task {', '.join(unknown)} in the plan")
            after = ", ".join(x for x in e.codes_of(t.get("after")) if x != t.get("code"))
            status = t.get("status") or "todo"
            if status not in e.STATUSES:
                raise ValueError(f"unknown status {status!r}")
            values = {"phase": phase, "section": section, "section_fr": (str(t.get("section_fr") or "").strip()[:200] or section or None),
                      "title": title or title_fr, "title_fr": title_fr or title, "team": (str(t.get("team") or "").strip() or None),
                      "owner": (str(t.get("owner") or "").strip() or None), "kind": t.get("kind") if t.get("kind") in e.KINDS else "manual",
                      "minutes": max(int(t.get("minutes") or 0), 0), "after": after or None, "due": e.when(t.get("due")), "comments": t.get("comments") or None,
                      **e.details_of(t)}
            if t.get("id"):
                old = next((x for x in tasks if x["id"] == int(t["id"])), None)
                if old is None:
                    raise ValueError("no such task in the plan")
                values.update(e.status_times(old, status))
                await c.execute(update(CutoverTask).where(CutoverTask.id == old["id"]).values(**values))
                task_id = old["id"]
            else:
                same = [x for x in tasks if x["phase"] == phase and x["section"] == values["section"]] or [x for x in tasks if x["phase"] <= phase]
                seq = (max(x["seq"] for x in same) + 1) if same else 1
                for x in tasks:
                    if x["seq"] >= seq:
                        await c.execute(update(CutoverTask).where(CutoverTask.id == x["id"]).values(seq=x["seq"] + 10))
                values.update(e.status_times({}, status))
                task_id = (await c.execute(CutoverTask.__table__.insert().values(
                    plan_id=int(plan_id), seq=seq, code=e.next_code(tasks, phase, values["section"]), **values).returning(CutoverTask.id))).scalar_one()
            await self._touch(c, plan_id)
        return task_id

    async def set_status(self, app: str, env: str, plan_id: int, task_id: int, status: str, comments: str | None = None) -> None:
        if status not in e.STATUSES:
            raise ValueError(f"unknown status {status!r}")
        async with self._engine().begin() as c:
            await self._plan(c, app, env, plan_id)
            old = next((x for x in await self._tasks(c, plan_id) if x["id"] == int(task_id)), None)
            if old is None:
                raise ValueError("no such task in the plan")
            values = e.status_times(old, status)
            if comments is not None:
                values["comments"] = comments or None
            await c.execute(update(CutoverTask).where(CutoverTask.id == old["id"]).values(**values))
            await self._touch(c, plan_id)

    async def apply_runbook(self, app: str, env: str, plan_id: int, meta: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
        """A filled Excel runbook's values into the plan (:func:`liberty.cutover.runbook_import.read_runbook`), in one
        transaction: the changes are worked out on the tasks as they are now, refused whole while a cell cannot be read
        (a status, a date, a duration, a code twice), each field checked and trimmed to its column. The tasks the
        workbook does not list, and its codes the plan does not hold, are left out. Returns what
        :func:`~liberty.cutover.runbook_import.changes` answered."""
        from liberty.cutover import runbook_import as ri
        async with self._engine().begin() as c:
            await self._plan(c, app, env, plan_id)
            tasks = await self._tasks(c, plan_id)
            result = ri.changes(tasks, rows, meta)
            if result["blocking"]:
                raise ValueError(ri.blocking_message(result["problems"]))
            per: dict[str, dict[str, Any]] = {}
            for ch in result["changes"]:
                per.setdefault(ch["code"], {})[ch["field"]] = ch["after"]
            ids = {t["code"]: t["id"] for t in tasks}
            for code, values in per.items():
                await c.execute(update(CutoverTask).where(CutoverTask.id == ids[code]).values(**ri.stored_values(values)))
            if per:
                await self._touch(c, plan_id)
        return result

    async def delete_task(self, app: str, env: str, plan_id: int, task_id: int) -> None:
        """Remove a task; the tasks that waited for it wait for what it waited for."""
        async with self._engine().begin() as c:
            await self._plan(c, app, env, plan_id)
            tasks = await self._tasks(c, plan_id)
            gone = next((x for x in tasks if x["id"] == int(task_id)), None)
            if gone is None:
                raise ValueError("no such task in the plan")
            for x in tasks:
                waits = e.codes_of(x["after"])
                if gone["code"] in waits:
                    kept = [w for w in waits if w != gone["code"]] + [w for w in e.codes_of(gone["after"]) if w not in waits]
                    await c.execute(update(CutoverTask).where(CutoverTask.id == x["id"]).values(after=", ".join(kept) or None))
            await c.execute(delete(CutoverTask).where(CutoverTask.id == gone["id"]))
            await self._touch(c, plan_id)

    # ── resources: the project's people ─────────────────────────────────────────────────────────
    async def resources(self, app: str, env: str, plan_id: int) -> dict[str, Any]:
        """A plan's resources (by name) with its tasks — what the routes count the uses on."""
        async with self._engine().connect() as c:
            await self._plan(c, app, env, plan_id)
            return {"resources": await self._resources(c, plan_id), "tasks": await self._tasks(c, plan_id)}

    async def save_resource(self, app: str, env: str, plan_id: int, values: dict[str, Any]) -> dict[str, Any]:
        """Add (no ``id``) or change a resource (:func:`liberty.cutover.resources.clean`): its name unique in the plan
        whatever its case, a Liberty user linked to one resource of the plan at most. A resource renamed is renamed in
        every task of the plan — owner, referent, each name among the contributors — in the same transaction. Returns
        ``{id, renamed}`` (the tasks changed)."""
        r = res.clean(values)
        now = e.utcnow()
        async with self._engine().begin() as c:
            await self._plan(c, app, env, plan_id)
            others = await self._resources(c, plan_id)
            rid = int(values["id"]) if values.get("id") else None
            old = next((x for x in others if x["id"] == rid), None) if rid else None
            if rid and old is None:
                raise LookupError(f"no resource {rid} in the plan")
            others = [x for x in others if x["id"] != rid]
            if any(res.key(x["name"]) == res.key(r["name"]) for x in others):
                raise ValueError(f"the plan already has a resource named {r['name']}")
            if r["username"] and any(res.key(x["username"]) == res.key(r["username"]) for x in others):
                taken = next(x["name"] for x in others if res.key(x["username"]) == res.key(r["username"]))
                raise ValueError(f"the user {r['username']} is already linked to {taken}")
            renamed = 0
            if old is None:
                rid = (await c.execute(CutoverResource.__table__.insert().values(
                    plan_id=int(plan_id), **r, created_at=now, updated_at=now).returning(CutoverResource.id))).scalar_one()
            else:
                await c.execute(update(CutoverResource).where(CutoverResource.id == rid).values(**r, updated_at=now))
                if old["name"] != r["name"]:
                    for t in await self._tasks(c, plan_id):
                        changed = res.renamed(t, old["name"], r["name"])
                        if changed:
                            await c.execute(update(CutoverTask).where(CutoverTask.id == t["id"]).values(**changed))
                            renamed += 1
            await self._touch(c, plan_id)
        return {"id": rid, "renamed": renamed}

    async def delete_resource(self, app: str, env: str, plan_id: int, resource_id: int, *, force: bool = False) -> dict[str, Any]:
        """Remove a resource. Used by tasks, only with *force* — the tasks' texts stay as they are. Returns
        ``{deleted, tasks}`` (the tasks naming it); ``{deleted: None, tasks}`` when it is used and *force* is not given."""
        async with self._engine().begin() as c:
            await self._plan(c, app, env, plan_id)
            gone = next((x for x in await self._resources(c, plan_id) if x["id"] == int(resource_id)), None)
            if gone is None:
                raise LookupError(f"no resource {resource_id} in the plan")
            used = len(res.uses(await self._tasks(c, plan_id), gone["name"])["tasks"])
            if used and not force:
                return {"deleted": None, "tasks": used}
            await c.execute(delete(CutoverResource).where(CutoverResource.id == gone["id"]))
            await self._touch(c, plan_id)
        return {"deleted": gone["id"], "tasks": used}

    async def take_from_tasks(self, app: str, env: str, plan_id: int, users: list[dict[str, Any]], *, apply: bool = False) -> dict[str, Any]:
        """The names the plan's tasks hold (owner, referent, contributors) that are not resources yet — made resources
        with *apply*, each linked to the Liberty user it is (its user name, display name or e-mail —
        :func:`liberty.cutover.resources.user_for`; *users* = ``{username, name, email}``) unless that user is linked
        already. Returns ``{names, created, linked}``."""
        async with self._engine().begin() as c:
            await self._plan(c, app, env, plan_id)
            known = await self._resources(c, plan_id)
            names = res.new_names(await self._tasks(c, plan_id), known)
            linked = 0
            if apply and names:
                now = e.utcnow()
                taken = {res.key(x["username"]) for x in known if x.get("username")}
                rows = []
                for n in names:
                    user = res.user_for(n, users)
                    if user and res.key(user) in taken:
                        user = None
                    if user:
                        taken.add(res.key(user))
                        linked += 1
                    rows.append({"plan_id": int(plan_id), **dict.fromkeys(res.FIELDS), "name": n, "username": user, "created_at": now, "updated_at": now})
                await c.execute(CutoverResource.__table__.insert(), rows)
                await self._touch(c, plan_id)
        return {"names": names, "created": len(names) if apply else 0, "linked": linked}

    # ── runs ────────────────────────────────────────────────────────────────────────────────────
    async def run_start(self, app: str, env: str, user: str | None, plan_id: int, *, kind: str = "rehearsal", name: str = "", target: str = "", t0: Any = None) -> int:
        """Start a run (a rehearsal, the go-live) on *target*, its T0 now or *t0*: the plan's window tasks are copied."""
        if kind not in e.RUN_KINDS:
            raise ValueError(f"unknown run kind {kind!r}")
        async with self._engine().begin() as c:
            plan = await self._plan(c, app, env, plan_id)
            window = {i for i, p in enumerate(plan["phases"]) if p.get("when") == "window"}
            tasks = [t for t in await self._tasks(c, plan_id) if t["phase"] in window]
            if not tasks:
                raise ValueError("the plan has no task in its window to run")
            n = len((await c.execute(select(CutoverRun.id).where(CutoverRun.plan_id == int(plan_id)))).all())
            label = (name or "").strip() or ("Go-live" if kind == "golive" else f"Rehearsal {n + 1}")
            run_id = (await c.execute(CutoverRun.__table__.insert().values(
                plan_id=int(plan_id), kind=kind, name=label[:200], target=(target or "").strip()[:120] or None, state="running",
                t0=e.when(t0) or e.utcnow(), started_by=user).returning(CutoverRun.id))).scalar_one()
            await c.execute(CutoverRunTask.__table__.insert(), [
                {"run_id": run_id, "task_id": t["id"], **{k: t[k] for k in _TASK_FIELDS if k not in ("status", "started_at", "finished_at", "comments")},
                 "after": t["after"] or None, "status": "todo"} for t in tasks])
            await self._event(c, run_id, user, "run_started", detail=label)
            if kind == "golive" and plan["state"] in ("draft", "planned"):
                await c.execute(update(CutoverPlan).where(CutoverPlan.id == int(plan_id)).values(state="running", updated_at=e.utcnow()))
        return run_id

    async def runs(self, app: str, env: str, plan_id: int) -> list[dict[str, Any]]:
        async with self._engine().connect() as c:
            plan = await self._plan(c, app, env, plan_id)
            runs = [_run_row(r) for r in (await c.execute(select(CutoverRun.__table__).where(CutoverRun.plan_id == int(plan_id))
                                                           .order_by(CutoverRun.id.desc()))).mappings().all()]
            for r in runs:
                tasks = await self._run_tasks(c, r["id"])
                p = e.projection(e.when(r["t0"]), e.utcnow(), plan["phases"], tasks, e.when(r["ended_at"]))
                r.update(tasks=len(tasks), done=sum(1 for t in tasks if t["status"] in e.CLOSED), **{k: p[k] for k in ("elapsed", "planned", "expected", "behind")})
        return runs

    async def run(self, app: str, env: str, run_id: int) -> dict[str, Any]:
        """A run live: its tasks against the plan's timeline, what may start now, where it stands, its log."""
        async with self._engine().connect() as c:
            run, plan = await self._run(c, app, env, run_id)
            tasks = await self._run_tasks(c, run_id)
            events = (await c.execute(select(CutoverEvent.__table__).where(CutoverEvent.run_id == int(run_id))
                                      .order_by(CutoverEvent.at.desc(), CutoverEvent.id.desc()).limit(200))).mappings().all()
        t0, now = e.when(run["t0"]), e.utcnow()
        timeline = e.schedule(t0, None, plan["phases"], tasks)
        for t in tasks:
            t["timeline"] = timeline["tasks"].get(t["code"])
            t["actual"] = e.actual_minutes(t, now) if t["status"] != "todo" else None
        return {"run": run, "plan": {k: plan[k] for k in ("id", "name", "phases", "end_by", "t0")}, "tasks": tasks,
                "ready": e.ready(tasks, plan["phases"]), "progress": e.progress(tasks), "now": now.isoformat(),
                "projection": e.projection(t0, now, plan["phases"], tasks, e.when(run["ended_at"])),
                "allowed": e.minutes_between(e.when(plan["t0"]), e.when(plan["end_by"])),
                "events": [{"at": e.iso(x["at"]), "user": x["user"], "code": x["code"], "event": x["event"], "detail": x["detail"]} for x in events]}

    async def run_status(self, app: str, env: str, user: str | None, run_id: int, task_id: int, status: str, comments: str | None = None) -> dict[str, Any]:
        """Set a run task's status: who and when kept, the event written. Returns the tasks it frees (they may start now),
        with the plan and run, for the notifications."""
        if status not in e.STATUSES:
            raise ValueError(f"unknown status {status!r}")
        async with self._engine().begin() as c:
            run, plan = await self._run(c, app, env, run_id)
            if run["state"] != "running":
                raise ValueError("the run is over")
            tasks = await self._run_tasks(c, run_id)
            old = next((t for t in tasks if t["id"] == int(task_id)), None)
            if old is None:
                raise ValueError("no such task in the run")
            before = set(e.ready(tasks, plan["phases"]))
            values = e.status_times(old, status)
            if status != old["status"]:
                values["by"] = user                     # who did it: a comment alone leaves it as it is
            if comments is not None:
                values["comments"] = comments or None
            await c.execute(update(CutoverRunTask).where(CutoverRunTask.id == old["id"]).values(**values))
            if status != old["status"]:
                await self._event(c, run_id, user, status, old["code"], comments or None)
            elif comments is not None and comments != (old["comments"] or ""):
                await self._event(c, run_id, user, "note", old["code"], comments or None)
            old["status"] = status
            freed = [x for x in e.ready(tasks, plan["phases"]) if x not in before]
            resources = await self._resources(c, plan["id"]) if freed else []
        return {"id": old["id"], "status": status, "freed": freed, "plan": plan, "run": run, "tasks": tasks, "resources": resources}

    async def run_event(self, app: str, env: str, user: str | None, run_id: int, event: str, detail: str, code: str | None = None) -> None:
        """A line in the run's log: a note (``event = note``), who was notified (``notified``)…"""
        async with self._engine().begin() as c:
            await self._run(c, app, env, run_id)
            await self._event(c, run_id, user, event, code, detail)

    async def run_end(self, app: str, env: str, user: str | None, run_id: int, state: str) -> None:
        """End a run: done, or cancelled (a no-go, a rollback). A go-live done marks the plan done."""
        if state not in ("done", "cancelled"):
            raise ValueError(f"a run ends done or cancelled, not {state!r}")
        async with self._engine().begin() as c:
            run, plan = await self._run(c, app, env, run_id)
            await c.execute(update(CutoverRun).where(CutoverRun.id == run["id"]).values(state=state, ended_at=e.utcnow()))
            await self._event(c, run_id, user, "run_ended", None, state)
            if run["kind"] == "golive" and state == "done":
                await c.execute(update(CutoverPlan).where(CutoverPlan.id == plan["id"]).values(state="done", updated_at=e.utcnow()))

    async def run_delete(self, app: str, env: str, run_id: int) -> None:
        async with self._engine().begin() as c:
            run, _ = await self._run(c, app, env, run_id)
            await c.execute(delete(CutoverEvent).where(CutoverEvent.run_id == run["id"]))
            await c.execute(delete(CutoverRunTask).where(CutoverRunTask.run_id == run["id"]))
            await c.execute(delete(CutoverRun).where(CutoverRun.id == run["id"]))

    async def compare(self, app: str, env: str, plan_id: int) -> dict[str, Any]:
        """The plan against its runs: per window phase what the plan takes and what each run took; per run the tasks
        furthest over their plan, and the comments and log notes as lessons."""
        async with self._engine().connect() as c:
            plan = await self._plan(c, app, env, plan_id)
            tasks = await self._tasks(c, plan_id)
            runs = [_run_row(r) for r in (await c.execute(select(CutoverRun.__table__).where(CutoverRun.plan_id == int(plan_id))
                                                           .order_by(CutoverRun.id))).mappings().all()]
            per_run = {r["id"]: await self._run_tasks(c, r["id"]) for r in runs}
            notes: dict[int, list[dict[str, Any]]] = {}
            for x in (await c.execute(select(CutoverEvent.__table__).where(CutoverEvent.run_id.in_([r["id"] for r in runs] or [0]), CutoverEvent.event == "note")
                                      .order_by(CutoverEvent.at))).mappings().all():
                notes.setdefault(x["run_id"], []).append({"code": x["code"] or "", "comments": x["detail"]})
        planned = e.schedule(None, None, plan["phases"], tasks)
        now = e.utcnow()
        out_runs = []
        for r in runs:
            rt = per_run[r["id"]]
            over = sorted(({"code": t["code"], "title": t["title"], "title_fr": t["title_fr"], "planned": t["minutes"], "actual": e.actual_minutes(t, now)}
                           for t in rt if t["status"] in ("done", "failed") and e.actual_minutes(t, now) > t["minutes"]),
                          key=lambda x: x["planned"] - x["actual"])[:8]
            lessons = [{"code": t["code"], "comments": t["comments"]} for t in rt if (t.get("comments") or "").strip()] + [n for n in notes.get(r["id"], []) if not n["code"]]
            p = e.projection(e.when(r["t0"]), now, plan["phases"], rt, e.when(r["ended_at"]))
            out_runs.append({**r, "phases": {str(k): v for k, v in e.phase_spans(rt).items()}, "over": over, "lessons": lessons,
                             "total": p["elapsed"] if r["state"] != "running" else p["expected"], "done": sum(1 for t in rt if t["status"] in e.CLOSED), "tasks": len(rt)})
        return {"planned": planned["summary"]["minutes"], "phases": [{"phase": i, "planned": sp["end"] - sp["start"]} for i, sp in sorted(planned["phases"].items())],
                "runs": out_runs, "allowed": e.minutes_between(e.when(plan["t0"]), e.when(plan["end_by"]))}

    async def take_durations(self, app: str, env: str, plan_id: int, run_id: int) -> int:
        """The plan takes a run's real durations: each task done in it (by code) gets what it took, rounded up to 5
        minutes (5 at least). Returns how many tasks changed."""
        now = e.utcnow()
        async with self._engine().begin() as c:
            _, plan = await self._run(c, app, env, run_id)
            if plan["id"] != int(plan_id):
                raise ValueError("the run is not one of this plan")
            actual = {t["code"]: e.actual_minutes(t, now) for t in await self._run_tasks(c, run_id) if t["status"] == "done"}
            changed = 0
            for t in await self._tasks(c, plan_id):
                if t["code"] in actual:
                    minutes = max(5, -(-actual[t["code"]] // 5) * 5)
                    if minutes != t["minutes"]:
                        await c.execute(update(CutoverTask).where(CutoverTask.id == t["id"]).values(minutes=minutes))
                        changed += 1
            await self._touch(c, plan_id)
        return changed



