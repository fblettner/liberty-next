"""The applications of an installation: which configuration belongs to one, which the vendor ships as
optional, and which the installation added or removed.

An application (``nomasx1``, ``nomademo``, …) is no object of its own: it is the configuration that
carries its name — its menu, its screens, its Data Explorer models, its assistant block, its
dictionary scope, its connectors and their pools, its predefined roles, its interfaces, its jobs.
:func:`application_parts` says which entities those are in a set of configuration files (pure: the
files as dicts in, the entity keys of :mod:`liberty.config_merge` out); what another application
shares is never taken, and what another application uses is the reason it cannot be removed.

Two small files record the rest — one the vendor's, one the installation's, so an upgrade never
overwrites the installation's choice. The vendor's part may also be said by each application in its own folder,
``plugins/<app>/manifest.toml`` (:mod:`liberty.app_manifest`): a field its manifest sets wins over its entry here.

``applications.toml`` (shipped in the applications' bundle; vendor-owned, refreshed at each install)::

    [applications.nomademo]
    optional = true                 # not installed unless the installation adds it
    label = "Demo — sales analysis"
    l = { fr = "Démo — analyse des ventes" }

``applications.local.toml`` (written by the add / remove jobs in the live configuration folder; never
shipped, never merged)::

    [applications.nomademo]
    state = "removed"               # added | removed
    by = "admin"
    at = "2026-12-02T10:15:00+00:00"

An upgrade (:func:`liberty.config_merge.merge_config_dir`) leaves out the applications
:func:`skipped_applications` names: removed here, or optional and neither added nor already installed.
"""

from __future__ import annotations

import re

import tomllib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Collection, Iterable, Iterator, Mapping

import tomli_w

from liberty.app_manifest import plugins_dir_of, with_manifests
from liberty.config_merge import BUNDLED_DIR, EntityKey, flatten

VENDOR_FILE = "applications.toml"
CHOICE_FILE = "applications.local.toml"
STATES = ("added", "removed")

#: Names that are the framework's own, never an application one may add or remove.
FRAMEWORK_APPS = frozenset({"liberty", "nomaflow", "default", "shared", "*", "_"})

#: The files an application has entities in (``actions.toml``: a shared action names no application).
PART_FILES = (
    "connectors.toml", "dictionary.toml", "screens.toml", "menus.toml", "charts.toml", "dashboards.toml",
    "explorer.toml", "ai.toml", "roles.toml", "interfaces.toml", "notifications.toml",
)


# ── which entities belong to an application ─────────────────────────────────────────────────
@dataclass
class AppParts:
    """What :func:`application_parts` found for one application."""

    app: str
    entities: dict[str, list[EntityKey]] = field(default_factory=dict)   # file → its entity keys
    jobs: list[str] = field(default_factory=list)                        # job ids (jobs.toml)
    pools: list[str] = field(default_factory=list)                       # the pools taken with it
    shared: list[str] = field(default_factory=list)       # name it, but serve another application too: left in place
    dependents: list[str] = field(default_factory=list)   # another application's entities that use one of its parts

    def keys(self, filename: str) -> set[EntityKey]:
        return set(self.entities.get(filename) or ())

    @property
    def count(self) -> int:
        return sum(len(v) for v in self.entities.values()) + len(self.jobs)

    def to_dict(self) -> dict[str, Any]:
        return {"app": self.app, "entities": {f: [f"{k}: {n}" for k, n in keys] for f, keys in self.entities.items()},
                "jobs": list(self.jobs), "pools": list(self.pools), "shared": list(self.shared),
                "dependents": list(self.dependents)}


def present_applications(docs: Mapping[str, Mapping[str, Any] | None]) -> set[str]:
    """The applications a set of configuration files holds: a menu, screens, a Data Explorer model, an
    assistant block, a dashboard scope or a predefined role of their own (the framework's names left out)."""
    out: set[str] = set()
    for filename, root in (("menus.toml", "menus"), ("screens.toml", "screens"), ("explorer.toml", "explorer"),
                           ("ai.toml", "ai"), ("dashboards.toml", "dashboards"), ("charts.toml", "charts")):
        section = (docs.get(filename) or {}).get(root)
        if isinstance(section, dict):
            out |= {str(k) for k, v in section.items() if isinstance(v, dict) and v}
    for role in ((docs.get("roles.toml") or {}).get("roles") or {}).values():
        if isinstance(role, dict) and role.get("app"):
            out.add(str(role["app"]))
    # an application with no menu of its own (a base others require: JD Edwards' common connections) is there when a
    # connector or a pool it delivers is (``package``)
    conns = docs.get("connectors.toml") or {}
    for section in ("connectors", "pools"):
        for v in (conns.get(section) or {}).values():
            if isinstance(v, dict) and v.get("package"):
                out.add(str(v["package"]))
    return out - FRAMEWORK_APPS


def _jobs(doc: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    return [j for j in (doc or {}).get("jobs") or [] if isinstance(j, dict) and j.get("id")]


def job_applications(job: Mapping[str, Any]) -> list[str]:
    return [str(a) for a in job.get("applications") or []]


def jobs_of(doc: Mapping[str, Any] | None, app: str) -> list[str]:
    """The ids of the jobs that belong to *app* alone (``applications = ["<app>"]``), in the file's order."""
    return [str(j["id"]) for j in _jobs(doc) if job_applications(j) == [app]]


def connector_pools(cfg: Mapping[str, Any]) -> set[str]:
    """The pools a connector runs on: a SQL connector's ``pool`` + ``pools``, an API connector's ``server`` and
    the servers of its ``targets`` (its ``pool`` is the environment a SQL connector owns, not its own)."""
    out: set[str] = set()
    if cfg.get("type") == "api":
        if cfg.get("server"):
            out.add(str(cfg["server"]))
        for t in (cfg.get("targets") or {}).values():
            if isinstance(t, dict) and t.get("server"):
                out.add(str(t["server"]))
        return out
    if cfg.get("pool"):
        out.add(str(cfg["pool"]))
    out |= {str(p) for p in cfg.get("pools") or [] if p}
    return out


#: Keys whose text is prose (a description naming a path), a sample value or a licence gate, never a reference.
_NOT_REFERENCES = frozenset({"applications", "licensed_with", "description", "label", "l", "help", "title", "comment", "description_l",
                             "example", "examples", "placeholder", "hint"})

#: Keys whose value IS a name of something (a connector, an application, a pool): there, a value equal to the
#: application's name is a reference. Anywhere else, a word equal to it is just a word (``example = "test"``).
_NAME_KEYS = frozenset({"app", "application", "targets", "server", "pool", "pools", "connectors", "scope", "dictionary_scope"})


def _strings(node: Any, skip_keys: frozenset[str] = _NOT_REFERENCES) -> Iterator[str]:
    """Every text value of *node* that may reference something (keys, prose and licence gates left aside)."""
    for _key, value in _keyed_strings(node, None, skip_keys):
        yield value


def _keyed_strings(node: Any, key: str | None, skip_keys: frozenset[str] = _NOT_REFERENCES) -> Iterator[tuple[str | None, str]]:
    """``(key, text)`` of every text value of *node*: the key it sits under (a list's items take their list's key)."""
    if isinstance(node, str):
        yield key, node
    elif isinstance(node, dict):
        for k, v in node.items():
            if k not in skip_keys:
                yield from _keyed_strings(v, str(k), skip_keys)
    elif isinstance(node, (list, tuple)):
        for v in node:
            yield from _keyed_strings(v, key, skip_keys)


def _route_of(name: str) -> re.Pattern[str]:
    """Liberty's own routes that carry an application or a connector (frontend/src/App.tsx, /api/…): its pages, its screens,
    its Explorer models, its cutover plans, its queries and endpoints."""
    n = re.escape(name)
    return re.compile(rf"(?:^|/)(?:app|explorer|cutover|sql|http|pages|plugins|screen|screens)/{n}(?:[/?#]|$)")


def names_application(node: Any, app: str, names: Collection[str]) -> str | None:
    """The first text of *node* that names *app* or one of *names* (its connectors): the name itself under a key that
    holds names (``connector``, ``lookup_connector``, ``app``, ``targets``…), a ``<name>.module:function`` /
    ``<name>:function`` reference, a permission ``…:<name>:…``, or one of Liberty's routes ``/app/<name>/…`` (see
    :func:`_route_of`). A word equal to the name elsewhere (an example value, a path of another server) is not one."""
    wanted = {app, *names}
    routes = {n: _route_of(n) for n in wanted}
    for key, s in _keyed_strings(node, None):
        named = key is not None and (key in _NAME_KEYS or key.endswith("connector"))
        if s in wanted and named:
            return s
        for n in wanted:
            if (re.match(rf"^{re.escape(n)}(?:\.[\w.]+)?:\w", s) or f":{n}:" in s or (s.endswith(f":{n}") and ":" in s[: -len(n) - 1] + ":")
                    or routes[n].search(s)):
                return s
    return None


def application_parts(
    docs: Mapping[str, Mapping[str, Any] | None], app: str, *,
    jobs: Mapping[str, Any] | None = None, keep_pools: Iterable[str] = (),
) -> AppParts:
    """Every entity of *app* in *docs* (``{filename: parsed TOML}``; a missing file = None) and in the jobs file
    *jobs*. Pure. The rule, per file:

    - ``connectors.toml`` — a connector named *app*, or whose ``applications`` is ``[app]`` alone (unless its
      name is another application's own); a pool only when every connector running on it goes too, nothing
      left names it, and it is neither ``default`` nor one of *keep_pools* (the framework's own pools);
    - ``dictionary.toml`` — the scope ``connectors.<app>`` and the scope of each connector taken;
    - ``screens`` / ``charts`` / ``dashboards`` / ``explorer`` — the scope *app*; ``menus.toml`` — the menu *app*
      and its entries; ``ai.toml`` — the block *app*;
    - ``roles.toml`` / ``interfaces.toml`` — an entry with ``app = "<app>"``; ``notifications.toml`` — a rule
      triggered by one of the application's screens, and its notice source ``sources.<app>``;
    - jobs — a job whose ``applications`` is ``[app]`` alone.

    ``package = "<app>"`` on a connector, a pool or a job says it outright, before every rule above: it is *app*'s
    (``package`` naming another application: never *app*'s) — what is shared is given an owner that way.

    What names *app* but serves another application too (a connector or a job of several applications) is not
    taken: it is listed in ``shared``. An entity of another application that uses what is taken (a screen on
    the application's connector, a menu entry opening one of its screens, a job calling its functions) is
    listed in ``dependents`` — the application cannot be removed while one exists."""
    parts = AppParts(app=app)
    others = present_applications(docs) - {app}
    flat = {f: flatten(dict(d), f) for f, d in docs.items() if d}
    taken: dict[str, set[EntityKey]] = {f: set() for f in flat}

    # connectors: by name or by ``applications``
    conn_doc = flat.get("connectors.toml") or {}
    taken_conns: set[str] = set()
    for (kind, name), cfg in conn_doc.items():
        if kind != "connector" or not isinstance(cfg, dict):
            continue
        apps = [str(a) for a in cfg.get("applications") or []]
        owner = cfg.get("package")
        if owner:
            if owner == app:
                taken_conns.add(name)
                taken["connectors.toml"].add((kind, name))
            elif app in apps or name == app:
                parts.shared.append(f"connectors.toml — connector: {name} (delivered by {owner})")
            continue
        if (name == app or apps == [app]) and name not in others:
            taken_conns.add(name)
            taken["connectors.toml"].add((kind, name))
        elif app in apps or name == app:
            parts.shared.append(f"connectors.toml — connector: {name} (applications: {', '.join(apps) or name})")

    scopes = {app, *taken_conns}
    for filename, ents in flat.items():
        for (kind, name), value in ents.items():
            _, _, scope = kind.partition("/")
            mine = False
            if filename == "dictionary.toml":
                mine = scope in scopes
            elif filename in ("screens.toml", "charts.toml", "dashboards.toml", "explorer.toml"):
                mine = scope == app
            elif filename == "menus.toml":
                mine = name == app if kind == "menu_app" else scope == app
            elif filename == "ai.toml":
                mine = name == app
            elif filename in ("roles.toml", "interfaces.toml"):
                mine = isinstance(value, dict) and value.get("app") == app
            elif filename == "notifications.toml" and kind == "notice_source":
                mine = name == app
            elif filename == "notifications.toml":
                trig = value.get("trigger") if isinstance(value, dict) else None
                mine = isinstance(trig, dict) and trig.get("kind", "screen") == "screen" and trig.get("app") == app
            if mine:
                taken[filename].add((kind, name))

    job_list = _jobs(jobs)
    for j in job_list:
        apps = job_applications(j)
        if j.get("package"):
            if j["package"] == app:
                parts.jobs.append(str(j["id"]))
            elif app in apps:
                parts.shared.append(f"jobs — job: {j['id']} (delivered by {j['package']})")
            continue
        if apps == [app]:
            parts.jobs.append(str(j["id"]))
        elif app in apps:
            parts.shared.append(f"jobs — job: {j['id']} (applications: {', '.join(apps)})")

    # what is left and still uses one of its parts
    for filename, ents in flat.items():
        for (kind, name), value in ents.items():
            if (kind, name) in taken[filename] or (filename == "connectors.toml" and kind == "pool"):
                continue
            if kind == "connector" and isinstance(value, dict):     # the pools it runs on: the pool rule below keeps them
                value = {k: v for k, v in value.items() if k not in ("pool", "pools", "server", "targets")}
            # another application's entity ABOUT this one (``applications`` lists it: NomaHub's entry that manages
            # NomaJDE's pools) is that application's own: it stays, added and removed with it — never a reason to refuse
            if isinstance(value, dict) and app in [str(a) for a in value.get("applications") or []]:
                parts.shared.append(f"{filename} — {kind}: {name} (another application's, about {app}: stays)")
                continue
            hit = names_application(value, app, taken_conns)
            # a predefined role of another application or of none (the Liberty developer: every application's menus)
            # only GIVES: its grants on this one give nothing while it is away and work again when it comes back. It
            # stays as delivered (pruned, it would no longer follow the delivery) — never a reason to refuse.
            if filename == "roles.toml":
                if hit is not None:
                    parts.shared.append(f"{filename} — {kind}: {name} (grants on {app}, inert while it is away: stays)")
                continue
            if hit is not None:
                parts.dependents.append(f"{filename} — {kind}: {name} (names {hit!r})")
    for j in job_list:
        if str(j["id"]) in parts.jobs or app in job_applications(j):
            continue
        hit = names_application(j, app, taken_conns)
        if hit is not None:
            parts.dependents.append(f"jobs — job: {j['id']} (names {hit!r})")

    # pools: those of the connectors taken (and one named after the application), when nothing left runs on them
    pools_doc = {name: v for (kind, name), v in conn_doc.items() if kind == "pool"}
    protected = {"default", *keep_pools}
    candidates = {p for c in taken_conns for p in connector_pools(conn_doc.get(("connector", c)) or {})}
    if app in pools_doc:
        candidates.add(app)
    owned = {p for p, v in pools_doc.items() if isinstance(v, dict) and v.get("package")}
    for pool in sorted(p for p in owned if pools_doc[p].get("package") == app):   # said outright: its own
        parts.pools.append(pool)
        taken["connectors.toml"].add(("pool", pool))
    for pool in sorted(candidates - owned):
        if pool not in pools_doc:
            continue
        users = sorted(name for (kind, name), cfg in conn_doc.items()
                       if kind == "connector" and name not in taken_conns and isinstance(cfg, dict) and pool in connector_pools(cfg))
        named_by = [f"{f} — {k}: {n}" for f, ents in flat.items() for (k, n), v in ents.items()
                    if (k, n) not in taken[f] and not (f == "connectors.toml" and k in ("pool", "connector"))
                    and pool in set(_strings(v))]
        named_by += [f"jobs — job: {j['id']}" for j in job_list if str(j["id"]) not in parts.jobs and pool in set(_strings(j))]
        if pool in protected or users or named_by:
            why = "the framework's own" if pool in protected else ", ".join([*(f"connector {u}" for u in users), *named_by])
            parts.shared.append(f"connectors.toml — pool: {pool} (kept: {why})")
            continue
        parts.pools.append(pool)
        taken["connectors.toml"].add(("pool", pool))

    parts.entities = {f: sorted(keys) for f, keys in taken.items() if keys}
    return parts


# ── the vendor's declaration and the installation's choice ───────────────────────────────────
def _read(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    doc = tomllib.loads(text) if text.strip() else {}
    apps = doc.get("applications")
    return {str(k): dict(v) for k, v in apps.items() if isinstance(v, dict)} if isinstance(apps, dict) else {}


def read_declaration(config_dir: Path | str) -> dict[str, dict[str, Any]]:
    """The vendor's ``[applications.<id>]`` of *config_dir* (a shipment's config folder, or a live one), each
    application's manifest (``../plugins/<app>/manifest.toml``, :mod:`liberty.app_manifest`) laid over it."""
    return with_manifests(_read(Path(config_dir) / VENDOR_FILE), plugins_dir_of(config_dir))


def shipped_declaration(config_dir: Path | str) -> dict[str, dict[str, Any]]:
    """The declaration of the last shipment (``<config>/.bundled/applications.toml``), else the live folder's own
    (a development checkout, whose config folder is the shipment itself) — the manifests laid over it either way
    (the plugins folder is the last shipment's: the installer copies it whole)."""
    config_dir = Path(config_dir)
    bundled = config_dir / BUNDLED_DIR / VENDOR_FILE
    if not bundled.is_file():
        return read_declaration(config_dir)
    return with_manifests(_read(bundled), plugins_dir_of(config_dir))


def read_choices(config_dir: Path | str) -> dict[str, dict[str, Any]]:
    """The installation's ``[applications.<id>]`` (``state`` added | removed, ``by``, ``at``)."""
    return _read(Path(config_dir) / CHOICE_FILE)


def record_choice(config_dir: Path | str, app: str, state: str, *, who: str | None = None, now: datetime | None = None,
                  extra: Mapping[str, Any] | None = None) -> Path:
    """Write *state* (added | removed) for *app* into ``<config_dir>/applications.local.toml`` — the other
    applications' lines kept. *extra*: more of the line (an imported package's ``source`` and ``version``; an empty
    value left out). Returns the file's path."""
    if state not in STATES:
        raise ValueError(f"state must be one of {STATES}, not {state!r}")
    path = Path(config_dir) / CHOICE_FILE
    choices = read_choices(config_dir)
    entry: dict[str, Any] = {"state": state, "at": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")}
    if who:
        entry["by"] = who
    entry.update({k: v for k, v in (extra or {}).items() if v not in (None, "")})
    choices[app] = entry
    head = ("# The applications this installation added or removed (Liberty Next → Jobs → liberty-app-add /\n"
            "# liberty-app-remove). An upgrade honours it: a removed application is not brought back.\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(head + tomli_w.dumps({"applications": dict(sorted(choices.items()))}), encoding="utf-8")
    return path


def skipped_applications(declaration: Mapping[str, Mapping[str, Any]], choices: Mapping[str, Mapping[str, Any]],
                         present: Collection[str]) -> set[str]:
    """The applications an install leaves out: removed by the installation, or declared ``optional`` by the
    vendor and neither added nor already installed (*present*: the applications the live configuration holds —
    an optional application installed before it became optional keeps its upgrades until it is removed)."""
    out = {a for a, c in choices.items() if c.get("state") == "removed"}
    for a, d in declaration.items():
        if d.get("optional") is True and (choices.get(a) or {}).get("state") != "added" and a not in present:
            out.add(a)
    return out


def load_docs(paths: Mapping[str, Path | None], *, strict: bool = True) -> dict[str, dict[str, Any] | None]:
    """``{filename: path}`` → ``{filename: parsed TOML or None}`` (a missing file = None; an invalid one raises,
    or is None when not *strict*)."""
    out: dict[str, dict[str, Any] | None] = {}
    for filename, p in paths.items():
        if p is None or not Path(p).is_file():
            out[filename] = None
            continue
        text = Path(p).read_text(encoding="utf-8")
        try:
            out[filename] = tomllib.loads(text) if text.strip() else {}
        except tomllib.TOMLDecodeError:
            if strict:
                raise
            out[filename] = None
    return out


def dir_docs(config_dir: Path | str, *, strict: bool = True) -> dict[str, dict[str, Any] | None]:
    """The part files of a configuration folder, parsed."""
    return load_docs({f: Path(config_dir) / f for f in PART_FILES}, strict=strict)


def label_of(app: str, declaration: Mapping[str, Mapping[str, Any]], language: str | None = None) -> str:
    d = declaration.get(app) or {}
    loc = d.get("l") if isinstance(d.get("l"), dict) else {}
    return str((language and loc.get(language)) or d.get("label") or app)
