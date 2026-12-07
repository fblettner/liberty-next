"""Auth store — users / roles, backed by either a TOML file or the database.

Two interchangeable backends behind one async interface (:class:`AuthBackend`), both returning
:class:`UserRecord` values so the ``/auth`` routes and ``liberty-admin`` don't care which is in use:

* **toml** (the default) — ``config/auth.toml`` holds the roles and users. No database is needed to
  start the framework; for "lots of users" point customers at OIDC/LDAP instead. Hot-reloadable like
  the other config files; ``liberty-admin`` edits it; mutations write atomically and ``chmod 600``.
* **db** — the ``ly2_users`` / ``ly2_roles`` / ``ly2_user_roles`` tables on the ``[auth] pool``
  (created by ``liberty-admin init-db``). Wraps the existing ORM/:class:`AuthService`.

Picked via ``[auth] backend = "toml" | "db"``. Login passwords are Argon2id either way (one-way —
a stolen file/DB can't yield plaintext); the toml file's `auth.toml` is a deployment secret (mode 600).
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from collections.abc import Mapping, Sequence
from typing import Any, Protocol, runtime_checkable

import tomli_w
from pydantic import BaseModel, ConfigDict, Field

from liberty.auth.db import AuthDatabase
from liberty.auth.models import User, new_account_key
from liberty.auth.oidc_roles import (
    DOMAIN_REFUSED, NO_ACCOUNT, OIDCRefused, choose_link, claim_text, creation_refused, sync_roles, verified_email,
)
from liberty.auth.password import hash_password, needs_rehash, verify_password
from liberty.auth.scope import ScopeRule, apply_claim_attributes, merge_attributes, normalize_attributes, resolve_scope
from liberty.auth.role_templates import effective
from liberty.auth.service import AuthError, AuthService, RoleHeld

ADMIN_ROLE = "admin"


# --------------------------------------------------------------------------- #
# config/auth.toml schema
# --------------------------------------------------------------------------- #


class AuthRole(BaseModel):
    """A role: a list of permission strings (``"sql:liberty:read"``, ``"*"`` = everything)."""

    model_config = ConfigDict(extra="forbid")

    permissions: list[str] = Field(default_factory=list)
    description: str | None = None
    # Row-level data scope (C1): which rows a holder of this role may see — see liberty.auth.scope.
    scope: list[ScopeRule] = Field(default_factory=list)
    # A role added from the catalogue: the delivery's permissions when it was last saved — it then follows
    # the delivery (liberty.auth.role_templates.effective). None: the operator's own role.
    delivered: list[str] | None = None


class AuthUser(BaseModel):
    """A user. ``password_hash`` is an Argon2 hash (``None`` for OIDC-only accounts — they have no
    local password). ``superuser`` bypasses permission checks (a role with ``"*"`` does the same)."""

    model_config = ConfigDict(extra="forbid")

    password_hash: str | None = None
    roles: list[str] = Field(default_factory=list)
    active: bool = True
    superuser: bool = False
    provider: str = "local"          # "local" | "oidc"
    sub: str | None = None           # the OIDC subject, for provider == "oidc"
    email: str | None = None
    full_name: str | None = None
    # Free-form attributes a role's scope may read (`source = "#USER.company#"`): company, pole, …
    attributes: dict[str, str | list[str]] = Field(default_factory=dict)
    # A new password is required at the next local sign-in (created / reset with a temporary one).
    must_change_password: bool = False
    # The roles the identity provider gave at the last OIDC sign-in (liberty.auth.oidc_roles.sync_roles): the
    # next one takes away those it no longer sends — never a role given in Liberty.
    idp_roles: list[str] = Field(default_factory=list)
    # This account, as opposed to one made later under the same name: a new user gets one, its tokens carry it
    # (liberty.auth.tokens.same_account). None — a user of the file made before keys existed, or written by hand:
    # read as such (load_auth), never filled in, so the tokens it holds keep working.
    account_key: str | None = Field(default_factory=new_account_key)


class AuthFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    roles: dict[str, AuthRole] = Field(default_factory=dict)
    users: dict[str, AuthUser] = Field(default_factory=dict)


def load_auth(path: Path | str) -> AuthFile:
    """Load ``auth.toml``; a missing file yields an empty store."""
    path = Path(path)
    if not path.exists():
        return AuthFile()
    with path.open("rb") as fh:
        data = tomllib.load(fh)
    for user in (data.get("users") or {}).values():
        if isinstance(user, dict):
            user.setdefault("account_key", None)      # a user without a key stays without: no new key on reading
    return AuthFile.model_validate(data)


def _strip_none(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _strip_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_strip_none(v) for v in value]
    return value


def save_auth(path: Path | str, file: AuthFile) -> None:
    """Write *file* to *path* atomically (temp file + replace) and ``chmod 600`` it (TOML has no
    null, so ``None`` fields are dropped)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = _strip_none(file.model_dump())
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("wb") as fh:
        tomli_w.dump(data, fh)
    tmp.replace(path)
    try:
        os.chmod(path, 0o600)
    except OSError:  # pragma: no cover — best effort (e.g. Windows)
        pass


# --------------------------------------------------------------------------- #
# the common record + backend interface
# --------------------------------------------------------------------------- #


@dataclass(slots=True)
class UserRecord:
    """Backend-agnostic user view. ``id`` is the JWT subject — ``str(db id)`` for the DB backend,
    the username for the TOML backend."""

    id: str
    username: str
    email: str | None
    full_name: str | None
    password_hash: str | None
    is_active: bool
    is_superuser: bool
    provider: str
    provider_subject: str | None
    roles: list[str]
    permissions: list[str]
    attributes: dict[str, Any] = field(default_factory=dict)
    # The resolved data scope (liberty.auth.scope.resolve_scope): None = unrestricted.
    scope: list[list[dict[str, Any]]] | None = None
    # A new password is required at the next local sign-in.
    must_change_password: bool = False
    # Among the roles, those the identity provider gave (an OIDC sign-in with [oidc] roles_claim).
    idp_roles: list[str] = field(default_factory=list)
    # This account as opposed to one made later under the same name (None: made before keys existed) — what its
    # tokens carry; never shown (public_dict).
    account_key: str | None = None

    @property
    def role_names(self) -> list[str]:
        return self.roles

    def public_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "username": self.username, "email": self.email, "full_name": self.full_name,
            "is_active": self.is_active, "is_superuser": self.is_superuser, "provider": self.provider,
            "roles": self.roles, "permissions": self.permissions, "attributes": dict(self.attributes),
            "scope": self.scope, "must_change_password": self.must_change_password,
            "idp_roles": [r for r in self.idp_roles if r in self.roles],
        }


@runtime_checkable
class AuthBackend(Protocol):
    async def authenticate(self, username: str, password: str) -> UserRecord | None: ...
    async def get_by_id(self, subject_id: str) -> UserRecord | None: ...
    async def get_by_username(self, username: str) -> UserRecord | None: ...
    async def provision_oidc_user(
        self, claims: dict, *, username_claim: str = "preferred_username",
        email_claim: str = "email", name_claim: str = "name", default_roles: list[str] | None = None,
        attribute_claims: Mapping[str, str] | None = None, create: bool = True,
        allowed_domains: Sequence[str] = (), idp_roles: set[str] | None = None,
    ) -> UserRecord: ...
    async def list_users(self) -> list[UserRecord]: ...
    async def list_roles(self) -> list[tuple[str, list[str], str | None, list[dict]]]: ...  # (name, permissions, description, scope)
    async def count_users(self) -> int: ...
    async def create_user(
        self, username: str, *, password: str | None = None, email: str | None = None,
        full_name: str | None = None, is_superuser: bool = False, is_active: bool = True,
        roles: list[str] | None = None, provider: str = "local", provider_subject: str | None = None,
        attributes: Mapping[str, Any] | None = None, must_change_password: bool = False,
    ) -> UserRecord: ...
    async def set_password(self, username: str, password: str, *, must_change: bool = False) -> UserRecord: ...
    async def set_must_change(self, username: str, value: bool) -> UserRecord: ...
    async def set_active(self, username: str, active: bool) -> UserRecord: ...
    async def set_superuser(self, username: str, value: bool) -> UserRecord: ...
    async def update_profile(
        self, username: str, *, full_name: str | None, email: str | None,
    ) -> UserRecord: ...
    async def assign_roles(self, username: str, roles: list[str], *, replace: bool = False) -> UserRecord: ...
    async def get_or_create_role(
        self, name: str, *, permissions: list[str] | None = None, description: str | None = None,
        scope: list[ScopeRule] | None = None,
    ) -> tuple[str, list[str], str | None, list[dict]]: ...
    async def set_attributes(self, username: str, attributes: Mapping[str, Any], *, replace: bool = False) -> UserRecord: ...
    async def delete_user(self, username: str) -> UserRecord: ...  # the account as it was (AuthError: unknown)
    async def ready(self) -> None: ...  # backend-specific "make sure it can be used" (init-db / touch the file)


# --------------------------------------------------------------------------- #
# TOML backend
# --------------------------------------------------------------------------- #


#: ``get_or_create_role(delivered=KEEP)``: the role's link to the delivery is left as it is
KEEP: Any = object()


def _role_tuple(name: str, r: AuthRole) -> tuple[str, list[str], str | None, list[dict]]:
    return (name, list(r.permissions), r.description, [x.model_dump(exclude_none=True) for x in r.scope])


class TomlAuthBackend:
    """Users / roles in ``config/auth.toml`` — no database. The file is reloaded on every call (it's
    small) so a hand edit / hot-reload takes effect immediately."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    # -- helpers ----------------------------------------------------------- #

    def _resolve(self, f: AuthFile, u: AuthUser) -> tuple[list[str], bool]:
        perms: set[str] = set()
        for rn in u.roles:
            r = f.roles.get(rn)
            if r is not None:
                perms.update(effective(rn, r.permissions, r.delivered))      # a delivered role follows the delivery
        return sorted(perms), bool(u.superuser)

    def _record(self, f: AuthFile, username: str, u: AuthUser) -> UserRecord:
        perms, sup = self._resolve(f, u)
        scope = resolve_scope(
            [f.roles[rn].scope for rn in u.roles if rn in f.roles], u.attributes, superuser=sup,
        )
        return UserRecord(
            id=username, username=username, email=u.email, full_name=u.full_name,
            password_hash=u.password_hash, is_active=u.active, is_superuser=sup,
            provider=u.provider, provider_subject=u.sub, roles=sorted(u.roles), permissions=perms,
            attributes=dict(u.attributes), scope=scope, must_change_password=u.must_change_password,
            idp_roles=list(u.idp_roles), account_key=u.account_key,
        )

    def _get(self, f: AuthFile, username: str) -> AuthUser:
        u = f.users.get(username)
        if u is None:
            raise AuthError(f"unknown user {username!r}")
        return u

    # -- AuthBackend ------------------------------------------------------- #

    async def ready(self) -> None:
        """Create an empty auth.toml if it doesn't exist (so liberty-admin can write to it)."""
        if not self.path.exists():
            save_auth(self.path, AuthFile())

    async def authenticate(self, username: str, password: str) -> UserRecord | None:
        f = load_auth(self.path)
        u = f.users.get(username)
        if u is None or not u.active or not u.password_hash or not verify_password(u.password_hash, password):
            return None
        if needs_rehash(u.password_hash):
            u.password_hash = hash_password(password)
            save_auth(self.path, f)
        return self._record(f, username, u)

    async def get_by_id(self, subject_id: str) -> UserRecord | None:
        f = load_auth(self.path)
        u = f.users.get(subject_id)
        return self._record(f, subject_id, u) if u else None

    async def get_by_username(self, username: str) -> UserRecord | None:
        # TOML keys users by username, so this mirrors get_by_id — but keep it distinct so callers
        # don't rely on that coincidence (the DB backend keys by numeric id).
        f = load_auth(self.path)
        u = f.users.get(username)
        return self._record(f, username, u) if u else None

    async def provision_oidc_user(
        self, claims: dict, *, username_claim: str = "preferred_username",
        email_claim: str = "email", name_claim: str = "name", default_roles: list[str] | None = None,
        attribute_claims: Mapping[str, str] | None = None, create: bool = True,
        allowed_domains: Sequence[str] = (), idp_roles: set[str] | None = None,
    ) -> UserRecord:
        sub = claims.get("sub")
        if not sub:
            raise AuthError("OIDC claims missing 'sub'")
        sub, email, full_name = str(sub), claim_text(claims, email_claim), claim_text(claims, name_claim)
        base = claim_text(claims, username_claim) or email or f"oidc:{sub}"
        f = load_auth(self.path)
        un = next((n for n, u in f.users.items() if u.provider == "oidc" and u.sub == sub), None)
        if un is None:
            # never a second account for the same person: the account of that username, else of that verified e-mail
            mail = verified_email(claims, email)
            by_email = [n for n, u in f.users.items() if mail and (u.email or "").strip().lower() == mail]
            un = choose_link(sub, base if base in f.users else None, by_email, lambda n: f.users[n].sub)
            if un is not None and f.users[un].active:
                # linked to the SSO: it signs in there only — its local password goes (it could no longer be changed: the
                # password routes are a local account's), with the must-change flag
                f.users[un].provider, f.users[un].sub = "oidc", sub
                f.users[un].password_hash, f.users[un].must_change_password = None, False
        if un is not None:
            u = f.users[un]
            if not u.active:
                return self._record(f, un, u)          # refused by the caller, left as it is
            if email is not None:
                u.email = email
            if full_name is not None:
                u.full_name = full_name
            u.attributes = apply_claim_attributes(u.attributes, claims, attribute_claims)
            if idp_roles is not None:
                u.roles, u.idp_roles = sync_roles(u.roles, u.idp_roles, {r for r in idp_roles if r in f.roles})
            save_auth(self.path, f)
            return self._record(f, un, u)
        if not create:
            raise OIDCRefused(NO_ACCOUNT, f"no Liberty account for {base!r}")
        why = creation_refused(claims, email, allowed_domains)
        if why:
            raise OIDCRefused(DOMAIN_REFUSED, why)
        roles, given = sync_roles(default_roles or [], [], {r for r in (idp_roles or set()) if r in f.roles})
        u = AuthUser(
            roles=roles, provider="oidc", sub=sub, email=email, full_name=full_name,
            attributes=apply_claim_attributes({}, claims, attribute_claims), idp_roles=given,
        )
        f.users[base] = u
        save_auth(self.path, f)
        return self._record(f, base, u)

    async def list_users(self) -> list[UserRecord]:
        f = load_auth(self.path)
        return [self._record(f, un, u) for un, u in sorted(f.users.items())]

    async def list_roles(self) -> list[tuple[str, list[str], str | None, list[dict]]]:
        f = load_auth(self.path)
        return [_role_tuple(n, r) for n, r in sorted(f.roles.items())]

    async def count_users(self) -> int:
        return len(load_auth(self.path).users)

    async def create_user(
        self, username: str, *, password: str | None = None, email: str | None = None,
        full_name: str | None = None, is_superuser: bool = False, is_active: bool = True,
        roles: list[str] | None = None, provider: str = "local", provider_subject: str | None = None,
        attributes: Mapping[str, Any] | None = None, must_change_password: bool = False,
    ) -> UserRecord:
        f = load_auth(self.path)
        if username in f.users:
            raise AuthError(f"user {username!r} already exists")
        for rn in roles or []:
            if rn not in f.roles:
                raise AuthError(f"unknown role {rn!r}")
        u = AuthUser(
            password_hash=hash_password(password) if password else None, roles=list(roles or []),
            active=is_active, superuser=is_superuser, provider=provider, sub=provider_subject,
            email=email, full_name=full_name, attributes=normalize_attributes(attributes),
            # only a local account with a password can be asked to change it
            must_change_password=bool(must_change_password and password and provider == "local"),
        )
        f.users[username] = u
        save_auth(self.path, f)
        return self._record(f, username, u)

    async def set_password(self, username: str, password: str, *, must_change: bool = False) -> UserRecord:
        f = load_auth(self.path)
        u = self._get(f, username)
        u.password_hash = hash_password(password)
        u.must_change_password = bool(must_change)
        save_auth(self.path, f)
        return self._record(f, username, u)

    async def set_must_change(self, username: str, value: bool) -> UserRecord:
        f = load_auth(self.path)
        u = self._get(f, username)
        u.must_change_password = bool(value and u.password_hash and u.provider == "local")
        save_auth(self.path, f)
        return self._record(f, username, u)

    async def set_active(self, username: str, active: bool) -> UserRecord:
        f = load_auth(self.path)
        u = self._get(f, username)
        u.active = active
        save_auth(self.path, f)
        return self._record(f, username, u)

    async def set_superuser(self, username: str, value: bool) -> UserRecord:
        f = load_auth(self.path)
        u = self._get(f, username)
        u.superuser = value
        save_auth(self.path, f)
        return self._record(f, username, u)

    async def update_profile(self, username: str, *, full_name: str | None, email: str | None) -> UserRecord:
        f = load_auth(self.path)
        u = self._get(f, username)
        u.full_name = full_name
        u.email = email
        save_auth(self.path, f)
        return self._record(f, username, u)

    async def set_attributes(self, username: str, attributes: Mapping[str, Any], *, replace: bool = False) -> UserRecord:
        f = load_auth(self.path)
        u = self._get(f, username)
        u.attributes = merge_attributes(u.attributes, attributes, replace=replace)
        save_auth(self.path, f)
        return self._record(f, username, u)

    async def delete_user(self, username: str) -> UserRecord:
        f = load_auth(self.path)
        rec = self._record(f, username, self._get(f, username))
        del f.users[username]
        save_auth(self.path, f)
        return rec

    async def assign_roles(self, username: str, roles: list[str], *, replace: bool = False) -> UserRecord:
        f = load_auth(self.path)
        u = self._get(f, username)
        for rn in roles:
            if rn not in f.roles:
                raise AuthError(f"unknown role {rn!r}")
        u.roles = sorted(set(roles)) if replace else sorted(set(u.roles) | set(roles))
        save_auth(self.path, f)
        return self._record(f, username, u)

    async def get_or_create_role(
        self, name: str, *, permissions: list[str] | None = None, description: str | None = None,
        scope: list[ScopeRule] | None = None, delivered: list[str] | None | object = KEEP,
    ) -> tuple[str, list[str], str | None, list[dict]]:
        f = load_auth(self.path)
        r = f.roles.get(name)
        if r is None:
            r = AuthRole(permissions=list(permissions or []), description=description, scope=list(scope or []))
            f.roles[name] = r
        else:
            if permissions is not None:
                r.permissions = list(permissions)
            if description is not None:
                r.description = description
            if scope is not None:
                r.scope = list(scope)
        if delivered is not KEEP:
            r.delivered = list(delivered) if isinstance(delivered, list) else None
        save_auth(self.path, f)
        return _role_tuple(name, r)

    async def delivered_of(self) -> dict[str, list[str] | None]:
        """Per role, the delivery's permissions when it was last saved (None: the operator's own)."""
        return {n: (list(r.delivered) if r.delivered is not None else None) for n, r in load_auth(self.path).roles.items()}

    async def delete_role(self, name: str) -> None:
        """Remove the role *name*. Refused while someone holds it (``AuthError`` naming them)."""
        f = load_auth(self.path)
        if name not in f.roles:
            raise AuthError(f"unknown role {name!r}")
        holders = sorted(u for u, rec in f.users.items() if name in rec.roles)
        if holders:
            raise RoleHeld(name, holders)
        del f.roles[name]
        save_auth(self.path, f)


# --------------------------------------------------------------------------- #
# DB backend (thin adapter over AuthDatabase + AuthService)
# --------------------------------------------------------------------------- #


class DbAuthBackend:
    """The ``ly2_*`` tables — wraps :class:`AuthService` (one session per call) and maps its ORM
    objects to :class:`UserRecord`s."""

    def __init__(self, db: AuthDatabase) -> None:
        self.db = db

    @staticmethod
    def _record(u: User) -> UserRecord:
        scope = resolve_scope(
            [[ScopeRule.model_validate(r) for r in (role.scope or [])] for role in u.roles],
            u.attributes or {}, superuser=bool(u.is_superuser),
        )
        return UserRecord(
            id=str(u.id), username=u.username, email=u.email, full_name=u.full_name,
            password_hash=u.password_hash, is_active=u.is_active, is_superuser=u.is_superuser,
            provider=u.provider, provider_subject=u.provider_subject, roles=u.role_names, permissions=u.permissions,
            attributes=dict(u.attributes or {}), scope=scope, must_change_password=bool(u.must_change_password),
            idp_roles=list(u.idp_roles or []), account_key=u.account_key,
        )

    async def ready(self) -> list:
        return await self.db.create_schema()

    async def authenticate(self, username: str, password: str) -> UserRecord | None:
        async with self.db.session() as s:
            u = await AuthService(s).authenticate(username, password)
            return self._record(u) if u else None

    async def get_by_id(self, subject_id: str) -> UserRecord | None:
        try:
            uid = int(subject_id)
        except (TypeError, ValueError):
            return None
        async with self.db.session() as s:
            u = await AuthService(s).get_user(uid)
            return self._record(u) if u else None

    async def get_by_username(self, username: str) -> UserRecord | None:
        async with self.db.session() as s:
            u = await AuthService(s).get_user_by_username(username)
            return self._record(u) if u else None

    async def provision_oidc_user(
        self, claims: dict, *, username_claim: str = "preferred_username",
        email_claim: str = "email", name_claim: str = "name", default_roles: list[str] | None = None,
        attribute_claims: Mapping[str, str] | None = None, create: bool = True,
        allowed_domains: Sequence[str] = (), idp_roles: set[str] | None = None,
    ) -> UserRecord:
        async with self.db.session() as s:
            u = await AuthService(s).provision_oidc_user(
                claims, username_claim=username_claim, email_claim=email_claim, name_claim=name_claim,
                default_roles=default_roles, attribute_claims=attribute_claims, create=create,
                allowed_domains=allowed_domains, idp_roles=idp_roles,
            )
            return self._record(u)

    async def list_users(self) -> list[UserRecord]:
        async with self.db.session() as s:
            return [self._record(u) for u in await AuthService(s).list_users()]

    async def list_roles(self) -> list[tuple[str, list[str], str | None, list[dict]]]:
        from sqlalchemy import select
        from liberty.auth.models import Role
        async with self.db.session() as s:
            rows = (await s.execute(select(Role).order_by(Role.name))).scalars().all()
            return [(r.name, list(r.permissions or []), r.description, list(r.scope or [])) for r in rows]

    async def count_users(self) -> int:
        async with self.db.session() as s:
            return await AuthService(s).count_users()

    async def create_user(
        self, username: str, *, password: str | None = None, email: str | None = None,
        full_name: str | None = None, is_superuser: bool = False, is_active: bool = True,
        roles: list[str] | None = None, provider: str = "local", provider_subject: str | None = None,
        attributes: Mapping[str, Any] | None = None, must_change_password: bool = False,
    ) -> UserRecord:
        async with self.db.session() as s:
            u = await AuthService(s).create_user(
                username, password=password, email=email, full_name=full_name, is_superuser=is_superuser,
                is_active=is_active, roles=roles, provider=provider, provider_subject=provider_subject,
                attributes=attributes, must_change_password=must_change_password,
            )
            return self._record(u)

    async def set_password(self, username: str, password: str, *, must_change: bool = False) -> UserRecord:
        async with self.db.session() as s:
            svc = AuthService(s)
            u = await svc.get_user_by_username(username)
            if u is None:
                raise AuthError(f"unknown user {username!r}")
            await svc.set_password(u, password, must_change=must_change)
            return self._record(u)

    async def set_must_change(self, username: str, value: bool) -> UserRecord:
        async with self.db.session() as s:
            svc = AuthService(s)
            u = await svc.get_user_by_username(username)
            if u is None:
                raise AuthError(f"unknown user {username!r}")
            await svc.set_must_change(u, value)
            return self._record(u)

    async def set_active(self, username: str, active: bool) -> UserRecord:
        async with self.db.session() as s:
            svc = AuthService(s)
            u = await svc.get_user_by_username(username)
            if u is None:
                raise AuthError(f"unknown user {username!r}")
            await svc.set_active(u, active)
            return self._record(u)

    async def set_superuser(self, username: str, value: bool) -> UserRecord:
        async with self.db.session() as s:
            svc = AuthService(s)
            u = await svc.get_user_by_username(username)
            if u is None:
                raise AuthError(f"unknown user {username!r}")
            await svc.set_superuser(u, value)
            return self._record(u)

    async def update_profile(self, username: str, *, full_name: str | None, email: str | None) -> UserRecord:
        async with self.db.session() as s:
            svc = AuthService(s)
            u = await svc.get_user_by_username(username)
            if u is None:
                raise AuthError(f"unknown user {username!r}")
            await svc.update_profile(u, full_name=full_name, email=email)
            return self._record(u)

    async def set_attributes(self, username: str, attributes: Mapping[str, Any], *, replace: bool = False) -> UserRecord:
        async with self.db.session() as s:
            svc = AuthService(s)
            u = await svc.get_user_by_username(username)
            if u is None:
                raise AuthError(f"unknown user {username!r}")
            await svc.set_attributes(u, attributes, replace=replace)
            return self._record(u)

    async def delete_user(self, username: str) -> UserRecord:
        async with self.db.session() as s:
            svc = AuthService(s)
            u = await svc.get_user_by_username(username)
            if u is None:
                raise AuthError(f"unknown user {username!r}")
            rec = self._record(u)
            await svc.delete_user(u)
            return rec

    async def assign_roles(self, username: str, roles: list[str], *, replace: bool = False) -> UserRecord:
        async with self.db.session() as s:
            svc = AuthService(s)
            u = await svc.get_user_by_username(username)
            if u is None:
                raise AuthError(f"unknown user {username!r}")
            await svc.assign_roles(u, roles, replace=replace)
            return self._record(u)

    async def get_or_create_role(
        self, name: str, *, permissions: list[str] | None = None, description: str | None = None,
        scope: list[ScopeRule] | None = None, delivered: list[str] | None | object = KEEP,
    ) -> tuple[str, list[str], str | None, list[dict]]:
        async with self.db.session() as s:
            svc = AuthService(s)
            r = await svc.get_or_create_role(name, permissions=permissions, description=description, scope=scope)
            if delivered is not KEEP:
                r.delivered = list(delivered) if isinstance(delivered, list) else None
                await s.flush()
            return (r.name, list(r.permissions or []), r.description, list(r.scope or []))

    async def delivered_of(self) -> dict[str, list[str] | None]:
        """Per role, the delivery's permissions when it was last saved (None: the operator's own)."""
        from sqlalchemy import select

        from liberty.auth.models import Role
        async with self.db.session() as s:
            rows = (await s.execute(select(Role))).scalars().all()
            return {r.name: (list(r.delivered) if r.delivered is not None else None) for r in rows}

    async def delete_role(self, name: str) -> None:
        """Remove the role *name*. Refused while someone holds it (``RoleHeld`` naming them)."""
        async with self.db.session() as s:
            svc = AuthService(s)
            role = await svc.get_role(name)
            if role is None:
                raise AuthError(f"unknown role {name!r}")
            await s.refresh(role, ["users"])
            holders = sorted(u.username for u in role.users)
            if holders:
                raise RoleHeld(name, holders)
            await s.delete(role)
            await s.flush()


# --------------------------------------------------------------------------- #
# what both backends share: an account duplicated, the last superuser kept
# --------------------------------------------------------------------------- #


async def duplicate_user(
    backend: AuthBackend, source: str, username: str, *, password: str | None = None, email: str | None = None,
    full_name: str | None = None, must_change_password: bool = False,
) -> UserRecord:
    """A new account *username* holding what makes the security of *source*: its roles, its data-scope
    attributes (the accounts on the applications' servers among them) and its superuser flag — the developer's
    access is a role's permission, it comes with the roles. Not copied: the password (*password*, or none: the
    account then has no local password, as one added without), the identity at a provider (an SSO subject),
    the tokens (none is stored), what other stores keep under the name (saved views, notifications). The new
    account is enabled, whatever the state of *source*. A role *source* names that no longer exists is left out.
    Raises :class:`AuthError` (unknown *source*, *username* taken)."""
    src = await backend.get_by_username(source)
    if src is None:
        raise AuthError(f"unknown user {source!r}")
    known = {name for name, *_ in await backend.list_roles()}
    return await backend.create_user(
        username, password=password or None, email=email, full_name=full_name, is_superuser=src.is_superuser,
        is_active=True, roles=[r for r in src.roles if r in known], attributes=dict(src.attributes or {}) or None,
        must_change_password=must_change_password,
    )


async def is_last_superuser(backend: AuthBackend, username: str) -> bool:
    """Whether *username* is the only enabled superuser — disabling, demoting or removing it would leave
    nobody to administer the installation."""
    users = await backend.list_users()
    target = next((u for u in users if u.username == username), None)
    if target is None or not (target.is_superuser and target.is_active):
        return False
    return not any(u.is_superuser and u.is_active for u in users if u.username != username)


def build_auth_backend(settings, pools) -> AuthBackend:  # settings: liberty.config.Settings
    """Build the configured auth backend. ``[auth] backend == "db"`` → :class:`DbAuthBackend` over
    ``[auth] pool``; else (the default) :class:`TomlAuthBackend` over ``[auth] toml_path``."""
    if settings.auth.backend == "db":
        return DbAuthBackend(AuthDatabase(pools, settings.auth.pool))
    return TomlAuthBackend(settings.auth.toml_path)
