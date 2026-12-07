"""``/admin`` — delete with dependencies (split from ``liberty/web/admin.py``)."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

import tomlkit
from fastapi import HTTPException, Request, status
from liberty.web.admin._base import Developer, _snapshot_all_config, _snapshot_config, router
from liberty.web.admin.bundles import reload_connectors
from pydantic import BaseModel, ValidationError

from liberty.charts.config import parse_charts
from liberty.config import (
    substitute_env,
)
from liberty.connectors.config import (
    ConnectorsFile,
)
from liberty.dashboards.config import parse_dashboards
from liberty.screens.config import parse_screens
from liberty.web.delete_with_deps import Seed as DeleteSeed
from liberty.web.delete_with_deps import plan_delete_with_deps

# ── Delete with dependencies ────────────────────────────────────────────────────────────────
# Mirror of clone-with-deps: destructive. Two endpoints — a PREVIEW one (returns the plan
# so the operator sees what'll happen before confirming) + an APPLY one (executes). The
# planner is in liberty/web/delete_with_deps.py; it only marks queries as deletable when
# every reference to them comes back from the entity being deleted.


class DeleteWithDepsBody(BaseModel):
    kind: str                               # 'screen' | 'chart' | 'dashboard'
    name: str
    scope: str | None = None
    options: dict[str, bool] = {}           # {delete_queries: bool}


@router.post("/delete-with-deps/preview", summary="Preview delete-with-deps")
async def delete_with_deps_preview(body: DeleteWithDepsBody, request: Request, _: Developer) -> dict[str, Any]:
    """Compute (without applying) the deletion plan: which queries are safely orphaned by
    deleting *body.name* and which would be preserved (still referenced by other entities).
    The frontend uses this to show the operator a preview before they confirm."""
    if body.kind not in ("screen", "chart", "dashboard"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            detail=f"delete-with-deps doesn't support kind {body.kind!r}")
    plan = plan_delete_with_deps(
        request.app.state,
        seed=DeleteSeed(kind=body.kind, name=body.name, scope=body.scope),
        options=body.options,
    )
    return plan.to_dict()


@router.post("/delete-with-deps", summary="Delete entity with dependencies")
async def delete_with_deps_endpoint(body: DeleteWithDepsBody, request: Request, _: Developer) -> dict[str, object]:
    """Delete *body.name* (a screen / chart / dashboard) and — when
    ``options.delete_queries`` is set — every query exclusively used by it. Queries
    referenced by other entities are PRESERVED + listed in the response.

    Order matters: the seed entity is removed FIRST (so its refs to the soon-to-be-
    deleted queries are gone), then the queries themselves. Hot-reload sees consistent
    state at each step. The final ``/admin/reload`` stitches the live registries."""
    _snapshot_all_config(request)  # cross-file mutation — snapshot all config first
    if body.kind not in ("screen", "chart", "dashboard"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            detail=f"delete-with-deps doesn't support kind {body.kind!r}")
    seed = DeleteSeed(kind=body.kind, name=body.name, scope=body.scope)
    plan = plan_delete_with_deps(request.app.state, seed=seed, options=body.options)
    summaries: list[str] = []
    # Pass 1 — delete the seed entity. References from the seed to the soon-to-be-
    # deleted queries vanish at this step, so the connector reload (pass 2) doesn't
    # see broken refs even if hot-reload fires mid-flight.
    if body.kind == "screen":
        await _delete_screen(request, body.scope, body.name)
        summaries.append(f"deleted screen {body.scope}.{body.name}")
    elif body.kind == "chart":
        await _delete_chart(request, body.scope, body.name)
        summaries.append(f"deleted chart {body.scope}.{body.name}")
    elif body.kind == "dashboard":
        await _delete_dashboard(request, body.scope, body.name)
        summaries.append(f"deleted dashboard {body.scope or '_'}.{body.name}")
    # Pass 2 — delete each safe query (grouped by connector for one PUT per connector).
    by_conn: dict[str, list[str]] = {}
    for conn, qname in plan.delete_queries:
        by_conn.setdefault(conn, []).append(qname)
    for conn, qnames in by_conn.items():
        await _delete_connector_queries(request, conn, qnames)
        summaries.append(f"deleted {len(qnames)} quer{'y' if len(qnames) == 1 else 'ies'} on {conn}")
    await reload_connectors(request, _)  # type: ignore[arg-type]
    return {
        "deleted": True,
        "summary": "; ".join(summaries),
        "plan": plan.to_dict(),
    }


def _delete_entry(request: Request, path: Path, root: str, scope: str, key: str, validate: Any) -> None:
    """Remove ``[<root>.<scope>.<key>]`` from the file at *path* AS IT IS WRITTEN (tomllib + tomli_w — the big
    files' rule), then check what is left with *validate* (the file's own parse) before writing. Never through the
    loaded model: dumped back, a value equal to its default goes (a widget's ``type`` — the discriminator — with it)
    and the file no longer reads, or every default is written out (a screen)."""
    import copy

    import tomli_w

    raw = tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    by_scope = raw.get(root)
    bucket = by_scope.get(scope) if isinstance(by_scope, dict) else None
    if not isinstance(bucket, dict) or key not in bucket:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"{root[:-1]} {scope}.{key} not found")
    del bucket[key]
    if not bucket:
        del by_scope[scope]
    try:
        validate(copy.deepcopy(raw))                    # the parse fills ids / scopes in: the file keeps what it had
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"delete leaves {root} invalid: {exc}") from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    _snapshot_config(request, path)
    path.write_text(tomli_w.dumps(raw), encoding="utf-8")


async def _delete_screen(request: Request, app: str | None, screen_id: str) -> None:
    """Remove ``[screens.<app>.<screen_id>]`` from screens.toml. Validates the resulting
    file before writing — bails with 422 if the delete would leave dangling refs the
    Pydantic validator catches."""
    if not app:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="screen delete needs an app scope")
    _delete_entry(request, Path(request.app.state.settings.screens.config_path), "screens", app, screen_id, parse_screens)


async def _delete_chart(request: Request, scope: str | None, chart_id: str) -> None:
    """Remove ``[charts.<scope>.<chart_id>]`` from charts.toml."""
    if not scope:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="chart delete needs a scope")
    _delete_entry(request, Path(request.app.state.settings.charts.config_path), "charts", scope, chart_id, parse_charts)


async def _delete_dashboard(request: Request, scope: str | None, dashboard_id: str) -> None:
    """Remove ``[dashboards.<scope>.<dashboard_id>]`` from dashboards.toml."""
    _delete_entry(request, Path(request.app.state.settings.dashboards.config_path), "dashboards", scope or "_",
                  dashboard_id, parse_dashboards)


async def _delete_connector_queries(request: Request, connector: str, query_names: list[str]) -> None:
    """Remove *query_names* from ``[connectors.<connector>]`` via tomlkit so other connectors /
    comments in connectors.toml round-trip untouched.

    *query_names* are flat synthesised names, so a name is matched against all four sections:
    a custom ``queries`` / ``sequences`` / ``lookups`` entry is dropped by name, and a table
    slot (``<base>_<crud>``) is removed from its :class:`TableDef` — a table left with no
    slots is dropped entirely (an operator deleting every CRUD op of a table means to remove
    the table)."""
    path = Path(request.app.state.settings.connectors.config_path)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    doc = tomlkit.parse(text) if text.strip() else tomlkit.document()
    connectors_tbl = doc.get("connectors")
    if connectors_tbl is None or connector not in connectors_tbl:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"connector {connector!r} not found")
    conn_tbl = connectors_tbl[connector]
    to_drop = set(query_names)
    # Flat sections — drop standalone entries by name.
    for section in ("queries", "sequences", "lookups"):
        lst = conn_tbl.get(section)
        if isinstance(lst, list):
            conn_tbl[section] = [q for q in lst if not (isinstance(q, dict) and q.get("name") in to_drop)]
    # Tables — drop the matching ``<base>_<crud>`` slot off each table; remove a table that's
    # left with no slots at all.
    tables = conn_tbl.get("tables")
    if isinstance(tables, list):
        kept_tables = []
        for t in tables:
            if not isinstance(t, dict):
                kept_tables.append(t)
                continue
            base = t.get("name")
            for crud in ("get", "put", "post", "delete"):
                if f"{base}_{crud}" in to_drop:
                    t.pop(crud, None)
            if any(crud in t for crud in ("get", "put", "post", "delete")):
                kept_tables.append(t)
        conn_tbl["tables"] = kept_tables
    # Re-validate the connector after the drops — refuses to write a connector that's now
    # invalid (e.g. a sequence config that pointed at one of the deleted queries).
    try:
        # Re-load the file with the dropped queries and validate the connector.
        normalised = tomllib.loads(tomlkit.dumps(doc))
        cfg = ConnectorsFile.model_validate(substitute_env(normalised))
        if connector not in cfg.connectors:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                detail=f"connector {connector!r} disappeared from validation")
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail=f"delete leaves connector {connector!r} invalid: {exc}") from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    _snapshot_config(request, path)
    path.write_text(tomlkit.dumps(doc), encoding="utf-8")


def edit_endpoint_as_written(request: Request, connector: str, name: str,
                             change: Any) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """The endpoint *name* of the API connector *connector* changed — ``change(endpoint)`` returns the new one, or
    ``None`` to remove it — in ``connectors.toml`` AS IT IS WRITTEN: *change* is given the endpoint as the file has it
    (its ``${VAR}`` references unresolved), and only that endpoint is rewritten, through ``tomlkit`` (connectors.toml is
    hand-edited: the other connectors, the pools, the comments stay as they are). The endpoint, then the whole file, are
    validated before anything is written; the file is snapshotted first. Returns ``(before, after)``. Does not reload."""
    import copy

    from liberty.connectors.config import EndpointDef, parse_connectors

    path = Path(request.app.state.settings.connectors.config_path)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    raw = tomllib.loads(text) if text.strip() else {}
    conn = (raw.get("connectors") or {}).get(connector)
    if not isinstance(conn, dict):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"connector {connector!r} not found")
    if conn.get("type") != "api":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"connector {connector!r} is not an API connector")
    endpoints = conn.get("endpoints") or []
    at = next((i for i, e in enumerate(endpoints) if isinstance(e, dict) and e.get("name") == name), None)
    if at is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"no endpoint {connector}.{name}")
    before = endpoints[at]
    after = change(copy.deepcopy(before))
    if after is not None:
        if after.get("name") != name:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="an endpoint's name is not changed here")
        try:
            EndpointDef.model_validate(substitute_env(copy.deepcopy(after)))
        except ValidationError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"the endpoint {connector}.{name} would not be valid: {exc}") from exc
    if after == before:
        return before, after                                 # already so: nothing written
    doc = tomlkit.parse(text)
    written = doc["connectors"][connector]["endpoints"]       # type: ignore[index]  — read above through tomllib
    j = next(i for i, e in enumerate(written) if isinstance(e, dict) and e.get("name") == name)
    if after is None:
        del written[j]
    else:
        _update_as_written(written[j], before, after)
    new_text = tomlkit.dumps(doc)
    try:
        reread = tomllib.loads(new_text)
        parse_connectors(copy.deepcopy(reread))
    except (ValidationError, ValueError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"connectors.toml would not be valid: {exc}") from exc
    now = [e for e in reread["connectors"][connector].get("endpoints") or [] if e.get("name") == name]
    if now != ([] if after is None else [after]):            # what is written reads back as meant, or nothing is written
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"the endpoint {connector}.{name} did not write as meant: nothing saved")
    path.parent.mkdir(parents=True, exist_ok=True)
    _snapshot_config(request, path)
    path.write_text(new_text, encoding="utf-8")
    return before, after


def _delete_endpoint(request: Request, connector: str, name: str) -> dict[str, Any]:
    """Remove the endpoint *name* from the API connector *connector* (:func:`edit_endpoint_as_written`): what it was."""
    before, _after = edit_endpoint_as_written(request, connector, name, lambda _e: None)
    return before


def _like(old: Any, value: Any) -> Any:
    """*value* written as *old* was: a list that was an inline array stays one (its records as inline tables)."""
    if isinstance(value, list) and isinstance(old, tomlkit.items.Array):
        arr = tomlkit.array()
        arr.multiline(bool(value))
        for v in value:
            if isinstance(v, dict):
                t = tomlkit.inline_table()
                t.update(v)
                arr.append(t)
            else:
                arr.append(v)
        return arr
    return value


def _update_as_written(table: Any, before: dict[str, Any], after: dict[str, Any]) -> None:
    """The tomlkit *table* (which reads as *before*) made to read as *after*, touching only what differs: an unchanged
    key keeps its formatting, a changed sub-table is updated the same way."""
    for key in list(before):
        if key not in after:
            del table[key]
    for key, value in after.items():
        if key in before and before[key] == value:
            continue
        old = table.get(key) if key in before else None
        if isinstance(value, dict) and isinstance(before.get(key), dict) and isinstance(old, (tomlkit.items.Table, tomlkit.items.InlineTable)):
            _update_as_written(old, before[key], value)
            continue
        table[key] = _like(old, value)
