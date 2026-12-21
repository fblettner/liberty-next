"""What an application says of itself before it is installed: its catalogue entry, shipped beside its code.

An application ships ``plugins/<app>/catalog/catalog.toml`` and the pictures it names, in the same folder (the
plugins folder of the delivery is copied whole at every install, so the catalogue of an application not installed
is there too). Its texts in the other languages follow the applications' own files (``environment.toml``,
``roles.toml``): ``l.<lang> = { field = text }``, a list field as a list::

    pitch = "Shared folders for your teams, inside Liberty."
    description = "A paragraph: what it is for, who uses it."
    points = ["Folders with rights per role and per user", "Versions kept, compared, restored"]
    needs = ["A PostgreSQL database (created at install, or one you name)"]
    liberty = "7.0.107"                 # the oldest Liberty Next it runs on (optional)
    installing = ""                     # what installing it does, when more than the usual (optional)

    [l.fr]
    pitch = "Des dossiers partagés pour vos équipes, dans Liberty."
    points = ["Dossiers avec droits par rôle et par personne", "Versions gardées, comparées, restaurées"]

    [[pictures]]
    file = "files.png"
    caption = "Folders and documents"
    l = { fr = { caption = "Dossiers et documents" } }

Liberty Next → Applications reads it (:mod:`liberty.web.admin.applications`): the pitch and the first picture on the
application's card, the rest on its page. Only the pictures listed are served, png / jpg / webp, from that folder.
The figures (screens, jobs, roles…) are never typed here: :func:`figures` counts them from the configuration.
"""

from __future__ import annotations

import logging
import re
import tomllib
from pathlib import Path
from typing import Any, Mapping

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from liberty.applications import AppParts

_log = logging.getLogger("liberty.app_catalog")

CATALOG_DIR = "catalog"
CATALOG_FILE = "catalog.toml"
#: the pictures a catalogue may show, by suffix → their media type
PICTURE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
_APP = re.compile(r"^[a-z0-9][a-z0-9_]*$")
_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


class CatalogTexts(BaseModel):
    """The texts of a catalogue in one other language — each one left out keeps the first language's."""

    model_config = ConfigDict(extra="forbid")

    label: str | None = None
    pitch: str | None = None
    description: str | None = None
    points: list[str] | None = None
    needs: list[str] | None = None
    installing: str | None = None


class CatalogPicture(BaseModel):
    """A picture of the application: a file of the catalogue folder and what it shows."""

    model_config = ConfigDict(extra="forbid")

    file: str = Field(description="A file beside catalog.toml: png, jpg or webp.")
    caption: str = ""
    l: dict[str, dict[str, str]] = Field(default_factory=dict, description="Per language: {caption}.")

    @field_validator("file")
    @classmethod
    def _plain_file(cls, v: str) -> str:
        if not _FILE.match(v) or ".." in v or Path(v).suffix.lower() not in PICTURE_TYPES:
            raise ValueError(f"{v!r}: a picture is a plain file name ending in {', '.join(sorted(PICTURE_TYPES))}")
        return v

    def caption_in(self, language: str | None) -> str:
        return (self.l.get(_lang(language)) or {}).get("caption") or self.caption


class AppCatalog(BaseModel):
    """``plugins/<app>/catalog/catalog.toml``."""

    model_config = ConfigDict(extra="forbid")

    label: str = Field(default="", description="The application's name; else the one applications.toml gives.")
    pitch: str = Field(default="", description="One line: what it is for.")
    description: str = Field(default="", description="A paragraph.")
    points: list[str] = Field(default_factory=list, description="What it brings, a short list.")
    needs: list[str] = Field(default_factory=list, description="What it needs besides Liberty (a JD Edwards database…).")
    liberty: str = Field(default="", description="The oldest Liberty Next version it runs on.")
    installing: str = Field(default="", description="What installing it does, when more than the usual.")
    pictures: list[CatalogPicture] = Field(default_factory=list)
    l: dict[str, CatalogTexts] = Field(default_factory=dict, description="The texts in another language.")

    def in_language(self, language: str | None) -> dict[str, Any]:
        """The texts in *language* (a text it lacks: the first language's) and the pictures with their caption."""
        other = self.l.get(_lang(language)) or CatalogTexts()

        def pick(field: str) -> Any:
            v = getattr(other, field)
            return v if v not in (None, "", []) else getattr(self, field)

        return {
            "label": pick("label"), "pitch": pick("pitch"), "description": pick("description"),
            "points": list(pick("points")), "needs": list(pick("needs")), "installing": pick("installing"),
            "liberty": self.liberty or None,
            "pictures": [{"file": p.file, "caption": p.caption_in(language)} for p in self.pictures],
        }


def _lang(language: str | None) -> str:
    return (language or "").split("-")[0].lower()


def catalog_folder(app: str, root: Path) -> Path | None:
    """``<plugins>/<app>/catalog`` — None for a name that is no plain application name."""
    return root / app / CATALOG_DIR if _APP.match(app or "") else None


def load_catalog(app: str, root: Path) -> AppCatalog | None:
    """The catalogue *app* ships, None when it ships none (or one that cannot be read: logged)."""
    folder = catalog_folder(app, root)
    path = folder / CATALOG_FILE if folder else None
    if path is None or not path.is_file():
        return None
    try:
        with path.open("rb") as fh:
            return AppCatalog.model_validate(tomllib.load(fh))
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as exc:
        _log.warning("app catalog: %s not read (%s)", path, exc)
        return None


def picture_file(app: str, file: str, root: Path) -> Path | None:
    """The picture *file* of *app*'s catalogue — only one the catalogue lists, png / jpg / webp, a file of the
    catalogue folder itself (nothing of a path in its name, no link leading out of it); else None."""
    catalog = load_catalog(app, root)
    folder = catalog_folder(app, root)
    if catalog is None or folder is None or file not in {p.file for p in catalog.pictures}:
        return None
    path = folder / file
    try:
        resolved, base = path.resolve(strict=True), folder.resolve(strict=True)
    except OSError:
        return None
    if resolved.parent != base or not resolved.is_file() or resolved.suffix.lower() not in PICTURE_TYPES:
        return None
    return resolved


def summary(catalog: AppCatalog | None, language: str | None) -> dict[str, Any] | None:
    """What a card shows: the pitch and the cover (the first picture), None without a catalogue."""
    if catalog is None:
        return None
    text = catalog.in_language(language)
    return {"label": text["label"] or None, "pitch": text["pitch"],
            "cover": text["pictures"][0]["file"] if text["pictures"] else None}


#: The figures said of an application, in order (the key of their name: overview.figure.<key>).
FIGURES = ("screens", "pages", "menu", "dashboards", "explorer", "jobs", "roles", "playbooks", "interfaces", "connectors")


def figures(parts: AppParts, docs: Mapping[str, Mapping[str, Any] | None], pages: int = 0) -> dict[str, int]:
    """What an application holds, counted from the configuration *parts* was read from (*docs*): its screens, its
    menu entries, dashboards, Data Explorer models, jobs, predefined roles, the assistant's playbooks, its
    interfaces and connectors — and *pages*, the pages it ships (counted by the caller from its plugin folder)."""
    def n(filename: str, prefix: str) -> int:
        return sum(1 for kind, _ in parts.entities.get(filename) or [] if kind.startswith(prefix))

    block = ((docs.get("ai.toml") or {}).get("ai") or {}).get(parts.app)
    playbooks = block.get("playbooks") if isinstance(block, dict) else None
    out = {
        "screens": n("screens.toml", "screen/"), "pages": pages, "menu": n("menus.toml", "menu_item/"),
        "dashboards": n("dashboards.toml", "dashboard/"),
        "explorer": n("explorer.toml", "explorer/"), "jobs": len(parts.jobs), "roles": n("roles.toml", "role_template"),
        "playbooks": len(playbooks) if isinstance(playbooks, dict) else 0,
        "interfaces": n("interfaces.toml", ""), "connectors": n("connectors.toml", "connector"),
    }
    return {k: out[k] for k in FIGURES}
