"""Cutover plans over HTTP — ``/api/cutover/{app}/…`` (:mod:`liberty.cutover`).

Who may read an application's plans holds ``cutover:<app>``; who may change them or run them, ``cutover:<app>:change``
— what a menu entry of type page targeting ``/cutover/<app>`` gives with a read grant (``menu:``) and a change grant
(``edit:``) — :mod:`liberty.web.menu_access`. An application the licence does not cover is refused. The environment is
the database picked on the page (``X-Liberty-Pool``, :data:`liberty.connectors.api.current_pool`): two environments keep
their own plans. A plan's RESOURCES are the project's people (read: listed; change: added, changed — a rename reaches
every task —, removed, taken from the tasks' names) — :mod:`liberty.cutover.resources`. When a task of a run is over,
the owners and contributors of the tasks it frees are told through the notifications dispatcher: a Liberty user (a
person linked to one, or a name that is one) in the inbox and by mail where it is set up, a person with an e-mail and
no user by mail. A plan moves to another installation as a
file: exported (read), imported as a new plan (change) — :mod:`liberty.cutover.transfer`. Its Excel runbook is
downloaded (read) and, filled in Excel, brought back into it (change: a preview, then apply) —
:mod:`liberty.cutover.runbook` / :mod:`liberty.cutover.runbook_import`.
"""

from __future__ import annotations

import json
import logging
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Body, HTTPException, Request, Response, status

from liberty.auth.dependencies import CurrentPrincipal
from liberty.cutover import engine as e
from liberty.cutover import resources as res
from liberty.cutover.templates import templates_for
from liberty.cutover.transfer import file_name, plan_from_file, plan_to_file

_log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/cutover", tags=["cutover"])
_MAX_FILE = 10 * 1024 * 1024        # a plan's file: a few hundred kB for thousands of tasks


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


@router.post("/{app}/plans/import", summary="Import a cutover plan")
async def import_plan(app: str, request: Request, principal: CurrentPrincipal, name: str = "", reset: bool = True) -> dict[str, Any]:
    """A NEW plan from a plan's file (:mod:`liberty.cutover.transfer`) in this application and the environment of the
    request: uploaded (multipart, field ``file``; ``name`` / ``reset`` may come as fields too) or as the JSON body.
    Its name is the file's unless *name* is given; its statuses go back to *to do* unless ``reset=false``; its runs are
    not carried. A file of another application is refused."""
    _may(request, principal, app, change=True)
    raw: bytes
    if request.headers.get("content-type", "").startswith("multipart/form-data"):
        from starlette.datastructures import UploadFile
        async with request.form() as form:                  # the uploaded file closed on the way out
            upload = form.get("file")
            if not isinstance(upload, UploadFile):
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="no file sent (field 'file')")
            raw = await upload.read(_MAX_FILE + 1)
            name = str(form.get("name") or name)
            if form.get("reset") is not None:
                reset = str(form.get("reset")).strip().lower() not in ("0", "false", "no", "off")
    else:
        raw = await request.body()
    if len(raw) > _MAX_FILE:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail=f"the file is over {_MAX_FILE // (1024 * 1024)} MB")
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"the file is not JSON: {exc}") from exc
    try:
        plan, tasks = plan_from_file(data, name=name, reset_status=reset)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    if plan["app"] != app:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail=f"the file holds a plan of the application {plan['app']}, not of {app}: import it in its own application")
    if plan.get("resources"):                   # a person's Liberty user kept only when this installation has it
        names = _usernames(await _users(request))
        for r in plan["resources"]:
            r["username"] = names.get(res.key(r.get("username"))) if r.get("username") else None
    plan_id = await _do(_store(request).import_plan(app, _env(), principal.username, plan, tasks))
    return {"id": plan_id, "name": plan["name"], "phases": len(plan["phases"]), "tasks": len(tasks), "resources": len(plan.get("resources") or [])}


@router.get("/{app}/plans/{plan_id}/export", summary="Export a cutover plan")
async def export_plan(app: str, plan_id: int, request: Request, principal: CurrentPrincipal) -> Response:
    """The plan as a file (``<plan name>.cutover.json``) another Liberty installation imports: its phases and tasks —
    owners, comments, statuses, details — and its people, not its runs."""
    _may(request, principal, app)
    d = await _do(_store(request).plan(app, _env(), plan_id))
    body = json.dumps(plan_to_file(d["plan"], d["tasks"], d["resources"]), ensure_ascii=False, indent=2)
    return Response(body.encode("utf-8"), media_type="application/json", headers=_attachment(file_name(d["plan"]["name"])))


@router.get("/{app}/plans/{plan_id}/runbook", summary="A cutover plan as an Excel runbook")
async def runbook(app: str, plan_id: int, request: Request, principal: CurrentPrincipal, lang: str = "en", tz: str = "UTC") -> Response:
    """The plan as a workbook for who follows the cutover in Excel (:mod:`liberty.cutover.runbook`): the Runbook — every
    task under its phase and section, a status to pick, its start and finish to type — and a Summary counting as it is
    filled. Texts in *lang*, times in the reader's time zone *tz* (an IANA name)."""
    _may(request, principal, app)
    from liberty.cutover.runbook import runbook_name, runbook_xlsx
    d = await _do(_store(request).plan(app, _env(), plan_id))
    body = runbook_xlsx(d, lang=lang, tz=tz, by=principal.username)
    return Response(body, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers=_attachment(runbook_name(d["plan"]["name"])))


async def _runbook_upload(request: Request, app: str) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, str]]:
    """The workbook uploaded (multipart, field ``file``, at most 10 MB) read as a runbook of *app*: its marker, its
    rows, the form's other (text) fields. The uploaded file is closed before it returns."""
    if not request.headers.get("content-type", "").startswith("multipart/form-data"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="send the runbook as a file (multipart, field 'file')")
    from starlette.datastructures import UploadFile

    from liberty.cutover.runbook_import import check_app, read_runbook
    async with request.form() as form:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="no file sent (field 'file')")
        raw = await upload.read(_MAX_FILE + 1)
        fields = {k: v for k, v in form.items() if isinstance(v, str)}
    if len(raw) > _MAX_FILE:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail=f"the file is over {_MAX_FILE // (1024 * 1024)} MB")
    try:
        meta, rows = read_runbook(raw)
        check_app(meta, app)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    return meta, rows, fields


def _public(meta: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in meta.items() if k != "statuses"}


@router.post("/{app}/plans/{plan_id}/runbook/preview", summary="What a filled runbook changes")
async def runbook_preview(app: str, plan_id: int, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    """A filled Excel runbook (multipart, field ``file``) read against the plan, nothing written
    (:mod:`liberty.cutover.runbook_import`): its marker (``meta``), whether it was downloaded from another plan
    (``other_plan``), each change (``code``, ``field``, ``before``, ``after``), each problem (``blocking`` or not), the
    rows without a code ignored, the task rows read and the tasks changed. A runbook of another application is refused."""
    _may(request, principal, app, change=True)
    from liberty.cutover.runbook_import import changes, other_plan
    meta, rows, _ = await _runbook_upload(request, app)
    d = await _do(_store(request).plan(app, _env(), plan_id))
    return {"meta": _public(meta), "other_plan": other_plan(meta, plan_id), **changes(d["tasks"], rows, meta)}


@router.post("/{app}/plans/{plan_id}/runbook/apply", summary="Import a filled runbook")
async def runbook_apply(app: str, plan_id: int, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    """The filled runbook's values written into the plan, in one transaction — refused while a cell cannot be read; a
    runbook downloaded from another plan of the application only with the form field ``other=true``. Returns how many
    tasks and fields changed, the rows ignored, the codes not in the plan."""
    _may(request, principal, app, change=True)
    from liberty.cutover.runbook_import import other_plan
    meta, rows, fields = await _runbook_upload(request, app)
    confirmed = str(fields.get("other") or "").strip().lower() in ("1", "true", "yes", "on")
    if other_plan(meta, plan_id) and not confirmed:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail=f"this runbook was downloaded from another plan ({meta['name'] or meta['plan']}): confirm to apply it to this one")
    done = await _do(_store(request).apply_runbook(app, _env(), plan_id, meta, rows))
    return {"tasks": done["tasks"], "changes": len(done["changes"]), "rows": done["rows"], "ignored": done["ignored"], "unknown": done["unknown"]}


def _attachment(fname: str) -> dict[str, str]:
    """A download's headers: the file's name (UTF-8, an ASCII fallback), never cached."""
    ascii_name = fname.encode("ascii", "replace").decode("ascii").replace("?", "_")
    return {"Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(fname)}", "Cache-Control": "no-store"}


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


async def _users(request: Request) -> list[dict[str, Any]]:
    """The active Liberty users: ``{username, name, email}``, by user name."""
    backend = getattr(request.app.state, "auth_backend", None)
    if backend is None:
        return []
    users = [u for u in await backend.list_users() if getattr(u, "is_active", True)]
    return sorted(({"username": u.username, "name": getattr(u, "full_name", None) or "", "email": getattr(u, "email", None) or ""} for u in users),
                  key=lambda x: x["username"].lower())


def _usernames(users: list[dict[str, Any]]) -> dict[str, str]:
    return {res.key(u["username"]): u["username"] for u in users}


@router.get("/{app}/people", summary="The users a task may be given to")
async def people(app: str, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    """The active Liberty users: an owner who is one is notified when the task may start."""
    _may(request, principal, app)
    return {"people": [{"username": u["username"], "name": u["name"]} for u in await _users(request)]}


# ── resources: the project's people ─────────────────────────────────────────────────────────────

@router.get("/{app}/plans/{plan_id}/resources", summary="The people of a cutover plan")
async def list_resources(app: str, plan_id: int, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    """The plan's resources by name, each with its ``uses`` (tasks as ``owner`` / ``referent`` / ``contributor``, the
    ``tasks``' codes), how it is ``told`` when its task may start (``liberty``: a Liberty user — linked, or its name is a
    user name —, ``email``: its own address, ``none``) and, unlinked, the Liberty user it may be (``suggestion``: the
    same e-mail, else the same display name); ``from_tasks`` = how many names of the tasks are no resource yet."""
    _may(request, principal, app)
    d = await _do(_store(request).resources(app, _env(), plan_id))
    users = await _users(request)
    names = _usernames(users)
    return {"resources": [{**r, "uses": res.uses(d["tasks"], r["name"]), "told": res.told(r, names), "suggestion": res.suggestion(r, users)}
                          for r in d["resources"]],
            "from_tasks": len(res.new_names(d["tasks"], d["resources"]))}


async def _known_user(request: Request, body: dict[str, Any]) -> dict[str, Any]:
    """The body with its ``username`` written as the user's — 422 when it names no active Liberty user."""
    wanted = str(body.get("username") or "").strip()
    if not wanted:
        return {**body, "username": None}
    names = _usernames(await _users(request))
    if res.key(wanted) not in names:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"no Liberty user {wanted}")
    return {**body, "username": names[res.key(wanted)]}


@router.post("/{app}/plans/{plan_id}/resources", summary="Add a person to a cutover plan")
async def create_resource(app: str, plan_id: int, request: Request, principal: CurrentPrincipal, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _may(request, principal, app, change=True)
    return await _do(_store(request).save_resource(app, _env(), plan_id, {**await _known_user(request, body), "id": None}))


@router.put("/{app}/plans/{plan_id}/resources/{resource_id}", summary="Change a person of a cutover plan")
async def update_resource(app: str, plan_id: int, resource_id: int, request: Request, principal: CurrentPrincipal,
                          body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """A person changed; renamed, it is renamed in every task of the plan (``renamed`` = the tasks changed)."""
    _may(request, principal, app, change=True)
    return await _do(_store(request).save_resource(app, _env(), plan_id, {**await _known_user(request, body), "id": resource_id}))


@router.delete("/{app}/plans/{plan_id}/resources/{resource_id}", summary="Remove a person from a cutover plan")
async def delete_resource(app: str, plan_id: int, resource_id: int, request: Request, principal: CurrentPrincipal, force: bool = False) -> dict[str, Any]:
    """A person removed — the tasks naming it keep their texts. Used by tasks, refused (409, saying how many) unless
    ``force=true``: the page asks first. Returns ``{deleted, tasks}`` (the tasks naming it)."""
    _may(request, principal, app, change=True)
    done = await _do(_store(request).delete_resource(app, _env(), plan_id, resource_id, force=force))
    if done["deleted"] is None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=f"{done['tasks']} task(s) name this person: confirm to remove it (force=true)")
    return done


@router.get("/{app}/plans/{plan_id}/resources/from-tasks", summary="The names of the tasks that are no person yet")
async def resources_from_tasks_preview(app: str, plan_id: int, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    _may(request, principal, app)
    return await _do(_store(request).take_from_tasks(app, _env(), plan_id, []))


@router.post("/{app}/plans/{plan_id}/resources/from-tasks", summary="Take the people from the tasks")
async def resources_from_tasks(app: str, plan_id: int, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    """A person made of every name the tasks hold (owner, referent, contributors) that is none yet, linked to the
    Liberty user it is (its user name, display name or e-mail). Returns ``{names, created, linked}``."""
    _may(request, principal, app, change=True)
    return await _do(_store(request).take_from_tasks(app, _env(), plan_id, await _users(request), apply=True))


async def _notify_freed(request: Request, app: str, done: dict[str, Any]) -> list[str]:
    """Tell the owner and the contributors of each task a status freed, through the plan's resources
    (:func:`liberty.cutover.resources.recipients`): a person linked to a Liberty user through Liberty (the inbox and an
    e-mail to the user's address), a person with an e-mail and no user by that e-mail alone, a name that is a Liberty
    user name as that user; anyone else is not told. Each recipient once per task (an owner also listed among the
    contributors is told once). Never fails the call."""
    dispatcher = getattr(request.app.state, "notify", None)
    if dispatcher is None or not done["freed"]:
        return []
    from liberty.notify.dispatcher import Message
    names = _usernames(await _users(request))
    told: list[str] = []
    for t in done["tasks"]:
        if t["code"] not in done["freed"]:
            continue
        msg = Message(subject=f"{done['plan']['name']} — {t['code']} {t['title']}: may start",
                      body=f"{done['run']['name']}: what task {t['code']} waits for is done. It may start now.\n{t.get('title_fr') or ''}",
                      link=f"/cutover/{app}?run={done['run']['id']}", rule="cutover")
        people = e.people_of(t.get("owner")) + e.people_of(t.get("contributors"))
        for who, to, channels in res.recipients(people, done.get("resources") or [], names):
            try:
                await dispatcher.dispatch(msg, channels=channels, recipients=[to])
                told.append(f"{who} ({t['code']})")
            except Exception:  # noqa: BLE001 — a notification that fails never stops the run
                _log.warning("cutover: %s not notified for %s", who, t["code"], exc_info=True)
    return told
