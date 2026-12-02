"""What an APPLICATION gives a screen at run time — two functions a screen may name, run as the signed-in user in the
environment picked for the application (the request's ``X-Liberty-Pool``):

* ``Screen.view_from`` — the grid's **default view**, as the application is set up (an installation that changed a
  list's columns in the application sees them in Liberty). It takes the place of the screen's default shared view; a
  user's own view still wins; the screen's ``columns`` keep everything else (dictionary rules, lookups, filters, keys).
* ``Screen.rights_from`` — the **rights** the user holds in the application: an action carrying a ``right``, and
  adding / changing / deleting a record (``add_right`` / ``edit_right`` / ``delete_right``), are offered only when the
  right is granted — to a superuser too: the rights are the application's. Kept :data:`RIGHTS_TTL_S` per function,
  user and environment.

Both are application functions (``module:function``) under ``plugins/`` (the allow-list of ``call_plugin``), run
through :func:`liberty.web.plugins.run_plugin_callable` — the licence and the allow-list hold; the gate is the screen's
own read permission (no ``plugin:`` permission is asked: the function is part of the screen). Each is handed, when it
declares them, ``app`` / ``screen`` (the screen's application and id) and ``language`` (the request's), beside the
framework objects (``connectors`` bound to the environment, ``settings``…).

**The view contract** — the function returns::

    {"name"?: str,                                     # the view's name in the picker (else the default view's)
     "columns": [{"name": str,                         # a column of the screen (any case)
                  "label"?: str, "l"?: {"fr": str},   # its title, per language
                  "hidden"?: bool, "width"?: int,      # hidden: left out of the view (still in the column chooser)
                  "wrap"?: bool, "align"?: "left" | "right" | "center"}],
     "sort"?: {"column": str, "dir": "asc" | "desc"},
     "max_rows"?: int}

normalised by :func:`normalise_view`: the columns it names in its order (the others hidden, still offered), a column
the screen lacks left out (said in the log once), the title in the request's language. A function that fails — or
answers no column of the screen — leaves the screen's own view, said discreetly (``app_view_problem``).

**The rights contract** — the function returns ``{"rights": [str, ...]}`` (the keys granted). A function that fails:
every item asking a right is hidden (the safe side), said once in the log.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import time
from typing import Any, Iterable, Mapping

_log = logging.getLogger(__name__)

#: how long the application may take to answer, before the screen opens without its answer
HOOK_TIMEOUT_S = 10.0
#: how long a user's rights are kept (per function, user and environment); a failure is asked again sooner
RIGHTS_TTL_S = 60.0
FAILED_TTL_S = 15.0

_ALIGNS = ("left", "right", "center")
#: where a screen offers what a user picks himself: the items a right may hide
OFFERED = ("actions", "row_menu", "selection_actions")
#: the three record operations a right may hide, with the screen field naming it and the query it needs
OPERATIONS: tuple[tuple[str, str, str], ...] = (("add", "add_right", "insert_query"), ("edit", "edit_right", "update_query"),
                                                ("delete", "delete_right", "delete_query"))

_rights_kept: dict[tuple[str, str, str], tuple[float, frozenset[str] | None]] = {}
_said: set[tuple[Any, ...]] = set()


class HookError(Exception):
    """An application's function could not give its answer (it failed, answered too late, or out of the contract)."""


def say_once(key: tuple[Any, ...], message: str, *args: Any) -> None:
    """A warning in the log, once per *key* (until :func:`unsay` — a success — clears it)."""
    if key in _said:
        return
    if len(_said) > 5000:
        _said.clear()
    _said.add(key)
    _log.warning(message, *args)


def unsay(key: tuple[Any, ...]) -> None:
    _said.discard(key)


# ── the view ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def _said_in(label: Any, overrides: Any, language: str | None) -> str | None:
    """The title in *language* (``l``: ``fr-FR`` falls back on ``fr``), else the default ``label``."""
    if isinstance(overrides, Mapping) and language:
        said = overrides.get(language) or overrides.get(language.split("-")[0])
        if isinstance(said, str) and said.strip():
            return said.strip()
    return label.strip() if isinstance(label, str) and label.strip() else None


def normalise_view(raw: Any, columns: Iterable[str], *, language: str | None = None) -> tuple[dict[str, Any] | None, list[str]]:
    """An application's view (the contract above) checked against the screen's *columns* (empty: any name is taken):
    ``(view, ignored)`` — *view* ``{name?, columns: [{name, label?, hidden, width?, wrap?, align?}], sort?, max_rows?}``
    with each name spelled as the screen spells it and its title in *language*, ``None`` when nothing of it applies;
    *ignored* the names the screen lacks. Raises :class:`HookError` when *raw* is not a view."""
    if not isinstance(raw, Mapping) or not isinstance(raw.get("columns"), list):
        raise HookError("the answer is not a view: {columns: [{name, …}]} expected")
    known = {c.lower(): c for c in columns}
    seen: set[str] = set()
    out_cols: list[dict[str, Any]] = []
    ignored: list[str] = []
    for c in raw["columns"]:
        name = c.get("name") if isinstance(c, Mapping) else c if isinstance(c, str) else None
        if not isinstance(name, str) or not name.strip():
            continue
        name = name.strip()
        spelled = known.get(name.lower()) if known else name
        if spelled is None:
            ignored.append(name)
            continue
        if spelled.lower() in seen:
            continue
        seen.add(spelled.lower())
        col: dict[str, Any] = {"name": spelled, "hidden": bool(c.get("hidden")) if isinstance(c, Mapping) else False}
        if isinstance(c, Mapping):
            title = _said_in(c.get("label"), c.get("l"), language)
            if title:
                col["label"] = title
            width = c.get("width")
            if isinstance(width, (int, float)) and not isinstance(width, bool) and width > 0:
                col["width"] = int(width)
            if c.get("wrap"):
                col["wrap"] = True
            if c.get("align") in _ALIGNS:
                col["align"] = c["align"]
        out_cols.append(col)
    if not out_cols:
        return None, ignored
    view: dict[str, Any] = {"columns": out_cols}
    if isinstance(raw.get("name"), str) and raw["name"].strip():
        view["name"] = raw["name"].strip()
    sort = raw.get("sort")
    if isinstance(sort, Mapping) and isinstance(sort.get("column"), str):
        spelled = known.get(sort["column"].strip().lower()) if known else sort["column"].strip()
        if spelled:
            view["sort"] = {"column": spelled, "dir": "asc" if str(sort.get("dir") or "").lower() == "asc" else "desc"}
    rows = raw.get("max_rows")
    if isinstance(rows, (int, float, str)) and not isinstance(rows, bool) and str(rows).strip().isdigit() and int(rows) > 0:
        view["max_rows"] = int(rows)
    return view, ignored


# ── the rights ───────────────────────────────────────────────────────────────────────────────────────────────────────

def normalise_rights(raw: Any) -> frozenset[str]:
    """``{rights: [key, …]}`` as the set of keys granted. Raises :class:`HookError` on anything else."""
    rights = raw.get("rights") if isinstance(raw, Mapping) else None
    if not isinstance(rights, (list, tuple, set, frozenset)):
        raise HookError("the answer is not the rights: {rights: [key, …]} expected")
    return frozenset(str(r).strip() for r in rights if isinstance(r, str) and r.strip())


def offered(item: Any, granted: frozenset[str] | None) -> bool:
    """An item (an action, as the browser gets it) is offered: it asks no right, or a right *granted* holds (``None``:
    the rights could not be read — nothing that asks one is offered)."""
    right = item.get("right") if isinstance(item, Mapping) else getattr(item, "right", None)
    right = str(right or "").strip()
    return not right or (granted is not None and right in granted)


def keep_offered(items: Any, granted: frozenset[str] | None) -> Any:
    """*items* without those a right not granted hides."""
    if not isinstance(items, list):
        return items
    return [a for a in items if offered(a, granted)]


def denied_operations(screen: Any, granted: frozenset[str] | None) -> list[str]:
    """Which of ``add`` / ``edit`` / ``delete`` a right not granted takes away on *screen*."""
    out = []
    for op, field, _query in OPERATIONS:
        right = str(getattr(screen, field, None) or "").strip()
        if right and (granted is None or right not in granted):
            out.append(op)
    return out


def apply_rights(body: dict[str, Any], screen: Any, granted: frozenset[str] | None) -> dict[str, Any]:
    """The screen as the browser gets it (``GET /api/screens/{app}/{id}``) with what *granted* does not give taken
    away: the items asking a right not granted (toolbar, row menu, several rows, a form tab's buttons), and the
    record operations whose right is not granted — their query emptied, ``rights_denied`` saying which."""
    out = dict(body)
    for key in OFFERED:
        if key in out:
            out[key] = keep_offered(out[key], granted)
    dialog = out.get("dialog")
    if isinstance(dialog, dict) and isinstance(dialog.get("tabs"), list):
        out["dialog"] = {**dialog, "tabs": [{**t, "actions": keep_offered(t["actions"], granted)} if isinstance(t, dict) and isinstance(t.get("actions"), list) else t
                                            for t in dialog["tabs"]]}
    denied = denied_operations(screen, granted)
    for op, _field, query in OPERATIONS:
        if op in denied:
            out[query] = None
    if "add" in denied:
        out["disable_add"] = True
    if "edit" in denied:
        out["editable"] = False
    out["rights_denied"] = denied
    return out


def forget_rights() -> None:
    """Every kept answer dropped (a test; a reload does not need it: they last a minute)."""
    _rights_kept.clear()


# ── running the application's function ─────────────────────────────────────────────────────────────────────────────

def _declared(target: Any, offered_args: Mapping[str, Any]) -> dict[str, Any]:
    """Of *offered_args*, those the function takes (by name, or through ``**kwargs``)."""
    try:
        params = inspect.signature(target).parameters
    except (TypeError, ValueError):  # pragma: no cover — builtins
        return {}
    if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return dict(offered_args)
    return {k: v for k, v in offered_args.items() if k in params}


async def run_hook(state: Any, principal: Any, connectors: Any, ref: str, *, app: str, screen: str,
                   language: str | None, timeout: float = HOOK_TIMEOUT_S) -> Any:
    """What the application's function *ref* answers for this screen — run as ``/api/plugins/run`` runs it (licence,
    allow-list, the framework objects, the environment), without the ``plugin:`` permission (the screen's read
    permission is the gate). Raises :class:`HookError`."""
    from fastapi import HTTPException

    from liberty.plugins.invoke import PluginInvocationError, resolve_callable
    from liberty.web.plugins import run_plugin_callable

    try:
        target = resolve_callable(ref)
    except PluginInvocationError as exc:
        raise HookError(str(exc)) from exc
    params = _declared(target, {"app": app, "screen": screen, "language": language or ""})
    try:
        result = await asyncio.wait_for(
            run_plugin_callable(state, principal, connectors, ref, params, permission=False, quiet=True), timeout)
    except asyncio.TimeoutError as exc:
        raise HookError(f"{ref}: no answer within {timeout:g} s") from exc
    except HTTPException as exc:
        raise HookError(str(exc.detail)) from exc
    except Exception as exc:  # noqa: BLE001 — whatever it is, the screen opens without it
        raise HookError(f"{ref}: {exc}") from exc
    return result.get("extras") or {}


def _pool() -> str:
    from liberty.connectors.api import current_pool

    return (current_pool.get() or "").strip()


async def rights_of(state: Any, principal: Any, connectors: Any, ref: str, *, app: str, screen: str,
                    language: str | None = None) -> frozenset[str] | None:
    """The rights the signed-in user holds, as the application's function *ref* answers them — kept a minute per
    function, user and environment; ``None`` when they could not be read (said once in the log)."""
    key = (ref, str(getattr(principal, "username", "") or ""), _pool())
    kept = _rights_kept.get(key)
    now = time.monotonic()
    if kept and kept[0] > now:
        return kept[1]
    granted: frozenset[str] | None
    try:
        granted = normalise_rights(await run_hook(state, principal, connectors, ref, app=app, screen=screen, language=language))
        unsay(("rights", ref, key[2]))
    except HookError as exc:
        say_once(("rights", ref, key[2]), "screen %s/%s: the rights could not be read from %s — what asks a right is hidden: %s",
                 app, screen, ref, exc)
        granted = None
    if len(_rights_kept) > 5000:
        _rights_kept.clear()
    _rights_kept[key] = (now + (RIGHTS_TTL_S if granted is not None else FAILED_TTL_S), granted)
    return granted


async def view_of(state: Any, principal: Any, connectors: Any, ref: str, *, app: str, screen: str, columns: list[str],
                  language: str | None = None) -> tuple[dict[str, Any] | None, str | None]:
    """The application's default view for this screen: ``(view, problem)`` — *view* normalised (:func:`normalise_view`),
    or ``None`` with *problem* saying why the screen's own view stands (said once in the log too)."""
    pool = _pool()
    try:
        view, ignored = normalise_view(await run_hook(state, principal, connectors, ref, app=app, screen=screen, language=language),
                                       columns, language=language)
    except HookError as exc:
        say_once(("view", ref, app, screen, pool), "screen %s/%s: its default view could not be read from %s — the screen's own is shown: %s",
                 app, screen, ref, exc)
        return None, str(exc)
    unsay(("view", ref, app, screen, pool))
    if ignored:
        say_once(("view-ignored", ref, app, screen, tuple(sorted(ignored))),
                 "screen %s/%s: the view from %s names columns the screen does not have, left out: %s", app, screen, ref, ", ".join(ignored))
    if view is None:
        return None, f"{ref}: no column of the screen in its view"
    return view, None
