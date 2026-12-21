"""__Label__'s functions: what its pages call (``sdk.call('functions:j_summary')``) and its jobs run.

A function receives what it names among the framework's arguments (``connectors``, ``settings``, ``instance``…) and
the parameters the caller passes; ``**_`` takes the rest. What it returns goes back to the page as JSON. A user calls
it with the permission ``plugin:__app__.functions:<function>`` (the role ``__app___user`` gives them all).
"""
from __future__ import annotations

from typing import Any

#: the application's SQL connector (config/connectors.toml)
CONNECTOR = "__app__"


async def _rows(connectors: Any, query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The rows of one of the connector's queries, the column names in capitals."""
    r = await connectors.sql(CONNECTOR).execute(query, params or {})
    return [{str(k).upper(): v for k, v in dict(x).items()} for x in (r.rows or [])]


async def j_summary(*, connectors: Any, **_: object) -> dict[str, Any]:
    """The items per status — what the home page shows."""
    statuses = await _rows(connectors, "item_counts")
    return {"statuses": statuses, "total": sum(int(s.get("ITEMS") or 0) for s in statuses)}
