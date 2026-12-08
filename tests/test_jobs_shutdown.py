"""The server's shutdown and the jobs: no new fire, the runs in flight waited for, the scheduler stopped last."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from liberty.config import JobsSettings
from liberty.jobs.wiring import shutdown_nomaflow


@pytest.mark.asyncio
async def test_no_new_fire_then_the_runs_then_the_scheduler() -> None:
    done: list = []

    class Scheduler:
        def pause(self) -> None:
            done.append("pause")

        async def stop(self) -> None:
            done.append("stop")

    class Runner:
        async def stop_runs(self, *, wait: float) -> dict:
            done.append(("runs", wait))
            return {"finished": 0, "cancelled": 0}

    await shutdown_nomaflow(SimpleNamespace(scheduler=Scheduler(), runner=Runner()), wait=30)
    assert done == ["pause", ("runs", 30), "stop"]
    await shutdown_nomaflow(None, wait=30)                     # no nomaflow: nothing to do


def test_the_wait_is_30_seconds_by_default_and_editable_in_the_app_builder() -> None:
    from liberty.web.admin.app_settings import _JOBS_SAFE_KEYS

    assert JobsSettings().shutdown_wait == 30
    assert JobsSettings(shutdown_wait=0).shutdown_wait == 0
    with pytest.raises(ValueError):
        JobsSettings(shutdown_wait=-1)
    assert "shutdown_wait" in _JOBS_SAFE_KEYS
