"""A cutover plan's RESOURCES — the project's people — pure functions, no database.

A resource is a person of the project, kept per plan (``ly2_cutover_resource``, :mod:`liberty.cutover.store`): a name
(unique in the plan, whatever its case), an organisation, a role, an e-mail, a phone and, when the person is one, the
Liberty user it is (``username``). A task names its people as text — its ``owner`` and ``referent`` (one name each),
its ``contributors`` (names separated by ``,`` ``;`` ``/``: :func:`liberty.cutover.engine.people_of`); a resource is
matched by name, whatever its case. How a resource is TOLD when its task may start (:func:`told`): through Liberty
(the inbox, and an e-mail to the user's address) when linked to a user — or when its name is a Liberty user name —,
by an e-mail to its own address when it has one, else not at all.

Here: a resource's fields checked (:func:`clean`), the uses of a name in the tasks (:func:`uses`), a name renamed in a
task's texts (:func:`rename_in`), the names the tasks hold that are not resources yet (:func:`new_names`), the Liberty
user a name is (:func:`user_for`) and the one a resource may be (:func:`suggestion`).
"""

from __future__ import annotations

import re
from collections.abc import Collection
from typing import Any

from liberty.cutover import engine as e

# a resource's columns and their sizes (a name fits a task's owner column)
SIZES: dict[str, int] = {"name": 128, "organisation": 120, "role": 120, "email": 254, "phone": 60, "username": 128}
FIELDS: tuple[str, ...] = ("name", "organisation", "role", "email", "phone", "username", "notes")
MAX_RESOURCES = 2000
_EMAIL = re.compile(r"^[^@\s,;/]+@[^@\s,;/]+\.[^@\s,;/]+$")
_SPLIT = re.compile(r"([,;/]+)")
# where a task names its people, and the column's size (liberty.cutover.store / engine.DETAILS)
ROLES: dict[str, int] = {"owner": 128, "referent": 200, "contributors": 400}


def key(name: str | None) -> str:
    """A name as it is matched: trimmed, case folded."""
    return (name or "").strip().casefold()


def is_email(value: str | None) -> bool:
    return bool(_EMAIL.match((value or "").strip()))


def clean(values: dict[str, Any]) -> dict[str, Any]:
    """A resource's fields from what the page (or a file) sends: each a text trimmed, blank = None; ``ValueError``
    naming the first problem — no name, a text too long, an e-mail that is not one, a name holding a separator of
    contributors (``,`` ``;`` ``/``: it would be read as several people)."""
    out: dict[str, Any] = {}
    for k in FIELDS:
        v = values.get(k)
        if v is not None and not isinstance(v, str):
            v = str(v)
        v = (v or "").strip()
        size = SIZES.get(k)
        if size and len(v) > size:
            raise ValueError(f"the {k} is longer than {size} characters")
        out[k] = v or None
    if not out["name"]:
        raise ValueError("a resource needs a name")
    if _SPLIT.search(out["name"]):
        raise ValueError(f"a resource's name cannot hold , ; or / (it separates the contributors of a task): {out['name']!r}")
    if out["email"] and not is_email(out["email"]):
        raise ValueError(f"{out['email']!r} is not an e-mail address")
    return out


def uses(tasks: list[dict[str, Any]], name: str) -> dict[str, Any]:
    """Where a name is used in the tasks: how many tasks hold it as owner, as referent, among their contributors, and
    the codes of the tasks holding it (each once, in the tasks' order)."""
    k = key(name)
    out: dict[str, Any] = {"owner": 0, "referent": 0, "contributor": 0, "tasks": []}
    if not k:
        return out
    for t in tasks:
        hit = False
        if k in (key(x) for x in e.people_of(t.get("owner"))):
            out["owner"] += 1
            hit = True
        if k in (key(x) for x in e.people_of(t.get("referent"))):
            out["referent"] += 1
            hit = True
        if k in (key(x) for x in e.people_of(t.get("contributors"))):
            out["contributor"] += 1
            hit = True
        if hit:
            out["tasks"].append(t.get("code"))
    return out


def rename_in(text: str | None, old: str, new: str) -> str | None:
    """*text* (an owner, a referent, contributors) with the name *old* (whatever its case) written *new* — the other
    names, the separators and the spaces as they were. None when *text* does not hold *old*."""
    if not text or not key(old):
        return None
    parts = _SPLIT.split(text)
    changed = False
    for i, part in enumerate(parts):
        if i % 2 == 0 and key(part) == key(old):
            lead = part[: len(part) - len(part.lstrip())]
            trail = part[len(part.rstrip()):]
            parts[i] = f"{lead}{new}{trail}"
            changed = True
    return "".join(parts) if changed else None


def renamed(task: dict[str, Any], old: str, new: str) -> dict[str, str]:
    """A task's fields naming *old*, renamed *new* — ``ValueError`` when one would be longer than its column."""
    out: dict[str, str] = {}
    for field, size in ROLES.items():
        v = rename_in(task.get(field), old, new)
        if v is not None:
            if len(v) > size:
                raise ValueError(f"task {task.get('code')}: its {field} would be longer than {size} characters")
            out[field] = v
    return out


def names_in(tasks: list[dict[str, Any]]) -> list[str]:
    """Every name the tasks hold (owner, referent, contributors), each once whatever its case, as first written."""
    seen: dict[str, str] = {}
    for t in tasks:
        for field in ROLES:
            for n in e.people_of(t.get(field)):
                seen.setdefault(key(n), n)
    return list(seen.values())


def new_names(tasks: list[dict[str, Any]], resources: list[dict[str, Any]]) -> list[str]:
    """The names the tasks hold that are not resources of the plan yet (a name too long for a resource left out)."""
    known = {key(r.get("name")) for r in resources}
    return [n for n in names_in(tasks) if key(n) not in known and len(n) <= SIZES["name"] and not _SPLIT.search(n)]


def user_for(name: str | None, users: list[dict[str, Any]]) -> str | None:
    """The Liberty user a name is: its user name, else its display name, else its e-mail (each whatever the case) —
    the first user found; None when none. *users*: ``{username, name, email}``."""
    k = key(name)
    if not k:
        return None
    for field in ("username", "name", "email"):
        for u in users:
            if key(u.get(field)) == k:
                return str(u["username"])
    return None


def suggestion(resource: dict[str, Any], users: list[dict[str, Any]]) -> str | None:
    """The Liberty user an unlinked resource may be: the one with its e-mail, else the one with its name as display
    name (or user name). None when it is linked or none is found."""
    if resource.get("username"):
        return None
    mail = key(resource.get("email"))
    if mail:
        for u in users:
            if key(u.get("email")) == mail:
                return str(u["username"])
    k = key(resource.get("name"))
    for field in ("name", "username"):
        for u in users:
            if k and key(u.get(field)) == k:
                return str(u["username"])
    return None


def told(resource: dict[str, Any], usernames: Collection[str]) -> str:
    """How a resource is told when its task may start: ``liberty`` (linked to a user, or its name is a user name —
    *usernames*: the active users' names, case folded), ``email`` (its own address), ``none`` — as
    :func:`recipients` tells it."""
    if (resource.get("username") and key(resource["username"]) in usernames) or key(resource.get("name")) in usernames:
        return "liberty"
    if resource.get("email"):
        return "email"
    return "none"


def by_name(resources: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The resources by their matched name (:func:`key`)."""
    return {key(r.get("name")): r for r in resources}


def recipients(names: list[str], resources: list[dict[str, Any]], usernames: dict[str, str]) -> list[tuple[str, str, list[str]]]:
    """Who is told of a task, for its people *names* (owner then contributors): ``(name, recipient, channels)`` — a
    resource linked to a user → ``user:<username>`` (the inbox and an e-mail); a resource with an e-mail and no user (or
    whose user is no more) → ``email:<address>`` (the e-mail alone); a name that is a Liberty user name → ``user:<it>``;
    anyone else is not told. *usernames*: the active users' names, case folded → as written. Each recipient once."""
    known = by_name(resources)
    out: list[tuple[str, str, list[str]]] = []
    seen: set[str] = set()
    for n in names:
        r = known.get(key(n))
        if r and r.get("username") and key(r["username"]) in usernames:
            to, channels = f"user:{usernames[key(r['username'])]}", ["portal", "email"]
        elif r and r.get("email"):
            to, channels = f"email:{r['email']}", ["email"]
        elif key(n) in usernames:
            to, channels = f"user:{usernames[key(n)]}", ["portal", "email"]
        else:
            continue
        if key(to) in seen:
            continue
        seen.add(key(to))
        out.append((n, to, channels))
    return out
