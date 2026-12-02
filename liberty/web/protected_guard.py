"""What is not a superuser never reaches Liberty's own tables nor sends a secret elsewhere — the web side of
:mod:`liberty.protected` and :mod:`liberty.secrets_guard`.

* :func:`refuse_protected` / :func:`refuse_protected_connector` — the routes that READ or WRITE a database for a
  builder (the SQL test, a table's structure, an interface, a pool's schemas, the dictionary scan, the Explorer's
  entity, a report's columns…) refuse a protected pool to who is not a superuser (403);
* :class:`ProtectedConfigMiddleware` — after any write under ``/admin`` by who is not a superuser, the configuration
  is checked: a connector on a protected pool added, changed or removed, an interface reading or writing one, a pool
  that was there changed or removed, a secret sent to another place — and when it was, every file is put back as it
  was, the runtime rebuilt, and the answer is a 403. Whatever route wrote it (the editors, the proposals, a module, a
  clone, a rename…): one check for all."""

from __future__ import annotations

import json
import logging
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status

from liberty.auth.principal import Principal, current_principal
from liberty.protected import connector_pools, interface_pools, protected_pools, raw_connector_pools

_log = logging.getLogger(__name__)

PROTECTED_DETAIL = "holds Liberty's own tables (accounts, roles, runs, approvals…): a superuser's"


def _caller(principal: Principal | None) -> Principal | None:
    return principal if principal is not None else current_principal.get()


def refuse_protected(state: Any, pools: Iterable[str], what: str, principal: Principal | None = None) -> None:
    """403 when *pools* holds a protected pool and the caller is not a superuser."""
    who = _caller(principal)
    if who is None or who.is_superuser:
        return
    hit = {p for p in pools if p} & protected_pools(state)
    if hit:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"{what}: {', '.join(sorted(hit))} {PROTECTED_DETAIL}")


def refuse_protected_connector(state: Any, connector: str | None, what: str, principal: Principal | None = None) -> None:
    """403 when the SQL connector *connector* runs on a protected pool and the caller is not a superuser."""
    refuse_protected(state, connector_pools(getattr(state, "connectors", None), connector), what, principal)


def visible_pools(state: Any, names: Iterable[str], principal: Principal | None = None) -> list[str]:
    """*names* without the protected pools, for who is not a superuser (a list a builder picks from)."""
    who = _caller(principal)
    if who is None or who.is_superuser:
        return list(names)
    hidden = protected_pools(state)
    return [n for n in names if n not in hidden]


# ── the check after a write ────────────────────────────────────────────────────────────────────────────


def _toml(path: Path | None) -> dict[str, Any]:
    if path is None or not path.is_file():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError):
        return {}


@dataclass
class Snapshot:
    files: dict[Path, bytes | None]
    connectors: dict[str, Any]
    pools: dict[str, Any]
    interfaces: dict[str, Any]
    explorer: dict[str, Any]
    protected: frozenset[str]


def snapshot(state: Any) -> Snapshot:
    """The configuration files as they are (to put them back) and what the check compares."""
    from liberty.auth.dependencies import _config_files

    settings = state.settings
    conn_path = Path(settings.connectors.config_path)
    pools_path = Path(settings.connectors.pools_path) if settings.connectors.pools_path else None
    files: dict[Path, bytes | None] = {}
    # the files the settings name, there or not yet (a write that creates one is undone by removing it)
    named = {Path(p) for p in (getattr(getattr(settings, sec, None), "config_path", None)
                               for sec in ("menus", "screens", "charts", "actions", "dashboards", "explorer", "interfaces", "ai",
                                           "jobs", "notify")) if p}
    for f in _config_files(settings) | named | {conn_path} | ({pools_path} if pools_path else set()):
        try:
            files[f] = f.read_bytes() if f.is_file() else None
        except OSError:
            files[f] = None
    conn_doc = _toml(conn_path)
    pools = dict(conn_doc.get("pools") or {})
    if pools_path is not None:
        pools.update(_toml(pools_path).get("pools") or {})
    iface_path = getattr(getattr(settings, "interfaces", None), "config_path", None)
    explorer_path = getattr(getattr(settings, "explorer", None), "config_path", None)
    return Snapshot(files=files, connectors=dict(conn_doc.get("connectors") or {}), pools=pools,
                    interfaces=dict(_toml(Path(iface_path)).get("interfaces") or {}) if iface_path else {},
                    explorer=dict(_toml(Path(explorer_path)).get("explorer") or {}) if explorer_path else {},
                    protected=protected_pools(state))


def _explorer_entities_on(snap: Snapshot, connectors: set[str]) -> dict[str, Any]:
    """The Explorer entities (``app/model/entity``) read on one of *connectors* — an entity may name a raw table."""
    out: dict[str, Any] = {}
    for app, models in snap.explorer.items():
        for model, body in (models or {}).items() if isinstance(models, dict) else ():
            for eid, ent in ((body or {}).get("entities") or {}).items() if isinstance(body, dict) else ():
                if isinstance(ent, dict) and (ent.get("connector") or app) in connectors:
                    out[f"{app}/{model}/{eid}"] = ent
    return out


def _on_protected_connectors(snap: Snapshot, protected: frozenset[str]) -> dict[str, Any]:
    return {n: c for n, c in snap.connectors.items() if raw_connector_pools(c) & protected}


def _on_protected_interfaces(snap: Snapshot, protected: frozenset[str]) -> dict[str, Any]:
    def pools(raw: Any) -> set[str]:
        if not isinstance(raw, dict):
            return set()
        from types import SimpleNamespace
        return interface_pools(SimpleNamespace(source=SimpleNamespace(pool=(raw.get("source") or {}).get("pool")),
                                               target=SimpleNamespace(pool=(raw.get("target") or {}).get("pool"))))
    return {n: i for n, i in snap.interfaces.items() if pools(i) & protected}


def as_loaded(name: str, raw: Any) -> Any:
    """A connector as the runtime reads it (``${VAR}`` resolved, validated, defaults filled) — a save that writes the
    same connector in another shape (a default left out, a section reordered) is no change."""
    if raw is None:
        return None
    try:
        from liberty.config import substitute_env
        from liberty.connectors.config import ConnectorsFile, _migrate_legacy_shape

        data = _migrate_legacy_shape(substitute_env({"connectors": {name: raw}}))
        return ConnectorsFile.model_validate(data).connectors[name].model_dump()
    except Exception:  # noqa: BLE001 — what does not validate is compared as written
        return raw


def _interface_loaded(raw: Any) -> Any:
    if raw is None:
        return None
    try:
        from liberty.etl.interfaces import Interface

        return Interface.model_validate(raw).model_dump()
    except Exception:  # noqa: BLE001
        return raw


def violations(before: Snapshot, after: Snapshot) -> list[str]:
    """What a write by who is not a superuser may not do, said one line each (empty: nothing)."""
    from liberty.secrets_guard import known_secrets, redirected

    protected = before.protected
    out: list[str] = []
    b, a = _on_protected_connectors(before, protected), _on_protected_connectors(after, protected)
    for name in sorted(set(b) | set(a)):
        if as_loaded(name, b.get(name)) != as_loaded(name, a.get(name)):
            out.append(f"connector {name!r}: on a pool that {PROTECTED_DETAIL}")
    b, a = _on_protected_interfaces(before, protected), _on_protected_interfaces(after, protected)
    for name in sorted(set(b) | set(a)):
        if _interface_loaded(b.get(name)) != _interface_loaded(a.get(name)):
            out.append(f"interface {name!r}: reads or writes a pool that {PROTECTED_DETAIL}")
    on_protected = set(_on_protected_connectors(before, protected)) | set(_on_protected_connectors(after, protected))
    b, a = _explorer_entities_on(before, on_protected), _explorer_entities_on(after, on_protected)
    for name in sorted(set(b) | set(a)):
        if b.get(name) != a.get(name):
            out.append(f"explorer entity {name!r}: reads a pool that {PROTECTED_DETAIL}")
    for name, pool in before.pools.items():
        if after.pools.get(name) != pool:
            out.append(f"pool {name!r}: a pool is changed or removed on the Pools page, a superuser's")
    known = known_secrets({"connectors": before.connectors, "pools": before.pools})
    for path in redirected(before.connectors, after.connectors, before.pools, after.pools, known):
        out.append(f"{path}: a secret is not sent to another server — type that server's own")
    return out


def restore(snap: Snapshot) -> None:
    """Every file put back as *snap* holds it (a file that was not there removed)."""
    for path, data in snap.files.items():
        try:
            now = path.read_bytes() if path.is_file() else None
            if now == data:
                continue
            if data is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(data)
        except OSError:
            _log.exception("protected config: %s could not be put back", path)


_SAFE = frozenset({"GET", "HEAD", "OPTIONS"})


class ProtectedConfigMiddleware:
    """The check after every write under ``/admin`` by who is not a superuser (pure ASGI: the answer is held until the
    configuration is checked, then sent — or replaced by a 403 once everything is put back)."""

    def __init__(self, app: Any) -> None:
        self.app = app

    def _caller(self, scope: dict[str, Any]) -> Principal | None:
        app = scope.get("app")
        tokens = getattr(getattr(app, "state", None), "token_service", None)
        if tokens is None:
            return None
        auth = dict(scope.get("headers") or []).get(b"authorization", b"").decode("latin-1")
        scheme, _, token = auth.partition(" ")
        if scheme.lower() != "bearer" or not token:
            return None
        from liberty.auth.tokens import ACCESS

        try:
            return Principal.from_claims(tokens.decode(token.strip(), expected_type=ACCESS))
        except Exception:  # noqa: BLE001 — not a valid access token: the route refuses it itself
            return None

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        path = scope.get("path") or ""
        if scope.get("type") != "http" or scope.get("method") in _SAFE or "/admin/" not in path + "/":
            await self.app(scope, receive, send)
            return
        app = scope.get("app")
        who = self._caller(scope)
        state = getattr(app, "state", None)
        if who is None or who.is_superuser or getattr(state, "settings", None) is None:
            await self.app(scope, receive, send)
            return
        before = snapshot(state)
        held: list[dict[str, Any]] = []

        async def hold(message: dict[str, Any]) -> None:
            held.append(message)

        await self.app(scope, receive, hold)
        found = violations(before, snapshot(state))
        if not found:
            for message in held:
                await send(message)
            return
        _log.warning("protected config: %s's change to %s put back — %s", who.username, path, "; ".join(found))
        restore(before)
        try:
            from liberty.runtime import rebuild_runtime

            await rebuild_runtime(app)
        except Exception:  # noqa: BLE001 — the files are back; the next reload reads them
            _log.exception("protected config: the runtime could not be rebuilt after putting the files back")
        body = json.dumps({"detail": "; ".join(found)}).encode("utf-8")
        await send({"type": "http.response.start", "status": 403,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})


# ── a secret never sent to another server ─────────────────────────────────────────────────────────────


def secrets_on_disk(state: Any) -> tuple[dict[str, Any], dict[str, Any], set[str]]:
    """``(connectors, pools, known secrets)`` as the files write them (raw: ``ENC:`` values and ``${VAR}`` references as
    they are) — what :mod:`liberty.secrets_guard` compares a developer's change with."""
    from liberty.secrets_guard import known_secrets

    snap = snapshot(state)
    return snap.connectors, snap.pools, known_secrets({"connectors": snap.connectors, "pools": snap.pools})


def pool_without_redirected_secrets(state: Any, name: str, pool: dict[str, Any], principal: Principal | None = None) -> tuple[dict[str, Any], list[str]]:
    """*pool* (added or tried by who is not a superuser) without a secret already written elsewhere, unless for a pool
    at the same place (:func:`liberty.secrets_guard.drop_redirected_pool_secrets`); a superuser's as given."""
    from liberty.secrets_guard import drop_redirected_pool_secrets

    who = _caller(principal)
    if who is None or who.is_superuser or not isinstance(pool, dict):
        return pool, []
    _conns, pools, known = secrets_on_disk(state)
    return drop_redirected_pool_secrets(name, pool, pools, known)
