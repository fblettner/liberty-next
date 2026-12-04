"""Tier 1 scaffolding tools — connector-agnostic, propose-only.

Each tool that would *write* configuration returns a :class:`Proposal` envelope wrapped
via :func:`proposal.wrap`. The chat UI renders the envelope as a card with Apply / Skip;
the Apply button POSTs to ``/admin/config/apply-proposal`` which dispatches to the
existing parsed-config PUT endpoints. The assistant never writes to disk directly.

Tools:
    introspect_table       — read-only; returns one table's columns + types
    scaffold_crud_queries  — proposes 4 query objects (select/insert/update/delete) on a SQL connector
    scaffold_dict_entries  — proposes dictionary entries (shared or per-connector overlay)
    scaffold_screen        — proposes a screens.toml entry for an app
    scaffold_menu_item     — proposes a menu addition for an app
    create_from_server     — an API connector's generators ("Create from…" in its editor): find what its server
                             has (a JDE application, a form, a report…), what to answer, then propose the
                             endpoints — and a screen on them with its menu entry — as one Apply card
    export_endpoint        — an API connector's exports (the endpoint's "Export…" in its editor): an endpoint written as
                             files another tool imports (JD Edwards: an Orchestrator Studio orchestration), as a
                             card that downloads them

Gated by ``[ai] scaffold_tools`` (default off) — see :func:`liberty.ai.assistant.build_assistant`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from liberty.ai.proposal import Proposal, wrap
from liberty.ai.tools import Tool, tool
from liberty.auth.principal import current_principal
from liberty.connectors import ConnectorRegistry, SQLConnector
from liberty.connectors.base import ConnectorError
from liberty.connectors.introspect import introspect_pool


def build_scaffold_tools(
    connectors: ConnectorRegistry,
    *,
    allowed: list[str] | None = None,
    protected: Callable[[], Iterable[str]] | None = None,
    settings: Callable[[], Any] | None = None,
) -> list[Tool]:
    """Build the scaffold tool set. ``allowed`` mirrors the connector-tools setting —
    if non-empty, restrict the connectors the assistant can introspect / scaffold against. ``protected``: the pools
    holding Liberty's own tables (liberty.protected) — a connector on one is a superuser's only."""
    allow = set(allowed or [])

    def _visible(name: str) -> bool:
        return not allow or name in allow

    def _sql(name: str) -> SQLConnector:
        conn = connectors.get(name)  # raises UnknownConnectorError
        if not isinstance(conn, SQLConnector):
            raise ConnectorError(f"{name!r} is not a SQL connector")
        if not _visible(name):
            raise ConnectorError(f"connector {name!r} is not available to the assistant")
        who = current_principal.get()
        if protected is not None and who is not None and not who.is_superuser:
            hit = set(getattr(conn, "allowed_pools", None) or {conn.pool_name}) & set(protected())
            if hit:
                raise ConnectorError(f"connector {name!r} runs on {', '.join(sorted(hit))}, which holds Liberty's own tables: a superuser's")
        return conn

    # -- introspect (read-only, no Proposal) ---------------------------------- #

    async def introspect_table(connector: str, table: str, schema: str | None = None) -> dict[str, Any]:
        """Inspect a database table on a SQL connector — list its columns, types, and
        primary-key columns. Read-only; no proposal emitted. Call before
        scaffold_crud_queries / scaffold_dict_entries so the next call has real
        column names + types.

        Args:
            connector: SQL connector name (from list_connectors).
            table: table name (case may matter — Oracle is uppercase by convention, Postgres lowercase).
            schema: optional schema scope (Oracle owner / Postgres schema). Omit for the pool default.
        """
        conn = _sql(connector)
        # Use the connector's pool + introspect with a LIKE filter to narrow the walk
        # to the requested table only — same path the CRUD wizard uses.
        pool = connectors.pools
        # ``name_like`` is a SQL-LIKE pattern; using the exact name without wildcards filters to one.
        info = await introspect_pool(pool, conn.pool_name, only_schema=schema, name_like=table)
        for t in info.get("tables", []):
            if t.get("name", "").lower() == table.lower() and (schema is None or (t.get("schema") or "").lower() == (schema or "").lower()):
                return {
                    "connector": connector,
                    "pool": conn.pool_name,
                    "dialect": info["dialect"],
                    "schema": t.get("schema"),
                    "table": t["name"],
                    "kind": t.get("kind", "table"),
                    "columns": t.get("columns", []),
                    "primary_key": t.get("primary_key", []),
                }
        raise ConnectorError(
            f"table {schema + '.' if schema else ''}{table} not found on connector {connector!r} "
            f"(searched {len(info.get('tables', []))} tables)"
        )

    # -- helpers --------------------------------------------------------------- #

    def _fq(schema: str | None, table: str) -> str:
        return f"{schema}.{table}" if schema else table

    def _slug(s: str) -> str:
        # Mirrors the CrudWizardModal slugify so generated query names match what an
        # operator would have gotten from the UI wizard.
        out = "".join(c.lower() if c.isalnum() else "_" for c in s)
        return out.strip("_")

    def _select_sql(columns: list[str], fq: str) -> str:
        cols = ",\n  ".join(columns)
        return f"SELECT\n  {cols}\nFROM {fq}"

    def _insert_sql(columns: list[str], fq: str) -> str:
        cols = ",\n  ".join(columns)
        placeholders = ",\n  ".join(f":{c}" for c in columns)
        return f"INSERT INTO {fq} (\n  {cols}\n) VALUES (\n  {placeholders}\n)"

    def _update_sql(columns: list[str], keys: list[str], fq: str) -> str:
        non_key = [c for c in columns if c not in keys]
        sets = ",\n  ".join(f"{c} = :{c}" for c in non_key)
        where = "\n  AND ".join(f"{c} = :{c}_ORIGINAL" for c in keys)
        return f"UPDATE {fq}\nSET\n  {sets}\nWHERE\n  {where}"

    def _delete_sql(keys: list[str], fq: str) -> str:
        where = "\n  AND ".join(f"{c} = :{c}" for c in keys)
        return f"DELETE FROM {fq}\nWHERE\n  {where}"

    # -- propose CRUD queries ------------------------------------------------- #

    def scaffold_crud_queries(
        connector: str,
        table: str,
        columns: list[str],
        key_columns: list[str] | None = None,
        schema: str | None = None,
        prefix: str | None = None,
        kinds: list[str] | None = None,
    ) -> dict[str, Any]:
        """Propose SQL queries (any subset of select / insert / update / delete) for a table
        on a SQL connector. **Defaults to SELECT-only** — opt into mutation slots explicitly
        so a report-only screen doesn't accidentally scaffold write paths the operator never
        asked for. Returns a Proposal envelope; nothing is written until the operator clicks
        Apply. Run introspect_table first to get the column + key lists.

        Args:
            connector: SQL connector name.
            table: table name.
            columns: columns to include in SELECT and INSERT.
            key_columns: primary-key columns — REQUIRED if ``kinds`` includes update / delete
                (drives the WHERE clause). Optional when ``kinds`` is select-only.
            schema: optional schema for the FROM / INTO / UPDATE / DELETE prefix.
            prefix: optional query-name prefix (defaults to the table name slug).
            kinds: subset of ["select", "insert", "update", "delete"] to generate. Defaults
                to ["select"] — for editable tables pass the full list; for a report / drill-
                down only ask for ["select"].
        """
        if not _visible(connector):
            raise ConnectorError(f"connector {connector!r} is not available to the assistant")
        if not columns:
            raise ConnectorError("columns is required and must be non-empty")
        chosen = [k.lower() for k in (kinds or ["select"])]
        unknown = [k for k in chosen if k not in {"select", "insert", "update", "delete"}]
        if unknown:
            raise ConnectorError(f"unknown kind(s): {unknown} — pick from select / insert / update / delete")
        needs_keys = any(k in ("update", "delete") for k in chosen)
        if needs_keys and not key_columns:
            raise ConnectorError("key_columns is required when generating update / delete (drives the WHERE clause)")
        fq = _fq(schema, table)
        slug = _slug(prefix or table)
        # Don't set ``type`` on the generated queries — QueryDef.type accepts
        # ``table`` / ``custom`` / ``sequence`` / ``lookup`` (not per-CRUD-slot kinds).
        # When unset, the builder's name-based classifier groups ``<slug>_get`` /
        # ``_put`` / ``_post`` / ``_delete`` into the same "table" entry — exactly
        # the same shape the frontend's CRUD wizard produces.
        builders: dict[str, dict[str, Any]] = {
            "select": {"name": f"{slug}_get",    "sql": _select_sql(columns, fq)},
            "insert": {"name": f"{slug}_post",   "writable": True, "sql": _insert_sql(columns, fq)},
            "update": {"name": f"{slug}_put",    "writable": True, "sql": _update_sql(columns, key_columns or [], fq)},
            "delete": {"name": f"{slug}_delete", "writable": True, "sql": _delete_sql(key_columns or [], fq)},
        }
        queries = [builders[k] for k in chosen]
        kinds_label = "SELECT" if chosen == ["select"] else "/".join(k.upper() for k in chosen)
        prop = Proposal(
            kind="connector_queries",
            summary=f"Add {len(queries)} {kinds_label} quer{'y' if len(queries) == 1 else 'ies'} for {fq} on {connector}",
            target_path="connectors.toml",
            connector=connector,
            payload={"connector": connector, "queries": queries},
            notes=[
                "Apply merges these queries into the connector's existing query list. "
                "Names that already exist will be REPLACED — review before applying.",
            ],
        )
        return wrap(prop, message=f"Proposed {len(queries)} {kinds_label} quer{'y' if len(queries) == 1 else 'ies'}; review and apply when ready.")

    # -- propose dictionary entries ------------------------------------------- #

    def scaffold_dict_entries(
        scope: str,
        entries: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        """Propose dictionary entries — labels + display formats for column names so the
        screen renders them nicely. ``scope`` is either ``"shared"`` (top-level dictionary,
        available to every connector) or a connector name (per-connector overlay, wins on
        collision).

        Each entry is keyed by the UPPERCASE column id (CUST_ID, AGING_BUCKET_30, …). Common
        fields:
          - label: human-facing column title (e.g. "Customer Number")
          - format: how to render the cell — one of "boolean", "date", "datetime", "timestamp",
            "jdedate", "jdetime", "number", "integer", "decimal", "currency", "text", "textarea",
            "password", "email", "url". (NOT "type" — the field is "format".)
          - rules: optional display rule (BOOLEAN / ENUM / LOOKUP / SEQUENCE / NN / PASSWORD)
          - rules_values: the rule's argument when rules is set
          - default: initial value when a new row is added

        See liberty/connectors/dictionary.py::DictionaryEntry for the full schema.

        Args:
            scope: "shared" or a connector name.
            entries: {ENTRY_ID: {label, format, ...}} — see fields above.
        """
        if not entries:
            raise ConnectorError("entries is required and must be non-empty")
        # Normalise keys to UPPERCASE (the runtime's case-sensitive find_entry expects this).
        normalised = {k.upper(): v for k, v in entries.items()}
        scope_label = "shared dictionary" if scope == "shared" else f"{scope!r} overlay"
        prop = Proposal(
            kind="dictionary_entries",
            summary=f"Add {len(normalised)} entries to the {scope_label}",
            target_path="dictionary.toml",
            connector=None if scope == "shared" else scope,
            payload={"scope": scope, "entries": normalised},
            notes=[
                "Apply merges into the existing dictionary; entries with the same id will be REPLACED.",
            ],
        )
        return wrap(prop, message=f"Proposed {len(normalised)} dictionary entries under {scope!r}.")

    # -- propose a screen ----------------------------------------------------- #

    def scaffold_screen(
        app: str,
        screen_id: str,
        connector: str,
        read_query: str,
        label: str | None = None,
        update_query: str | None = None,
        insert_query: str | None = None,
        delete_query: str | None = None,
        key_columns: list[str] | None = None,
        column_hints: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Propose a screen entry for screens.toml. Wires the screen to the named queries
        on the given connector; ``key_columns`` drives row identity (Excel import + edit
        lock); ``column_hints`` overrides per-column display (label / format / hidden /
        dd reference). Most fields are optional — a read-only screen just needs ``read_query``.

        Args:
            app: which app the screen belongs to (= the [screens.<app>] table; typically the connector name).
            screen_id: stable id within the app (will become the TOML key).
            connector: which connector owns the queries this screen references.
            read_query: name of the read (SELECT) query on the connector.
            label: human-facing screen title (falls back to ``screen_id`` titlecased).
            update_query / insert_query / delete_query: optional CRUD slot names on the connector.
            key_columns: row primary-key columns (must match the read query's result columns).
            column_hints: optional [{name, label?, hidden?, dd?, format?, key?}] overrides per column.
        """
        screen: dict[str, Any] = {
            "label": label or screen_id.replace("_", " ").title(),
            "connector": connector,
            "read_query": read_query,
        }
        for k, v in (("update_query", update_query), ("insert_query", insert_query), ("delete_query", delete_query)):
            if v:
                screen[k] = v
        if column_hints:
            screen["columns"] = [
                {**({k: v for k, v in c.items() if v not in (None, "")})}
                for c in column_hints
                if c.get("name")
            ]
        if key_columns:
            # When column_hints is empty, materialise hint stubs that only carry the key flag —
            # otherwise the runtime has no place to record row identity. Hints already provided
            # carry their own key flags through.
            existing = {(h.get("name") or "").upper() for h in screen.get("columns", [])}
            for k in key_columns:
                if k.upper() not in existing:
                    screen.setdefault("columns", []).append({"name": k, "key": True})
                else:
                    for h in screen.get("columns", []):
                        if (h.get("name") or "").upper() == k.upper():
                            h["key"] = True
        prop = Proposal(
            kind="screen",
            summary=f"Add screen {app}.{screen_id} ({label or screen_id})",
            target_path="screens.toml",
            app=app,
            connector=connector,
            payload={"app": app, "screen_id": screen_id, "screen": screen},
            notes=[
                "Apply replaces any existing screen with the same id under this app.",
            ],
        )
        return wrap(prop, message=f"Proposed screen {app}.{screen_id}.")

    # -- propose a menu item -------------------------------------------------- #

    def scaffold_menu_item(
        app: str,
        screen_id: str,
        label: str | None = None,
        parent_folder: str | None = None,
        type: str = "table",
    ) -> dict[str, Any]:
        """Propose a menu item that opens a screen. Appended to the app's menu under
        ``parent_folder`` (omit to append to the root). Use ``type='table'`` for a
        standard data-grid screen, ``'dashboard'`` for a dashboard target.

        Args:
            app: the app whose menu to edit ([menus.<app>]).
            screen_id: target screen id (must already exist or be in another pending proposal).
            label: menu label (defaults to the screen_id titlecased).
            parent_folder: parent folder id; omit for top-level.
            type: target kind — 'table' (default), 'dashboard', or 'http'.
        """
        item: dict[str, Any] = {
            "id": screen_id,
            "label": label or screen_id.replace("_", " ").title(),
            "type": type,
            "target": screen_id,
        }
        if parent_folder:
            item["parent"] = parent_folder
        prop = Proposal(
            kind="menu_item",
            summary=f"Add menu item {label or screen_id} under {app}" + (f" / {parent_folder}" if parent_folder else ""),
            target_path="menus.toml",
            app=app,
            payload={"app": app, "item": item},
            notes=[
                "Apply appends the item to the app's menu. If an item with the same id already exists, it will be REPLACED.",
            ],
        )
        return wrap(prop, message=f"Proposed menu item for {screen_id}.")

    # -- an API connector's generators ("Create from…") ------------------------- #

    async def create_from_server(
        step: str,
        connector: str | None = None,
        generator: str | None = None,
        query: str | None = None,
        candidate: str | None = None,
        options: dict[str, Any] | None = None,
        app: str | None = None,
        screen_id: str | None = None,
        label: str | None = None,
        add_to_menu: bool = True,
        menu_parent: str | None = None,
    ) -> dict[str, Any]:
        """Create endpoints on an API connector — and a screen on them with its menu entry — from what the
        connector's SERVER describes, the way its editor's "Create from…" does: nothing typed by hand. For
        JD Edwards (the AIS connector): an application as a whole (its list and the form a record is edited
        in → the endpoints that read, add, change and delete a record, and the screen), one form, a report
        version, a table or business view, a business function, an orchestration. Read-only until the last
        step, which PROPOSES what to create (an Apply card); the user applies it.

        Steps, in order:
          1. step="generators": which API connectors can create endpoints, and from what (no other argument).
          2. step="search", connector, generator, query (e.g. "P4210" or "sales order"): the candidates.
          3. step="options", connector, generator, candidate (a candidate's id): what to answer, with each
             option's choices and default, and a note on what was found. Tell the user what matters.
             Choices that follow another answer (the fields of the form picked) are those of the DEFAULT:
             to change that answer, ask the options again with it in `options` before building.
          4. step="build", connector, generator, candidate, options ({name: value}, a list for a "multi"
             option; leave out what keeps its default): the proposal. When it builds a screen, give `app`
             (the application whose menu gets it), and optionally `screen_id`, `label`, `menu_parent`.

        Args:
            step: generators | search | options | build.
            connector: the API connector (from step "generators").
            generator: the generator's id on that connector (from step "generators").
            query: search: what to look for.
            candidate: options / build: the id of the candidate picked.
            options: build: the answers, by option name; options: answers already chosen (a form picked), to
                get the choices that follow from them.
            app: build: the application the screen and its menu entry go to.
            screen_id: build: the screen's id (default: what the generator proposes).
            label: build: the screen's title (default: the generator's).
            add_to_menu: build: add the screen to the application's menu (default true).
            menu_parent: build: the menu folder to put it in (an existing folder id; omit for the top).
        """
        from liberty.connectors.generators import GeneratorError, generators_of, run_generator

        if step == "generators":
            found = [g for g in generators_of(connectors) if _visible(g["connector"])]
            return {"connectors": found} if found else {"connectors": [], "note": "No API connector here can create endpoints from its server."}
        if not connector or not generator:
            raise ConnectorError("connector and generator are required — call step=\"generators\" for them")
        if not _visible(connector):
            raise ConnectorError(f"connector {connector!r} is not available to the assistant")
        try:
            out = await run_generator(connectors, settings() if settings is not None else None, connector=connector,
                                      generator=generator, step=step, query=query, candidate=candidate, options=options)
        except GeneratorError as exc:
            raise ConnectorError(str(exc)) from exc
        if step != "build":
            return out
        endpoints = out.get("endpoints") or ([out["endpoint"]] if out.get("endpoint") else [])
        names = [str(e.get("name")) for e in endpoints]
        payload: dict[str, Any] = {"connector": connector, "endpoints": endpoints, "existing_endpoints": "keep"}
        notes = [n for n in [out.get("note")] if n] + [
            "An endpoint of the same name already on the connector is kept as it is.",
        ]
        screen = out.get("screen")
        if screen is None:
            payload["app"] = app or connector
            prop = Proposal(kind="api_build", summary=f"Add {len(names)} endpoint(s) to {connector}: {', '.join(names)}",
                            target_path="connectors.toml", connector=connector, payload=payload, notes=notes)
            return wrap(prop, message=f"Proposed {len(names)} endpoint(s) on {connector}; the user applies it.")
        where = app or out.get("app")
        if not where:
            raise ConnectorError("this builds a screen: give `app`, the application whose menu gets it (describe_instance lists them)")
        sid = (screen_id or str(screen.get("id") or "")).strip()
        title = (label or str(screen.get("label") or sid)).strip()
        payload.update(app=where, screen={**screen, "id": sid, "label": title})
        if add_to_menu:
            payload["menu"] = {"app": where, "id": sid, "label": title, "target": sid, "connector": connector,
                               **({"parent": menu_parent} if menu_parent else {})}
        prop = Proposal(
            kind="api_build",
            summary=f"Create the screen {where}.{sid} ({title}) on {len(names)} endpoint(s) of {connector}"
                    + (" and add it to the menu" if add_to_menu else ""),
            target_path="connectors.toml, screens.toml" + (", menus.toml" if add_to_menu else ""),
            app=where, connector=connector, payload=payload,
            notes=notes + ["Nothing is written unless everything is valid; a screen of the same id is refused."],
        )
        return wrap(prop, message=f"Proposed the screen {where}.{sid} and its endpoints; the user applies it.")

    # -- an API connector's exports ("Export…") --------------------------------- #

    async def export_endpoint(
        step: str,
        connector: str | None = None,
        endpoint: str | None = None,
        export: str | None = None,
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Write an endpoint of an API connector as files ANOTHER TOOL imports, the way the endpoint's
        "Export…" in its editor does. For JD Edwards (the AIS connector): a form endpoint as an Orchestrator
        Studio orchestration — its service request and the orchestration, which the user imports in the
        Studio (the service request first), then runs from JD Edwards or calls from Liberty. Read-only; the
        last step PROPOSES the files as a card the user downloads them from.

        Steps, in order:
          1. step="exports": which API connectors can export their endpoints, and as what (no other argument).
          2. step="options", connector, endpoint (a SAVED endpoint's name), export: what to answer, with each
             option's choices and default, and a note. Tell the user what matters (e.g. the list form that
             opens a JDE edit form).
          3. step="build", connector, endpoint, export, options ({name: value}; leave out what keeps its
             default): the card with the files. Tell the user how to import them (the card's note).
        An endpoint the export cannot write is refused with the reason: say it, do not work around it.

        Args:
            step: exports | options | build.
            connector: the API connector (from step "exports").
            endpoint: the saved endpoint to export (list_connectors shows a connector's endpoints).
            export: the export's id on that connector (from step "exports"; may be left out when it has one).
            options: build: the answers, by option name.
        """
        from liberty.connectors.generators import GeneratorError, exports_of, run_export

        found = [e for e in exports_of(connectors) if _visible(e["connector"])]
        if step == "exports":
            return {"connectors": found} if found else {"connectors": [], "note": "No API connector here can export its endpoints."}
        if not connector or not endpoint:
            raise ConnectorError("connector and endpoint are required — call step=\"exports\" for the connectors")
        if not _visible(connector):
            raise ConnectorError(f"connector {connector!r} is not available to the assistant")
        offered = next((e["exports"] for e in found if e["connector"] == connector), [])
        if not export and len(offered) == 1:
            export = offered[0]["id"]
        if not export:
            raise ConnectorError(f"{connector}: say which export — {', '.join(e['id'] for e in offered) or 'it has none'}")
        try:
            out = await run_export(connectors, settings() if settings is not None else None, connector=connector,
                                   export=export, step=step, endpoint=endpoint, options=options)
        except GeneratorError as exc:
            raise ConnectorError(str(exc)) from exc
        if step != "build":
            return out
        label = next((e["label"] for e in offered if e["id"] == export), export)
        paths = [f["path"] for f in out["files"]]
        prop = Proposal(kind="files", summary=f"{label}: {connector}.{endpoint} — {len(paths)} file(s)",
                        target_path=", ".join(paths), connector=connector,
                        payload={"files": out["files"], "note": out.get("note")}, notes=[n for n in [out.get("note")] if n])
        return wrap(prop, message=f"Proposed {len(paths)} file(s): the user downloads them from the card. Tell them how to import them (the note).")

    # -- change what exists (a part of a screen / an endpoint; the rest kept) -- #

    def _screens_file() -> Any:
        from pathlib import Path

        from liberty.screens import load_screens
        cfg = settings() if settings is not None else None
        if cfg is None:
            raise ConnectorError("the installation's settings are not available here")
        return load_screens(Path(cfg.screens.config_path))

    def change_screen(app: str, screen_id: str, set: dict[str, Any] | None = None,  # noqa: A002 — the tool's word
                      columns: dict[str, dict[str, Any]] | None = None, remove_columns: list[str] | None = None) -> dict[str, Any]:
        """Propose a change to an EXISTING screen, everything else kept as it is (its dialog, its actions,
        the other columns): never rebuild a screen to change a part of it. Typical: point its add at another
        endpoint (set={"insert_query": "<endpoint>"}), make a column typed when a record is added
        (columns={"LITM": {"disabled": null, "disable_on_edit": true}}), relabel or hide a column.

        A screen on an API connector saves a record by giving each variable of its save endpoint the value of
        the column OF THE SAME NAME. When the endpoint's variables are named otherwise (built from another
        form), rename them first with change_endpoint — a column never feeds a variable of another name.

        Args:
            app: the screen's application.
            screen_id: the screen's id (describe_instance / search_catalog give it).
            set: the screen's fields to set — insert_query / update_query / delete_query, label, max_rows…;
                null puts one back to its default. Not `id` nor `columns`.
            columns: per column NAME, the settings to change (label, hidden, disabled, disable_on_edit,
                required, filter, dd, default…; null drops one). A name the screen does not have is added
                (and put in its record form).
            remove_columns: column names taken out of the screen and its record form.
        """
        from liberty.config_changes import ChangeError
        from liberty.config_changes import change_screen as merge
        from liberty.screens.config import Screen

        scr = (_screens_file().screens.get(app) or {}).get(screen_id)
        if scr is None:
            raise ConnectorError(f"no screen {app}.{screen_id} — describe_instance or search_catalog give the ids")
        if not (set or columns or remove_columns):
            raise ConnectorError("say what changes: set, columns or remove_columns")
        if scr.connector and not _visible(scr.connector):
            raise ConnectorError(f"connector {scr.connector!r} is not available to the assistant")
        try:
            merged = merge(scr.model_dump(exclude_none=True), set=set, columns=columns, remove_columns=remove_columns)
            Screen.model_validate(merged)
        except ChangeError as exc:
            raise ConnectorError(str(exc)) from exc
        except ValueError as exc:
            raise ConnectorError(f"the screen would not be valid: {exc}") from exc
        # a query / endpoint the screen is pointed at must exist on the connector it saves through
        on = scr.save_connector or scr.connector or app
        named = [str(v) for k, v in (set or {}).items() if k in ("read_query", "insert_query", "update_query", "delete_query") and v]
        if named:
            try:
                conn = connectors.get(on)
                known = ({e.name for e in conn.config.endpoints} if getattr(conn.config, "endpoints", None) is not None
                         else set(conn.query_names()) if hasattr(conn, "query_names") else None)
            except Exception:  # noqa: BLE001 — a connector that cannot be read: the apply's validation says the rest
                known = None
            missing = [n for n in named if known is not None and n not in known]
            if missing:
                raise ConnectorError(f"{on} has no {', '.join(missing)} — list_connectors(connector={on!r}) gives its names")
        what = [f"{k} = {v!r}" if v is not None else f"{k} back to its default" for k, v in (set or {}).items()]
        what += [f"column {n}: " + ", ".join(f"{k}={v!r}" if v is not None else f"{k} dropped" for k, v in c.items()) for n, c in (columns or {}).items()]
        what += [f"column {n} removed" for n in remove_columns or []]
        prop = Proposal(kind="screen_change", summary=f"Change the screen {app}.{screen_id}: " + "; ".join(what)[:300],
                        target_path="screens.toml", app=app, connector=scr.connector,
                        payload={"app": app, "screen_id": screen_id, "set": set or {}, "columns": columns or {},
                                 "remove_columns": remove_columns or []},
                        notes=what + ["The rest of the screen is kept as it is."])
        return wrap(prop, message=f"Proposed a change of {app}.{screen_id}; the user applies it.")

    def change_endpoint(connector: str, endpoint: str, rename_variables: dict[str, str]) -> dict[str, Any]:
        """Propose renaming the variables of an EXISTING API endpoint, the rest kept: each {{OLD}} of its
        path, body and headers becomes {{NEW}} and its parameter takes the new name. Use it so a screen saves
        through an endpoint built from another form: give each variable the name of the screen's column that
        feeds it (a screen gives a variable the value of the column of the same name). Renaming two variables
        to the same name merges them — one column then fills both places (a branch/plant typed twice).

        Args:
            connector: the API connector.
            endpoint: the endpoint's name.
            rename_variables: {old variable: new name}, e.g. {"ALKY": "AN8", "ALKY_2": "SHAN", "MCU_2": "MCU"}.
        """
        from liberty.config_changes import ChangeError, rename_variables as rename
        from liberty.connectors.config import EndpointDef

        if not _visible(connector):
            raise ConnectorError(f"connector {connector!r} is not available to the assistant")
        try:
            conn = connectors.api(connector)
        except ConnectorError as exc:
            raise ConnectorError(f"{connector}: not an API connector ({exc})") from exc
        ep = next((e for e in conn.config.endpoints if e.name == endpoint), None)
        if ep is None:
            raise ConnectorError(f"{connector} has no endpoint {endpoint!r} — list_connectors(connector={connector!r}) gives its names")
        if not rename_variables:
            raise ConnectorError("give rename_variables: {old: new}")
        try:
            EndpointDef.model_validate(rename(ep.model_dump(exclude_none=True), rename_variables))
        except ChangeError as exc:
            raise ConnectorError(str(exc)) from exc
        except ValueError as exc:
            raise ConnectorError(f"the endpoint would not be valid: {exc}") from exc
        pairs = [f"{o} → {n}" for o, n in rename_variables.items() if o != n]
        prop = Proposal(kind="endpoint_change", summary=f"Rename the variables of {connector}.{endpoint}: {', '.join(pairs)}",
                        target_path="connectors.toml", connector=connector,
                        payload={"connector": connector, "endpoint": endpoint, "rename_variables": rename_variables},
                        notes=["Every {{variable}} of the endpoint is renamed with it; the rest is kept.",
                               "\"Refresh from the server\" in the endpoint editor would build it again with the generator's names."])
        return wrap(prop, message=f"Proposed renaming variables of {connector}.{endpoint}; the user applies it.")

    return [
        tool(create_from_server, summary_keys=("step", "connector", "candidate"), developer_only=True, chat_only=True),
        tool(export_endpoint, summary_keys=("step", "connector", "endpoint"), developer_only=True, chat_only=True),
        tool(change_screen, summary_keys=("app", "screen_id"), developer_only=True, chat_only=True),
        tool(change_endpoint, summary_keys=("connector", "endpoint"), developer_only=True, chat_only=True),
        tool(introspect_table, summary_keys=("connector", "table"), developer_only=True, chat_only=True),
        tool(scaffold_crud_queries, summary_keys=("connector", "table"), developer_only=True, chat_only=True),
        tool(scaffold_dict_entries, summary_keys=("scope",), developer_only=True, chat_only=True),
        tool(scaffold_screen, summary_keys=("app", "screen_id"), developer_only=True, chat_only=True),
        tool(scaffold_menu_item, summary_keys=("app", "screen_id"), developer_only=True, chat_only=True),
    ]
