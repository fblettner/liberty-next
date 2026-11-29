"""``/admin`` — the interfaces studio (Liberty Next → Build → Interfaces, :mod:`liberty.etl.interfaces`): the file
read and saved, an interface previewed (as the studio holds it) and run (as saved), and what the studio offers to pick
from — the pools, a pool's tables, a table's columns. Superuser."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from fastapi import HTTPException, Request, status
from liberty.web.admin._base import Superuser, _drop_none, _snapshot_config, router
from pydantic import BaseModel, ValidationError


def _path(request: Request) -> Path:
    return Path(request.app.state.settings.interfaces.config_path)


def _said(exc: Exception) -> HTTPException:
    """What went wrong in a sentence: a validation error as each field and its reason, else the first line."""
    if isinstance(exc, ValidationError):
        detail = "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg'].removeprefix('Value error, ')}" for e in exc.errors())
    else:
        detail = str(getattr(exc, "orig", exc)).splitlines()[0]
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=detail[:800])


class InterfacesBody(BaseModel):
    interfaces: dict[str, dict[str, Any]]


class OneInterface(BaseModel):
    interface: dict[str, Any] | None = None
    id: str | None = None


@router.get("/config/interfaces/parsed", summary="Get interfaces config")
async def get_interfaces_parsed(request: Request, _: Superuser) -> dict[str, Any]:
    """``{path, interfaces: {<id>: Interface dict}}`` — the file as the studio edits it."""
    from liberty.etl.interfaces import InterfaceError, load_interfaces

    try:
        f = load_interfaces(_path(request))
    except InterfaceError as exc:
        raise _said(exc) from exc
    return {"path": str(_path(request)),
            "interfaces": {k: v.model_dump(exclude_defaults=True, exclude_none=True) for k, v in f.interfaces.items()}}


@router.put("/config/interfaces/parsed", summary="Update interfaces config")
async def put_interfaces_parsed(body: InterfacesBody, request: Request, _: Superuser) -> dict[str, Any]:
    """Validate every interface, then rewrite ``interfaces.toml`` (``tomli-w``: the studio owns the file; the previous
    one is kept in the configuration history)."""
    import tomli_w

    from liberty.etl.interfaces import InterfacesFile

    from liberty.etl.interfaces import InterfaceError, load_interfaces, refuse_owned

    try:
        validated = InterfacesFile.model_validate({"interfaces": _drop_none(body.interfaces)})
    except ValidationError as exc:
        raise _said(exc) from exc
    for name, iface in validated.interfaces.items():          # a table Liberty or an application owns is never dropped
        try:
            refuse_owned(request.app.state.connectors, iface)
        except InterfaceError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"{name}: {exc}") from exc
    path = _path(request)
    try:                                                       # an interface a job runs is not deleted
        before = set(load_interfaces(path).interfaces)
    except Exception:  # noqa: BLE001 — a file that cannot be read: nothing to protect
        before = set()
    users = interface_users(request)
    gone = sorted(i for i in before - set(validated.interfaces) if users.get(i))
    if gone:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="; ".join(
            f"{i} is run by the job(s) {', '.join(j['id'] for j in users[i])}: remove the step first" for i in gone))
    data = {"interfaces": {k: v.model_dump(exclude_defaults=True, exclude_none=True) for k, v in sorted(validated.interfaces.items())}}
    new_text = tomli_w.dumps(data)
    InterfacesFile.model_validate(tomllib.loads(new_text))
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        _snapshot_config(request, path)
    path.write_text(new_text, encoding="utf-8")
    return {"saved": True, "path": str(path)}


def interface_users(request: Request) -> dict[str, list[dict[str, Any]]]:
    """``{interface: [{id, label}]}`` — the jobs whose steps run each interface (jobs.toml as saved)."""
    from liberty.jobs import load_jobs
    from liberty.jobs.schema import StepType

    try:
        jobs = load_jobs(request.app.state.settings.jobs.config_path).jobs()
    except Exception:  # noqa: BLE001 — no jobs file, or one that cannot be read: no job is said to use it
        return {}
    out: dict[str, list[dict[str, Any]]] = {}
    for job in jobs:
        for step in job.steps:
            if step.type == StepType.INTERFACE and step.interface:
                users = out.setdefault(step.interface, [])
                if not any(u["id"] == job.id for u in users):
                    users.append({"id": job.id, "label": job.label})
    return out


@router.get("/interfaces/usages", summary="List the jobs that run each interface")
async def interface_usages(request: Request, _: Superuser) -> dict[str, Any]:
    """``{usages: {interface: [{id, label}]}}``: what the studio names before an interface is deleted."""
    return {"usages": interface_users(request)}


def _interface(request: Request, body: OneInterface) -> tuple[str, Any]:
    from liberty.etl.interfaces import Interface, InterfaceError, load_interfaces

    if body.interface is not None:
        try:
            return body.id or "draft", Interface.model_validate(_drop_none(body.interface))
        except ValidationError as exc:
            raise _said(exc) from exc
    try:
        found = load_interfaces(_path(request)).interfaces.get(body.id or "")
    except InterfaceError as exc:
        raise _said(exc) from exc
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"no interface {body.id!r}")
    return body.id or "", found


@router.post("/interfaces/preview", summary="Preview an interface")
async def preview_interface(body: OneInterface, request: Request, _: Superuser) -> dict[str, Any]:
    """The first rows of the source, transformed — nothing written (the interface as the studio holds it)."""
    from liberty.etl.interfaces import preview

    _name, iface = _interface(request, body)
    try:
        return await preview(request.app.state.connectors, iface)
    except Exception as exc:  # noqa: BLE001 — the rule's or the database's own words
        raise _said(exc) from exc


@router.post("/interfaces/source-columns", summary="List an interface's source columns")
async def interface_source_columns(body: OneInterface, request: Request, _: Superuser) -> dict[str, Any]:
    """``{columns}`` the source gives (the interface as the studio holds it), read without a row."""
    from liberty.etl.interfaces import source_columns

    _name, iface = _interface(request, body)
    try:
        return {"columns": await source_columns(request.app.state.connectors, iface)}
    except Exception as exc:  # noqa: BLE001 — the database's own words
        raise _said(exc) from exc


@router.post("/interfaces/run", summary="Run an interface")
async def run_interface(body: OneInterface, request: Request, principal: Superuser) -> dict[str, Any]:
    """Run a saved interface (``id``) now: ``{read, written, mode, target, seconds}``; all the rows or none."""
    import logging

    from liberty.etl.interfaces import run

    if body.interface is not None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="save the interface, then run it")
    name, iface = _interface(request, body)
    try:
        done = await run(request.app.state.connectors, iface, name=name)
    except Exception as exc:  # noqa: BLE001
        raise _said(exc) from exc
    logging.getLogger(__name__).info("interface %s run by %s", name, principal.username)
    return done


@router.get("/interfaces/pools", summary="List the pools an interface reads or writes")
async def interface_pools(request: Request, _: Superuser) -> dict[str, Any]:
    """The database pools (not the HTTP servers nor the directories), each with its kind of database."""
    pools = request.app.state.connectors.pools
    out = []
    for name in sorted(pools.names()):
        try:
            if pools.is_server(name) or pools.is_directory(name):
                continue
            out.append({"name": name, "dialect": pools.dialect(name)})
        except Exception:  # noqa: BLE001 — a pool that cannot be read is left out
            continue
    return {"pools": out}


@router.get("/interfaces/tables", summary="List a pool's tables")
async def interface_tables(request: Request, _: Superuser, pool: str, schema: str | None = None) -> dict[str, Any]:
    """``{schemas, schema, tables}`` of *pool*. ``schemas``: the pool's own first — its ``#SCHEMA.<KEY>#`` with the
    schema each names (an interface written with one follows the environment, as a query does) —, then every other
    schema of the database. ``tables``: those of *schema* (a token or a name; none given: the connection's own when the
    pool maps no schema, else none until one is picked), each with the label and description a connector on the pool
    gives it."""
    from sqlalchemy import inspect

    from liberty.connectors.introspect import _HIDDEN_SCHEMAS, resolve_schema_token
    from liberty.connectors.sql import SQLConnector

    registry = request.app.state.connectors
    pools = registry.pools
    if pool not in pools.names():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"no pool {pool!r}")
    mapped = pools.schemas(pool)
    tokens = [{"value": f"#SCHEMA.{k}#" if k else "#SCHEMA#", "label": k or "#SCHEMA#", "schema": v}
              for k, v in sorted(mapped.items(), key=lambda kv: kv[0].lower()) if v]
    chosen = (schema or "").strip() or None
    real = resolve_schema_token(chosen, mapped) if chosen else None
    hidden = {h.lower() for h in _HIDDEN_SCHEMAS.get(pools.dialect(pool), set())}

    def walk(c: Any) -> dict[str, Any]:
        ins = inspect(c)
        try:
            names = [n for n in ins.get_schema_names() if n and n.lower() not in hidden]
        except NotImplementedError:
            names = []
        if chosen is None and tokens:
            return {"names": names, "tables": []}
        tables = [{"name": n, "kind": "table"} for n in ins.get_table_names(schema=real)]
        tables += [{"name": n, "kind": "view"} for n in ins.get_view_names(schema=real)]
        return {"names": names, "tables": tables}

    try:
        async with pools.engine(pool).connect() as conn:
            found = await conn.run_sync(walk)
    except Exception as exc:  # noqa: BLE001
        raise _said(exc) from exc
    # what the connectors on this pool say of their tables: the table's name in the database (its structure's, else its
    # own), matched without case
    said: dict[str, dict[str, str]] = {}
    for cname in registry.names():
        conn_ = registry.get(cname)
        if not isinstance(conn_, SQLConnector) or pool not in {conn_.pool_name, *(getattr(conn_.config, "pools", None) or [])}:
            continue
        for td in conn_.config.tables:
            physical = (td.structure.table if td.structure and td.structure.table else td.name).strip().lower()
            if td.label or td.description:
                said.setdefault(physical, {k: v for k, v in (("label", td.label), ("description", td.description)) if v})
    taken = {t["schema"].lower() for t in tokens}
    schemas = [*({**t, "own": True} for t in tokens),
               *({"value": n, "label": n, "schema": n} for n in sorted(found["names"], key=str.lower) if n.lower() not in taken)]
    tables = sorted(({**t, **said.get(t["name"].lower(), {})} for t in found["tables"]), key=lambda t: t["name"].lower())
    return {"schemas": schemas, "schema": chosen, "tables": tables}


@router.get("/interfaces/columns", summary="List a table's columns")
async def interface_columns(request: Request, _: Superuser, pool: str, table: str) -> dict[str, Any]:
    """``{columns: [{name, type}]}`` of *table* (``schema.table``) in *pool*; ``exists`` false when there is none."""
    from liberty.jobs.steps.sql_copy import _introspect_columns

    pools = request.app.state.connectors.pools
    if pool not in pools.names():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"no pool {pool!r}")
    from liberty.connectors.introspect import resolve_schema_token

    schema, _, name = table.rpartition(".")
    schema = resolve_schema_token(schema, pools.schemas(pool)) if schema else schema
    try:
        cols = await _introspect_columns(pools.engine(pool), schema=schema or None, table=name)
    except Exception as exc:  # noqa: BLE001
        raise _said(exc) from exc
    return {"exists": bool(cols), "columns": [{"name": c.name, "type": str(c.type)} for c in cols]}
