"""Cutover plans over HTTP — ``/api/cutover/{app}/…`` (:mod:`liberty.cutover`).

Who may read an application's plans holds ``cutover:<app>``; who may change them or run them, ``cutover:<app>:change``
— what a menu entry of type page targeting ``/cutover/<app>`` gives with a read grant (``menu:``) and a change grant
(``edit:``) — :mod:`liberty.web.menu_access`. An application the licence does not cover is refused. The environment is
the database picked on the page (``X-Liberty-Pool``, :data:`liberty.connectors.api.current_pool`): two environments keep
their own plans. When a task of a run is over, the owners of the tasks it frees are told, when they are Liberty users,
through the notifications dispatcher (the inbox, a mail where it is set up).
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Request, status

from liberty.auth.dependencies import CurrentPrincipal
from liberty.cutover import engine as e
from liberty.cutover.templates import templates_for

_log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/cutover", tags=["cutover"])


def _store(request: Request) -> Any:
    store = getattr(request.app.state, "cutover", None)
    if store is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="cutover plans are unavailable (the framework pool could not be used)")
    return store


def _env() -> str:
    from liberty.connectors.api import current_pool
    return (current_pool.get() or "").strip()


def _may(request: Request, principal: Any, app: str, change: bool = False) -> None:
    perm = f"cutover:{app}:change" if change else f"cutover:{app}"
    if not (principal.has_permission(perm) or (not change and principal.has_permission(f"cutover:{app}:change"))):   # who changes also reads
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"Missing permission: {perm}")
    from liberty.licensing import offered
    if not offered(getattr(request.app.state, "connectors", None), app):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"The licence of this installation does not cover the application {app}.")


async def _do(coro: Any) -> Any:
    """The store's refusals as answers: not found → 404, refused → 422."""
    try:
        return await coro
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc).strip("'\"")) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc


# ── templates, plans ────────────────────────────────────────────────────────────────────────────

@router.get("/{app}/templates", summary="Cutover templates of an application")
async def list_templates(app: str, request: Request, principal: CurrentPrincipal, lang: str = "en") -> dict[str, Any]:
    _may(request, principal, app)
    return {"templates": [e.template_summary(t, lang) for t in templates_for(app)]}


@router.get("/{app}/plans", summary="Cutover plans")
async def list_plans(app: str, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    _may(request, principal, app)
    return {"environment": _env(), "plans": await _store(request).plans(app, _env())}


@router.post("/{app}/plans", summary="Create a cutover plan")
async def create_plan(app: str, request: Request, principal: CurrentPrincipal, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _may(request, principal, app, change=True)
    plan_id = await _do(_store(request).create(app, _env(), principal.username, name=str(body.get("name") or ""),
                                               template_id=str(body.get("template") or ""), t0=body.get("t0"), end_by=body.get("end_by")))
    return {"id": plan_id}


@router.get("/{app}/plans/{plan_id}", summary="A cutover plan")
async def get_plan(app: str, plan_id: int, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    _may(request, principal, app)
    return await _do(_store(request).plan(app, _env(), plan_id))


@router.put("/{app}/plans/{plan_id}", summary="Change a cutover plan")
async def save_plan(app: str, plan_id: int, request: Request, principal: CurrentPrincipal, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _may(request, principal, app, change=True)
    await _do(_store(request).save_plan(app, _env(), plan_id, body))
    return {"id": plan_id}


@router.delete("/{app}/plans/{plan_id}", summary="Delete a cutover plan")
async def delete_plan(app: str, plan_id: int, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    _may(request, principal, app, change=True)
    await _do(_store(request).delete_plan(app, _env(), plan_id))
    return {"deleted": plan_id}


@router.post("/{app}/plans/{plan_id}/tasks", summary="Add or change a task")
async def save_task(app: str, plan_id: int, request: Request, principal: CurrentPrincipal, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _may(request, principal, app, change=True)
    return {"id": await _do(_store(request).save_task(app, _env(), plan_id, body))}


@router.post("/{app}/plans/{plan_id}/tasks/{task_id}/status", summary="Set a task's status")
async def task_status(app: str, plan_id: int, task_id: int, request: Request, principal: CurrentPrincipal, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _may(request, principal, app, change=True)
    await _do(_store(request).set_status(app, _env(), plan_id, task_id, str(body.get("status") or ""), body.get("comments")))
    return {"id": task_id}


@router.delete("/{app}/plans/{plan_id}/tasks/{task_id}", summary="Remove a task")
async def delete_task(app: str, plan_id: int, task_id: int, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    _may(request, principal, app, change=True)
    await _do(_store(request).delete_task(app, _env(), plan_id, task_id))
    return {"deleted": task_id}


# ── runs ────────────────────────────────────────────────────────────────────────────────────────

@router.get("/{app}/plans/{plan_id}/runs", summary="The runs of a plan")
async def list_runs(app: str, plan_id: int, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    _may(request, principal, app)
    return {"runs": await _do(_store(request).runs(app, _env(), plan_id))}


@router.post("/{app}/plans/{plan_id}/runs", summary="Start a rehearsal or the go-live")
async def start_run(app: str, plan_id: int, request: Request, principal: CurrentPrincipal, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _may(request, principal, app, change=True)
    run_id = await _do(_store(request).run_start(app, _env(), principal.username, plan_id, kind=str(body.get("kind") or "rehearsal"),
                                                 name=str(body.get("name") or ""), target=str(body.get("target") or ""), t0=body.get("t0")))
    return {"id": run_id}


@router.get("/{app}/plans/{plan_id}/compare", summary="The plan against its runs")
async def compare(app: str, plan_id: int, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    _may(request, principal, app)
    return await _do(_store(request).compare(app, _env(), plan_id))


@router.post("/{app}/plans/{plan_id}/runs/{run_id}/take", summary="Take a run's durations as the plan's")
async def take_durations(app: str, plan_id: int, run_id: int, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    _may(request, principal, app, change=True)
    return {"changed": await _do(_store(request).take_durations(app, _env(), plan_id, run_id))}


@router.get("/{app}/runs/{run_id}", summary="A run, live")
async def get_run(app: str, run_id: int, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    _may(request, principal, app)
    return await _do(_store(request).run(app, _env(), run_id))


@router.post("/{app}/runs/{run_id}/tasks/{task_id}/status", summary="Set a run task's status")
async def run_task_status(app: str, run_id: int, task_id: int, request: Request, principal: CurrentPrincipal, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _may(request, principal, app, change=True)
    store = _store(request)
    done = await _do(store.run_status(app, _env(), principal.username, run_id, task_id, str(body.get("status") or ""), body.get("comments")))
    told = await _notify_freed(request, app, done)
    if told:
        await store.run_event(app, _env(), principal.username, run_id, "notified", ", ".join(told))
    return {"id": done["id"], "status": done["status"], "freed": done["freed"], "notified": told}


@router.post("/{app}/runs/{run_id}/notes", summary="A note in a run's log")
async def run_note(app: str, run_id: int, request: Request, principal: CurrentPrincipal, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _may(request, principal, app, change=True)
    text = str(body.get("text") or "").strip()
    if not text:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="an empty note")
    await _do(_store(request).run_event(app, _env(), principal.username, run_id, "note", text))
    return {"id": run_id}


@router.post("/{app}/runs/{run_id}/end", summary="End a run")
async def end_run(app: str, run_id: int, request: Request, principal: CurrentPrincipal, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _may(request, principal, app, change=True)
    await _do(_store(request).run_end(app, _env(), principal.username, run_id, str(body.get("state") or "done")))
    return {"id": run_id}


@router.delete("/{app}/runs/{run_id}", summary="Delete a run")
async def delete_run(app: str, run_id: int, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    _may(request, principal, app, change=True)
    await _do(_store(request).run_delete(app, _env(), run_id))
    return {"deleted": run_id}


@router.get("/{app}/people", summary="The users a task may be given to")
async def people(app: str, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    """The active Liberty users: an owner who is one is notified when the task may start."""
    _may(request, principal, app)
    backend = getattr(request.app.state, "auth_backend", None)
    if backend is None:
        return {"people": []}
    users = [u for u in await backend.list_users() if getattr(u, "is_active", True)]
    return {"people": sorted(({"username": u.username, "name": getattr(u, "full_name", None) or ""} for u in users), key=lambda x: x["username"].lower())}


async def _notify_freed(request: Request, app: str, done: dict[str, Any]) -> list[str]:
    """Tell the owners of the tasks a status freed — those who are Liberty users. Never fails the call."""
    dispatcher = getattr(request.app.state, "notify", None)
    backend = getattr(request.app.state, "auth_backend", None)
    if dispatcher is None or backend is None or not done["freed"]:
        return []
    from liberty.notify.dispatcher import Message
    told: list[str] = []
    for t in done["tasks"]:
        owner = (t.get("owner") or "").strip()
        if t["code"] not in done["freed"] or not owner:
            continue
        try:
            if await backend.get_by_username(owner) is None:
                continue
            msg = Message(subject=f"{done['plan']['name']} — {t['code']} {t['title']}: may start",
                          body=f"{done['run']['name']}: what task {t['code']} waits for is done. It may start now.\n{t.get('title_fr') or ''}",
                          link=f"/cutover/{app}?run={done['run']['id']}", rule="cutover")
            await dispatcher.dispatch(msg, channels=["portal", "email"], recipients=[f"user:{owner}"])
            told.append(f"{owner} ({t['code']})")
        except Exception:  # noqa: BLE001 — a notification that fails never stops the run
            _log.warning("cutover: %s not notified for %s", owner, t["code"], exc_info=True)
    return told
