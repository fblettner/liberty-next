"""Find-usages — the reference graph across loaded configs.

Powers ``POST /admin/find-usages``. Given ``{kind, name, scope?}``, walks the live
registries already in ``app.state`` (connectors, screens, menus, dashboards, charts,
jobs, dictionary) and returns a structured list of every place that references the
named entity. Used by every Settings editor to surface "where is this used?" before
a rename / delete — and to spot orphans quickly.

The walker NEVER reads from disk. It operates on the already-validated, in-memory
config objects — so usage results reflect the same state the runtime serves, not
whatever's on disk after a half-saved edit. Run /admin/reload first if disk + memory
have drifted.

A ``Usage`` carries enough context for the chat UI / editors to:
  - display a human-readable line (``label``),
  - route to the editor that owns the referencing config (``deep_link``),
  - and grouping (``type`` — column / prompt / lookup / etc.).

Kinds supported:
  dictionary_entry  — scope = "shared" or "<connector>"
  lookup            — scope = "shared" or "<connector>"
  sequence          — scope = "shared" or "<connector>"
  enum              — scope = "shared" or "<connector>"
  query             — scope = "<connector>"   (the connector that owns the query)
  api_endpoint      — scope = "<connector>"   (the API connector that owns the endpoint)
  connector         — scope unused
  screen            — scope = "<app>"
  menu_item         — scope = "<app>"
  pool              — scope unused
  chart             — scope = "<connector>"
  dashboard         — scope unused (dashboards are top-level)
"""

from __future__ import annotations

import re
from contextvars import ContextVar
from dataclasses import dataclass, field
from collections.abc import Iterable, Iterator
from typing import Any, Literal


UsageType = Literal[
    # dictionary_entry — references to DD ids
    "screen_column_dd",         # ColumnHint.dd in a screen
    "connector_column_dd",      # ColumnHint.dd in a connector's QueryDef.columns
    "prompt_field_dd",          # PromptField.dd inside an action's prompt_fields
    "sequence_dd_id",           # SequenceDef.dd_id
    "lookup_return_param",      # LookupDef.return_params[]
    # lookup / sequence / enum references
    "entry_rules_values",       # DictionaryEntry.rules_values pointing at this lookup / sequence / enum
    "screen_column_rules_values",  # ColumnHint.rules_values (screen-level rule override) → lookup / enum / sequence
    "screen_column_rules_when",    # ColumnHint.rules_when[].rules_values (conditional rule) → lookup / enum / sequence
    # query references
    "screen_read_query",        # Screen.read_query
    "screen_update_query",      # Screen.update_query
    "screen_insert_query",      # Screen.insert_query
    "screen_delete_query",      # Screen.delete_query
    "column_group_update_query",# ColumnGroup.update_query (1:1 related-table write-back)
    "column_group_insert_query",# ColumnGroup.insert_query
    "column_group_delete_query",# ColumnGroup.delete_query
    "action_run_query",         # RunQueryAction.query
    "action_navigate_to",       # NavigateAction.to
    "lookup_query",             # LookupDef.query
    "sequence_query",           # SequenceDef.query
    "sequence_previous_query",  # SequenceDef.previous_query
    "export_sheet_query",       # SheetSpec.query
    "chart_query",              # ChartConfig.query
    "dashboard_widget_query",   # Widget.query (chart / kpi / table / select widgets)
    "nomaflow_step_query",      # nomaflow SQL step's query field
    "nomaflow_param_choices",   # a job parameter's ``choices_from = "query:<connector>/<query>:…"``
    "explorer_entity_query",    # ExplorerEntity.query (an Explorer model's entity)
    "notification_action_query",# a notification rule's action: a connector query
    "ai_playbook_query",        # an assistant playbook (ai.toml) that names the query in its text
    "dictionary_scan_query",    # read by its NAME by the dictionary's "Scan a table" (web/dictgen.py)
    "menu_target_query",        # MenuItem.target (a query leaf) pointing at this query
    # connector references
    "screen_connector",         # Screen.connector
    "nested_tab_connector",     # NestedFormTab / NestedTableTab .connector
    "action_connector",         # RunQueryAction.connector / CallApiAction.connector / NavigateAction.connector
    "lookup_connector",         # LookupDef.connector
    "sequence_connector",       # SequenceDef.connector
    "menu_connector",           # MenuItem.connector
    "chart_connector",          # ChartConfig.connector (scope keys are connectors but the field is the same)
    "dashboard_widget_connector", # Widget.connector
    "dashboard_connector",      # Dashboard.connector
    "export_sheet_connector",   # SheetSpec.connector
    "nomaflow_step_connector",  # SQL step's connector
    "explorer_entity_connector",   # ExplorerEntity.connector, else the model's application
    "notification_action_connector",  # a notification rule's action connector
    "ai_playbook_connector",    # an assistant playbook that names the connector, or one of its queries / endpoints
    # screen references
    "menu_target_screen",       # MenuItem.target where MenuItem.type matches a screen target
    "nested_table_screen",      # NestedTableTab.screen
    "action_navigate_screen",   # (currently navigation is via query, not screen — kept for future)
    # api_endpoint references
    "action_api_call",          # CallApiAction.endpoint
    "screen_read_endpoint",     # Screen.read_query naming a rows endpoint of an API connector
    "screen_save_endpoint",     # Screen.update / insert / delete query naming an endpoint (its own or save_connector's)
    "lookup_endpoint",          # LookupDef.query naming a rows endpoint (its connector is an API one)
    "notification_action_endpoint",  # a notification rule's action: an endpoint
    "ai_playbook_endpoint",     # an assistant playbook that names the endpoint in its text
    # pool references
    "connector_pool",           # Connector.pool
    # menu_item references
    "connector_home",           # Connector.home → menu item id
    # chart references
    "screen_chart_id",          # Screen.chart_id
    "dashboard_widget_chart",   # ChartWidget referencing a saved chart by id
]


@dataclass(slots=True)
class Usage:
    """One reference to the queried entity. The ``label`` line is what the UI shows;
    ``deep_link`` carries enough info for the frontend to route to the right editor
    with the right selection."""

    type: str
    label: str
    # Where to navigate when the operator clicks. Shape matches the cross-link query
    # params the frontend already uses (e.g. /settings?tab=screens&app=...&screen=...).
    deep_link: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"type": self.type, "label": self.label, "deep_link": self.deep_link}


# ── walkers ──────────────────────────────────────────────────────────────────────────────

def _iter_actions(action_list: Any) -> Any:
    """Walk an action list recursively — chains, IF/LOOP branches, on_success / on_error."""
    if not action_list:
        return
    for action in action_list:
        yield action
        # Chain actions have a `steps` field; IF actions have `if_true` + `if_false`; LOOP has `body`.
        for child_attr in ("steps", "if_true", "if_false", "body", "on_success", "on_error"):
            child = getattr(action, child_attr, None)
            if child:
                yield from _iter_actions(child)


def _iter_screen_actions(screen: Any) -> Any:
    """Every action attached to a screen — top-level + per-tab + dialog hooks. Yields
    (where_label, action) so the resulting usage label can describe the location."""
    for action in _iter_actions(getattr(screen, "actions", None) or []):
        yield ("screen.actions", action)
    for hook in ("on_insert", "on_update", "on_delete", "on_duplicate", "row_menu"):
        for action in _iter_actions(getattr(screen, hook, None) or []):
            yield (f"screen.{hook}", action)
    dialog = getattr(screen, "dialog", None)
    if dialog is not None:
        for hook in ("on_load", "on_save", "on_cancel"):
            for action in _iter_actions(getattr(dialog, hook, None) or []):
                yield (f"dialog.{hook}", action)
        for tab in getattr(dialog, "tabs", None) or []:
            for action in _iter_actions(getattr(tab, "actions", None) or []):
                tab_id = getattr(tab, "id", "?")
                yield (f"tab[{tab_id}].actions", action)


def _iter_prompt_fields(action: Any) -> Any:
    """Yield every PromptField on an action (prompt_fields is on PromptableMixin actions)."""
    for pf in getattr(action, "prompt_fields", None) or []:
        yield pf


def _iter_shared_action_steps(state: Any) -> Any:
    """Yield ``(action_id, step)`` for every step of every SHARED action (actions.toml),
    recursively (chain / if / loop branches). Shared actions are reusable orchestration that
    screens call via ``call_action`` — their steps reference queries / endpoints / plugins just
    like a screen action, so usage + integrity scans must walk them too, not only screen hooks."""
    actions = getattr(state, "actions", None)
    if actions is None:
        return
    for aid, a in (getattr(actions, "actions", None) or {}).items():
        for step in _iter_actions(getattr(a, "steps", None) or []):
            yield (aid, step)


@dataclass(slots=True)
class _Ref:
    """A connector — and its query or endpoint when one is named — referenced from outside the screens:
    a job, an Explorer model, a notification rule, a playbook of the assistant."""

    connector: str
    query: str | None
    endpoint: str | None
    kind: str            # "nomaflow_step" | "nomaflow_param" | "explorer_entity" | "notification_action" | "ai_playbook"
    label: str
    deep_link: dict[str, Any]


def _iter_job_refs(state: Any) -> Any:
    """What the jobs name (jobs.toml + the framework's own): a step's query on its connector, an LDAP step's
    target query, a file load's ``refuse_query`` (on ``refuse_connector``, else the target's), the source / target
    connectors of a copy, a connector handed to a python step (an ``op_kwargs`` key ending in ``connector``), and a
    run parameter whose choices come from a query. Without this a query only a job runs read "0 references —
    safe to delete", and Integrity called it unused."""
    comps = getattr(state, "jobs", None)
    registry = getattr(comps, "registry", None) if comps is not None else None
    if registry is None:
        return
    try:
        jobs = list(registry.jobs())
    except Exception:  # noqa: BLE001 — a registry that cannot list: nothing to report from it
        return
    for job in jobs:
        jid = str(getattr(job, "id", "") or "")
        link = {"editor": "jobs", "job": jid}
        for step in getattr(job, "steps", None) or []:
            where = f"job {jid} · step {getattr(step, 'name', '?')}"
            conn = getattr(step, "connector", None)
            if conn:
                yield _Ref(conn, getattr(step, "query", None), None, "nomaflow_step", where, link)
            target = getattr(step, "target", None)
            for side in (getattr(step, "source", None), target):
                if side is not None and getattr(side, "connector", None):
                    yield _Ref(side.connector, None, None, "nomaflow_step", where, link)
            if getattr(step, "target_connector", None):
                yield _Ref(step.target_connector, getattr(step, "target_query", None), None, "nomaflow_step", where, link)
            refuse = getattr(step, "refuse_query", None)
            refuse_conn = getattr(step, "refuse_connector", None) or (getattr(target, "connector", None) if target is not None else None)
            if refuse and refuse_conn:
                yield _Ref(refuse_conn, refuse, None, "nomaflow_step", f"{where} · refuse_query", link)
            for key, val in (getattr(step, "op_kwargs", None) or {}).items():
                if isinstance(val, str) and val and str(key).lower().endswith("connector"):
                    yield _Ref(val, None, None, "nomaflow_step", f"{where} · {key}", link)
        for p in getattr(job, "user_params", None) or []:
            kind, _, arg = str(getattr(p, "choices_from", None) or "").partition(":")
            if kind == "query":      # "query:<connector>/<query>:<value>[:<label>]" — liberty/jobs/choices.py
                conn, _, rest = arg.partition("/")
                query = rest.partition(":")[0]
                if conn and query:
                    yield _Ref(conn, query, None, "nomaflow_param", f"job {jid} · parameter {getattr(p, 'name', '?')}", link)


def _iter_explorer_refs(state: Any) -> Any:
    """What the Explorer models name (explorer.toml): each entity's query on its connector (blank = the app)."""
    explorer = getattr(state, "explorer", None)
    for app, models in (getattr(explorer, "explorer", None) or {}).items():
        for mid, model in (models or {}).items():
            for eid, entity in (getattr(model, "entities", None) or {}).items():
                yield _Ref(getattr(entity, "connector", None) or app, getattr(entity, "query", None), None, "explorer_entity",
                           f"{app} · explorer model {mid} · entity {eid}", {"editor": "explorer", "app": app, "model": mid})


def _iter_notification_refs(state: Any) -> Any:
    """What the notification rules name (notifications.toml): the ``action`` channel's query or endpoint."""
    rules = getattr(state, "notification_rules", None)
    for rid, rule in (getattr(rules, "notifications", None) or {}).items():
        action = getattr(rule, "action", None)
        if action is not None and getattr(action, "connector", None):
            yield _Ref(action.connector, getattr(action, "query", None), getattr(action, "endpoint", None), "notification_action",
                       f"notification rule {rid}", {"editor": "notifications", "rule": rid})


_BACKTICKED = re.compile(r"`([^`\n]+)`")
_PLAYBOOK_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def playbook_names(text: str) -> list[tuple[str | None, str]]:
    """What a playbook's text names in backticks, as ``(connector or None, name)``: `` `name` ``,
    `` `connector.name` `` or `` `connector/name` ``. Anything that is not an identifier (a path, a
    sentence, a setting with spaces) is not a name."""
    out: list[tuple[str | None, str]] = []
    for token in _BACKTICKED.findall(text or ""):
        head, sep, tail = token.strip().replace("/", ".").partition(".")
        if sep and _PLAYBOOK_NAME.match(head) and _PLAYBOOK_NAME.match(tail):
            out.append((head, tail))
        elif not sep and _PLAYBOOK_NAME.match(head):
            out.append((None, head))
    return out


def _named_on(conn: Any) -> tuple[set[str], set[str]]:
    """``(queries, endpoints)`` a connector has, by name."""
    cfg = getattr(conn, "config", None)
    queries: set[str] = set()
    it = getattr(cfg, "iter_named_queries", None)
    if it is not None:
        try:
            queries = {name for name, _ in it()}
        except Exception:  # noqa: BLE001 — a malformed connector names nothing
            queries = set()
    return queries, {str(getattr(e, "name", "")) for e in getattr(cfg, "endpoints", None) or []}


def playbook_scope(app: str, text: str, known: set[str]) -> set[str]:
    """The connectors a playbook of *app* can mean when it names a query without saying whose: the
    application's own, and every connector the text names."""
    return ({app} & known) | {n for c, n in playbook_names(text) if c is None and n in known}


def _iter_playbook_refs(state: Any) -> Any:
    """What the assistant's playbooks name (ai.toml): a playbook is prose the assistant follows — "query
    `list_runs` on the `nomaflow` connector" — so a query or an endpoint it names in backticks is one the
    assistant will call. It counts as a reference when it IS a query or an endpoint of the connector written
    with it (`` `nomaflow.list_runs` ``), of the playbook's application, or of a connector the text names.
    Without this a query only a playbook uses read "0 references — safe to delete", and Integrity called it
    unused."""
    ai = getattr(state, "ai_config", None)
    connectors = getattr(state, "connectors", None)
    lister = getattr(ai, "playbooks", None)
    if lister is None or connectors is None:
        return
    try:
        known = set(connectors.names())
        playbooks = list(lister())
    except Exception:  # noqa: BLE001 — nothing to report from a file that cannot list
        return
    for app, pid, playbook in playbooks:
        text = f"{getattr(playbook, 'description', '') or ''}\n{getattr(playbook, 'body', '') or ''}"
        label, link = f"{app} · assistant playbook {pid}", {"editor": "ai", "app": app, "playbook": pid}
        scope = playbook_scope(app, text, known)
        seen: set[tuple[str, str | None, str | None]] = set()
        for conn_name in sorted(scope - {app}):                 # a connector the text names
            seen.add((conn_name, None, None))
            yield _Ref(conn_name, None, None, "ai_playbook", label, link)
        for given, name in playbook_names(text):
            for conn_name in ([given] if given else sorted(scope)):
                if conn_name not in known:
                    continue
                queries, endpoints = _named_on(connectors.get(conn_name))
                for key in ((conn_name, name, None) if name in queries else None, (conn_name, None, name) if name in endpoints else None):
                    if key is not None and key not in seen:
                        seen.add(key)
                        yield _Ref(key[0], key[1], key[2], "ai_playbook", label, link)


def _iter_outside_refs(state: Any) -> Any:
    yield from _iter_job_refs(state)
    yield from _iter_explorer_refs(state)
    yield from _iter_notification_refs(state)
    yield from _iter_playbook_refs(state)


_REF_QUERY_TYPE = {"nomaflow_step": "nomaflow_step_query", "nomaflow_param": "nomaflow_param_choices",
                   "explorer_entity": "explorer_entity_query", "notification_action": "notification_action_query",
                   "ai_playbook": "ai_playbook_query"}
_REF_CONNECTOR_TYPE = {"nomaflow_step": "nomaflow_step_connector", "nomaflow_param": "nomaflow_step_connector",
                       "explorer_entity": "explorer_entity_connector", "notification_action": "notification_action_connector",
                       "ai_playbook": "ai_playbook_connector"}


def _dictionary_scan_usage(connector: str, query: str) -> Usage | None:
    """The dictionary's "Scan a table" (``POST /admin/dictionary/scan``) reads three queries by their NAME:
    the per-table ones on whichever connector is scanned, the data-item one on the JDE dictionary's connector. A
    connector that ships a query under one of those names ships it for the scan — nothing in the config points at it."""
    try:
        from liberty.web.dictgen import ScanBody as _Req
    except Exception:  # noqa: BLE001
        return None
    fields = _Req.model_fields
    per_table = {fields[k].default for k in ("jde_dd_table_query", "jde_dd_filter_query") if k in fields}
    items = (fields["jde_dd_connector"].default, fields["jde_dd_query"].default) if "jde_dd_query" in fields else None
    if query in per_table or (connector, query) == items:
        return Usage(type="dictionary_scan_query", label="the dictionary's \"Scan a table\" (read by its name)",
                     deep_link={"editor": "dictionary"})
    return None


# ── what the applications' code names (their Python and pages) ─────────────────────────────────────────────

_CODE_SUFFIXES = (".py", ".ts", ".tsx", ".js", ".jsx")
_CODE_SKIP = {"node_modules", "__pycache__", ".git", "catalog"}
_LITERAL = re.compile(r"""["']([A-Za-z_][\w.\-]{0,127})["']""")
_code_cache: dict[str, tuple[tuple, dict[str, dict[str, str]]]] = {}
#: More applications' code to read than the installation's (``{app: its folder}``) — a package being checked
#: (liberty.app_package.check_package): its own code names its queries too.
EXTRA_CODE: ContextVar[dict[str, Any] | None] = ContextVar("liberty_extra_code", default=None)


def _code_files(app_dir: Any) -> list[Any]:
    out = []
    for path in sorted(app_dir.rglob("*")):
        if path.suffix in _CODE_SUFFIXES and path.is_file() and not (_CODE_SKIP & set(path.relative_to(app_dir).parts)):
            out.append(path)
    return out


def code_literals(root: Any = None) -> dict[str, dict[str, str]]:
    """``{application: {string literal: the first file naming it}}`` — every quoted name in each application's code
    (``plugins/<app>/``: its Python, its pages' sources and builds). Read again only when a file changed."""
    from pathlib import Path

    from liberty.plugins.invoke import plugins_root

    base = Path(root) if root is not None else plugins_root()
    extra = {str(app): Path(folder) for app, folder in (EXTRA_CODE.get() or {}).items() if Path(folder).is_dir()}
    files = ({d.name: _code_files(d) for d in sorted(base.iterdir()) if d.is_dir() and not d.name.startswith((".", "_"))}
             if base.is_dir() else {})
    files.update({app: _code_files(folder) for app, folder in extra.items()})
    stamp = tuple((str(f), f.stat().st_mtime_ns) for fs in files.values() for f in fs)
    cached = None if extra else _code_cache.get(str(base))
    if cached is not None and cached[0] == stamp:
        return cached[1]
    out: dict[str, dict[str, str]] = {}
    for app, fs in files.items():
        names: dict[str, str] = {}
        for f in fs:
            try:
                text = f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            where = str(f.relative_to(extra[app].parent)) if app in extra else str(f.relative_to(base))
            for m in _LITERAL.finditer(text):
                names.setdefault(m.group(1), where)
        out[app] = names
    if not extra:
        _code_cache[str(base)] = (stamp, out)
    return out


def code_query_usage(connector: str, query: str, literals: dict[str, dict[str, str]] | None = None) -> Usage | None:
    """The application whose code names both *connector* and *query* (``CONNECTOR = "nomaubl_db"`` …
    ``_rows(connectors, "integration_ids")``): its functions or pages read the query by its name, nothing in the
    configuration points at it. None when no application's code names both."""
    for app, names in (code_literals() if literals is None else literals).items():
        if connector in names and query in names:
            return Usage(type="code_query", label=f"{app}'s code — {names[query]} (read by its name)",
                         deep_link={"editor": "code", "app": app, "file": names[query]})
    return None


def connectors_named_outside(state: Any) -> set[str]:
    """Every connector a job, an Explorer model, a notification rule or an assistant playbook names (for
    Integrity's unused-connector check)."""
    return {r.connector for r in _iter_outside_refs(state)}


def _screen_deep_link(app: str, screen_id: str) -> dict[str, Any]:
    return {"editor": "screens", "app": app, "screen": screen_id}


def _connector_deep_link(name: str) -> dict[str, Any]:
    return {"editor": "connectors", "connector": name}


def _connector_query_deep_link(connector: str, query: str) -> dict[str, Any]:
    return {"editor": "connectors", "connector": connector, "query": query}


def _dict_deep_link(kind: str, scope: str, name: str) -> dict[str, Any]:
    return {"editor": "dictionary", "kind": kind, "scope": scope, "name": name}


def _menu_deep_link(app: str, item_id: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"editor": "menus", "app": app}
    if item_id:
        out["item"] = item_id
    return out


def _chart_deep_link(scope: str, chart_id: str) -> dict[str, Any]:
    return {"editor": "charts", "scope": scope, "chart": chart_id}


def _dashboard_deep_link(dashboard_id: str) -> dict[str, Any]:
    return {"editor": "dashboards", "dashboard": dashboard_id}


# ── dictionary entry usages ─────────────────────────────────────────────────────────────

def _find_dd_usages(state: Any, name: str, scope: str) -> list[Usage]:
    """Find every reference to dictionary entry *name* under *scope* (``"shared"`` or
    a connector). Walks: connector column hints, screen column hints + prompt fields,
    sequence dd_id, lookup return_params (within the same scope)."""
    out: list[Usage] = []
    name_u = name.upper()

    # 1) Connector column hints (`QueryDef.columns[].dd`).
    connectors = getattr(state, "connectors", None)
    if connectors is not None:
        for cname, conn in (_iter_connectors(connectors)):
            if scope != "shared" and cname != scope:
                continue
            for q in getattr(getattr(conn, "config", None), "queries", None) or []:
                for col in getattr(q, "columns", None) or []:
                    if (col.dd or col.name or "").upper() == name_u:
                        out.append(Usage(
                            type="connector_column_dd",
                            label=f"{cname} · {q.name} · column {col.name}",
                            deep_link=_connector_query_deep_link(cname, q.name),
                        ))

    # 2) Screens — ColumnHint.dd on Screen.columns + PromptField.dd inside any action's prompt_fields.
    screens = getattr(state, "screens", None)
    if screens is not None:
        for app, screen_map in (screens.screens if hasattr(screens, "screens") else {}).items():
            for sid, screen in screen_map.items():
                # Screen.columns
                for col in getattr(screen, "columns", None) or []:
                    if (col.dd or col.name or "").upper() == name_u:
                        out.append(Usage(
                            type="screen_column_dd",
                            label=f"{app}.{sid} · column {col.name}",
                            deep_link=_screen_deep_link(app, sid),
                        ))
                # Action prompt fields (top-level + per-tab + hooks)
                for where, action in _iter_screen_actions(screen):
                    for pf in _iter_prompt_fields(action):
                        if (getattr(pf, "dd", None) or getattr(pf, "name", "") or "").upper() == name_u:
                            out.append(Usage(
                                type="prompt_field_dd",
                                label=f"{app}.{sid} · {where} · prompt {pf.name}",
                                deep_link=_screen_deep_link(app, sid),
                            ))
                # Nested-form tabs carry their own ScreenField list (not ColumnHint, but they
                # reference dictionary entries via the field name) — those resolve through
                # the parent screen's columns, so they're already covered. Skip.

    # 3) Dictionary internal refs — SequenceDef.dd_id + LookupDef.return_params.
    dictionary = _get_dictionary(state)
    if dictionary is not None:
        for s, section in _iter_dict_sections(dictionary):
            if scope == "shared" and s != "shared":
                # A shared entry can still be referenced from a per-connector overlay's lookups /
                # sequences — those reference rows in the same scope they live in. Skip cross-scope.
                continue
            if scope != "shared" and s != scope:
                continue
            for seq_id, seq in (section.get("sequences") or {}).items():
                if (getattr(seq, "dd_id", None) or "").upper() == name_u:
                    out.append(Usage(
                        type="sequence_dd_id",
                        label=f"{s} · sequence {seq_id} · dd_id",
                        deep_link=_dict_deep_link("sequences", s, seq_id),
                    ))
            for lk_id, lk in (section.get("lookups") or {}).items():
                for rp in getattr(lk, "return_params", None) or []:
                    if (rp or "").upper() == name_u:
                        out.append(Usage(
                            type="lookup_return_param",
                            label=f"{s} · lookup {lk_id} · return_param",
                            deep_link=_dict_deep_link("lookups", s, lk_id),
                        ))
    return out


# ── lookup / sequence / enum usages ─────────────────────────────────────────────────────

_RULES_FOR_KIND = {
    "lookup": {"LOOKUP"},
    "sequence": {"SEQUENCE", "NN"},
    "enum": {"ENUM"},
}


def _find_rule_target_usages(state: Any, kind: str, name: str, scope: str) -> list[Usage]:
    """Find DictionaryEntry.rules_values references to this lookup / sequence / enum
    within the same scope, PLUS transitive screen / connector references those entries
    pull in (a screen with ``ColumnHint.dd = "USR_ID"`` where the USR_ID entry has
    ``rules = "LOOKUP", rules_values = "1"`` is using lookup ``1`` indirectly — the
    operator wants to see that chain when they rename / delete the lookup).

    Cross-scope DD references aren't followed — operators may carry two different
    lookups with the same id in two scopes."""
    accept = _RULES_FOR_KIND.get(kind) or set()
    out: list[Usage] = []
    dictionary = _get_dictionary(state)
    # Passes 1-2 are dictionary-driven (DD entries + their transitive references); they no-op when
    # there's no dictionary. Pass 3 (direct screen-column rule references) only needs the screens.
    if dictionary is not None:
        # Pass 1 — direct references (DD entries pointing at this lookup / sequence / enum).
        referencing_entries: list[tuple[str, str]] = []  # (scope, entry_id) — used by pass 2
        for s, section in _iter_dict_sections(dictionary):
            if scope == "shared" and s != "shared":
                continue
            if scope != "shared" and s != scope:
                continue
            for eid, entry in (section.get("entries") or {}).items():
                rules = (getattr(entry, "rules", None) or "").upper()
                if rules in accept and (getattr(entry, "rules_values", None) or "") == name:
                    referencing_entries.append((s, eid))
                    out.append(Usage(
                        type="entry_rules_values",
                        label=f"{s} · entry {eid} · rules={rules}",
                        deep_link=_dict_deep_link("entries", s, eid),
                    ))
        # Pass 2 — transitive: for each referencing entry, pull in everything that references
        # it (screens, connector column hints, prompt fields, other sequences / lookups). The
        # result label is prefixed with "via entry <id>" so the chain is legible.
        for s, eid in referencing_entries:
            for u in _find_dd_usages(state, eid, s):
                # Skip the dictionary-internal links we already surfaced in pass 1 to avoid duplicates.
                if u.type in ("sequence_dd_id", "lookup_return_param"):
                    continue
                out.append(Usage(
                    type=u.type,
                    label=f"via {eid} → {u.label}",
                    deep_link=u.deep_link,
                ))
    # Pass 3 — DIRECT screen-column references that bypass a DD entry: a column's own rule override
    # (``ColumnHint.rules`` / ``rules_values``) and each conditional ``rules_when`` entry. Neither
    # resolves through a DD entry, so passes 1-2 miss them. Runs even with no dictionary loaded.
    out.extend(_find_screen_rule_usages(state, accept, name, scope))
    return out


def _find_screen_rule_usages(state: Any, accept: set[str], name: str, scope: str) -> list[Usage]:
    """Screen columns referencing this lookup / enum / sequence DIRECTLY — via a screen-level rule
    override (``ColumnHint.rules`` + ``rules_values``) or a conditional ``rules_when`` entry. A
    column's rule scope is the screen's APP (``dict_scope = app``), so match the app to *scope*; a
    shared target may be referenced from any app."""
    out: list[Usage] = []
    screens = getattr(state, "screens", None)
    if screens is None:
        return out
    for app, screen_map in (screens.screens if hasattr(screens, "screens") else {}).items():
        if scope != "shared" and app != scope:
            continue
        for sid, screen in screen_map.items():
            for col in getattr(screen, "columns", None) or []:
                if (getattr(col, "rules", None) or "").upper() in accept and (getattr(col, "rules_values", None) or "") == name:
                    out.append(Usage(
                        type="screen_column_rules_values",
                        label=f"{app}.{sid} · column {col.name} · rules",
                        deep_link=_screen_deep_link(app, sid),
                    ))
                for rw in getattr(col, "rules_when", None) or []:
                    if (getattr(rw, "rules", None) or "").upper() in accept and (getattr(rw, "rules_values", None) or "") == name:
                        cond = getattr(rw, "field", "") or ""
                        out.append(Usage(
                            type="screen_column_rules_when",
                            label=f"{app}.{sid} · column {col.name} · rules_when ({cond})",
                            deep_link=_screen_deep_link(app, sid),
                        ))
    return out


# ── query usages ────────────────────────────────────────────────────────────────────────

# A reference whose connector is not said (a shared action's step without one): it counts for
# the query of that name on every connector.
_ANY_CONNECTOR = "*"


def _iter_query_refs(state: Any) -> Iterator[tuple[str | None, str, Usage]]:
    """Every reference to a query in the loaded configuration, in ONE walk: ``(connector, query,
    usage)``. A query reference always carries a connector hint (sometimes ``None`` meaning "the
    parent's connector") — resolved here to the entity's surrounding default; ``_ANY_CONNECTOR``
    where nothing says it. Find usages filters the walk on one query; the integrity check reads it
    once for all of them (a walk per query took over a second on a real configuration)."""
    screens = getattr(state, "screens", None)
    if screens is not None:
        for app, screen_map in (screens.screens if hasattr(screens, "screens") else {}).items():
            for sid, screen in screen_map.items():
                # The screen's own connector is either explicit (Screen.connector) or the app default
                # (= the connector named ``app``, by convention). We resolve here so a None on an
                # inner field still matches.
                screen_conn = screen.connector or app
                for attr, kind in (
                    ("read_query", "screen_read_query"),
                    ("update_query", "screen_update_query"),
                    ("insert_query", "screen_insert_query"),
                    ("delete_query", "screen_delete_query"),
                ):
                    v = getattr(screen, attr, None)
                    # the saves may live on another connector than the read (save_connector)
                    on = screen_conn if attr == "read_query" else (getattr(screen, "save_connector", None) or screen_conn)
                    if v:
                        yield on, v, Usage(type=kind, label=f"{app}.{sid} · {attr}", deep_link=_screen_deep_link(app, sid))
                # Column groups — a 1:1 related table edited inline and written back through the
                # group's own update / insert / delete queries (``ColumnGroup``). Effective connector
                # is the group's own, else the screen's. Integrity validates these (``_check_screens``);
                # usages must see them too — else a query referenced ONLY by a column group (e.g.
                # ``f00921`` from ``f0092``'s columns) shows 0 references and looks safe to delete.
                for grp in getattr(screen, "column_groups", None) or []:
                    g_conn = getattr(grp, "connector", None) or screen_conn
                    for attr, kind in (
                        ("update_query", "column_group_update_query"),
                        ("insert_query", "column_group_insert_query"),
                        ("delete_query", "column_group_delete_query"),
                    ):
                        v = getattr(grp, attr, None)
                        if v:
                            yield g_conn, v, Usage(type=kind, label=f"{app}.{sid} · group[{getattr(grp, 'id', '?')}].{attr}",
                                                   deep_link=_screen_deep_link(app, sid))
                # Actions — run_query (`query`) + navigate (`to`).
                for where, action in _iter_screen_actions(screen):
                    a_type = getattr(action, "type", None)
                    a_conn = getattr(action, "connector", None) or screen_conn
                    if a_type == "run_query" and getattr(action, "query", None):
                        yield a_conn, action.query, Usage(type="action_run_query", label=f"{app}.{sid} · {where} · run_query",
                                                          deep_link=_screen_deep_link(app, sid))
                    if a_type == "navigate" and getattr(action, "to", None):
                        yield a_conn, action.to, Usage(type="action_navigate_to", label=f"{app}.{sid} · {where} · navigate to",
                                                       deep_link=_screen_deep_link(app, sid))
                # Excel export sheets.
                export = getattr(screen, "export", None)
                if export is not None:
                    for sheet in getattr(export, "sheets", None) or []:
                        s_conn = getattr(sheet, "connector", None) or screen_conn
                        if getattr(sheet, "query", None):
                            yield s_conn, sheet.query, Usage(type="export_sheet_query", label=f"{app}.{sid} · export sheet",
                                                             deep_link=_screen_deep_link(app, sid))

    # Shared actions (actions.toml) — a run_query / navigate step inside a reusable action.
    for aid, step in _iter_shared_action_steps(state):
        s_type = getattr(step, "type", None)
        # A shared-action step pins its own connector (it isn't tied to a screen); a None connector
        # is treated as a match so an unpinned step still surfaces rather than hiding silently.
        s_conn = getattr(step, "connector", None)
        if s_conn is None:
            s_conn = _ANY_CONNECTOR
        if s_type == "run_query" and getattr(step, "query", None):
            yield s_conn, step.query, Usage(type="action_run_query", label=f"action {aid} · run_query",
                                            deep_link={"editor": "actions", "action": aid})
        if s_type == "navigate" and getattr(step, "to", None):
            yield s_conn, step.to, Usage(type="action_navigate_to", label=f"action {aid} · navigate to",
                                         deep_link={"editor": "actions", "action": aid})

    # Menus pointing at this query — a ``query`` leaf's ``target`` is a query name on the item's
    # connector (defaults to the menu app). This is how a menu opens a table view / screen, so a
    # query that nothing else references is still "in use" if a menu links to it.
    menus = getattr(state, "menus", None)
    if menus is not None:
        menu_map = menus.menus if hasattr(menus, "menus") else menus
        for menu_app, app_menu in (menu_map or {}).items():
            for item in getattr(app_menu, "items", None) or []:
                # A ``query`` leaf targets a query name directly. (A ``screen`` leaf targets a
                # screen id, not a query — those surface under the screen's usages instead.)
                if getattr(item, "type", None) != "query" or not getattr(item, "target", None):
                    continue
                yield (getattr(item, "connector", None) or menu_app), item.target, Usage(
                    type="menu_target_query", label=f"{menu_app} · {item.id} → {item.target}",
                    deep_link=_menu_deep_link(menu_app, item.id))

    # Lookups + sequences (within the connector's scope OR shared).
    dictionary = _get_dictionary(state)
    if dictionary is not None:
        for s, section in _iter_dict_sections(dictionary):
            # A lookup/sequence's `query` defaults to the section's connector when None.
            section_conn = None if s == "shared" else s
            for lk_id, lk in (section.get("lookups") or {}).items():
                if getattr(lk, "query", None):
                    yield (getattr(lk, "connector", None) or section_conn), lk.query, Usage(
                        type="lookup_query", label=f"{s} · lookup {lk_id}", deep_link=_dict_deep_link("lookups", s, lk_id))
            for seq_id, seq in (section.get("sequences") or {}).items():
                seq_conn = getattr(seq, "connector", None) or section_conn
                if getattr(seq, "query", None):
                    yield seq_conn, seq.query, Usage(type="sequence_query", label=f"{s} · sequence {seq_id}",
                                                     deep_link=_dict_deep_link("sequences", s, seq_id))
                if getattr(seq, "previous_query", None):
                    yield seq_conn, seq.previous_query, Usage(type="sequence_previous_query",
                                                              label=f"{s} · sequence {seq_id} (previous_query)",
                                                              deep_link=_dict_deep_link("sequences", s, seq_id))

    # Charts + dashboards.
    charts = getattr(state, "charts", None)
    if charts is not None and hasattr(charts, "charts"):
        for scope_name, chart_map in (charts.charts or {}).items():
            for cid, chart in chart_map.items():
                if getattr(chart, "query", None):
                    yield getattr(chart, "connector", None), chart.query, Usage(
                        type="chart_query", label=f"{scope_name} · chart {cid}", deep_link=_chart_deep_link(scope_name, cid))
    dashboards = getattr(state, "dashboards", None)
    if dashboards is not None and hasattr(dashboards, "dashboards"):
        # dashboards.dashboards is { scope: { id: Dashboard } } in the scoped form.
        for scope_name, dash_map in (dashboards.dashboards or {}).items():
            if not isinstance(dash_map, dict):
                continue
            for did, dash in dash_map.items():
                dash_conn = getattr(dash, "connector", None)
                for w in getattr(dash, "widgets", None) or []:
                    if getattr(w, "query", None):
                        yield (getattr(w, "connector", None) or dash_conn), w.query, Usage(
                            type="dashboard_widget_query",
                            label=f"{scope_name} · dashboard {did} · {getattr(w, 'type', 'widget')}",
                            deep_link=_dashboard_deep_link(did))
    # Jobs, Explorer models, notification rules, the assistant's playbooks.
    for ref in _iter_outside_refs(state):
        if ref.query:
            yield ref.connector, ref.query, Usage(type=_REF_QUERY_TYPE[ref.kind], label=ref.label, deep_link=ref.deep_link)


def _find_query_usages(state: Any, connector: str, query: str) -> list[Usage]:
    """Find every reference to ``<connector>.<query>``."""
    out = [usage for on, named, usage in _iter_query_refs(state) if named == query and on in (connector, _ANY_CONNECTOR)]
    # The dictionary scan's own queries, read by name.
    scan = _dictionary_scan_usage(connector, query)
    if scan is not None:
        out.append(scan)
    code = code_query_usage(connector, query)
    if code is not None:
        out.append(code)
    return out


def unused_queries(state: Any, queries: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    """Those of *queries* (``(connector, query)``) nothing references — what Find usages would call
    "0 references" for each, from one walk of the configuration — and of the applications' code (a query an
    application's function or page reads by its name is used: :func:`code_query_usage`)."""
    used: set[tuple[str | None, str]] = set()
    anywhere: set[str] = set()
    for on, named, _usage in _iter_query_refs(state):
        if on == _ANY_CONNECTOR:
            anywhere.add(named)
        else:
            used.add((on, named))
    literals = code_literals()
    return [(c, q) for c, q in queries
            if (c, q) not in used and q not in anywhere and _dictionary_scan_usage(c, q) is None
            and code_query_usage(c, q, literals) is None]


# ── connector usages ─────────────────────────────────────────────────────────────────────

def _find_connector_usages(state: Any, name: str) -> list[Usage]:
    out: list[Usage] = []
    # Screens
    screens = getattr(state, "screens", None)
    if screens is not None:
        for app, screen_map in (screens.screens if hasattr(screens, "screens") else {}).items():
            for sid, screen in screen_map.items():
                if (getattr(screen, "connector", None) or app) == name:
                    out.append(Usage(
                        type="screen_connector",
                        label=f"{app}.{sid}",
                        deep_link=_screen_deep_link(app, sid),
                    ))
                if getattr(screen, "save_connector", None) == name:
                    out.append(Usage(
                        type="screen_connector",
                        label=f"{app}.{sid} · save_connector",
                        deep_link=_screen_deep_link(app, sid),
                    ))
                dialog = getattr(screen, "dialog", None)
                if dialog is not None:
                    for tab in getattr(dialog, "tabs", None) or []:
                        if getattr(tab, "connector", None) == name:
                            out.append(Usage(
                                type="nested_tab_connector",
                                label=f"{app}.{sid} · tab[{tab.id}]",
                                deep_link=_screen_deep_link(app, sid),
                            ))
                for where, action in _iter_screen_actions(screen):
                    if getattr(action, "connector", None) == name:
                        out.append(Usage(
                            type="action_connector",
                            label=f"{app}.{sid} · {where} · {getattr(action, 'type', '?')}",
                            deep_link=_screen_deep_link(app, sid),
                        ))
    # Menus
    menus = getattr(state, "menus", None)
    if menus is not None:
        menu_map = menus.menus if hasattr(menus, "menus") else menus
        for app, app_menu in (menu_map or {}).items():
            for item in getattr(app_menu, "items", None) or []:
                if getattr(item, "connector", None) == name:
                    out.append(Usage(
                        type="menu_connector",
                        label=f"{app} · {item.id}",
                        deep_link=_menu_deep_link(app, item.id),
                    ))
    # Dictionary — lookups + sequences may pin connector explicitly.
    dictionary = _get_dictionary(state)
    if dictionary is not None:
        for s, section in _iter_dict_sections(dictionary):
            for lk_id, lk in (section.get("lookups") or {}).items():
                if getattr(lk, "connector", None) == name:
                    out.append(Usage(
                        type="lookup_connector",
                        label=f"{s} · lookup {lk_id}",
                        deep_link=_dict_deep_link("lookups", s, lk_id),
                    ))
            for seq_id, seq in (section.get("sequences") or {}).items():
                if getattr(seq, "connector", None) == name:
                    out.append(Usage(
                        type="sequence_connector",
                        label=f"{s} · sequence {seq_id}",
                        deep_link=_dict_deep_link("sequences", s, seq_id),
                    ))
    # Charts — keyed under their connector scope; chart.connector is set explicitly.
    charts = getattr(state, "charts", None)
    if charts is not None and hasattr(charts, "charts"):
        for scope_name, chart_map in (charts.charts or {}).items():
            for cid, chart in chart_map.items():
                if getattr(chart, "connector", None) == name:
                    out.append(Usage(
                        type="chart_connector",
                        label=f"{scope_name} · chart {cid}",
                        deep_link=_chart_deep_link(scope_name, cid),
                    ))
    # Dashboards — each widget plus the dashboard's own connector.
    dashboards = getattr(state, "dashboards", None)
    if dashboards is not None and hasattr(dashboards, "dashboards"):
        for scope_name, dash_map in (dashboards.dashboards or {}).items():
            if not isinstance(dash_map, dict):
                continue
            for did, dash in dash_map.items():
                if getattr(dash, "connector", None) == name:
                    out.append(Usage(
                        type="dashboard_connector",
                        label=f"{scope_name} · dashboard {did}",
                        deep_link=_dashboard_deep_link(did),
                    ))
                for w in getattr(dash, "widgets", None) or []:
                    if getattr(w, "connector", None) == name:
                        out.append(Usage(
                            type="dashboard_widget_connector",
                            label=f"{scope_name} · dashboard {did} · {getattr(w, 'type', 'widget')}",
                            deep_link=_dashboard_deep_link(did),
                        ))
    # Jobs, Explorer models, notification rules, the assistant's playbooks (one line per place, however many
    # of the connector's queries that place names).
    said: set[tuple[str, str]] = set()
    for ref in _iter_outside_refs(state):
        usage_type = _REF_CONNECTOR_TYPE[ref.kind]
        if ref.connector == name and (usage_type, ref.label) not in said:
            said.add((usage_type, ref.label))
            out.append(Usage(type=usage_type, label=ref.label, deep_link=ref.deep_link))
    return out


# ── api endpoint usages ──────────────────────────────────────────────────────────────────

def _find_api_endpoint_usages(state: Any, connector: str, endpoint: str) -> list[Usage]:
    out: list[Usage] = []
    screens = getattr(state, "screens", None)
    if screens is not None:
        for app, screen_map in (screens.screens if hasattr(screens, "screens") else {}).items():
            for sid, screen in screen_map.items():
                for where, action in _iter_screen_actions(screen):
                    if (getattr(action, "type", None) == "call_api"
                            and getattr(action, "connector", None) == connector
                            and getattr(action, "endpoint", None) == endpoint):
                        out.append(Usage(
                            type="action_api_call",
                            label=f"{app}.{sid} · {where} · call_api",
                            deep_link=_screen_deep_link(app, sid),
                        ))
    # Shared actions (actions.toml) — a call_api step inside a reusable action.
    for aid, step in _iter_shared_action_steps(state):
        if (getattr(step, "type", None) == "call_api"
                and getattr(step, "connector", None) == connector
                and getattr(step, "endpoint", None) == endpoint):
            out.append(Usage(
                type="action_api_call", label=f"action {aid} · call_api",
                deep_link={"editor": "actions", "action": aid},
            ))
    # A screen that READS the endpoint (its rows) or SAVES through it (its own connector's, or save_connector's).
    if screens is not None:
        for app, screen_map in (screens.screens if hasattr(screens, "screens") else {}).items():
            for sid, screen in screen_map.items():
                own = getattr(screen, "connector", None) or app
                if own == connector and getattr(screen, "read_query", None) == endpoint:
                    out.append(Usage(type="screen_read_endpoint", label=f"{app}.{sid} · read", deep_link=_screen_deep_link(app, sid)))
                saves = getattr(screen, "save_connector", None) or own
                for slot in ("update_query", "insert_query", "delete_query"):
                    if saves == connector and getattr(screen, slot, None) == endpoint:
                        out.append(Usage(type="screen_save_endpoint", label=f"{app}.{sid} · {slot.split('_')[0]}",
                                         deep_link=_screen_deep_link(app, sid)))
    # A lookup whose rows come from the endpoint.
    dictionary = _get_dictionary(state)
    if dictionary is not None:
        for s, section in _iter_dict_sections(dictionary):
            for lk_id, lk in (section.get("lookups") or {}).items():
                if (getattr(lk, "connector", None) or (None if s == "shared" else s)) == connector and getattr(lk, "query", None) == endpoint:
                    out.append(Usage(type="lookup_endpoint", label=f"{s} · lookup {lk_id}", deep_link=_dict_deep_link("lookups", s, lk_id)))
    # A notification rule's action; an assistant playbook that names the endpoint.
    for ref in _iter_notification_refs(state):
        if ref.connector == connector and ref.endpoint == endpoint:
            out.append(Usage(type="notification_action_endpoint", label=ref.label, deep_link=ref.deep_link))
    for ref in _iter_playbook_refs(state):
        if ref.connector == connector and ref.endpoint == endpoint:
            out.append(Usage(type="ai_playbook_endpoint", label=ref.label, deep_link=ref.deep_link))
    return out


# ── screen usages ────────────────────────────────────────────────────────────────────────

def _find_screen_usages(state: Any, app: str, screen_id: str) -> list[Usage]:
    out: list[Usage] = []
    # Resolve this screen's read query + effective connector. A menu opens a screen by linking to
    # its read query (e.g. ``f0004_get``), NOT the screen id — so to find the menus that open THIS
    # screen we match the menu target against the read query, on the screen's connector. We also
    # keep the direct ``target == screen_id`` match for any future screen-id menu target.
    screens = getattr(state, "screens", None)
    all_screens = (screens.screens if hasattr(screens, "screens") else {}) if screens is not None else {}
    app_screens = all_screens.get(app) if isinstance(all_screens, dict) else None
    screen_obj = app_screens.get(screen_id) if isinstance(app_screens, dict) else None
    read_query = getattr(screen_obj, "read_query", None)
    screen_conn = getattr(screen_obj, "connector", None) or app
    # Menus pointing at this screen — either directly by screen id, or (the common case) via the
    # screen's read query on the screen's connector.
    menus = getattr(state, "menus", None)
    if menus is not None:
        menu_map = menus.menus if hasattr(menus, "menus") else menus
        for menu_app, app_menu in (menu_map or {}).items():
            for item in getattr(app_menu, "items", None) or []:
                target = getattr(item, "target", None)
                item_conn = getattr(item, "connector", None) or menu_app
                direct = target == screen_id and item_conn == app
                via_query = read_query is not None and target == read_query and item_conn == screen_conn
                if direct or via_query:
                    out.append(Usage(
                        type="menu_target_screen",
                        label=f"{menu_app} · {item.id} → {target}",
                        deep_link=_menu_deep_link(menu_app, item.id),
                    ))
                # a page that works through this screen (MenuItem.screens)
                if menu_app == app and screen_id in (getattr(item, "screens", None) or []):
                    out.append(Usage(
                        type="menu_target_screen",
                        label=f"{menu_app} · {item.id} works through {screen_id}",
                        deep_link=_menu_deep_link(menu_app, item.id),
                    ))
    # NestedTableTab.screen / NestedFormTab.form_screen — a parent screen embedding this one — and
    # navigate actions that pin this screen (NavigateAction.screen) so a drill opens it specifically.
    screens = getattr(state, "screens", None)
    if screens is not None:
        for app_p, screen_map in (screens.screens if hasattr(screens, "screens") else {}).items():
            for sid_p, screen in screen_map.items():
                dialog = getattr(screen, "dialog", None)
                if dialog is not None:
                    for tab in getattr(dialog, "tabs", None) or []:
                        ttype = getattr(tab, "type", None)
                        # Nested screens are keyed by id only — resolved against the parent's app,
                        # so a match in the same app is a real reference. nested_table → ``screen``,
                        # nested_form (reference-only) → ``form_screen``.
                        ref = (getattr(tab, "screen", None) if ttype == "nested_table"
                               else getattr(tab, "form_screen", None) if ttype == "nested_form" else None)
                        if ref == screen_id and app_p == app:
                            out.append(Usage(
                                type="nested_table_screen",
                                label=f"{app_p}.{sid_p} · tab[{tab.id}]",
                                deep_link=_screen_deep_link(app_p, sid_p),
                            ))
                # NavigateAction.screen — a row-menu / toolbar drill that pins THIS screen.
                firing_conn = getattr(screen, "connector", None) or app_p
                for where, action in _iter_screen_actions(screen):
                    if getattr(action, "type", None) != "navigate" or getattr(action, "screen", None) != screen_id:
                        continue
                    nav_conn = getattr(action, "connector", None) or firing_conn
                    if nav_conn == screen_conn:
                        out.append(Usage(
                            type="action_navigate_screen",
                            label=f"{app_p}.{sid_p} · {where} · navigate",
                            deep_link=_screen_deep_link(app_p, sid_p),
                        ))
    return out


# ── menu item usages ─────────────────────────────────────────────────────────────────────

def _find_menu_item_usages(state: Any, app: str, item_id: str) -> list[Usage]:
    out: list[Usage] = []
    # Connector.home — points at a menu item id by convention (within the connector's own app).
    connectors = getattr(state, "connectors", None)
    if connectors is not None:
        for cname, conn in (_iter_connectors(connectors)):
            cfg = getattr(conn, "config", None)
            home = getattr(cfg, "home", None) if cfg is not None else None
            if home == item_id and cname == app:
                out.append(Usage(
                    type="connector_home",
                    label=f"{cname} · home",
                    deep_link=_connector_deep_link(cname),
                ))
    # Child items pointing to this id as parent.
    menus = getattr(state, "menus", None)
    if menus is not None:
        menu_map = menus.menus if hasattr(menus, "menus") else menus
        app_menu = (menu_map or {}).get(app) if isinstance(menu_map, dict) else None
        if app_menu is not None:
            for item in getattr(app_menu, "items", None) or []:
                if getattr(item, "parent", None) == item_id:
                    out.append(Usage(
                        type="menu_target_screen",  # parent-of relationship, reuses the menu deep-link
                        label=f"{app} · {item.id} (child of {item_id})",
                        deep_link=_menu_deep_link(app, item.id),
                    ))
    return out


# ── pool usages ──────────────────────────────────────────────────────────────────────────

def _find_pool_usages(state: Any, name: str) -> list[Usage]:
    out: list[Usage] = []
    connectors = getattr(state, "connectors", None)
    if connectors is None:
        return out
    for cname, conn in (_iter_connectors(connectors)):
        cfg = getattr(conn, "config", None)
        pool = getattr(cfg, "pool", None) if cfg is not None else None
        if pool == name:
            out.append(Usage(
                type="connector_pool",
                label=f"{cname} · pool",
                deep_link=_connector_deep_link(cname),
            ))
    return out


# ── chart usages ─────────────────────────────────────────────────────────────────────────

def _find_chart_usages(state: Any, connector: str, chart_id: str) -> list[Usage]:
    out: list[Usage] = []
    # Screen.chart_id pre-fills the chart view.
    screens = getattr(state, "screens", None)
    if screens is not None:
        for app, screen_map in (screens.screens if hasattr(screens, "screens") else {}).items():
            for sid, screen in screen_map.items():
                # Screen.chart_id is a bare id (no scope) — but charts are now scoped under their
                # connector, and a screen's chart_id resolves against its own connector. Match
                # both id + scope = the screen's connector.
                screen_conn = screen.connector or app
                if getattr(screen, "chart_id", None) == chart_id and screen_conn == connector:
                    out.append(Usage(
                        type="screen_chart_id",
                        label=f"{app}.{sid} · chart_id",
                        deep_link=_screen_deep_link(app, sid),
                    ))
    # Dashboard widgets that reference a chart by id (chart-ref widget).
    dashboards = getattr(state, "dashboards", None)
    if dashboards is not None and hasattr(dashboards, "dashboards"):
        for scope_name, dash_map in (dashboards.dashboards or {}).items():
            if not isinstance(dash_map, dict):
                continue
            for did, dash in dash_map.items():
                dash_conn = getattr(dash, "connector", None)
                for w in getattr(dash, "widgets", None) or []:
                    w_conn = getattr(w, "connector", None) or dash_conn
                    # chart-ref widgets use `chart_id` to point at a saved chart.
                    if getattr(w, "chart_id", None) == chart_id and w_conn == connector:
                        out.append(Usage(
                            type="dashboard_widget_chart",
                            label=f"{scope_name} · dashboard {did} · chart ref",
                            deep_link=_dashboard_deep_link(did),
                        ))
    return out


# ── helpers ──────────────────────────────────────────────────────────────────────────────

def _iter_connectors(registry: Any) -> Any:
    """Iterate (name, connector_instance) pairs from the ConnectorRegistry — no underscore poking."""
    if registry is None:
        return
    for name in registry.names():
        yield name, registry.get(name)


def _get_dictionary(state: Any) -> Any:
    """The active DictionaryFile (loaded by connector registry init). Returns None when not
    available (a bare deployment with no dictionary configured)."""
    connectors = getattr(state, "connectors", None)
    if connectors is None:
        return None
    return getattr(connectors, "dictionary", None)


def _iter_dict_sections(dictionary: Any) -> Any:
    """Yield ``(scope_label, {entries, lookups, sequences, enums})`` per scope — the
    top-level shared scope first, then each connector overlay. Section maps are dicts;
    missing collections come back as None for the caller to handle."""
    if dictionary is None:
        return
    yield ("shared", {
        "entries": getattr(dictionary, "entries", None),
        "lookups": getattr(dictionary, "lookups", None),
        "sequences": getattr(dictionary, "sequences", None),
        "enums": getattr(dictionary, "enums", None),
    })
    for scope, section in (getattr(dictionary, "connectors", None) or {}).items():
        yield (scope, {
            "entries": getattr(section, "entries", None),
            "lookups": getattr(section, "lookups", None),
            "sequences": getattr(section, "sequences", None),
            "enums": getattr(section, "enums", None),
        })


# ── dispatcher ───────────────────────────────────────────────────────────────────────────


def _find_action_usages(state: Any, name: str) -> list[Usage]:
    """Every reference to shared action *name* — a screen's ``call_action`` (any hook / tab / row
    menu) and another shared action whose steps call it (composition)."""
    out: list[Usage] = []
    screens = getattr(state, "screens", None)
    if screens is not None:
        for app, smap in (getattr(screens, "screens", None) or {}).items():
            for sid, screen in (smap or {}).items():
                for where, action in _iter_screen_actions(screen):
                    if getattr(action, "type", None) == "call_action" and getattr(action, "ref", None) == name:
                        out.append(Usage(
                            type="action_ref",
                            label=f"{app}.{sid} · {where}",
                            deep_link=_screen_deep_link(app, sid),
                        ))
    actions = getattr(state, "actions", None)
    if actions is not None:
        for aid, a in (getattr(actions, "actions", None) or {}).items():
            if aid == name:
                continue
            if any(
                getattr(act, "type", None) == "call_action" and getattr(act, "ref", None) == name
                for act in _iter_actions(getattr(a, "steps", None) or [])
            ):
                out.append(Usage(type="action_ref", label=f"action · {aid}", deep_link={"editor": "actions", "action": aid}))
    # the API endpoints it serves (``EndpointDef.action``)
    connectors = getattr(state, "connectors", None)
    for cname in (connectors.names() if connectors is not None else []):
        for ep in getattr(getattr(connectors.get(cname), "config", None), "endpoints", None) or []:
            if getattr(ep, "action", None) == name:
                out.append(Usage(type="action_ref", label=f"endpoint · {cname}.{ep.name}", deep_link=_connector_deep_link(cname)))
    return out


def find_usages(state: Any, *, kind: str, name: str, scope: str | None = None) -> list[Usage]:
    """Main entry point. Returns every reference to ``(kind, name, scope)`` across the
    loaded configs. Empty list when nothing references it (useful: that means safe to
    rename / delete). Raises ``ValueError`` on an unknown kind."""
    if kind == "dictionary_entry":
        return _find_dd_usages(state, name, scope or "shared")
    if kind in ("lookup", "sequence", "enum"):
        return _find_rule_target_usages(state, kind, name, scope or "shared")
    if kind == "query":
        if not scope:
            raise ValueError("query lookups require scope = the connector name")
        return _find_query_usages(state, scope, name)
    if kind == "api_endpoint":
        if not scope:
            raise ValueError("api_endpoint lookups require scope = the connector name")
        return _find_api_endpoint_usages(state, scope, name)
    if kind == "connector":
        return _find_connector_usages(state, name)
    if kind == "screen":
        if not scope:
            raise ValueError("screen lookups require scope = the app name")
        return _find_screen_usages(state, scope, name)
    if kind == "menu_item":
        if not scope:
            raise ValueError("menu_item lookups require scope = the app name")
        return _find_menu_item_usages(state, scope, name)
    if kind == "pool":
        return _find_pool_usages(state, name)
    if kind == "chart":
        if not scope:
            raise ValueError("chart lookups require scope = the connector name")
        return _find_chart_usages(state, scope, name)
    if kind == "action":
        return _find_action_usages(state, name)
    raise ValueError(f"unknown kind: {kind!r}")


def endpoint_users(state: Any, connector: str, endpoint: str) -> list[str]:
    """Everything that uses the API endpoint *endpoint* of *connector*, one line each — what :func:`find_usages`
    finds (screens reading or saving through it, actions calling it, lookups, notification rules, playbooks…) and the
    application's TEST suites calling it (``<config>/tests/*.toml``: files read here, the one exception to "never from
    disk" — a suite is not loaded state). Empty: nothing uses it. What the assistant's ``delete_endpoint`` checks."""
    out = [u.label for u in find_usages(state, kind="api_endpoint", name=endpoint, scope=connector)]
    settings = getattr(state, "settings", None)
    if settings is None:
        return out
    from liberty.apptests import store

    try:
        names = store.suite_names(settings)
    except Exception:  # noqa: BLE001 — no tests folder that can be read: no suite uses it
        names = []
    for name in names:
        try:
            suite = store.read_suite(settings, name)
        except Exception:  # noqa: BLE001 — a suite that does not read is reported by the tests page, not here
            continue
        for case in suite.case:
            if (case.connector or suite.connector) == connector and any(s.endpoint == endpoint for s in case.steps):
                out.append(f"test suite {name} · case {case.id}")
    return out
