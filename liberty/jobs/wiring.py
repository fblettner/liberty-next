"""Lifespan wiring helpers — keep main.py's nomaflow integration ≤ a handful
of lines.

The shape: :func:`build_nomaflow` takes the things the lifespan already has
(settings, connector registry, sio layer) and returns a started + ready
:class:`JobRegistry` / :class:`JobRunner` / :class:`JobScheduler` triple.
The lifespan then just hangs those on ``app.state.*`` and calls the matching
:func:`shutdown_nomaflow` on the way out.

The Socket.IO broadcaster bridge (Phase 9 ``/technical`` integration) is here
too as :class:`SioJobBroadcaster` — it adapts ``LibertySio.sio.emit`` to the
:class:`~liberty.jobs.runner.Broadcaster` Protocol that ``JobRunner`` expects.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from liberty.config import Settings
from liberty.connectors import ConnectorRegistry
from liberty.jobs.db import JobDatabase
from liberty.jobs.builtin import builtin_jobs
from liberty.jobs.registry import JobRegistry, load_jobs
from liberty.jobs.runner import Broadcaster, JobRunner
from liberty.jobs.scheduler import JobScheduler
from liberty.jobs.schema import StepType
from liberty.jobs.steps import (
    CallJobExecutor,
    FileExportExecutor,
    FileLoadExecutor,
    HttpStepExecutor,
    LdapSyncExecutor,
    PythonStepExecutor,
    SqlCopyExecutor,
    SqlQueryExecutor,
    StepExecutor,
)

_log = logging.getLogger(__name__)


# Socket.IO event prefix for nomaflow broadcasts. Keeps related events grouped
# in the client (the technical dashboard filters on this prefix to pick up
# every nomaflow signal without enumerating each event type).
_SIO_EVENT_PREFIX = "nomaflow."


class SioJobBroadcaster:
    """Adapts :class:`LibertySio` ``sio.emit`` to the
    :class:`~liberty.jobs.runner.Broadcaster` Protocol.

    Every nomaflow broadcast goes to the ``dashboard`` room (the same room the
    technical-dashboard pane subscribes to) with the event name prefixed by
    ``nomaflow.``. A broken Socket.IO layer doesn't propagate failures back
    into the runner / scheduler — we log + swallow so a dashboard outage
    can't take down the job system.
    """

    def __init__(self, sio_layer: Any, *, room: str = "dashboard") -> None:
        # Typed as Any to avoid pulling LibertySio into the import graph at
        # module load time (it pulls socket.io which pulls a lot more); the
        # runtime check is the duck-typed ``sio.emit`` call below.
        self._sio = getattr(sio_layer, "sio", None)
        self._room = room

    async def broadcast(self, event: str, payload: dict) -> None:
        if self._sio is None:
            return
        try:
            await self._sio.emit(f"{_SIO_EVENT_PREFIX}{event}", payload, room=self._room)
        except Exception:  # pragma: no cover - belt-and-braces; never let SIO take us down
            _log.exception("nomaflow.broadcast: sio.emit failed for event %r", event)


@dataclass
class NomaflowComponents:
    """The three nomaflow objects the lifespan parks on ``app.state``.

    Kept as a dataclass (not a tuple) so adding a fourth thing later doesn't
    break callers, and so the lifespan can do ``app.state.jobs = result``
    in one assignment instead of three."""

    registry: JobRegistry
    runner: JobRunner
    scheduler: JobScheduler
    db: JobDatabase
    # The change-package DB (or None) — kept so refresh_executors re-injects it after a connector
    # hot-reload rebuilds the executors (it doesn't change on reload, but the rebuilt executors
    # would otherwise lose the injection).
    changesets: Any | None = None
    # ``() -> app.state`` for the report / notify steps (the explorer, the reports registry, the
    # dispatcher, the auth backend are read at run time, so a reload is seen).
    state: Any | None = None
    # The superuser approvals of the steps that reach the server (liberty.jobs.approval) — the runner's gate.
    approvals: Any | None = None


async def build_approvals(settings: Settings, db: JobDatabase, runner: JobRunner, *, state: Any | None = None) -> Any:
    """The approvals of this installation, read (the jobs in place taken as approved the first time), trusting the
    built-in and delivered jobs, and set as *runner*'s gate. A database that cannot be read leaves the gate closed:
    a job holding such a step then waits until it can be."""
    from liberty.jobs.approval import JobApprovals
    from liberty.jobs.files import files_dir

    # a step on a protected pool (Liberty's own stores — liberty.protected) needs an approval too: *state* is
    # ``() -> app.state``, read at each question so a reload that moves a store is seen
    protected = None
    if state is not None:
        from liberty.protected import step_touches_protected

        def protected(step: Any) -> bool:
            return step_touches_protected(state(), step)
    approvals = JobApprovals(db, work_area=files_dir(settings), protected=protected)
    approvals.trust_from(settings)
    try:
        everything = load_jobs(settings.jobs.config_path, builtins=builtin_jobs(settings)).jobs()
    except Exception as exc:  # noqa: BLE001 — the registry load reports a broken file itself
        _log.warning("nomaflow.approval: jobs file unreadable for the approvals (%s)", exc)
        everything = []
    try:
        await approvals.load(everything)
    except Exception as exc:  # noqa: BLE001
        _log.warning("nomaflow.approval: the approvals cannot be read (%s) — a job awaiting one does not run", exc)
    runner.refusal = approvals.refusal
    return approvals


def build_executors(
    connectors: ConnectorRegistry,
    *,
    settings: Settings | None = None,
    registry: Any | None = None,
    changesets: Any | None = None,
    state: Any | None = None,
) -> dict[StepType, StepExecutor]:
    """The default executor wiring — one per implemented :class:`StepType`.

    Coverage today: ``sql_query`` + ``sql_copy`` (chunks 2a/b), ``python``
    (nomasx1 v1→v2 port), ``call_job`` (Phase C inter-job composition), and
    ``ldap_sync`` + ``http`` (last two stubs lit up). The full
    :class:`StepType` set is now executable; a job referencing an unknown
    type would only be reachable by hand-bypassing the schema enum.

    *settings* is optional so existing test wirings keep working with just a
    registry; when given, the python step executor injects it into callables
    that declare a ``settings`` kwarg (needed by config-management steps like
    clone-app that operate on the file paths under ``settings.<section>``).

    *registry* is optional and only needed when ``call_job`` is in use —
    :class:`CallJobExecutor` looks up the target job by id. When not provided
    the call_job slot is omitted; jobs referencing call_job get the runner's
    "no executor registered" failure (suitable default for tests that don't
    touch call_job).
    """
    from liberty.jobs.steps.interface_step import InterfaceStepExecutor

    out: dict[StepType, StepExecutor] = {
        StepType.SQL_QUERY: SqlQueryExecutor(connectors),
        StepType.SQL_COPY: SqlCopyExecutor(connectors),
        StepType.PYTHON: PythonStepExecutor(connectors, settings=settings, changesets=changesets, state=state),
        StepType.LDAP_SYNC: LdapSyncExecutor(connectors),
        StepType.HTTP: HttpStepExecutor(),
        StepType.FILE_LOAD: FileLoadExecutor(connectors, settings=settings),
        StepType.FILE_EXPORT: FileExportExecutor(connectors, settings=settings),
        StepType.INTERFACE: InterfaceStepExecutor(connectors, settings=settings),
    }
    if state is not None:
        from liberty.jobs.steps.notify_step import NotifyStepExecutor
        from liberty.jobs.steps.report_step import ReportStepExecutor
        out[StepType.REPORT] = ReportStepExecutor(state)
        out[StepType.NOTIFY] = NotifyStepExecutor(state)
    if registry is not None:
        # The runner reference is back-filled by build_nomaflow after the
        # JobRunner is constructed (see attach_runner there) — registry alone
        # is enough at construction time so build_executors can stay
        # synchronous + not need the runner pre-existing.
        out[StepType.CALL_JOB] = CallJobExecutor(registry)
    return out


def refresh_executors(
    components: "NomaflowComponents",
    *,
    connectors: ConnectorRegistry,
    settings: Settings,
) -> None:
    """Rebuild the runner's step executors against a NEW ConnectorRegistry.

    The step executors capture ``connectors`` at construction time
    (``PythonStepExecutor._connectors`` etc.) — after a connector hot-reload
    swaps ``app.state.connectors``, the executors still hold the OLD reference,
    so jobs run against the stale registry. Symptom: UI queries work (they read
    ``app.state.connectors``) but jobs that touch the same pool fail with the
    pre-reload credentials. This helper rebuilds the per-step-type executors
    and atomically swaps them onto the runner.

    Called by ``POST /admin/reload`` and the connectors.toml hot-reload watcher
    (``liberty.web.hot_reload._reload_connectors``). The retention sweep + scheduler
    don't need rebuilding — they look up pools by name through the new registry
    on every fire."""
    new = build_executors(
        connectors, settings=settings, registry=components.registry, changesets=components.changesets, state=components.state,
    )
    for step_type, executor in new.items():
        components.runner.add_executor(step_type, executor)


async def build_nomaflow(
    settings: Settings,
    connectors: ConnectorRegistry,
    *,
    sio_layer: Any | None = None,
    changesets: Any | None = None,
    on_finished: Any | None = None,
    on_missed: Any | None = None,
    state: Any | None = None,
    on_late: Any | None = None,
) -> NomaflowComponents | None:
    """Build the nomaflow stack from a (settings, connectors) pair, or return
    None if the deployment isn't carrying enough to start it.

    Returns None — degrades gracefully without raising — when:

    * The configured pool (``[jobs] pool``, default ``"default"``) doesn't
      exist in the connector registry. Common in tests + API-only deployments
      that don't carry any DB pools.
    * ``[jobs] enabled = false``. The components are loaded all the way
      through but the scheduler isn't started — admins can still hit
      ``GET /admin/jobs`` to inspect the catalogue, just no fires happen.

    Sequencing on the success path:

    1. Load :class:`JobRegistry` from ``settings.jobs.config_path``.
    2. Build a :class:`JobDatabase` on the configured pool.
    3. ``create_schema()`` on the JobDatabase — idempotent; means a fresh
       install can boot without a prior ``liberty-admin init-db`` step
       creating the nomaflow tables (init-db still creates them; this is the
       belt-and-braces for "operator forgot").
    4. Build a :class:`JobRunner` with the default executor map + an optional
       :class:`SioJobBroadcaster`.
    5. Build + start a :class:`JobScheduler` (recovery sweep runs here; cron
       triggers register).

    The lifespan parks the returned :class:`NomaflowComponents` on ``app.state.jobs``
    (or None) and calls :func:`shutdown_nomaflow` on the way out.

    Idempotency: safe to call once. Don't call twice without shutting down the
    previous instance first; the second scheduler's APScheduler instance would
    happily run alongside the first and fire every job twice.
    """
    # Attach the per-run log-capture handler (idempotent) — binds ``liberty`` plus
    # every registered plugin namespace (e.g. nomasx1). Done before the scheduler
    # starts so the very first run's log lines are captured.
    from liberty.jobs.runlog import install as install_run_log_capture
    install_run_log_capture(max_lines=settings.jobs.run_log_max_lines)

    # Gate on the pool existing AND being reachable. Two failure modes:
    #   1. Pool not in the registry → ``names()`` won't list it.
    #   2. Pool listed but ``url`` is empty (an unset env var) → ``engine()``
    #      raises UnknownPoolError. Catch both → log + return None instead of
    #      taking the whole app down for a missing nomaflow dep.
    from liberty.connectors.base import UnknownPoolError

    pool_name = settings.jobs.pool
    if pool_name not in connectors.pools.names():
        _log.info(
            "nomaflow.wiring no %r pool configured — skipping nomaflow startup "
            "(set [jobs] pool to an existing pool, or add the pool to connectors.toml)",
            pool_name,
        )
        return None

    registry = load_jobs(settings.jobs.config_path, builtins=builtin_jobs(settings), unlicensed=getattr(connectors, "unlicensed", None))
    db = JobDatabase(connectors.pools, pool_name)
    # Self-bootstrap the schema. Idempotent (create_all skips existing tables);
    # makes "deploy and forget init-db" work as long as the pool itself exists.
    try:
        from liberty.runtime import journal_schema

        journal_schema(settings, await db.create_schema())
    except UnknownPoolError as exc:
        # Pool defined but unusable (empty URL etc.). Skip nomaflow without
        # raising so the rest of the app (auth, connectors, AI) still boots.
        _log.info(
            "nomaflow.wiring pool %r is unreachable (%s) — skipping nomaflow startup",
            pool_name, exc,
        )
        return None
    except Exception as exc:  # noqa: BLE001 — a refused / timed-out DB must not block boot
        # The pool exists but the database doesn't answer (down, wrong host, firewall).
        # Same policy as the changesets / user-view bootstraps: log, skip nomaflow for
        # this run, let the rest of the app come up so /ready can report the outage and
        # an operator can fix the pool through Liberty Next → Administer → Pools + Reload.
        _log.warning(
            "nomaflow.wiring pool %r unreachable at startup (%s: %s) — nomaflow disabled this run",
            pool_name, type(exc).__name__, exc,
        )
        return None

    broadcaster: Broadcaster | None = None
    if sio_layer is not None:
        broadcaster = SioJobBroadcaster(sio_layer)

    # Build the executor map WITH the registry so CallJobExecutor is included;
    # then back-fill the runner reference once the JobRunner is constructed.
    # Order matters — the runner needs the executor map at __init__ time, but
    # the call_job executor needs the runner to spawn children. The
    # post-construction attach_runner is the bridge.
    executors = build_executors(connectors, settings=settings, registry=registry, changesets=changesets, state=state)
    runner = JobRunner(db, executors, broadcaster=broadcaster, on_finished=on_finished)
    call_job_exec = executors.get(StepType.CALL_JOB)
    if isinstance(call_job_exec, CallJobExecutor):
        call_job_exec.attach_runner(runner)
    scheduler = JobScheduler(
        registry,
        runner,
        on_dropped_fire=broadcaster.broadcast if broadcaster else None,
        on_missed=on_missed,
        connectors=connectors,
        state=state,
        on_late=on_late,
    )

    approvals = await build_approvals(settings, db, runner, state=state)

    if settings.jobs.enabled:
        await scheduler.start()
    else:
        _log.info("nomaflow.wiring scheduler disabled via [jobs] enabled=false")

    return NomaflowComponents(registry=registry, runner=runner, scheduler=scheduler, db=db, changesets=changesets, state=state,
                              approvals=approvals)


async def shutdown_nomaflow(components: NomaflowComponents | None, *, wait: float = 0) -> None:
    """Stop the scheduler cleanly. Mirror of :func:`build_nomaflow`.

    No new fire first; the runs in flight — scheduled or started by hand — are given *wait* seconds
    (``[jobs] shutdown_wait``) to finish, the others cancelled and recorded CANCELED ("stopped: server
    shutdown"), then the scheduler is stopped. Tolerates a None components argument so the lifespan can call it
    unconditionally regardless of whether build_nomaflow returned a stack or skipped on a missing pool."""
    if components is None:
        return
    components.scheduler.pause()
    await components.runner.stop_runs(wait=wait)
    await components.scheduler.stop()


async def hot_reload_registry(
    components: NomaflowComponents,
    settings: Settings,
) -> JobRegistry:
    """Reload ``jobs.toml`` and reconcile the live scheduler with what's now
    in the file. Called by ``POST /admin/reload``.

    Diff strategy: compare the new registry's job ids + their schedules against
    the live scheduler. For each id:

    * Present in both with the same trigger → leave it alone (don't restart
      a cron entry that hasn't changed; APScheduler's ``next_run_time`` survives).
    * In new, not in scheduler → ``add_job`` it.
    * In scheduler, not in new → ``remove_job``.
    * In both but schedule/timezone/enabled changed → remove + re-add (APScheduler
      has ``modify_job`` / ``reschedule_job`` but the diff-and-rebuild is simpler
      and correct in every case).

    Returns the new :class:`JobRegistry` so the lifespan can swap it onto
    ``app.state.jobs.registry`` (the runner's reference also gets updated via
    :attr:`JobScheduler._registry` — kept atomic by happening in one task).
    """
    # the applications the licence does not cover, as the connector registry of the moment says
    live = components.state() if callable(components.state) else components.state
    new_registry = load_jobs(settings.jobs.config_path, builtins=builtin_jobs(settings),
                             unlicensed=getattr(getattr(live, "connectors", None), "unlicensed", None))
    scheduler = components.scheduler
    if components.approvals is not None:                 # an upgrade may have brought another shipment
        from liberty.jobs.files import files_dir

        components.approvals.work_area = files_dir(settings)
        components.approvals.trust_from(settings)

    # The scheduler's _registry attribute is what _run_or_drop reads to find
    # the Job for a fired trigger. Swap it first so any fire that arrives mid-
    # reconciliation picks up the new shape.
    scheduler._registry = new_registry  # noqa: SLF001 — same module family

    old_ids = set(scheduler.scheduled_job_ids)
    new_jobs_by_id = {j.id: j for j in new_registry.scheduled_jobs()}
    new_ids = set(new_jobs_by_id)

    # Remove jobs that disappeared from the file
    for stale in old_ids - new_ids:
        scheduler.remove_job(stale)
        _log.info("nomaflow.reload removed scheduled job %r", stale)

    # Add jobs that appeared (or re-add ones whose trigger may have changed —
    # remove first to avoid relying on add_job's idempotency for trigger changes)
    for jid in new_ids:
        if jid in old_ids:
            scheduler.remove_job(jid)
        scheduler.add_job(new_jobs_by_id[jid])
        if jid not in old_ids:
            _log.info("nomaflow.reload added scheduled job %r", jid)
        else:
            _log.info("nomaflow.reload rescheduled job %r", jid)

    # Re-register the retention sweep against the new policy. ``schedule_retention``
    # is idempotent — it removes any prior registration and adds the new one (or
    # leaves the slot empty when the operator flipped enabled=false). Cheap relative
    # to the per-job reconciliation above + makes "I changed [meta.retention] in
    # jobs.toml + hit Reload" Just Work without restarting the process.
    scheduler.schedule_retention(new_registry.config.meta.retention)
    scheduler.schedule_missed_check(new_registry.config.meta.missed)

    # Swap the components' registry reference for callers reading
    # app.state.jobs.registry. NB: NomaflowComponents is a regular dataclass
    # (not frozen) so this assignment is supported.
    components.registry = new_registry
    return new_registry
