"""The applications' environments (:mod:`liberty.environments`), set up from one form: ``GET /admin/environments``
lists, per application that ships its model, what an environment is made of and the environments set up (each part's
pool: its address without secret, its user, whether a password / key is set); ``PUT /admin/environments/{app}`` adds
or updates one — its pools written where the Pools editor writes them (secrets encrypted), bound to the application's
connectors in connectors.toml (the database added to the SQL connectors' pools, each server a target of the API
connectors) —; ``DELETE /admin/environments/{app}/{name}`` unbinds one (its pools removed when asked). Each change is
snapshotted (config history) and the runtime rebuilt. Superuser only.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Annotated, Any

import tomlkit
from fastapi import HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from liberty.connectors.config import load_connectors_file, parse_connectors, read_raw_pools
from liberty.environments import EnvModel, describe_pool, environments, load_model, models, plan, unbind_plan
from liberty.licensing import offered
from liberty.web.admin._base import Developer, Superuser, _snapshot_config, router
from liberty.web.admin.builders import save_pool_tables
from liberty.web.deps import request_language


def _cfg(request: Request) -> Any:
    s = request.app.state.settings.connectors
    return load_connectors_file(Path(s.config_path), pools_path=s.pools_path)


def _model(app: str) -> EnvModel:
    m = load_model(app)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"application {app!r} ships no environment model (plugins/{app}/environment.toml)")
    return m


def _describe(app: str, m: EnvModel, cfg: Any, lang: str | None) -> dict[str, Any]:
    t = m.l.get((lang or "").split("-")[0].lower()) or {}
    parts = []
    for p in m.parts:
        label, help_ = p.text(lang)
        parts.append({"id": p.id, "kind": p.kind, "label": label, "help": help_, "pool": p.pool, "connectors": p.connectors, "main": p is m.main,
                      "account": p.account, "signing_key": p.signing_key, "dialects": p.dialects,
                      "missing": [c for c in p.connectors if c not in cfg.connectors]})
    envs = [{"name": e["name"], "main_pool": e["main_pool"], "parts": {pid: describe_pool(cfg, pool) or {"pool": pool, "missing": True}
                                                                          for pid, pool in e["parts"].items()}}
            for e in environments(m, cfg)]
    return {"app": app, "label": t.get("label") or m.label, "single": m.single, "parts": parts, "environments": envs}


@router.get("/environments/{app}", summary="One application's environments")
async def get_environments(app: str, request: Request, _: Developer) -> dict[str, Any]:
    """What one environment of *app* is made of and the ones set up (404 when it ships no model or is not offered)."""
    connectors = getattr(request.app.state, "connectors", None)
    if not offered(connectors, app):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"application {app!r} is not offered by the licence")
    return _describe(app, _model(app), _cfg(request), request_language(request))


@router.get("/environments", summary="List the applications' environments")
async def list_environments(request: Request, _: Developer) -> dict[str, Any]:
    """Per application shipping an environment model (and offered by the licence): its parts and its environments."""
    cfg, lang = _cfg(request), request_language(request)
    connectors = getattr(request.app.state, "connectors", None)
    return {"applications": [_describe(app, m, cfg, lang) for app, m in models().items() if offered(connectors, app)]}


class PartValues(BaseModel):
    """A part's pool as the form sets it — either the whole pool as the Pools editor edits it (*pool*: its URL,
    schemas, database links, tuning, options…), or its address with a password / token, a signing key, the TLS check.
    A password, token or signing key left blank keeps the one set."""

    url: str = ""
    password: str | None = None
    signing_key: str | None = None
    verify_ssl: bool | None = None
    pool: dict[str, Any] | None = None


class EnvironmentBody(BaseModel):
    name: str = Field(default="", description="The environment's name ('' = the application's first one); its pools are <pool>_<name>.")
    parts: dict[str, PartValues]


def _edit_connectors(request: Request, changes: dict[str, dict[str, Any]], all_pools: dict[str, Any]) -> None:
    """Apply binding *changes* to connectors.toml (tomlkit: comments kept), checked as the runtime reads it first."""
    if not changes:
        return
    path = Path(request.app.state.settings.connectors.config_path)
    doc = tomlkit.parse(path.read_text(encoding="utf-8"))
    conns = doc["connectors"]
    for cname, ch in changes.items():
        c = conns[cname]
        if "pool" in ch:
            c["pool"] = ch["pool"]
        if "server" in ch:
            c["server"] = ch["server"]
        if "add_pool" in ch:
            arr = c.get("pools")
            if arr is None:
                c["pools"] = [ch["add_pool"]]
            elif ch["add_pool"] not in arr:
                arr.append(ch["add_pool"])
        if "remove_pool" in ch and c.get("pools") is not None:
            c["pools"] = [p for p in c["pools"] if p != ch["remove_pool"]]
        if "target" in ch:
            key, server = ch["target"]
            targets = c.get("targets")
            if targets is None:
                targets = tomlkit.table(is_super_table=True)
                c["targets"] = targets
            t = tomlkit.table()
            t["server"] = server
            targets[key] = t
        if "remove_target" in ch and c.get("targets") is not None and ch["remove_target"] in c["targets"]:
            del c["targets"][ch["remove_target"]]
    text = tomlkit.dumps(doc)
    data = tomllib.loads(text)
    data["pools"] = {**(data.get("pools") or {}), **all_pools}
    try:
        parse_connectors(data)
    except Exception as exc:  # noqa: BLE001 — a binding the runtime would refuse is not written
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"the connectors would not load: {exc}") from exc
    _snapshot_config(request, path)
    path.write_text(text, encoding="utf-8")


async def _reload(request: Request) -> None:
    from liberty.runtime import rebuild_runtime

    await rebuild_runtime(request.app)


@router.put("/environments/{app}", summary="Add or update an environment")
async def put_environment(app: str, body: EnvironmentBody, request: Request, _: Superuser) -> dict[str, Any]:
    """Write the environment's pools and bind them to the application's connectors, then reload. A part's password /
    token / signing key left blank keeps the one its pool has."""
    m = _model(app)
    cfg = _cfg(request)
    try:
        p = plan(m, body.name.strip(), cfg)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    unknown = sorted(set(body.parts) - {x.id for x in m.parts})
    missing = sorted({x.id for x in m.parts} - set(body.parts))
    if unknown or missing:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"parts: {', '.join(missing)} missing{'; ' + ', '.join(unknown) + ' unknown' if unknown else ''}")
    settings = request.app.state.settings.connectors
    raw = {**read_raw_pools(settings.config_path), **read_raw_pools(settings.pools_path)}
    pools: dict[str, dict[str, Any]] = {}
    for part in m.parts:
        v, name = body.parts[part.id], p["pools"][part.id]
        stored = dict(raw.get(name) or {})
        if v.pool is not None:                                  # the whole pool, as the Pools editor edits it
            pool = {k: val for k, val in v.pool.items() if val is not None}
            for secret in ("password", "signing_key"):          # blank: the one stored stays
                if not pool.get(secret):
                    pool.pop(secret, None)
                    if stored.get(secret):
                        pool[secret] = stored[secret]
        else:
            pool = stored
            pool["url"] = v.url.strip()
            if v.password:
                pool["password"] = v.password
            if part.signing_key and v.signing_key:
                pool["signing_key"] = v.signing_key
            if part.kind == "server" and v.verify_ssl is not None:
                pool["verify_ssl"] = v.verify_ssl
        if not str(pool.get("url") or "").strip():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"{part.label}: an address")
        pools[name] = pool
    save_pool_tables(request, pools)
    _edit_connectors(request, p["connectors"], {**raw, **pools})
    await _reload(request)
    return {"saved": True, "environment": p["key"], "pools": p["pools"], "bound": sorted(p["connectors"])}


@router.delete("/environments/{app}/{name}", summary="Remove an environment")
async def delete_environment(app: str, name: str, request: Request, _: Superuser,
                             drop_pools: Annotated[bool, Query(description="Remove its pools too")] = False) -> dict[str, Any]:
    """Unbind the environment *name* from the application's connectors (never the first one); its pools removed when
    asked. Then reload."""
    m = _model(app)
    cfg = _cfg(request)
    try:
        p = unbind_plan(m, name.strip(), cfg)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    settings = request.app.state.settings.connectors
    raw = {**read_raw_pools(settings.config_path), **read_raw_pools(settings.pools_path)}
    _edit_connectors(request, p["connectors"], raw)
    if drop_pools:
        save_pool_tables(request, {}, remove=tuple(p["pools"].values()))
    await _reload(request)
    return {"removed": True, "environment": p["key"], "unbound": sorted(p["connectors"]), "pools_removed": drop_pools}
