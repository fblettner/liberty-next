"""The authenticated caller, as request handlers see it.

A :class:`Principal` is built from an access-token's claims — no per-request
database hit — so it reflects the user's roles/permissions *as of token issue*.
Short access-token TTLs keep that staleness bounded; the refresh flow re-reads
the user, so role changes propagate within a TTL.

Permission strings are colon-segmented (``"sql:liberty:read"``); a ``"*"`` in any
segment position is a wildcard, and ``"*"`` alone (or :attr:`is_superuser`) means
"everything".
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field


#: Permissions no role gives — not ``*``, not ``job:*``, not a menu grant: only a superuser holds them. The framework's
#: jobs that change the configuration (an application added or removed: liberty.jobs.applications).
SUPERUSER_ONLY = frozenset({"job:liberty-app-add", "job:liberty-app-remove", "job:liberty-app-import",
                            "job:liberty-app-upgrade-all"})

#: A developer: the Liberty Next workspace — building the applications (connectors, screens, menus, actions, the
#: Studio, packages…) — without its administration (App settings, pools, access, theme, the server). Held BY NAME
#: only: a role's ``*`` does not give it (building the applications is a role of its own, given on purpose) — see
#: :attr:`Principal.is_developer` and :func:`liberty.auth.dependencies.require_developer`.
DEVELOP = "liberty:develop"


def _segment_match(pattern: str, value: str) -> bool:
    """Colon-segment glob: ``*`` matches one segment; a trailing ``*`` matches
    the rest (``"sql:*"`` covers ``"sql:liberty:read"``)."""
    ps = pattern.split(":")
    vs = value.split(":")
    for i, p in enumerate(ps):
        if i >= len(vs):
            return False
        if p == "*":
            if i == len(ps) - 1:
                return True  # trailing * covers any remaining segments
            continue
        if p != vs[i]:
            return False
    return len(ps) == len(vs)


@dataclass(slots=True, frozen=True)
class Principal:
    id: str
    username: str
    email: str | None = None
    roles: tuple[str, ...] = ()
    permissions: tuple[str, ...] = ()
    is_superuser: bool = False
    provider: str = "local"
    # Row-level data scope as carried in the token (resolved groups) and the user attributes.
    scope: tuple = ()
    attributes: dict = field(default_factory=dict)
    # Signed in with a temporary password: only the password change is allowed until it's done.
    must_change_password: bool = False

    @property
    def data_scope(self):
        """The runtime :class:`liberty.auth.scope.DataScope`, or None when unrestricted."""
        from liberty.auth.scope import DataScope

        return None if self.is_superuser else DataScope.from_claims(list(self.scope))

    # -- constructors ------------------------------------------------------ #

    @classmethod
    def from_claims(cls, claims: dict) -> Principal:
        return cls(
            id=str(claims.get("sub", "")),
            username=claims.get("username") or str(claims.get("sub", "")),
            email=claims.get("email"),
            roles=tuple(claims.get("roles") or ()),
            permissions=tuple(claims.get("perms") or ()),
            is_superuser=bool(claims.get("sup")),
            provider=claims.get("provider") or "local",
            scope=tuple(claims.get("scope") or ()),
            attributes=dict(claims.get("attrs") or {}),
            must_change_password=bool(claims.get("pwc")),
        )

    @classmethod
    def from_user(cls, user) -> Principal:  # liberty.auth.models.User
        return cls(
            id=str(user.id),
            username=user.username,
            email=user.email,
            roles=tuple(user.role_names),
            permissions=tuple(user.permissions),
            is_superuser=bool(user.is_superuser),
            provider=user.provider,
        )

    # -- authorisation ----------------------------------------------------- #

    def has_role(self, role: str) -> bool:
        return self.is_superuser or role in self.roles

    @property
    def is_developer(self) -> bool:
        """A superuser, or who holds :data:`DEVELOP` by name (a deny on it wins; ``*`` does not give it)."""
        return self.is_superuser or (DEVELOP in self.permissions and not self.is_denied(DEVELOP))

    def is_denied(self, permission: str) -> bool:
        """Whether an explicit *deny* rule (a ``"!"``-prefixed pattern) matches *permission*.
        Deny wins over any allow — see :meth:`has_permission`. Separate from ``not
        has_permission`` so callers (menu / dashboard pruning) can tell "explicitly denied" apart
        from "merely not granted" (the latter still allows the query-derived visibility overlay)."""
        return any(_segment_match(p[1:], permission) for p in self.permissions if p.startswith("!"))

    def has_permission(self, permission: str) -> bool:
        """RBAC check with allow/deny semantics. Superuser bypasses everything. Otherwise an
        explicit deny (``"!sql:nomasx1:*"``) wins — and :data:`SUPERUSER_ONLY` is never granted; else any allow pattern (``"*"`` = everything,
        or a colon-segment glob) grants it; else what a menu grant implies (``menu:<app>:<id>``,
        ``edit:<app>:<id>``); else default-deny. The allow-only model is the special
        case where there are no ``"!"`` rules — so existing roles behave exactly as before."""
        if self.is_superuser:
            return True
        if permission in SUPERUSER_ONLY:
            return False
        if self.is_denied(permission):
            return False
        if any(_segment_match(p, permission) for p in self.permissions if not p.startswith("!")):
            return True
        # Not held by name: given by a menu grant? A role allows a folder or an entry (read, or read
        # and change) and the server works out what the screens under it need — liberty.auth.implied.
        from liberty.auth import implied

        return implied.grants(self.permissions, permission)

    def may_use_connector(self, name: str) -> bool:
        """Whether the caller may use the connector *name* at all: a superuser, or a grant on one of its queries or
        endpoints — held by name (``sql:<name>:…``, ``api:<name>:…``, a glob covering them) or given by a menu
        grant — that a deny on the whole connector does not take back. What a plugin function pointed at another
        connector than its own asks (:func:`liberty.plugins.invoke.connector_arguments`)."""
        if self.is_superuser:
            return True
        from liberty.auth import implied

        held = [p for p in self.permissions if not p.startswith("!")] + implied.implied(self.permissions)
        for kind in ("sql", "api"):
            if self.is_denied(f"{kind}:{name}:*"):
                continue
            for p in held:
                segs = p.split(":")
                if segs == ["*"]:
                    return True
                if len(segs) >= 2 and segs[0] in (kind, "*") and segs[1] in (name, "*"):
                    return True
        return False

    def require_permission(self, permission: str) -> None:
        if not self.has_permission(permission):
            raise PermissionError(permission)

    # -- serialisation ----------------------------------------------------- #

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "roles": list(self.roles),
            "permissions": list(self.permissions),
            "is_superuser": self.is_superuser,
            "provider": self.provider,
            "attributes": dict(self.attributes),
            "scope": [list(g) for g in self.scope] or None,
            "must_change_password": self.must_change_password,
        }


# The caller of the request being served, for code that has no principal plumbing (the AI
# assistant's tools): set by the auth dependency next to ``current_scope`` / ``current_username``.
# None outside a request — a job, a CLI — where nothing is restricted, like the data scope.
current_principal: ContextVar[Principal | None] = ContextVar("liberty_principal", default=None)
