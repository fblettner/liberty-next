"""A streamed query stops when the browser leaves (liberty.web.connectors._while_connected): the database call still
running is cancelled — asyncpg then asks PostgreSQL to stop the statement (measured on a throwaway PostgreSQL: before,
the statement ran on for nobody; with the watch, it is gone within a second)."""
from __future__ import annotations

import asyncio

from liberty.web import connectors as wc


def test_the_pending_call_is_cancelled_when_the_client_leaves(monkeypatch) -> None:
    monkeypatch.setattr(wc, "DISCONNECT_POLL_S", 0.01)
    state = {"cancelled": False, "checks": 0}

    async def slow_rows():
        yield "meta"
        try:
            await asyncio.sleep(30)            # the database working
        except asyncio.CancelledError:
            state["cancelled"] = True
            raise
        yield "rows"

    async def gone() -> bool:
        state["checks"] += 1
        return state["checks"] > 3

    async def go() -> list[str]:
        return [x async for x in wc._while_connected(slow_rows(), gone, "app.q")]

    assert asyncio.run(asyncio.wait_for(go(), 5)) == ["meta"]
    assert state["cancelled"] is True


def test_without_a_watch_the_rows_go_through() -> None:
    async def rows():
        for x in ("meta", "rows", "done"):
            yield x

    async def go() -> list[str]:
        return [x async for x in wc._while_connected(rows(), None, "app.q")]

    assert asyncio.run(go()) == ["meta", "rows", "done"]
