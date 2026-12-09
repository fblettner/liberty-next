"""``/api/actions`` — the shared-action catalog the runtime resolves ``call_action`` against.

A screen's ``call_action`` names a shared action by id; the client-side action runner needs the
referenced action's ``steps`` + ``prompt_fields`` to inline + run them. This route serves that
catalog to any authenticated user (the definitions are config, not data — the per-step gates
[``sql:…`` / ``plugin:…`` / ``api:…``] still apply when a step actually runs).

A shared action that calls an endpoint working in a session of its server (``{{session}}``: a JD Edwards
form stack) is marked ``runs_on_server``: the browser, which calls step by step, hands it to
``POST /api/actions/{id}/run`` — the whole run on the server, one session per connector, every step
checked against the caller's own permissions.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status

from liberty.actions import SharedActionsFile
from liberty.auth.dependencies import CurrentPrincipal

router = APIRouter(prefix="/api", tags=["actions"])


def get_actions(request: Request) -> SharedActionsFile:
    return request.app.state.actions


Actions = Annotated[SharedActionsFile, Depends(get_actions)]


def _described(action: Any, state: Any) -> dict[str, Any]:
    from liberty.screens.actions import needs_session

    out = action.model_dump(mode="json", exclude_none=True)
    if needs_session(action.steps, state):
        out["runs_on_server"] = True
    return out


@router.get("/actions", summary="List shared actions")
async def list_actions(request: Request, principal: CurrentPrincipal, actions: Actions) -> dict[str, Any]:
    """Every shared action (id / label / description / prompt_fields / steps) — the runtime inlines
    the matching one when a screen fires ``call_action``, or hands it to the server (``runs_on_server``)."""
    return {"actions": [_described(a, request.app.state) for a in actions.actions.values()]}


@router.get("/actions/{action_id}", summary="Get one shared action")
async def get_action(action_id: str, request: Request, principal: CurrentPrincipal, actions: Actions) -> dict[str, Any]:
    action = actions.actions.get(action_id)
    if action is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"Unknown shared action: {action_id}")
    return _described(action, request.app.state)


@router.post("/actions/{action_id}/run", summary="Run a shared action on the server")
async def run_action(
    action_id: str, request: Request, principal: CurrentPrincipal, actions: Actions,
    inputs: Annotated[dict[str, Any], Body(embed=True)],
) -> dict[str, Any]:
    """Run the shared action *action_id* on the server with *inputs* (``INPUT.<name>``; one not given
    takes its default) — what the browser does with a ``runs_on_server`` action: its endpoints keep
    one session per connector for the whole run. Every step is checked against the caller's own
    permissions, as when the browser runs it. Answers ``ok`` / ``error`` / ``errors`` / ``messages`` /
    ``returned``, and ``context``: what its steps bound (``<step>.first_row`` …), for the chain that
    called it."""
    from liberty.screens.actions import ActionInputError, run_shared_action

    if action_id not in actions.actions:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"Unknown shared action: {action_id}")
    state = request.app.state
    try:
        result = await run_shared_action(state, state.connectors, action_id, inputs, principal, origin=f"action {action_id}")
    except ActionInputError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    context = {k: v for k, v in result.context.items() if k not in ("INPUT", "loop")}
    return {**result.to_dict(), "returned": dict(result.returned), "context": jsonable(context)}


def jsonable(value: Any) -> Any:
    """*value* as JSON can carry it (a date, a Decimal from a query's row: their text)."""
    import json

    return json.loads(json.dumps(value, default=str))
