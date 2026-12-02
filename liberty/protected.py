"""The protected pools: the databases holding Liberty's OWN stores — the accounts and roles (``ly2_*`` of the auth
backend), the nomaflow run history and the job approvals, the change packages, the saved views and conversations, the
inbox, the kept answers, the AI usage record, the cutover plans, the connected OAuth clients. A statement there may make
anybody a superuser (``UPDATE ly2_user SET is_superuser = true``), so what is not a superuser never reaches them through
the builders: no free SQL, no table, no interface, no schema read, no connector added or changed on one — and a job
step that does needs a superuser's approval (:mod:`liberty.jobs.approval`).

Pure: no web layer. :func:`protected_pools` reads the running installation (``app.state``) at call time, so a reload
that moves a store moves the protection with it."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

#: The settings sections whose ``pool`` holds a framework store (the auth one also holds the saved views, the kept
#: answers, the AI usage, the cutover plans and the OAuth grants — liberty.runtime builds them there).
_STORE_SECTIONS = ("auth", "jobs", "changesets", "notify")


def _store_pools(obj: Any, depth: int, seen: set[int]) -> Iterable[str]:
    """The pools of the framework stores reachable from *obj*: an object with a ``create_schema`` (every store made
    through :func:`liberty.schema_sync.sync_tables`) and its ``_pool_name``."""
    if obj is None or id(obj) in seen or isinstance(obj, (str, bytes, int, float, bool, dict, list, tuple, set)):
        return
    seen.add(id(obj))
    pool = getattr(obj, "_pool_name", None)
    if isinstance(pool, str) and pool and callable(getattr(obj, "create_schema", None)):
        yield pool
    if depth <= 0:
        return
    try:
        children = list(vars(obj).values())
    except TypeError:                                           # __slots__, a builtin: nothing more to look into
        return
    for child in children:
        yield from _store_pools(child, depth - 1, seen)


def protected_pools(state: Any) -> frozenset[str]:
    """The pools holding Liberty's own stores on this installation: the pool of each store section of the settings
    (``[auth] pool`` — the auth tables when the backend is ``db``, and the views, kept answers, AI usage, cutover, OAuth
    grants always —, ``[jobs]``, ``[changesets]``, ``[notify]``), and the pool of every store found on *state*."""
    out: set[str] = set()
    settings = getattr(state, "settings", None)
    for section in _STORE_SECTIONS:
        pool = getattr(getattr(settings, section, None), "pool", None)
        if isinstance(pool, str) and pool:
            out.add(pool)
    holders = getattr(state, "_state", None)
    values = holders.values() if isinstance(holders, dict) else (vars(state).values() if hasattr(state, "__dict__") else ())
    seen: set[int] = set()
    for value in list(values):
        out.update(_store_pools(value, 2, seen))
    return frozenset(out)


def raw_connector_pools(raw: Any) -> set[str]:
    """The pools a connector of ``connectors.toml`` (its raw table) runs on: a SQL connector's ``pool`` (``default``
    when not said) and ``pools``; nothing for an API connector (a server, not a database)."""
    if not isinstance(raw, dict) or raw.get("type", "sql") != "sql":
        return set()
    out = {str(raw.get("pool") or "default")}
    out.update(str(p) for p in (raw.get("pools") or []) if p)
    return out


def connector_pools(registry: Any, name: str | None) -> set[str]:
    """The pools the loaded SQL connector *name* may run on (``[pool] + pools``); empty for an API connector or an
    unknown name."""
    if not name or registry is None:
        return set()
    try:
        conn = registry.sql(name)
    except Exception:  # noqa: BLE001 — not a SQL connector, or not there: no database of its own
        return set()
    allowed = getattr(conn, "allowed_pools", None)
    return set(allowed) if allowed else {getattr(conn, "pool_name", "")} - {""}


def step_pools(state: Any, step: Any) -> set[str]:
    """The databases a job step reads or writes: the SQL connectors it names (``connector``, ``target_connector``,
    ``refuse_connector``, its source and target), the pools it names, the source and target of the interface it runs."""
    registry = getattr(state, "connectors", None)
    out: set[str] = set()
    for name in (getattr(step, "connector", None), getattr(step, "target_connector", None), getattr(step, "refuse_connector", None)):
        out |= connector_pools(registry, name)
    for side in (getattr(step, "source", None), getattr(step, "target", None)):
        if side is not None:
            out |= connector_pools(registry, getattr(side, "connector", None))
            if getattr(side, "pool", None):
                out.add(side.pool)
    if getattr(step, "pool", None):
        out.add(step.pool)
    iface_id = getattr(step, "interface", None)
    if iface_id:
        out |= interface_pools(_interface_of(state, iface_id))
    return out


def interface_pools(iface: Any) -> set[str]:
    """The databases an interface reads and writes (its source's pool, its target's)."""
    if iface is None:
        return set()
    return {p for p in (getattr(getattr(iface, "source", None), "pool", None), getattr(getattr(iface, "target", None), "pool", None)) if p}


def _interface_of(state: Any, iface_id: str) -> Any:
    settings = getattr(state, "settings", None)
    path = getattr(getattr(settings, "interfaces", None), "config_path", None)
    if not path:
        return None
    try:
        from liberty.etl.interfaces import load_interfaces

        return load_interfaces(path).interfaces.get(iface_id)
    except Exception:  # noqa: BLE001 — an interfaces file that cannot be read: the run says so itself
        return None


def step_touches_protected(state: Any, step: Any) -> bool:
    """Whether a job step reads or writes a protected pool (:func:`protected_pools`)."""
    if state is None:
        return False
    return bool(step_pools(state, step) & protected_pools(state))
