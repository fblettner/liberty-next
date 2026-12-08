"""Tests for :class:`liberty.jobs.JobRunner` — the orchestration state machine.

Uses mock step executors so the runner is exercised in isolation from any real
connector / network / database driver. The persistence layer *is* real (in-memory
SQLite via the same fixture pattern as the auth/jobs DB tests) — the state
machine's whole job is "transition the row correctly", and verifying that needs
real INSERTs.

Covers:
  * happy path: queued → running → succeeded; step rows recorded
  * step failure → job FAILED; remaining steps SKIPPED
  * retry policy: failed attempts → retried up to N, then FAILED
  * backoff: ``compute_backoff_delay`` math (pure function, no I/O)
  * idempotency: duplicate scheduled fire returns the existing run
  * manual triggers: many "Run now" clicks each get their own row
  * cancellation: asyncio.CancelledError → CANCELED, propagates
  * timeout: a step that hangs past timeout_seconds is failed (+ retried if policy says so)
  * unknown step type: failed with the right error message
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select

from liberty.connectors.config import PoolConfig
from liberty.connectors.db import PoolRegistry
from liberty.jobs import (
    BackoffKind,
    JobDatabase,
    JobRetry,
    JobRunner,
    JobsFile,
    ManualTrigger,
    RunContext,
    RunState,
    ScheduledTrigger,
    Step,
    StepFailed,
    StepResult,
    StepRun,
    StepType,
    compute_backoff_delay,
    load_jobs,
)


# --------------------------------------------------------------------------- #
# fixtures + mocks
# --------------------------------------------------------------------------- #


@pytest_asyncio.fixture
async def jobs_db(tmp_path):
    pools = PoolRegistry(
        {"default": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'runner.db'}")}
    )
    db = JobDatabase(pools, "default")
    await db.create_schema()
    yield db
    await pools.dispose()


class RecordingExecutor:
    """Records every (step.name, attempt) it sees + returns the queued result.

    Each call pops the next entry off ``script``; a :class:`StepFailed` is
    raised, anything else is returned. Lets a test program a sequence of
    outcomes (fail / fail / success → exercises retry) declaratively.
    """

    def __init__(self, script: list) -> None:
        self.script = list(script)
        self.calls: list[tuple[str, int]] = []
        self._attempt_counter: dict[str, int] = {}

    async def execute(self, step: Step, ctx: RunContext) -> StepResult:
        attempt = self._attempt_counter.get(step.name, 0) + 1
        self._attempt_counter[step.name] = attempt
        self.calls.append((step.name, attempt))
        outcome = self.script.pop(0) if self.script else StepResult(rows_affected=0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class HangingExecutor:
    async def execute(self, step: Step, ctx: RunContext) -> StepResult:
        await asyncio.sleep(60)  # will be cancelled by wait_for(timeout=...)
        return StepResult()


async def _noop_sleep(_secs: float) -> None:
    """Stub for the runner's clock so backoff delays don't actually pause tests."""


def _make_jobs_file(toml: str, tmp_path) -> JobsFile:
    path = tmp_path / "jobs.toml"
    path.write_text(toml, encoding="utf-8")
    return load_jobs(path).config


def _make_job(tmp_path, toml: str):
    return _make_jobs_file(toml, tmp_path).jobs[0]


# --------------------------------------------------------------------------- #
# happy path
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_happy_path_marks_succeeded_and_records_step_rows(jobs_db, tmp_path) -> None:
    job = _make_job(tmp_path, """
[[jobs]]
id = "happy"

[[jobs.steps]]
type = "sql_query"
name = "first"
connector = "c"
query = "q1"

[[jobs.steps]]
type = "sql_query"
name = "second"
connector = "c"
query = "q2"
""")
    executor = RecordingExecutor([
        StepResult(rows_affected=3),
        StepResult(rows_affected=4),
    ])
    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: executor}, sleep=_noop_sleep)

    run = await runner.run(job, ManualTrigger(triggered_by="alice"))

    assert run.state == RunState.SUCCEEDED.value
    assert run.rows_affected == 7
    assert run.finished_at is not None
    assert run.triggered_by == "alice"
    assert executor.calls == [("first", 1), ("second", 1)]

    # Verify the persisted step rows match
    async with jobs_db.session() as s:
        rows = (await s.execute(select(StepRun).order_by(StepRun.step_index))).scalars().all()
    assert [r.step_name for r in rows] == ["first", "second"]
    assert all(r.state == RunState.SUCCEEDED.value for r in rows)
    assert [r.rows_affected for r in rows] == [3, 4]


# --------------------------------------------------------------------------- #
# step failure + retry
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_step_failure_after_retries_marks_job_failed_and_skips_remaining(jobs_db, tmp_path) -> None:
    job = _make_job(tmp_path, """
[[jobs]]
id = "with-retry"

[jobs.retry]
attempts = 3
backoff = "fixed"
base_seconds = 0

[[jobs.steps]]
type = "sql_query"
name = "broken"
connector = "c"
query = "q"

[[jobs.steps]]
type = "sql_query"
name = "never-runs"
connector = "c"
query = "q2"
""")
    # The first step will fail on every attempt → all 3 attempts consumed.
    executor = RecordingExecutor([
        StepFailed("boom 1"),
        StepFailed("boom 2"),
        StepFailed("boom 3"),
    ])
    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: executor}, sleep=_noop_sleep)

    run = await runner.run(job, ManualTrigger(triggered_by="bob"))

    assert run.state == RunState.FAILED.value
    # Three attempts of `broken` happened; `never-runs` never ran.
    assert executor.calls == [("broken", 1), ("broken", 2), ("broken", 3)]

    # The persisted step rows: 3 attempts of `broken` (all FAILED) + 1 SKIPPED for `never-runs`.
    async with jobs_db.session() as s:
        rows = (await s.execute(
            select(StepRun).order_by(StepRun.step_index, StepRun.attempt)
        )).scalars().all()
    assert len(rows) == 4
    broken = [r for r in rows if r.step_name == "broken"]
    assert [r.attempt for r in broken] == [1, 2, 3]
    assert all(r.state == RunState.FAILED.value for r in broken)
    assert "boom 3" in (broken[-1].error_message or "")
    skipped = [r for r in rows if r.step_name == "never-runs"]
    assert len(skipped) == 1 and skipped[0].state == RunState.CANCELED.value


@pytest.mark.asyncio
async def test_step_retried_then_succeeds(jobs_db, tmp_path) -> None:
    """A flaky step that fails twice then succeeds — the job ends SUCCEEDED."""
    job = _make_job(tmp_path, """
[[jobs]]
id = "flaky"

[jobs.retry]
attempts = 3
backoff = "fixed"
base_seconds = 0

[[jobs.steps]]
type = "sql_query"
name = "flaky"
connector = "c"
query = "q"
""")
    executor = RecordingExecutor([
        StepFailed("transient 1"),
        StepFailed("transient 2"),
        StepResult(rows_affected=42),
    ])
    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: executor}, sleep=_noop_sleep)
    run = await runner.run(job, ManualTrigger(triggered_by="x"))

    assert run.state == RunState.SUCCEEDED.value
    assert run.rows_affected == 42
    assert executor.calls == [("flaky", 1), ("flaky", 2), ("flaky", 3)]


@pytest.mark.asyncio
async def test_unexpected_exception_treated_as_retryable_failure(jobs_db, tmp_path) -> None:
    """A non-StepFailed Exception (a bug) still consumes a retry attempt — we'd
    rather retry once than silently lose the run."""
    job = _make_job(tmp_path, """
[[jobs]]
id = "buggy"

[jobs.retry]
attempts = 2
backoff = "fixed"
base_seconds = 0

[[jobs.steps]]
type = "sql_query"
name = "bug"
connector = "c"
query = "q"
""")
    executor = RecordingExecutor([
        ValueError("unexpected"),
        ValueError("still unexpected"),
    ])
    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: executor}, sleep=_noop_sleep)
    run = await runner.run(job, ManualTrigger(triggered_by="x"))

    assert run.state == RunState.FAILED.value
    async with jobs_db.session() as s:
        rows = (await s.execute(select(StepRun))).scalars().all()
    assert all(r.state == RunState.FAILED.value for r in rows)
    # The error message wraps the original exception type for visibility.
    assert any("ValueError" in (r.error_message or "") for r in rows)


# --------------------------------------------------------------------------- #
# backoff math (pure function — no I/O)
# --------------------------------------------------------------------------- #


def test_backoff_delay_no_policy() -> None:
    assert compute_backoff_delay(None, 1) == 0.0
    assert compute_backoff_delay(None, 5) == 0.0


def test_backoff_delay_first_attempt_is_zero() -> None:
    policy = JobRetry(attempts=3, backoff=BackoffKind.FIXED, base_seconds=60)
    assert compute_backoff_delay(policy, 1) == 0.0


def test_backoff_delay_fixed() -> None:
    policy = JobRetry(attempts=3, backoff=BackoffKind.FIXED, base_seconds=30)
    assert compute_backoff_delay(policy, 2) == 30.0
    assert compute_backoff_delay(policy, 3) == 30.0


def test_backoff_delay_exponential_grows() -> None:
    policy = JobRetry(attempts=4, backoff=BackoffKind.EXPONENTIAL, base_seconds=10)
    # attempt=2 → 10 + jitter[0,1) ; attempt=3 → 20 + jitter ; attempt=4 → 40 + jitter
    d2 = compute_backoff_delay(policy, 2)
    d3 = compute_backoff_delay(policy, 3)
    d4 = compute_backoff_delay(policy, 4)
    assert 10.0 <= d2 < 11.0
    assert 20.0 <= d3 < 21.0
    assert 40.0 <= d4 < 41.0


# --------------------------------------------------------------------------- #
# idempotency
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_duplicate_scheduled_fire_returns_same_run(jobs_db, tmp_path) -> None:
    """Two ``ScheduledTrigger``s with the same fired_at → second call resolves
    to the same JobRun row (UNIQUE constraint catches the duplicate)."""
    job = _make_job(tmp_path, """
[[jobs]]
id = "scheduled"

[[jobs.steps]]
type = "sql_query"
name = "one"
connector = "c"
query = "q"
""")
    fire_at = datetime(2026, 5, 22, 2, 30, tzinfo=timezone.utc)

    executor = RecordingExecutor([StepResult(rows_affected=1)])
    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: executor}, sleep=_noop_sleep)

    run1 = await runner.run(job, ScheduledTrigger(fired_at=fire_at))
    # Second call with the same fired_at hits the UNIQUE constraint and returns
    # the existing (now SUCCEEDED) run. The executor is NOT called a second time.
    run2 = await runner.run(job, ScheduledTrigger(fired_at=fire_at))

    assert run1.id == run2.id
    assert run1.state == RunState.SUCCEEDED.value
    assert len(executor.calls) == 1  # only the first call ran the step


@pytest.mark.asyncio
async def test_manual_triggers_each_get_their_own_run(jobs_db, tmp_path) -> None:
    job = _make_job(tmp_path, """
[[jobs]]
id = "many-manuals"

[[jobs.steps]]
type = "sql_query"
name = "one"
connector = "c"
query = "q"
""")
    executor = RecordingExecutor([
        StepResult(rows_affected=1),
        StepResult(rows_affected=2),
        StepResult(rows_affected=3),
    ])
    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: executor}, sleep=_noop_sleep)

    runs = []
    for _ in range(3):
        runs.append(await runner.run(job, ManualTrigger(triggered_by="alice")))

    assert len({r.id for r in runs}) == 3
    assert [r.rows_affected for r in runs] == [1, 2, 3]


# --------------------------------------------------------------------------- #
# cancellation + timeout
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_step_timeout_fails_and_retries(jobs_db, tmp_path) -> None:
    """A step that exceeds ``timeout_seconds`` is failed (and retried if policy says so)."""
    job = _make_job(tmp_path, """
[[jobs]]
id = "timeout"

[jobs.retry]
attempts = 2
backoff = "fixed"
base_seconds = 0

[[jobs.steps]]
type = "sql_query"
name = "hangs"
connector = "c"
query = "q"
timeout_seconds = 1
""")
    runner = JobRunner(
        jobs_db, {StepType.SQL_QUERY: HangingExecutor()}, sleep=_noop_sleep,
    )
    run = await runner.run(job, ManualTrigger(triggered_by="x"))

    assert run.state == RunState.FAILED.value
    async with jobs_db.session() as s:
        rows = (await s.execute(select(StepRun))).scalars().all()
    # Two attempts, both timed out
    assert len(rows) == 2
    assert all("timed out" in (r.error_message or "") for r in rows)


@pytest.mark.asyncio
async def test_unknown_step_type_fails_with_clear_message(jobs_db, tmp_path) -> None:
    job = _make_job(tmp_path, """
[[jobs]]
id = "no-executor"

[[jobs.steps]]
type = "http"
name = "fetch"
url = "https://example.test/ping"
""")
    # No HTTP executor registered → runner can't find one.
    runner = JobRunner(jobs_db, {}, sleep=_noop_sleep)
    run = await runner.run(job, ManualTrigger(triggered_by="x"))

    assert run.state == RunState.FAILED.value
    async with jobs_db.session() as s:
        rows = (await s.execute(select(StepRun))).scalars().all()
    assert len(rows) == 1
    assert "no executor" in (rows[0].error_message or "").lower()


@pytest.mark.asyncio
async def test_asyncio_cancellation_propagates_and_marks_canceled(jobs_db, tmp_path) -> None:
    """If the caller cancels the runner's task, the in-flight run is marked
    CANCELED and the CancelledError propagates (so the caller sees it too)."""
    job = _make_job(tmp_path, """
[[jobs]]
id = "to-cancel"

[[jobs.steps]]
type = "sql_query"
name = "slow"
connector = "c"
query = "q"
""")
    started = asyncio.Event()

    class SignalStartThenWait:
        async def execute(self, step, ctx):
            started.set()
            await asyncio.sleep(60)
            return StepResult()

    runner = JobRunner(
        jobs_db, {StepType.SQL_QUERY: SignalStartThenWait()}, sleep=_noop_sleep,
    )
    task = asyncio.create_task(runner.run(job, ManualTrigger(triggered_by="x")))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    # The JobRun row should be CANCELED
    async with jobs_db.session() as s:
        from liberty.jobs.models import JobRun
        runs = (await s.execute(select(JobRun))).scalars().all()
    assert len(runs) == 1 and runs[0].state == RunState.CANCELED.value


# --------------------------------------------------------------------------- #
# per-step enable (jobs.toml `enabled = false` + per-fire `step_enabled` override)
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_disabled_step_in_jobs_toml_is_skipped_and_downstream_steps_run(
    jobs_db, tmp_path,
) -> None:
    """A step with ``enabled = false`` in jobs.toml is recorded as CANCELED
    (``error_message = 'skipped: disabled'``) — the runner walks past it and
    keeps executing the next steps. The run as a whole still SUCCEEDS."""
    job = _make_job(tmp_path, """
[[jobs]]
id = "with-disabled"

[[jobs.steps]]
type = "sql_query"
name = "first"
connector = "c"
query = "q1"

[[jobs.steps]]
type = "sql_query"
name = "skipped-one"
connector = "c"
query = "q2"
enabled = false

[[jobs.steps]]
type = "sql_query"
name = "third"
connector = "c"
query = "q3"
""")
    executor = RecordingExecutor([
        StepResult(rows_affected=10),
        StepResult(rows_affected=30),
    ])
    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: executor}, sleep=_noop_sleep)

    run = await runner.run(job, ManualTrigger(triggered_by="alice"))

    assert run.state == RunState.SUCCEEDED.value
    # Disabled step was never called — only first + third.
    assert executor.calls == [("first", 1), ("third", 1)]
    # Total rows: 10 + 30 — the disabled step contributes nothing.
    assert run.rows_affected == 40

    async with jobs_db.session() as s:
        rows = (await s.execute(select(StepRun).order_by(StepRun.step_index))).scalars().all()
    assert [r.step_name for r in rows] == ["first", "skipped-one", "third"]
    states = [r.state for r in rows]
    assert states == [
        RunState.SUCCEEDED.value,
        RunState.CANCELED.value,  # disabled
        RunState.SUCCEEDED.value,
    ]
    assert rows[1].error_message == "skipped: disabled"


@pytest.mark.asyncio
async def test_per_fire_step_enabled_override_can_disable_an_enabled_step(
    jobs_db, tmp_path,
) -> None:
    """Per-fire ``step_enabled = {step_name: False}`` wins over the saved
    ``enabled = true`` — used by the Run-with-parameters modal toggle."""
    job = _make_job(tmp_path, """
[[jobs]]
id = "override-off"

[[jobs.steps]]
type = "sql_query"
name = "a"
connector = "c"
query = "q1"

[[jobs.steps]]
type = "sql_query"
name = "b"
connector = "c"
query = "q2"
""")
    executor = RecordingExecutor([StepResult(rows_affected=1)])
    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: executor}, sleep=_noop_sleep)

    trigger = ManualTrigger(triggered_by="alice")
    run = await runner.create_run(job, trigger)
    run = await runner.execute_run(
        job, trigger, run,
        step_enabled_overrides={"b": False},
    )

    assert run.state == RunState.SUCCEEDED.value
    assert executor.calls == [("a", 1)]  # b was disabled per-fire

    async with jobs_db.session() as s:
        rows = (await s.execute(select(StepRun).order_by(StepRun.step_index))).scalars().all()
    assert [r.state for r in rows] == [RunState.SUCCEEDED.value, RunState.CANCELED.value]
    assert rows[1].error_message == "skipped: disabled"


@pytest.mark.asyncio
async def test_per_fire_step_enabled_override_can_re_enable_a_disabled_step(
    jobs_db, tmp_path,
) -> None:
    """The reverse case — jobs.toml has ``enabled = false`` but the per-fire
    override flips it back on. Lets operators run a normally-off maintenance
    step ad-hoc without editing the TOML."""
    job = _make_job(tmp_path, """
[[jobs]]
id = "override-on"

[[jobs.steps]]
type = "sql_query"
name = "normally-off"
connector = "c"
query = "q1"
enabled = false
""")
    executor = RecordingExecutor([StepResult(rows_affected=99)])
    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: executor}, sleep=_noop_sleep)

    trigger = ManualTrigger(triggered_by="alice")
    run = await runner.create_run(job, trigger)
    run = await runner.execute_run(
        job, trigger, run,
        step_enabled_overrides={"normally-off": True},
    )

    assert run.state == RunState.SUCCEEDED.value
    assert executor.calls == [("normally-off", 1)]
    assert run.rows_affected == 99


@pytest.mark.asyncio
async def test_on_finished_hook_sees_the_terminal_state(tmp_path, jobs_db) -> None:
    """The runner awaits ``on_finished(job, run, state, error, duration)`` after every terminal
    state (the notification rules hang here); a hook that raises never changes the outcome."""
    job = _make_job(tmp_path, """
[[jobs]]
id = "hooked"

[[jobs.steps]]
type = "sql_query"
name = "only"
connector = "c"
query = "q1"
""")
    seen: list[tuple] = []

    async def hook(job_obj, run, state, error, duration):
        seen.append((job_obj.id, run.id, state, error, duration))
        raise RuntimeError("the hook is broken")

    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: RecordingExecutor([StepResult(rows_affected=1)])}, sleep=_noop_sleep, on_finished=hook)
    run = await runner.run(job, ManualTrigger(triggered_by="alice"))
    assert run.state == RunState.SUCCEEDED.value
    assert seen and seen[0][0] == "hooked" and seen[0][1] == run.id and seen[0][2] == "SUCCEEDED" and seen[0][3] is None and seen[0][4] is not None
    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: RecordingExecutor([StepFailed("nope")])}, sleep=_noop_sleep, on_finished=hook)
    run = await runner.run(job, ManualTrigger(triggered_by="alice"))
    assert run.state == RunState.FAILED.value and seen[-1][2] == "FAILED" and "nope" in (seen[-1][3] or "")


# --------------------------------------------------------------------------- #
# continue_on_failure: independent steps in one job
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_continue_on_failure_runs_the_next_steps_and_fails_the_run(jobs_db, tmp_path) -> None:
    """nomasx1-collect-all chains independent collections: one failing (a database step) must
    not skip the others — they run, the failed one is recorded, the run ends FAILED naming it."""
    job = _make_job(tmp_path, """
[[jobs]]
id = "collect"

[jobs.step_defaults]
continue_on_failure = true

[[jobs.steps]]
type = "sql_query"
name = "security"
connector = "c"
query = "q"

[[jobs.steps]]
type = "sql_query"
name = "database"
connector = "c"
query = "q"

[[jobs.steps]]
type = "sql_query"
name = "refresh"
connector = "c"
query = "q"
""")
    executor = RecordingExecutor([
        StepResult(rows_affected=3),
        StepFailed("ORA-00942: table or view does not exist"),
        StepResult(rows_affected=1),
    ])
    run = await JobRunner(jobs_db, {StepType.SQL_QUERY: executor}, sleep=_noop_sleep).run(job, ManualTrigger(triggered_by="t"))
    assert executor.calls == [("security", 1), ("database", 1), ("refresh", 1)]   # nothing skipped
    assert run.state == RunState.FAILED.value
    assert run.error_message == "1 step(s) failed, the others ran — database: ORA-00942: table or view does not exist"
    assert run.rows_affected == 4
    async with jobs_db.session() as s:
        rows = (await s.execute(select(StepRun).order_by(StepRun.step_index))).scalars().all()
    assert [(r.step_name, r.state) for r in rows] == [
        ("security", RunState.SUCCEEDED.value), ("database", RunState.FAILED.value), ("refresh", RunState.SUCCEEDED.value),
    ]


@pytest.mark.asyncio
async def test_without_continue_on_failure_a_failed_step_still_stops_the_job(jobs_db, tmp_path) -> None:
    job = _make_job(tmp_path, """
[[jobs]]
id = "chain"

[[jobs.steps]]
type = "sql_query"
name = "first"
connector = "c"
query = "q"

[[jobs.steps]]
type = "sql_query"
name = "second"
connector = "c"
query = "q"
""")
    executor = RecordingExecutor([StepFailed("boom")])
    run = await JobRunner(jobs_db, {StepType.SQL_QUERY: executor}, sleep=_noop_sleep).run(job, ManualTrigger(triggered_by="t"))
    assert executor.calls == [("first", 1)]
    assert run.state == RunState.FAILED.value and run.error_message == "boom"



@pytest.mark.asyncio
async def test_a_step_turned_off_for_the_install_never_runs(jobs_db, tmp_path) -> None:
    """``disabled_steps``: not even a run that selects every step (``step_enabled``) runs it; it is
    recorded as skipped, not failed."""
    job = _make_job(tmp_path, """
[[jobs]]
id = "collect"
disabled_steps = ["ldap"]

[[jobs.steps]]
type = "sql_query"
name = "security"
connector = "c"
query = "q"

[[jobs.steps]]
type = "sql_query"
name = "ldap"
connector = "c"
query = "q"
enabled = false
""")
    executor = RecordingExecutor([])
    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: executor}, sleep=_noop_sleep)
    run = await runner.run(job, ManualTrigger(triggered_by="t"), step_enabled_overrides={"security": True, "ldap": True})
    assert executor.calls == [("security", 1)]
    assert run.state == RunState.SUCCEEDED.value
    async with jobs_db.session() as s:
        rows = (await s.execute(select(StepRun).order_by(StepRun.step_index))).scalars().all()
    assert [(r.step_name, r.state, r.error_message) for r in rows] == [
        ("security", RunState.SUCCEEDED.value, None),
        ("ldap", RunState.CANCELED.value, "skipped: turned off for this install"),
    ]


# --------------------------------------------------------------------------- #
# the environment a run is for
# --------------------------------------------------------------------------- #


async def test_a_run_says_its_environment_and_its_steps_follow_it(jobs_db, tmp_path) -> None:
    """The step's own pool, else the job's, else the one picked on the page the run was started from — kept on the
    run so the history says which environment it was for; none of them: no pool (the main database)."""
    from liberty.connectors.api import current_pool

    seen: list[tuple[str, str | None]] = []

    class Looking:
        async def execute(self, step: Step, ctx: RunContext) -> StepResult:
            seen.append((step.name, current_pool.get()))
            return StepResult(rows_affected=0)

    def job(extra: str):
        return _make_job(tmp_path, f"""
[[jobs]]
id = "env"
{extra}
[[jobs.steps]]
type = "sql_query"
name = "plain"
connector = "c"
query = "q"

[[jobs.steps]]
type = "sql_query"
name = "own"
connector = "c"
query = "q"
pool = "step_pool"
""")

    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: Looking()}, sleep=_noop_sleep)
    run = await runner.run(job(""), ManualTrigger(triggered_by="alice"))
    assert run.pool is None and seen == [("plain", None), ("own", "step_pool")]

    seen.clear()
    token = current_pool.set("page_pool")                      # started from a page with this pool picked
    try:
        run = await runner.run(job(""), ManualTrigger(triggered_by="alice"))
        assert run.pool == "page_pool" and seen == [("plain", "page_pool"), ("own", "step_pool")]
        seen.clear()
        run = await runner.run(job('pool = "job_pool"'), ManualTrigger(triggered_by="alice"))
        assert run.pool == "job_pool" and seen == [("plain", "job_pool"), ("own", "step_pool")]
    finally:
        current_pool.reset(token)


# --------------------------------------------------------------------------- #
# the server's shutdown: the runs in flight waited for, then cancelled and recorded
# --------------------------------------------------------------------------- #


def _two_step_job(tmp_path, job_id: str):
    return _make_job(tmp_path, f"""
[[jobs]]
id = "{job_id}"

[[jobs.steps]]
type = "sql_query"
name = "work"
connector = "c"
query = "q"
""")


class _Lasts:
    """A step that lasts *seconds* (real time) and says when it started."""

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds
        self.started = asyncio.Event()

    async def execute(self, step, ctx):
        self.started.set()
        await asyncio.sleep(self.seconds)
        return StepResult()


async def _runs(jobs_db) -> list:
    from liberty.jobs.models import JobRun
    async with jobs_db.session() as s:
        return list((await s.execute(select(JobRun).order_by(JobRun.job_id))).scalars().all())


@pytest.mark.asyncio
async def test_shutdown_waits_for_a_run_that_ends_in_time(jobs_db, tmp_path) -> None:
    step = _Lasts(0.2)
    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: step}, sleep=_noop_sleep)
    task = asyncio.create_task(runner.run(_two_step_job(tmp_path, "short"), ManualTrigger(triggered_by="x")))
    await step.started.wait()
    assert await runner.stop_runs(wait=5) == {"finished": 1, "cancelled": 0}
    await task
    (run,) = await _runs(jobs_db)
    assert run.state == RunState.SUCCEEDED.value


@pytest.mark.asyncio
async def test_shutdown_cancels_and_records_what_is_still_running(jobs_db, tmp_path) -> None:
    step = _Lasts(60)
    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: step}, sleep=_noop_sleep)
    task = asyncio.create_task(runner.run(_two_step_job(tmp_path, "long"), ManualTrigger(triggered_by="x")))
    await step.started.wait()
    assert await runner.stop_runs(wait=0.2) == {"finished": 0, "cancelled": 1}
    assert task.done() and task.cancelled()
    (run,) = await _runs(jobs_db)
    assert (run.state, run.error_message) == (RunState.CANCELED.value, "stopped: server shutdown")
    assert runner.active_run_ids == frozenset()


@pytest.mark.asyncio
async def test_shutdown_with_no_wait_cancels_at_once_and_nothing_running_is_a_no_op(jobs_db, tmp_path) -> None:
    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: _Lasts(60)}, sleep=_noop_sleep)
    assert await runner.stop_runs(wait=30) == {"finished": 0, "cancelled": 0}           # returns at once
    step = _Lasts(60)
    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: step}, sleep=_noop_sleep)
    asyncio.create_task(runner.run(_two_step_job(tmp_path, "now"), ManualTrigger(triggered_by="x")))
    await step.started.wait()
    assert await runner.stop_runs(wait=0) == {"finished": 0, "cancelled": 1}


@pytest.mark.asyncio
async def test_a_cancel_without_a_reason_keeps_its_message(jobs_db, tmp_path) -> None:
    step = _Lasts(60)
    runner = JobRunner(jobs_db, {StepType.SQL_QUERY: step}, sleep=_noop_sleep)
    task = asyncio.create_task(runner.run(_two_step_job(tmp_path, "by-hand"), ManualTrigger(triggered_by="x")))
    await step.started.wait()
    (run_id,) = runner.active_run_ids
    assert runner.cancel(run_id)
    with pytest.raises(asyncio.CancelledError):
        await task
    (run,) = await _runs(jobs_db)
    assert (run.state, run.error_message) == (RunState.CANCELED.value, "cancelled mid-run")


@pytest.mark.asyncio
async def test_shutdown_also_stops_a_run_task_not_started_yet(jobs_db) -> None:
    """A run started by hand is registered once its task marked it RUNNING: a task created just before the stop
    is waited for, then cancelled, all the same (its run stays QUEUED for the start-up recovery)."""
    runner = JobRunner(jobs_db, {}, sleep=_noop_sleep)
    finished = asyncio.create_task(asyncio.sleep(0.05))
    stuck = asyncio.create_task(asyncio.sleep(60))
    runner.track(finished)
    runner.track(stuck)
    assert await runner.stop_runs(wait=0.5) == {"finished": 1, "cancelled": 1}
    assert stuck.cancelled() and finished.done() and not finished.cancelled()
