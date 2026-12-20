"""Liberty → Overview: the applications this installation holds, and those it may add — what each brings or would
take away, so the page asks with the facts. The work itself is done by the framework's jobs ``liberty-app-add`` /
``liberty-app-remove`` (:mod:`liberty.jobs.applications`), started by the page through ``POST /admin/jobs/{id}/run``
and followed in the shared follow window: one way, whatever the installation has (nomaflow or not). Superuser.

Each application also says what it is (:mod:`liberty.app_catalog`: ``plugins/<app>/catalog/catalog.toml``, its
pictures beside it): the pitch and the cover on its card, the whole text, the pictures and the figures on its page
(``GET /admin/applications/{app}/catalog``)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import HTTPException, Request, status
from fastapi.responses import FileResponse

from liberty.web.admin._base import Developer, Superuser, router

#: An application's state on the Overview: installed here; in the delivery and in the licence; in the delivery only.
INSTALLED, READY, UNLICENSED = "installed", "ready", "unlicensed"


def _summary(parts: Any) -> dict[str, Any]:
    """What an application holds, file by file (counts), its jobs and pools, what it shares, what uses it."""
    return {
        "files": {f: len(keys) for f, keys in parts.entities.items() if keys},
        "jobs": list(parts.jobs), "pools": list(parts.pools),
        "shared": list(parts.shared), "dependents": list(parts.dependents),
    }


class _Overview:
    """What the routes read once per request: the live configuration, the last shipment, the licence, the
    applications' plugin folder."""

    def __init__(self, request: Request) -> None:
        from liberty.applications import load_docs, read_choices, shipped_declaration
        from liberty.config_merge import BUNDLED_DIR
        from liberty.jobs.applications import config_dir, framework_pools, jobs_path, live_paths
        from liberty.plugins.invoke import plugins_root
        from liberty.web.deps import request_language

        self.settings = request.app.state.settings
        self.language = request_language(request)
        self.cdir = config_dir(self.settings)
        self.declaration = shipped_declaration(self.cdir)
        self.choices = read_choices(self.cdir)
        self.keep = framework_pools(self.settings)
        self.license = getattr(request.app.state, "license", None)
        self.live = load_docs(live_paths(self.settings), strict=False)
        self.live_jobs = load_docs({"jobs.toml": jobs_path(self.settings)}, strict=False)["jobs.toml"]
        self.bundled = self.cdir / BUNDLED_DIR
        self.root = plugins_root()
        self._ship: tuple[Any, Any] | None = None
        self._pages: dict[str, int] | None = None

    def ship(self) -> tuple[Any, Any]:
        """The last shipment's files and jobs (read when first asked)."""
        if self._ship is None:
            from liberty.applications import dir_docs, load_docs
            from liberty.jobs.applications import shipped_jobs_path

            self._ship = (dir_docs(self.bundled, strict=False),
                          load_docs({"jobs.toml": shipped_jobs_path(self.settings)}, strict=False)["jobs.toml"])
        return self._ship

    def pages(self, app: str) -> int:
        if self._pages is None:
            from liberty.web.app_pages import discover_pages

            self._pages = {}
            for p in discover_pages(self.root):
                self._pages[p["app"]] = self._pages.get(p["app"], 0) + 1
        return self._pages.get(app, 0)

    def covered(self, app: str, docs: Any) -> bool:
        """Whether the licence lets *app* be offered: it has no licensed connector of its own, or the key covers it
        (the rule of :func:`liberty.connectors.registry.load_connectors`, asked of the configuration given)."""
        from liberty.licensing import ALWAYS_LICENSED_CONNECTORS, covers_application

        conns = (docs.get("connectors.toml") or {}).get("connectors") or {}
        own = [n for n, c in conns.items() if isinstance(c, dict)
               and (n == app or [str(a) for a in c.get("applications") or []] == [app])]
        if app not in ALWAYS_LICENSED_CONNECTORS and not any(conns[n].get("licensed") or n in ALWAYS_LICENSED_CONNECTORS for n in own):
            return True
        own_conn = conns.get(app) if isinstance(conns.get(app), dict) else {}
        return covers_application(self.license, app, own_conn.get("licensed_with") or ())

    def line(self, app: str, parts: Any, docs: Any, *, installed: bool, **extra: Any) -> dict[str, Any]:
        from liberty.app_catalog import figures, load_catalog, summary
        from liberty.applications import label_of

        covered = self.covered(app, docs)
        catalog = summary(load_catalog(app, self.root), self.language)
        declared = self.declaration.get(app) or {}
        label = (label_of(app, self.declaration, self.language) if declared.get("label")
                 else (catalog or {}).get("label") or app)
        return {"app": app, "label": label, "optional": declared.get("optional") is True,
                "removed": (self.choices.get(app) or {}).get("state") == "removed", "covered": covered,
                "state": INSTALLED if installed else READY if covered else UNLICENSED,
                "catalog": catalog, "figures": figures(parts, docs, self.pages(app)),
                "parts": _summary(parts), **extra}

    def installed_line(self, app: str) -> dict[str, Any]:
        from liberty.applications import application_parts, connector_pools

        parts = application_parts(self.live, app, jobs=self.live_jobs, keep_pools=self.keep)
        conns = (self.live.get("connectors.toml") or {}).get("connectors") or {}
        taken = [n for kind, n in parts.entities.get("connectors.toml") or [] if kind == "connector"]
        data = sorted({p for n in taken for p in connector_pools(conns.get(n) or {})})
        return self.line(app, parts, self.live, installed=True, data=data)

    def addable_line(self, app: str) -> dict[str, Any]:
        from liberty.applications import application_parts

        ship, ship_jobs = self.ship()
        return self.line(app, application_parts(ship, app, jobs=ship_jobs, keep_pools=self.keep), ship, installed=False)

    def framework_line(self, app: str) -> dict[str, Any] | None:
        """One of the framework's own applications (nomaflow) the live configuration holds: installed, never removed."""
        from liberty.applications import FRAMEWORK_APPS, application_parts

        if app not in FRAMEWORK_APPS or not any(
                isinstance(((self.live.get(f) or {}).get(root) or {}).get(app), dict)
                for f, root in (("menus.toml", "menus"), ("screens.toml", "screens"), ("ai.toml", "ai"), ("dashboards.toml", "dashboards"))):
            return None
        parts = application_parts(self.live, app, jobs=self.live_jobs, keep_pools=self.keep)
        return self.line(app, parts, self.live, installed=True, data=[])


@router.get("/applications", summary="List the applications to add or remove")
async def list_applications(request: Request, _: Developer) -> dict[str, Any]:
    """``{installed: [...], addable: [...]}`` — each ``{app, label, optional, removed, covered, state, catalog, figures,
    parts}``: for an installed one what removing it takes (and ``data`` = the pools whose database stays), for an
    addable one what adding it brings (from the last shipment). ``covered`` false for a licensed application the
    licence key does not cover (added, it would stay hidden: the page does not offer it); ``state`` installed | ready
    | unlicensed; ``catalog`` = ``{label, pitch, cover}`` of its catalogue (None without one); ``figures`` = what it
    holds, counted. ``shipment`` false when no shipment is on record. ``library`` = the packages kept here
    (:func:`liberty.app_package.library`: each ``{file, app, version, label, l, author, pitch, figures, state = new |
    newer | older | installed | unknown, installed_version}``)."""
    from liberty.jobs.applications import addable_applications, removable_applications

    from liberty.app_package import library

    ov = _Overview(request)
    installed = [ov.installed_line(app) for app in removable_applications(ov.settings)]
    addable = [ov.addable_line(app) for app in addable_applications(ov.settings)] if ov.bundled.is_dir() else []
    return {"installed": installed, "addable": addable, "shipment": ov.bundled.is_dir(), "library": library(ov.settings)}


@router.get("/applications/{app}/catalog", summary="Describe an application")
async def application_catalog(app: str, request: Request, _: Developer) -> dict[str, Any]:
    """An application's page (Liberty → Overview → an application): what its catalogue says, in the request's
    language (``pitch``, ``description``, ``points``, ``needs``, ``installing``, ``pictures`` = ``[{file, caption}]``),
    its ``figures`` counted from the configuration it lives in (the live one when installed, else the last shipment),
    its ``state``, ``removable`` (false for the framework's own: ``not_removable`` says why), ``delivery`` (the version
    of the applications' bundle), ``liberty`` (the oldest Liberty it runs on, when its manifest or its catalogue says)
    against ``running`` (``liberty_ok`` false only for a running version known and older), ``requires`` (the applications it
    needs: ``{app, label, oldest, installed, version, ok}``), ``release_notes`` and
    ``line`` = its line of ``GET /admin/applications`` (what adding or removing it does). 404 for an application
    neither installed nor delivered."""
    from liberty import __version__
    from liberty.app_catalog import load_catalog
    from liberty.app_manifest import framework_too_old, required_liberty
    from liberty.config_merge import apps_version
    from liberty.jobs.applications import addable_applications, removable_applications

    ov = _Overview(request)
    removable = False
    if app in removable_applications(ov.settings):
        line, removable = ov.installed_line(app), True
    elif ov.bundled.is_dir() and app in addable_applications(ov.settings):
        line = ov.addable_line(app)
    else:
        line = ov.framework_line(app)
    if line is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"No application {app} here or in the delivery.")
    catalog = load_catalog(app, ov.root)
    text = catalog.in_language(ov.language) if catalog is not None else {
        "label": "", "pitch": "", "description": "", "points": [], "needs": [], "installing": "", "liberty": None, "pictures": []}
    text.pop("liberty")
    text.pop("label")
    needed = required_liberty(app, ov.root)
    # the applications it needs (its manifest's ``requires``): each said installed or not, recent enough or not
    from liberty.app_manifest import load_manifest, version_tuple
    from liberty.app_package import Places, installed_version
    from liberty.applications import FRAMEWORK_APPS, label_of, present_applications

    requires: list[dict[str, Any]] = []
    manifest = load_manifest(app, ov.root)
    if manifest is not None and manifest.requires:
        present = present_applications({f: d for f, d in ov.live.items() if f != "actions.toml"}) | FRAMEWORK_APPS
        places = Places.of(ov.settings)
        for need, oldest in manifest.requirements():
            here = need in present
            have = installed_version(places, need) if here else ""
            requires.append({"app": need, "label": label_of(need, ov.declaration, ov.language), "oldest": oldest,
                             "installed": here, "version": have or None,
                             "ok": here and not (oldest and have and version_tuple(have) < version_tuple(oldest))})
    delivery = apps_version(ov.cdir)
    return {
        "app": app, "label": line["label"], "state": line["state"], "covered": line["covered"], "catalog": catalog is not None,
        **text, "figures": line["figures"], "removable": removable,
        "not_removable": None if removable or line["state"] != INSTALLED else "framework",
        "delivery": delivery, "liberty": needed, "running": __version__,
        "liberty_ok": None if not needed else not framework_too_old(needed, __version__),
        "requires": requires,
        "release_notes": delivery is not None, "line": line,
    }


@router.get("/applications/{app}/catalog/pictures/{file}", summary="A picture of an application")
async def application_picture(app: str, file: str, request: Request, _: Developer) -> FileResponse:
    """One picture an application's catalogue lists (png / jpg / webp, a file of its catalogue folder). 404 for any
    other name."""
    from liberty.app_catalog import PICTURE_TYPES, picture_file
    from liberty.plugins.invoke import plugins_root

    path = picture_file(app, file, plugins_root())
    if path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"No picture {file} in the catalogue of {app}.")
    return FileResponse(path, media_type=PICTURE_TYPES[Path(path).suffix.lower()], headers={"Cache-Control": "private, max-age=300"})


# ── an application as a package: exported, uploaded and checked before its import ────────────
@router.get("/applications/{app}/export", summary="Export an application")
async def export_application_route(app: str, request: Request, principal: Developer, version: str | None = None) -> FileResponse:
    """The application *app* of this installation as a package (a zip, :mod:`liberty.app_package`): its own
    entities of every configuration file — secrets blanked, its connectors' servers left out —, the shared actions it
    calls, its jobs and its folder (code, pages, catalogue, manifest). What another installation imports from
    Liberty → Overview → Import an application. 404 for an application that has nothing here."""
    import tempfile

    from starlette.background import BackgroundTask

    from liberty.app_package import PackageError, export_application, package_name

    tmp = Path(tempfile.mkdtemp(prefix="liberty-export-"))
    try:
        res = export_application(app, request.app.state.settings, tmp / "package.zip", version=version or None,
                                 who=principal.username)
    except PackageError as exc:
        import shutil

        shutil.rmtree(tmp, ignore_errors=True)
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    def _cleanup() -> None:
        import shutil

        shutil.rmtree(tmp, ignore_errors=True)

    return FileResponse(res.path, media_type="application/zip", filename=package_name(app, res.version),
                        background=BackgroundTask(_cleanup))


@router.post("/applications/packages", summary="Upload an application package")
async def upload_package(request: Request, principal: Superuser) -> dict[str, Any]:
    """A package (a zip) uploaded for an import: kept in the import job's uploads, opened and checked against this
    installation (:func:`liberty.app_package.check_package` — nothing is written to the configuration). Answers
    ``{package, report}``: the stored name the job ``liberty-app-import`` takes, and what importing it would do
    (``report.plan``: the files' changes, ``needs_trust`` / ``code_changed`` when it brings code), its ``problems``
    (refused) and ``warnings``. The size is capped by ``[jobs] max_upload_mb``."""
    from starlette.datastructures import UploadFile

    from liberty.jobs.applications import IMPORT_JOB_ID
    from liberty.jobs.files import upload_target

    settings = request.app.state.settings
    limit = settings.jobs.max_upload_mb * 1024 * 1024
    length = int(request.headers.get("content-length") or 0)
    if length > limit:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail=f"upload exceeds {settings.jobs.max_upload_mb} MB")
    async with request.form() as form:
        upload = form.get("file")
        if not isinstance(upload, UploadFile) or not upload.filename:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="send the package as the form field `file`")
        if Path(upload.filename).suffix.lower() != ".zip":
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="a package is a .zip file")
        target = upload_target(settings, IMPORT_JOB_ID, upload.filename)
        size = 0
        with target.open("wb") as out:
            while chunk := await upload.read(1 << 20):
                size += len(chunk)
                if size > limit:
                    out.close()
                    target.unlink(missing_ok=True)
                    raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail=f"upload exceeds {settings.jobs.max_upload_mb} MB")
                out.write(chunk)
    return await _checked(target, settings)


async def _checked(target: Path, settings: Any) -> dict[str, Any]:
    """A stored package (the import job's uploads) checked against this installation; removed when it is no package."""
    from liberty.app_package import PackageError, check_package, open_package

    try:
        with open_package(target) as pkg:
            report = await check_package(pkg, settings)
            manifest = pkg.manifest.model_dump()
    except PackageError as exc:
        target.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    return {"package": target.name, "manifest": manifest, "report": report.to_dict()}


@router.post("/applications/library/{file}/check", summary="Check a kept package")
async def check_library_package(file: str, request: Request, _: Superuser) -> dict[str, Any]:
    """A package of the library (:func:`liberty.app_package.library`) made ready for an import: copied into the import
    job's uploads and checked against this installation — the answer of ``POST /admin/applications/packages``. 404
    for a name that is no package of the library."""
    import shutil

    from liberty.app_package import library_file
    from liberty.jobs.applications import IMPORT_JOB_ID
    from liberty.jobs.files import upload_target

    settings = request.app.state.settings
    source = library_file(settings, file)
    if source is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"No package {file} in the library.")
    target = upload_target(settings, IMPORT_JOB_ID, source.name)
    shutil.copy2(source, target)
    return await _checked(target, settings)


@router.delete("/applications/library/{file}", summary="Remove a kept package")
async def delete_library_package(file: str, request: Request, _: Superuser) -> dict[str, Any]:
    """Take a package out of the library (the application installed from it stays as it is). 404 for a name that is no
    package of the library."""
    from liberty.app_package import library_file

    source = library_file(request.app.state.settings, file)
    if source is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"No package {file} in the library.")
    source.unlink()
    return {"deleted": file}
