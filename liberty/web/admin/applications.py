"""Liberty → Overview: the applications this installation holds, and those it may add — what each brings or would
take away, so the page asks with the facts. The work itself is done by the framework's jobs ``liberty-app-add`` /
``liberty-app-remove`` (:mod:`liberty.jobs.applications`), started by the page through ``POST /admin/jobs/{id}/run``
and followed in the shared follow window: one way, whatever the installation has (nomaflow or not). Superuser."""
from __future__ import annotations

from typing import Any

from fastapi import Request

from liberty.web.admin._base import Superuser, router


def _summary(parts: Any) -> dict[str, Any]:
    """What an application holds, file by file (counts), its jobs and pools, what it shares, what uses it."""
    return {
        "files": {f: len(keys) for f, keys in parts.entities.items() if keys},
        "jobs": list(parts.jobs), "pools": list(parts.pools),
        "shared": list(parts.shared), "dependents": list(parts.dependents),
    }


@router.get("/applications", summary="List the applications to add or remove")
async def list_applications(request: Request, _: Superuser) -> dict[str, Any]:
    """``{installed: [...], addable: [...]}`` — each ``{app, label, optional, removed, covered, parts}``: for an installed
    one what removing it takes (and ``data`` = the pools whose database stays), for an addable one what adding it
    brings (from the last shipment). ``covered`` false for a licensed application the licence key does not cover (added,
    it would stay hidden: the page does not offer it). ``shipment`` false when no shipment is on record."""
    from liberty.applications import (
        application_parts, connector_pools, dir_docs, label_of, load_docs, read_choices, shipped_declaration,
    )
    from liberty.config_merge import BUNDLED_DIR
    from liberty.jobs.applications import (
        addable_applications, config_dir, framework_pools, jobs_path, live_paths, removable_applications, shipped_jobs_path,
    )
    from liberty.web.deps import request_language

    settings = request.app.state.settings
    language = request_language(request)
    cdir = config_dir(settings)
    declaration = shipped_declaration(cdir)
    choices = read_choices(cdir)
    keep = framework_pools(settings)
    license_ = getattr(request.app.state, "license", None)

    def covered(app: str, docs: Any) -> bool:
        """Whether the licence lets *app* be offered: it has no licensed connector of its own, or the key covers it
        (the rule of :func:`liberty.connectors.registry.load_connectors`, asked of the configuration given)."""
        from liberty.licensing import ALWAYS_LICENSED_CONNECTORS

        conns = (docs.get("connectors.toml") or {}).get("connectors") or {}
        own = [n for n, c in conns.items() if isinstance(c, dict)
               and (n == app or [str(a) for a in c.get("applications") or []] == [app])]
        if app not in ALWAYS_LICENSED_CONNECTORS and not any(conns[n].get("licensed") or n in ALWAYS_LICENSED_CONNECTORS for n in own):
            return True
        return license_ is not None and bool(getattr(license_, "valid", False)) and license_.covers(app)

    def line(app: str, parts: Any, docs: Any, **extra: Any) -> dict[str, Any]:
        return {"app": app, "label": label_of(app, declaration, language),
                "optional": (declaration.get(app) or {}).get("optional") is True,
                "removed": (choices.get(app) or {}).get("state") == "removed", "covered": covered(app, docs),
                "parts": _summary(parts), **extra}

    live = load_docs(live_paths(settings), strict=False)
    live_jobs = load_docs({"jobs.toml": jobs_path(settings)}, strict=False)["jobs.toml"]
    conns = (live.get("connectors.toml") or {}).get("connectors") or {}
    installed = []
    for app in removable_applications(settings):
        parts = application_parts(live, app, jobs=live_jobs, keep_pools=keep)
        taken = [n for kind, n in parts.entities.get("connectors.toml") or [] if kind == "connector"]
        data = sorted({p for n in taken for p in connector_pools(conns.get(n) or {})})
        installed.append(line(app, parts, live, data=data))

    bundled = cdir / BUNDLED_DIR
    addable = []
    if bundled.is_dir():
        ship = dir_docs(bundled, strict=False)
        ship_jobs = load_docs({"jobs.toml": shipped_jobs_path(settings)}, strict=False)["jobs.toml"]
        for app in addable_applications(settings):
            addable.append(line(app, application_parts(ship, app, jobs=ship_jobs, keep_pools=keep), ship))
    return {"installed": installed, "addable": addable, "shipment": bundled.is_dir()}
