"""JobScheduler — APScheduler glue around :class:`JobRunner`.

Owns the in-process :class:`AsyncIOScheduler`, registers a cron trigger for
each ``schedule``-d job in the :class:`JobRegistry`, and hands fired triggers
off to :meth:`JobRunner.run` with a :class:`ScheduledTrigger` carrying the
exact cron-fire instant.

What's here (chunk 2c):

* :meth:`start` — runs the orphan-run sweep (spec §6 / :mod:`liberty.jobs.recovery`),
  registers cron triggers for the enabled+scheduled jobs, kicks the scheduler.
* :meth:`stop` — graceful shutdown; cancels in-flight runs cleanly.
* :meth:`add_job` / :meth:`remove_job` — hot-reload entry points for chunk 3's
  ``POST /admin/reload`` to swap the registry without restarting the process.
* :meth:`fire_now` — synthetic trigger handy for tests + the future
  ``POST /admin/jobs/<id>/run`` admin endpoint (chunk 3).

What's *not* here:

* Multi-worker advisory lock (spec §11 #2) — single-process assumption
  for now. Chunk 3+.
* Hooking into FastAPI's lifespan (``app.state.scheduler`` + start/stop) —
  chunk 3 wires this in main.py.
* The catchup_window_minutes grace period (spec §6) — catchup=False today,
  add when a tenant asks.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from liberty.jobs.missed import MissedReport, OnMissed, check_missed, record_missed
from liberty.jobs.recovery import mark_orphan_runs_failed
from liberty.jobs.registry import JobRegistry
from liberty.jobs.retention import SweepReport, sweep_run_history
from liberty.jobs.runner import JobRunner
from liberty.jobs.schema import Job, MissedPolicy, RetentionPolicy
from liberty.jobs.triggers import ManualTrigger, ScheduledTrigger

_log = logging.getLogger(__name__)


# Optional broadcaster type — same shape as JobRunner's, kept as a type alias here
# rather than imported to avoid a circular dependency at module load time.
Hook = Callable[[str, dict], Awaitable[None]]


def _log_orphan_task_exception(task: asyncio.Task) -> None:
    """Surface an exception from an orphan background run task to the server log.
    The runner persists FAILED to the DB itself, so this is purely operator
    visibility — the run's row is correct regardless."""
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        _log.error(
            "nomaflow.scheduler orphan run task raised %r — DB row already finalized by runner",
            exc,
            exc_info=exc,
        )


class JobScheduler:
    """In-process scheduler wrapping APScheduler 3.x AsyncIOScheduler.

    Construction takes everything it needs to run a job; :meth:`start` is the
    single entry point that brings it up. Sequencing is deliberate:

    1. Orphan-run sweep first — must finish before any new ``RUNNING`` rows
       appear, so it doesn't accidentally mark a freshly-started run as
       "abandoned".
    2. Register triggers for every enabled+scheduled job in the registry.
    3. Call ``scheduler.start()`` (non-blocking; APScheduler schedules in the
       current running event loop).
    """

    def __init__(
        self,
        registry: JobRegistry,
        runner: JobRunner,
        *,
        on_dropped_fire: Hook | None = None,
        on_missed: OnMissed | None = None,
        connectors: Any = None,
        state: Any = None,
        on_late: Any = None,
    ) -> None:
        self._registry = registry
        self._runner = runner
        # For a ``for_each`` job's "all": the choices of its parameter may come from a query
        # (or the Explorer models). ``state`` (app.state) is read at fire time so a reload's
        # registry is the one used; ``connectors`` is the fallback (tests, no app).
        self._connectors = connectors
        self._state = state
        # ``await on_late(job, reason, deadline, first_expected)`` for each job past its
        # ``alerts.finish_by`` without a successful run (liberty.jobs.sla). Best-effort.
        self._on_late = on_late
        self._late_judged: set[tuple[str, str]] = set()
        self._last_late: Any = None
        self._on_dropped_fire = on_dropped_fire
        # ``await on_missed(job, run, reason)`` for every MISSED row this scheduler records —
        # a dropped concurrent fire, or a gap the periodic check found. Best-effort.
        self._on_missed = on_missed
        self._scheduler = AsyncIOScheduler()
        self._started = False
        # Tracks in-flight runs by job_id so the §4 "drop concurrent fires" rule
        # has somewhere to check. Set after run start, cleared after finish (in
        # the wrapper coroutine's finally block).
        self._in_flight: set[str] = set()
        # Last retention sweep — populated by the recurring task + the manual
        # admin endpoint. None until the first sweep completes; surfaced by
        # the Nomaflow Retention panel so operators can see "what did the
        # automatic sweep do" without trawling the server log.
        self._last_retention: SweepReport | None = None
        # Missed-schedule detection (liberty.jobs.missed): per-trigger "checked up to"
        # instants, the start instant (the window of a job with no history opens here) and
        # the last report, surfaced by the Nomaflow housekeeping panel.
        self._missed_watermarks: dict[str, datetime] = {}
        self._started_at: datetime | None = None
        self._last_missed: MissedReport | None = None

    # -- lifecycle ------------------------------------------------------- #

    async def start(self, *, run_recovery: bool = True) -> None:
        """Start the scheduler.

        Idempotent: calling twice is a no-op the second time (a starting log
        line + return), so a hot-reload that calls start() on a registry swap
        doesn't double-start anything.

        ``run_recovery=False`` is a test escape hatch — production always
        runs the sweep, but unit tests that pre-seed orphan rows for assertion
        purposes can disable it.
        """
        if self._started:
            return
        if run_recovery:
            await mark_orphan_runs_failed(self._runner._db)  # noqa: SLF001 — same module-family
        for job in self._registry.scheduled_jobs():
            self._add_apscheduler_job(job)
        # Register the retention sweep before scheduler.start() so the first
        # tick lines up with the IntervalTrigger's "first fire = now + interval"
        # behaviour — operators see the first sweep on time without a startup
        # burst. The policy lives on [meta] in jobs.toml.
        self.schedule_retention(self._registry.config.meta.retention)
        self._started_at = datetime.now(timezone.utc)
        self.schedule_missed_check(self._registry.config.meta.missed)
        self._scheduler.start()
        self._started = True
        _log.info(
            "nomaflow.scheduler started with %d scheduled job(s)",
            len(self._registry.scheduled_jobs()),
        )

    def pause(self) -> None:
        """No new fire from now on (the server is stopping); the runs in flight go on."""
        if self._started:
            self._scheduler.pause()

    async def stop(self, *, wait: bool = True) -> None:
        """Shut the scheduler down. ``wait=True`` lets in-flight runs finish."""
        if not self._started:
            return
        self._scheduler.shutdown(wait=wait)
        self._started = False
        _log.info("nomaflow.scheduler stopped")

    # -- jobs management (hot-reload-friendly) -------------------------- #

    def add_job(self, job: Job) -> None:
        """Add a job to the live scheduler (chunk 3 hot-reload).

        No-op for a job with no schedule that fires — same filter as
        :meth:`JobRegistry.scheduled_jobs`."""
        if not job.active_schedules():
            return
        self._add_apscheduler_job(job)

    def remove_job(self, job_id: str) -> None:
        """Remove a job's triggers from the live scheduler (chunk 3 hot-reload): one per schedule
        (id ``<job>::schedule::<name>``)."""
        prefix = self.schedule_id(job_id, "")  # "<job_id>::schedule::"
        for sj in list(self._scheduler.get_jobs()):
            if sj.id.startswith(prefix):
                try:
                    self._scheduler.remove_job(sj.id)
                except Exception:  # apscheduler raises JobLookupError; "remove if present"
                    pass
        # A re-added trigger (changed schedule) starts its missed-fire window afresh at the
        # next check, not at the old watermark.
        for key in [k for k in self._missed_watermarks if k.startswith(prefix)]:
            del self._missed_watermarks[key]

    async def fire_now(self, job: Job, *, triggered_by: str) -> None:
        """Manually trigger *job* — synchronous start of a new run.

        Used today by tests; chunk 3 wires the admin endpoint
        ``POST /admin/jobs/<id>/run`` through here. Returns when the run
        terminates (or raises if it does)."""
        await self._runner.run(job, ManualTrigger(triggered_by=triggered_by))

    async def fire_now_async(
        self,
        job: Job,
        *,
        triggered_by: str,
        op_kwargs_overrides: dict | None = None,
        params_override: dict | None = None,
        step_enabled_overrides: dict[str, bool] | None = None,
        log_level: str | None = None,
    ) -> str:
        """Manually trigger *job* — fire-and-return shape of :meth:`fire_now`.

        Allocates the :class:`JobRun` row synchronously (so the caller learns
        the run id immediately), then schedules the execution as a background
        task. Used by ``POST /admin/jobs/<id>/run``: a multi-minute JDE sync
        shouldn't tie up an admin HTTP request — the UI polls /admin/jobs to
        watch the run's state, the request returns at once with the new id.

        ``op_kwargs_overrides`` is the per-fire kwargs merge from the admin
        endpoint's "Run with parameters" UI — ``{step_name: {key: value}}``,
        threaded through to :meth:`JobRunner.execute_run`. ``None`` (the
        scheduled-fire default) leaves saved kwargs intact.

        ``step_enabled_overrides`` is the per-fire enable/disable toggle from
        the same UI — ``{step_name: bool}``. A resolved ``False`` makes the
        runner skip that step (CANCELED with "skipped: disabled", not a
        failure). ``None`` defers to each step's saved ``enabled`` value.

        Returns the new run's id. The background task is intentionally orphaned
        — the runner persists every state transition to the DB, so the row is
        recoverable from any client (cancel, requeue, etc.) without needing a
        handle to the asyncio Task.
        """
        trigger = ManualTrigger(triggered_by=triggered_by)
        values = await self._fan_out(job, params_override)
        if values is not None:
            if not values:
                raise ValueError(f"{job.for_each}: no value to run the job for")
            first = await self._runner.create_run(job, trigger)
            task = asyncio.create_task(self._run_each(
                job, values, first=(trigger, first), triggered_by=triggered_by,
                op_kwargs_overrides=op_kwargs_overrides, params_override=params_override,
                step_enabled_overrides=step_enabled_overrides, log_level=log_level,
            ))
            task.add_done_callback(_log_orphan_task_exception)
            self._runner.track(task)
            return first.id
        run = await self._runner.create_run(job, trigger)
        task = asyncio.create_task(
            self._runner.execute_run(
                job, trigger, run,
                op_kwargs_overrides=op_kwargs_overrides,
                params_override=params_override,
                step_enabled_overrides=step_enabled_overrides,
                log_level=log_level,
            ),
        )
        # Belt-and-suspenders: if the task raises, the runner already persisted
        # FAILED on the row, but we still log so it's visible in the server's
        # own stdout (not just in the per-run log buffer).
        task.add_done_callback(_log_orphan_task_exception)
        self._runner.track(task)
        return run.id

    # -- one run per value (for_each) ------------------------------------ #

    async def _fan_out(self, job: Job, params_override: dict | None) -> list[Any] | None:
        from liberty.jobs.fanout import fan_out_values
        state = self._state() if callable(self._state) else self._state   # wiring passes ``lambda: app.state``
        connectors = getattr(state, "connectors", None) or self._connectors
        explorer = getattr(state, "explorer", None)
        return await fan_out_values(job, params_override, connectors=connectors, explorer=explorer)

    async def _run_each(
        self, job: Job, values: list[Any], *, first: tuple[Any, Any] | None, triggered_by: str,
        op_kwargs_overrides: dict | None = None, params_override: dict | None = None,
        step_enabled_overrides: dict[str, bool] | None = None, log_level: str | None = None,
    ) -> None:
        """Run *job* once per value of its ``for_each`` parameter, one after another. *first* is
        the (trigger, run) already allocated for the first value (the manual fire returns its
        id; a scheduled fire keeps its trigger there so the missed-run check sees it); the next
        runs are manual runs ``triggered_by`` the same origin. The job counts as in flight for
        the whole chain, so a scheduled fire does not slip in between two values. A failed value
        does not stop the next ones."""
        name = job.for_each or ""
        hold = job.id not in self._in_flight
        if hold:
            self._in_flight.add(job.id)
        try:
            for i, value in enumerate(values):
                if i == 0 and first is not None:
                    trigger, run = first
                else:
                    trigger = ManualTrigger(triggered_by=triggered_by)
                    run = await self._runner.create_run(job, trigger)
                _log.info("nomaflow.for_each job=%s %s=%r (%d/%d) run=%s", job.id, name, value, i + 1, len(values), run.id)
                try:
                    await self._runner.execute_run(
                        job, trigger, run,
                        op_kwargs_overrides=op_kwargs_overrides,
                        params_override={**(params_override or {}), name: value},
                        step_enabled_overrides=step_enabled_overrides,
                        log_level=log_level,
                    )
                except asyncio.CancelledError:
                    raise
                except Exception:  # the runner persisted FAILED; carry on with the next value
                    _log.exception("nomaflow.for_each job=%s %s=%r raised", job.id, name, value)
        finally:
            if hold:
                self._in_flight.discard(job.id)

    # -- retention sweep ------------------------------------------------- #

    # Stable APScheduler job-id for the recurring retention task. The dot makes it
    # invalid as a nomaflow Job.id (operator ids may only contain alnum + ``-``/``_``,
    # see Job._validate_id), so this can't collide with a user-defined job's id.
    _RETENTION_JOB_ID = "__nomaflow.retention.sweep__"

    def schedule_retention(self, policy: RetentionPolicy) -> None:
        """Register the recurring cleanup task. Idempotent (re-call after a
        hot-reload to swap the interval / disable the sweep).

        ``policy.enabled = False`` removes any existing task without scheduling
        a new one. Operators can still hit :meth:`run_retention_now` for one-off
        cleanups in that mode (the master toggle controls only the AUTO sweep).
        """
        # Remove any prior registration so a hot-reload that shortens the
        # interval doesn't leave the old one firing alongside the new.
        try:
            self._scheduler.remove_job(self._RETENTION_JOB_ID)
        except Exception:
            pass            # JobLookupError when none was registered — fine
        if not policy.enabled:
            _log.info("nomaflow.retention auto-sweep disabled via [meta.retention] enabled=false")
            return
        # Snapshot the policy values so the closure binds the CURRENT shape;
        # a future hot-reload that calls schedule_retention again with a new
        # policy replaces this APScheduler job entirely (the policy snapshot
        # in the new closure replaces the old one).
        days = policy.days
        cap = policy.keep_last_per_job
        snap = policy.model_copy()      # the closure binds this policy; a reload re-registers

        async def _do_sweep() -> None:
            try:
                self._last_retention = await self._sweep(snap)
            except Exception:
                _log.exception("nomaflow.retention sweep raised — will retry on next interval")

        self._scheduler.add_job(
            _do_sweep,
            trigger=IntervalTrigger(minutes=policy.sweep_interval_minutes),
            id=self._RETENTION_JOB_ID,
            replace_existing=True,
            misfire_grace_time=None,
            coalesce=True,
            max_instances=1,
        )
        _log.info(
            "nomaflow.retention auto-sweep registered: every %d min, %d days, cap=%d/job",
            policy.sweep_interval_minutes, days, cap,
        )

    async def run_retention_now(self, policy: RetentionPolicy) -> SweepReport:
        """Fire a one-shot retention sweep + return the report. Used by the
        ``POST /admin/jobs/retention/sweep`` admin endpoint when an operator
        wants to clean up immediately after changing the policy."""
        self._last_retention = await self._sweep(policy)
        return self._last_retention

    async def _sweep(self, policy: RetentionPolicy) -> SweepReport:
        """The run history (rows), then the job work area's old files (uploads, run files, the
        watched folders' archives — liberty.jobs.retention.purge_work_area) when the settings
        are reachable."""
        from liberty.jobs.files import files_dir
        from liberty.jobs.retention import files_days_of, purge_work_area, watched_archives
        report = await sweep_run_history(self._runner._db, policy)  # noqa: SLF001 — same module-family
        state = self._state() if callable(self._state) else self._state
        settings = getattr(state, "settings", None)
        if settings is not None:
            n, size, cutoff = await asyncio.to_thread(
                purge_work_area, files_dir(settings), watched_archives(self._registry), files_days_of(policy),
            )
            report.files_deleted, report.files_bytes, report.files_cutoff = n, size, cutoff
        return report

    @property
    def last_retention(self) -> SweepReport | None:
        """The most recent sweep result, or None if no sweep has run yet.
        Surfaced by the Nomaflow Retention panel."""
        return self._last_retention

    # -- missed-schedule check ------------------------------------------- #

    _MISSED_JOB_ID = "__nomaflow.missed.check__"

    def schedule_missed_check(self, policy: MissedPolicy) -> None:
        """Register the recurring missed-fire check (:mod:`liberty.jobs.missed`). Idempotent,
        same contract as :meth:`schedule_retention`: re-call after a reload, ``enabled =
        false`` removes the task (the manual :meth:`check_missed_now` still works)."""
        try:
            self._scheduler.remove_job(self._MISSED_JOB_ID)
        except Exception:
            pass
        if not policy.enabled:
            _log.info("nomaflow.missed check disabled via [meta.missed] enabled=false")
            return
        snap = policy.model_copy()

        async def _do_check() -> None:
            try:
                await self.check_missed_now(snap)
            except Exception:
                _log.exception("nomaflow.missed check raised — will retry on next interval")

        self._scheduler.add_job(
            _do_check,
            trigger=IntervalTrigger(minutes=policy.check_interval_minutes),
            id=self._MISSED_JOB_ID,
            replace_existing=True,
            misfire_grace_time=None,
            coalesce=True,
            max_instances=1,
        )
        _log.info(
            "nomaflow.missed check registered: every %d min, grace %d min, lookback %d h",
            policy.check_interval_minutes, policy.grace_minutes, policy.lookback_hours,
        )

    async def check_missed_now(self, policy: MissedPolicy | None = None) -> MissedReport:
        """One pass of the missed-fire check with *policy* (default: the registry's) — the
        recurring task and ``POST /admin/jobs/missed/check`` both land here."""
        policy = policy or self._registry.config.meta.missed
        self._last_missed = await check_missed(
            self._runner._db, self._registry, policy,  # noqa: SLF001 — same module-family
            watermarks=self._missed_watermarks, started_at=self._started_at or datetime.now(timezone.utc),
            on_missed=self._on_missed, skip=self.held,
        )
        # the deadlines (alerts.finish_by) on the same beat — cheap when no job declares one
        from liberty.jobs.sla import check_late
        try:
            self._last_late = await check_late(self._runner._db, self._registry, judged=self._late_judged, on_late=self._on_late, skip=self.held)  # noqa: SLF001
        except Exception:
            _log.exception("nomaflow.sla check raised — will retry on next interval")
        return self._last_missed

    @property
    def last_late(self) -> Any:
        return self._last_late

    @property
    def last_missed(self) -> MissedReport | None:
        return self._last_missed

    # -- internals ------------------------------------------------------ #

    # Separator of a schedule's APScheduler id. ``::`` can't appear in a nomaflow Job.id (alnum + ``-``/``_``
    # only — see Job._validate_id), so one job's trigger ids never collide with another's.
    _SCHEDULE_SEP = "::schedule::"

    @classmethod
    def schedule_id(cls, job_id: str, name: str) -> str:
        """The id of the trigger of the schedule *name* of *job_id* (what ``next_fire_times`` is keyed by)."""
        return f"{job_id}{cls._SCHEDULE_SEP}{name}"

    def _add_apscheduler_job(self, job: Job) -> None:
        """Register one cron trigger per schedule of *job* that fires; each calls :meth:`_run_or_drop` with
        the schedule's name."""
        common = dict(
            replace_existing=True,
            misfire_grace_time=None,  # spec §6: catchup=False default
            coalesce=True,  # if multiple fires queue up, take only the latest
            max_instances=1,  # one concurrent run per job — drop policy below
        )
        for s in job.active_schedules():
            self._scheduler.add_job(
                self._run_or_drop,
                trigger=CronTrigger.from_crontab(s.schedule, timezone=s.timezone or job.timezone),
                id=self.schedule_id(job.id, s.name),
                args=[job.id, s.name],
                **common,
            )

    async def _run_or_drop(self, job_id: str, schedule_name: str | None = None) -> None:
        """Coroutine APScheduler invokes on each cron fire of the schedule *schedule_name* of the job.

        The run applies what the schedule says: its preset's parameters, step values, steps run or skipped and
        log level (when it names one), its own parameter values over them, and its environment.

        Implements the "drop + alert" rule (spec §4): if a previous run of
        the same job is still in flight, drop this fire and notify via the
        ``on_dropped_fire`` hook. The in-flight key is the JOB id: one concurrent run per job, whichever of
        its schedules fired.
        """
        # a scheduled fire belongs to nobody's page: whatever environment the timer was armed under (a request that
        # reloaded the jobs with a pool picked), the run starts with none — the schedule's or the job's own pool,
        # else the main database
        from liberty.connectors.api import current_pool

        current_pool.set(None)
        # Look up the *current* job — registry may have been swapped via hot-reload
        # since the trigger was registered, and the latest steps/policy are what
        # should run.
        try:
            job = self._registry.get(job_id)
        except Exception:
            _log.warning("nomaflow.scheduler fire for unknown job %r — dropped", job_id)
            return

        # The schedule, read fresh (a hot-reload may have renamed, removed or switched it off): a stale
        # trigger fires into nothing rather than with the wrong parameters.
        schedule = next((s for s in job.active_schedules() if s.name == schedule_name), None)
        if schedule is None and schedule_name is not None:
            _log.warning("nomaflow.scheduler fire for unknown / switched-off schedule %r of job %r — dropped", schedule_name, job_id)
            return
        # no schedule named (a fire made by hand of this coroutine): the job as it is
        preset = job.preset_named(schedule.preset) if schedule else None
        if schedule is not None and schedule.preset and preset is None:
            _log.warning("nomaflow.scheduler schedule %r of job %r names the preset %r, which the job no longer has — run with the job's own values",
                         schedule_name, job_id, schedule.preset)
        if schedule is not None and schedule.pool:           # the schedule's own environment, in place of the job's
            job = job.model_copy(update={"pool": schedule.pool})
        params = {**(preset.params if preset else {}), **(schedule.params if schedule else {})} or None
        overrides = {
            "op_kwargs_overrides": (preset.op_kwargs or None) if preset else None,
            "params_override": params,
            "step_enabled_overrides": (preset.step_enabled or None) if preset else None,
            "log_level": preset.log_level if preset else None,
        }

        # A job whose steps await a superuser's approval does not run (liberty.jobs.approval): the fire is recorded as
        # not run, with the reason — and, being recorded, the missed-schedule check does not report it.
        reason = self._runner.refusal(job) if self._runner.refusal is not None else None
        if reason:
            _log.warning("nomaflow.scheduler %r not run: %s", job_id, reason)
            await self._record_held(job, schedule_name, reason)
            return

        if job_id in self._in_flight:
            _log.warning(
                "nomaflow.scheduler %r already RUNNING — dropping concurrent fire", job_id
            )
            if self._on_dropped_fire is not None:
                try:
                    await self._on_dropped_fire(
                        "job_run.dropped",
                        {"job_id": job_id, "reason": "previous_run_still_running"},
                    )
                except Exception:  # broadcast failure shouldn't take the scheduler down
                    _log.exception("nomaflow.scheduler dropped-fire hook raised")
            await self._record_dropped(job, schedule_name)
            return

        self._in_flight.add(job_id)
        try:
            # APScheduler hands us the actual fire time on the calling context's
            # job (the "fired at" instant). For 3.x we recover it from datetime.now;
            # for sub-second precision we'd need to extract from the apscheduler
            # context, but daily/hourly crons don't need that.
            trigger = ScheduledTrigger(fired_at=datetime.now(timezone.utc), schedule_name=schedule_name)
            values = await self._fan_out(job, params)
            if values is not None:
                if values:
                    first_run = await self._runner.create_run(job, trigger)
                    await self._run_each(job, values, first=(trigger, first_run), triggered_by=f"schedule:{schedule_name or job.id}", **overrides)
                else:
                    _log.warning("nomaflow.scheduler %r: for_each %r resolved to no value — nothing run", job_id, job.for_each)
            elif any(v is not None for v in overrides.values()):
                await self._runner.run(job, trigger, **overrides)
            else:
                await self._runner.run(job, trigger)
        except asyncio.CancelledError:
            raise
        except Exception:
            # The runner's state machine already persisted the failure; here we
            # just keep the scheduler alive for the next fire.
            _log.exception("nomaflow.scheduler %r failed", job_id)
        finally:
            self._in_flight.discard(job_id)

    def held(self, job: Job) -> bool:
        """Whether *job* awaits a superuser's approval (it does not run; no missed or late fire is blamed on it)."""
        return bool(self._runner.refusal is not None and self._runner.refusal(job))

    async def _record_held(self, job: Job, schedule_name: str | None, reason: str) -> None:
        """A scheduled fire of a job awaiting approval: a CANCELED run at the fire's instant saying why — the run
        history and the job's last-run badge show it."""
        from liberty.jobs.models import JobRun, RunState, TriggerKind

        now = datetime.now(timezone.utc)
        label = f"the schedule {schedule_name!r}" if schedule_name else "the schedule"
        try:
            async with self._runner._db.session() as s:  # noqa: SLF001 — same module-family
                s.add(JobRun(job_id=job.id, trigger_kind=TriggerKind.SCHEDULED.value, triggered_by=f"schedule:{schedule_name or job.id}",
                             scheduled_at=now, started_at=now, finished_at=now, state=RunState.CANCELED.value,
                             error_message=f"not run ({label}): {reason}"[:4096]))
        except Exception:  # noqa: BLE001 — a duplicate instant or a DB hiccup: the log line above says it
            _log.exception("nomaflow.scheduler could not record the held fire of %r", job.id)

    async def _record_dropped(self, job: Job, schedule_name: str | None) -> None:
        """A dropped fire is a missed one: record the MISSED row for the instant (so the run
        history shows it and the periodic check does not report it again) and raise the hook."""
        label = f"schedule {schedule_name!r} of job {job.id!r}" if schedule_name else f"job {job.id!r}"
        reason = f"missed: the fire of {label} was dropped because the previous run was still running"
        try:
            row = await record_missed(self._runner._db, job.id, datetime.now(timezone.utc), reason)  # noqa: SLF001
        except Exception:
            _log.exception("nomaflow.scheduler could not record the dropped fire of %r", job.id)
            return
        if row is not None and self._on_missed is not None:
            try:
                await self._on_missed(job, row, reason)
            except Exception:  # noqa: BLE001 — best-effort
                _log.exception("nomaflow.scheduler on_missed hook raised")

    # -- introspection (for the future monitoring Screen + tests) ----- #

    @property
    def scheduled_trigger_ids(self) -> list[str]:
        """The ids APScheduler currently has triggers for — one per schedule of a job that fires
        (:meth:`schedule_id`); order isn't guaranteed. The internal nomaflow tasks (retention sweep, etc.)
        are left out."""
        return [j.id for j in self._scheduler.get_jobs() if not j.id.startswith("__nomaflow.")]

    @property
    def scheduled_job_ids(self) -> list[str]:
        """The ids of the jobs that have at least one trigger registered, each once."""
        seen: list[str] = []
        for tid in self.scheduled_trigger_ids:
            job_id = tid.split(self._SCHEDULE_SEP, 1)[0]
            if job_id not in seen:
                seen.append(job_id)
        return seen

    @property
    def next_fire_times(self) -> dict[str, datetime]:
        """``{trigger id: next_run_time}`` for every schedule APScheduler will fire (:meth:`schedule_id`).

        Reads APScheduler's in-memory ``next_run_time`` — cheap, no I/O. A job whose
        ``next_run_time`` is None (paused, or never scheduled) is omitted. Powers the
        "next run" column of the Jobs list (``GET /admin/jobs``). Internal nomaflow
        tasks (retention sweep) are filtered out for the same reason as
        :attr:`scheduled_job_ids`."""
        return {
            j.id: j.next_run_time
            for j in self._scheduler.get_jobs()
            if j.next_run_time is not None and not j.id.startswith("__nomaflow.")
        }

    @property
    def in_flight_job_ids(self) -> frozenset[str]:
        return frozenset(self._in_flight)

    @property
    def is_started(self) -> bool:
        return self._started
