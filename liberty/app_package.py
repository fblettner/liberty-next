"""An application as ONE package: exported from an installation, checked, imported into another — or upgraded there.

An application is the configuration that carries its name (:func:`liberty.applications.application_parts`) and its
folder under ``plugins/`` (Python, pages, catalogue, manifest). A package puts both in one folder, zipped::

    nomaexch/
      manifest.toml          what it is (liberty.app_manifest) — required
      package.json           written by the export: format, version, who exported it, each file's digest
      config/                ONLY its own entities, one file per kind (connectors.toml, screens.toml, …,
                             actions.toml = the shared actions its screens call, jobs.toml = its jobs)
      *.py, db/, pages/, catalog/, locales/ …   its folder as it is

The running server keeps its single configuration files: a package is how an application TRAVELS (an installation
to another, a partner to a customer, a version to the next), never a second place where it lives.

**Export** (:func:`export_application`) takes its entities out of the live files — secrets blanked (``ENC:`` values,
a password in a pool's address, an API connector's credentials), its connectors' ``targets`` (this installation's own
servers) and the framework's own pools left out — with the shared actions it calls (transitively) and its jobs.

**Import** (:func:`plan_import` then :func:`apply_import`) merges it with the rules of an upgrade
(:mod:`liberty.config_merge`): what is new is added, what this installation did not change since the previous
version is refreshed, what it changed is kept and said, what the package withdrew is removed when untouched, the
pools and the secrets are the installation's. "The previous version" is the last package imported
(``<config>/.bundled/apps/<app>/``) or, for an application delivered with the applications' bundle, that
delivery's entities — so the first package of an application a customer already has is an ordinary upgrade.

It refuses, before writing anything: a package whose entities are not all its application's (it may not touch
another one), an entity of another application by the same name, an application name that would shadow a Python
module, a Liberty Next older than the one it needs, and — unless who imports it says they trust it — code that
differs from the one installed (Python runs on the server; a page runs in the users' browsers).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import logging
import re
import shutil
import sys
import tempfile
import tomllib
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterable

import tomli_w

from liberty.app_manifest import (
    MANIFEST_FILE,
    AppManifest,
    framework_too_old,
    load_manifest,
    plugins_dir_of,
    version_tuple,
)
from liberty.applications import (
    FRAMEWORK_APPS,
    PART_FILES,
    application_parts,
    load_docs,
    present_applications,
    read_choices,
    record_choice,
)
from liberty.config_merge import (
    BUNDLED_DIR,
    FileMergeReport,
    flatten,
    is_placeholder,
    merge_file,
    merge_jobs,
    set_path,
    _menu_items,
)

_log = logging.getLogger("liberty.app_package")

PACKAGE_FORMAT = 1
CONFIG_DIR = "config"
INFO_FILE = "package.json"
JOBS_FILE = "jobs.toml"
ACTIONS_FILE = "actions.toml"
#: The configuration files a package may carry (``jobs.toml`` beside them).
CONFIG_FILES = (*PART_FILES, ACTIONS_FILE)
#: Where the last imported package of each application is kept: ``<config>/.bundled/apps/<app>/``.
APPS_SNAPSHOT = "apps"

#: Never part of a package.
_SKIP_NAMES = frozenset({"__pycache__", ".DS_Store", "node_modules", ".git", ".pytest_cache", ".mypy_cache", ".claude"})
_SKIP_SUFFIXES = frozenset({".pyc", ".pyo"})
#: What runs: on the server (Python, a script) or in the users' browsers (a page).
CODE_SUFFIXES = frozenset({".py", ".js", ".mjs", ".sh"})
#: A package that is larger, or holds more files, is refused.
MAX_PACKAGE_BYTES = 300 * 1024 * 1024
MAX_PACKAGE_FILES = 20_000

#: The fields whose value is a secret wherever they sit (a pool, an API connector, one of its environments).
SECRET_FIELDS = frozenset({"password", "auth_password", "auth_token", "auth_jwt_key", "acting_user_key", "client_secret",
                           "api_key", "secret"})
_URL_PASSWORD = re.compile(r"(//[^:/@\s]+):[^@\s]*@")
_APP = re.compile(r"^[a-z0-9][a-z0-9_]*$")


class PackageError(ValueError):
    """A package that cannot be read, exported or imported — the message says why, in the operator's words."""


# ── small helpers ─────────────────────────────────────────────────────────────────────────────
def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_toml(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    return tomllib.loads(text) if text.strip() else {}


def _copy(value: Any) -> Any:
    return json.loads(json.dumps(value, default=str))


def _skipped(rel: PurePosixPath) -> bool:
    return any(part in _SKIP_NAMES for part in rel.parts) or rel.suffix in _SKIP_SUFFIXES


def folder_files(root: Path) -> list[str]:
    """The files of an application's folder a package carries (relative, ``/``-separated, sorted): everything but
    caches, its ``config/`` (the package's own) and the export's ``package.json``. A link is never followed."""
    out: list[str] = []
    if not root.is_dir():
        return out
    for p in sorted(root.rglob("*")):
        rel = PurePosixPath(p.relative_to(root).as_posix())
        if p.is_symlink() or not p.is_file() or _skipped(rel):
            continue
        if rel.parts[0] == CONFIG_DIR or str(rel) == INFO_FILE:
            continue
        out.append(str(rel))
    return out


def is_code(rel: str) -> bool:
    return PurePosixPath(rel).suffix.lower() in CODE_SUFFIXES


def shadows_a_module(app: str, plugins_root: Path) -> str | None:
    """Where a Python module of that name already comes from when it is not the application's own folder — the
    applications' folder is on ``sys.path``: an application named like a module would replace it. None when free."""
    if app in sys.stdlib_module_names or app in sys.builtin_module_names:
        return "the Python standard library"
    try:
        spec = importlib.util.find_spec(app)
    except (ImportError, ValueError):
        return None
    if spec is None:
        return None
    origin = spec.origin or (list(spec.submodule_search_locations or []) or [None])[0]
    if not origin:
        return None
    folder = Path(origin).resolve()
    folder = folder.parent if folder.is_file() else folder
    # this application's own folder — here, or another copy of it (a checkout on the path): an application, not a clash
    if folder == (Path(plugins_root).resolve() / app) or (folder.name == app and (
            (folder / MANIFEST_FILE).is_file() or (folder / "catalog" / "catalog.toml").is_file())):
        return None
    return str(origin)


# ── secrets ───────────────────────────────────────────────────────────────────────────────────
def blank_secrets(node: Any) -> int:
    """Blank, in place, every secret of *node*: an ``ENC:`` value, a field named as a secret (unless it is a
    ``${VAR}`` reference — the installation's own), a password written in an address. Returns how many."""
    n = 0
    if isinstance(node, dict):
        for k, v in list(node.items()):
            if isinstance(v, str):
                if v.startswith("ENC:") or (k in SECRET_FIELDS and v and not is_placeholder(v)):
                    node[k] = ""
                    n += 1
                elif k in ("url", "dsn", "address") and _URL_PASSWORD.search(v):
                    node[k] = _URL_PASSWORD.sub(r"\1@", v)
                    n += 1
            else:
                n += blank_secrets(v)
    elif isinstance(node, list):
        for item in node:
            n += blank_secrets(item)
    return n


# ── export ────────────────────────────────────────────────────────────────────────────────────
def action_refs(node: Any, known: Iterable[str]) -> set[str]:
    """The shared actions *node* calls: a ``call_action`` step's ``ref``, an API endpoint served by an ``action``."""
    known = set(known)
    out: set[str] = set()

    def walk(n: Any) -> None:
        if isinstance(n, dict):
            if n.get("type") == "call_action" and isinstance(n.get("ref"), str):
                out.add(n["ref"])
            if isinstance(n.get("action"), str) and n["action"] in known:
                out.add(n["action"])
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)

    walk(node)
    return out & known


def _doc_of(entities: dict[tuple[str, str], Any], filename: str) -> dict[str, Any]:
    """A configuration document holding *entities* (``{(kind, name): value}``, in their order)."""
    doc: dict[str, Any] = {}
    for (kind, name), value in entities.items():
        if kind.startswith("menu_item/"):
            _menu_items(doc, kind, name, _copy(value))
        else:
            set_path(doc, kind, name, _copy(value), filename)
    return doc


@dataclass
class AppConfig:
    """One application's configuration, as a package carries it."""

    app: str
    docs: dict[str, dict[str, Any]] = field(default_factory=dict)       # file → its document (only non-empty)
    jobs: dict[str, Any] | None = None
    actions: list[str] = field(default_factory=list)
    pools: list[str] = field(default_factory=list)
    shared: list[str] = field(default_factory=list)                     # what it uses of another application
    secrets_blanked: int = 0

    def counts(self) -> dict[str, int]:
        out = {f: len(flatten(d, f)) for f, d in self.docs.items()}
        if self.jobs and self.jobs.get("jobs"):
            out[JOBS_FILE] = len(self.jobs["jobs"])
        return out


def collect_app_config(docs: dict[str, dict[str, Any] | None], actions_doc: dict[str, Any] | None,
                       jobs_doc: dict[str, Any] | None, app: str, *, keep_pools: Iterable[str] = ("default",)) -> AppConfig:
    """*app*'s entities out of a configuration (*docs*: ``{file: parsed}`` of :data:`PART_FILES`), with the shared
    actions it calls and its jobs, secrets blanked. Pure."""
    parts = application_parts(docs, app, jobs=jobs_doc, keep_pools=set(keep_pools))
    if not parts.count:
        raise PackageError(f"{app!r} has nothing in this configuration: no menu, screen, connector or job carries its name")
    out = AppConfig(app=app, pools=list(parts.pools), shared=list(parts.shared))
    for filename in PART_FILES:
        keys = parts.keys(filename)
        if not keys:
            continue
        flat = flatten(docs.get(filename) or {}, filename)
        doc = _doc_of({k: v for k, v in flat.items() if k in keys}, filename)
        if filename == "connectors.toml":
            for conn in (doc.get("connectors") or {}).values():
                if isinstance(conn, dict):
                    conn.pop("targets", None)            # this installation's own servers
            out.secrets_blanked += blank_secrets(doc)
        if doc:
            out.docs[filename] = doc
    # the shared actions its entities call, and those these call in turn
    shared_actions = (actions_doc or {}).get("actions") or {}
    wanted = action_refs(out.docs, shared_actions)
    todo = list(wanted)
    while todo:
        for ref in action_refs(shared_actions.get(todo.pop()), shared_actions):
            if ref not in wanted:
                wanted.add(ref)
                todo.append(ref)
    if wanted:
        out.actions = sorted(wanted)
        out.docs[ACTIONS_FILE] = {"actions": {a: _copy(shared_actions[a]) for a in sorted(wanted)}}
        out.secrets_blanked += blank_secrets(out.docs[ACTIONS_FILE])
    mine = set(parts.jobs)
    jobs = [_copy(j) for j in (jobs_doc or {}).get("jobs") or [] if isinstance(j, dict) and str(j.get("id")) in mine]
    if jobs:
        out.jobs = {"jobs": jobs}
        out.secrets_blanked += blank_secrets(out.jobs)
    return out


@dataclass
class ExportResult:
    app: str
    version: str
    path: Path
    counts: dict[str, int]
    actions: list[str]
    pools: list[str]
    shared: list[str]
    secrets_blanked: int
    files: int
    code: int

    def to_dict(self) -> dict[str, Any]:
        return {**self.__dict__, "path": str(self.path)}


def write_package_folder(dest: Path, config: AppConfig, *, plugins_root: Path, version: str | None = None,
                         label: str | None = None, exported_by: str | None = None) -> Path:
    """Write *config* and the application's folder (``<plugins_root>/<app>``) as a package folder ``dest/<app>``
    (replaced when it exists). A manifest is written when the folder has none. Returns the package folder."""
    from liberty import __version__

    app = config.app
    target = Path(dest) / app
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    source = Path(plugins_root) / app
    for rel in folder_files(source):
        if rel == JOBS_FILE:                           # a plugin's own jobs file is the installer's: never carried
            continue
        out = target / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / rel, out)
    manifest = load_manifest(app, Path(plugins_root))
    data: dict[str, Any] = manifest.model_dump(exclude_defaults=True) if manifest is not None else {"id": app}
    data["id"] = app
    if version:
        data["version"] = version
    if label and not data.get("label"):
        data["label"] = label
    if manifest is None or (version and version != manifest.version) or (label and not manifest.label):
        (target / MANIFEST_FILE).write_text(tomli_w.dumps(data), encoding="utf-8")
    cdir = target / CONFIG_DIR
    cdir.mkdir()
    for filename, doc in config.docs.items():
        (cdir / filename).write_text(tomli_w.dumps(doc, multiline_strings=True), encoding="utf-8")
    if config.jobs:
        (cdir / JOBS_FILE).write_text(tomli_w.dumps(config.jobs, multiline_strings=True), encoding="utf-8")
    files = {rel: _digest(target / rel) for rel in folder_files(target)}
    info = {
        "format": PACKAGE_FORMAT, "app": app, "version": data.get("version") or "",
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "exported_with": __version__, "exported_by": exported_by or "",
        "config": config.counts(), "actions": config.actions, "pools": config.pools, "uses": config.shared,
        "secrets_blanked": config.secrets_blanked, "files": files,
    }
    (target / INFO_FILE).write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    return target


def zip_folder(folder: Path, out: Path) -> Path:
    """Zip a package folder (``…/<app>``) into *out*, its files under ``<app>/``, in a stable order."""
    folder = Path(folder)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(folder.rglob("*")):
            rel = PurePosixPath(p.relative_to(folder).as_posix())
            if p.is_symlink() or not p.is_file() or _skipped(rel):
                continue
            zf.write(p, f"{folder.name}/{rel}")
    return out


def package_name(app: str, version: str | None) -> str:
    return f"{app}-{version}.zip" if version else f"{app}.zip"


# ── where things are, from the settings ───────────────────────────────────────────────────────
@dataclass
class Places:
    """The live files of an installation, from its settings."""

    config_dir: Path
    paths: dict[str, Path]                 # file → the live file (PART_FILES + actions.toml)
    jobs: Path
    plugins: Path
    keep_pools: set[str]

    @classmethod
    def of(cls, settings: Any) -> "Places":
        from liberty.jobs.applications import config_dir, framework_pools, jobs_path, live_paths

        cdir = config_dir(settings)
        paths = dict(live_paths(settings))
        actions = getattr(getattr(settings, "actions", None), "config_path", None)
        paths[ACTIONS_FILE] = Path(actions) if actions else Path(settings.connectors.config_path).with_name(ACTIONS_FILE)
        return cls(config_dir=cdir, paths=paths, jobs=jobs_path(settings), plugins=plugins_dir_of(cdir),
                   keep_pools=framework_pools(settings))

    def docs(self, *, strict: bool = True) -> dict[str, dict[str, Any] | None]:
        return load_docs(self.paths, strict=strict)

    def jobs_doc(self) -> dict[str, Any] | None:
        return load_docs({JOBS_FILE: self.jobs})[JOBS_FILE]

    @property
    def snapshot_dir(self) -> Path:
        return self.config_dir / BUNDLED_DIR / APPS_SNAPSHOT


def export_application(app: str, settings: Any, out: Path, *, as_folder: bool = False, version: str | None = None,
                       who: str | None = None) -> ExportResult:
    """Export *app* from the installation *settings* describes: a zip at *out* (a folder there with *as_folder*)."""
    if app in FRAMEWORK_APPS:
        raise PackageError(f"{app!r} is the framework's own: it travels with Liberty Next, not as a package")
    if not _APP.match(app or ""):
        raise PackageError(f"{app!r} is not an application name")
    places = Places.of(settings)
    docs = places.docs()
    actions_doc = docs.pop(ACTIONS_FILE, None)
    config = collect_app_config(docs, actions_doc, places.jobs_doc(), app, keep_pools=places.keep_pools)
    manifest = load_manifest(app, places.plugins)
    from liberty.applications import label_of, shipped_declaration

    label = label_of(app, shipped_declaration(places.config_dir))
    version = version or (manifest.version if manifest else "") or None
    with tempfile.TemporaryDirectory(prefix="liberty-export-") as tmp:
        folder = write_package_folder(Path(tmp), config, plugins_root=places.plugins, version=version,
                                      label=label if label != app else None, exported_by=who)
        files = folder_files(folder)
        if as_folder:
            dest = Path(out) / app
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(folder, dest)
            path = dest
        else:
            path = zip_folder(folder, Path(out))
    return ExportResult(app=app, version=version or "", path=path, counts=config.counts(), actions=config.actions,
                        pools=config.pools, shared=config.shared, secrets_blanked=config.secrets_blanked,
                        files=len(files), code=sum(1 for f in files if is_code(f)))


# ── a package, opened ─────────────────────────────────────────────────────────────────────────
@dataclass
class Package:
    """A package opened from a zip or a folder: its application folder, manifest, configuration and files."""

    root: Path
    manifest: AppManifest
    docs: dict[str, dict[str, Any]]
    jobs: dict[str, Any] | None
    info: dict[str, Any]
    files: list[str]
    _tmp: Any = None
    source: Path | None = None                         # the zip it was opened from (None: a folder)

    @property
    def app(self) -> str:
        return self.manifest.id

    @property
    def version(self) -> str:
        return self.manifest.version or str(self.info.get("version") or "")

    @property
    def code(self) -> list[str]:
        return [f for f in self.files if is_code(f)]

    def close(self) -> None:
        if self._tmp is not None:
            self._tmp.cleanup()
            self._tmp = None

    def __enter__(self) -> "Package":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


def _extract(zip_path: Path, into: Path) -> None:
    """Unzip *zip_path* into *into*, refusing what could leave it (an absolute path, ``..``, a link) and what is
    too large."""
    try:
        zf = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise PackageError(f"not a package (a zip file): {exc}") from exc
    with zf:
        members = zf.infolist()
        if len(members) > MAX_PACKAGE_FILES:
            raise PackageError(f"too many files in the package ({len(members)}; {MAX_PACKAGE_FILES} at most)")
        if sum(m.file_size for m in members) > MAX_PACKAGE_BYTES:
            raise PackageError(f"the package unpacks to more than {MAX_PACKAGE_BYTES // (1024 * 1024)} MB")
        for m in members:
            name = m.filename
            rel = PurePosixPath(name)
            if name.startswith("/") or "\\" in name or ".." in rel.parts or re.match(r"^[A-Za-z]:", name):
                raise PackageError(f"the package holds a file outside its folder: {name!r}")
            if (m.external_attr >> 16) & 0o170000 == 0o120000:
                raise PackageError(f"the package holds a link: {name!r}")
        zf.extractall(into)


def open_package(path: Path | str) -> Package:
    """Open a package: a zip (unpacked in a temporary folder, removed by :meth:`Package.close`) or a folder — the
    application's folder itself, or a folder holding only it. Its manifest is required and must name its folder;
    its configuration files must be ones a package may carry, and valid TOML."""
    path = Path(path)
    tmp = None
    if path.is_file():
        tmp = tempfile.TemporaryDirectory(prefix="liberty-package-")
        _extract(path, Path(tmp.name))
        base = Path(tmp.name)
    elif path.is_dir():
        base = path
    else:
        raise PackageError(f"no package at {path}")
    try:
        if (base / MANIFEST_FILE).is_file():
            root = base
        else:
            subs = [p for p in base.iterdir() if p.is_dir() and p.name not in _SKIP_NAMES and not p.name.startswith(".")]
            if len(subs) != 1 or not (subs[0] / MANIFEST_FILE).is_file():
                raise PackageError("a package holds one application folder with its manifest.toml — none found")
            root = subs[0]
        manifest = load_manifest(root.name, root.parent)
        if manifest is None:
            raise PackageError(f"{root.name}/manifest.toml is missing, invalid or names another application "
                               f"(its id must be {root.name!r})")
        docs: dict[str, dict[str, Any]] = {}
        jobs = None
        cdir = root / CONFIG_DIR
        if cdir.is_dir():
            for p in sorted(cdir.iterdir()):
                if p.name in _SKIP_NAMES or p.name.startswith("."):
                    continue
                if p.name not in (*CONFIG_FILES, JOBS_FILE):
                    raise PackageError(f"config/{p.name} is not a file a package may carry "
                                       f"({', '.join((*CONFIG_FILES, JOBS_FILE))})")
                try:
                    doc = _load_toml(p) or {}
                except tomllib.TOMLDecodeError as exc:
                    raise PackageError(f"config/{p.name} is not valid TOML: {exc}") from exc
                if p.name == JOBS_FILE:
                    jobs = doc
                elif doc:
                    docs[p.name] = doc
        info: dict[str, Any] = {}
        if (root / INFO_FILE).is_file():
            try:
                info = json.loads((root / INFO_FILE).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                info = {}
        return Package(root=root, manifest=manifest, docs=docs, jobs=jobs, info=info, files=folder_files(root), _tmp=tmp,
                       source=path if path.is_file() else None)
    except BaseException:
        if tmp is not None:
            tmp.cleanup()
        raise


def foreign_entities(pkg: Package) -> list[str]:
    """What the package carries that is not its application's — a package may only bring its own (its shared
    actions and the pools of its connectors aside)."""
    app = pkg.app
    parts = application_parts(pkg.docs, app, jobs=pkg.jobs, keep_pools=set())
    out: list[str] = []
    for filename, doc in pkg.docs.items():
        if filename == ACTIONS_FILE:
            continue
        for kind, name in flatten(doc, filename):
            if kind == "pool" or kind.endswith("/shared"):
                continue
            if (kind, name) not in parts.keys(filename):
                out.append(f"{filename} — {kind}: {name}")
    for job in (pkg.jobs or {}).get("jobs") or []:
        if not isinstance(job, dict):
            continue
        owner = job.get("package")
        if owner:
            if owner != app:
                out.append(f"{JOBS_FILE} — job: {job.get('id')} (delivered by {owner})")
        elif [str(a) for a in job.get("applications") or []] != [app]:
            out.append(f"{JOBS_FILE} — job: {job.get('id')} (its applications must be [\"{app}\"], or package = \"{app}\")")
    return out


# ── import: the plan ──────────────────────────────────────────────────────────────────────────
@dataclass
class ImportPlan:
    app: str
    version: str
    installed: bool                                   # the application is in this configuration already
    installed_version: str = ""
    previous: str = "none"                            # what "the previous version" is: package | delivery | none
    files: list[FileMergeReport] = field(default_factory=list)
    jobs: FileMergeReport | None = None
    merged: dict[str, dict[str, Any]] = field(default_factory=dict)     # file → merged document (changed files only)
    merged_jobs: dict[str, Any] | None = None
    problems: list[str] = field(default_factory=list)                   # refused: nothing is written
    warnings: list[str] = field(default_factory=list)
    code_changed: list[str] = field(default_factory=list)               # code files new or different from the installed
    code_removed: list[str] = field(default_factory=list)
    needs_trust: bool = False
    older: bool = False                               # an older version than the installed one: going back
    liberty: str = ""

    @property
    def changes(self) -> int:
        reports = [*self.files, *([self.jobs] if self.jobs else [])]
        return sum(len(r.added) + len(r.refreshed) + len(r.refreshed_forced) + len(r.removed) + len(r.reordered)
                   for r in reports)

    def to_dict(self) -> dict[str, Any]:
        return {
            "app": self.app, "version": self.version, "installed": self.installed,
            "installed_version": self.installed_version, "previous": self.previous,
            "files": [r.to_dict() for r in self.files], "jobs": self.jobs.to_dict() if self.jobs else None,
            "problems": list(self.problems), "warnings": list(self.warnings),
            "code_changed": list(self.code_changed), "code_removed": list(self.code_removed),
            "needs_trust": self.needs_trust, "older": self.older, "liberty": self.liberty, "changes": self.changes,
        }

    def summary(self) -> str:
        lines = [f"{self.app} {self.version or '(no version)'} — "
                 + ("upgrade" if self.installed else "new on this installation")
                 + (f" (installed: {self.installed_version})" if self.installed_version else "")
                 + f"; previous version known from: {self.previous}"]
        for r in [*self.files, *([self.jobs] if self.jobs else [])]:
            if r.changed or r.kept_modified or r.kept_withdrawn or r.kept_override:
                lines.append(f"  {r.file}: {r.summary()}")
                for label in r.kept_modified + r.kept_withdrawn:
                    lines.append(f"    kept (changed here): {label}")
        if self.code_changed or self.code_removed:
            lines.append(f"  code: {len(self.code_changed)} file(s) new or changed, {len(self.code_removed)} removed")
        lines += [f"  warning: {w}" for w in self.warnings]
        lines += [f"  REFUSED: {p}" for p in self.problems]
        return "\n".join(lines)


def _snapshot_of(places: Places, app: str, pkg: Package | None = None
                 ) -> tuple[dict[str, dict[str, Any] | None], dict[str, Any] | None, str]:
    """The previous version of *app*'s configuration: the last package imported, else the delivery's entities of it
    (the applications' bundle, ``<config>/.bundled/``) — those the package *pkg* carries, by their keys, when it is
    given (a piece several applications shared, which this package now delivers, is the delivery's too) —, else
    nothing."""
    snap = places.snapshot_dir / app / CONFIG_DIR
    if snap.is_dir():
        docs = {f: _load_toml(snap / f) for f in CONFIG_FILES}
        return docs, _load_toml(snap / JOBS_FILE), "package"
    bundled = places.config_dir / BUNDLED_DIR
    if bundled.is_dir() and any((bundled / f).is_file() for f in PART_FILES):
        bdocs = load_docs({f: bundled / f for f in CONFIG_FILES}, strict=False)
        bactions = bdocs.pop(ACTIONS_FILE, None)
        bjobs = _load_toml(bundled / "plugins" / places.jobs.parent.name / places.jobs.name)
        if pkg is not None:
            from liberty.config_merge import without_entities

            docs: dict[str, Any] = {}
            for filename, doc in pkg.docs.items():
                prev = bdocs.get(filename) if filename != ACTIONS_FILE else bactions
                if not prev:
                    continue
                kept = without_entities(prev, set(flatten(prev, filename)) - set(flatten(doc, filename)), filename)
                if flatten(kept, filename):
                    docs[filename] = kept
            ids = {str(j.get("id")) for j in (pkg.jobs or {}).get("jobs") or []}
            jobs = {"jobs": [j for j in (bjobs or {}).get("jobs") or [] if str(j.get("id")) in ids]} if bjobs else None
            return docs, jobs, "delivery"
        try:
            config = collect_app_config(bdocs, bactions, bjobs, app, keep_pools=places.keep_pools)
        except PackageError:
            return {}, None, "none"
        # secrets are blanked in the delivery already; compared with the live values restored (config_merge)
        return dict(config.docs), config.jobs, "delivery"
    return {}, None, "none"


def installed_applications(places: Places) -> set[str]:
    """The applications installed here: those the configuration holds, and those recorded as installed from a package
    (an application handed over by the delivery is one before its configuration names it as its own)."""
    live = places.docs(strict=False)
    present = present_applications({f: d for f, d in live.items() if f != ACTIONS_FILE})
    return present | {a for a, c in read_choices(places.config_dir).items()
                      if c.get("state") == "added" and c.get("source") == "package"}


def installed_version(places: Places, app: str) -> str:
    """The version of *app* installed here: the last package imported, else its manifest's, else the version of the
    applications' delivery it came with (its manifest says none). Empty when none is known."""
    choice = read_choices(places.config_dir).get(app) or {}
    if choice.get("source") == "package" and choice.get("version"):
        return str(choice["version"])
    manifest = load_manifest(app, places.plugins)
    if manifest is not None and manifest.version:
        return manifest.version
    if manifest is not None:                                # delivered with the bundle, whose version it carries
        from liberty.config_merge import apps_version

        return apps_version(places.config_dir) or ""
    return ""


def _installed_files(places: Places, app: str) -> dict[str, str]:
    """``{file: digest}`` of the last package imported (empty without one)."""
    info = places.snapshot_dir / app / INFO_FILE
    try:
        data = json.loads(info.read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in (data.get("files") or {}).items()}
    except (OSError, ValueError):
        return {}


def plan_import(pkg: Package, settings: Any, *, places: Places | None = None, force: bool = False) -> ImportPlan:
    """What importing *pkg* would do to the installation *settings* describes — nothing is written. *force*: the
    package's version of every entity it carries wins, even one this installation changed (a developer's own
    installation, where the package is their work: ``liberty-app import --force``); an override flag still wins."""
    from liberty import __version__

    places = places or Places.of(settings)
    app = pkg.app
    live = places.docs(strict=False)
    live_jobs = places.jobs_doc()
    present = present_applications({f: d for f, d in live.items() if f != ACTIONS_FILE}) | installed_applications(places)
    installed = app in present
    plan = ImportPlan(app=app, version=pkg.version, installed=installed,
                      installed_version=installed_version(places, app) if installed else "", liberty=pkg.manifest.liberty)
    # the applications it needs, installed first — and recent enough
    for need, oldest in pkg.manifest.requirements():
        if need not in present and need not in FRAMEWORK_APPS:
            plan.problems.append(f"{app} needs the application {need}"
                                 + (f" {oldest} or later" if oldest else "") + ": install it first")
        elif oldest:
            have = installed_version(places, need)
            if have and version_tuple(have) < version_tuple(oldest):
                plan.problems.append(f"{app} needs {need} {oldest} or later; installed here: {have}")
    # its version against the installed one: going back is said (and confirmed), the same number with another content too
    if installed and pkg.version and plan.installed_version:
        if version_tuple(pkg.version) < version_tuple(plan.installed_version):
            plan.older = True
            plan.warnings.append(f"{pkg.version} is older than the installed {plan.installed_version}: importing it goes back")

    if app in FRAMEWORK_APPS:
        plan.problems.append(f"{app!r} is the framework's own: it comes with Liberty Next")
    where = shadows_a_module(app, places.plugins)
    if where:
        plan.problems.append(f"the name {app!r} is a Python module already ({where}): the application must be renamed")
    if framework_too_old(pkg.manifest.liberty, __version__):
        plan.problems.append(f"{app} needs Liberty Next {pkg.manifest.liberty} or later; this server runs {__version__}")
    if int(pkg.info.get("format") or PACKAGE_FORMAT) > PACKAGE_FORMAT:
        plan.problems.append(f"the package is of a newer format ({pkg.info.get('format')}) than this Liberty Next reads "
                             f"({PACKAGE_FORMAT}): upgrade Liberty Next first")
    plan.problems += [f"not {app}'s: {f}" for f in foreign_entities(pkg)]

    # an entity of another application by the same name is never taken over — one no application owns here (a
    # piece several of them shared, which this package now delivers: `package = "<app>"`) is
    live_docs = {f: d for f, d in live.items() if f != ACTIONS_FILE}
    others_keys: dict[str, set[Any]] = {}
    others_jobs: set[str] = set()
    for other in sorted(present - {app}):
        op = application_parts(live_docs, other, jobs=live_jobs, keep_pools=places.keep_pools)
        for f, ks in op.entities.items():
            others_keys.setdefault(f, set()).update(ks)
        others_jobs |= set(op.jobs)
    for filename, doc in pkg.docs.items():
        if filename == ACTIONS_FILE:
            continue
        here = flatten(live.get(filename) or {}, filename)
        for key in flatten(doc, filename):
            kind, name = key
            if kind == "pool" or kind.endswith("/shared") or key not in here:
                continue
            if key in others_keys.get(filename, set()):
                plan.problems.append(f"{filename} — {kind}: {name} exists here and is not {app}'s")
    for job in (pkg.jobs or {}).get("jobs") or []:
        jid = str(job.get("id"))
        if jid in others_jobs:
            plan.problems.append(f"{JOBS_FILE} — job: {jid} exists here and is not {app}'s")

    prev_docs, prev_jobs, plan.previous = _snapshot_of(places, app, pkg)
    # a secret the export blanked takes this installation's own value (connectors.toml: config_merge does it); one
    # still blank is said — it is set here after the import
    pkg_docs = {f: (d if f == "connectors.toml" else _with_live_values(d, live.get(f), f)) for f, d in pkg.docs.items()}
    pkg_jobs = _jobs_with_live_values(pkg.jobs, live_jobs)
    plan.warnings += [f"{where}: empty in the package — set it after the import" for where in _blank_secrets_in(pkg_docs, pkg_jobs)]
    for filename in CONFIG_FILES:
        wheel = pkg_docs.get(filename)
        prev = prev_docs.get(filename)
        if wheel is None and prev is None:
            continue
        merged, rep = merge_file(filename, wheel or {}, live.get(filename), prev, force_vendor=force)
        rep.file = filename
        rep.kept_custom = []           # what is not the package's (the other applications', this installation's own)
        plan.files.append(rep)
        if rep.changed or live.get(filename) is None:
            plan.merged[filename] = merged
    if pkg_jobs is not None or prev_jobs is not None:
        merged_jobs, jrep = merge_jobs(pkg_jobs or {"jobs": []}, live_jobs, prev_jobs, filename=JOBS_FILE,
                                       force_vendor=force)
        # the other applications' jobs are not this package's business: not reported as "custom"
        jrep.kept_custom = []
        plan.jobs = jrep
        if jrep.changed:
            plan.merged_jobs = merged_jobs

    new_pools = sorted({n for _k, n in flatten(pkg.docs.get("connectors.toml") or {}, "connectors.toml")
                        if _k == "pool"} - set((live.get("connectors.toml") or {}).get("pools") or {}))
    for p in new_pools:
        plan.warnings.append(f"pool {p} is new here: set its address and password in Liberty Next → Administer → Pools "
                             "(a package carries no password)")
    for name, conn in ((pkg.docs.get("connectors.toml") or {}).get("connectors") or {}).items():
        if isinstance(conn, dict) and conn.get("pool") in places.keep_pools:
            plan.warnings.append(f"connector {name} runs on Liberty's own database (pool {conn.get('pool')})")
    licensed, sold_with = licensing_of(app, (pkg.docs.get("connectors.toml") or {}).get("connectors") or {})
    if licensed:
        from liberty.licensing import covers_application, settings_license

        try:
            held = settings_license(settings)
        except AttributeError:                              # settings without a licence section: none held
            held = None
        if not covers_application(held, app, sold_with):
            plan.warnings.append(f"{app} needs a licence this installation does not have: imported, it stays hidden until "
                                 "a licence key covers it (Settings → App → Licence keys)")

    # code: what is new or different from what is installed
    dest = places.plugins / app
    previous_files = _installed_files(places, app)
    for rel in pkg.code:
        here = dest / rel
        if not here.is_file() or _digest(here) != _digest(pkg.root / rel):
            plan.code_changed.append(rel)
    plan.code_removed = sorted(r for r in previous_files if r not in set(pkg.files) and is_code(r))
    plan.needs_trust = bool(plan.code_changed)
    if (installed and pkg.version and pkg.version == plan.installed_version
            and (plan.changes or plan.code_changed or plan.code_removed)):
        plan.warnings.append(f"the same version ({pkg.version}) as the installed one, with another content")
    return plan


def _with_live_values(doc: dict[str, Any], live: dict[str, Any] | None, filename: str) -> dict[str, Any]:
    """*doc* with each entity's blanked secrets filled from the same entity of *live* (config_merge.restore_blanked)."""
    from liberty.config_merge import restore_blanked

    if not live:
        return doc
    here = flatten(live, filename)
    out: dict[str, Any] = {}
    for (kind, name), value in flatten(doc, filename).items():
        value = _copy(value)
        if (kind, name) in here:
            restore_blanked(value, here[(kind, name)])
        if kind.startswith("menu_item/"):
            _menu_items(out, kind, name, value)
        else:
            set_path(out, kind, name, value, filename)
    return out


def _jobs_with_live_values(jobs: dict[str, Any] | None, live: dict[str, Any] | None) -> dict[str, Any] | None:
    """The package's jobs, each one's blanked secrets filled from the live job of the same id."""
    from liberty.config_merge import restore_blanked

    if jobs is None:
        return None
    by_id = {str(j.get("id")): j for j in (live or {}).get("jobs") or [] if isinstance(j, dict)}
    out = _copy(jobs)
    for job in out.get("jobs") or []:
        if isinstance(job, dict) and str(job.get("id")) in by_id:
            restore_blanked(job, by_id[str(job.get("id"))])
            live_steps = {st.get("name"): st for st in by_id[str(job.get("id"))].get("steps") or [] if isinstance(st, dict)}
            for step in job.get("steps") or []:               # restore_blanked leaves arrays: the steps one by one, by name
                if isinstance(step, dict) and step.get("name") in live_steps:
                    restore_blanked(step, live_steps[step.get("name")])
    return out


def _blank_secrets_in(docs: dict[str, dict[str, Any]], jobs: dict[str, Any] | None) -> list[str]:
    """Where a secret field is still empty (its value to be set after the import): ``file — entity: field path``."""
    out: list[str] = []

    def walk(node: Any, where: str, path: str) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k in SECRET_FIELDS and v == "":
                    out.append(f"{where}: {path + k}")
                else:
                    walk(v, where, f"{path}{k}.")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, where, f"{path.rstrip('.')}[{i}].")

    for filename, doc in docs.items():
        if filename == "connectors.toml":
            continue                                   # the pools' and connectors' secrets: said by the pools' warning
        for (kind, name), value in flatten(doc, filename).items():
            walk(value, f"{filename} — {kind}: {name}", "")
    for job in (jobs or {}).get("jobs") or []:
        if isinstance(job, dict):
            walk(job, f"{JOBS_FILE} — job: {job.get('id')}", "")
    return out


# ── import: apply ─────────────────────────────────────────────────────────────────────────────
def _apply_entities(filename: str, merged: dict[str, Any]):  # noqa: ANN202 — a closure for jobs.applications._edited
    """The change that makes a live document (tomlkit's, comments kept, or a plain dict) hold *merged*, entity by
    entity: those that differ set, those gone removed, the menus' entries in the merged order."""
    from liberty.config_merge import drop_entity

    target = flatten(merged, filename)

    def change(doc: Any) -> None:
        here = flatten(_copy(doc), filename)
        for key, value in target.items():
            if key not in here or json.dumps(here[key], sort_keys=True, default=str) != json.dumps(value, sort_keys=True, default=str):
                kind, name = key
                if kind.startswith("menu_item/"):
                    _menu_items(doc, kind, name, _copy(value))
                else:
                    set_path(doc, kind, name, _copy(value), filename)
        for key in here:
            if key not in target:
                drop_entity(doc, key[0], key[1], filename)
        if filename == "menus.toml":
            for app, menu in (merged.get("menus") or {}).items():
                if isinstance(menu, dict) and isinstance(menu.get("items"), list) and app in (doc.get("menus") or {}):
                    order = [str(it.get("id")) for it in menu["items"] if isinstance(it, dict)]
                    items = doc["menus"][app].get("items") or []
                    by_id = {str(it.get("id")): it for it in items if isinstance(it, dict)}
                    if set(by_id) == set(order) and [str(it.get("id")) for it in items] != order:
                        doc["menus"][app]["items"] = [by_id[i] for i in order]
        for k, v in merged.items():               # top-level settings the live file lacked
            if k not in doc and not isinstance(v, dict):
                doc[k] = v

    return change


def _apply_jobs(merged: dict[str, Any]):  # noqa: ANN202
    """The change that makes the live jobs document hold *merged*'s jobs: changed ones replaced in place, new ones
    appended, withdrawn ones removed — the other jobs, their order and the file's comments kept."""
    import tomlkit

    target = {str(j["id"]): j for j in merged.get("jobs") or [] if isinstance(j, dict) and j.get("id")}

    def change(doc: Any) -> None:
        jobs = doc.get("jobs")
        if jobs is None:
            doc["jobs"] = tomlkit.aot() if isinstance(doc, tomlkit.TOMLDocument) else []
            jobs = doc["jobs"]
        present = [str(j.get("id")) for j in jobs]
        for i in reversed(range(len(present))):
            jid = present[i]
            if jid not in target:
                del jobs[i]
            elif json.dumps(_copy(jobs[i]), sort_keys=True, default=str) != json.dumps(target[jid], sort_keys=True, default=str):
                jobs[i] = tomlkit.item(_copy(target[jid])) if isinstance(doc, tomlkit.TOMLDocument) else _copy(target[jid])
        for jid, job in target.items():
            if jid not in present:
                if isinstance(doc, tomlkit.TOMLDocument):
                    table = tomlkit.item(_copy(job))
                    table.trivia.indent = "\n"
                    jobs.append(table)
                else:
                    jobs.append(_copy(job))

    return change


def _rewritten(filename: str, path: Path, change: Any) -> str:
    """The text of *path* once *change* is applied, written as the Studio writes it: connectors.toml through tomlkit
    (its comments kept), every other file through tomllib + plain tomli_w (the builders' form, CLAUDE.md) — so an
    import and a Studio save give the same file."""
    from liberty.jobs.applications import _edited

    if filename == "connectors.toml":
        return _edited(filename, path, change)
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    doc = tomllib.loads(text) if text.strip() else {}
    change(doc)
    out = tomli_w.dumps(doc)
    tomllib.loads(out)
    return out


def install_code(pkg: Package, dest: Path, previous: Iterable[str]) -> tuple[int, int]:
    """Copy the package's files into the application's folder *dest*; remove those the previous package had and this
    one has not. A file this installation added itself is never touched. Returns ``(written, removed)``."""
    written = removed = 0
    keep = set(pkg.files)
    for rel in pkg.files:
        src, out = pkg.root / rel, dest / rel
        if out.is_file() and _digest(out) == _digest(src):
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, out)
        written += 1
    for rel in previous:
        if rel in keep:
            continue
        p = dest / rel
        if p.is_file() and not p.is_symlink():
            p.unlink()
            removed += 1
    return written, removed


def forget_modules(app: str) -> int:
    """Drop *app*'s modules from ``sys.modules``: the next call imports the new code. Returns how many."""
    names = [m for m in list(sys.modules) if m == app or m.startswith(app + ".")]
    for m in names:
        sys.modules.pop(m, None)
    importlib.invalidate_caches()
    return len(names)


@dataclass
class ImportResult:
    app: str
    version: str
    written: dict[str, int] = field(default_factory=dict)
    code_written: int = 0
    code_removed: int = 0
    plan: ImportPlan | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"app": self.app, "version": self.version, "written": dict(self.written), "code_written": self.code_written,
                "code_removed": self.code_removed, "plan": self.plan.to_dict() if self.plan else None}


def apply_import(pkg: Package, settings: Any, *, trust_code: bool = False, who: str | None = None,
                 versions: Any = None, plan: ImportPlan | None = None, force: bool = False,
                 allow_older: bool = False, run: str | None = None) -> ImportResult:
    """Import *pkg* into the installation *settings* describes (:func:`plan_import` first — refused, nothing
    written, on a problem, or on changed code without *trust_code*). Each file is kept in the configuration history
    before it is written; the package's configuration is recorded under ``<config>/.bundled/apps/<app>/`` (the
    previous version of the next import) and the application as added in ``applications.local.toml``. The caller
    reloads the configuration (and runs the install jobs)."""
    from liberty.jobs.applications import _edited, _write

    places = Places.of(settings)
    plan = plan or plan_import(pkg, settings, places=places, force=force)
    if plan.problems:
        raise PackageError("refused, nothing written — " + "; ".join(plan.problems))
    if plan.older and not allow_older:
        raise PackageError(f"{pkg.version} is older than the installed {plan.installed_version}: going back is done only "
                           "when asked (go back to this version)")
    if plan.needs_trust and not trust_code:
        raise PackageError(f"the package brings code ({len(plan.code_changed)} file(s) new or changed — Python runs on "
                           "this server, a page in the users' browsers): import it only from a source you trust, and "
                           "say so (trust the code)")
    app = pkg.app
    comment = f"importing the application {app}" + (f" {pkg.version}" if pkg.version else "")
    result = ImportResult(app=app, version=pkg.version, plan=plan)
    for filename, merged in plan.merged.items():
        path = places.paths[filename]
        _write(path, _rewritten(filename, path, _apply_entities(filename, merged)), versions=versions, who=who, comment=comment)
        result.written[filename] = 1
    if plan.merged_jobs is not None:
        _write(places.jobs, _edited(JOBS_FILE, places.jobs, _apply_jobs(plan.merged_jobs)), versions=versions, who=who,
               comment=comment)
        result.written[JOBS_FILE] = 1
    previous = _installed_files(places, app)
    result.code_written, result.code_removed = install_code(pkg, places.plugins / app, previous)
    # what the next import compares with: this package's configuration, files and version
    snap = places.snapshot_dir / app
    if snap.exists():
        shutil.rmtree(snap)
    (snap / CONFIG_DIR).mkdir(parents=True)
    for filename, doc in pkg.docs.items():
        (snap / CONFIG_DIR / filename).write_text(tomli_w.dumps(doc, multiline_strings=True), encoding="utf-8")
    if pkg.jobs is not None:
        (snap / CONFIG_DIR / JOBS_FILE).write_text(tomli_w.dumps(pkg.jobs, multiline_strings=True), encoding="utf-8")
    (snap / INFO_FILE).write_text(json.dumps({
        "app": app, "version": pkg.version, "imported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "imported_by": who or "", "files": {rel: _digest(pkg.root / rel) for rel in pkg.files},
    }, indent=2), encoding="utf-8")
    record_choice(places.config_dir, app, "added", who=who, extra={"source": "package", "version": pkg.version})
    _journal(places, app, plan, pkg.version, who=who, run=run, written=result.written)
    if pkg.source is not None:                          # kept: the versions of an application, to go back to one
        try:
            keep_in_library(pkg.source, places.config_dir)
        except OSError as exc:
            _log.warning("app package: %s not kept in the library (%s)", pkg.source.name, exc)
    forget_modules(app)
    _log.info("app package: %s %s imported (%s)", app, pkg.version, ", ".join(result.written) or "configuration unchanged")
    return result


def _journal(places: Places, app: str, plan: ImportPlan, version: str, *, who: str | None, run: str | None,
             written: dict[str, int]) -> None:
    """The import in the upgrade journal (Liberty Next → Deploy → History → Upgrades, and the application's own history
    on Liberty → Applications): component *app*, ``install`` / ``upgrade`` / ``rollback``, from → to, who, the run whose
    log it is (``run <id>`` in the summary). Best effort: the import is done."""
    try:
        from liberty.versioning import ConfigVersionStore

        kind = "install" if not plan.installed else "rollback" if plan.older else "upgrade"
        summary = ("package import — " + (", ".join(written) or "configuration unchanged")
                   + (f" (run {run})" if run else ""))
        ConfigVersionStore(places.config_dir).record_upgrade(
            component=app, kind=kind, from_version=plan.installed_version or None, to_version=version or "?",
            summary=summary, who=who or "liberty-app")
    except Exception as exc:  # noqa: BLE001 — the journal never fails an import
        _log.warning("app package: %s's import not journaled (%s)", app, exc)


# ── the library: the packages kept here ───────────────────────────────────────────────────────
#: The packages an installation keeps — each one imported here, and any put there by hand: ``<config>/../packages``
#: (beside plugins/ and data/; ``/apps/packages`` in the Docker layout, inside the mounted volume).
LIBRARY_DIR = "packages"
#: A package's figures, from its package.json counts: the file → the key Liberty Next → Applications names it by.
_FIGURE_OF = {"screens.toml": "screens", "menus.toml": "menu", "dashboards.toml": "dashboards", "explorer.toml": "explorer",
              JOBS_FILE: "jobs", "roles.toml": "roles", "interfaces.toml": "interfaces"}
_LIBRARY_CACHE: dict[tuple[str, int, int], dict[str, Any] | None] = {}


def library_dir(config_dir: Path | str) -> Path:
    return Path(config_dir).parent / LIBRARY_DIR


def keep_in_library(zip_path: Path, config_dir: Path | str) -> Path:
    """Keep a package in the library as ``<app>-<version>.zip`` (the same bytes already there: nothing to do; another
    package of the same name: the new one stamped). Returns where it is."""
    info = package_info(zip_path)
    if info is None:
        raise OSError(f"{zip_path.name} is not a package")
    lib = library_dir(config_dir)
    lib.mkdir(parents=True, exist_ok=True)
    target = lib / package_name(info["app"], info["version"] or None)
    if target.is_file():
        if _digest(target) == _digest(zip_path):
            return target
        target = lib / f"{target.stem}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}.zip"
    shutil.copy2(zip_path, target)
    return target


def package_info(zip_path: Path) -> dict[str, Any] | None:
    """What a zipped package says of itself, read without unpacking it: ``{file, app, version, label, l, author,
    liberty, requires, pitch, pitch_l, figures, size, at}`` — None for a file that is no package. Cached per file
    (name, size, time)."""
    try:
        st = zip_path.stat()
    except OSError:
        return None
    key = (str(zip_path), st.st_size, int(st.st_mtime))
    if key in _LIBRARY_CACHE:
        return _LIBRARY_CACHE[key]
    out: dict[str, Any] | None = None
    try:
        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
            tops = {n.split("/", 1)[0] for n in names if "/" in n}
            app = next((t for t in sorted(tops) if f"{t}/{MANIFEST_FILE}" in names), None)
            if app is not None:
                manifest = AppManifest.model_validate(tomllib.loads(zf.read(f"{app}/{MANIFEST_FILE}").decode("utf-8")))
                info = json.loads(zf.read(f"{app}/{INFO_FILE}")) if f"{app}/{INFO_FILE}" in names else {}
                catalog = (tomllib.loads(zf.read(f"{app}/catalog/catalog.toml").decode("utf-8"))
                           if f"{app}/catalog/catalog.toml" in names else {})
                counts = info.get("config") or {}
                licensed, licensed_with = _licensing_of(app, zf, names)
                if manifest.id == app:
                    out = {
                        "file": zip_path.name, "app": app, "version": manifest.version or str(info.get("version") or ""),
                        "label": manifest.label or app, "l": dict(manifest.l), "author": manifest.author,
                        "liberty": manifest.liberty, "requires": list(manifest.requires),
                        "pitch": str(catalog.get("pitch") or ""),
                        "pitch_l": {k: str(v.get("pitch")) for k, v in (catalog.get("l") or {}).items()
                                    if isinstance(v, dict) and v.get("pitch")},
                        "figures": {key: int(counts[f]) for f, key in _FIGURE_OF.items() if counts.get(f)},
                        "size": st.st_size, "at": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(timespec="seconds"),
                        "licensed": licensed, "licensed_with": licensed_with,
                    }
    except (zipfile.BadZipFile, OSError, KeyError, ValueError, tomllib.TOMLDecodeError):
        out = None
    _LIBRARY_CACHE[key] = out
    return out


def _licensing_of(app: str, zf: zipfile.ZipFile, names: list[str]) -> tuple[bool, list[str]]:
    """Whether the package's application is LICENSED (a connector of its own says ``licensed``, or is one the framework
    always licenses) and the applications it is sold with (its connector's ``licensed_with``) — from its
    ``config/connectors.toml``."""
    path = f"{app}/{CONFIG_DIR}/connectors.toml"
    return licensing_of(app, (tomllib.loads(zf.read(path).decode("utf-8")).get("connectors") or {}) if path in names else {})


def licensing_of(app: str, conns: dict[str, Any]) -> tuple[bool, list[str]]:
    """Whether *app* is LICENSED by its connectors (*conns*: ``[connectors]`` of a configuration — one of its own says
    ``licensed``, or is one the framework always licenses) and the applications it is sold with (``licensed_with``)."""
    from liberty.licensing import ALWAYS_LICENSED_CONNECTORS

    own = [n for n, c in conns.items() if isinstance(c, dict)
           and (n == app or [str(a) for a in c.get("applications") or []] == [app])]
    licensed = app in ALWAYS_LICENSED_CONNECTORS or any(
        conns[n].get("licensed") is True or n in ALWAYS_LICENSED_CONNECTORS for n in own)
    with_ = conns.get(app, {}).get("licensed_with") if isinstance(conns.get(app), dict) else None
    return licensed, [str(a) for a in with_ or []]


def library(settings: Any, license: Any = None) -> list[dict[str, Any]]:
    """The packages kept here, each said against this installation: ``state`` = ``new`` (the application is not
    here), ``newer`` / ``older`` than the installed version, ``installed`` (that version), ``unknown`` (no version to
    compare); ``covered`` = false for a licensed application *license* does not cover (imported, it would stay
    hidden); the newest first per application."""
    from liberty.licensing import covers_application

    places = Places.of(settings)
    lib = library_dir(places.config_dir)
    if not lib.is_dir():
        return []
    present = installed_applications(places)
    out: list[dict[str, Any]] = []
    for path in sorted(lib.glob("*.zip")):
        info = package_info(path)
        if info is None:
            continue
        entry = dict(info)
        entry["covered"] = not info.get("licensed") or covers_application(license, info["app"], info.get("licensed_with") or ())
        if info["app"] not in present:
            entry["state"], entry["installed_version"] = "new", None
        else:
            have = installed_version(places, info["app"])
            entry["installed_version"] = have or None
            if not have or not info["version"]:
                entry["state"] = "unknown"
            else:
                a, b = version_tuple(info["version"]), version_tuple(have)
                entry["state"] = "newer" if a > b else "older" if a < b else "installed"
        out.append(entry)
    out.sort(key=lambda e: (e["app"], version_tuple(e["version"])), reverse=True)
    out.sort(key=lambda e: e["app"])
    return out


def library_file(settings: Any, name: str) -> Path | None:
    """The kept package *name* (a plain ``.zip`` file name of the library), None for any other name."""
    name = (name or "").strip()
    if not name or "/" in name or "\\" in name or name.startswith(".") or not name.endswith(".zip"):
        return None
    p = library_dir(Places.of(settings).config_dir) / name
    return p if p.is_file() else None


# ── check ─────────────────────────────────────────────────────────────────────────────────────
@dataclass
class CheckReport:
    app: str
    version: str
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    plan: ImportPlan | None = None

    @property
    def ok(self) -> bool:
        return not self.problems

    def to_dict(self) -> dict[str, Any]:
        return {"app": self.app, "version": self.version, "ok": self.ok, "problems": list(self.problems),
                "warnings": list(self.warnings), "plan": self.plan.to_dict() if self.plan else None}


def _state_of(config_dir: Path, settings: Any) -> tuple[Any, list[str]]:
    """The configuration of *config_dir* loaded as the server loads it (every connector unlocked: the check is about
    the configuration, not the licence) — a state :func:`liberty.web.integrity.check_integrity` reads — and what
    would not load."""
    from types import SimpleNamespace

    from liberty.licensing import LicenseResult

    errors: list[str] = []
    state = SimpleNamespace(settings=settings)

    def load(attr: str, what: str, fn: Any) -> None:
        try:
            setattr(state, attr, fn())
        except Exception as exc:  # noqa: BLE001 — said as the loader says it
            setattr(state, attr, None)
            errors.append(f"{what}: {exc}".splitlines()[0][:600])

    from liberty.actions import load_actions
    from liberty.ai.appconfig import load_ai_config
    from liberty.charts import load_charts
    from liberty.connectors import load_connectors
    from liberty.dashboards import load_dashboards
    from liberty.explorer import load_explorer
    from liberty.menus import load_menus
    from liberty.presets import presets_dir
    from liberty.screens import load_screens

    c = config_dir
    load("connectors", "connectors.toml / dictionary.toml",
         lambda: load_connectors(c / "connectors.toml", dictionary_path=c / "dictionary.toml",
                                 license=LicenseResult(mode="full")))
    load("screens", "screens.toml", lambda: load_screens(c / "screens.toml"))
    load("menus", "menus.toml", lambda: load_menus(c / "menus.toml"))
    load("charts", "charts.toml", lambda: load_charts(c / "charts.toml"))
    load("actions", "actions.toml", lambda: load_actions(c / ACTIONS_FILE))
    load("dashboards", "dashboards.toml", lambda: load_dashboards(c / "dashboards.toml"))
    load("explorer", "explorer.toml", lambda: load_explorer(c / "explorer.toml", presets_dir=presets_dir(c / "connectors.toml")))
    load("ai_config", "ai.toml", lambda: load_ai_config(c / "ai.toml"))
    return state, errors


def _integrity(state: Any) -> list[Any]:
    from liberty.web.integrity import check_integrity

    try:
        return list(check_integrity(state))
    except Exception as exc:  # noqa: BLE001 — a check that cannot run is said, never a crash
        _log.warning("app package check: integrity not run (%s)", exc)
        return []


async def _aclose(state: Any) -> None:
    reg = getattr(state, "connectors", None)
    if reg is not None:
        try:
            await reg.aclose()
        except Exception:  # noqa: BLE001
            pass


async def check_package(pkg: Package, settings: Any) -> CheckReport:
    """Whether *pkg* can be imported into the installation *settings* describes, and works once there: the import's
    plan (its refusals), then the configuration as it would be — every file loaded as the server loads it, every
    cross-reference walked (:mod:`liberty.web.integrity`). Only what the package brings is reported: a problem the
    installation already has is not the package's. Nothing is written to the installation."""
    places = Places.of(settings)
    rep = CheckReport(app=pkg.app, version=pkg.version)
    plan = plan_import(pkg, settings, places=places)
    rep.plan = plan
    rep.problems += plan.problems
    rep.warnings += plan.warnings
    if not pkg.docs and pkg.jobs is None:
        rep.warnings.append("the package carries no configuration (no config/ folder): only its files would be installed")
    with tempfile.TemporaryDirectory(prefix="liberty-check-") as tmp:
        before, after = Path(tmp) / "before", Path(tmp) / "after"
        for d in (before, after):
            d.mkdir()
            for filename, path in places.paths.items():
                if path.is_file():
                    shutil.copy2(path, d / filename)
            presets = places.config_dir / "presets"
            if presets.is_dir():
                shutil.copytree(presets, d / "presets")
        for filename, merged in plan.merged.items():
            (after / filename).write_text(tomli_w.dumps(merged, multiline_strings=True), encoding="utf-8")
        s_before, err_before = _state_of(before, settings)
        s_after, err_after = _state_of(after, settings)
        from liberty.web.usages import EXTRA_CODE

        # the package's own code reads queries by their name too: its folder counts with the installation's
        token = EXTRA_CODE.set({pkg.app: pkg.root})
        try:
            rep.problems += [f"would not load — {e}" for e in err_after if e not in err_before]
            old = {(i.severity, i.message) for i in _integrity(s_before)}
            for issue in _integrity(s_after):
                if (issue.severity, issue.message) in old:
                    continue
                (rep.problems if issue.severity == "error" else rep.warnings).append(f"{issue.category}: {issue.message}")
        finally:
            EXTRA_CODE.reset(token)
            await _aclose(s_before)
            await _aclose(s_after)
    if plan.merged_jobs is not None:
        from liberty.jobs.registry import parse_jobs_data

        try:
            parse_jobs_data(_copy(plan.merged_jobs))       # as the loader reads it (step_defaults merged)
        except Exception as exc:  # noqa: BLE001
            rep.problems.append(f"jobs.toml would not load — {str(exc).splitlines()[0][:600]}")
    return rep


# ── a new application ─────────────────────────────────────────────────────────────────────────
def new_application_folder(app: str, plugins_root: Path, *, label: str = "", label_fr: str = "", pitch: str = "",
                           author: str = "", version: str = "0.1.0") -> Path:
    """The folder of a new application under *plugins_root*: its manifest, its catalogue, an empty Python package,
    a pages folder — what makes it a package from its first day. Refused when the folder exists or the name is taken
    by a Python module."""
    from liberty import __version__

    if not _APP.match(app or "") or app in FRAMEWORK_APPS:
        raise PackageError(f"{app!r} cannot be an application's name (lower-case letters, digits and _; not a framework name)")
    where = shadows_a_module(app, plugins_root)
    if where:
        raise PackageError(f"the name {app!r} is a Python module already ({where}): choose another")
    root = Path(plugins_root) / app
    if root.exists():
        raise PackageError(f"{root} exists already")
    from liberty.app_manifest import version_tuple

    running = ".".join(str(n) for n in version_tuple(__version__)) if any(version_tuple(__version__)) else ""
    manifest: dict[str, Any] = {"id": app, "label": label or app, "version": version}
    if label_fr:
        manifest["l"] = {"fr": label_fr}
    if running:
        manifest["liberty"] = running
    if author:
        manifest["author"] = author
    (root / "catalog").mkdir(parents=True)
    (root / "pages").mkdir()
    (root / MANIFEST_FILE).write_text(tomli_w.dumps(manifest), encoding="utf-8")
    catalog: dict[str, Any] = {"pitch": pitch or f"{label or app}.", "description": "", "points": [], "needs": []}
    (root / "catalog" / "catalog.toml").write_text(tomli_w.dumps(catalog), encoding="utf-8")
    (root / "__init__.py").write_text(f'"""{label or app} — an application of Liberty Next."""\n', encoding="utf-8")
    return root
