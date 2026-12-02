"""``/admin/access`` — RBAC management (users + roles), superuser-only.

The framework already *enforces* role-based access (``Principal.has_permission`` against the
colon-segmented permission strings — ``sql:<connector>:<query>``, ``api:<connector>:<endpoint>``,
``ai:chat``, ``*`` wildcards — plus the superuser bypass). Until now those users + roles were
managed only via the ``liberty-admin`` CLI / hand-edited ``auth.toml``. These endpoints expose the
same operations to the Liberty Next → Administer → Access UI: list / create / edit users, set their roles + active
+ superuser + password, and define roles' permission sets.

Works against whichever auth backend is configured (``[auth] backend`` = ``toml`` | ``db``) — both
implement the same :class:`~liberty.auth.authstore.AuthBackend` protocol. A superuser can't lock
*itself* out (deactivate / de-superuser its own account) — guarded below.
"""
from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from liberty.auth.authstore import AuthBackend, AuthError
from liberty.auth.dependencies import CurrentPrincipal, Developer, get_auth_backend, require_superuser
from liberty.auth.principal import Principal
from liberty.auth.scope import ScopeRule

router = APIRouter(prefix="/admin/access", tags=["access"])

Superuser = Annotated[Principal, Depends(require_superuser)]
Backend = Annotated[AuthBackend, Depends(get_auth_backend)]


# ── schemas ───────────────────────────────────────────────────────────────────────────────
class UserCreate(BaseModel):
    username: str = Field(min_length=1, max_length=150)
    password: str | None = Field(default=None, min_length=8)
    email: str | None = Field(default=None, max_length=320)
    full_name: str | None = Field(default=None, max_length=200)
    roles: list[str] = Field(default_factory=list)
    is_superuser: bool = False
    is_active: bool = True
    attributes: dict[str, str | list[str]] = Field(default_factory=dict)
    # Ask for a new password at the first sign-in (the password given here is a temporary one).
    # Ignored without a password (an SSO account).
    must_change_password: bool = False


class UserUpdate(BaseModel):
    # All optional — only the provided fields are applied (PATCH semantics).
    email: str | None = None
    full_name: str | None = None
    roles: list[str] | None = None
    is_active: bool | None = None
    is_superuser: bool | None = None
    attributes: dict[str, str | list[str] | None] | None = None   # replaces the user's attributes
    must_change_password: bool | None = None   # ask (or stop asking) for a new password at the next sign-in


class PasswordSet(BaseModel):
    password: str = Field(min_length=8)
    # A temporary password: the user must choose a new one at the next sign-in.
    must_change: bool = False


class RoleUpsert(BaseModel):
    permissions: list[str] = Field(default_factory=list)
    description: str | None = Field(default=None, max_length=500)
    scope: list[ScopeRule] | None = None   # None keeps the role's current rules; [] clears them


def _role_dict(t: tuple[str, list[str], str | None, list[dict]]) -> dict[str, Any]:
    name, perms, desc, scope = t
    return {"name": name, "permissions": perms, "description": desc, "scope": scope}


# ── users ─────────────────────────────────────────────────────────────────────────────────
@router.get("/users", summary="List users")
async def list_users(_: Developer, backend: Backend) -> dict[str, Any]:
    return {"users": [u.public_dict() for u in await backend.list_users()]}


@router.post("/users", status_code=status.HTTP_201_CREATED, summary="Create user")
async def create_user(body: UserCreate, _: Superuser, backend: Backend) -> dict[str, Any]:
    try:
        u = await backend.create_user(
            body.username, password=body.password, email=body.email, full_name=body.full_name,
            is_superuser=body.is_superuser, is_active=body.is_active, roles=body.roles,
            attributes=body.attributes or None, must_change_password=body.must_change_password,
        )
    except AuthError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return u.public_dict()


@router.patch("/users/{username}", summary="Update user")
async def update_user(username: str, body: UserUpdate, principal: CurrentPrincipal, _: Superuser, backend: Backend) -> dict[str, Any]:
    # Self-lockout guard — don't let a superuser strip its own access in a way that could leave
    # the install unmanageable (deactivate self / drop own superuser).
    if username == principal.username:
        if body.is_active is False:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="You can't deactivate your own account.")
        if body.is_superuser is False:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="You can't remove your own superuser flag.")
    try:
        if body.email is not None or body.full_name is not None:
            # update_profile sets both; fetch current to preserve the one not being changed.
            cur = await backend.get_by_username(username)
            email = body.email if body.email is not None else (cur.email if cur else None)
            full_name = body.full_name if body.full_name is not None else (cur.full_name if cur else None)
            await backend.update_profile(username, full_name=(full_name or None) if full_name is not None else None, email=(email or None) if email is not None else None)
        if body.roles is not None:
            await backend.assign_roles(username, body.roles, replace=True)
        if body.is_active is not None:
            await backend.set_active(username, body.is_active)
        if body.is_superuser is not None:
            await backend.set_superuser(username, body.is_superuser)
        if body.attributes is not None:
            await backend.set_attributes(username, body.attributes, replace=True)
        if body.must_change_password is not None:
            await backend.set_must_change(username, body.must_change_password)
    except AuthError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    u = await backend.get_by_username(username)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"unknown user {username!r}")
    return u.public_dict()


@router.post("/users/{username}/password", summary="Set user password")
async def set_user_password(username: str, body: PasswordSet, _: Superuser, backend: Backend) -> dict[str, Any]:
    try:
        await backend.set_password(username, body.password, must_change=body.must_change)
    except AuthError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {"ok": True}


# ── roles ─────────────────────────────────────────────────────────────────────────────────
@router.get("/menu-rules", summary="What shows a menu entry")
async def menu_rules(request: Request, _: Superuser) -> dict[str, Any]:
    """What the role editor needs to tell whether a role sees a menu entry, beyond the entry's
    own target — the rule of :mod:`liberty.web.menus`: ``dashboards`` gives, per dashboard id,
    the permissions of its data widgets (any one shows the entry) and ``open`` when it has none
    (texts and links: shown to all); ``explorer`` the models of each application (any one shows
    its Data Explorer page); ``needs`` what a grant on each entry gives, per application — the
    queries, endpoints and functions the server works out for "read" and, on top, for "change"
    (:mod:`liberty.web.menu_access`), so the editor can say what a tick means."""
    from liberty.web.dashboards import widget_permissions
    from liberty.web.menu_access import access_of

    st = request.app.state
    charts = getattr(st, "charts", None)
    dashboards: dict[str, Any] = {}
    catalog = getattr(st, "dashboards", None)
    for _scope, _did, d in (catalog.iter_dashboards() if catalog is not None else []):
        perms, has_data = widget_permissions(d, charts)
        dashboards[d.qualified_id] = {"permissions": perms, "open": not has_data}
    explorer: dict[str, list[str]] = {}
    models = getattr(st, "explorer", None)
    for app, mid, _m in (models.items() if models is not None and hasattr(models, "items") else []):
        explorer.setdefault(app, []).append(mid)
    needs: dict[str, dict[str, dict[str, list[str]]]] = {}
    for (app, entry), need in access_of(st).needs.items():
        needs.setdefault(app, {})[entry] = {level: list(perms) for level, perms in need.items()}
    return {"dashboards": dashboards, "explorer": explorer, "needs": needs}


@router.get("/user-accounts", summary="List the users' accounts on applications")
async def user_accounts(request: Request, _: Superuser) -> dict[str, Any]:
    """The accounts a user may have on the servers the applications call — one per user attribute an API connector
    reads to name the signed-in user there (its acting-user header, or a token per user): ``{accounts: [{attribute,
    label, connectors, fallback}]}``, by label. The user form shows one field each; empty, the server knows the user by
    his Liberty name (``fallback = "username"``) — or, for a token per user, not at all (``fallback = "none"``)."""
    st = request.app.state
    registry = getattr(st, "connectors", None)
    menus = getattr(st, "menus", None)
    by_attr: dict[str, dict[str, Any]] = {}
    for name in (registry.names() if registry is not None else []):
        try:
            conn = registry.api(name)
        except Exception:  # noqa: BLE001 — a SQL connector: no server account
            continue
        cfg = conn.config
        uses: list[tuple[str, str]] = []
        if cfg.acting_user_header and (cfg.acting_user_attribute or "").strip():
            uses.append((cfg.acting_user_attribute.strip(), "username"))
        if cfg.auth_type == "user_jwt" and (cfg.auth_jwt_user_attribute or "").strip():
            uses.append((cfg.auth_jwt_user_attribute.strip(), "none"))
        for attr, fallback in uses:
            apps = list(cfg.applications or []) or [name]
            labels = []
            for a in apps:
                menu = menus.menus.get(a) if menus is not None else None
                labels.append((menu.label if menu and menu.label else a))
            e = by_attr.setdefault(attr, {"attribute": attr, "labels": [], "connectors": [], "fallback": fallback})
            e["connectors"].append(name)
            e["labels"] += [x for x in labels if x not in e["labels"]]
            if fallback == "none":
                e["fallback"] = "none"
    out = [{"attribute": e["attribute"], "label": " · ".join(e["labels"]), "connectors": sorted(e["connectors"]), "fallback": e["fallback"]}
           for e in by_attr.values()]
    return {"accounts": sorted(out, key=lambda e: e["label"].lower())}


@router.get("/role-templates", summary="List the predefined roles")
async def role_templates(request: Request, _: Superuser, backend: Backend) -> dict[str, Any]:
    """The predefined roles the applications ship (``roles.toml`` — :mod:`liberty.auth.role_templates`),
    in the request's language, each with ``exists``: a role of that name is already in the store.
    Picking one in *Access → Roles* opens it as a new role; saving it is the ordinary upsert."""
    from liberty.auth.role_templates import load_role_templates
    from liberty.licensing import offered
    from liberty.web.deps import request_language

    try:
        catalogue = load_role_templates(request.app.state.settings.auth.roles_path)
    except Exception as exc:  # noqa: BLE001 — a file that cannot be read is said, with its reason
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"predefined roles: {exc}") from exc
    language = request_language(request)
    held = {name for name, *_ in await backend.list_roles()}
    return {"templates": [
        {
            "id": rid, "app": t.app, "label": t.text("label", language), "description": t.text("description", language),
            "permissions": list(t.permissions), "scope": [r.model_dump(exclude_none=True) for r in t.scope], "exists": rid in held,
        }
        for rid, t in sorted(catalogue.roles.items(), key=lambda kv: (kv[1].app or "", kv[0]))
        if offered(getattr(request.app.state, "connectors", None), t.app)       # not those of an application the licence does not cover
    ]}


@router.get("/roles", summary="List roles")
async def list_roles(_: Developer, backend: Backend) -> dict[str, Any]:
    return {"roles": [_role_dict(r) for r in await backend.list_roles()]}


@router.put("/roles/{name}", summary="Upsert role")
async def upsert_role(name: str, body: RoleUpsert, _: Superuser, backend: Backend) -> dict[str, Any]:
    # get_or_create_role is an upsert — creates the role or replaces its permissions / description.
    t = await backend.get_or_create_role(name, permissions=body.permissions, description=body.description, scope=body.scope)
    return _role_dict(t)
