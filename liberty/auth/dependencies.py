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

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from liberty.auth.authstore import AuthBackend
from liberty.auth.oidc import OIDCClient
from liberty.auth.principal import Principal
from liberty.auth.principal import current_principal
from liberty.auth.scope import current_scope, current_username
from liberty.auth.tokens import ACCESS, PERSONAL, TokenError, TokenService
from liberty.connectors.api import current_pool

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
