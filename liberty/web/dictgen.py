"""``POST /admin/dictionary/scan`` — propose dictionary items for a table's columns.

The v1 "reverse a table" reflex: after scaffolding a table's CRUD queries, most of its columns
need a dictionary entry (label + format) and typing them by hand is busywork. This scans the
table's columns, flags the ones with no dictionary entry yet, and fills a proposed definition:

* **JDE source** (Oracle / ``apps_type=JDE``): the column is a JDE alias — ``<2-char table
  prefix> + <data item>`` (e.g. ``ABAN8`` → data item ``AN8``). We strip the prefix and look the
  data item up in the JDE data dictionary (F9200/F9202/F9210 via the ``nomajde`` connector's
  ``dictionary_data_items_get`` query) to get its description as the label.
* **Non-JDE**: the label is left blank for the operator to fill; the format is inferred from the
  column's SQL type (number / date / boolean / text).

A developer's or a superuser's (it leaks a pool's schema, like the ``_schema`` introspection route). It does NOT
write anything — it returns proposals; the frontend lets the operator edit + then PUTs the chosen
entries through the normal ``/admin/config/dictionary/parsed`` save.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import SQLAlchemyError

from liberty.auth.dependencies import Developer
from liberty.connectors.base import ConnectorError
from liberty.connectors.dictionary import load_dictionary
from liberty.connectors.introspect import introspect_pool, resolve_schema_token

import logging

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["dictionary"])



class ScanBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    connector: str = Field(description="Source connector being scanned.")
    # Exactly one of `table` / `query`:
    #  * table — introspect the DB table directly (the reverse wizard: the queries aren't saved yet).
    #  * query — describe an *already-reversed* read query's result columns (standalone: scan a
    #    screen/query you've already built, without re-listing every table in the schema).
    table: str | None = Field(default=None, description="DB table (or view) to introspect.")
    query: str | None = Field(default=None, description="A saved read query whose result columns are scanned.")
    db_schema: str | None = Field(default=None, alias="schema", description="Optional schema to scope table introspection.")
    scope: str | None = Field(default=None, description="Dictionary scope (connectors.<scope>.entries). Defaults to `connector`.")
    jde: bool | None = Field(default=None, description="Treat the source as JDE. Default: inferred from the pool dialect (oracle).")
    jde_dd_connector: str = Field(default="nomajde", description="Connector hosting the JDE data dictionary.")
    jde_dd_query: str = Field(default="dictionary_data_items_get", description="Named query returning DTAI/DSCR rows.")
    jde_dd_table_query: str = Field(
        default="dictionary_data_items_for_table_get",
        description=(
            "Optional per-table JDE DD query that enriches the scan with format / rule / default / "
            "justify. Bound with ``:TBL_DB_NAME`` + ``:TBL_SCHEMA`` (the scanned table + its owner) and "
            "read for the columns ``DD_ID, DD_LABEL, DD_TYPE, DD_RULES, DD_RULES_VALUES, DD_DEFAULT, "
            "DD_JUSTIFY, DD_DECIMALS`` (justify from F9210.FRDRUL — *RAB/*RABN/*RAZ; decimals from F9210.FRCDEC, the implied places of a ``jdenumber`` amount). Use a ``#SCHEMA.<KEY>#`` token "
            "(not a bind) for the F92xx schema. Missing / erroring → ignored."
        ),
    )
    jde_dd_filter_query: str | None = Field(
        default="dictionary_data_items_filters_for_table_get",
        description=(
            "Optional per-table JDE DD **UDC filter** query — supplies a LOOKUP item's bind values "
            "(a UDC needs SY / RT to return rows). Bound with ``:TBL_DB_NAME`` + ``:TBL_SCHEMA`` and "
            "read for ``DD_ID, FLT_TARGET, FLT_VALUE`` (one row per param, e.g. ``SY``→``01`` and "
            "``RT``→``ST``). Each item's ``lookup_params`` is built from these; a column that has "
            "filter params but no explicit ``DD_RULES`` defaults to the ``LOOKUP`` rule. Use a "
            "``#SCHEMA.<KEY>#`` token for the F92xx schema. Missing / erroring → ignored."
        ),
    )


def _dictionary_path(settings: Any) -> Path:
    explicit = settings.connectors.dictionary_path
    return Path(explicit) if explicit else Path(settings.connectors.config_path).with_name("dictionary.toml")


def _map_jde_justify(frdrul: str | None) -> str | None:
    """JDE F9210.FRDRUL → the dictionary ``justify`` setting. ``*RAB`` / ``*RABN`` (right-adjust, blank
    fill) → ``right_blank``; ``*RAZ`` (right-adjust, zero fill) → ``right_zero``; anything else (incl.
    left-justified / unset) → None."""
    v = (frdrul or "").strip().upper()
    if v in ("*RAB", "*RABN"):
        return "right_blank"
    if v == "*RAZ":
        return "right_zero"
    return None


def _infer_format(type_str: str | None) -> str | None:
    """Map a SQL column type string to a Liberty display format (best-effort; None = plain text)."""
    t = (type_str or "").upper()
    if any(k in t for k in ("INT", "NUMERIC", "NUMBER", "DECIMAL", "FLOAT", "DOUBLE", "REAL", "MONEY", "DEC")):
        return "number"
    if "BOOL" in t:
        return "boolean"
    if any(k in t for k in ("TIMESTAMP", "DATETIME", "DATE", "TIME")):
        return "date"
    return None


async def _fetch_jde_dd(registry: Any, conn_name: str, query_name: str) -> dict[str, str]:
    """``{DATA_ITEM (upper) → description}`` from the JDE DD. Best-effort: a missing connector /
    query / unreachable source just yields an empty map (JDE labels then come back blank)."""
    try:
        conn = registry.sql(conn_name)
    except ConnectorError:
        return {}
    try:
        res = await conn.execute(query_name)
    except (ConnectorError, SQLAlchemyError, KeyError, ValueError):
        return {}
    out: dict[str, str] = {}
    for row in res.rows:
        m = {(k.upper() if isinstance(k, str) else k): v for k, v in row.items()}
        dtai, dscr = m.get("DTAI"), m.get("DSCR")
        if dtai is not None:
            key = str(dtai).strip().upper()
            if key and key not in out:
                out[key] = (str(dscr).strip() if dscr is not None else "")
    return out


async def _fetch_jde_dd_table(
    registry: Any, conn_name: str, query_name: str, *, table: str, owner: str | None,
) -> dict[str, dict[str, Any]]:
    """Per-table JDE DD enrichment: ``{DATA_ITEM (upper) → {label, format, rules, rules_values,
    default}}`` from *query_name*, bound with the scanned table + owner. The query is expected to
    return ``DD_ID`` (the stripped data item) + ``DD_LABEL`` / ``DD_TYPE`` / ``DD_RULES`` /
    ``DD_RULES_VALUES`` / ``DD_DEFAULT``. Best-effort — a missing query / unreachable source / wrong
    shape yields an empty map (the scan then falls back to the DTAI/DSCR labels + inferred format)."""
    try:
        conn = registry.sql(conn_name)
    except ConnectorError:
        return {}
    try:
        res = await conn.execute(query_name, params={"TBL_DB_NAME": table, "TBL_SCHEMA": owner})
    except (ConnectorError, SQLAlchemyError, KeyError, ValueError):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for row in res.rows:
        m = {(k.upper() if isinstance(k, str) else k): v for k, v in row.items()}
        ddid = m.get("DD_ID")
        if ddid is None:
            continue
        key = str(ddid).strip().upper()
        if not key or key in out:
            continue
        def _s(col: str) -> str | None:
            v = m.get(col)  # noqa: B023 — closure runs within this iteration
            return str(v).strip() if v is not None and str(v).strip() != "" else None
        def _i(col: str) -> int | None:
            s = _s(col)
            try:
                return int(s) if s is not None else None
            except ValueError:
                return None
        out[key] = {
            "label": _s("DD_LABEL"), "format": _s("DD_TYPE"), "rules": _s("DD_RULES"),
            "rules_values": _s("DD_RULES_VALUES"), "default": _s("DD_DEFAULT"),
            "justify": _map_jde_justify(_s("DD_JUSTIFY")),  # F9210.FRDRUL → right_blank / right_zero
            "size": _i("DD_SIZE"),                          # F9210.FRDTAS — data item width (MCU = 12)
            "decimals": _i("DD_DECIMALS"),                  # F9210.FRCDEC — the implied places of an amount
        }
    return out


async def _fetch_jde_dd_filters(
    registry: Any, conn_name: str, query_name: str, *, table: str, owner: str | None,
) -> dict[str, dict[str, str]]:
    """Per-table JDE **UDC filter** params: ``{DATA_ITEM (upper) → {FLT_TARGET: FLT_VALUE}}`` — the
    static binds a UDC LOOKUP needs (``{SY: "01", RT: "ST"}``). Bound with the scanned table + owner;
    expects ``DD_ID, FLT_TARGET, FLT_VALUE`` rows (one per param). Best-effort — empty on any error."""
    try:
        conn = registry.sql(conn_name)
    except ConnectorError:
        return {}
    try:
        res = await conn.execute(query_name, params={"TBL_DB_NAME": table, "TBL_SCHEMA": owner})
    except (ConnectorError, SQLAlchemyError, KeyError, ValueError):
        return {}
    out: dict[str, dict[str, str]] = {}
    for row in res.rows:
        m = {(k.upper() if isinstance(k, str) else k): v for k, v in row.items()}
        ddid, target, value = m.get("DD_ID"), m.get("FLT_TARGET"), m.get("FLT_VALUE")
        if ddid is None or target is None:
            continue
        key = str(ddid).strip().upper()
        tgt = str(target).strip()
        if not key or not tgt:
            continue
        out.setdefault(key, {})[tgt] = str(value).strip() if value is not None else ""
    return out


@router.post("/dictionary/scan", summary="Scan dictionary")
async def scan_dictionary(body: ScanBody, request: Request, _: Developer) -> dict[str, Any]:
    from liberty.web.protected_guard import refuse_protected_connector
    refuse_protected_connector(request.app.state, body.connector, f"the scan of {body.connector!r}")   # Liberty's own tables
    return await propose_entries(body, registry=request.app.state.connectors, settings=request.app.state.settings)


async def propose_entries(body: ScanBody, *, registry: Any, settings: Any) -> dict[str, Any]:
    """The scan itself — ``{scope, dialect, jde, items: [{column, dd_id, exists, label, format,
    rules, …}]}`` — shared by the route, the explorer's "apply a preset", the model page's
    "create the dictionary entries" and the dictionary-refresh job (:func:`create_entries`).
    Raises :class:`HTTPException` on a bad source (the job turns it into a skipped table)."""
    if bool(body.table) == bool(body.query):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Provide exactly one of `table` or `query`.")
    try:
        conn = registry.sql(body.connector)
    except ConnectorError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    # Resolve (name, type) column pairs + the pool dialect, from whichever source was given.
    cols: list[tuple[str, str | None]]
    real_schema: str | None = None   # the table's resolved owner — also bound into the JDE DD query
    if body.table:
        # Resolve a portable ``#SCHEMA.<KEY>#`` token to the pool's real owner before introspecting
        # (the table picker hands back the token when the pool maps one).
        real_schema = resolve_schema_token(body.db_schema, registry.pools.schemas(conn.pool_name)) if body.db_schema else None
        try:
            info = await introspect_pool(registry.pools, conn.pool_name, only_schema=real_schema, name_like=body.table)
        except SQLAlchemyError as exc:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail=f"schema introspection failed: {exc}") from exc
        table = next((t for t in info.get("tables", []) if str(t.get("name", "")).lower() == body.table.lower()), None)
        if table is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"table {body.table!r} not found on {body.connector!r}")
        dialect = info.get("dialect")
        cols = [(str(c.get("name", "")), c.get("type")) for c in table.get("columns", [])]
    else:
        # Describe an already-reversed read query — max_rows=0 is the cheap column-only fetch the
        # frontend's ``?_limit=0`` introspection uses. A query that needs params will raise; surface
        # it as a 400 so the operator picks a parameter-free read query.
        try:
            res = await conn.execute(body.query, max_rows=0)  # type: ignore[arg-type]
        except ConnectorError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except (SQLAlchemyError, ValueError, KeyError) as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"could not describe query {body.query!r}: {exc}") from exc
        try:
            dialect = registry.pools.dialect(conn.pool_name)
        except Exception:  # noqa: BLE001 — dialect lookup is advisory (drives JDE auto-detect)
            dialect = None
        cols = [(c.name, c.type) for c in res.columns]

    is_jde = body.jde if body.jde is not None else (dialect == "oracle")

    # Existing dictionary ids in scope (scoped + shared), case-insensitive.
    scope = body.scope or body.connector
    dcfg = load_dictionary(_dictionary_path(settings))
    existing = {k.upper() for k in dcfg.entries}
    sc = dcfg.connectors.get(scope)
    if sc is not None:
        existing |= {k.upper() for k in sc.entries}

    dd_map = await _fetch_jde_dd(registry, body.jde_dd_connector, body.jde_dd_query) if is_jde else {}
    # Per-table enrichment (format / rule / default straight from the JDE DD), keyed by data item.
    # Runs on the SCANNED connector (the F92xx DD tables live in the same Oracle DB as the table +
    # ALL_TAB_COLUMNS). Only in table mode (bound by table + owner); best-effort, empty when missing.
    rich_map = (
        await _fetch_jde_dd_table(
            registry, body.connector, body.jde_dd_table_query, table=body.table, owner=real_schema,
        )
        if (is_jde and body.table and body.jde_dd_table_query)
        else {}
    )
    # UDC LOOKUP filter params (``{dd_id → {SY, RT}}``) — the binds a UDC lookup needs at runtime.
    filter_map = (
        await _fetch_jde_dd_filters(
            registry, body.connector, body.jde_dd_filter_query, table=body.table, owner=real_schema,
        )
        if (is_jde and body.table and body.jde_dd_filter_query)
        else {}
    )

    items: list[dict[str, Any]] = []
    for name, ctype in cols:
        if not name:
            continue
        # Dictionary ids are UPPERCASE by convention (the editors uppercase column ``name`` / ``dd``
        # via x_case, and ``find_entry`` is case-sensitive) — so a screen column ``CLA_ACTION`` only
        # resolves an entry keyed ``CLA_ACTION``. Postgres/SQLite hand back lowercase column names,
        # so we uppercase here; otherwise the scan would mint entries that never resolve.
        physical = name.upper()
        # JDE physical columns are ``<2-char table prefix> + <data item>`` (``FRDTAI`` → ``DTAI``).
        # The data item is SHARED across tables, so the dictionary entry is keyed by the stripped item
        # (and queries alias the physical column back to it). Non-JDE: the id is the column itself.
        data_item = physical[2:] if (is_jde and len(physical) > 2) else None
        dd_id = data_item if data_item else physical
        rich = rich_map.get(dd_id) or {}
        # Prefer the per-table JDE DD enrichment (label / format / rule / default); fall back to the
        # DTAI/DSCR label + the SQL-type-inferred format when the rich query isn't available.
        label = rich.get("label") or (dd_map.get(data_item) if data_item else None)
        lookup_params = filter_map.get(dd_id) or {}
        # A column with UDC filter params IS a lookup — default the rule to LOOKUP when the per-table
        # query didn't spell out DD_RULES, so the entry is usable without hand-editing.
        rules = rich.get("rules") or ("LOOKUP" if lookup_params else None)
        items.append({
            "column": name,
            "dd_id": dd_id,
            "exists": dd_id in existing,
            "type": ctype,
            "data_item": data_item,
            "source": "jde" if (rich or label) else "inferred",
            "label": label or None,
            "format": rich.get("format") or _infer_format(ctype),
            "rules": rules,
            "rules_values": rich.get("rules_values"),
            "default": rich.get("default"),
            "justify": rich.get("justify"),
            "size": rich.get("size"),
            "decimals": rich.get("decimals"),
            "lookup_params": lookup_params,
        })

    return {"scope": scope, "dialect": dialect, "jde": is_jde, "items": items}


def entry_from_proposal(item: dict[str, Any]) -> dict[str, Any]:
    """A dictionary entry (the ``DictionaryEntry`` dict) from a scan proposal — the shape the
    Screen Assistant builds client-side: label, format, justify, size, rule and its argument,
    the UDC lookup params. Blank proposals stay out (an entry carries only what is known)."""
    e: dict[str, Any] = {}
    for k in ("label", "format", "rules", "rules_values", "justify"):
        if item.get(k):
            e[k] = item[k]
    if item.get("size") is not None:
        e["size"] = item["size"]
    if item.get("decimals"):
        e["decimals"] = int(item["decimals"])
    if item.get("lookup_params"):
        e["lookup_params"] = dict(item["lookup_params"])
    return e


async def create_entries(
    *, registry: Any, settings: Any, scope: str, sources: list[dict[str, Any]], versions: Any = None,
) -> dict[str, Any]:
    """Scan every source (``{connector, table, schema}`` or ``{connector, query}``) and write the
    entries the dictionary lacks under *scope* (an app, as the assistant files them; ``shared``
    for the top level). The Screen Assistant's Dictionary step, without the review: a JDE source
    gets its data dictionary descriptions, another source the format inferred from the column
    type (the label left for the operator). *versions* (the config history store) snapshots
    the file before the write. Returns ``{created: [ids], scanned: n, skipped: [reasons]}``;
    the caller rebuilds the connectors so the new labels reach every query
    (:func:`create_entries_and_reload` for a request, the job through its ``app_state``)."""
    proposals: dict[str, dict[str, Any]] = {}
    scanned = 0
    skipped: list[str] = []
    for src in sources:
        try:
            body = ScanBody(
                connector=str(src["connector"]), table=src.get("table"), query=src.get("query"),
                db_schema=src.get("schema"), scope=scope,
            )
            r = await propose_entries(body, registry=registry, settings=settings)
        except HTTPException as exc:
            skipped.append(f"{src.get('table') or src.get('query')}: {exc.detail}")
            continue
        scanned += 1
        for it in r["items"]:
            if it["exists"] or it["dd_id"] in proposals:
                continue
            proposals[it["dd_id"]] = entry_from_proposal(it)
    if proposals:
        from liberty.connectors.dictionary import write_dictionary
        path = _dictionary_path(settings)
        ddict = load_dictionary(path).model_dump(exclude_defaults=True)
        section = ddict if scope == "shared" else ddict.setdefault("connectors", {}).setdefault(scope, {})
        entries = section.setdefault("entries", {})
        for k, v in proposals.items():
            entries[k] = v
        if versions is not None:
            try:
                versions.snapshot(path, source="manual")
            except Exception:  # noqa: BLE001 — never fail a save over versioning
                _log.warning("config snapshot failed for %s", path, exc_info=True)
        write_dictionary(path, ddict)
    return {"created": sorted(proposals), "scanned": scanned, "skipped": skipped}


async def create_entries_and_reload(request: Request, *, scope: str, sources: list[dict[str, Any]]) -> dict[str, Any]:
    """:func:`create_entries` for a request, then the connectors rebuilt when anything was written."""
    state = request.app.state
    out = await create_entries(registry=state.connectors, settings=state.settings, scope=scope, sources=sources, versions=getattr(state, "config_versions", None))
    if out["created"]:
        from liberty.runtime import rebuild_runtime
        await rebuild_runtime(request.app, sections={"connectors"})
    return out


def model_sources(model: Any, presets_dir: Path | str | None) -> list[dict[str, Any]]:
    """The tables / queries an explorer model reads: its entities, or — for a model that only
    names its preset (one a preset ships by default) — the preset's tables."""
    out: list[dict[str, Any]] = []
    if model.preset and not model.entities:
        from liberty.presets import find_preset
        preset = find_preset(presets_dir, model.preset) if presets_dir is not None else None
        for t in (preset or {}).get("tables") or []:
            if not isinstance(t, dict) or not t.get("name"):
                continue
            if t.get("query"):
                out.append({"connector": t.get("query_connector") or preset.get("connector") or model.app, "query": t["query"]})
            else:
                out.append({"connector": preset.get("connector") or model.app, "table": t["name"], "schema": t.get("schema")})
        return out
    for e in model.entities.values():
        connector = e.connector or model.app
        if e.table:
            out.append({"connector": connector, "table": e.table, "schema": e.schema_})
        elif e.query:
            out.append({"connector": connector, "query": e.query})
    return out


@router.post("/explorer/{app}/{model}/dictionary", summary="Create the dictionary entries an explorer model lacks")
async def explorer_model_dictionary(app: str, model: str, request: Request, principal: Developer) -> dict[str, Any]:
    """The Explorer page's "create the dictionary entries": every table / query of the model
    scanned, the missing entries written under the app's scope (:func:`create_entries`). The
    model cache is emptied by the rebuild, so the next model fetch shows the labels."""
    m = request.app.state.explorer.get(app, model)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"no explorer model {app}/{model}")
    from liberty.web.protected_guard import refuse_protected_connector
    for conn in sorted({(getattr(e, "connector", None) or app) for e in (getattr(m, "entities", None) or {}).values()} or {app}):
        refuse_protected_connector(request.app.state, conn, f"the scan of {conn!r}", principal)
    cache = getattr(request.app.state, "explorer_cache", None)
    sources = model_sources(m, getattr(cache, "presets_dir", None))
    return await create_entries_and_reload(request, scope=app, sources=sources)
