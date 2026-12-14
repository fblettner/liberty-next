"""``interface`` step: run an interface of ``interfaces.toml`` (:mod:`liberty.etl.interfaces`) — a source (a table, a
query or an API endpoint) read, transformed, written to a target, in one transaction. A job runs several in order and is scheduled like any other.
The file is read at each run (an interface changed in the studio is the one run next). ``full = true`` on the step: a
delta interface reads every row this time and its watermark is set anew."""

from __future__ import annotations

import logging
from typing import Any

from liberty.jobs.schema import Step, StepType
from liberty.jobs.steps.base import RunContext, StepFailed, StepResult

_log = logging.getLogger(__name__)


class InterfaceStepExecutor:
    def __init__(self, connectors: Any, *, settings: Any = None) -> None:
        self._connectors = connectors
        self._settings = settings

    async def execute(self, step: Step, ctx: RunContext) -> StepResult:
        if step.type is not StepType.INTERFACE:
            raise StepFailed(f"InterfaceStepExecutor received a step of type {step.type.value!r}")
        from liberty.etl.interfaces import InterfaceError, load_interfaces, run

        path = getattr(getattr(self._settings, "interfaces", None), "config_path", None)
        if path is None:
            raise StepFailed("interface step: no interfaces file configured ([interfaces] config_path)")
        try:
            found = load_interfaces(path).interfaces.get(step.interface or "")
        except InterfaceError as exc:
            raise StepFailed(f"interface step {step.name!r}: {exc}") from exc
        if found is None:
            raise StepFailed(f"interface step {step.name!r}: no interface {step.interface!r} in {path}")
        try:
            done = await run(self._connectors, found, name=step.interface or "", full=step.full)
        except InterfaceError as exc:
            raise StepFailed(f"interface {step.interface}: {exc}") from exc
        except Exception as exc:  # noqa: BLE001 — the database's own words
            raise StepFailed(f"interface {step.interface}: {str(getattr(exc, 'orig', exc)).splitlines()[0][:400]}") from exc
        _log.info("nomaflow.interface run=%s step=%r interface=%s load=%s since=%s read=%d written=%d deleted=%s calls=%s", ctx.run_id, step.name,
                  step.interface, done.get("load"), done.get("since") or "-", done["read"], done["written"], done.get("deleted", "-"), done.get("calls", "-"))
        # what the run did, in a line — full or delta (from when), an API source's calls, the rows removed, and where it
        # stopped when it reached its cap
        said = (f"{done['read']} row(s) read" + (f" through {done['calls']} call(s)" if "calls" in done else "")
                + ("" if found.load != "delta" else f" (delta since {done['since']})" if done.get("load") == "delta" else " (full)")
                + f", {done['written']} written to {done['target']}"
                + (f" (environment {done['environment']})" if done.get("environment") else "")
                + (f", {done['deleted']} removed (deleted at the source)" if "deleted" in done else ""))
        return StepResult(rows_affected=done["written"], extras=done, log_excerpt=said + (f" — {done['note']}" if done.get("note") else ""))
