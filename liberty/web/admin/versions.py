"""``/admin`` — config version history (filesystem snapshots) (split from ``liberty/web/admin.py``)."""

from __future__ import annotations

from pathlib import Path

from fastapi import HTTPException, Request, status
from fastapi.responses import Response
from liberty.auth.principal import Principal
from liberty.web.admin._base import Developer, may_touch_file, router
from liberty.web.admin.bundles import _BUNDLE_PREFIX, reload_connectors


# ── config version history (filesystem snapshots; see liberty.versioning) ─────────────────
# A developer works on the files the builders write (:func:`~liberty.web.admin._base.developer_files`); the history of
# app.toml, the pools' file, auth.toml, theme.toml, roles.toml… — read, restored, cleared — is a superuser's.

_ADMIN_FILE = "this configuration file is administered by a superuser"


def _refuse_admin_file(request: Request, principal: Principal, path: Path) -> None:
    if not may_touch_file(request, principal, path):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=_ADMIN_FILE)


def _pools_of(text: bytes | str) -> object:
    import tomllib
    try:
        return tomllib.loads(text.decode("utf-8") if isinstance(text, bytes) else text).get("pools")
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        return None


def _version_guard(request: Request, principal: Principal, version_id: int, *, restoring: bool = False) -> None:
    """403 when *principal* may not touch version *version_id*'s file; restoring connectors.toml that holds the pools
    (no ``[connectors] pools_path``) is a developer's only when the version leaves the pools as they are."""
    store = getattr(request.app.state, "config_versions", None)
    v = store.get(version_id) if store is not None else None
    if v is None or principal.is_superuser:
        return
    live = store.live_path(v.rel_path)
    _refuse_admin_file(request, principal, live)
    conn = request.app.state.settings.connectors
    if restoring and live.resolve() == Path(conn.config_path).resolve() and not conn.pools_path:
        old = store.content(version_id) or b""
        now = live.read_bytes() if live.is_file() else b""
        if _pools_of(old) != _pools_of(now):
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="this version changes the pools: a superuser restores it")

@router.get("/config/raw", summary="Read a config file (raw)")
async def read_config_raw(request: Request, principal: Developer, file: str) -> Response:
    """The LIVE bytes of a config file (e.g. ``screens.toml``) — read-only, for diffing a stored
    version against the current file. (The legacy raw *editor* was removed; this read-only peek is
    safe and never writes.) Resolved under the config dir; path-traversal is rejected."""
    base = request.app.state.settings.connectors.config_path.parent.resolve()
    target = (base / file).resolve()
    if base not in target.parents or not target.is_file():   # must live under the config dir
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="file not found")
    _refuse_admin_file(request, principal, target)
    return Response(content=target.read_bytes(), media_type="text/plain; charset=utf-8")


@router.get("/config/versions", summary="List config versions")
async def list_config_versions(request: Request, principal: Developer, file: str | None = None) -> dict[str, object]:
    """Snapshot history — every version of *file* (e.g. ``screens.toml``), newest first; or every
    version across all config files when *file* is omitted."""
    store = getattr(request.app.state, "config_versions", None)
    if store is None:
        return {"versions": []}
    base = request.app.state.settings.connectors.config_path.parent
    versions = store.list_versions((base / file) if file else None)
    # Screen+dependency bundles live in the same store under a ``screen:`` synthetic key — keep them
    # out of the file-history list (they have their own /config/screen-versions surface).
    # a developer is shown the history of the files he works on (the administration's are a superuser's)
    return {"versions": [v.to_dict() for v in versions if not v.rel_path.startswith(_BUNDLE_PREFIX)
                         and (principal.is_superuser or may_touch_file(request, principal, store.live_path(v.rel_path)))]}


@router.get("/config/versions/{version_id}/content", summary="Get a version's content")
async def config_version_content(version_id: int, request: Request, principal: Developer) -> Response:
    """A version's raw TOML text — the frontend diffs two of these client-side (Monaco)."""
    _version_guard(request, principal, version_id)
    store = getattr(request.app.state, "config_versions", None)
    data = store.content(version_id) if store is not None else None
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="version not found")
    return Response(content=data, media_type="text/plain; charset=utf-8")


@router.get("/config/versions/{version_id}/download", summary="Download a version")
async def config_version_download(version_id: int, request: Request, principal: Developer) -> Response:
    _version_guard(request, principal, version_id)
    store = getattr(request.app.state, "config_versions", None)
    v = store.get(version_id) if store is not None else None
    data = store.content(version_id) if store is not None else None
    if v is None or data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="version not found")
    stem, suffix = Path(v.rel_path).stem, Path(v.rel_path).suffix
    fname = f"{stem}.v{v.version_num}{suffix}"
    return Response(content=data, media_type="application/toml",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.post("/config/versions/{version_id}/restore", summary="Restore a version")
async def restore_config_version(version_id: int, request: Request, principal: Developer) -> dict[str, object]:
    """Write a version's content back to its live file (snapshotting the current one first), then
    reload so it takes effect immediately. Returns the restored file + the reload summary."""
    store = getattr(request.app.state, "config_versions", None)
    if store is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="config versioning is unavailable")
    _version_guard(request, principal, version_id, restoring=True)
    live = store.restore(version_id, who=principal.username)
    if live is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="version not found")
    reload_result = await reload_connectors(request, principal)
    return {"restored": live.name, "reload": reload_result}


@router.delete("/config/versions/{version_id}", summary="Delete a config version")
async def delete_config_version(version_id: int, request: Request, principal: Developer) -> dict[str, object]:
    """Permanently delete one file-version snapshot (file + index row). Screen bundles are deleted via
    their own endpoint — this 404s on a bundle id so the two surfaces stay separate. Does not touch
    the live config."""
    store = getattr(request.app.state, "config_versions", None)
    if store is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="config versioning is unavailable")
    v = store.get(version_id)
    if v is None or v.rel_path.startswith(_BUNDLE_PREFIX):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="version not found")
    _version_guard(request, principal, version_id)
    store.delete(version_id)
    return {"deleted": version_id}


@router.delete("/config/versions", summary="Clear a file's version history")
async def clear_config_versions(request: Request, principal: Developer, file: str) -> dict[str, object]:
    """Delete EVERY stored version of one config file. The live file is untouched — only its history
    is cleared."""
    store = getattr(request.app.state, "config_versions", None)
    if store is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="config versioning is unavailable")
    base = request.app.state.settings.connectors.config_path.parent
    rel = store._rel(base / file)
    if rel.startswith(_BUNDLE_PREFIX):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="file not found")
    _refuse_admin_file(request, principal, base / file)
    return {"deleted": store.delete_key(rel)}
