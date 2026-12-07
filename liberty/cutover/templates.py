"""The templates a cutover plan starts from — shipped by the applications.

An application ships its templates as ``plugins/<app>/cutover/<id>.toml`` (the plugins folder of
:func:`plugins_root`, where its pages and functions are). A template names its phases (``when`` =
before | window | after), their sections (a section before or after the window has ``days`` from T0) and their tasks:
``[team, minutes, kind, "English", "Français"(, "with")]`` — ``with`` = at the same time as the task before. A task's
details (:data:`liberty.cutover.engine.DETAILS`: ``application``, ``referent``, ``contributors``, ``entity``, ``file``)
are set on its section (for all its tasks) or by an inline table ending its row, which wins:
``["DBA", 60, "manual", "backup", "sauvegarde", {application = "JDE", entity = "ALL"}]``. A section
with ``objects`` and ``steps`` is detailed object by object (a data migration): each object becomes its own section,
one task per step; a step's minutes of 0 take the object's own; an object ``["Items", "Articles", 90, {entity = "EU01"}]``
and a step may end with their details too (the step's win). ``order`` sets a template's place in the list.

Read on each use, kept while the file does not change (its modification time).
"""

from __future__ import annotations

import logging
import os
import re
import tomllib
from pathlib import Path
from typing import Any

from liberty.cutover.engine import expand_sections

_log = logging.getLogger(__name__)
_APP = re.compile(r"^[A-Za-z0-9_-]+$")
_cache: dict[str, tuple[float, dict[str, Any]]] = {}


def plugins_root() -> Path:
    """``${LIBERTY_APPS_DIR}/../plugins`` (as :func:`liberty.plugins.invoke.plugins_root` — not imported: it pulls the
    jobs package in, which imports back)."""
    apps = os.environ.get("LIBERTY_APPS_DIR", "").strip()
    return Path(apps).parent / "plugins" if apps else Path("plugins")


def _read(path: Path) -> dict[str, Any] | None:
    try:
        stamp = path.stat().st_mtime
        hit = _cache.get(str(path))
        if hit and hit[0] == stamp:
            return hit[1]
        with path.open("rb") as fh:
            t = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        _log.warning("cutover: template %s not read (%s)", path, exc)
        return None
    for p in t.get("phases") or []:
        p["sections"] = expand_sections(p)
    t["id"] = str(t.get("id") or path.stem)
    _cache[str(path)] = (stamp, t)
    return t


def templates_for(app: str, root: Path | None = None) -> list[dict[str, Any]]:
    """The templates application *app* ships, in their ``order`` then by id."""
    if not _APP.match(app or ""):
        return []
    folder = (root or plugins_root()) / app / "cutover"
    found = [t for p in sorted(folder.glob("*.toml")) if (t := _read(p)) is not None] if folder.is_dir() else []
    return sorted(found, key=lambda t: (int(t.get("order") or 999), t["id"]))


def template_of(app: str, template_id: str | None, root: Path | None = None) -> dict[str, Any] | None:
    return next((t for t in templates_for(app, root) if t["id"] == template_id), None) if template_id else None
