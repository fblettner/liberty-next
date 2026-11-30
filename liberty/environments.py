"""An application's environments: what one is made of, which are set up, and what adding one changes.

An application ships ``plugins/<app>/environment.toml`` — what ONE environment of it is: its parts, each a pool (a
database, or an HTTP server the application calls) bound to some of its connectors. JD Edwards: the database (the
``jdedwards`` SQL connector), its AIS server, its Server Manager; NomaUBL: its server. One part is the environment's
*main* one — the pool a user picks to work in that environment (the ``X-Liberty-Pool`` of the screens and pages)::

    label = "JD Edwards environment"
    l.fr = { label = "Environnement JD Edwards" }

    [[parts]]
    id = "database"
    kind = "database"
    label = "JD Edwards database"
    pool = "jdedwards"            # the first environment's pool; another environment's: jdedwards_<name>
    connectors = ["jdedwards"]
    main = true

    [[parts]]
    id = "ais"
    kind = "server"
    label = "AIS server"
    pool = "jde_ais"
    connectors = ["ais_connection"]
    signing_key = true            # the form asks for the key that signs a token per user

The environments set up are read from the connectors as they stand: a SQL connector of the main part runs on its
``pool`` and its ``pools``; an API connector of the main part has its server (its ``pool``) and its ``targets``.
Adding one (:func:`plan`) creates its pools and binds them — the database to the SQL connectors' ``pools``, each
server as a target of the API connectors, keyed by the environment's main pool; removing one (:func:`unbind_plan`)
undoes the binding. The writing (the pools file, connectors.toml, the reload) is :mod:`liberty.web.admin.environments`.
"""

from __future__ import annotations

import logging
import os
import re
import tomllib
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

_log = logging.getLogger("liberty.environments")
_APP = re.compile(r"^[A-Za-z0-9_-]+$")
NAME = re.compile(r"^[a-z0-9][a-z0-9_]{0,30}$")


class EnvPart(BaseModel):
    """One part of an environment: a pool and the connectors bound to it."""

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: Literal["database", "server"]
    label: str
    l: dict[str, dict[str, str]] = Field(default_factory=dict, description="Per language: {label, help}.")
    help: str = ""
    pool: str = Field(description="The first environment's pool; another environment's is <pool>_<name>.")
    connectors: list[str] = Field(default_factory=list)
    main: bool = False
    account: Literal["user", "token", "none"] = Field(default="user", description="What the form asks to sign in: a user and its password, a token, nothing.")
    signing_key: bool = Field(default=False, description="Ask for the key that signs a token per user (the pool's signing_key).")
    dialects: list[str] = Field(default_factory=list, description="A database part: the databases it may be (oracle, postgresql, mssql, db2…).")

    def text(self, language: str | None) -> tuple[str, str]:
        t = self.l.get((language or "").split("-")[0].lower()) or {}
        return t.get("label") or self.label, t.get("help") or self.help


class EnvModel(BaseModel):
    """What one environment of an application is made of."""

    model_config = ConfigDict(extra="forbid")

    label: str
    l: dict[str, dict[str, str]] = Field(default_factory=dict)
    parts: list[EnvPart]
    single: bool = Field(default=False, description="One instance only (an application's own database): none is added or removed.")

    @property
    def main(self) -> EnvPart:
        return next((p for p in self.parts if p.main), self.parts[0])


def plugins_root() -> Path:
    """``${LIBERTY_APPS_DIR}/../plugins`` — where the applications ship their files."""
    apps = os.environ.get("LIBERTY_APPS_DIR", "").strip()
    return Path(apps).parent / "plugins" if apps else Path("plugins")


def load_model(app: str, root: Path | None = None) -> EnvModel | None:
    """The environment model *app* ships, ``None`` when it ships none (or one that cannot be read: logged)."""
    if not _APP.match(app or ""):
        return None
    path = (root or plugins_root()) / app / "environment.toml"
    if not path.is_file():
        return None
    try:
        with path.open("rb") as fh:
            return EnvModel.model_validate(tomllib.load(fh))
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as exc:
        _log.warning("environments: %s not read (%s)", path, exc)
        return None


def models(root: Path | None = None) -> dict[str, EnvModel]:
    """Every application's environment model, by application."""
    base = root or plugins_root()
    out: dict[str, EnvModel] = {}
    for folder in sorted(base.iterdir()) if base.is_dir() else []:
        if folder.is_dir() and (m := load_model(folder.name, base)) is not None:
            out[folder.name] = m
    return out


def pool_name(part: EnvPart, name: str) -> str:
    """The pool of *part* for the environment *name* (``""`` = the first one: the part's own pool)."""
    return part.pool if not name else f"{part.pool}_{name}"


def _main_pools(model: EnvModel, cfg: Any) -> list[str]:
    """The main pools of the environments set up — what the main part's connectors run on."""
    part, seen = model.main, []
    for cname in part.connectors:
        c = cfg.connectors.get(cname)
        if c is None:
            continue
        found = [c.pool, *c.pools] if c.type == "sql" else [c.pool or part.pool, *c.targets]
        seen += [p for p in found if p and p not in seen]
    return seen or ([part.pool] if part.pool in cfg.pools else [])


def environments(model: EnvModel, cfg: Any) -> list[dict[str, Any]]:
    """The environments set up: ``[{name, main_pool, parts: {id: pool}}]`` — *name* ``""`` for the first one."""
    main = model.main
    out = []
    for p in _main_pools(model, cfg):
        name = "" if p == main.pool else p[len(main.pool) + 1:] if p.startswith(main.pool + "_") else p
        parts: dict[str, str | None] = {}
        for part in model.parts:
            if part is main:
                parts[part.id] = p
            elif part.kind == "server":
                pool = None
                for cname in part.connectors:
                    c = cfg.connectors.get(cname)
                    if c is not None and c.type == "api":
                        t = c.targets.get(p)
                        pool = (t.server if t is not None else None) if p != (c.pool or main.pool) else c.server
                        break
                parts[part.id] = pool
            else:
                cand = pool_name(part, name)
                parts[part.id] = cand if cand in cfg.pools else None
        out.append({"name": name, "main_pool": p, "parts": parts})
    return out


def plan(model: EnvModel, name: str, cfg: Any) -> dict[str, Any]:
    """What binding the environment *name* changes in the connectors: ``{pools: {part: pool}, connectors: {connector:
    {pool?, add_pool?, target?: (key, server)}}}`` — nothing for a binding already there."""
    if name and model.single:
        raise ValueError("this application has one instance only: it is changed, never added")
    if name and not NAME.match(name):
        raise ValueError("name: lower-case letters, digits and _, 31 at most, starting with a letter or a digit")
    main = model.main
    key = pool_name(main, name)
    pools = {part.id: pool_name(part, name) for part in model.parts}
    changes: dict[str, dict[str, Any]] = {}
    for part in model.parts:
        for cname in part.connectors:
            c = cfg.connectors.get(cname)
            if c is None:
                continue
            ch: dict[str, Any] = {}
            if c.type == "sql":
                if part.kind == "database" and pools[part.id] != c.pool and pools[part.id] not in c.pools:
                    ch["add_pool"] = pools[part.id]
            elif name:                                  # an API connector, another environment: a target
                if not c.pool:
                    ch["pool"] = main.pool              # the first environment is its own server's
                t = c.targets.get(key)
                if t is None or t.server != pools[part.id]:
                    ch["target"] = (key, pools[part.id])
            elif not c.server and not c.base_url:       # the first environment of a connector with no server yet
                ch["server"] = pools[part.id]
            if ch:
                changes[cname] = ch
    return {"key": key, "pools": pools, "connectors": changes}


def unbind_plan(model: EnvModel, name: str, cfg: Any) -> dict[str, Any]:
    """What unbinding the environment *name* (never the first one) changes: ``{pools, connectors: {connector:
    {remove_pool?, remove_target?}}}`` — its pools are listed, removed only when asked."""
    if not name:
        raise ValueError("the first environment is the application's own: it is not removed")
    main = model.main
    key = pool_name(main, name)
    pools = {part.id: pool_name(part, name) for part in model.parts}
    changes: dict[str, dict[str, Any]] = {}
    for part in model.parts:
        for cname in part.connectors:
            c = cfg.connectors.get(cname)
            if c is None:
                continue
            if c.type == "sql" and pools[part.id] in c.pools:
                changes.setdefault(cname, {})["remove_pool"] = pools[part.id]
            elif c.type == "api" and key in c.targets:
                changes.setdefault(cname, {})["remove_target"] = key
    return {"key": key, "pools": pools, "connectors": changes}


def describe_pool(cfg: Any, name: str | None) -> dict[str, Any] | None:
    """What a form shows of a pool: its address without its secret, its user, whether a password / key is set."""
    if not name or name not in cfg.pools:
        return None
    p = cfg.pools[name]
    from sqlalchemy.engine import make_url

    url, user = p.url, None
    try:
        u = make_url(p.url)
        user = u.username
        url = u.render_as_string(hide_password=True)
    except Exception:  # noqa: BLE001 — a URL that cannot be read is shown as it is (no secret in it then)
        pass
    return {"pool": name, "url": url, "user": user, "has_password": bool(p.password) or bool(getattr(p, "url", "") and ":***@" in url),
            "has_key": bool(getattr(p, "signing_key", None)), "verify_ssl": getattr(p, "verify_ssl", True)}
