"""liberty.notify.events.drain — the notifications still being sent are waited for (shutdown, reload), at most a while."""
from __future__ import annotations

import asyncio
import time

import pytest

from liberty.notify import events


@pytest.mark.asyncio
async def test_drain_waits_for_what_is_sending() -> None:
    done: list[str] = []

    async def send(name: str, seconds: float) -> None:
        await asyncio.sleep(seconds)
        done.append(name)

    events._spawn(send("quick", 0.05))
    await events.drain(timeout=5)
    assert done == ["quick"] and not events._pending


@pytest.mark.asyncio
async def test_drain_gives_up_after_its_timeout_and_the_send_goes_on() -> None:
    done: list[str] = []

    async def slow() -> None:
        await asyncio.sleep(0.5)
        done.append("slow")

    task = events._spawn(slow())
    started = time.monotonic()
    await events.drain(timeout=0.1)
    assert time.monotonic() - started < 0.4 and done == [] and not task.cancelled()   # not cancelled by the wait
    await task
    assert done == ["slow"]
