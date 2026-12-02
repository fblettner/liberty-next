"""The notices an application keeps itself, as the bell reads them (``[sources.<app>]`` of ``notifications.toml``,
:class:`liberty.notify.rules.NoticeSource`): what the application's list function answered, put in the one shape
the bell draws — every field present, of its type, a link only when it is a route of Liberty. Pure."""

from __future__ import annotations

from typing import Any

#: the most a list function is asked for at once
MAX_LIMIT = 100


def _text(v: Any) -> str:
    return "" if v is None else str(v)


def _count(v: Any) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return 0
    return max(0, n)


def _flag(v: Any) -> bool:
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "y")
    return bool(v)


def safe_link(v: Any) -> str | None:
    """A route of Liberty (``/app/…``, ``/screen/…``) — never another site (``//host``, ``https:``) nor a script."""
    s = _text(v).strip()
    if not s.startswith("/") or s.startswith("//") or "\\" in s:
        return None
    return s


def normalise_item(raw: Any) -> dict[str, Any] | None:
    """One notice of a list function's answer, every field defaulted; ``None`` for what is not one (no id)."""
    if not isinstance(raw, dict):
        return None
    nid = _text(raw.get("id")).strip()
    if not nid:
        return None
    meta = raw.get("meta")
    if isinstance(meta, str):
        meta = [meta]
    ran, failed = _count(raw.get("ran")), _count(raw.get("failed"))
    return {
        "id": nid,
        "subject": _text(raw.get("subject")),
        "body": _text(raw.get("body")),
        "at": _text(raw.get("at")),
        "read": _flag(raw.get("read")),
        "link": safe_link(raw.get("link")),
        "meta": [_text(m) for m in meta if _text(m).strip()] if isinstance(meta, list) else [],
        "failed": failed,
        "ran": max(ran, failed),
    }


def normalise_answer(raw: Any) -> dict[str, Any]:
    """A list function's answer as the bell reads it: ``{items, unread, next_before}`` — the items it could read,
    ``unread`` its own count (the unread items' when it gives none), ``next_before`` empty when there is no more."""
    answer = raw if isinstance(raw, dict) else {}
    items = [x for x in (normalise_item(r) for r in answer.get("items") or []) if x is not None]
    unread = _count(answer["unread"]) if answer.get("unread") is not None else sum(1 for x in items if not x["read"])
    nxt = answer.get("next_before")
    return {"items": items, "unread": unread, "next_before": "" if nxt in (None, 0) else _text(nxt)}


def clamp_limit(limit: Any, default: int = 10) -> int:
    """How many a list function is asked for: at least one, at most :data:`MAX_LIMIT`."""
    try:
        n = int(limit)
    except (TypeError, ValueError):
        n = default
    return max(1, min(n, MAX_LIMIT))
