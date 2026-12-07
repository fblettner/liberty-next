"""What an OIDC sign-in gives: the account (found, linked or created) and the roles the identity provider sends.

Pure helpers shared by both auth backends (:mod:`liberty.auth.authstore`, :mod:`liberty.auth.service`) and the
callback route (:mod:`liberty.auth.routes`):

* **Claims** — :func:`claim_value` reads a claim by name, or by a dotted path into nested claims
  (``realm_access.roles``, Keycloak); :func:`claim_list` reads a list, or a string separated by spaces or commas.
* **Which account** — never a second one for the same person: an account linked by ``sub``, else
  :func:`choose_link` picks the Liberty account of the same username (with or without a local password), else the
  one account whose e-mail is the provider's verified e-mail (:func:`verified_email`); an account linked to another
  subject, or two accounts with that e-mail, are refused. Else one is created (``[oidc] auto_create``):
  :func:`creation_refused` applies ``allowed_domains`` (an e-mail the provider marks unverified is refused).
* **Roles** — roles are DEFINED in Liberty, never created from a token. :func:`roles_from_claims` turns the
  values of ``[oidc] roles_claim`` into Liberty roles through ``role_map`` (and ``match_role_names``);
  :func:`sync_roles` applies them at each sign-in: the roles the provider gives now are added, those it gave
  before and no longer sends are taken away, the roles given in Liberty are kept. What the provider gave is
  remembered on the account (``idp_roles``: a list on the user in auth.toml, a JSON column of ``ly2_users``).
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Iterable, Mapping
from typing import TYPE_CHECKING, Any, TypeVar

if TYPE_CHECKING:
    from liberty.config import OIDCSettings

log = logging.getLogger(__name__)
T = TypeVar("T")

# What a refused sign-in is called: the callback says it (403, or ``#error=<code>`` to the SPA).
NO_ACCOUNT = "no_account"
DOMAIN_REFUSED = "domain_not_allowed"
DISABLED = "disabled"
LINKED_ELSEWHERE = "linked_elsewhere"
AMBIGUOUS = "ambiguous_account"

# a role name already warned about (logged once per process: a sign-in per person would repeat it)
_warned: set[str] = set()


class OIDCRefused(Exception):
    """An OIDC sign-in that gets no account: *code* is :data:`NO_ACCOUNT`, :data:`DOMAIN_REFUSED`,
    :data:`LINKED_ELSEWHERE` or :data:`AMBIGUOUS`."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


def claim_value(claims: Mapping[str, Any], path: str) -> Any:
    """The claim *path*: a claim of that very name first (a name may hold dots — a URI), else the dotted path
    walked through nested objects (``realm_access.roles``). ``None`` when absent."""
    path = (path or "").strip()
    if not path:
        return None
    if path in claims:
        return claims[path]
    current: Any = claims
    for part in path.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return None
        current = current[part]
    return current


def claim_text(claims: Mapping[str, Any], path: str) -> str | None:
    """The claim *path* as one text (a username, an e-mail, a name): ``None`` when absent, blank or not a
    single value."""
    value = claim_value(claims, path)
    if value is None or isinstance(value, (Mapping, list, tuple, set)):
        return None
    text = str(value).strip()
    return text or None


def claim_list(value: Any) -> list[str]:
    """A claim read as a list of names: a list as it is, a string split on spaces and commas, a number as one
    name; an object or nothing gives none. Blank names are dropped, the order kept, each name once."""
    if value is None or isinstance(value, Mapping):
        return []
    items = value if isinstance(value, (list, tuple, set)) else re.split(r"[,\s]+", str(value))
    out: list[str] = []
    for item in items:
        if item is None or isinstance(item, (Mapping, list, tuple)):
            continue
        name = str(item).strip()
        if name and name not in out:
            out.append(name)
    return out


def _warn_once(key: str, message: str, *args: Any) -> None:
    if key not in _warned:
        _warned.add(key)
        log.warning(message, *args)


def known_roles(names: Iterable[str], known: set[str], *, setting: str) -> list[str]:
    """*names* that Liberty defines; another is left out and logged once (*setting* says where it is named)."""
    out: list[str] = []
    for name in names:
        if name in known:
            out.append(name)
        else:
            _warn_once(f"{setting}:{name}", "[oidc] %s names the role %r, which Liberty does not define: ignored", setting, name)
    return out


def roles_from_claims(claims: Mapping[str, Any], oidc: OIDCSettings, known: set[str]) -> set[str] | None:
    """The Liberty roles the provider gives in *claims* (``[oidc] roles_claim`` through ``role_map``, and a value
    equal to a role's id when ``match_role_names``), only roles of *known*. ``None`` when the roles are not taken
    from the provider: no ``roles_claim``, or a claim the provider did not put in the token because it is too
    long (Entra ID's group overage: ``_claim_names``) — the roles are then left as they are."""
    path = (oidc.roles_claim or "").strip()
    if not path:
        return None
    value = claim_value(claims, path)
    overage = claims.get("_claim_names")
    if value is None and isinstance(overage, Mapping) and path.split(".")[0] in overage:
        _warn_once(f"overage:{path}", "[oidc] the provider left the claim %r out of the token (too many values): "
                   "the roles are not synchronised — send fewer groups (a group filter on the application)", path)
        return None
    role_map: Mapping[str, list[str]] = oidc.role_map or {}
    match_names = bool(oidc.match_role_names)
    out: set[str] = set()
    for item in claim_list(value):
        if item in role_map:
            out.update(known_roles(role_map[item], known, setting="role_map"))
        elif match_names and item in known:
            out.add(item)
    return out


def sync_roles(held: Iterable[str], previous: Iterable[str], given: set[str]) -> tuple[list[str], list[str]]:
    """The account's roles after a sign-in and what the provider gave: *held* = its roles now, *previous* = those
    the provider gave before (``idp_roles``), *given* = those it gives now. A role the provider gave and no longer
    sends goes; a role given now is added; any other role (given in Liberty) stays. A role the account held
    already, given in Liberty, is not counted as the provider's — it stays when the provider stops sending it.
    Returns ``(roles, idp_roles)``, both sorted."""
    held_set, previous_set = set(held), set(previous)
    kept_idp = previous_set & given
    added = given - held_set
    roles = (held_set - (previous_set - given)) | given
    return sorted(roles), sorted(kept_idp | added)


def creation_refused(claims: Mapping[str, Any], email: str | None, allowed_domains: Iterable[str]) -> str | None:
    """Why an account cannot be created for this person under ``[oidc] allowed_domains`` (``None``: it may).
    The domain is the part of the e-mail after ``@``, compared without case; an e-mail the provider marks
    ``email_verified = false`` does not count."""
    domains = {d.strip().lower().lstrip("@") for d in allowed_domains if d and d.strip()}
    if not domains:
        return None
    if not email or "@" not in str(email):
        return "the identity provider gave no e-mail address"
    if claims.get("email_verified") in (False, "false"):     # some providers send it as a string
        return "the identity provider did not verify the e-mail address"
    domain = str(email).rsplit("@", 1)[1].strip().lower()
    if domain not in domains:
        return f"the e-mail domain {domain!r} is not among the allowed domains"
    return None


def verified_email(claims: Mapping[str, Any], email: str | None) -> str | None:
    """The e-mail an existing account may be found by (lower case): ``None`` without one, or when the provider
    marks it unverified (``email_verified`` false). A provider that does not send ``email_verified`` (Entra ID)
    is taken at its word."""
    if not email or "@" not in email or claims.get("email_verified") in (False, "false"):
        return None
    return email.strip().lower()


def choose_link(
    subject: str, by_username: T | None, by_email: list[T], subject_of: Callable[[T], str | None],
) -> T | None:
    """The existing account an OIDC sign-in with no account linked by *subject* takes: the account of the same
    username (*by_username*), else the one whose e-mail is the verified e-mail (*by_email*); ``None`` when there is
    none (an account may then be created). An account already linked to another subject is refused
    (:data:`LINKED_ELSEWHERE`), and so are two accounts with that e-mail (:data:`AMBIGUOUS`) — never guessed."""
    def free(account: T, how: str) -> T:
        other = subject_of(account)
        if other and other != subject:
            raise OIDCRefused(LINKED_ELSEWHERE, f"the Liberty account with this {how} is linked to another identity")
        return account

    if by_username is not None:
        return free(by_username, "username")
    if len(by_email) > 1:
        raise OIDCRefused(AMBIGUOUS, f"{len(by_email)} Liberty accounts have this e-mail address: an administrator must pick one")
    return free(by_email[0], "e-mail address") if by_email else None
