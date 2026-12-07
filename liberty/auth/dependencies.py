"""FastAPI dependencies for authentication and authorisation.

* :func:`get_current_principal` — require a valid ``access`` JWT, return a
  :class:`Principal` built from its claims (no DB hit); on an ``/api/`` route a personal token made
  for the API is taken too (the account re-read);
* :func:`optional_principal` — same, but ``None`` instead of 401 when absent;
* :func:`require_permission` / :func:`require_role` — dependency factories that
  401 if unauthenticated, 403 if the principal lacks the permission/role;
* :func:`get_auth_backend` — the configured :class:`AuthBackend` (TOML or DB);
* :func:`get_oidc` — the configured :class:`OIDCClient`, or 404 if OIDC is off.

Wiring is read from ``request.app.state`` (set in the app lifespan), so these
work with whatever ``Settings`` the app was started with.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from liberty.auth.authstore import AuthBackend
from liberty.auth.oidc import OIDCClient
from liberty.auth.principal import DEVELOP, Principal
from liberty.auth.principal import current_principal
from liberty.auth.scope import current_scope, current_username
from liberty.auth.tokens import ACCESS, PERSONAL, TokenError, TokenService
from liberty.connectors.api import current_language, current_pool

_bearer = HTTPBearer(auto_error=False, description="Liberty access token")
_BearerDep = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]


# -- app.state accessors ---------------------------------------------------- #


def get_token_service(request: Request) -> TokenService:
    return request.app.state.token_service


def get_auth_backend(request: Request) -> AuthBackend:
    return request.app.state.auth_backend


def get_login_throttle(request: Request):  # -> liberty.auth.throttle.LoginThrottle
    return request.app.state.login_throttle


def get_oidc(request: Request) -> OIDCClient:
    client: OIDCClient | None = getattr(request.app.state, "oidc", None)
    if client is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="OIDC is not configured")
    return client


# -- principal -------------------------------------------------------------- #

_UNAUTHENTICATED = HTTPException(
    status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated",
    headers={"WWW-Authenticate": "Bearer"},
)


def _principal_from_credentials(
    creds: HTTPAuthorizationCredentials | None, tokens: TokenService
) -> Principal | None:
    if creds is None or (creds.scheme or "").lower() != "bearer":
        return None
    try:
        claims = tokens.decode(creds.credentials, expected_type=ACCESS)
    except TokenError as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    return Principal.from_claims(claims)


# What a session signed in with a temporary password may call (route paths, before base_path).
_ALLOWED_BEFORE_CHANGE = frozenset({"/auth/me", "/auth/change-password"})


async def _principal_of_request(request: Request, creds: HTTPAuthorizationCredentials | None, tokens: TokenService) -> Principal | None:
    """The caller of a request: an access token (the browser), or — on a route under ``/api/`` only — a
    personal token made for the API (``use = api``: another system; the account re-read, never a
    superuser, see :func:`liberty.auth.routes.principal_from_api_token`)."""
    try:
        return _principal_from_credentials(creds, tokens)
    except HTTPException as refused:
        first = refused
    path = getattr(request.scope.get("route"), "path", "") or ""
    if creds is None or not path.startswith("/api/"):
        raise first
    try:
        claims = tokens.decode(creds.credentials, expected_type=PERSONAL)
    except TokenError:
        raise first from None                           # not a personal token: the access token's own refusal stands
    if claims.get("use") != "api":
        raise first
    from liberty.auth.routes import principal_from_api_token   # routes imports this module
    try:
        return await principal_from_api_token(creds.credentials, tokens, request.app.state.auth_backend)
    except TokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=f"Invalid token: {exc}",
                            headers={"WWW-Authenticate": "Bearer"}) from exc


async def get_current_principal(
    request: Request, creds: _BearerDep, tokens: Annotated[TokenService, Depends(get_token_service)]
) -> Principal:
    principal = await _principal_of_request(request, creds, tokens)
    if principal is None:
        raise _UNAUTHENTICATED
    # Row-level data scope for everything this request runs (contextvars are per task, so one
    # request never sees another's; this dependency is async on purpose — a sync one runs in a
    # worker thread whose context copy is thrown away). SQLConnector.execute() falls back to it when no explicit
    # scope is passed; a background job has no request and stays unrestricted.
    current_scope.set(principal.data_scope)
    current_username.set(principal.username)
    current_principal.set(principal)
    # A temporary password: nothing but the change (and who am I) until it's done — enforced here,
    # not only by the sign-in page, so the API can't be used with a password an admin handed out.
    if principal.must_change_password:
        route = request.scope.get("route")
        if getattr(route, "path", None) not in _ALLOWED_BEFORE_CHANGE:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="password change required",
                                headers={"X-Liberty-Password-Change": "required"})
    # The environment picked for the screen (the app switcher's pool) — an API connector with
    # per-pool targets (AIS per JDE environment) calls that environment's server.
    current_pool.set((request.headers.get("x-liberty-pool") or "").strip() or None)
    # …and the language the user reads: what a call explains a refusal in (a date the server would not read)
    from liberty.web.deps import request_language
    current_language.set(request_language(request))
    return principal


async def optional_principal(
    creds: _BearerDep, tokens: Annotated[TokenService, Depends(get_token_service)]
) -> Principal | None:
    return _principal_from_credentials(creds, tokens)


CurrentPrincipal = Annotated[Principal, Depends(get_current_principal)]
OptionalPrincipal = Annotated[Principal | None, Depends(optional_principal)]


# -- authorisation guards --------------------------------------------------- #


def require_permission(permission: str):
    """Dependency: 401 if unauthenticated, 403 if the principal lacks *permission*."""

    def _guard(principal: CurrentPrincipal) -> Principal:
        if not principal.has_permission(permission):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, detail=f"Missing permission: {permission}"
            )
        return principal

    return _guard


def require_role(role: str):
    """Dependency: 401 if unauthenticated, 403 if the principal lacks *role*."""

    def _guard(principal: CurrentPrincipal) -> Principal:
        if not principal.has_role(role):
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"Missing role: {role}")
        return principal

    return _guard


def require_superuser(principal: CurrentPrincipal) -> Principal:
    if not principal.is_superuser:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Superuser required")
    return principal


# -- the developer: the Liberty Next workspace without its administration --------------------------- #

def _config_files(settings: Any) -> set[Path]:
    """The configuration files on disk: every ``*.toml`` of the configuration folder and the files the settings name
    elsewhere (the pools, the jobs, the AI material, the notifications, the report templates, the interfaces…)."""
    files: set[Path] = set()
    base = Path(settings.connectors.config_path).parent
    if base.is_dir():
        files.update(base.glob("*.toml"))
        files.update((base / "tests").glob("*.toml"))          # the applications' test suites (liberty.apptests)
    for section in (settings.menus, settings.screens, settings.charts, settings.actions, settings.dashboards, settings.explorer,
                    settings.interfaces, settings.ai, settings.jobs, settings.notify):
        if getattr(section, "config_path", None):
            files.add(Path(section.config_path))
    for extra in (settings.connectors.dictionary_path, settings.connectors.pools_path, settings.reports.templates_config_path):
        if extra:
            files.add(Path(extra))
    return {f for f in files if f.is_file()}


def _env_values_on_disk(settings: Any) -> set[tuple[str, str]]:
    """Every ``(key, value)`` of the configuration on disk whose value holds a ``${VAR}`` reference."""
    import tomllib

    found: set[tuple[str, str]] = set()

    def walk(node: Any, key: str = "") -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, str(k))
        elif isinstance(node, list):
            for v in node:
                walk(v, key)
        elif isinstance(node, str) and "${" in node:
            found.add((key, node))

    for f in _config_files(settings):
        try:
            walk(tomllib.loads(f.read_text(encoding="utf-8")))
        except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError):
            continue
    return found


def new_env_references(body: Any, on_disk: set[tuple[str, str]]) -> list[str]:
    """The ``${VAR}`` references *body* (a request's JSON) brings that the configuration does not hold: a string with
    one is accepted only as a value already written so on disk (the same key, the same value — an editor sending back
    what it was shown, a secret shown as its reference). Every
    configuration file is read with its references resolved (:func:`liberty.config.substitute_env`): a new one would
    put the server's environment — its signing secret, its master key — where a developer reads it back."""
    from liberty.config import _ENV_REF

    bad: list[str] = []

    def walk(node: Any, key: str = "") -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, str(k))
        elif isinstance(node, list):
            for v in node:
                walk(v, key)
        elif isinstance(node, str) and _ENV_REF.search(node):
            if (key, node) not in on_disk:
                bad.extend(m.group(0) for m in _ENV_REF.finditer(node))

    walk(body)
    return bad


async def refuse_new_env_references(request: Request, principal: Principal) -> None:
    """403 when *principal* — not a superuser — writes a new ``${VAR}`` reference (:func:`new_env_references`): what a
    developer, who edits jobs (``nomaflow:edit``) or writes the tests (``tests:edit``) sends is read back with its
    references resolved. Reads (GET…) and forms (an upload carries data, not configuration) pass."""
    if principal.is_superuser or request.method in ("GET", "HEAD", "OPTIONS"):
        return
    # what FastAPI reads as JSON: a json content type, or none at all
    content_type = (request.headers.get("content-type") or "").lower()
    if content_type and "json" not in content_type:
        return
    raw = await request.body()
    if b"${" not in raw and b"\\u" not in raw:         # a "$" or a "{" may be written \u0024 / \u007b in JSON
        return
    import json

    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    if body is None:                                     # not JSON after all: refused only when it plainly writes one
        bad = ["${"] if b"${" in raw else []
    else:
        bad = new_env_references(body, _env_values_on_disk(request.app.state.settings))
    if bad:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            detail=f"a reference to the server's environment ({', '.join(sorted(set(bad)))}) is written by a superuser")


async def require_developer(request: Request, principal: CurrentPrincipal) -> Principal:
    """Dependency: a superuser, or a developer (:data:`liberty.auth.principal.DEVELOP` — the Liberty Next workspace
    without its administration). A developer's change may not bring a new ``${VAR}`` reference to the server's
    environment (:func:`refuse_new_env_references`): that stays a superuser's. 403 otherwise."""
    if principal.is_superuser:
        return principal
    if not principal.is_developer:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Developer or superuser required")
    await refuse_new_env_references(request, principal)
    return principal


require_developer.permission = DEVELOP  # type: ignore[attr-defined]  — read by the developer reference (devref)

#: A superuser or a developer (``liberty:develop``) — the routes that build the applications.
Developer = Annotated[Principal, Depends(require_developer)]
