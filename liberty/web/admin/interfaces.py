"""``/admin`` — the interfaces studio (Liberty Next → Build → Interfaces, :mod:`liberty.etl.interfaces`): the file
read and saved, an interface previewed (as the studio holds it) and run (as saved), and what the studio offers to pick
from — the pools, a pool's tables, a table's columns. Superuser."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from fastapi import HTTPException, Request, status
from liberty.web.admin._base import Developer, _drop_none, _snapshot_config, router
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
    full: bool = False          # run: a delta interface reads every row this time, its watermark set anew


@router.get("/config/interfaces/parsed", summary="Get interfaces config")
async def get_interfaces_parsed(request: Request, _: Developer) -> dict[str, Any]:
    """``{path, interfaces: {<id>: Interface dict}}`` — the file as the studio edits it."""
    from liberty.etl.interfaces import InterfaceError, load_interfaces

    try:
        f = load_interfaces(_path(request))
    except InterfaceError as exc:
        raise _said(exc) from exc
    return {"path": str(_path(request)),
            "interfaces": {k: v.model_dump(exclude_defaults=True, exclude_none=True) for k, v in f.interfaces.items()}}


@router.put("/config/interfaces/parsed", summary="Update interfaces config")
async def put_interfaces_parsed(body: InterfacesBody, request: Request, _: Developer) -> dict[str, Any]:
    """Validate every interface, then rewrite ``interfaces.toml`` (``tomli-w``: the studio owns the file; the previous
    one is kept in the configuration history)."""
    import tomli_w

    from liberty.etl.interfaces import InterfacesFile

    from liberty.etl.interfaces import InterfaceError, load_interfaces, refuse_owned

    try:
        validated = InterfacesFile.model_validate({"interfaces": _drop_none(body.interfaces)})
    except ValidationError as exc:
        raise _said(exc) from exc
    from liberty.protected import interface_pools
    from liberty.web.protected_guard import refuse_protected

    try:
        on_disk = load_interfaces(_path(request)).interfaces
    except InterfaceError:
        on_disk = {}
    for name, iface in validated.interfaces.items():          # one on Liberty's own pools: a superuser's, unless unchanged
        if on_disk.get(name) != iface:
            refuse_protected(request.app.state, interface_pools(iface), f"interface {name!r}")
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
async def interface_usages(request: Request, _: Developer) -> dict[str, Any]:
    """``{usages: {interface: [{id, label}]}}``: what the studio names before an interface is deleted."""
    return {"usages": interface_users(request)}


def _interface(request: Request, body: OneInterface) -> tuple[str, Any]:
    from liberty.etl.interfaces import Interface, InterfaceError, load_interfaces

    if body.interface is not None:
        try:
            drafted = Interface.model_validate(_drop_none(body.interface))
        except ValidationError as exc:
            raise _said(exc) from exc
        _refuse_protected(request, drafted)
        return body.id or "draft", drafted
    try:
        found = load_interfaces(_path(request)).interfaces.get(body.id or "")
    except InterfaceError as exc:
        raise _said(exc) from exc
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"no interface {body.id!r}")
    _refuse_protected(request, found)
    return body.id or "", found


def _refuse_protected(request: Request, iface: Any) -> None:
    """An interface reading or writing a pool that holds Liberty's own tables: a superuser's (liberty.protected)."""
    from liberty.protected import interface_pools
    from liberty.web.protected_guard import refuse_protected

    refuse_protected(request.app.state, interface_pools(iface), "this interface")


@router.post("/interfaces/preview", summary="Preview an interface")
async def preview_interface(body: OneInterface, request: Request, _: Developer) -> dict[str, Any]:
    """The first rows of the source, transformed — nothing written (the interface as the studio holds it)."""
    from liberty.etl.interfaces import preview

    _name, iface = _interface(request, body)
    try:                                                       # a delta is previewed from its watermark (its saved name)
        return await preview(request.app.state.connectors, iface, name=body.id or "")
    except Exception as exc:  # noqa: BLE001 — the rule's or the database's own words
        raise _said(exc) from exc


@router.post("/interfaces/source-columns", summary="List an interface's source columns")
async def interface_source_columns(body: OneInterface, request: Request, _: Developer) -> dict[str, Any]:
    """``{columns}`` the source gives (the interface as the studio holds it), read without a row."""
    from liberty.etl.interfaces import source_columns

    _name, iface = _interface(request, body)
    try:
        return {"columns": await source_columns(request.app.state.connectors, iface)}
    except Exception as exc:  # noqa: BLE001 — the database's own words
        raise _said(exc) from exc


@router.post("/interfaces/run", summary="Run an interface")
async def run_interface(body: OneInterface, request: Request, principal: Developer) -> dict[str, Any]:
    """Run a saved interface (``id``) now: ``{read, written, mode, target, seconds, load, since}``; all the rows or
    none. ``full``: a delta interface reads every row this time and its watermark is set anew."""
    import logging

    from liberty.etl.interfaces import run

    if body.interface is not None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="save the interface, then run it")
    name, iface = _interface(request, body)
    try:
        done = await run(request.app.state.connectors, iface, name=name, full=body.full)
    except Exception as exc:  # noqa: BLE001
        raise _said(exc) from exc
    logging.getLogger(__name__).info("interface %s run by %s%s", name, principal.username, " (full)" if body.full else "")
    return done


@router.get("/interfaces/marks", summary="List the delta interfaces' watermarks")
async def interface_marks(request: Request, _: Developer) -> dict[str, Any]:
    """``{marks: {interface: {mark, load, read, written, at}}}`` — for each interface read in delta, the start of its
    last successful run (what the next one reads from, less its overlap) and what that run did; ``problem`` when the
    store cannot be read."""
    from liberty.etl.marks import MarkStore

    try:
        found = await MarkStore.of(request.app.state.connectors).all()
    except Exception as exc:  # noqa: BLE001 — no store: no watermark to show, said
        return {"marks": {}, "problem": str(getattr(exc, "orig", exc)).splitlines()[0][:300]}
    return {"marks": {k: {f: (v.isoformat(sep=" ") if hasattr(v, "isoformat") else v) for f, v in m.items()} for k, m in found.items()}}


@router.get("/interfaces/environments", summary="List the connectors with several environments")
async def interface_environments(request: Request, _: Developer) -> dict[str, Any]:
    """``{connectors: [{name, own, environments}]}``: each connector that runs on more than one pool — what
    ``#ENVIRONMENT.<connector>#`` stands for: the environment picked for a preview or a run (sent as
    ``X-Liberty-Pool``) when it is one of them, else ``own``."""
    registry = request.app.state.connectors
    out: list[dict[str, Any]] = []
    for name in sorted(registry.names()):
        try:
            conn = registry.get(name)
        except Exception:  # noqa: BLE001 — a connector that cannot be read is left out
            continue
        own = str(getattr(getattr(conn, "config", None), "pool", None) or "")
        pools = sorted({*(getattr(conn, "allowed_pools", None) or ()), *(getattr(conn, "governed_pools", None) or ())} - {""})
        if own and len(pools) > 1:
            out.append({"name": name, "own": own, "environments": pools})
    return {"connectors": out}


@router.get("/interfaces/pools", summary="List the pools an interface reads or writes")
async def interface_pools(request: Request, _: Developer) -> dict[str, Any]:
    """The database pools (not the HTTP servers nor the directories), each with its kind of database and its database
    links (``#DBLINK.<KEY>#`` → ``@LINK``: a source table read through one)."""
    from liberty.web.protected_guard import visible_pools

    pools = request.app.state.connectors.pools
    out = []
    for name in visible_pools(request.app.state, sorted(pools.names())):   # not Liberty's own, but for a superuser
        try:
            if pools.is_server(name) or pools.is_directory(name):
                continue
            out.append({"name": name, "dialect": pools.dialect(name), "dblinks": pools.dblinks(name)})
        except Exception:  # noqa: BLE001 — a pool that cannot be read is left out
            continue
    return {"pools": out}


@router.get("/interfaces/tables", summary="List a pool's tables")
async def interface_tables(request: Request, _: Developer, pool: str, schema: str | None = None) -> dict[str, Any]:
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
    from liberty.web.protected_guard import refuse_protected
    refuse_protected(request.app.state, [pool], "the tables")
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


def column_labels(registry: Any, pool: str, names: list[str], language: str | None, app: str | None = None,
                  screens: Any = None) -> dict[str, str]:
    """``{column: label}`` for the columns of a table of *pool*, from the dictionary — as the Explorer resolves them
    (:func:`liberty.explorer.model.resolve_dictionary`): the entry named like the column, else on a ``dd_prefix``
    connector like the column minus its prefix (``ABALPH`` → ``ALPH``); *app*'s section first, then the section of
    each SQL connector that reads *pool*, then the section of each application whose screens read one of those
    connectors (*screens*: the ScreensFile — a JD Edwards item is filed under the application, ``nomajde``, the way its
    screens look it up). A column the dictionary does not know has no label."""
    from liberty.connectors.sql import Column, SQLConnector
    from liberty.explorer.model import resolve_dictionary

    dictionary = getattr(registry, "dictionary", None)
    if dictionary is None or not names:
        return {}
    readers = [c for c in (registry.get(n) for n in registry.names())
               if isinstance(c, SQLConnector) and pool in getattr(c, "allowed_pools", ())]
    # the connectors with a data-item prefix first: a JD Edwards column is known by its item
    readers.sort(key=lambda c: (-int(getattr(c.config, "dd_prefix", 0) or 0), c.name))
    cols = [Column(name=n) for n in names]
    for conn in readers or [None]:
        prefix = int(getattr(conn.config, "dd_prefix", 0) or 0) if conn is not None else 0
        resolve_dictionary(cols, dictionary, app or (conn.name if conn else None), prefix, language,
                           fallback=conn.name if conn is not None else None)
        if conn is None or screens is None:
            continue
        # the applications whose screens read this connector, by name (the order of the catalogue)
        users = [a for a, by_id in getattr(screens, "screens", {}).items() if a != app and any(s.connector == conn.name for s in by_id.values())]
        for user in sorted(users):
            resolve_dictionary(cols, dictionary, user, prefix, language)
    return {c.name: c.label for c in cols if c.label}


@router.get("/interfaces/columns", summary="List a table's columns")
async def interface_columns(request: Request, _: Developer, pool: str, table: str, app: str | None = None) -> dict[str, Any]:
    """``{columns: [{name, type, label?}]}`` of *table* (``schema.table``) in *pool*; ``exists`` false when there is none.
    ``label`` = the column's label in the dictionary (:func:`column_labels`; *app* = the interface's application)."""
    from liberty.jobs.steps.sql_copy import _introspect_columns

    pools = request.app.state.connectors.pools
    if pool not in pools.names():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"no pool {pool!r}")
    from liberty.connectors.introspect import resolve_schema_token
    from liberty.web.protected_guard import refuse_protected

    refuse_protected(request.app.state, [pool], "the columns")
    schema, _, name = table.rpartition(".")
    schema = resolve_schema_token(schema, pools.schemas(pool)) if schema else schema
    try:
        cols = await _introspect_columns(pools.engine(pool), schema=schema or None, table=name)
    except Exception as exc:  # noqa: BLE001
        raise _said(exc) from exc
    from liberty.web.deps import request_language

    labels = column_labels(request.app.state.connectors, pool, [c.name for c in cols], request_language(request), app,
                           getattr(request.app.state, "screens", None))
    return {"exists": bool(cols), "columns": [{"name": c.name, "type": str(c.type), **({"label": labels[c.name]} if c.name in labels else {})}
                                              for c in cols]}
