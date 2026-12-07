"""``/admin`` — Screen Creation Assistant — one-shot scaffold (split from ``liberty/web/admin.py``)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from fastapi import HTTPException, Request, status
from liberty.web.admin._base import Developer, _dump_screen, _snapshot_all_config, router
from liberty.web.admin.builders import (
    ConnectorsParsedBody,
    DictionaryBody,
    MenusBody,
    ScreensBody,
    _dictionary_path,
    put_connectors_parsed,
    put_dictionary_parsed,
    put_menus_parsed,
    put_screens_parsed,
)
from liberty.web.admin.bundles import reload_connectors
from pydantic import BaseModel, ValidationError

from liberty.config import (
    substitute_env,
)
from liberty.connectors.config import (
    ConnectorsFile,
    load_connectors_file,
)
from liberty.connectors.dictionary import (
    DictionaryFile,
    load_dictionary,
)
from liberty.menus import load_menus
from liberty.menus.config import MenusFile
from liberty.screens import load_screens
from liberty.screens.config import parse_screens


# ── Screen Creation Assistant — one-shot scaffold ─────────────────────────────────────────
# The assistant ("train") collects everything in the UI, builds the SELECT/CRUD SQL client-side
# (reusing the Query Wizard's generator), and POSTs ONE payload here. We merge it into the four
# config files and apply atomically: every file is validated FIRST (nothing written on any failure),
# then written through the SAME validated paths the per-section PUT endpoints use, then a single
# reload makes the new screen live. Reuse over reinvention — this is orchestration, not new I/O.
class ScaffoldTable(BaseModel):
    name: str                                   # base table name → queries <name>_get/_put/_post/_delete
    label: str | None = None
    get_sql: str                                # the generated SELECT (read_query)
    put_sql: str | None = None
    post_sql: str | None = None
    delete_sql: str | None = None
    structure: dict[str, Any] | None = None     # the table's columns when the application owns it (TableDef.structure)


class ScaffoldMenuItem(BaseModel):
    app: str                                    # menu app (often == screen app)
    id: str
    label: str
    l: dict[str, str] = {}                      # the label per language
    icon: str | None = None
    parent: str | None = None                   # id of an existing item to nest under (None = top level)
    target: str                                 # the screen id
    connector: str


class ScaffoldBody(BaseModel):
    connector: str                              # existing connector that receives the table/queries
    app: str                                    # app that receives the screen
    table: ScaffoldTable | None = None          # None → reuse an EXISTING query (screen.read_query already
                                                # points at it); no new connector table/queries are written
    dictionary_scope: str | None = None         # None / "shared" → top-level entries; else connectors.<scope>.entries
    dictionary: list[dict[str, Any]] = []       # each entry: {id, label?, format?, justify?, size?, rules?, ...}
    enums: dict[str, dict[str, Any]] = {}       # lists of values the entries name (ENUM rule), same scope as the entries
    lookups: dict[str, dict[str, Any]] = {}     # lists read from a table (LOOKUP rule), same scope as the entries
    endpoints: list[dict[str, Any]] = []        # on an API connector: the endpoints the screen reads and saves through
    # an endpoint of that name is already on the connector: refuse (409), keep it as it is (the screen
    # uses it), or replace it with the one sent
    existing_endpoints: Literal["refuse", "keep", "replace"] = "refuse"
                                                # (built by a connector's generator), added to it
    screen: dict[str, Any] | None = None        # a parsed Screen dict (id, label, queries, columns[], dialog{tabs[]});
                                                # None: the table and its dictionary only (a table read by a list)
    menu: ScaffoldMenuItem | None = None


@router.post("/assistant/scaffold", summary="Scaffold a screen end-to-end")
async def assistant_scaffold(body: ScaffoldBody, request: Request, principal: Developer) -> dict[str, Any]:
    """Create a connector table (+ its CRUD queries, its structure when the application owns it), optional
    dictionary entries (with the lists of values / lists from a table they name), a screen + dialog (optional),
    and an optional menu item — in one validated, reload-applied pass. Used by the Screen Creation
    Assistant and Liberty → New application. 404 if the target connector is unknown; 409 on a name collision;
    422 if any merged file fails validation (in which case NOTHING is written)."""
    settings = request.app.state.settings

    # ── connectors.toml: append the new table to the target connector ───────────────────────
    from liberty.web.protected_guard import refuse_protected_connector
    refuse_protected_connector(request.app.state, body.connector, f"a screen on {body.connector!r}")   # Liberty's own tables
    cfile = load_connectors_file(Path(settings.connectors.config_path))
    if body.connector not in cfile.connectors:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"unknown connector {body.connector!r}")
    conns = {name: c.model_dump(exclude_defaults=True) for name, c in cfile.connectors.items()}
    target = conns[body.connector]
    # When ``table`` is given, append the new table (+ its CRUD queries). When it's None the screen
    # reuses an EXISTING query (its ``read_query`` already names it) — connectors.toml is untouched.
    slots: list[str] = []
    if body.table is not None:
        tables = target.setdefault("tables", [])
        if any(isinstance(t, dict) and str(t.get("name", "")).lower() == body.table.name.lower() for t in tables):
            raise HTTPException(status.HTTP_409_CONFLICT,
                                detail=f"table {body.table.name!r} already exists on connector {body.connector!r}")
        table_entry: dict[str, Any] = {"name": body.table.name}
        if body.table.label:
            table_entry["label"] = body.table.label
        if body.table.structure:
            table_entry["structure"] = body.table.structure
        table_entry["get"] = {"sql": body.table.get_sql}
        slots.append("get")
        for slot, sql in (("put", body.table.put_sql), ("post", body.table.post_sql), ("delete", body.table.delete_sql)):
            if sql:
                table_entry[slot] = {"sql": sql, "writable": True}
                slots.append(slot)
        tables.append(table_entry)

    # what becomes of each endpoint sent: added, written again in place (replace), or left as it is (keep) — said in
    # the answer, so a caller never reports as written an endpoint that was kept
    added: list[str] = []
    replaced: list[str] = []
    kept: list[str] = []
    if body.endpoints:
        if target.get("type") != "api":
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"{body.connector!r} is not an API connector: it takes no endpoint")
        existing = target.setdefault("endpoints", [])
        taken = {str(e.get("name", "")) for e in existing if isinstance(e, dict)}
        clash = sorted(str(e.get("name")) for e in body.endpoints if str(e.get("name")) in taken)
        if clash and body.existing_endpoints == "refuse":
            raise HTTPException(status.HTTP_409_CONFLICT,
                                detail=f"endpoint {', '.join(clash)} already exists on connector {body.connector!r} — rename or remove it first")
        if body.existing_endpoints == "replace":
            # in place: the endpoint keeps its position in the list
            sent = {str(e.get("name")): e for e in body.endpoints}
            existing[:] = [sent.get(str(e.get("name")), e) if isinstance(e, dict) else e for e in existing]
            replaced = clash
        else:
            kept = clash
        added = [str(e.get("name")) for e in body.endpoints if str(e.get("name")) not in taken]
        existing.extend(e for e in body.endpoints if str(e.get("name")) not in taken)

    # ── dictionary.toml: merge entries (shared or per-connector scope) ───────────────────────
    dfile = load_dictionary(_dictionary_path(settings))
    ddict = dfile.model_dump(exclude_defaults=True)
    created_dd: list[str] = []
    writes_dictionary = bool(body.dictionary or body.enums or body.lookups)
    if writes_dictionary:
        if body.dictionary_scope and body.dictionary_scope != "shared":
            section = ddict.setdefault("connectors", {}).setdefault(body.dictionary_scope, {})
        else:
            section = ddict
        entries = section.setdefault("entries", {})
        for kind, given in (("enums", body.enums), ("lookups", body.lookups)):
            if given:
                section.setdefault(kind, {}).update(given)
        for e in body.dictionary:
            eid = str(e.get("id") or "").strip()
            if not eid:
                continue
            entries[eid] = {k: v for k, v in e.items() if k != "id"}
            created_dd.append(eid)

    # ── screens.toml: add the screen under its app ──────────────────────────────────────────
    sfile = load_screens(Path(settings.screens.config_path))
    screens = {app: {sid: _dump_screen(s) for sid, s in scr.items()} for app, scr in sfile.screens.items()}
    sid = ""
    if body.screen is not None:
        sid = str(body.screen.get("id") or "").strip()
        if not sid:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="screen.id is required")
        app_screens = screens.setdefault(body.app, {})
        if sid in app_screens:
            raise HTTPException(status.HTTP_409_CONFLICT, detail=f"screen {body.app}.{sid} already exists")
        app_screens[sid] = body.screen

    # ── menus.toml: append the menu item ────────────────────────────────────────────────────
    mfile = load_menus(Path(settings.menus.config_path))
    menus = {app: am.model_dump(exclude_defaults=True) for app, am in mfile.menus.items()}
    if body.menu is not None:
        app_menu = menus.setdefault(body.menu.app, {})
        items = app_menu.setdefault("items", [])
        if any(isinstance(it, dict) and it.get("id") == body.menu.id for it in items):
            raise HTTPException(status.HTTP_409_CONFLICT,
                                detail=f"menu item {body.menu.app}.{body.menu.id} already exists")
        item: dict[str, Any] = {"id": body.menu.id, "label": body.menu.label, "type": "screen",
                                "target": body.menu.target, "connector": body.menu.connector}
        if body.menu.icon:
            item["icon"] = body.menu.icon
        if body.menu.parent:
            item["parent"] = body.menu.parent
        if body.menu.l:
            item["l"] = dict(body.menu.l)
        items.append(item)

    # ── validate EVERYTHING before writing anything (no partial scaffolds) ───────────────────
    try:
        ConnectorsFile.model_validate(substitute_env({"connectors": conns}))
        DictionaryFile.model_validate(ddict)
        parse_screens({"screens": screens})
        MenusFile.model_validate({"menus": menus})
    except (ValidationError, ValueError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"scaffold validation failed: {exc}") from exc

    # ── write through the existing validated PUT paths (each snapshots its file); reload once ─
    _snapshot_all_config(request)
    if body.table is not None or added or replaced:          # every endpoint kept: connectors.toml is left as it is
        await put_connectors_parsed(ConnectorsParsedBody(connectors=conns), request, principal)
    if writes_dictionary:
        await put_dictionary_parsed(DictionaryBody(dictionary=ddict), request, principal)
    if body.screen is not None:
        await put_screens_parsed(ScreensBody(screens=screens), request, principal)
    if body.menu is not None:
        await put_menus_parsed(MenusBody(menus=menus), request, principal)
    reload_result = await reload_connectors(request, principal)

    return {
        "created": {
            "connector": body.connector,
            "table": body.table.name if body.table is not None else None,
            "queries": [f"{body.table.name}_{s}" for s in slots] if body.table is not None else [],
            "endpoints": added + replaced,                  # the endpoints written
            "kept_endpoints": kept,                         # already on the connector, left as they are (existing_endpoints = keep)
            "replaced_endpoints": replaced,                 # already on the connector, written again in place (replace)
            "dictionary_entries": created_dd,
            "screen": f"{body.app}.{sid}" if sid else None,
            "menu_item": body.menu.id if body.menu is not None else None,
        },
        "reload": reload_result,
    }


async def add_endpoints(state: Any, principal: Any, *, connector: str, endpoints: list[dict[str, Any]], app: str) -> dict[str, Any]:
    """*endpoints* added to the API connector *connector* the way an ``api_build`` card adds them (the route
    above: an endpoint of the same name already there is kept as it is, everything validated before anything
    is written, the configuration snapshotted, written and reloaded) — for an application's function that
    builds one, called without a request (a writing assistant tool, :mod:`liberty.ai.app_tools`). A
    developer's or a superuser's, as the route is."""
    from types import SimpleNamespace

    if principal is None or not principal.is_developer:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Developer or superuser required")
    request = SimpleNamespace(app=SimpleNamespace(state=state), headers={})
    body = ScaffoldBody(connector=connector, app=app, endpoints=endpoints, existing_endpoints="keep")
    return await assistant_scaffold(body, request, principal)  # type: ignore[arg-type]  — what the route reads of a request


async def replace_endpoint(state: Any, principal: Any, *, connector: str, name: str, change: Any) -> dict[str, Any]:
    """The endpoint *name* of the API connector *connector* replaced by ``change(endpoint)`` — the endpoint as
    ``connectors.toml`` writes it in, the new one out — through
    :func:`liberty.web.admin.delete.edit_endpoint_as_written` (only that endpoint rewritten, validated, the file
    snapshotted), then the runtime reloaded when something changed. For an application's function without a request,
    as :func:`add_endpoints`. ``{"before", "after", "changed"}``; a developer's or a superuser's."""
    from types import SimpleNamespace

    from liberty.web.admin.delete import edit_endpoint_as_written

    if principal is None or not principal.is_developer:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Developer or superuser required")
    request = SimpleNamespace(app=SimpleNamespace(state=state), headers={})
    before, after = edit_endpoint_as_written(request, connector, name, change)  # type: ignore[arg-type]
    changed = after != before
    if changed:
        await reload_connectors(request, principal)  # type: ignore[arg-type]
    return {"before": before, "after": after, "changed": changed}


@router.get("/assistant/presets", summary="List screen-assistant table presets")
async def list_assistant_presets(request: Request, _: Developer, connector: str | None = None) -> dict[str, Any]:
    """Operator-managed table presets for the Screen Assistant — a catalog of ready-made base
    table + joins so an operator can start a screen without browsing the schema (e.g. the JDE
    Address Book). Read from TOML under ``<config_dir>/presets/`` (recursively); each file holds a
    ``[[presets]]`` list of ``{id, label, description?, connector?, tables: [{schema?, name, alias?,
    join?, on?: [{left, right}], key?: [item…]}]}`` — the first table is the base, the rest carry a
    join + ON; ``key`` is the table's primary key as data items (the explorer's entity key).
    Filtered by ``connector`` when given (a preset with no ``connector`` matches any)."""
    from liberty.presets import load_presets, presets_dir
    return {"presets": load_presets(presets_dir(request.app.state.settings.connectors.config_path), connector)}
