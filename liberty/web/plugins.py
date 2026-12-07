"""``/api/plugins`` — list + invoke server-side plugin callables.

The ``call_plugin`` screen action fires a ``module:function`` entry point inline — the SAME
callables nomaflow runs as ``python`` job steps, now reachable from a screen the way ``/api/sql``
makes a query reachable. Two routes:

* ``GET  /api/plugins/callables`` — the discovered ``j_*`` catalog, for the action editor's picker.
* ``POST /api/plugins/run`` — resolve + invoke ``{callable, params}`` and return the result.

Authorisation mirrors ``/api/sql``: any authenticated user, gated per-callable by the
``plugin:<module:function>`` permission (glob-aware — an admin grants ``plugin:*`` or
``plugin:nomajde.security:*``). The run route also refuses any callable not present under
``plugins/`` (the discovery set), so the ``module:function`` string can't import an arbitrary
module. Runs synchronously — long batch work should target a nomaflow job instead.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Annotated, Any

import json
import mimetypes
import os
import re
import shutil
import tempfile

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from liberty import kept
from liberty.auth.dependencies import CurrentPrincipal
from liberty.connectors import ConnectorRegistry
from liberty.jobs.discover import discover_callables, framework_callables
from liberty.licensing import application_of, offered
from liberty.jobs.steps.base import RunContext, StepResult
from liberty.jobs.triggers import ManualTrigger
from liberty.plugins.invoke import PluginInvocationError, connector_arguments, invoke_callable, plugins_root, resolve_callable
from liberty.web.deps import get_connectors, require_permission

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/plugins", tags=["plugins"])

Connectors = Annotated[ConnectorRegistry, Depends(get_connectors)]


def _plugins_root() -> Path:
    return plugins_root()


@router.get("/callables", summary="List plugin callables")
async def list_plugin_callables(principal: CurrentPrincipal, connectors: Connectors) -> dict[str, Any]:
    """The ``j_*`` callables discovered under ``plugins/`` — the catalog the builders' function picker reads. A
    developer (or a superuser) gets every function the licence offers, and where the plugins live; anyone else only
    the functions they may run (``plugin:<callable>``, a menu grant on a page included) and not the server's path — a
    signed-in customer used to read every application's functions, their docstrings and the code's place."""
    root = _plugins_root()
    catalog = discover_callables(root)
    builder = principal.is_developer
    return {
        "plugins_root": (str(root.resolve()) if root.is_dir() else None) if builder else None,
        # with the framework's own (a job step may name them: liberty.kept:j_keep)
        "callables": [c.to_dict() for c in [*catalog, *framework_callables()]
                      if offered(connectors, application_of(c.callable)) and (builder or principal.has_permission(f"plugin:{c.callable}"))],
    }


@router.post("/run", summary="Run a plugin callable")
async def run_plugin(
    request: Request,
    principal: CurrentPrincipal,
    connectors: Connectors,
    body: dict[str, Any] | None = Body(default=None),
) -> dict[str, Any]:
    """Invoke ``{callable, params}`` synchronously and return its result.

    Response shape (read by the call_plugin action when ``bind_result``):
    ``{success, callable, rows_affected, extras, rows, first_row}`` — a dict-returning callable's
    value lands in ``extras`` / ``first_row`` so a later chain step can bind ``<step>.first_row.<k>``.
    """
    body = body or {}
    ref = body.get("callable")
    if not isinstance(ref, str) or ":" not in ref:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail="`callable` must be 'module:function'"
        )
    params = body.get("params") or {}
    if not isinstance(params, dict):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="`params` must be an object")

    mode, store = body.get("kept"), getattr(request.app.state, "kept", None)
    if mode not in kept.MODES or store is None:
        return await run_plugin_callable(request.app.state, principal, connectors, ref, params, body.get("_change_context"))

    # A kept answer (liberty.kept): what the function answered before, returned at once — "refresh" computes anew.
    # The permission and the allow-list first: the store is never read for a caller who may not run the function.
    _may_run(principal, ref, connectors)
    scope = kept.scope_of(principal)
    if mode == kept.USE:
        try:
            hit = await store.get(ref, params, scope)
        except Exception:  # noqa: BLE001 — a store that cannot be read: compute, as without it
            _log.exception("kept answers: could not be read for %s", ref)
            hit = None
        if hit is not None:
            return {"success": True, "callable": ref, "rows_affected": None, "extras": hit["answer"], "rows": [], "first_row": hit["answer"],
                    "kept": {"at": hit["at"], "by": hit["by"], "ms": hit["ms"], "fresh": False}}
    started = time.monotonic()
    result = await run_plugin_callable(request.app.state, principal, connectors, ref, params, body.get("_change_context"))
    answer = result.get("extras")
    if isinstance(answer, dict) and answer:
        took = int((time.monotonic() - started) * 1000)
        try:
            result["kept"] = {**await store.put(ref, params, answer, scope=scope, by=principal.username, duration_ms=took), "fresh": True}
        except Exception:  # noqa: BLE001 — the answer is still the caller's; it is only not kept
            _log.exception("kept answers: could not be stored for %s", ref)
    return result


def _licensed(connectors: Any, ref: str) -> None:
    """Refuse a function of an application the licence does not cover. What another application's own code imports
    from it is not asked here: only what is run by name."""
    if not offered(connectors, application_of(ref)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"The licence of this installation does not cover the application {application_of(ref)}.")


def _may_run(principal: Any, ref: str, connectors: Any = None) -> None:
    """The gate of :func:`run_plugin_callable`, alone: the permission, the licence, then the allow-list."""
    require_permission(principal, f"plugin:{ref}")
    _licensed(connectors, ref)
    if ref not in {c.callable for c in discover_callables(_plugins_root())}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"Unknown plugin callable: {ref}")


def _may_point_at(principal: Any, ref: str, params: dict[str, Any], connectors: Any) -> None:
    """A function pointed at another connector than its own (``connector = "…"`` given, or any parameter whose default
    is a connector): the caller must be allowed that connector — a query or an endpoint of it. The ``plugin:``
    permission covers what the function does on its own connector; it is not a way around another connector's
    grants. A superuser may anything; the server's own runs (a job) do not come here."""
    if principal is None or getattr(principal, "is_superuser", False) or not params:
        return
    try:
        target = resolve_callable(ref)
    except PluginInvocationError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    for name in connector_arguments(target, params, connectors if connectors is not None else ()):
        if not principal.may_use_connector(name):
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"Missing permission: the connector {name} (a query or an endpoint of it)")


async def run_plugin_callable(
    state: Any, principal: Any, connectors: Any, ref: str, params: dict[str, Any], action_ctx: Any = None,
    injected: tuple[tuple[str, Any], ...] = (), *, permission: bool = True, quiet: bool = False,
) -> dict[str, Any]:
    """Run the plugin callable *ref* for *principal* — the route's body, also what a ``call_plugin``
    step does when a screen action runs on the server (:mod:`liberty.screens.actions`): the
    ``plugin:<ref>`` permission, the allow-list, the change-package capture. Raises HTTPException.

    ``permission=False``: the ``plugin:`` permission is not asked — the caller checked its own gate (a screen's
    function, :mod:`liberty.screens.app_hooks`: the screen's read permission); the licence and the allow-list still
    hold. ``quiet``: a failure is not logged here — the caller says it (once)."""
    if permission:
        require_permission(principal, f"plugin:{ref}")
    _licensed(connectors, ref)

    # Refuse anything not discovered under plugins/ — bounds the callable to real plugin entry
    # points (the module:function string can't be used to import an arbitrary module).
    known = {c.callable for c in discover_callables(_plugins_root())}
    if ref not in known:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"Unknown plugin callable: {ref}")
    _may_point_at(principal, ref, params, connectors)

    settings = getattr(state, "settings", None)
    # The change-package DB — injected for callables that declare a ``changesets`` param (e.g. a
    # batch re-merge that reads the active draft package's touched roles). Only injected when the
    # callable asks for it and it's available (the invoker skips None).
    changesets_db = getattr(state, "changesets_db", None)
    ctx = RunContext(
        run_id=f"action:{principal.username}",
        job_id="__action__",
        trigger=ManualTrigger(triggered_by=principal.username),
    )
    try:
        result: StepResult = await invoke_callable(
            ref,
            dict(params),
            injections=(("connectors", connectors), ("ctx", ctx), ("settings", settings), ("changesets", changesets_db),
                        # the installation itself (liberty.web.instance): its licence key, a pool's secret — a superuser's
                        ("instance", getattr(state, "instance", None)), *injected),
        )
    except PluginInvocationError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — surface any callable error as a 400 with its message
        if not quiet:
            _log.exception("plugin run failed: callable=%s user=%s", ref, principal.username)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"{ref}: {exc}") from exc

    # Change-package capture for a call_plugin action fired from a change-tracked screen. A tracked
    # screen CAPTURES every call (so the package shows it for review); the action's ``change_replay``
    # opt-in — threaded in the tag as ``replay`` — decides whether APPLY re-runs the callable on the
    # target (a plugin's side effects can't be drift-checked). Best-effort — never fails the call.
    changesets = getattr(state, "changesets_db", None)
    screens = getattr(state, "screens", None)
    a_screen = None
    if changesets is not None and isinstance(action_ctx, dict) and screens is not None:
        a_app, a_id = action_ctx.get("app"), action_ctx.get("screen")
        if a_app and a_id:
            a_screen = (screens.screens.get(a_app) or {}).get(a_id)
    if a_screen is not None and getattr(a_screen, "change_tracked", False):
        from liberty.changesets.capture import capture_invocation
        from liberty.changesets.models import Operation
        app_scope = getattr(a_screen, "connector", None) or action_ctx.get("app")
        try:
            await capture_invocation(
                changesets, application=app_scope, connector=app_scope,
                operation=Operation.CALL_PLUGIN.value, target=ref, params=params,
                entity=getattr(a_screen, "change_entity", None), user=principal.username,
                post_apply_ids=list(getattr(a_screen, "post_apply", None) or []),
                replay=bool(action_ctx.get("replay", True)),
                key_override=action_ctx.get("entity_key") or None,
                source_action=action_ctx.get("action") or None,
            )
        except Exception as exc:  # noqa: BLE001 — capture must never fail the (committed) plugin run
            _log.error("call_plugin change capture failed for %s: %s", ref, exc)

    extras = result.extras or {}
    rows = [extras] if extras else []
    return {
        "success": True,
        "callable": ref,
        "rows_affected": result.rows_affected,
        "extras": extras,
        "rows": rows,
        "first_row": extras,
    }


# ── files to and from an application's function ─────────────────────────────────────────────────────────────────────

#: a part of a relative path an upload may carry (a folder dropped: "sub/a.pdf") — never "..", never absolute
_SAFE_PART = re.compile(r"^[^/\\\x00]+$")


def safe_relative(path: str | None, fallback: str) -> str:
    """The relative path a browser gave a dropped file (its folders), made safe: ``/`` separators, no empty / ``.`` /
    ``..`` part, no drive or root — else just the file name. What the function gets as ``rel``."""
    parts = [p for p in re.split(r"[\\/]+", str(path or "")) if p not in ("", ".")]
    if not parts or any(p == ".." or not _SAFE_PART.match(p) or ":" in p for p in parts):
        return os.path.basename(str(fallback or "file").replace("\\", "/")) or "file"
    return "/".join(parts)


@router.post("/upload", summary="Send files to a plugin callable")
async def upload_to_plugin(
    request: Request,
    principal: CurrentPrincipal,
    connectors: Connectors,
    callable: Annotated[str, Form(description="The function, `module:function`.")],
    files: Annotated[list[UploadFile], File(description="The files.")],
    params: Annotated[str, Form(description="Its other arguments, as a JSON object.")] = "{}",
    paths: Annotated[str, Form(description="Each file's relative path when a folder was dropped (a JSON list, in the files' order).")] = "[]",
) -> dict[str, Any]:
    """Hand files to an application's function — what a page's drop zone sends. Each file is written to a private
    temporary folder first (its size checked against ``[app] upload_max_mb``), then the function runs with
    ``uploads = [{name, rel, path, size, content_type}]`` (``rel``: the file's folders when a folder was dropped, made
    safe) beside its *params*; the temporary files are removed after it returns — the function moves or copies what
    it keeps. The same gate as ``/run``: the ``plugin:<callable>`` permission, the licence, the allow-list. Answers
    what ``/run`` answers."""
    ref = callable
    if ":" not in ref:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="`callable` must be 'module:function'")
    try:
        args = json.loads(params or "{}")
        rels = json.loads(paths or "[]")
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="`params` / `paths`: JSON") from exc
    if not isinstance(args, dict) or not isinstance(rels, list):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="`params` must be an object, `paths` a list")
    _may_run(principal, ref, connectors)          # before a byte is written
    settings = getattr(request.app.state, "settings", None)
    cap = int(getattr(getattr(settings, "app", None), "upload_max_mb", 1024) or 1024) * 1024 * 1024
    tmp = tempfile.mkdtemp(prefix="liberty-upload-")
    try:
        uploads: list[dict[str, Any]] = []
        for i, f in enumerate(files):
            name = os.path.basename(str(f.filename or f"file-{i}").replace("\\", "/")) or f"file-{i}"
            dest = os.path.join(tmp, str(i))
            size = 0
            with open(dest, "wb") as out:
                while chunk := await f.read(1024 * 1024):
                    size += len(chunk)
                    if size > cap:
                        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail=f"{name}: larger than {cap // (1024 * 1024)} MB ([app] upload_max_mb)")
                    out.write(chunk)
            uploads.append({"name": name, "rel": safe_relative(rels[i] if i < len(rels) else None, name), "path": dest, "size": size,
                            "content_type": f.content_type or ""})
        return await run_plugin_callable(request.app.state, principal, connectors, ref, args, injected=(("uploads", uploads),))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


#: pseudo files of the system: ``/proc/self/environ`` holds the server's secrets (the master key, the JWT secret)
_SYSTEM_PLACES = ("/proc", "/sys", "/dev")


def _installation_places(settings: Any) -> list[str]:
    """The installation's own folders, never sent by ``/file``: the configuration (``app.toml``'s folder, the
    connectors' and the accounts' files' folders, ``LIBERTY_APPS_DIR``, the applications' ``plugins``), the folder the server runs in (the default SQLite database, ``.env``), the framework's code, and
    the system's pseudo files. The filesystem's root is never one (a server started from ``/`` would refuse all)."""
    from liberty.config import resolve_app_config_path

    places: list[Any] = [resolve_app_config_path().parent, Path.cwd(), Path(__file__).resolve().parents[1], plugins_root(), *_SYSTEM_PLACES]
    for section, attr in (("connectors", "config_path"), ("auth", "toml_path")):
        p = getattr(getattr(settings, section, None), attr, None)
        if p:
            places.append(Path(p).parent)
    apps = os.environ.get("LIBERTY_APPS_DIR", "").strip()
    if apps:
        places.append(Path(apps))
    out: list[str] = []
    for p in places:
        real = os.path.realpath(str(p))
        if real != os.path.realpath(os.sep) and real not in out:
            out.append(real)
    return out


def _under(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def servable_file(answer: dict[str, Any], settings: Any = None) -> str | None:
    """The file a function's answer names to send (``/file``), or None. The rule: the answer names a FILE — an
    absolute ``path`` and its ``filename`` (a function answering ``{path}`` alone speaks of a place of its own, a
    folder made, a name inside a space: data, never a file of the server); the path, links followed, is a regular
    file; and it is not one of the installation's own (:func:`_installation_places`) unless it lies in the server's
    temporary folder (a zip made for the answer). A relative path would be read from the server's working folder —
    ``config/app.toml``, ``liberty.db`` — so it is never sent."""
    path, filename = answer.get("path"), answer.get("filename")
    if not isinstance(path, str) or not path or not isinstance(filename, str) or not filename.strip() or not os.path.isabs(path):
        return None
    real = os.path.realpath(path)
    if not os.path.isfile(real):
        return None
    temp = os.path.realpath(tempfile.gettempdir())
    in_temp = _under(real, temp)
    # the temporary folder wins over a place holding it (TMPDIR inside the server's folder), never over a place
    # inside it (a server run from /tmp keeps its configuration)
    if any(_under(real, place) and not (in_temp and not _under(place, temp)) for place in _installation_places(settings)):
        _log.warning("plugins/file: %s is one of the installation's own files — not sent", real)
        return None
    return real


@router.post("/file", summary="A file from a plugin callable")
async def file_from_plugin(
    request: Request,
    principal: CurrentPrincipal,
    connectors: Connectors,
    body: dict[str, Any] | None = Body(default=None),
) -> FileResponse:
    """The file an application's function answers, to download or to show — ``{callable, params, inline}``. The
    function returns ``{path, filename, media_type?, delete_after?}``: a file on the server it chose (the gate is
    ``/run``'s; an absolute path, never one of the installation's own files — :func:`servable_file`), sent as an attachment, or ``inline`` to be shown; ``delete_after`` removes it once sent (a zip made for
    the answer). Never run as a page of this site: ``nosniff`` and a sandboxing CSP go with it."""
    body = body or {}
    ref, params = body.get("callable"), body.get("params") or {}
    if not isinstance(ref, str) or ":" not in ref or not isinstance(params, dict):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="`callable` must be 'module:function', `params` an object")
    result = await run_plugin_callable(request.app.state, principal, connectors, ref, params)
    answer = result.get("extras") or {}
    path = servable_file(answer, getattr(request.app.state, "settings", None))
    if path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"{ref}: no file to send")
    name = str(answer.get("filename") or os.path.basename(path))
    media = str(answer.get("media_type") or mimetypes.guess_type(name)[0] or "application/octet-stream")
    return FileResponse(path, media_type=media, filename=name, content_disposition_type="inline" if body.get("inline") else "attachment",
                        headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"},
                        background=BackgroundTask(os.unlink, path) if answer.get("delete_after") else None)
