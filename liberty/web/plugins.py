"""``/api/plugins`` — list + invoke server-side plugin callables.

The ``call_plugin`` screen action fires a ``module:function`` entry point inline — the SAME
callables nomaflow runs as ``python`` job steps, now reachable from a screen the way ``/api/sql``
makes a query reachable. Two routes:

* ``GET  /api/plugins/callables`` — the discovered ``j_*`` catalog, for the action editor's picker.
* ``POST /api/plugins/run`` — resolve + invoke ``{callable, params}`` and return the result.

Authorisation mirrors ``/api/sql``: any authenticated user, gated per-callable by the
``plugin:<module:function>`` permission (glob-aware — an admin grants ``plugin:*`` or
``plugin:nomajde.security:*``). The run route also refuses any callable not present under
``plugins/`` (the discovery set), so the ``module:function`` string can't import an arbitrary
module. Runs synchronously — long batch work should target a nomaflow job instead.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status

from liberty import kept
from liberty.auth.dependencies import CurrentPrincipal
from liberty.connectors import ConnectorRegistry
from liberty.jobs.discover import discover_callables, framework_callables
from liberty.licensing import application_of, offered
from liberty.jobs.steps.base import RunContext, StepResult
from liberty.jobs.triggers import ManualTrigger
from liberty.plugins.invoke import PluginInvocationError, invoke_callable, plugins_root
from liberty.web.deps import get_connectors, require_permission

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/plugins", tags=["plugins"])

Connectors = Annotated[ConnectorRegistry, Depends(get_connectors)]


def _plugins_root() -> Path:
    return plugins_root()


@router.get("/callables", summary="List plugin callables")
async def list_plugin_callables(principal: CurrentPrincipal, connectors: Connectors) -> dict[str, Any]:
    """The ``j_*`` callables discovered under ``plugins/`` — the catalog the call_plugin action's
    picker reads. Readable by any authenticated user (the picker only SUGGESTS; running one still
    needs the ``plugin:<callable>`` permission)."""
    root = _plugins_root()
    catalog = discover_callables(root)
    return {
        "plugins_root": str(root.resolve()) if root.is_dir() else None,
        # with the framework's own (a job step may name them: liberty.kept:j_keep)
        "callables": [c.to_dict() for c in [*catalog, *framework_callables()] if offered(connectors, application_of(c.callable))],
    }


@router.post("/run", summary="Run a plugin callable")
async def run_plugin(
    request: Request,
    principal: CurrentPrincipal,
    connectors: Connectors,
    body: dict[str, Any] | None = Body(default=None),
) -> dict[str, Any]:
    """Invoke ``{callable, params}`` synchronously and return its result.

    Response shape (read by the call_plugin action when ``bind_result``):
    ``{success, callable, rows_affected, extras, rows, first_row}`` — a dict-returning callable's
    value lands in ``extras`` / ``first_row`` so a later chain step can bind ``<step>.first_row.<k>``.
    """
    body = body or {}
    ref = body.get("callable")
    if not isinstance(ref, str) or ":" not in ref:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail="`callable` must be 'module:function'"
        )
    params = body.get("params") or {}
    if not isinstance(params, dict):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="`params` must be an object")

    mode, store = body.get("kept"), getattr(request.app.state, "kept", None)
    if mode not in kept.MODES or store is None:
        return await run_plugin_callable(request.app.state, principal, connectors, ref, params, body.get("_change_context"))

    # A kept answer (liberty.kept): what the function answered before, returned at once — "refresh" computes anew.
    # The permission and the allow-list first: the store is never read for a caller who may not run the function.
    _may_run(principal, ref, connectors)
    scope = kept.scope_of(principal)
    if mode == kept.USE:
        try:
            hit = await store.get(ref, params, scope)
        except Exception:  # noqa: BLE001 — a store that cannot be read: compute, as without it
            _log.exception("kept answers: could not be read for %s", ref)
            hit = None
        if hit is not None:
            return {"success": True, "callable": ref, "rows_affected": None, "extras": hit["answer"], "rows": [], "first_row": hit["answer"],
                    "kept": {"at": hit["at"], "by": hit["by"], "ms": hit["ms"], "fresh": False}}
    started = time.monotonic()
    result = await run_plugin_callable(request.app.state, principal, connectors, ref, params, body.get("_change_context"))
    answer = result.get("extras")
    if isinstance(answer, dict) and answer:
        took = int((time.monotonic() - started) * 1000)
        try:
            result["kept"] = {**await store.put(ref, params, answer, scope=scope, by=principal.username, duration_ms=took), "fresh": True}
        except Exception:  # noqa: BLE001 — the answer is still the caller's; it is only not kept
            _log.exception("kept answers: could not be stored for %s", ref)
    return result


def _licensed(connectors: Any, ref: str) -> None:
    """Refuse a function of an application the licence does not cover. What another application's own code imports
    from it is not asked here: only what is run by name."""
    if not offered(connectors, application_of(ref)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"The licence of this installation does not cover the application {application_of(ref)}.")


def _may_run(principal: Any, ref: str, connectors: Any = None) -> None:
    """The gate of :func:`run_plugin_callable`, alone: the permission, the licence, then the allow-list."""
    require_permission(principal, f"plugin:{ref}")
    _licensed(connectors, ref)
    if ref not in {c.callable for c in discover_callables(_plugins_root())}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"Unknown plugin callable: {ref}")


async def run_plugin_callable(
    state: Any, principal: Any, connectors: Any, ref: str, params: dict[str, Any], action_ctx: Any = None,
) -> dict[str, Any]:
    """Run the plugin callable *ref* for *principal* — the route's body, also what a ``call_plugin``
    step does when a screen action runs on the server (:mod:`liberty.screens.actions`): the
    ``plugin:<ref>`` permission, the allow-list, the change-package capture. Raises HTTPException."""
    require_permission(principal, f"plugin:{ref}")
    _licensed(connectors, ref)

    # Refuse anything not discovered under plugins/ — bounds the callable to real plugin entry
    # points (the module:function string can't be used to import an arbitrary module).
    known = {c.callable for c in discover_callables(_plugins_root())}
    if ref not in known:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"Unknown plugin callable: {ref}")

    settings = getattr(state, "settings", None)
    # The change-package DB — injected for callables that declare a ``changesets`` param (e.g. a
    # batch re-merge that reads the active draft package's touched roles). Only injected when the
    # callable asks for it and it's available (the invoker skips None).
    changesets_db = getattr(state, "changesets_db", None)
    ctx = RunContext(
        run_id=f"action:{principal.username}",
        job_id="__action__",
        trigger=ManualTrigger(triggered_by=principal.username),
    )
    try:
        result: StepResult = await invoke_callable(
            ref,
            dict(params),
            injections=(("connectors", connectors), ("ctx", ctx), ("settings", settings), ("changesets", changesets_db),
                        # the installation itself (liberty.web.instance): its licence key, a pool's secret — a superuser's
                        ("instance", getattr(state, "instance", None))),
        )
    except PluginInvocationError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — surface any callable error as a 400 with its message
        _log.exception("plugin run failed: callable=%s user=%s", ref, principal.username)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"{ref}: {exc}") from exc

    # Change-package capture for a call_plugin action fired from a change-tracked screen. A tracked
    # screen CAPTURES every call (so the package shows it for review); the action's ``change_replay``
    # opt-in — threaded in the tag as ``replay`` — decides whether APPLY re-runs the callable on the
    # target (a plugin's side effects can't be drift-checked). Best-effort — never fails the call.
    changesets = getattr(state, "changesets_db", None)
    screens = getattr(state, "screens", None)
    a_screen = None
    if changesets is not None and isinstance(action_ctx, dict) and screens is not None:
        a_app, a_id = action_ctx.get("app"), action_ctx.get("screen")
        if a_app and a_id:
            a_screen = (screens.screens.get(a_app) or {}).get(a_id)
    if a_screen is not None and getattr(a_screen, "change_tracked", False):
        from liberty.changesets.capture import capture_invocation
        from liberty.changesets.models import Operation
        app_scope = getattr(a_screen, "connector", None) or action_ctx.get("app")
        try:
            await capture_invocation(
                changesets, application=app_scope, connector=app_scope,
                operation=Operation.CALL_PLUGIN.value, target=ref, params=params,
                entity=getattr(a_screen, "change_entity", None), user=principal.username,
                post_apply_ids=list(getattr(a_screen, "post_apply", None) or []),
                replay=bool(action_ctx.get("replay", True)),
                key_override=action_ctx.get("entity_key") or None,
                source_action=action_ctx.get("action") or None,
            )
        except Exception as exc:  # noqa: BLE001 — capture must never fail the (committed) plugin run
            _log.error("call_plugin change capture failed for %s: %s", ref, exc)

    extras = result.extras or {}
    rows = [extras] if extras else []
    return {
        "success": True,
        "callable": ref,
        "rows_affected": result.rows_affected,
        "extras": extras,
        "rows": rows,
        "first_row": extras,
    }
