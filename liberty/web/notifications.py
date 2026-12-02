"""``/api/notifications`` — the current user's inbox (the bell and the Notifications page), and
``POST /admin/notify/test`` — a superuser sends a message through the dispatcher to check the
channels (SMTP settings, a webhook) without waiting for an event.

| Route | Who | What |
|---|---|---|
| ``GET /api/notifications?unread=1&limit=50`` | any user | own rows, newest first |
| ``GET /api/notifications/unread_count`` | any user | the bell's badge |
| ``POST /api/notifications/read`` ``{ids: [...]}`` or ``{}`` | any user | mark own rows read (all when no ids) |
| ``GET /api/notifications/sources`` | any user | the applications whose own notices he may read (``[sources.<app>]``) |
| ``GET /api/notifications/sources/{app}?limit=&before=`` | the list function's ``plugin:`` permission | that application's notices |
| ``POST /api/notifications/sources/{app}/read`` ``{id}`` · ``/read_all`` | its read functions' permission | marked read in the application |
| ``POST /admin/notify/test`` | superuser | dispatch one message, returns the per-channel report |
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from liberty.auth.dependencies import CurrentPrincipal, Developer
from liberty.auth.principal import Principal
from liberty.notify import ActionTarget, Message

router = APIRouter(tags=["notifications"])


def _store(request: Request):
    st = getattr(request.app.state, "notifications", None)
    if st is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="notifications are unavailable (the framework pool could not be used)")
    return st


def _dispatcher(request: Request):
    d = getattr(request.app.state, "notify", None)
    if d is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="notifications are disabled")
    return d


@router.get("/api/notifications", summary="My notifications")
async def list_notifications(request: Request, principal: CurrentPrincipal, unread: bool = False, limit: int = 50) -> dict[str, Any]:
    rows = await _store(request).list_for(principal.username, unread_only=unread, limit=limit)
    return {"notifications": rows}


@router.get("/api/notifications/unread_count", summary="Unread count")
async def unread_count(request: Request, principal: CurrentPrincipal) -> dict[str, int]:
    return {"unread": await _store(request).unread_count(principal.username)}


class ReadBody(BaseModel):
    ids: list[str] | None = Field(default=None, description="The notifications to mark read; omitted = every unread one.")


@router.post("/api/notifications/read", summary="Mark read")
async def mark_read(body: ReadBody, request: Request, principal: CurrentPrincipal) -> dict[str, int]:
    return {"marked": await _store(request).mark_read(principal.username, body.ids)}


# ── the notices the applications keep themselves (``[sources.<app>]``): the bell lists them beside the inbox ──────────
def _source_of(request: Request, app: str) -> Any:
    rules = getattr(request.app.state, "notification_rules", None)
    return (getattr(rules, "sources", None) or {}).get(app)


def _offered_source(request: Request, app: str) -> Any:
    """The source of *app* when it is on and its application offered (the licence) — else 404, as an unknown one:
    a source the installation does not offer is not named."""
    from liberty.licensing import application_of, offered

    src = _source_of(request, app)
    connectors = getattr(request.app.state, "connectors", None)
    if src is None or not src.enabled or not offered(connectors, app) or not offered(connectors, application_of(src.list)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"No notice source {app!r}")
    return src


async def _run_source(request: Request, principal: Principal, ref: str, params: dict[str, Any]) -> dict[str, Any]:
    """The source's function run as ``/api/plugins/run`` runs it — the permission, the licence, the allow-list —
    as the user, in the environment of the request (``X-Liberty-Pool``: the function is handed the registry
    following it). Its failure is the route's (a 400 with its message)."""
    from liberty.web.plugins import run_plugin_callable

    result = await run_plugin_callable(request.app.state, principal, request.app.state.connectors, ref, params)
    answer = result.get("extras")
    return answer if isinstance(answer, dict) else {}


@router.get("/api/notifications/sources", summary="Notice sources")
async def list_sources(request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    """The applications whose own notices this user may read in the bell: on, offered by the licence, and the list
    function's ``plugin:`` permission held — each with its label in the request's language, its inbox route, and
    whether one / every notice can be marked read."""
    from liberty.licensing import application_of, offered
    from liberty.web.deps import request_language
    from liberty.web.screens import in_language

    rules = getattr(request.app.state, "notification_rules", None)
    connectors = getattr(request.app.state, "connectors", None)
    lang = request_language(request)
    out = []
    for app, src in sorted((getattr(rules, "sources", None) or {}).items()):
        if not src.enabled or not offered(connectors, app) or not offered(connectors, application_of(src.list)):
            continue
        if not principal.has_permission(f"plugin:{src.list}"):
            continue
        out.append({
            "app": app,
            "label": in_language(src.l, lang) or src.label or app,
            "inbox": src.inbox or None,
            "read": bool(src.read) and principal.has_permission(f"plugin:{src.read}"),
            "read_all": bool(src.read_all) and principal.has_permission(f"plugin:{src.read_all}"),
        })
    return {"sources": out}


@router.get("/api/notifications/sources/{app}", summary="An application's notices")
async def source_notices(request: Request, principal: CurrentPrincipal, app: str, limit: int = 10, before: str = "") -> dict[str, Any]:
    """The user's notices of *app*, newest first (*limit*, at most 100; *before* = the ``next_before`` of the page
    before): ``{app, items, unread, next_before}`` — the list function's answer, every field defaulted."""
    from liberty.notify.sources import clamp_limit, normalise_answer
    from liberty.web.deps import request_language

    src = _offered_source(request, app)
    lang = (request_language(request) or "en")[:2].lower()
    answer = await _run_source(request, principal, src.list, {"limit": clamp_limit(limit), "before": before or "", "lang": lang})
    return {"app": app, **normalise_answer(answer)}


class SourceReadBody(BaseModel):
    id: str = Field(min_length=1, max_length=200, description="The notice, as the list gave it.")


@router.post("/api/notifications/sources/{app}/read", summary="Mark an application's notice read")
async def source_read(app: str, body: SourceReadBody, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    src = _offered_source(request, app)
    if not src.read:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"The notice source {app!r} cannot mark a notice read")
    return {"app": app, "answer": await _run_source(request, principal, src.read, {"id": body.id})}


@router.post("/api/notifications/sources/{app}/read_all", summary="Mark an application's notices read")
async def source_read_all(app: str, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    src = _offered_source(request, app)
    if not src.read_all:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"The notice source {app!r} cannot mark its notices read")
    return {"app": app, "answer": await _run_source(request, principal, src.read_all, {})}


class TestBody(BaseModel):
    channels: list[Literal["portal", "email", "action"]] = Field(default_factory=lambda: ["portal"])
    recipients: list[str] = Field(default_factory=list, description="user:<name> / role:<name> / email:<address>")
    subject: str = Field(default="Test notification", max_length=512)
    body: str | None = None
    link: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    action: dict[str, Any] | None = Field(default=None, description="{connector, query | endpoint, params} for the action channel")


class FireBody(BaseModel):
    rule: str = Field(min_length=1)
    payload: dict[str, Any] = Field(default_factory=dict, description="The values for the rule's placeholders (the row).")


def _sends(node: Any, rule: str, shared: dict[str, Any], seen: frozenset[str] = frozenset()) -> bool:
    """Whether *node* (a screen or an action, as plain data) holds a ``send_notification`` step naming *rule* —
    anywhere: its buttons, its row menu, its form's tabs, its hooks, a chain, a condition, a loop, a shared action
    it calls (``call_action``)."""
    if isinstance(node, dict):
        if node.get("type") == "send_notification" and node.get("rule") == rule:
            return True
        ref = node.get("ref") if node.get("type") == "call_action" else None
        if isinstance(ref, str) and ref not in seen and ref in shared:
            sh = shared[ref]
            if _sends(sh.model_dump() if hasattr(sh, "model_dump") else sh, rule, shared, seen | {ref}):
                return True
        return any(_sends(v, rule, shared, seen) for v in node.values())
    if isinstance(node, list):
        return any(_sends(v, rule, shared, seen) for v in node)
    return False


def may_fire(state: Any, principal: Principal, rule: str) -> bool:
    """Who may fire the action rule *rule* (``POST /api/notify/fire``): a superuser, or a user who may read a screen
    whose actions send it — the screen that would fire it. A rule no screen sends is a superuser's to fire."""
    if principal.is_superuser:
        return True
    from liberty.web.screens import _can_read

    screens = getattr(getattr(state, "screens", None), "screens", None) or {}
    shared = getattr(getattr(state, "actions", None), "actions", None) or {}
    connectors = getattr(state, "connectors", None)
    for app, by_id in screens.items():
        for screen in (by_id or {}).values():
            if _can_read(principal, screen, app=app, connectors=connectors) and _sends(screen.model_dump(), rule, shared):
                return True
    return False


@router.post("/api/notify/fire", summary="Fire an action rule")
async def fire_rule(body: FireBody, request: Request, principal: CurrentPrincipal) -> dict[str, Any]:
    """A screen's ``send_notification`` action. Only a rule whose trigger is ``kind = "action"``
    can be fired this way — the operator opted it in; channels and recipients stay the rule's —
    and only by who may read a screen that sends it (:func:`may_fire`)."""
    from liberty.notify.events import fire_action_rule

    if not may_fire(request.app.state, principal, body.rule):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"Missing permission: a screen that sends the notification {body.rule!r}")
    rules = getattr(request.app.state, "notification_rules", None)
    report = await fire_action_rule(rules, getattr(request.app.state, "notify", None), rule_id=body.rule, payload=body.payload, user=principal.username)
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"no action rule {body.rule!r} (an enabled rule with trigger kind = action)")
    return report.to_dict()


@router.post("/admin/notify/test", summary="Send a test notification")
async def send_test(body: TestBody, request: Request, principal: Developer) -> dict[str, Any]:
    recipients = body.recipients or [f"user:{principal.username}"]
    action = None
    if body.action:
        a = body.action
        if not isinstance(a.get("connector"), str):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="action.connector is required")
        action = ActionTarget(connector=a["connector"], query=a.get("query"), endpoint=a.get("endpoint"), params=dict(a.get("params") or {}))
    report = await _dispatcher(request).dispatch(
        Message(subject=body.subject, body=body.body, link=body.link, rule="test", payload=body.payload),
        channels=list(body.channels), recipients=recipients, action=action,
    )
    return report.to_dict()
