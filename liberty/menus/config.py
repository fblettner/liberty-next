"""``config/menus.toml`` — app navigation menus (the v2 form of v1's ``ly_menus``).

One ``[menus.<app>]`` per app, where ``<app>`` is a connector name. Each is a *flat* list
of items linked by ``parent`` (the backend assembles the tree — flat is far friendlier to
hand-edit and round-trips cleanly through TOML). An item is either:

* a **folder** — no ``type``; groups children, shows iff ≥1 descendant is visible;
* a **leaf** — ``type = "query"`` (→ a SELECT screen / TableView) or ``"endpoint"`` (→ an
  API call / HttpRunner), pointing at ``connector`` (defaults to the app) ``.`` ``target``
  (the query / endpoint name). It may carry fixed ``params`` and a ``roles`` visibility filter.

Example::

    [menus.nomasx1]
    label = "Rights, licenses and SOD"

    [[menus.nomasx1.items]]
    id = "security"
    label = "Security"
    l.fr = "Sécurité"
    icon = "shield"

    [[menus.nomasx1.items]]
    id = "security.users"
    parent = "security"
    label = "Users"
    l.fr = "Utilisateurs"
    type = "query"
    target = "security_users_get"

``GET /api/menus`` resolves the labels in the request's language and prunes anything the
caller can't run (the leaf's ``sql:<connector>:<target>`` / ``api:<connector>:<target>``
permission, plus any ``roles`` filter), then drops folders left empty.
"""

from __future__ import annotations

import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# A leaf's kind; ``None`` = a folder/group node.
#  screen    → a designed screen (the preferred navigable target — the screen is where column
#              visibility / filters / the dialog live). ``target`` is the screen's read query
#              (how the runtime resolves the Screen + routes to ``/sql/<connector>/<target>``).
#  query     → a raw SELECT query / TableView with no designed screen behind it.
#  endpoint  → an API call / HttpRunner
#  dashboard → a dashboard
#  page      → a registered frontend route (a custom feature area, e.g. /nomaflow) —
#              ``target`` is the route path, ``connector`` is unused. See NOMAFLOW-UI.md §2.
# ``screen`` and ``query`` are runtime-identical (both route to ``/sql/<connector>/<target>`` and
# the TableView resolves any designed Screen by ``(connector, target)``); they differ only in what
# the editor's target dropdown offers — designed screens vs raw queries.
#  url       → an external address opened in a new tab — ``target`` is a URL template
#              (``#LOGIN_USER#`` built-ins, ``#URL.NAME#`` = ``[app] external_urls``); http(s) or a path only.
ItemType = Literal["screen", "query", "endpoint", "dashboard", "page", "job", "url"]
#: the period presets a page may open on (the shared period picker's, as a dashboard's ``period.default``)
PeriodPreset = Literal["all", "today", "yesterday", "last7", "last30", "thisMonth", "lastMonth", "thisQuarter", "thisYear", "lastYear", "last12"]


class MenuItem(BaseModel):
    """One menu node — a folder (no ``type``) or a leaf pointing at a connector target."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(description="Unique id within this app. Other items reference it via their ``parent``.")
    parent: str | None = Field(
        default=None,
        description="Pick a parent folder, or leave blank for a top-level item.",
        json_schema_extra={"x_group": "Advanced", "x_enum_ref": "MENU_PARENT_IDS"},
    )
    label: str = Field(description="Display label in the sidebar.")
    l: dict[str, str] = Field(
        default_factory=dict,
        title="Translations",
        description="Per-language label overrides.",
        json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"},
    )
    icon: str | None = Field(default=None, description="Lucide icon name (e.g. ``shield``, ``users``).")
    type: ItemType | None = Field(
        default=None,
        description="Blank = folder; ``screen`` opens a designed screen; ``query`` opens a raw query/table view; ``endpoint`` opens an HTTP runner; ``dashboard`` opens a dashboard; ``page`` navigates to a registered frontend route; ``job`` opens a nomaflow job for the user to run (file upload, live log) — permission ``job:<id>``; ``url`` opens an external address (the target: an http(s) URL template with ``#LOGIN_USER#`` built-ins) in a new tab.",
        json_schema_extra={"x_enum_ref": "MENU_ITEM_TYPE"},
    )
    applications: list[str] = Field(
        default_factory=list,
        description="Shown only when the licence offers one of these applications — an entry about what several of them share (JD Edwards environments: nomasx1 or nomajde). Empty: no such condition.",
        json_schema_extra={"x_group": "Advanced"},
    )
    connector: str | None = Field(
        default=None,
        description="Connector hosting the target. Blank uses the app's own connector.",
        json_schema_extra={"x_enum_ref": "CONNECTOR_NAMES"},
    )
    target: str | None = Field(
        default=None,
        description="The query / endpoint / dashboard this item opens. Required on leaves; ignored on folders.",
        json_schema_extra={"x_enum_ref": "MENU_TARGETS"},
    )
    params: dict[str, Any] = Field(
        default_factory=dict,
        description="Fixed parameters passed to the target when it opens.",
        # the names are offered from what the entry opens: a screen's filters, a query's parameters
        json_schema_extra={"x_group": "Advanced", "x_key_enum_ref": "MENU_TARGET_PARAMS"},
    )
    screens: list[str] = Field(
        default_factory=list,
        title="Screens the page works through",
        description=(
            "For a page: the screens of this application it reads and saves through (their ids). Whoever is given "
            "the entry is given those screens too — read, and change with the entry's change grant — and they "
            "count as reached from the menu. Leave empty for a page that works through its own functions only."
        ),
        json_schema_extra={"x_group": "Advanced"},
    )
    period: PeriodPreset | None = Field(
        default=None,
        title="Opens on",
        description=(
            "For a page with a period: the period it opens on for a user who has not picked one yet (a user's last pick "
            "is kept and wins). Blank: the app's default period (Settings → App), else the page's own."
        ),
        json_schema_extra={"x_group": "Advanced"},
    )
    roles: list[str] = Field(
        default_factory=list,
        description="Restrict to these roles. Leave empty to show whenever the user can run the target.",
        json_schema_extra={"x_group": "Advanced"},
    )

    def label_for(self, language: str | None) -> str:
        """The label in *language* if a translation exists, else the default label."""
        if language and self.l:
            return self.l.get(language) or self.label
        return self.label

    # Upgrade-safety flag — see Screen.override.
    override: bool = Field(
        default=False,
        description="Mark as customer override; upgrade-package imports skip this on overwrite.",
        json_schema_extra={"x_group": "Advanced"},
    )

    @model_validator(mode="after")
    def _check(self) -> MenuItem:
        if self.type is None:  # folder
            if self.target is not None or self.connector is not None or self.params or self.period:
                raise ValueError(f"menu item {self.id!r}: a folder (no `type`) cannot carry target/connector/params/period")
        elif not self.target:  # leaf
            raise ValueError(f"menu item {self.id!r}: a {self.type!r} item needs a `target`")
        elif self.type == "dashboard" and self.connector is not None:
            # Dashboards live in their own flat namespace (config/dashboards.toml, keyed by id);
            # they don't belong to a connector. A `connector` field here is a misconfiguration.
            raise ValueError(f"menu item {self.id!r}: a 'dashboard' item must not carry a `connector` (target = the dashboard id)")
        elif self.type == "job" and self.connector is not None:
            # A job leaf's target is a nomaflow job id (jobs.toml) — no connector either.
            raise ValueError(f"menu item {self.id!r}: a 'job' item must not carry a `connector` (target = the job id)")
        elif self.type == "url" and self.connector is not None:
            raise ValueError(f"menu item {self.id!r}: a 'url' item must not carry a `connector` (target = the address)")
        elif self.type == "url" and not (self.target or "").strip().lower().startswith(("http://", "https://", "/", "#url.")):
            raise ValueError(f"menu item {self.id!r}: a 'url' item opens an http(s) address or a path of this server")
        elif self.type == "page" and (self.target or "").startswith("/screens/") and not self.screens:
            raise ValueError(f"menu item {self.id!r}: a page of screens as tabs ({self.target}) names its screens (`screens`)")
        elif self.type == "page" and self.connector is not None:
            # A page leaf's target is a frontend route, not a connector resource — a
            # `connector` here is a misconfiguration (same shape as the dashboard rule).
            raise ValueError(f"menu item {self.id!r}: a 'page' item must not carry a `connector` (target = the route path)")
        return self


class AppMenu(BaseModel):
    """One app's menu — its display name plus a flat list of items linked by ``parent``."""

    model_config = ConfigDict(extra="forbid")

    label: str | None = None  # the app's display name (defaults to the app / connector name)
    l: dict[str, str] = Field(default_factory=dict, description="The app's display name per language.")
    order: int | None = Field(default=None, description="Where the application sits in the application switcher (lower first; none: after the ordered ones, by name).")
    group: str | None = Field(default=None, description="The switcher's heading the application sits under (JD Edwards, E-invoicing, Administration…).")
    group_l: dict[str, str] = Field(default_factory=dict, description="The heading per language.")
    items: list[MenuItem] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> AppMenu:
        by_id: dict[str, MenuItem] = {}
        for it in self.items:
            if it.id in by_id:
                raise ValueError(f"duplicate menu item id {it.id!r}")
            by_id[it.id] = it
        for it in self.items:  # every parent must exist, and following parents must terminate
            seen: set[str] = set()
            cur = it
            while cur.parent is not None:
                if cur.parent not in by_id:
                    raise ValueError(f"menu item {cur.id!r}: unknown parent {cur.parent!r}")
                if cur.parent in seen:
                    raise ValueError(f"menu item {it.id!r}: parent cycle through {cur.parent!r}")
                seen.add(cur.id)
                cur = by_id[cur.parent]
        return self


class MenusFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    menus: dict[str, AppMenu] = Field(default_factory=dict)


def parse_menus(data: dict[str, Any]) -> MenusFile:
    """Validate a raw TOML dict into a :class:`MenusFile`."""
    return MenusFile.model_validate(data)


def load_menus(path: Path | str) -> MenusFile:
    """Load and validate ``menus.toml``. A missing file yields an empty menu set."""
    path = Path(path)
    if not path.exists():
        return MenusFile()
    with path.open("rb") as fh:
        return parse_menus(tomllib.load(fh))


def build_menu_tree(
    app_menu: AppMenu,
    *,
    app: str,
    language: str | None = None,
    keep: Callable[[MenuItem, str], bool] | None = None,
) -> list[dict[str, Any]]:
    """The app's menu as a nested list of dicts (file order preserved), labels resolved in *language*.

    *keep* is consulted for each **leaf** as ``keep(item, resolved_connector)`` (where the connector
    is ``item.connector`` or *app*); a folder survives iff ≥1 descendant does. When *keep* is ``None``
    nothing is pruned. Node dicts: ``id``, ``label``, ``icon`` (if set); a folder adds ``items``;
    a leaf adds ``type``/``connector``/``target`` (and ``params`` / ``period`` when set)."""
    children: dict[str | None, list[MenuItem]] = {}
    for it in app_menu.items:
        children.setdefault(it.parent, []).append(it)

    def node(it: MenuItem) -> dict[str, Any] | None:
        d: dict[str, Any] = {"id": it.id, "label": it.label_for(language)}
        if it.icon:
            d["icon"] = it.icon
        if it.type is None:  # folder
            kids = [n for c in children.get(it.id, []) if (n := node(c)) is not None]
            if not kids:
                return None  # an empty folder collapses away
            d["items"] = kids
            return d
        # Dashboard + page leaves carry just `target` (the dashboard id / route path) — no
        # connector. The validator already rejected a stray connector on both, so we don't
        # need to handle one here.
        connectorless = it.type in ("dashboard", "page", "job", "url")
        connector = "" if connectorless else (it.connector or app)
        if keep is not None and not keep(it, connector):
            return None
        d["type"] = it.type
        if not connectorless:
            d["connector"] = connector
        d["target"] = it.target
        if it.params:
            d["params"] = it.params
        if it.period:
            d["period"] = it.period
        if it.type == "page" and (it.target or "").startswith("/screens/") and it.screens:
            d["screens"] = list(it.screens)         # a page of screens as tabs: its tabs, in order
        return d

    return [n for it in children.get(None, []) if (n := node(it)) is not None]
