"""A secret never follows its server to another address. A developer (``liberty:develop``) edits the API connectors
and adds pools — he never sees their secrets, but the server sends them where the configuration says. So when what
is not a superuser points a connector at another host (its ``base_url``, its token endpoint, an absolute endpoint path,
its ``server``, an environment's), or adds a pool, a secret he did not type is **dropped** — he types the new server's
credentials himself: an ``ENC:`` value, a ``${VAR}`` reference, a password, a token, a signing key.

Pure: the raw tables of ``connectors.toml`` / the pools' file in, the same with the redirected secrets left out (and
what was left out) back. :mod:`liberty.web.protected_guard` applies it on the routes and checks every developer write
against it afterwards."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from urllib.parse import urlsplit

#: The fields that hold a secret, on an API connector, an environment of one (``targets``) and a pool.
SECRET_FIELDS = frozenset({"auth_password", "auth_token", "auth_jwt_key", "acting_user_key", "password", "signing_key"})


def _resolved(value: str) -> str:
    from liberty.config import substitute_env

    return str(substitute_env(value))


def connector_places(raw: Any) -> frozenset[str]:
    """Where an API connector sends what it holds: the host of every URL written in it (``base_url``, the token
    endpoint, an absolute endpoint path, an environment's ``base_url`` — ``${VAR}`` references resolved) and every
    ``server`` it names (an HTTP server pool, its own address)."""
    out: set[str] = set()

    def walk(node: Any, key: str = "") -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, str(k))
        elif isinstance(node, list):
            for v in node:
                walk(v, key)
        elif isinstance(node, str) and node:
            text = _resolved(node) if "${" in node else node
            if key == "server":
                out.add(f"server:{text}")
            elif text.lower().startswith(("http://", "https://")):
                out.add(f"host:{(urlsplit(text).hostname or '').lower()}:{urlsplit(text).port or ''}")

    walk(raw)
    return frozenset(out)


def pool_place(raw: Any) -> tuple[str, str, str] | None:
    """Where a pool's URL points: ``(host, port, database)`` (``${VAR}`` references resolved); None when it cannot be
    read."""
    url = raw.get("url") if isinstance(raw, dict) else None
    if not isinstance(url, str) or not url:
        return None
    try:
        from sqlalchemy.engine import make_url

        u = make_url(_resolved(url))
        return ((u.host or "").lower(), str(u.port or ""), str(u.database or ""))
    except Exception:  # noqa: BLE001 — an unreadable URL is nowhere: a secret does not follow it
        return None


def _secrets(node: Any, path: str = "") -> Iterable[tuple[str, str]]:
    """``(path, value)`` of every secret field under *node*."""
    if isinstance(node, dict):
        for k, v in node.items():
            here = f"{path}.{k}" if path else str(k)
            if k in SECRET_FIELDS and isinstance(v, str) and v:
                yield here, v
            else:
                yield from _secrets(v, here)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _secrets(v, f"{path}[{i}]")


def known_secrets(*docs: Any) -> set[str]:
    """Every secret value written in *docs* (raw TOML tables): what a developer may have read somewhere and must not
    send to a server of his choosing."""
    return {v for doc in docs for _p, v in _secrets(doc)}


def _drop(node: Any, keep: Any, known: set[str], dropped: list[str], path: str) -> Any:
    """*node* without the secrets that are not typed anew: equal to the one written at the same place (*keep*), or
    one known elsewhere."""
    if isinstance(node, dict):
        out: dict[str, Any] = {}
        for k, v in node.items():
            here = f"{path}.{k}" if path else str(k)
            was = keep.get(k) if isinstance(keep, dict) else None
            if k in SECRET_FIELDS and isinstance(v, str) and v and (v == was or v in known):
                dropped.append(here)
                continue
            out[k] = _drop(v, was, known, dropped, here)
        return out
    if isinstance(node, list):
        return [_drop(v, None, known, dropped, f"{path}[{i}]") for i, v in enumerate(node)]
    return node


def drop_redirected_connector_secrets(name: str, new: dict[str, Any], old: dict[str, Any] | None,
                                      known: set[str]) -> tuple[dict[str, Any], list[str]]:
    """*new* (an API connector as a developer saves it) with the secrets he did not type left out when it now points
    somewhere else than *old* (on disk; None for a new connector: every secret known elsewhere is left out). Returns
    ``(connector, dropped paths)``. A connector that stays where it was keeps its secrets."""
    if not isinstance(new, dict) or new.get("type", "sql") != "api":
        return new, []
    if old is not None and connector_places(new) == connector_places(old):
        return new, []
    dropped: list[str] = []
    out = _drop(new, old or {}, known, dropped, name)
    return out, dropped


def drop_redirected_pool_secrets(name: str, new: dict[str, Any], pools_on_disk: dict[str, Any],
                                 known: set[str]) -> tuple[dict[str, Any], list[str]]:
    """*new* (a pool a developer adds or tries) with a secret left out when it is one already written for a pool
    pointing elsewhere, or anywhere else in the configuration. A secret of a pool at the same place (host, port,
    database) stays — the same server."""
    place = pool_place(new)
    same_place = {v for p in pools_on_disk.values() if isinstance(p, dict) and place is not None and pool_place(p) == place
                  for _path, v in _secrets(p)}
    dropped: list[str] = []
    out: dict[str, Any] = {}
    for k, v in new.items():
        if k in SECRET_FIELDS and isinstance(v, str) and v and v in known and v not in same_place:
            dropped.append(f"{name}.{k}")
            continue
        out[k] = v
    return out, dropped


def redirected(before_connectors: dict[str, Any], after_connectors: dict[str, Any], before_pools: dict[str, Any],
               after_pools: dict[str, Any], known: set[str]) -> list[str]:
    """What a write took to another place with a secret it did not type (the check after any developer write): an
    API connector pointing elsewhere with a secret kept, a new connector or a new pool carrying one already known."""
    found: list[str] = []
    for name, new in after_connectors.items():
        if not isinstance(new, dict) or new.get("type", "sql") != "api":
            continue
        old = before_connectors.get(name)
        if old == new:
            continue
        _, dropped = drop_redirected_connector_secrets(name, new, old if isinstance(old, dict) else None, known)
        found += dropped
    for name, new in after_pools.items():
        if name in before_pools or not isinstance(new, dict):
            continue
        _, dropped = drop_redirected_pool_secrets(name, new, before_pools, known)
        found += dropped
    return found
