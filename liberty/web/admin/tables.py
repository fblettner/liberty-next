"""``/admin`` — the tables an application owns, declared in its connector (``TableDef.structure``): what applying the
declaration would do, applying it, and reading an existing table as a declaration (:mod:`liberty.connectors.ddl`).
The declaration comes as the editor holds it (saved or not); applying changes the database, never the configuration."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request, status
from liberty.web.admin._base import Developer, router
from pydantic import BaseModel, Field, ValidationError

from liberty.connectors.config import TableDef


class TableBody(BaseModel):
    connector: str
    table: dict[str, Any]
    pool: str | None = None


class ReadTableBody(BaseModel):
    connector: str = ""              # empty: the table is read on *pool* itself (a pool no connector uses yet)
    name: str
    schema_: str | None = Field(default=None, alias="schema")
    pool: str | None = None

    model_config = {"populate_by_name": True}


def _engine(request: Request, connector: str, pool: str | None) -> Any:
    from liberty.connectors.sql import SQLConnector

    registry = request.app.state.connectors
    try:
        conn = registry.get(connector)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"no connector {connector!r}") from exc
    if not isinstance(conn, SQLConnector):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"{connector!r} is not a database connector")
    target = pool or conn.pool_name
    if target not in conn.allowed_pools:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"{target!r} is not one of {connector}'s databases")
    from liberty.web.protected_guard import refuse_protected
    refuse_protected(request.app.state, [target], f"a table of {connector!r}")   # Liberty's own tables: a superuser's
    return registry.pools.engine(target)


def _declared(body: TableBody) -> TableDef:
    try:
        td = TableDef.model_validate(body.table)
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"invalid table: {exc}") from exc
    if td.structure is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"table {td.name!r} declares no structure")
    return td


async def _run(fn: Any, *args: Any) -> dict[str, Any]:
    from liberty.connectors.ddl import DdlError

    try:
        return await fn(*args)
    except DdlError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — the database's own words
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(getattr(exc, "orig", exc)).splitlines()[0][:400]) from exc


@router.post("/config/tables/plan", summary="Preview a table's changes")
async def plan_table(body: TableBody, request: Request, _: Developer) -> dict[str, Any]:
    """What applying the declared structure would do on the connector's database: ``{table, exists, statements,
    refused, kept}``. Reads only."""
    from liberty.connectors import ddl

    return await _run(ddl.plan, _engine(request, body.connector, body.pool), _declared(body))


@router.post("/config/tables/apply", summary="Apply a table's structure")
async def apply_table(body: TableBody, request: Request, principal: Developer) -> dict[str, Any]:
    """Create or complete the table as declared, in one transaction (the refused changes are not made, and said)."""
    import logging

    from liberty.connectors import ddl

    done = await _run(ddl.apply, _engine(request, body.connector, body.pool), _declared(body))
    logging.getLogger(__name__).info("table %s on %s: %d statement(s) applied by %s", done["table"], body.connector,
                                     len(done["statements"]), principal.username)
    return done


@router.post("/config/tables/read", summary="Read a table's structure")
async def read_table(body: ReadTableBody, request: Request, _: Developer) -> dict[str, Any]:
    """An existing table of the connector's database as a declaration: ``{table, schema?, columns, indexes}``. Without a
    connector, the table of *pool* (an application being made, its connector not there yet)."""
    from liberty.connectors import ddl

    schema = body.schema_
    if body.connector:
        engine = _engine(request, body.connector, body.pool)
    else:
        from liberty.connectors.introspect import resolve_schema_token

        pools = request.app.state.connectors.pools
        if not body.pool or not pools.has(body.pool):
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"no pool {body.pool!r}")
        from liberty.web.protected_guard import refuse_protected
        refuse_protected(request.app.state, [body.pool], "a table")
        engine = pools.engine(body.pool)
        schema = resolve_schema_token(schema, pools.schemas(body.pool)) if schema else None   # a #SCHEMA.<KEY># of the pool
    return await _run(ddl.structure_from_database, engine, body.name, schema)


@router.post("/config/tables/load", summary="Load a file into a table")
async def load_table_file(request: Request, principal: Developer) -> dict[str, Any]:
    """Seed data: a spreadsheet (xlsx) or a delimited file (csv / txt) loaded into a table of the connector's database
    (:mod:`liberty.connectors.seed`) — form fields ``connector``, ``table``, ``schema``, ``pool``, ``replace``
    (``true`` empties the table first), ``sheet``, and the ``file``. One transaction: all the rows or none."""
    import logging
    import tempfile
    from pathlib import Path

    from liberty.connectors.seed import SeedError, load_file

    async with request.form() as form:                  # the uploaded file closed once read
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="no file")
        name = Path(str(getattr(upload, "filename", "") or "data.csv")).name
        if Path(name).suffix.lower() not in (".xlsx", ".xlsm", ".csv", ".txt", ".tsv"):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="a spreadsheet (.xlsx) or a delimited file (.csv, .txt, .tsv)")
        content = await upload.read()
        form = {k: v for k, v in form.items() if isinstance(v, str)}
    engine = _engine(request, str(form.get("connector") or ""), str(form.get("pool") or "") or None)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / name
        path.write_bytes(content)
        try:
            done = await load_file(engine, table=str(form.get("table") or ""), schema=str(form.get("schema") or "") or None, path=path,
                                   replace=str(form.get("replace") or "").lower() in ("1", "true", "yes"),
                                   sheet=str(form.get("sheet") or "") or None)
        except SeedError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 — the database's own words
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(getattr(exc, "orig", exc)).splitlines()[0][:400]) from exc
    logging.getLogger(__name__).info("table %s on %s: %d row(s) loaded from %s by %s", form.get("table"), form.get("connector"),
                                     done["rows"], name, principal.username)
    return done


@router.get("/config/tables/owned", summary="List the tables an application owns")
async def owned_tables_route(request: Request, _: Developer, connector: str) -> dict[str, Any]:
    """``{app, tables}``: the tables the application owning *connector*'s database declares in its models (shown in the
    Structure stage, read-only — its upgrade changes them), by name in lower case."""
    from liberty.app_schemas import owned_tables

    return owned_tables(request.app.state.connectors, connector)
