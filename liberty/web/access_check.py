"""*Access → Check a user*: what one person can use in one application, entry by entry, and why.

For each entry of the application's menu: whether the person sees it, whether it works — everything
it needs to show its data is theirs — and at which level (read; read and change), what is missing in
words when something is, and which of their roles gives it. The answer is the server's own: the menu
the person would be shown (:mod:`liberty.web.menus`) and the permissions each entry needs
(:mod:`liberty.web.menu_access`), checked with the person's permissions as they would sign in.
"""

from __future__ import annotations

import logging
from typing import Any

from liberty.auth.implied import CHANGE, READ
from liberty.auth.principal import Principal
from liberty.web.menu_access import access_of

_log = logging.getLogger(__name__)

#: what an entry can be for the person
HIDDEN, WORKS, PARTIAL = "hidden", "works", "partial"


def _visible_ids(items: list[dict[str, Any]]) -> set[str]:
    out: set[str] = set()
    for it in items:
        out.add(it["id"])
        out |= _visible_ids(it.get("items") or [])
    return out


class Labels:
    """A permission said in words: the query's screen, the endpoint's label, the function's first line…"""

    def __init__(self, state: Any, language: str | None) -> None:
        self.state = state
        self.language = language
        self._screens: dict[tuple[str, str], str] | None = None

    def _screen_of(self, connector: str, query: str) -> str | None:
        if self._screens is None:
            self._screens = {}
            screens = getattr(getattr(self.state, "screens", None), "screens", None) or {}
            for app, per_app in screens.items():
                for sid, s in per_app.items():
                    label = getattr(s, "label", None) or sid
                    conn = getattr(s, "connector", None) or app
                    for q in (s.read_query, s.update_query, s.insert_query, s.delete_query):
                        if q:
                            self._screens.setdefault((conn, q), label)
        return self._screens.get((connector, query))

    def __call__(self, perm: str) -> str:
        kind, _, rest = perm.partition(":")
        try:
            if kind in ("sql", "api"):
                connector, _, name = rest.partition(":")
                screen = self._screen_of(connector, name)
                if kind == "api":
                    conn = self.state.connectors.get(connector)
                    ep = next((e for e in conn.config.endpoints if e.name == name), None)
                    if ep is not None and getattr(ep, "label", None):
                        return str(ep.label)
                return f"{screen} ({name})" if screen else name
            if kind == "plugin":
                from liberty.plugins.invoke import resolve_callable

                doc = (resolve_callable(rest).__doc__ or "").strip().splitlines()
                first = doc[0].strip().rstrip(".") if doc else ""
                return f"{first} ({rest.partition(':')[2]})" if first else rest.partition(":")[2]
            if kind == "job":
                registry = getattr(getattr(self.state, "jobs", None), "registry", None)
                job = registry.get(rest) if registry is not None else None
                return getattr(job, "label", None) or rest
        except Exception:  # noqa: BLE001 — a permission that cannot be named is shown as it is written
            pass
        return perm


def check(state: Any, person: Principal, role_permissions: dict[str, list[str]], app: str, *,
          visible: set[str], language: str | None = None) -> dict[str, Any]:
    """Entry by entry, what *person* can use in *app*. *role_permissions*: each of their roles' own
    permissions (to say which role gives an entry); *visible*: the entries of the menu they are shown."""
    menus = getattr(getattr(state, "menus", None), "menus", None) or {}
    app_menu = menus.get(app)
    if app_menu is None:
        return {"app": app, "entries": []}
    access = access_of(state)
    label = Labels(state, language)
    entries: list[dict[str, Any]] = []
    for it in getattr(app_menu, "items", None) or []:
        row: dict[str, Any] = {"id": it.id, "parent": it.parent, "label": it.label_for(language),
                               "type": it.type or "folder"}
        need = access.needs.get((app, it.id))
        if it.id not in visible:
            row["state"] = HIDDEN
        elif need is None:                                   # a folder, a link: shown, nothing to need
            row["state"] = WORKS
        else:
            missing_read = [p for p in need[READ] if not person.has_permission(p)]
            missing_change = [p for p in need[CHANGE] if not person.has_permission(p)]
            row["level"] = CHANGE if need[CHANGE] and not missing_change else READ
            row["state"] = PARTIAL if missing_read else WORKS
            if missing_read:
                row["cannot_read"] = [label(p) for p in missing_read]
            if missing_change:
                row["cannot_change"] = [label(p) for p in missing_change]
            if need[CHANGE] and not missing_change:
                row["can_change"] = [label(p) for p in need[CHANGE]]
        if row["state"] != HIDDEN and need is not None:
            given = []
            for role, perms in role_permissions.items():
                if "*" in perms:
                    given.append({"role": role, "level": CHANGE})
                    continue
                lvl = access.level(tuple(perms), app, it.id)
                if lvl is not None:
                    given.append({"role": role, "level": lvl})
            row["given_by"] = given
        entries.append(row)
    return {"app": app, "superuser": person.is_superuser, "entries": entries}
