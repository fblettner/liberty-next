"""A superuser's approval of the job steps that reach the server.

Whoever holds ``nomaflow:edit`` may write jobs. Some steps amount to control of the server — a ``python`` step runs a
function in the server's process with the arguments the job gives it; a ``file_load`` that reads a folder of the
server outside the jobs' work area moves files there. A job holding one of them (:func:`needs_approval`) runs only
once a superuser has approved exactly those steps:

* the approval is bound to a **digest** of those steps (:func:`approval_digest`: their kind and whole definition,
  normalised — ``enabled`` left out, a run may switch a step on anyway); changing one of them asks for approval again,
  changing the job's other steps (SQL, notify…) does not;
* a job saved by a **superuser** is approved at once (the save route records it with his name);
* the jobs the **applications deliver** are trusted as delivered: a job whose digest is the one of the same job in the
  last shipment (``<config>/.bundled/plugins/<plugin>/jobs.toml``) counts as approved, and so do the **framework's
  built-in** jobs (:mod:`liberty.jobs.builtin`) — until one of their steps is changed;
* the approvals live in ``ly2_job_approval`` on the nomaflow database (:class:`liberty.jobs.models.JobApproval`),
  never in the configuration: no edit of ``jobs.toml`` can approve a job.

Until then the job does not run — by hand, from a menu, from the assistant, from another job (``call_job``), as an
application's install job or on a schedule (the scheduler records the fire as not run, with the reason): the runner
asks :meth:`JobApprovals.refusal` before it creates a run (:class:`JobNotApproved`).

The first time the table is read (an installation upgraded to 7.0.108), the jobs in place are taken as approved —
they ran already; from then on a change asks for approval.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

from liberty.jobs.schema import Job, Step, StepType

_log = logging.getLogger(__name__)

#: The row marking that the jobs in place when approvals came were taken as approved.
SEEDED_MARK = "*"
#: Who "approved" the jobs in place when approvals came.
SEEDED_BY = "(in place before approvals)"


class JobNotApproved(RuntimeError):
    """A run refused: the job holds steps a superuser has not approved (the message names them)."""

    def __init__(self, job_id: str, reason: str) -> None:
        super().__init__(reason)
        self.job_id = job_id
        self.reason = reason


def _inside(raw: str, area: Path | None) -> bool:
    """Whether the path *raw* lies in the work area *area* (a path that cannot be told — none, a template — is not)."""
    if area is None or not raw or "${" in raw:
        return False
    try:
        p = Path(raw).expanduser().resolve()
        root = area.expanduser().resolve()
    except (OSError, RuntimeError):
        return False
    return p == root or root in p.parents


#: The steps that read or write a database: one on a protected pool (Liberty's own stores — liberty.protected) needs
#: an approval, as a statement there may make anybody a superuser.
_DATABASE_STEPS = frozenset({StepType.SQL_QUERY, StepType.SQL_COPY, StepType.FILE_LOAD, StepType.FILE_EXPORT,
                             StepType.INTERFACE, StepType.LDAP_SYNC})


def needs_approval(step: Step, *, work_area: Path | None = None, protected: Callable[[Step], bool] | None = None) -> bool:
    """Whether *step* needs a superuser's approval — the one place that says which steps do. *work_area*: the jobs'
    work area (``[jobs] files_dir``), the folder a ``file_load`` may read without one. *protected*: whether a step
    reads or writes a protected pool (:func:`liberty.protected.step_touches_protected`, bound to the running
    installation) — such a SQL / copy / file / interface step needs one too."""
    kind = step.type
    if kind is StepType.PYTHON:                      # a function run in the server's process
        return True
    if kind is StepType.FILE_LOAD and any(not _inside(p, work_area) for p in (step.path, step.watch_dir) if p):
        return True                                  # a server folder outside the work area, its files moved
    if kind in _DATABASE_STEPS and protected is not None:
        try:
            return bool(protected(step))
        except Exception:  # noqa: BLE001 — what cannot be told is asked: approval
            return True
    return False


def step_definition(step: Step) -> dict[str, Any]:
    """The step as the digest reads it: its whole definition, defaults left out (a field a later version adds with
    a default does not change it), ``enabled`` left out."""
    return step.model_dump(mode="json", by_alias=True, exclude_defaults=True, exclude={"enabled"})


def steps_needing_approval(job: Job, *, work_area: Path | None = None, protected: Callable[[Step], bool] | None = None) -> list[Step]:
    return [s for s in job.steps if needs_approval(s, work_area=work_area, protected=protected)]


def approval_digest(job: Job, *, work_area: Path | None = None, protected: Callable[[Step], bool] | None = None) -> str | None:
    """The sha-256 of the steps of *job* that need approval, in their order — None when it has none."""
    steps = steps_needing_approval(job, work_area=work_area, protected=protected)
    if not steps:
        return None
    text = json.dumps([step_definition(s) for s in steps], sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def steps_to_approve(job: Job, *, work_area: Path | None = None, protected: Callable[[Step], bool] | None = None) -> list[dict[str, Any]]:
    """What a superuser approves: each step's name, kind, function and arguments (a python step), folders (a
    file_load), and its whole definition."""
    out: list[dict[str, Any]] = []
    for s in steps_needing_approval(job, work_area=work_area, protected=protected):
        row: dict[str, Any] = {"name": s.name, "type": s.type.value, "definition": step_definition(s)}
        if s.type is StepType.PYTHON:
            row["callable"] = s.callable
            row["op_kwargs"] = dict(s.op_kwargs)
            if job.params:
                row["job_params"] = dict(job.params)        # merged under its arguments at run time
        if s.path:
            row["path"] = s.path
        if s.watch_dir:
            row["watch_dir"] = s.watch_dir
        out.append(row)
    return out


@dataclass
class _Row:
    digest: str | None = None
    approved_by: str | None = None
    approved_at: datetime | None = None
    changed_digest: str | None = None
    changed_by: str | None = None
    changed_at: datetime | None = None


def _iso(d: datetime | None) -> str | None:
    return d.isoformat() if d is not None else None


class JobApprovals:
    """The approvals of this installation: the rows of ``ly2_job_approval`` (kept in memory once read — one server
    process, as the scheduler), and the trusted digests of the delivered and built-in jobs."""

    def __init__(self, db: Any, *, work_area: Path | None = None, protected: Callable[[Step], bool] | None = None) -> None:
        self._db = db
        self.work_area = work_area
        # whether a step reads or writes a protected pool (liberty.protected, bound to the running installation)
        self.protected = protected
        self._rows: dict[str, _Row] = {}
        # job id → (digest, "delivered" | "framework")
        self._trusted: dict[str, tuple[str, str]] = {}

    # ── what is trusted without a row ────────────────────────────────────────────────────────────
    def set_trusted(self, *, builtins: Iterable[Job] = (), delivered: Iterable[Job] = ()) -> None:
        trusted: dict[str, tuple[str, str]] = {}
        for source, jobs in (("delivered", delivered), ("framework", builtins)):
            for j in jobs:
                d = self.digest(j)
                if d is not None:
                    trusted[j.id] = (d, source)
        self._trusted = trusted

    def trust_from(self, settings: Any) -> None:
        """The built-in jobs, the last shipment's jobs and the jobs of the packages imported here of *settings*'
        installation. A shipment that cannot be read trusts nothing of it (its jobs then need an approval) — said in
        the log."""
        from liberty.jobs.builtin import builtin_jobs

        delivered: list[Job] = []
        try:
            from liberty.jobs.applications import shipped_jobs_path
            from liberty.jobs.registry import load_jobs

            shipped = shipped_jobs_path(settings)
            if shipped.is_file():
                delivered = load_jobs(shipped).jobs()
        except Exception as exc:  # noqa: BLE001 — a broken snapshot must not stop nomaflow
            _log.warning("nomaflow.approval: the last shipment's jobs cannot be read (%s) — none is trusted as delivered", exc)
        # the jobs of the packages a superuser imported (liberty.app_package: <config>/.bundled/apps/<app>/config/jobs.toml)
        # are delivered by them: trusted as they came, a later edit needs an approval like any delivered job's
        try:
            from liberty.app_package import APPS_SNAPSHOT, CONFIG_DIR, JOBS_FILE
            from liberty.config_merge import BUNDLED_DIR
            from liberty.jobs.applications import config_dir
            from liberty.jobs.registry import load_jobs

            for path in sorted((config_dir(settings) / BUNDLED_DIR / APPS_SNAPSHOT).glob(f"*/{CONFIG_DIR}/{JOBS_FILE}")):
                try:
                    delivered += load_jobs(path).jobs()
                except Exception as exc:  # noqa: BLE001 — that package's jobs then need an approval
                    _log.warning("nomaflow.approval: the jobs of the package %s cannot be read (%s)", path.parent.parent.name, exc)
        except Exception as exc:  # noqa: BLE001
            _log.warning("nomaflow.approval: the imported packages' jobs are not trusted (%s)", exc)
        self.set_trusted(builtins=builtin_jobs(settings), delivered=delivered)

    def digest(self, job: Job) -> str | None:
        return approval_digest(job, work_area=self.work_area, protected=self.protected)

    # ── the rows ─────────────────────────────────────────────────────────────────────────────────
    async def load(self, jobs: Iterable[Job] = ()) -> None:
        """Read the rows. The first time ever (no mark), the *jobs* in place are taken as approved."""
        from sqlalchemy import select

        from liberty.jobs.models import JobApproval

        async with self._db.session() as s:
            rows = (await s.execute(select(JobApproval))).scalars().all()
        self._rows = {r.job_id: _Row(r.digest, r.approved_by, r.approved_at, r.changed_digest, r.changed_by, r.changed_at)
                      for r in rows}
        if SEEDED_MARK in self._rows:
            return
        now = datetime.now(timezone.utc)
        seeded: list[str] = []
        async with self._db.session() as s:
            for job in jobs:
                d = self.digest(job)
                if d is None or self._approved(job.id, d):
                    continue
                row = await s.get(JobApproval, job.id)
                if row is None:
                    row = JobApproval(job_id=job.id)
                    s.add(row)
                row.digest, row.approved_by, row.approved_at = d, SEEDED_BY, now
                self._rows[job.id] = _Row(d, SEEDED_BY, now, row.changed_digest, row.changed_by, row.changed_at)
                seeded.append(job.id)
            s.add(JobApproval(job_id=SEEDED_MARK, approved_by=SEEDED_BY, approved_at=now))
        self._rows[SEEDED_MARK] = _Row(approved_by=SEEDED_BY, approved_at=now)
        if seeded:
            _log.info("nomaflow.approval: %d job(s) in place taken as approved: %s", len(seeded), ", ".join(sorted(seeded)))

    def _approved(self, job_id: str, digest: str) -> bool:
        trusted = self._trusted.get(job_id)
        if trusted is not None and trusted[0] == digest:
            return True
        row = self._rows.get(job_id)
        return row is not None and row.digest == digest

    # ── what is asked ────────────────────────────────────────────────────────────────────────────
    def state_of(self, job: Job) -> dict[str, Any] | None:
        """``None`` for a job with no step needing approval; else ``{status: approved | awaiting, steps, …}``:
        approved — ``source`` (approval | delivered | framework), ``by`` / ``at`` for an approval; awaiting —
        ``changed_by`` / ``changed_at`` when the change was made through the editor."""
        d = self.digest(job)
        if d is None:
            return None
        steps = [s.name for s in steps_needing_approval(job, work_area=self.work_area, protected=self.protected)]
        trusted = self._trusted.get(job.id)
        if trusted is not None and trusted[0] == d:
            return {"status": "approved", "source": trusted[1], "steps": steps}
        row = self._rows.get(job.id)
        if row is not None and row.digest == d:
            return {"status": "approved", "source": "approval", "by": row.approved_by, "at": _iso(row.approved_at), "steps": steps}
        out: dict[str, Any] = {"status": "awaiting", "steps": steps}
        if row is not None and row.changed_digest == d:
            out.update(changed_by=row.changed_by, changed_at=_iso(row.changed_at))
        return out

    def refusal(self, job: Job) -> str | None:
        """Why *job* may not run (it awaits approval), or None."""
        state = self.state_of(job)
        if state is None or state["status"] == "approved":
            return None
        steps = steps_needing_approval(job, work_area=self.work_area, protected=self.protected)
        said = ", ".join(f"{s.name!r} ({s.type.value}{': ' + s.callable if s.callable else ''})" for s in steps)
        who = f" — changed by {state['changed_by']}" if state.get("changed_by") else ""
        return (f"the job {job.id!r} is awaiting a superuser's approval: its step(s) {said} reach the server and have "
                f"not been approved since they last changed{who}. A superuser approves it in Nomaflow → Jobs.")

    def is_awaiting(self, job: Job) -> bool:
        return self.refusal(job) is not None

    # ── what is recorded ─────────────────────────────────────────────────────────────────────────
    async def approve(self, job: Job, by: str) -> dict[str, Any] | None:
        """Approve the steps of *job* as they are now, in *by*'s name. Returns the new state."""
        from liberty.jobs.models import JobApproval

        d = self.digest(job)
        if d is None:
            return None
        now = datetime.now(timezone.utc)
        async with self._db.session() as s:
            row = await s.get(JobApproval, job.id)
            if row is None:
                row = JobApproval(job_id=job.id)
                s.add(row)
            row.digest, row.approved_by, row.approved_at = d, by, now
            cur = _Row(d, by, now, row.changed_digest, row.changed_by, row.changed_at)
        self._rows[job.id] = cur
        _log.info("nomaflow.approval: job %s approved by %s", job.id, by)
        return self.state_of(job)

    async def record_change(self, job: Job, by: str) -> bool:
        """A non-superuser saved *job*: when its steps now await approval, remember who changed them. True when the
        job STARTS awaiting with this change (a new digest to approve) — what the superusers are told of."""
        from liberty.jobs.models import JobApproval

        d = self.digest(job)
        if d is None or self._approved(job.id, d):
            return False
        prev = self._rows.get(job.id)
        if prev is not None and prev.changed_digest == d:
            return False
        now = datetime.now(timezone.utc)
        async with self._db.session() as s:
            row = await s.get(JobApproval, job.id)
            if row is None:
                row = JobApproval(job_id=job.id)
                s.add(row)
            row.changed_digest, row.changed_by, row.changed_at = d, by, now
            cur = _Row(row.digest, row.approved_by, row.approved_at, d, by, now)
        self._rows[job.id] = cur
        _log.info("nomaflow.approval: job %s changed by %s — awaiting a superuser's approval", job.id, by)
        return True
