"""Liberty → New application: the base of an application made from the page — its pool (when it is a new one), its SQL
connector and its menu (empty, with its folders) — written in one pass, each file kept in the configuration history
first, then the configuration reloaded — and its folder ``plugins/<app>`` (manifest, catalogue, Python package, pages:
:func:`liberty.app_package.new_application_folder`), so it is a package from its first day. The page then adds the tables, screens and menu entries through the routes that
already do it (``/admin/config/tables/apply``, ``/admin/assistant/scaffold``) and the roles through the Access API.

TOML as everywhere: the pool through :func:`~liberty.web.admin.builders.save_pool_tables` (its secrets encrypted,
tomlkit), the connector into connectors.toml with tomlkit (its comments kept), the menu into menus.toml with tomllib +
tomli_w (a big file). Superuser."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import tomli_w
import tomlkit
from fastapi import HTTPException, Request, status
from pydantic import BaseModel, Field, ValidationError

from liberty.config import substitute_env
from liberty.connectors.config import PoolConfig, load_connectors_file
from liberty.menus.config import MenusFile
from liberty.web.admin._base import Developer, _snapshot_config, router
from liberty.web.admin.bundles import reload_connectors
from liberty.web.admin.builders import _pools_file, save_pool_tables

#: an application's id: what its connector, its menu, its permissions (``menu:<app>:*``) and its routes are named by
APP_ID = re.compile(r"^[a-z][a-z0-9_]{0,62}$")


class NewPool(BaseModel):
    name: str
    config: dict[str, Any]


class NewFolder(BaseModel):
    id: str
    label: str
    l: dict[str, str] = Field(default_factory=dict)
    icon: str | None = None


class NewApplicationBody(BaseModel):
    app: str
    label: str
    l: dict[str, str] = Field(default_factory=dict)     # the application's name per language
    pool: str | NewPool                                 # a pool that exists, or a new one (its name and settings)
    folders: list[NewFolder] = Field(default_factory=list)


def _menus_doc(path: Path) -> dict[str, Any]:
    if not path.exists() or not path.read_text(encoding="utf-8").strip():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"{path.name} cannot be read, nothing written: {exc}") from exc


@router.post("/applications/new", summary="Create an application's base")
async def new_application(body: NewApplicationBody, request: Request, principal: Developer) -> dict[str, Any]:
    """Write a new application's pool (when *pool* gives one), its SQL connector ``[connectors.<app>]`` on that pool and
    its menu ``[menus.<app>]`` (its name, its folders), then reload. Everything is checked before anything is written:
    409 when an application, a connector, a menu or a screen set already has the id, or the new pool's name is taken;
    404 for a pool that is not there; 422 for an id or a pool that is not valid. Returns ``{created, reload}``."""
    settings = request.app.state.settings
    app = body.app.strip()
    if not APP_ID.match(app):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail=f"{body.app!r}: lower-case letters, digits and _ only, starting with a letter")
    if not body.label.strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="the application needs a name")

    conn_path = Path(settings.connectors.config_path)
    current = load_connectors_file(conn_path, pools_path=settings.connectors.pools_path)
    menus_path = Path(settings.menus.config_path)
    menus_doc = _menus_doc(menus_path)
    menus = dict(menus_doc.get("menus") or {})
    screens = getattr(getattr(request.app.state, "screens", None), "screens", None) or {}
    for taken, what in ((current.connectors, "a connector"), (menus, "a menu"), (screens, "a set of screens")):
        if app in taken:
            raise HTTPException(status.HTTP_409_CONFLICT, detail=f"{app}: {what} already has this name")
    # its folder (plugins/<app>: manifest, catalogue, code, pages) is named after it, on Python's path: never a module's name
    from liberty.app_manifest import plugins_dir_of
    from liberty.app_package import shadows_a_module

    plugins = plugins_dir_of(conn_path.parent)
    where = shadows_a_module(app, plugins)
    if where:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=f"{app}: a Python module already has this name ({where})")

    from liberty.web.protected_guard import pool_without_redirected_secrets, refuse_protected

    dropped: list[str] = []
    if isinstance(body.pool, str):
        pool_name = body.pool.strip()
        if pool_name not in current.pools:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"no pool {pool_name!r}")
        # a pool holding Liberty's own tables (accounts, roles…): no application of a developer's on it
        refuse_protected(request.app.state, [pool_name], f"an application on {pool_name!r}", principal)
    else:
        pool_name = body.pool.name.strip()
        if not APP_ID.match(pool_name):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"pool {body.pool.name!r}: lower-case letters, digits and _ only")
        if pool_name in current.pools:
            raise HTTPException(status.HTTP_409_CONFLICT, detail=f"a pool is already named {pool_name!r}")
        # a secret written for another server is not sent to this one: typed anew (liberty.secrets_guard)
        body.pool.config, dropped = pool_without_redirected_secrets(request.app.state, pool_name, body.pool.config, principal)
        try:
            PoolConfig.model_validate(substitute_env(body.pool.config))
        except ValidationError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"pool {pool_name!r}: {exc}") from exc

    # the menu: the application's name, its folders (each a top-level entry without a type)
    menu: dict[str, Any] = {"label": body.label.strip(), **({"l": dict(body.l)} if body.l else {}), "items": [
        {"id": f.id, "label": f.label, **({"l": dict(f.l)} if f.l else {}), **({"icon": f.icon} if f.icon else {})}
        for f in body.folders
    ]}
    try:
        MenusFile.model_validate({"menus": {app: menu}})
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"menu: {exc}") from exc

    # ── write: the pool, the connector, the menu — each file snapshotted first ─────────────────────────────────
    written: list[str] = []
    if not isinstance(body.pool, str):
        written.append(str(save_pool_tables(request, {pool_name: body.pool.config})))

    text = conn_path.read_text(encoding="utf-8") if conn_path.exists() else ""
    doc = tomlkit.parse(text) if text.strip() else tomlkit.document()     # a small, hand-edited file: comments kept
    table = doc.get("connectors")
    if table is None:
        table = tomlkit.table(is_super_table=True)
        doc["connectors"] = table
    connector = tomlkit.table()
    connector["type"] = "sql"
    connector["pool"] = pool_name
    table[app] = connector
    conn_path.parent.mkdir(parents=True, exist_ok=True)
    _snapshot_config(request, conn_path)
    conn_path.write_text(tomlkit.dumps(doc), encoding="utf-8")
    if str(conn_path) not in written:
        written.append(str(conn_path))

    menus_doc = {**menus_doc, "menus": {**menus, app: menu}}
    menus_path.parent.mkdir(parents=True, exist_ok=True)
    _snapshot_config(request, menus_path)
    menus_path.write_text(tomli_w.dumps(menus_doc), encoding="utf-8")
    written.append(str(menus_path))

    # its folder: what makes it a package from its first day (liberty.app_package — exported, imported elsewhere)
    folder = None
    if not (plugins / app).exists():
        from liberty.app_package import PackageError, new_application_folder

        try:
            folder = str(new_application_folder(app, plugins, label=body.label.strip(), label_fr=body.l.get("fr", ""),
                                                author=getattr(principal, "username", "") or ""))
        except (PackageError, OSError) as exc:      # the configuration is written: the folder can be made later
            import logging

            logging.getLogger(__name__).warning("new application %s: its folder was not made (%s)", app, exc)

    reload_result = await reload_connectors(request, principal)
    return {
        "created": {"app": app, "connector": app, "pool": pool_name, "pool_added": not isinstance(body.pool, str),
                    "pools_file": str(_pools_file(request)), "menu": app, "folders": [f.id for f in body.folders], "files": written,
                    "dropped_secrets": dropped, "folder": folder},
        "reload": reload_result,
    }
