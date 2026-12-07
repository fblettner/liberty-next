"""AuthService — user/role operations over an :class:`AsyncSession`.

Holds one session for its lifetime; the caller controls the transaction
boundary (the FastAPI dependency / the CLI both use
:meth:`AuthDatabase.session`, which commits on clean exit). Roles are eager-
loaded (``lazy="selectin"`` on the model), so the returned :class:`User`
objects stay usable after the session closes.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from liberty.auth.models import Role, User
from liberty.auth.oidc_roles import (
    DOMAIN_REFUSED, NO_ACCOUNT, OIDCRefused, choose_link, claim_text, creation_refused, sync_roles, verified_email,
)
from liberty.auth.scope import ScopeRule, apply_claim_attributes, merge_attributes, normalize_attributes
from liberty.auth.password import hash_password, needs_rehash, verify_password


class AuthError(Exception):
    """Raised for auth-operation problems (duplicate username, unknown user, …)."""


class RoleHeld(AuthError):
    """A role cannot be deleted while people hold it: they are named, so the operator moves them first."""

    def __init__(self, role: str, holders: list[str]) -> None:
        self.role = role
        self.holders = holders
        super().__init__(f"the role {role!r} is held by {', '.join(holders)}: take it from them first")


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # -- lookups ----------------------------------------------------------- #

    async def get_user(self, user_id: int) -> User | None:
        return await self.session.get(User, user_id)

    async def get_user_by_username(self, username: str) -> User | None:
        result = await self.session.execute(select(User).where(User.username == username))
        return result.scalar_one_or_none()

    async def get_user_by_subject(self, provider: str, subject: str) -> User | None:
        result = await self.session.execute(
            select(User).where(User.provider == provider, User.provider_subject == subject)
        )
        return result.scalar_one_or_none()

    async def list_users(self) -> list[User]:
        result = await self.session.execute(select(User).order_by(User.username))
        return list(result.scalars().all())

    async def count_users(self) -> int:
        return int((await self.session.execute(select(func.count()).select_from(User))).scalar_one())

    async def get_role(self, name: str) -> Role | None:
        result = await self.session.execute(select(Role).where(Role.name == name))
        return result.scalar_one_or_none()

    # -- authentication ---------------------------------------------------- #

    async def authenticate(self, username: str, password: str) -> User | None:
        """Return the user iff active, local-or-password-bearing, and the password matches."""
        user = await self.get_user_by_username(username)
        if user is None or not user.is_active or not user.password_hash:
            return None
        if not verify_password(user.password_hash, password):
            return None
        if needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
            await self.session.flush()
        return user

    # -- mutations --------------------------------------------------------- #

    async def create_user(
        self,
        username: str,
        *,
        password: str | None = None,
        email: str | None = None,
        full_name: str | None = None,
        is_superuser: bool = False,
        is_active: bool = True,
        roles: list[str] | None = None,
        provider: str = "local",
        provider_subject: str | None = None,
        attributes: Mapping[str, Any] | None = None,
        must_change_password: bool = False,
    ) -> User:
        if await self.get_user_by_username(username) is not None:
            raise AuthError(f"user {username!r} already exists")
        user = User(
            username=username,
            email=email,
            full_name=full_name,
            password_hash=hash_password(password) if password else None,
            is_superuser=is_superuser,
            is_active=is_active,
            provider=provider,
            provider_subject=provider_subject,
            attributes=normalize_attributes(attributes),
            # only a local account with a password can be asked to change it
            must_change_password=bool(must_change_password and password and provider == "local"),
        )
        # Assign the collection explicitly (even if empty) so it counts as loaded —
        # a freshly-flushed object's relationship would otherwise lazy-load on
        # access, which is forbidden under async.
        user.roles = await self._resolve_roles(roles) if roles else []
        self.session.add(user)
        await self.session.flush()
        return user

    async def set_password(self, user: User, password: str, *, must_change: bool = False) -> None:
        """Set *password*; *must_change* asks for a new one at the next sign-in (a temporary
        password an administrator gives out) — a password the user chose clears it."""
        user.password_hash = hash_password(password)
        user.must_change_password = bool(must_change)
        await self.session.flush()

    async def set_must_change(self, user: User, value: bool) -> None:
        user.must_change_password = bool(value and user.password_hash and user.provider == "local")
        await self.session.flush()

    async def set_active(self, user: User, active: bool) -> None:
        user.is_active = active
        await self.session.flush()

    async def set_superuser(self, user: User, value: bool) -> None:
        user.is_superuser = value
        await self.session.flush()

    async def delete_user(self, user: User) -> None:
        """Remove the account and its role links (the ``ly2_user_roles`` rows go with it)."""
        user.roles = []
        await self.session.flush()
        await self.session.delete(user)
        await self.session.flush()

    async def update_profile(self, user: User, *, full_name: str | None, email: str | None) -> None:
        """Self-service profile edit — display name + email. ``None`` clears the field (an empty
        string from the form is normalised to ``None`` by the caller)."""
        user.full_name = full_name
        user.email = email
        await self.session.flush()

    async def set_attributes(self, user: User, attributes: Mapping[str, Any], *, replace: bool = False) -> None:
        # a new dict every time: SQLAlchemy's JSON column only notices a reassignment
        user.attributes = merge_attributes(user.attributes, attributes, replace=replace)
        await self.session.flush()

    async def assign_roles(self, user: User, role_names: list[str], *, replace: bool = False) -> None:
        roles = await self._resolve_roles(role_names)
        if replace:
            user.roles = roles
        else:
            existing = {r.id for r in user.roles}
            user.roles = user.roles + [r for r in roles if r.id not in existing]
        await self.session.flush()

    async def get_or_create_role(
        self, name: str, *, permissions: list[str] | None = None, description: str | None = None,
        scope: list[ScopeRule] | None = None,
    ) -> Role:
        rules = [r.model_dump(exclude_none=True) for r in scope] if scope is not None else None
        role = await self.get_role(name)
        if role is None:
            role = Role(name=name, permissions=list(permissions or []), description=description, scope=rules or [])
            self.session.add(role)
            await self.session.flush()
        elif permissions is not None or description is not None or rules is not None:
            if permissions is not None:
                role.permissions = list(permissions)
            if description is not None:
                role.description = description
            if rules is not None:
                role.scope = rules
            await self.session.flush()
        return role

    # -- OIDC provisioning ------------------------------------------------- #

    async def provision_oidc_user(
        self,
        claims: dict,
        *,
        username_claim: str = "preferred_username",
        email_claim: str = "email",
        name_claim: str = "name",
        default_roles: list[str] | None = None,
        attribute_claims: Mapping[str, str] | None = None,
        create: bool = True,
        allowed_domains: Sequence[str] = (),
        idp_roles: set[str] | None = None,
    ) -> User:
        """Find the local account for an OIDC ``sub`` — or link the account of that username, else of that verified
        e-mail (:func:`liberty.auth.oidc_roles.choose_link`), or create it (*create*, within *allowed_domains*;
        :class:`OIDCRefused` otherwise) —,
        refresh its profile fields and the attributes mapped from claims, apply the roles the provider gives
        (*idp_roles*, ``None`` = left as they are: :func:`liberty.auth.oidc_roles.sync_roles`) and return it.
        A disabled account is returned as it is (the caller refuses it)."""
        subject = claims.get("sub")
        if not subject:
            raise AuthError("OIDC claims missing 'sub'")
        subject = str(subject)
        email, full_name = claim_text(claims, email_claim), claim_text(claims, name_claim)
        username = claim_text(claims, username_claim) or email or f"oidc:{subject}"

        user = await self.get_user_by_subject("oidc", subject)
        if user is None:
            # never a second account for the same person: the account of that username, else of that verified e-mail
            mail = verified_email(claims, email)
            by_email = list((await self.session.execute(
                select(User).where(func.lower(User.email) == mail))).scalars().all()) if mail else []
            user = choose_link(subject, await self.get_user_by_username(username), by_email, lambda u: u.provider_subject)
            if user is not None and user.is_active:
                # linked to the SSO: it signs in there only — its local password goes (it could no longer be changed: the
                # password routes are a local account's), with the must-change flag
                user.provider, user.provider_subject = "oidc", subject
                user.password_hash, user.must_change_password = None, False
        if user is not None and not user.is_active:
            return user
        if user is None:
            if not create:
                raise OIDCRefused(NO_ACCOUNT, f"no Liberty account for {username!r}")
            why = creation_refused(claims, email, allowed_domains)
            if why:
                raise OIDCRefused(DOMAIN_REFUSED, why)
            roles, given = sync_roles(default_roles or [], [], idp_roles or set())
            user = User(
                username=username,
                email=email,
                full_name=full_name,
                password_hash=None,
                provider="oidc",
                provider_subject=subject,
                attributes=apply_claim_attributes({}, claims, attribute_claims),
                idp_roles=given,
            )
            user.roles = await self._resolve_roles(roles) if roles else []
            self.session.add(user)
        else:
            if email is not None:
                user.email = email
            if full_name is not None:
                user.full_name = full_name
            user.attributes = apply_claim_attributes(user.attributes, claims, attribute_claims)
            if idp_roles is not None:
                roles, given = sync_roles(user.role_names, user.idp_roles or [], idp_roles)
                user.roles = await self._resolve_roles(roles)
                user.idp_roles = given
        await self.session.flush()
        return user

    # -- internals --------------------------------------------------------- #

    async def _resolve_roles(self, names: list[str]) -> list[Role]:
        roles: list[Role] = []
        for name in names:
            role = await self.get_role(name)
            if role is None:
                raise AuthError(f"unknown role {name!r}")
            roles.append(role)
        return roles
