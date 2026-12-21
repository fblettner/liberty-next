"""An application's manifest: what it is, said in its own folder — ``plugins/<app>/manifest.toml``.

An application is the configuration that carries its name (:mod:`liberty.applications`) plus its folder under
``plugins/``. The manifest is the folder's identity card, the first piece of an application that can be handed over
as one package::

    id = "nomaexch"                       # the folder's name (required: a package is checked against it)
    label = "Exchange follow-up"          # its name in Liberty (the Overview, the add / remove jobs)
    l = { fr = "Suivi des échanges" }     # that name in another language
    optional = true                       # not installed unless the installation adds it (Liberty Next → Applications)
    liberty = "7.0.132"                   # the oldest Liberty Next it runs on: adding it to an older one is refused
    version = "1.2.0"                     # its own version, carried by its package (optional)
    author = "Nomana-IT"                  # who makes it (optional)
    requires = ["nomajde>=0.1.90"]        # the applications it needs installed first (optional)

What it replaces, still read when an application has no manifest (or leaves a field out): its
``[applications.<id>]`` entry of the vendor's ``applications.toml`` (``label``, ``l``, ``optional``) and the
``liberty`` of its catalogue (:mod:`liberty.app_catalog`). A field the manifest sets wins over those.

The plugins folder of a configuration folder is its sibling ``../plugins`` — where ``liberty-apps install`` puts it
and where :func:`liberty.plugins.invoke.plugins_root` finds it (``${LIBERTY_APPS_DIR}/../plugins``). The installer
copies every application's folder, installed or not, so the manifest of an application not installed is there too.
"""

from __future__ import annotations

import logging
import re
import tomllib
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

_log = logging.getLogger("liberty.app_manifest")

MANIFEST_FILE = "manifest.toml"
_APP = re.compile(r"^[a-z0-9][a-z0-9_]*$")
_REQUIRE = re.compile(r"^\s*([a-z0-9][a-z0-9_]*)\s*(?:>=\s*(\d+(?:\.\d+)*))?\s*$")
#: The manifest fields that are part of the vendor's declaration (``applications.toml``'s entry).
DECLARED = ("label", "l", "optional")


class AppManifest(BaseModel):
    """``plugins/<app>/manifest.toml``."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(description="The application's name: its folder's, its menu's, its connectors' applications.")
    label: str = Field(default="", description="Its name in Liberty.")
    l: dict[str, str] = Field(default_factory=dict, description="Its name in another language: { fr = \"…\" }.")
    optional: bool = Field(default=False, description="Not installed unless the installation adds it.")
    liberty: str = Field(default="", description="The oldest Liberty Next version it runs on.")
    version: str = Field(default="", description="The application's own version, carried by its package (empty: the "
                                                 "version of the delivery it comes with).")
    author: str = Field(default="", description="Who makes it: the vendor, a partner, the customer itself.")
    requires: list[str] = Field(default_factory=list, description=(
        "The applications it needs installed first: a name, or a name and the oldest version (`nomajde>=0.1.90`)."))

    @field_validator("requires")
    @classmethod
    def _requirements(cls, v: list[str]) -> list[str]:
        for r in v:
            if not _REQUIRE.match(r or ""):
                raise ValueError(f"{r!r}: an application's name, or a name and its oldest version (name>=1.2.0)")
        return v

    def requirements(self) -> list[tuple[str, str | None]]:
        """``requires`` read: ``[(application, oldest version or None)]``."""
        out: list[tuple[str, str | None]] = []
        for r in self.requires:
            m = _REQUIRE.match(r)
            if m:
                out.append((m.group(1), m.group(2)))
        return out

    def declared(self) -> dict[str, Any]:
        """The fields the manifest sets that the vendor's declaration also carries — what overrides its entry."""
        return {k: getattr(self, k) for k in DECLARED if k in self.model_fields_set}


def plugins_dir_of(config_dir: Path | str) -> Path:
    """The plugins folder that goes with a configuration folder: its sibling ``plugins``."""
    return Path(config_dir).parent / "plugins"


def load_manifest(app: str, root: Path) -> AppManifest | None:
    """The manifest *app*'s folder under *root* ships; None without one, or with one that cannot be read or names
    another application (logged)."""
    if not _APP.match(app or ""):
        return None
    path = Path(root) / app / MANIFEST_FILE
    if not path.is_file():
        return None
    try:
        with path.open("rb") as fh:
            manifest = AppManifest.model_validate(tomllib.load(fh))
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as exc:
        _log.warning("app manifest: %s not read (%s)", path, exc)
        return None
    if manifest.id != app:
        _log.warning("app manifest: %s names %r, not its folder %r — not read", path, manifest.id, app)
        return None
    return manifest


def load_manifests(root: Path | str) -> dict[str, AppManifest]:
    """Every application folder's manifest under *root*, by application (those that cannot be read left out)."""
    root = Path(root)
    if not root.is_dir():
        return {}
    out: dict[str, AppManifest] = {}
    for path in sorted(root.glob(f"*/{MANIFEST_FILE}")):
        manifest = load_manifest(path.parent.name, root)
        if manifest is not None:
            out[manifest.id] = manifest
    return out


def with_manifests(declaration: dict[str, dict[str, Any]], root: Path | str) -> dict[str, dict[str, Any]]:
    """*declaration* (``{app: its applications.toml entry}``) with each manifest under *root* laid over it: a field
    the manifest sets wins, the others are kept."""
    out = {app: dict(entry) for app, entry in declaration.items()}
    for app, manifest in load_manifests(root).items():
        out.setdefault(app, {}).update(manifest.declared())
    return out


def version_tuple(v: str | None) -> tuple[int, ...]:
    """``7.0.107`` → (7, 0, 107); what is not a number stops the reading (``7.0.107rc1`` → (7, 0, 107))."""
    out: list[int] = []
    for part in str(v or "").strip().split("."):
        digits = ""
        for ch in part:
            if not ch.isdigit():
                break
            digits += ch
        if not digits:
            break
        out.append(int(digits))
    return tuple(out)


def required_liberty(app: str, root: Path | str) -> str | None:
    """The oldest Liberty Next *app* runs on: its manifest's, else its catalogue's; None when neither says."""
    from liberty.app_catalog import load_catalog

    manifest = load_manifest(app, Path(root))
    if manifest is not None and manifest.liberty:
        return manifest.liberty
    catalog = load_catalog(app, Path(root))
    return (catalog.liberty or None) if catalog is not None else None


def framework_too_old(needed: str | None, running: str) -> bool:
    """Whether a Liberty Next at *running* is older than *needed*. Never for a running version that is not known
    (a source checkout not installed reads ``0.0.0+dev``): nothing is refused on a guess."""
    have = version_tuple(running)
    if not needed or not any(have):
        return False
    return have < version_tuple(needed)
