"""The framework's jobs that add an application to the installation or remove it
(``liberty-app-add`` / ``liberty-app-remove``, :mod:`liberty.jobs.builtin`).

Remove takes every entity of the application out of the live configuration (:func:`liberty.applications.application_parts`:
its menu, screens, models, dictionary scope, connectors, the pools nothing else uses, its roles, interfaces, jobs),
each file snapshotted first, records ``removed`` in ``applications.local.toml`` — so the next upgrade does not bring it
back — and reloads. Its DATA stays: the database and its tables are not touched, and the run's log says where they are.
The users' roles are left as they are; the permissions that named the application are listed.

Add takes the application's entities from the last shipment (``<config>/.bundled/``, what ``liberty-apps install``
recorded — no wheel needed), writes the ones the live files lack, records ``added``, reloads, checks that its
databases answer, then runs its install jobs (its jobs tagged ``install``: those with an ``install_step`` in that
order, then the others in the file's order), one after the other — a failure stops there and is said. Refused, nothing
written, when the application needs a newer Liberty Next than this one (its manifest's or catalogue's ``liberty``:
:func:`liberty.app_manifest.required_liberty`).

Both are a superuser's (:data:`liberty.auth.principal.SUPERUSER_ONLY`): they change the configuration.
"""

from __future__ import annotations

import asyncio
import logging
import re
import tomllib
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

import tomli_w
import tomlkit

from liberty import __version__
from liberty.app_manifest import framework_too_old, load_manifest, plugins_dir_of, required_liberty
from liberty.applications import (
    FRAMEWORK_APPS,
    PART_FILES,
    application_parts,
    connector_pools,
    dir_docs,
    jobs_of,
    load_docs,
    names_application,
    present_applications,
    read_choices,
    record_choice,
    shipped_declaration,
)
from liberty.config_merge import BUNDLED_DIR, drop_entity, flatten, get_path, set_path, _menu_items
from liberty.jobs.steps.base import StepFailed

_log = logging.getLogger(__name__)

#: The files kept on tomlkit (small, hand-edited, comments kept — CLAUDE.md); the others go through tomllib + tomli_w.
_TOMLKIT_FILES = frozenset({"connectors.toml", "jobs.toml"})


# ── where things are ──────────────────────────────────────────────────────────────────────────
def config_dir(settings: Any) -> Path:
    return Path(settings.connectors.config_path).parent


def live_paths(settings: Any) -> dict[str, Path]:
    """``{filename: the live file}`` of every file an application has entities in, as *settings* places them."""
    connectors = Path(settings.connectors.config_path)
    dictionary = getattr(settings.connectors, "dictionary_path", None)
    where = {
        "connectors.toml": connectors,
        "dictionary.toml": Path(dictionary) if dictionary else connectors.with_name("dictionary.toml"),
    }
    for filename, section, attr in (
        ("screens.toml", "screens", "config_path"), ("menus.toml", "menus", "config_path"),
        ("charts.toml", "charts", "config_path"), ("dashboards.toml", "dashboards", "config_path"),
        ("explorer.toml", "explorer", "config_path"), ("ai.toml", "ai", "config_path"),
        ("roles.toml", "auth", "roles_path"), ("interfaces.toml", "interfaces", "config_path"),
        ("notifications.toml", "notify", "config_path"),
    ):
        p = getattr(getattr(settings, section, None), attr, None)
        where[filename] = Path(p) if p else connectors.with_name(filename)
    return where


def jobs_path(settings: Any) -> Path:
    return Path(settings.jobs.config_path)


def shipped_jobs_path(settings: Any) -> Path:
    """The last shipment's copy of the jobs file: ``<config>/.bundled/plugins/<plugin>/jobs.toml``."""
    jp = jobs_path(settings)
    return config_dir(settings) / BUNDLED_DIR / "plugins" / jp.parent.name / jp.name


def framework_pools(settings: Any) -> set[str]:
    """The pools the framework itself runs on — never taken with an application."""
    out = {"default"}
    for section in ("auth", "jobs", "notify", "changesets"):
        pool = getattr(getattr(settings, section, None), "pool", None)
        if pool:
            out.add(str(pool))
    return out


def _edited(filename: str, path: Path, change: Callable[[Any], Any]) -> str:
    """The text of *path* once *change* has changed its parsed document — through tomlkit (comments kept) for the
    small hand-edited files, tomllib + tomli_w for the others (CLAUDE.md). A valid file tomlkit stumbles on (sub-tables
    out of order) goes the second way, its comments dropped. The text is re-read: it always parses."""
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    out: str | None = None
    if filename in _TOMLKIT_FILES:
        try:
            doc = tomlkit.parse(text) if text.strip() else tomlkit.document()
            change(doc)
            out = tomlkit.dumps(doc)
        except Exception as exc:  # noqa: BLE001 — tomlkit's own limits; the plain way below is always right
            _log.info("%s: written without its comments (%s)", path.name, exc)
            out = None
    if out is None:
        doc = tomllib.loads(text) if text.strip() else {}
        change(doc)
        out = tomli_w.dumps(doc, multiline_strings=True)
    tomllib.loads(out)
    return out


def _versions(settings: Any, app_state: Any) -> Any:
    store = getattr(app_state, "config_versions", None)
    if store is not None:
        return store
    try:
        from liberty.versioning import ConfigVersionStore

        return ConfigVersionStore(config_dir(settings))
    except Exception:  # noqa: BLE001 — never fail a change over versioning
        return None


def _write(path: Path, text: str, *, versions: Any, who: str | None, comment: str) -> None:
    """Snapshot *path* (the configuration history), then write *text*."""
    if versions is not None:
        try:
            versions.snapshot(path, source="manual", who=who, comment=comment)
        except Exception:  # noqa: BLE001 — never fail a change over versioning
            _log.warning("config snapshot failed for %s", path, exc_info=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _who(ctx: Any) -> str | None:
    return getattr(getattr(ctx, "trigger", None), "triggered_by", None) or None


def _hidden_url(url: Any) -> str:
    """A pool's address without its password."""
    return re.sub(r"(//[^:/@]+):[^@]*@", r"\1:***@", str(url or ""))


async def _reload(app_state: Any, run: Any) -> None:
    if app_state is None:
        _log.warning("applications run=%s the configuration is written; reload it (Liberty Next → Reload) to apply it", run)
        return
    from liberty.runtime import rebuild_runtime

    # rebuild_runtime works on ``app.state``; the executor hands the state itself
    await rebuild_runtime(SimpleNamespace(state=app_state))
    _log.info("applications run=%s configuration reloaded", run)


# ── the choices offered (the jobs' ``application`` parameter) ─────────────────────────────────
def removable_applications(settings: Any) -> list[str]:
    """The applications the live configuration holds (the framework's own left out)."""
    try:
        return sorted(present_applications(load_docs(live_paths(settings), strict=False)) - FRAMEWORK_APPS)
    except OSError:
        return []


def addable_applications(settings: Any) -> list[str]:
    """The applications of the last shipment the installation does not hold: the vendor's optional ones and those
    removed here."""
    cdir = config_dir(settings)
    bundled = cdir / BUNDLED_DIR
    shipped = present_applications(dir_docs(bundled if bundled.is_dir() else cdir, strict=False))
    wanted = {a for a, d in shipped_declaration(cdir).items() if d.get("optional") is True}
    wanted |= {a for a, c in read_choices(cdir).items() if c.get("state") == "removed"}
    return sorted((wanted & shipped) - set(removable_applications(settings)) - FRAMEWORK_APPS)


# ── remove ────────────────────────────────────────────────────────────────────────────────────
async def remove_application(application: str, *, settings: Any, ctx: Any = None, app_state: Any = None) -> dict[str, Any]:
    """Take *application* out of the live configuration; its data stays. See the module's docstring."""
    app = (application or "").strip()
    run = getattr(ctx, "run_id", None)
    who = _who(ctx)
    paths = live_paths(settings)
    docs = load_docs(paths)
    jp = jobs_path(settings)
    jobs_doc = load_docs({"jobs.toml": jp})["jobs.toml"]
    if not app:
        raise StepFailed("name the application to remove")
    if app in FRAMEWORK_APPS:
        raise StepFailed(f"{app!r} is the framework's own: it cannot be removed")
    if app not in present_applications(docs) and not jobs_of(jobs_doc, app):
        raise StepFailed(f"{app!r} is not an application of this installation (present: {', '.join(removable_applications(settings)) or 'none'})")
    parts = application_parts(docs, app, jobs=jobs_doc, keep_pools=framework_pools(settings))
    if parts.dependents:
        shown = "; ".join(parts.dependents[:15]) + (f"; … {len(parts.dependents) - 15} more" if len(parts.dependents) > 15 else "")
        raise StepFailed(f"{app} cannot be removed: another application uses it — {shown}. Nothing was changed.")

    # where its data is: the databases of its connectors — said before anything changes
    conn = docs.get("connectors.toml") or {}
    pools = conn.get("pools") or {}
    data_pools = sorted({p for f, keys in parts.entities.items() if f == "connectors.toml"
                         for kind, name in keys if kind == "connector"
                         for p in connector_pools(conn.get("connectors", {}).get(name) or {})})
    data_kept = [f"pool {p}: {_hidden_url((pools.get(p) or {}).get('url')) or '(not in connectors.toml)'}" for p in data_pools]

    versions = _versions(settings, app_state)
    comment = f"before removing the application {app}"
    removed: dict[str, int] = {}
    for filename in PART_FILES:
        keys = parts.keys(filename)
        if not keys:
            continue
        def drop(doc: Any, keys: set = keys, filename: str = filename) -> None:
            for kind, name in sorted(keys, key=lambda k: k[0] == "menu_app"):     # a menu's entries before the menu
                drop_entity(doc, kind, name, filename)

        _write(paths[filename], _edited(filename, paths[filename], drop), versions=versions, who=who, comment=comment)
        removed[filename] = len(keys)
        _log.info("applications run=%s %s: %d entit(y/ies) of %s removed", run, filename, len(keys), app)
    if parts.jobs:
        gone = set(parts.jobs)

        def drop_jobs(doc: Any) -> None:
            kept = [j for j in doc.get("jobs") or [] if str(j.get("id")) not in gone]
            if isinstance(doc, tomlkit.TOMLDocument):
                aot = tomlkit.aot()
                for j in kept:
                    aot.append(j)
                doc["jobs"] = aot
            else:
                doc["jobs"] = kept

        _write(jp, _edited("jobs.toml", jp, drop_jobs), versions=versions, who=who, comment=comment)
        removed["jobs.toml"] = len(parts.jobs)
        _log.info("applications run=%s jobs removed: %s", run, ", ".join(parts.jobs))
    record_choice(config_dir(settings), app, "removed", who=who)
    _log.info("applications run=%s %s recorded as removed: the next upgrade does not bring it back "
              "(Jobs → liberty-app-add adds it again)", run, app)
    for s in parts.shared:
        _log.info("applications run=%s left in place (shared): %s", run, s)
    if settings.connectors.pools_path:
        _log.info("applications run=%s %s is not changed: a pool it defines stays there", run, settings.connectors.pools_path)

    roles = await _roles_naming(app_state, app, parts)
    for r in roles:
        _log.warning("applications run=%s the role %s still names %s: %s — left as it is (Access → Roles)", run, r["role"], app, ", ".join(r["permissions"]))

    await _reload(app_state, run)
    for line in data_kept:
        _log.info("applications run=%s DATA KEPT — %s: the database of %s and its tables are not touched", run, line, app)
    if not data_kept:
        _log.info("applications run=%s DATA KEPT — %s had no database of its own in connectors.toml", run, app)
    return {"application": app, "removed": removed, "pools_removed": parts.pools, "data_kept": data_kept,
            "shared": parts.shared, "roles_naming_it": roles}


async def _roles_naming(app_state: Any, app: str, parts: Any) -> list[dict[str, Any]]:
    """The roles of the auth store whose permissions name *app* (its menu, queries, models, pages, jobs) — read
    only: the users' roles are the installation's."""
    backend = getattr(app_state, "auth_backend", None)
    if backend is None:
        return []
    conns = {n for f, keys in parts.entities.items() if f == "connectors.toml" for k, n in keys if k == "connector"}
    jobs = set(parts.jobs)
    try:
        roles = await backend.list_roles()
    except Exception as exc:  # noqa: BLE001 — a report, never a reason to fail
        _log.warning("roles not read: %s", exc)
        return []
    out = []
    for name, perms, *_ in roles:
        hits = [p for p in perms or [] if names_application(p.lstrip("!"), app, conns)
                or (p.lstrip("!").startswith("job:") and p.lstrip("!")[4:] in jobs)]
        if hits:
            out.append({"role": name, "permissions": hits})
    return out


# ── add ───────────────────────────────────────────────────────────────────────────────────────
async def add_application(application: str, *, settings: Any, ctx: Any = None, app_state: Any = None) -> dict[str, Any]:
    """Bring *application* back from the last shipment, then run its install jobs. See the module's docstring."""
    app = (application or "").strip()
    run = getattr(ctx, "run_id", None)
    who = _who(ctx)
    cdir = config_dir(settings)
    bundled = cdir / BUNDLED_DIR
    if not app:
        raise StepFailed("name the application to add")
    if app in FRAMEWORK_APPS:
        raise StepFailed(f"{app!r} is the framework's own, not an application to add")
    if not bundled.is_dir():
        raise StepFailed(f"no shipment on record ({bundled} is missing): install the applications' bundle first "
                         "(liberty-apps install), then run this job")
    ship_docs = dir_docs(bundled)
    ship_jobs = load_docs({"jobs.toml": shipped_jobs_path(settings)})["jobs.toml"]
    parts = application_parts(ship_docs, app, jobs=ship_jobs, keep_pools=framework_pools(settings))
    if not parts.count:
        raise StepFailed(f"{app!r} is not in the last shipment ({bundled}): nothing to add")
    manifest = load_manifest(app, plugins_dir_of(cdir))
    if manifest is not None and manifest.requires:
        here = present_applications(load_docs(live_paths(settings), strict=False))
        missing = [n for n, _ in manifest.requirements() if n not in here and n not in FRAMEWORK_APPS]
        if missing:
            raise StepFailed(f"{app} needs the application(s) {', '.join(missing)}: add them first. Nothing was changed.")
    needed = required_liberty(app, plugins_dir_of(cdir))
    if framework_too_old(needed, __version__):
        raise StepFailed(f"{app} needs Liberty Next {needed} or later; this server runs {__version__}. "
                         "Upgrade Liberty Next first. Nothing was changed.")

    paths = live_paths(settings)
    versions = _versions(settings, app_state)
    comment = f"before adding the application {app}"
    added: dict[str, int] = {}
    kept: list[str] = []
    for filename in PART_FILES:
        keys = parts.keys(filename)
        if not keys:
            continue
        shipped = flatten(ship_docs[filename] or {}, filename)
        found: dict[str, list[str]] = {"added": [], "kept": []}

        def add(doc: Any, keys: set = keys, filename: str = filename, shipped: dict = shipped, found: dict = found) -> None:
            found["added"].clear()
            found["kept"].clear()
            for (kind, name), value in shipped.items():                       # the shipment's order
                if (kind, name) not in keys:
                    continue
                if kind.startswith("menu_item/"):
                    _, _, menu = kind.partition("/")
                    items = ((doc.get("menus") or {}).get(menu) or {}).get("items") or []
                    here = any(isinstance(it, dict) and str(it.get("id")) == name for it in items)
                else:
                    here = get_path(doc, kind, name, filename) is not None
                if here:
                    found["kept"].append(f"{filename} — {kind}: {name}")
                    continue
                if kind.startswith("menu_item/"):
                    _menu_items(doc, kind, name, value)
                else:
                    set_path(doc, kind, name, value, filename)
                found["added"].append(name)

        text = _edited(filename, paths[filename], add)
        kept += found["kept"]
        n = len(found["added"])
        if n:
            _write(paths[filename], text, versions=versions, who=who, comment=comment)
            added[filename] = n
            _log.info("applications run=%s %s: %d entit(y/ies) of %s added", run, filename, n, app)
    if parts.jobs:
        jp = jobs_path(settings)
        have = {str(j.get("id")) for j in (load_docs({"jobs.toml": jp})["jobs.toml"] or {}).get("jobs") or []}
        new = [j for j in (ship_jobs or {}).get("jobs") or [] if str(j.get("id")) in set(parts.jobs) - have]
        if new:
            def add_jobs(doc: Any) -> None:
                if isinstance(doc, tomlkit.TOMLDocument):
                    if "jobs" not in doc:
                        doc["jobs"] = tomlkit.aot()
                    for j in new:
                        table = tomlkit.item(j)
                        table.trivia.indent = "\n"      # a blank line before each job, as the file writes them
                        doc["jobs"].append(table)
                else:
                    doc["jobs"] = [*(doc.get("jobs") or []), *new]

            _write(jp, _edited("jobs.toml", jp, add_jobs), versions=versions, who=who, comment=comment)
            added["jobs.toml"] = len(new)
            _log.info("applications run=%s jobs added: %s", run, ", ".join(str(j["id"]) for j in new))
        kept += [f"jobs — job: {j}" for j in parts.jobs if j in have]
    for k in kept:
        _log.info("applications run=%s already here, kept as it is: %s", run, k)
    for p in parts.pools:
        if "connectors.toml" in added:
            _log.info("applications run=%s pool %s: check its address and password in Liberty Next → Administer → Pools "
                      "(the shipment carries no password)", run, p)
    record_choice(cdir, app, "added", who=who)
    _log.info("applications run=%s %s recorded as added: the upgrades keep it up to date", run, app)
    await _reload(app_state, run)

    ran = await _check_and_install(app, parts, settings=settings, ctx=ctx, app_state=app_state)
    return {"application": app, "added": added, "kept": kept, "install_jobs": ran}


async def _probe(pools: Any, name: str, timeout: float = 15.0) -> str | None:
    """None when the pool *name* answers, else why not."""
    from sqlalchemy import text

    from liberty.connectors.db import ping_sql

    async def _go() -> None:
        async with pools.engine(name).connect() as c:
            await c.execute(text(ping_sql(pools.dialect(name))))

    try:
        await asyncio.wait_for(_go(), timeout)
        return None
    except asyncio.TimeoutError:
        return f"no answer after {timeout:g} s"
    except Exception as exc:  # noqa: BLE001 — said to the operator as the driver says it
        lines = [ln.strip() for ln in str(exc).splitlines() if ln.strip() and not ln.strip().startswith("(Background on this error")]
        return (" ".join(lines) or type(exc).__name__)[:400]


async def _check_and_install(app: str, parts: Any, *, settings: Any, ctx: Any, app_state: Any) -> list[str]:
    """Its databases answer, then its install jobs, one after the other. Returns the jobs run."""
    run = getattr(ctx, "run_id", None)
    connectors = getattr(app_state, "connectors", None)
    comps = getattr(app_state, "jobs", None)
    if connectors is None or comps is None:
        _log.warning("applications run=%s run the install jobs of %s by hand (the job runs without the server's runtime)", run, app)
        return []
    live = load_docs({"connectors.toml": live_paths(settings)["connectors.toml"]})["connectors.toml"] or {}
    mine = {n for f, keys in parts.entities.items() if f == "connectors.toml" for k, n in keys if k == "connector"}
    needed = sorted({p for n in mine for p in connector_pools((live.get("connectors") or {}).get(n) or {})})
    install = install_jobs(comps.registry.jobs(), app)
    created = created_pools(install)
    for pool in needed:
        if not connectors.pools.has(pool):
            continue
        if pool in created:                   # a new server: its install job creates that database, not checked before
            _log.info("applications run=%s pool %s: created by %s", run, pool, created[pool])
            continue
        problem = await _probe(connectors.pools, pool)
        if problem is not None:
            url = _hidden_url(((live.get("pools") or {}).get(pool) or {}).get("url"))
            raise StepFailed(
                f"the configuration of {app} is in place, but its database does not answer — pool {pool} ({url or 'no address'}): "
                f"{problem}. Create the database and its login on that server, check the pool's address and password in "
                f"Liberty Next → Administer → Pools, then run this job again (it adds nothing twice) to run the install jobs"
                + (f" ({', '.join(j.id for j in install)})" if install else "") + ".")
        _log.info("applications run=%s pool %s answers", run, pool)
    if not install:
        _log.info("applications run=%s %s has no install job", run, app)
        return []
    _log.info("applications run=%s install jobs of %s: %s", run, app, ", ".join(j.id for j in install))
    from liberty.jobs.models import RunState
    from liberty.jobs.triggers import ManualTrigger

    done: list[str] = []
    chain = [*getattr(ctx, "parent_chain", []), (getattr(ctx, "job_id", "liberty-app-add"), run)]
    for job in install:
        trigger = ManualTrigger(triggered_by=f"call_job:{getattr(ctx, 'job_id', 'liberty-app-add')}@{run}")
        from liberty.jobs.approval import JobNotApproved

        try:
            child = await comps.runner.create_run(job, trigger)
        except JobNotApproved as exc:
            rest = [j.id for j in install if j.id not in done and j.id != job.id]
            raise StepFailed(f"the install job {job.id} of {app} is not run: {exc.reason}"
                             + (f" — not run either: {', '.join(rest)}" if rest else "")) from exc
        _log.info("applications run=%s → %s (run %s)", run, job.id, child.id)
        child = await comps.runner.execute_run(job, trigger, child, parent_chain=chain)
        if child.state != RunState.SUCCEEDED.value:
            rest = [j.id for j in install if j.id not in done and j.id != job.id]
            raise StepFailed(f"the install job {job.id} of {app} ended {child.state} (run {child.id}): "
                             f"{child.error_message or 'no message'}"
                             + (f" — not run: {', '.join(rest)}" if rest else "")
                             + ". The configuration is in place; run this job again once it is fixed.")
        done.append(job.id)
        _log.info("applications run=%s %s succeeded", run, job.id)
    return done


#: The step that creates an application's database at its first install (its install job's first step).
CREATE_DATABASE = "liberty.connectors.provision:j_create_database"


def created_pools(jobs: Any) -> dict[str, str]:
    """The pools whose database one of *jobs* creates (a python step calling :data:`CREATE_DATABASE`), each with the job:
    on a new server that database does not exist yet, so it is not asked to answer before its install jobs run."""
    out: dict[str, str] = {}
    for job in jobs:
        for step in getattr(job, "steps", ()) or ():
            if getattr(step, "type", None) == "python" and getattr(step, "callable", None) == CREATE_DATABASE:
                pool = str((getattr(step, "op_kwargs", None) or {}).get("pool") or "").strip()
                if pool:
                    out.setdefault(pool, job.id)
    return out


def install_jobs(jobs: Any, app: str) -> list[Any]:
    """The install jobs of *app*: its own jobs (``applications = ["<app>"]``) tagged ``install`` — those with an
    ``install_step`` first, in that order, then the others in the file's order."""
    mine = [j for j in jobs if list(j.applications) == [app] and "install" in j.tags]
    stepped = sorted((j for j in mine if j.install_step is not None), key=lambda j: j.install_step)
    return [*stepped, *(j for j in mine if j.install_step is None)]


# ── import a package ──────────────────────────────────────────────────────────────────────────
#: The framework's job that imports an application from a package (liberty.jobs.builtin).
IMPORT_JOB_ID = "liberty-app-import"


def packages_dir(settings: Any) -> Path:
    """Where the packages uploaded for an import wait: the jobs' work area, ``<files>/liberty-app-import/uploads``."""
    from liberty.jobs.files import job_dir

    return job_dir(settings, IMPORT_JOB_ID) / "uploads"


def package_file(settings: Any, name: str) -> Path | None:
    """The uploaded package *name* (a plain file name of :func:`packages_dir`), None for any other name."""
    from liberty.jobs.files import safe_name

    name = (name or "").strip()
    if not name or name != safe_name(name) or not name.endswith(".zip"):
        return None
    p = packages_dir(settings) / name
    return p if p.is_file() else None


def uploaded_packages(settings: Any) -> list[str]:
    """The packages waiting for an import, the newest first."""
    d = packages_dir(settings)
    return sorted((p.name for p in d.glob("*.zip")), reverse=True) if d.is_dir() else []


def _yes(value: Any) -> bool:
    return value is True or str(value).strip().lower() in ("1", "true", "yes", "on", "oui")


async def import_application(package: str, trust_code: Any = False, allow_older: Any = False, *, settings: Any,
                             ctx: Any = None, app_state: Any = None) -> dict[str, Any]:
    """Import (or upgrade) an application from an uploaded package (:mod:`liberty.app_package`): its configuration
    merged with the rules of an upgrade, its folder written, the configuration reloaded, its databases checked, its
    install jobs run. *trust_code*: the code it brings (Python, pages) is installed — required when it differs from
    the one installed. *allow_older*: a version older than the installed one is imported (going back). Refused,
    nothing written, on any problem the plan finds."""
    from liberty.app_package import PackageError, apply_import, open_package, plan_import

    run = getattr(ctx, "run_id", None)
    who = _who(ctx)
    path = package_file(settings, package)
    if path is None:
        raise StepFailed(f"no package {package!r} uploaded for an import (Liberty Next → Applications → Import an application)")
    try:
        with open_package(path) as pkg:
            plan = plan_import(pkg, settings)
            for line in plan.summary().splitlines():
                _log.info("applications run=%s %s", run, line.strip())
            res = apply_import(pkg, settings, trust_code=_yes(trust_code), who=who, versions=_versions(settings, app_state),
                               plan=plan, allow_older=_yes(allow_older), run=run)
    except PackageError as exc:
        raise StepFailed(str(exc)) from exc
    app = res.app
    _log.info("applications run=%s %s %s imported: %s; %d file(s) of its folder written, %d removed", run, app,
              res.version or "", ", ".join(res.written) or "configuration unchanged", res.code_written, res.code_removed)
    for w in plan.warnings:
        _log.info("applications run=%s note: %s", run, w)
    await _reload(app_state, run)
    docs = load_docs(live_paths(settings))
    jobs_doc = load_docs({"jobs.toml": jobs_path(settings)})["jobs.toml"]
    parts = application_parts(docs, app, jobs=jobs_doc, keep_pools=framework_pools(settings))
    if plan.installed:
        # an UPGRADE: what `liberty-admin migrate` runs for it (its schema, its declared tables) — never its install jobs,
        # which install it (a reference data load, an audit trail's starting point): they ran when it was installed
        schema = await upgrade_schema(app, parts, settings=settings, app_state=app_state, run=run)
        return {"application": app, **res.to_dict(), "install_jobs": [], "schema": schema}
    ran = await _check_and_install(app, parts, settings=settings, ctx=ctx, app_state=app_state)
    if ran:
        return {"application": app, **res.to_dict(), "install_jobs": ran}
    # no install job: its first install brings its databases up as an upgrade does (its migrations, the tables its
    # connectors declare a structure for) — a database whose pool is not set up yet is passed over
    schema = await upgrade_schema(app, parts, settings=settings, app_state=app_state, run=run)
    return {"application": app, **res.to_dict(), "install_jobs": [], "schema": schema}


def not_licensed(connectors: Any, app: str) -> bool:
    """Whether *app* is a licensed application this installation's licence does not cover: its own connector is
    held back (``gated``) or loaded only for another application's sake (``unlicensed``)."""
    held = set(getattr(connectors, "gated", None) or ()) | set(getattr(connectors, "unlicensed", None) or ())
    return app in held


async def upgrade_schema(app: str, parts: Any, *, settings: Any, app_state: Any, run: Any = None) -> list[str]:
    """What an upgrade of *app* runs on its databases — what ``liberty-admin migrate`` runs for it: its schema
    migrations (``plugins/<app>/db``: ``upgrade_schema``, journaled) and the tables its connectors declare a structure
    for (created, completed). A database not set up here (its pool has no address) is passed over, as migrate does.
    Returns what was done, a line each; raises :class:`StepFailed` when a migration fails."""
    import importlib.util
    from types import SimpleNamespace

    from liberty.admin_cli import MIGRATE_MODULE, _migrate_one
    from liberty.connectors import ddl

    connectors = getattr(app_state, "connectors", None)
    if connectors is None:
        _log.warning("applications run=%s run `liberty-admin migrate --app %s` by hand (no server runtime here)", run, app)
        return []
    done: list[str] = []
    if not_licensed(connectors, app):
        # nothing of it runs here (the licence does not cover it): its database is brought up to date once a key does
        # (the next upgrade, or `liberty-admin migrate --app <app>`) — passed over, never a failure
        _log.info("applications run=%s %s upgrade: database left as it is — not licensed here", run, app)
        return ["database: not licensed here"]
    try:
        has_db = importlib.util.find_spec(f"{app}.{MIGRATE_MODULE}") is not None
    except (ImportError, ValueError):
        has_db = False
    if has_db:
        ctx = SimpleNamespace(registry=connectors, connectors_path=Path(settings.connectors.config_path))
        try:
            res = await _migrate_one(ctx, app, target="", revision="head", dry_run=False)
        except Exception as exc:  # noqa: BLE001 — said as the step's failure
            raise StepFailed(f"the schema migration of {app} failed: {type(exc).__name__}: {exc}. Its configuration and "
                             f"code are in place; fix it, then `liberty-admin migrate --app {app}`.") from exc
        if res.get("status") == "error":
            raise StepFailed(f"the schema migration of {app} failed: {res.get('reason')}")
        done.append(f"schema: {res.get('status')}" + (f" ({len(res.get('pending') or [])} revision(s))" if res.get("pending") else ""))
    mine = sorted({n for f, keys in parts.entities.items() if f == "connectors.toml" for k, n in keys if k == "connector"})
    for name in mine:
        try:
            conn = connectors.get(name)
        except Exception:  # noqa: BLE001 — not loaded (unlicensed): nothing to do
            continue
        for td in [t for t in (getattr(getattr(conn, "config", None), "tables", None) or []) if t.structure is not None]:
            for pool in sorted(getattr(conn, "allowed_pools", None) or ()):
                if not connectors.pools.is_set(pool):
                    continue
                try:
                    out = await ddl.apply(connectors.pools.engine(pool), td)
                except Exception as exc:  # noqa: BLE001
                    raise StepFailed(f"the table {ddl.table_name(td)} of {app} could not be brought up to date on {pool}: "
                                     f"{type(exc).__name__}: {str(exc).splitlines()[0][:300]}") from exc
                if out["statements"]:
                    done.append(f"table {ddl.table_name(td)} on {pool}: {len(out['statements'])} change(s)")
    for line in done:
        _log.info("applications run=%s %s upgrade: %s", run, app, line)
    return done


# ── upgrade every application a newer package is kept for ─────────────────────────────────────
#: The framework's job that upgrades every installed application from the library (liberty.jobs.builtin).
UPGRADE_ALL_JOB_ID = "liberty-app-upgrade-all"


def pending_upgrades(settings: Any, license: Any = None) -> list[dict[str, Any]]:
    """The upgrades waiting in the library: per installed application, its newest kept package when newer than the
    installed version — ordered so that what an application requires comes before it. ``[{app, file, version,
    installed_version, requires}]``."""
    from liberty.app_manifest import version_tuple
    from liberty.app_package import library

    best: dict[str, dict[str, Any]] = {}
    for e in library(settings, license):
        if e["state"] != "newer":
            continue
        had = best.get(e["app"])
        if had is None or version_tuple(e["version"]) > version_tuple(had["version"]):
            best[e["app"]] = e
    ordered: list[dict[str, Any]] = []
    seen: set[str] = set()

    def visit(app: str, trail: tuple[str, ...] = ()) -> None:
        if app in seen or app in trail or app not in best:
            return
        for need in best[app].get("requires") or []:
            visit(str(need).split(">=", 1)[0].strip(), (*trail, app))
        seen.add(app)
        e = best[app]
        ordered.append({"app": app, "file": e["file"], "version": e["version"],
                        "installed_version": e.get("installed_version"), "requires": list(e.get("requires") or [])})

    for app in sorted(best):
        visit(app)
    return ordered


async def upgrade_all(trust_code: Any = False, *, settings: Any, ctx: Any = None, app_state: Any = None) -> dict[str, Any]:
    """Upgrade every installed application a newer package is kept for in the library (Liberty Next → Applications → Upgrade
    all), one after the other — what an application requires first: each one checked, imported with the rules of an
    upgrade, its migrations run (:func:`import_application`). One that fails does not stop the others — but those
    that require it are left as they are. *trust_code*: the code the packages bring is installed (required when it
    differs from the installed one). The run's log says each step; it fails at the end when one did."""
    import shutil

    from liberty.app_package import library_file
    from liberty.jobs.files import upload_target

    run = getattr(ctx, "run_id", None)
    todo = pending_upgrades(settings, getattr(app_state, "license", None))
    if not todo:
        _log.info("applications run=%s nothing to upgrade: every installed application is at its newest kept version", run)
        return {"upgraded": [], "failed": {}, "skipped": {}}
    _log.info("applications run=%s to upgrade, in this order: %s", run,
              ", ".join(f"{u['app']} {u['installed_version'] or '?'} → {u['version']}" for u in todo))
    upgraded: list[str] = []
    failed: dict[str, str] = {}
    skipped: dict[str, str] = {}
    for u in todo:
        app = u["app"]
        blocked = [r for r in (str(x).split(">=", 1)[0].strip() for x in u["requires"]) if r in failed or r in skipped]
        if blocked:
            skipped[app] = f"it requires {', '.join(blocked)}, which was not upgraded"
            _log.warning("applications run=%s %s left as it is: %s", run, app, skipped[app])
            continue
        source = library_file(settings, u["file"])
        if source is None:
            failed[app] = f"{u['file']} is no longer in the library"
            continue
        target = upload_target(settings, IMPORT_JOB_ID, source.name)
        shutil.copy2(source, target)
        _log.info("applications run=%s ── %s %s → %s", run, app, u["installed_version"] or "?", u["version"])
        try:
            out = await import_application(target.name, trust_code, settings=settings, ctx=ctx, app_state=app_state)
        except StepFailed as exc:
            failed[app] = str(exc)
            _log.warning("applications run=%s %s NOT upgraded: %s", run, app, exc)
            continue
        upgraded.append(f"{app} {u['version']}")
        _log.info("applications run=%s %s upgraded to %s%s", run, app, u["version"],
                  f" — {'; '.join(out.get('schema') or [])}" if out.get("schema") else "")
    result = {"upgraded": upgraded, "failed": failed, "skipped": skipped}
    if failed:
        raise StepFailed(f"upgraded: {', '.join(upgraded) or 'none'}; not upgraded: "
                         + "; ".join(f"{a} — {why}" for a, why in failed.items())
                         + (f"; left as they are: {', '.join(skipped)}" if skipped else ""))
    return result
