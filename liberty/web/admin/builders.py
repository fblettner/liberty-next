"""``/admin`` — structured config: the configuration builders' parsed GET / PUT (split from ``liberty/web/admin.py``)."""

from __future__ import annotations

import copy
import re
import tomllib
from pathlib import Path
from typing import Any

import tomlkit
from fastapi import HTTPException, Request, status
from liberty.web.admin._base import Developer, Superuser, _drop_none, _dump_screen, _snapshot_config, router
from liberty.web.admin.bundles import _capture_screen_bundles
from pydantic import BaseModel, ValidationError

from liberty.actions.config import SharedActionsFile
from liberty.ai.appconfig import AiFile
from liberty.charts.config import ChartsFile
from liberty.config import (
    keep_env_refs,
    substitute_env,
)
from liberty.connectors.config import (
    ApiConnectorConfig,
    ConnectorsFile,
    PoolConfig,
    SqlConnectorConfig,
    load_connectors_file,
    parse_connectors,
    read_raw_pools,
)
from liberty.connectors.dictionary import (
    DictionaryFile,
    load_dictionary,
    parse_dictionary,
)
from liberty.crypto import CryptoError, encrypt, is_encrypted
from liberty.dashboards.config import DashboardsFile
from liberty.explorer import ExplorerFile
from liberty.framework_enums import FRAMEWORK_ENUMS
from liberty.licensing import ALWAYS_LICENSED_CONNECTORS
from liberty.menus import load_menus
from liberty.menus.config import MenusFile, parse_menus
from liberty.screens import Screen, load_screens
from liberty.screens.config import ScreensFile, parse_screens
from liberty.field_labels import apply_labels
from liberty.web.deps import request_language
from liberty.web.save_errors import config_invalid


# ── structured config: the Phase-7 builders ───────────────────────────────────────────────
@router.get("/config/schema", summary="Get config JSON Schemas")
async def get_config_schema(request: Request, _: Developer) -> dict[str, Any]:
    """JSON Schema of the structured-config models — the builder UI renders forms from it.
    Each carries its own ``$defs`` (QueryDef / ColumnHint / ParamDef / …) for the UI to resolve.
    ``framework_enums`` is v2's port of v1's ``ly_enum``-for-the-framework (the reusable dropdowns
    that power format/rules/dialect/method/… in the builder) — merged on the fly: the operator's
    ``dictionary.toml`` ``[framework_enums.*]`` section *replaces* the bundled entry for that id,
    so a new "Datasource Type" value can be added without a code change."""
    bundled: dict[str, dict[str, Any]] = {k: dict(v) for k, v in FRAMEWORK_ENUMS.items()}
    overrides = load_dictionary(_dictionary_path(request.app.state.settings)).framework_enums
    for enum_id, ed in overrides.items():
        bundled[enum_id] = {
            "label": ed.label or enum_id,
            "values": [
                {"value": v.value, "label": v.label or v.value, **({"l": v.l} if v.l else {})}
                for v in ed.values
            ],
        }
    # The forms drawn from a schema get their labels and short hints from the catalogue
    # (liberty/field_labels.py), in the request's language; the other sections have editors of their own.
    language = request_language(request)

    def labelled(model: Any) -> dict[str, Any]:
        return apply_labels(model.model_json_schema(), model, language)

    return {
        "pool": labelled(PoolConfig),
        "sql": labelled(SqlConnectorConfig),
        "api": ApiConnectorConfig.model_json_schema(),
        "dictionary": labelled(DictionaryFile),
        "menus": labelled(MenusFile),
        "screens": labelled(ScreensFile),
        "charts": ChartsFile.model_json_schema(),
        "actions": labelled(SharedActionsFile),
        "dashboards": DashboardsFile.model_json_schema(),
        "explorer": ExplorerFile.model_json_schema(),
        "ai": AiFile.model_json_schema(),
        "framework_enums": bundled,
    }


def _dictionary_path(settings: Any) -> Path:
    """Resolve where ``dictionary.toml`` lives — explicit ``[connectors] dictionary_path`` setting,
    else next to ``connectors.toml`` (matching what :func:`load_connectors` does)."""
    explicit = settings.connectors.dictionary_path
    if explicit:
        return Path(explicit)
    return Path(settings.connectors.config_path).with_name("dictionary.toml")


#: A password written in a URL (``scheme://user:password@host``).
_URL_PASSWORD = re.compile(r"(://[^:/@\s]*:)[^@\s]*@")


def without_secrets(pool: dict[str, Any]) -> dict[str, Any]:
    """*pool* as a developer sees it: its secrets (password, signing key, the password in its URL) left out — the
    editors he opens name a pool, they never change one (that is the Pools page, a superuser's)."""
    out = {k: v for k, v in pool.items() if k not in _POOL_PASSWORD_FIELDS}
    if isinstance(out.get("url"), str):
        out["url"] = _URL_PASSWORD.sub(r"\1***@", out["url"])
    return out


@router.get("/config/pools", summary="Get pools")
async def get_pools_config(request: Request, principal: Developer) -> dict[str, Any]:
    """The current ``[pools.*]`` as ``{name: PoolConfig dict}`` (a missing file → no pools): connectors.toml's,
    overlaid by ``[connectors] pools_path``'s when set — ``path`` is the file a save writes to. A developer gets them
    without their secrets (:func:`without_secrets`)."""
    s = request.app.state.settings.connectors
    cfg = load_connectors_file(Path(s.config_path), pools_path=s.pools_path)
    pools = {name: p.model_dump() for name, p in cfg.pools.items()}
    if not principal.is_superuser:
        pools = {name: without_secrets(p) for name, p in pools.items()}
    return {"path": str(_pools_file(request)), "pools": pools}


def _pools_file(request: Request) -> Path:
    """Where the Pools editor saves: ``[connectors] pools_path`` when set, else connectors.toml."""
    s = request.app.state.settings.connectors
    return Path(s.pools_path or s.config_path)


class PoolsBody(BaseModel):
    pools: dict[str, dict[str, Any]]


class PoolTestBody(BaseModel):
    pool: dict[str, Any]


@router.post("/config/pools/test", summary="Test a pool's connection")
async def probe_pool_connection(body: PoolTestBody, request: Request, _: Developer) -> dict[str, Any]:
    """Open one connection with the pool **as the editor holds it** (saved or not) and run ``SELECT 1``:
    ``{ok, dialect, duration_ms, version}`` or ``{ok: false, error}`` with the driver's own words. Nothing is
    saved and the running pools are not touched — the probe has its own engine, closed afterwards. A
    ``${VAR}`` typed in the form is resolved from the server's environment, as a saved pool's is."""
    from liberty.connectors.db import try_pool

    settings = request.app.state.settings
    # a secret written for another server is not sent to the one tried (liberty.secrets_guard): typed anew
    from liberty.web.protected_guard import pool_without_redirected_secrets
    body.pool, _dropped = pool_without_redirected_secrets(request.app.state, "tried", body.pool)
    try:
        cfg = PoolConfig.model_validate(substitute_env(body.pool))
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"invalid pool: {exc}") from exc
    return await try_pool(cfg, master_key=settings.crypto.master_key, oracle_thick=settings.app.oracle_thick)


class CreateDatabaseBody(BaseModel):
    admin_pool: str
    database: str
    owner: str
    password: str
    readonly: str | None = None
    readonly_password: str | None = None


@router.post("/config/pools/create-database", summary="Create a database")
async def create_database(body: CreateDatabaseBody, request: Request, _: Developer) -> dict[str, Any]:
    """Create the account and the database it owns — and a read-only account when asked — on the PostgreSQL server
    of *admin_pool* (:mod:`liberty.connectors.provision`). Returns ``{steps, pool}``: what was done, and the pool that
    reaches the new database (its password already ``ENC:``), for the editor to add and save. Nothing is saved here."""
    from liberty.connectors.provision import ProvisionError, create_postgres_database

    settings = request.app.state.settings
    registry = request.app.state.connectors
    if body.admin_pool not in registry.pools.names():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"no pool {body.admin_pool!r}")
    try:
        done = await create_postgres_database(registry.pools.engine(body.admin_pool), database=body.database, owner=body.owner,
                                              password=body.password, readonly=body.readonly or None,
                                              readonly_password=body.readonly_password or None)
    except ProvisionError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — the server's own words (a missing CREATEDB right, an unreachable host)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(getattr(exc, "orig", exc)).splitlines()[0][:400]) from exc
    pool = _encrypt_secret_fields({"url": done["url"], "password": body.password, "dialect": "postgresql"}, _POOL_PASSWORD_FIELDS,
                                  settings.crypto.master_key, context=f"pool {body.database}")
    return {"steps": done["steps"], "pool": pool}


class CreatePoolDatabaseBody(BaseModel):
    admin_pool: str
    readonly: str | None = None
    readonly_password: str | None = None


def _server_of(url: Any) -> tuple[str, int]:
    """Where a PostgreSQL URL points: its host (lower case) and port (5432 when not said)."""
    return (str(url.host or "").lower(), int(url.port or 5432))


@router.post("/config/pools/{pool}/create-database", summary="Create the database of a pool")
async def create_pool_database(pool: str, body: CreatePoolDatabaseBody, request: Request, _: Developer) -> dict[str, Any]:
    """Create the database a saved pool names — its account and password as the pool holds them (an ``ENC:`` password
    decrypted with the master key), on the PostgreSQL server of *admin_pool*, which must be the pool's own server. What
    exists is kept (:func:`~liberty.connectors.provision.create_postgres_database` drops nothing): an existing database
    is said and left as it is. Returns ``{steps}``. The configuration is not changed."""
    from liberty.connectors.provision import ProvisionError, create_postgres_database

    pools = request.app.state.connectors.pools
    for name in (pool, body.admin_pool):
        if not pools.has(name):
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"no pool {name!r}")
    if pool == body.admin_pool:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"{pool} is the admin pool itself: its database exists")
    try:
        target, admin = pools.resolved_url(pool), pools.resolved_url(body.admin_pool)
    except Exception as exc:  # noqa: BLE001 — an empty or unreadable URL, said as it is
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    if target.get_backend_name() != "postgresql":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"pool {pool!r} is not PostgreSQL: its database is created by its own administrator")
    if _server_of(target) != _server_of(admin):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail=f"pool {pool!r} is on {target.host}:{target.port or 5432}, the admin pool {body.admin_pool!r} on {admin.host}:{admin.port or 5432}")
    if not target.database or not target.username:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"pool {pool!r}: its URL names no database or no account")
    try:
        done = await create_postgres_database(pools.engine(body.admin_pool), database=target.database, owner=target.username,
                                              password=target.password or "", readonly=body.readonly or None,
                                              readonly_password=body.readonly_password or None)
    except ProvisionError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — the server's own words (a missing CREATEDB right, an unreachable host)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(getattr(exc, "orig", exc)).splitlines()[0][:400]) from exc
    return {"steps": done["steps"]}


# Password-shaped fields on each config kind that must be encrypted before they land on disk
# (the UI fetches the ENC: value, edits whatever, sends back; the user typing a new plaintext
# password is the case that matters). ``encrypt`` is idempotent so re-encrypting an already
# ENC: value is a no-op — safe to apply on every save.
_POOL_PASSWORD_FIELDS = ("password", "signing_key")   # the key that signs a token per user is a secret too
_API_CONNECTOR_PASSWORD_FIELDS = ("auth_password", "auth_token")


def _encrypt_secret_fields(
    data: dict[str, Any], fields: tuple[str, ...], master_key: str, *, context: str,
) -> dict[str, Any]:
    """Wrap any non-empty, non-ENC: value at ``fields[*]`` with :func:`encrypt`.

    Raises HTTPException(422) if a plaintext is present but no master key is configured —
    silently storing plaintext would be the *exact* bug this helper exists to prevent.
    ``context`` flows into the error message so the operator knows which entry tripped it.
    """
    out = dict(data)
    for f in fields:
        v = out.get(f)
        if not isinstance(v, str) or not v or is_encrypted(v) or "${" in v:   # a ${VAR} reference: the env holds the secret
            continue
        try:
            out[f] = encrypt(v, master_key)
        except CryptoError as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"{context}: cannot encrypt {f!r} — {exc}",
            ) from exc
    return out


@router.put("/config/pools", summary="Update pools")
async def put_pools_config(body: PoolsBody, request: Request, _: Superuser) -> dict[str, object]:
    """Validate each pool against :class:`PoolConfig`, then rewrite *only* the ``[pools.*]`` tables
    of ``connectors.toml`` (everything else — comments, the ``[connectors.*]`` tables, formatting —
    is left byte-for-byte intact via ``tomlkit``). Does not reload — call ``POST /admin/reload``.

    Pool passwords are encrypted with the configured master key before write — a UI edit that
    typed a plaintext password lands on disk as ``ENC:…``. Already-ENC: values pass through
    unchanged (the operator probably didn't touch the field; ``encrypt`` is idempotent).

    With ``[connectors] pools_path`` set the pools are written to that file instead, connectors.toml
    untouched. A value the editor got back resolved from a ``${VAR}`` reference and didn't change is
    written as the reference again (else a save would pin the host it pointed at)."""
    path = save_pool_tables(request, body.pools, replace_all=True)
    return {"saved": True, "path": str(path)}


def save_pool_tables(request: Request, pools: dict[str, dict[str, Any]], *, replace_all: bool = False, remove: tuple[str, ...] = ()) -> Path:
    """Write pools where the Pools editor saves them (``[connectors] pools_path`` when set, else connectors.toml), each
    validated against :class:`PoolConfig`, its secrets (password, signing key) encrypted with the master key, a value
    still equal to the ``${VAR}`` it came from written as the reference again; the file snapshotted first, only its
    ``[pools.*]`` tables rewritten (tomlkit: comments kept). *replace_all*: the pools given are all the pools (the
    others removed — the Pools editor); else they are added / updated, and *remove* names pools to take out. Returns
    the file written. Does not reload."""
    settings = request.app.state.settings
    master_key = settings.crypto.master_key
    path = _pools_file(request)
    # the raw pools on disk: the target file's, else (first save to a pools_path) connectors.toml's
    raw_pools = {**read_raw_pools(settings.connectors.config_path), **read_raw_pools(path)}
    new_pools: dict[str, dict[str, Any]] = {}
    for name, raw in pools.items():
        on_disk = raw_pools.get(name) or {}
        try:
            # checked with its ``${VAR}`` references resolved: a pool handed back as the file holds it (an environment
            # saved by its address alone keeps the rest of its pool) may still carry them — "${X:-true}" is not a boolean
            validated = PoolConfig.model_validate(substitute_env(raw))
        except ValidationError as exc:
            raise config_invalid("pools", exc, raw, PoolConfig, prefix=("pools", name), prefix_where=f'Pool "{name}"', language=request_language(request)) from exc
        normalised = keep_env_refs(validated.model_dump(exclude_defaults=True), on_disk)
        # a value the file writes as a reference and that resolves to the model's default was left out with the
        # defaults: the reference is kept (else the next save would lose ``verify_ssl = "${X_VERIFY_SSL:-true}"``)
        full = validated.model_dump()
        for key, ref in on_disk.items():
            if key not in normalised and key in full and isinstance(ref, str) and keep_env_refs(full[key], ref) is ref and ref != full[key]:
                normalised[key] = ref
        new_pools[name] = _encrypt_secret_fields(normalised, _POOL_PASSWORD_FIELDS, master_key, context=f"pool {name!r}")

    text = path.read_text(encoding="utf-8") if path.exists() else ""
    doc = tomlkit.parse(text) if text.strip() else tomlkit.document()
    table = doc.get("pools")
    if table is None:
        table = tomlkit.table(is_super_table=True)
        doc["pools"] = table
    stale = [n for n in list(table.keys()) if n not in new_pools] if replace_all else [n for n in remove if n in table]
    for n in stale:
        del table[n]
    for name, vals in new_pools.items():
        if name in table:                       # update in place — preserve any comments on the table
            existing = table[name]
            for k in [k for k in list(existing.keys()) if k not in vals]:
                del existing[k]
            for k, v in vals.items():
                existing[k] = v
        else:
            table[name] = vals                  # tomlkit renders a fresh [pools.<name>] table

    path.parent.mkdir(parents=True, exist_ok=True)
    _snapshot_config(request, path)
    path.write_text(tomlkit.dumps(doc), encoding="utf-8")
    return path


@router.get("/config/integrity", summary="Config integrity check")
async def config_integrity(request: Request, _: Developer) -> dict[str, Any]:
    """Walk every cross-reference in the loaded config and report broken references (errors) +
    smells (unused connectors / orphan screens — warnings). Runs against the in-memory registries
    (``app.state``), so it reflects the last ``/admin/reload``. Feeds Liberty Next → Build → Integrity."""
    from liberty.web.integrity import check_integrity
    issues = check_integrity(request.app.state)
    return {
        "issues": [i.to_dict() for i in issues],
        "errors": sum(1 for i in issues if i.severity == "error"),
        "warnings": sum(1 for i in issues if i.severity == "warning"),
    }


#: An API connector's secrets (and each of its environments'): what a ``${VAR}`` may resolve to on the server.
_API_SECRET_FIELDS = ("auth_password", "auth_token", "auth_jwt_key", "acting_user_key")


def _secrets_as_written(connectors: dict[str, dict[str, Any]], raw: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """*connectors* (read back with their ``${VAR}`` references resolved) with each secret that is a reference on disk
    given as that reference — what a developer sees: the server's environment is not his to read. A save sends it back
    unchanged (:func:`liberty.config.keep_env_refs` keeps it, the developer guard knows it)."""
    def fix(entry: dict[str, Any], on_disk: Any) -> dict[str, Any]:
        if not isinstance(on_disk, dict):
            return entry
        out = dict(entry)
        for f in _API_SECRET_FIELDS:
            written = on_disk.get(f)
            if isinstance(written, str) and "${" in written and f in out:
                out[f] = written
        if isinstance(out.get("targets"), dict) and isinstance(on_disk.get("targets"), dict):
            out["targets"] = {k: fix(t, on_disk["targets"].get(k)) if isinstance(t, dict) else t for k, t in out["targets"].items()}
        return out
    return {name: fix(c, raw.get(name)) for name, c in connectors.items()}


@router.get("/config/connectors/parsed", summary="Get connectors")
async def get_connectors_parsed(request: Request, principal: Developer) -> dict[str, Any]:
    """The current ``[connectors.*]`` as ``{name: connector dict}`` (default-valued keys dropped).
    ``always_licensed`` lists connector names that the framework gates regardless of their
    on-disk ``licensed`` flag — the editor uses this to lock the corresponding checkbox. A developer gets an API
    connector's secrets as written (a ``${VAR}`` stays one, :func:`_secrets_as_written`)."""
    path = Path(request.app.state.settings.connectors.config_path)
    cfg = load_connectors_file(path)
    connectors = {name: c.model_dump(exclude_defaults=True) for name, c in cfg.connectors.items()}
    if not principal.is_superuser and path.exists():
        try:
            raw = tomllib.loads(path.read_text(encoding="utf-8")).get("connectors") or {}
        except tomllib.TOMLDecodeError:
            raw = {}
        connectors = _secrets_as_written(connectors, raw)
    return {
        "path": str(path),
        "connectors": connectors,
        "always_licensed": sorted(ALWAYS_LICENSED_CONNECTORS),
    }


class ConnectorsParsedBody(BaseModel):
    connectors: dict[str, dict[str, Any]]
    # never written here (the Pools page, a superuser's): refused from who is not a superuser, ignored otherwise
    pools: dict[str, Any] | None = None


def _developer_connectors(request: Request, principal: Any, connectors: dict[str, dict[str, Any]],
                          on_disk: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """What who is not a superuser may save of *connectors*: a connector on a pool holding Liberty's own tables left
    as it is (added, changed, moved there or away, removed: 403), and an API connector pointing elsewhere without the
    secrets he did not type (dropped — :mod:`liberty.secrets_guard`). Returns ``(connectors, dropped)``."""
    from liberty.protected import protected_pools, raw_connector_pools
    from liberty.secrets_guard import drop_redirected_connector_secrets, known_secrets
    from liberty.web.protected_guard import PROTECTED_DETAIL, as_loaded, secrets_on_disk

    protected = protected_pools(request.app.state)
    for name in sorted(set(connectors) | set(on_disk)):
        new, old = connectors.get(name), on_disk.get(name)
        if not ((raw_connector_pools(new) | raw_connector_pools(old)) & protected):
            continue
        if new is None or old is None or as_loaded(name, new) != as_loaded(name, old):
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"connector {name!r}: on a pool that {PROTECTED_DETAIL}")
    _conns, pools, _known = secrets_on_disk(request.app.state)
    known = known_secrets({"connectors": on_disk, "pools": pools})
    dropped: list[str] = []
    out: dict[str, dict[str, Any]] = {}
    for name, new in connectors.items():
        old = on_disk.get(name)
        out[name], gone = drop_redirected_connector_secrets(name, new, old if isinstance(old, dict) else None, known)
        dropped += gone
    return out, dropped


def _same_connector(held: Any, wanted: Any) -> bool:
    """Whether two connectors are the same configuration: compared as the runtime reads them, their default values left
    out — the editor gets them without their defaults (``method = "GET"``, ``params = []``…) and sends them so, while the
    file may spell them out; compared as written, every such connector looked changed and was rewritten (one endpoint
    saved, the whole file reformatted). A connector that does not validate is compared as written."""
    if held == wanted:
        return True
    from liberty.connectors.config import ConnectorsFile
    try:
        a, b = (ConnectorsFile.model_validate(substitute_env({"connectors": {"x": c}})).connectors["x"].model_dump(exclude_defaults=True)
                for c in (held, wanted))
    except (ValidationError, ValueError, TypeError, KeyError):
        return False
    return a == b


def _connectors_text(path: Path, existing_doc: dict[str, Any], new_doc: dict[str, Any]) -> str | None:
    """The new text of ``connectors.toml``: the file as it is, with only the connectors that differ from what it holds
    replaced, the new ones added and the dropped ones removed (tomlkit — layout and comments of everything else kept);
    ``None`` when nothing differs. A file without a ``[connectors]`` table yet is written whole (tomli_w)."""
    wanted: dict[str, Any] = new_doc.get("connectors") or {}
    held: dict[str, Any] = existing_doc.get("connectors") or {}
    if not path.exists() or not isinstance(existing_doc.get("connectors"), dict):
        import tomli_w
        return tomli_w.dumps(new_doc)
    changed = [n for n, c in wanted.items() if n not in held or not _same_connector(held[n], c)]
    dropped = [n for n in held if n not in wanted]
    if not changed and not dropped:
        return None
    import tomlkit
    doc = tomlkit.parse(path.read_text(encoding="utf-8"))
    table = doc["connectors"]
    for name in dropped:
        del table[name]
    for name in changed:
        table[name] = wanted[name]
    return tomlkit.dumps(doc)


@router.put("/config/connectors/parsed", summary="Update connectors")
async def put_connectors_parsed(body: ConnectorsParsedBody, request: Request, principal: Developer) -> dict[str, object]:
    """Validate each connector against the (discriminated) connector schema, then rewrite *only* the
    ``[connectors.*]`` tables of ``connectors.toml`` via ``tomlkit`` — the ``[pools.*]`` tables, the
    comments and the file's overall structure are preserved (a *changed* connector's own subtree is
    re-rendered though, so its inline `columns = [{…}]` arrays may become `[[…]]` tables — functionally
    identical; review in git). Only the connectors that changed are rewritten (`_connectors_text`); nothing
    changed, nothing written (``unchanged``). Re-validates the whole resulting file before writing. Does not reload.

    API connector secrets (``auth_password``, ``auth_token``) are encrypted before write — same
    contract as pools (idempotent on already-ENC: values; raises 422 if a plaintext secret was
    typed but no master key is configured, since silently storing plaintext is the worst outcome)."""
    master_key = request.app.state.settings.crypto.master_key
    # Migrate legacy-shape connector bodies in place before validation / write. A stale UI
    # client could still POST flat-``queries``-with-``type`` payloads; the loader's same
    # migration normalises them so the disk always lands in the new sectioned shape.
    from liberty.connectors.config import _migrate_legacy_shape
    migrated = _migrate_legacy_shape({"connectors": body.connectors})
    body.connectors = migrated.get("connectors") or {}
    path = Path(request.app.state.settings.connectors.config_path)
    existing_doc: dict[str, Any] = {}
    if path.exists():
        try:
            existing_doc = tomllib.loads(path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"existing connectors.toml is unparseable, refusing to overwrite: {exc}",
            ) from exc
    # the editor got the connectors back with their ${VAR} references resolved: an unchanged value
    # is written as the reference again (an install's ${JDE_AIS_URL} stays one) — before the secrets
    # are encrypted, so a ${VAR} password isn't turned into an ENC: copy of its value
    on_disk = existing_doc.get("connectors") or {}
    body.connectors = {n: keep_env_refs(c, on_disk.get(n) or {}) for n, c in body.connectors.items()}
    dropped: list[str] = []
    if not principal.is_superuser:
        # the pools are the Pools page's (a superuser's); a connector on Liberty's own pools is left as it is; an API
        # connector pointing elsewhere goes without the secrets that were not typed anew
        if body.pools is not None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="the pools are changed on the Pools page, a superuser's")
        body.connectors, dropped = _developer_connectors(request, principal, body.connectors, on_disk)
    for name, raw in body.connectors.items():
        # Enforce always-licensed names: the UI may have stripped or unset the flag, but the
        # framework gates these regardless of what's on disk — keep the file accurate by
        # forcing ``licensed = true`` here so reads through other paths (raw TOML, package
        # import, …) don't mislead.
        if name in ALWAYS_LICENSED_CONNECTORS:
            raw["licensed"] = True
        try:
            # validated as the runtime reads it: ${ENV} references resolved (a boolean such as
            # verify_ssl may be one), the raw value is what gets written
            ConnectorsFile.model_validate(substitute_env({"connectors": {name: raw}}))
        except ValidationError as exc:
            raise config_invalid("connectors", exc, {"connectors": {name: raw}}, ConnectorsFile, language=request_language(request)) from exc
        if raw.get("type") == "api":
            # Mutate in place so the tomlkit write below picks up the encrypted values.
            body.connectors[name] = _encrypt_secret_fields(
                raw, _API_CONNECTOR_PASSWORD_FIELDS, master_key, context=f"connector {name!r}",
            )
            # each environment's server (per-pool targets) carries its own credentials
            targets = body.connectors[name].get("targets")
            if isinstance(targets, dict):
                body.connectors[name]["targets"] = {
                    pool: _encrypt_secret_fields(t, _API_CONNECTOR_PASSWORD_FIELDS, master_key,
                                                 context=f"connector {name!r} target {pool!r}") if isinstance(t, dict) else t
                    for pool, t in targets.items()
                }

    # The new doc as the runtime will read it (the pools kept as they are, the validated connectors): what
    # `_connectors_text` compares with the file to rewrite only what changed.
    new_doc: dict[str, Any] = {}
    if "pools" in existing_doc:
        new_doc["pools"] = existing_doc["pools"]
    if body.connectors:
        new_doc["connectors"] = body.connectors

    # Only the connectors that changed are rewritten, through tomlkit on the file as it is: the others, the pools,
    # the comments and the layout stay byte for byte (a save used to rewrite the whole file with tomli_w — a
    # 6 000-line diff for one endpoint). tomlkit takes ~0.3 s on a 600 kB connectors.toml when only the changed
    # subtrees are re-rendered; a file with no [connectors] table yet is written whole, as before.
    new_text = _connectors_text(path, existing_doc, new_doc)
    if new_text is None:
        return {"saved": True, "path": str(path), "unchanged": True, **({"dropped_secrets": dropped} if dropped else {})}
    try:
        parse_connectors(tomllib.loads(new_text))   # belt-and-braces: the whole file must still parse
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"resulting config is invalid: {exc}") from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    _snapshot_config(request, path)
    path.write_text(new_text, encoding="utf-8")
    return {"saved": True, "path": str(path), **({"dropped_secrets": dropped} if dropped else {})}


@router.get("/config/dictionary/parsed", summary="Get dictionary")
async def get_dictionary_parsed(request: Request, _: Developer) -> dict[str, Any]:
    """The current ``dictionary.toml`` parsed and normalised — ``{path, dictionary: {default_language,
    entries, enums, lookups, connectors: {<name>: {entries, enums, lookups}}}}``. A missing file →
    an empty dictionary. Default-valued keys are dropped so the wire payload stays terse."""
    path = _dictionary_path(request.app.state.settings)
    cfg = load_dictionary(path)
    return {"path": str(path), "dictionary": cfg.model_dump(exclude_defaults=True)}


class DictionaryBody(BaseModel):
    dictionary: dict[str, Any]


@router.put("/config/dictionary/parsed", summary="Update dictionary")
async def put_dictionary_parsed(body: DictionaryBody, request: Request, _: Developer) -> dict[str, object]:
    """Validate the submitted dict against :class:`DictionaryFile`, then rewrite
    ``dictionary.toml`` from scratch via ``tomli-w``.

    **Why not tomlkit here.** ``tomlkit.parse`` is O(n²)-ish on big nested-table files and
    takes ~2 minutes on a 5 k-line / 153 kB ``dictionary.toml`` (525 entries × 3 connectors +
    sequences + enums + lookups + per-language translations). The builder POSTs the *full*
    dictionary on every Save and waits on the response — at 2 minutes per call the UI looks
    like an infinite loop, the browser tab gives up, and the operator can't recover.
    ``tomli-w`` rewrites the same file in ~6 ms.

    Cost: comments / formatting outside the migrated sections are not preserved. The
    dictionary is **generated** content (``liberty-migrate dictionary``) and round-trips
    through this builder — there's no operator hand-edit comments to protect. The other
    PUT endpoints (pools / connectors / menus / screens) keep ``tomlkit`` because those
    files *do* often carry operator comments and are smaller (parse stays sub-second).

    Re-parses the resulting text via :func:`parse_dictionary` before writing as a
    belt-and-braces guard. Does not reload — call ``POST /admin/reload`` afterwards.
    """
    try:
        validated = DictionaryFile.model_validate(body.dictionary)
    except ValidationError as exc:
        raise config_invalid("dictionary", exc, body.dictionary, DictionaryFile, language=request_language(request)) from exc
    normalized = validated.model_dump(exclude_defaults=True)

    import tomli_w
    new_text = tomli_w.dumps(normalized)
    try:
        parse_dictionary(tomllib.loads(new_text))   # belt-and-braces re-validation
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"resulting dictionary is invalid: {exc}") from exc

    path = _dictionary_path(request.app.state.settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    _snapshot_config(request, path)
    path.write_text(new_text, encoding="utf-8")
    return {"saved": True, "path": str(path)}


@router.get("/config/menus/parsed", summary="Get menus")
async def get_menus_parsed(request: Request, _: Developer) -> dict[str, Any]:
    """The current ``menus.toml`` parsed and normalised — ``{path, menus: {<app>: AppMenu dict}}``.
    A missing file → an empty menu set. Default-valued keys are dropped."""
    path = Path(request.app.state.settings.menus.config_path)
    cfg = load_menus(path)
    return {"path": str(path), "menus": {name: app.model_dump(exclude_defaults=True) for name, app in cfg.menus.items()}}


class MenusBody(BaseModel):
    menus: dict[str, dict[str, Any]]


@router.put("/config/menus/parsed", summary="Update menus")
async def put_menus_parsed(body: MenusBody, request: Request, _: Developer) -> dict[str, object]:
    """Validate each app against :class:`AppMenu` (which enforces the v1-style invariants —
    unique ids, parents exist, no cycles, folder-vs-leaf shape), then rewrite ``menus.toml``
    via ``tomli-w``. Same perf rationale as :func:`put_screens_parsed`: tomlkit round-trip is
    O(n²) on big nested files, painful at 1.5 k+ lines after a namespace clone. Re-parses the
    resulting text via :func:`parse_menus` before writing. Does not reload."""
    try:
        validated = MenusFile.model_validate({"menus": body.menus})
    except ValidationError as exc:
        raise config_invalid("menus", exc, {"menus": body.menus}, MenusFile, language=request_language(request)) from exc

    # Defaults dropped, as the other sections write them: an entry keeps what it says, never
    # ``applications = []`` / ``screens = []`` / ``params = {}`` / ``override = false`` / ``roles = []`` or an
    # empty ``[menus.<app>.l]`` it never set (every save added them to every entry: nothing shipped looked
    # untouched to the next upgrade). Folder-vs-leaf holds: a leaf's ``type`` is never its default (``None``).
    normalized = validated.model_dump(exclude_defaults=True)
    import tomli_w
    new_text = tomli_w.dumps(normalized)
    try:
        parse_menus(tomllib.loads(new_text))   # belt-and-braces re-validation
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"resulting menus are invalid: {exc}") from exc

    path = Path(request.app.state.settings.menus.config_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _snapshot_config(request, path)
    path.write_text(new_text, encoding="utf-8")
    return {"saved": True, "path": str(path)}


@router.get("/config/screens/parsed", summary="Get screens config")
async def get_screens_parsed(request: Request, _: Developer) -> dict[str, Any]:
    """The current ``screens.toml`` parsed and normalised — ``{path, screens: {<app>: {<screen_id>:
    Screen dict}}}``. A missing file → an empty screen set. Default-valued keys are dropped (terser
    JSON), **except** the ``type`` discriminator on each tab / action variant which is re-injected
    after the dump — Pydantic's ``exclude_defaults=True`` would otherwise strip it (the Literal
    discriminator's only-allowed value equals its default), leaving the frontend unable to tell
    nested_table tabs from plain form ones AND the PUT round-trip unable to validate
    (extra fields on FormTab → 422)."""
    path = Path(request.app.state.settings.screens.config_path)
    cfg = load_screens(path)
    return {
        "path": str(path),
        "screens": {
            app: {sid: _dump_screen(s) for sid, s in screens.items()}
            for app, screens in cfg.screens.items()
        },
    }






class ScreensBody(BaseModel):
    screens: dict[str, dict[str, dict[str, Any]]]


def _order_like(new: Any, old: Any) -> Any:
    """*new* with its keys in *old*'s order (new keys after), at every level — tables of a list paired
    by position when both lists have the same length — so a review diff shows only what changed."""
    if isinstance(new, dict) and isinstance(old, dict):
        keys = [k for k in old if k in new] + [k for k in new if k not in old]
        return {k: _order_like(new[k], old.get(k)) for k in keys}
    if isinstance(new, list) and isinstance(old, list) and len(new) == len(old):
        return [_order_like(n, o) for n, o in zip(new, old, strict=True)]
    return new


def _merge_screens(path: Path, validated: Any) -> dict[str, Any]:
    """The ``screens`` table to write. A submitted screen identical to what the file loads to (both
    seen as the Visual Designer sees them — :func:`_dump_screen`) keeps its table as it is on disk:
    the keys the model ignores (a screen-level ``l``), an explicit ``key_columns``, no defaults. A
    changed or new screen is written as the designer loads it (no defaults, the ``type``
    discriminators kept) plus the unknown keys its table had. Apps, screens and their order follow
    the submission — a screen left out is deleted."""
    raw: dict[str, Any] = {}
    if path.exists():
        try:
            raw = tomllib.loads(path.read_text(encoding="utf-8")).get("screens") or {}
        except tomllib.TOMLDecodeError:
            raw = {}
    try:
        # a copy: parse_screens injects each screen's ``id`` into the dicts it is given
        on_disk = parse_screens({"screens": copy.deepcopy(raw)}).screens if raw else {}
    except (ValidationError, ValueError):
        on_disk = {}                                 # an invalid file on disk: every screen is written anew
    known = set(Screen.model_fields)
    out: dict[str, Any] = {}
    for app, screens in validated.screens.items():
        out[app] = {}
        for sid, screen in screens.items():
            old = (on_disk.get(app) or {}).get(sid)
            old_raw = (raw.get(app) or {}).get(sid)
            if old is not None and isinstance(old_raw, dict) and _dump_screen(old) == _dump_screen(screen):
                out[app][sid] = old_raw
                continue
            d = _dump_screen(screen)
            if isinstance(old_raw, dict):
                if "id" not in old_raw:
                    d.pop("id", None)                # the key is the id (parse_screens injects it)
                d.update({k: v for k, v in old_raw.items() if k not in known})
                d = _order_like(d, old_raw)
            else:
                d.pop("id", None)
            out[app][sid] = d
    return out


@router.put("/config/screens/parsed", summary="Update screens config")
async def put_screens_parsed(body: ScreensBody, request: Request, _: Developer) -> dict[str, object]:
    """Validate the submitted dict against :class:`ScreensFile` (every screen's ``id`` injected from
    its dict key, dialog/tabs/fields/param-binds round-trip cleanly), then write ``screens.toml`` via
    ``tomli-w`` — the screens left unchanged as they are on disk, a changed one without its defaults
    (:func:`_merge_screens`).

    **Why not tomlkit here.** Same reason as
    :func:`put_dictionary_parsed`: ``tomlkit.parse`` + ``dumps`` is O(n²)-ish on big nested-table
    files (~minute-scale for a 16 k-line / 600 kB ``screens.toml`` once an operator clones a
    namespace — nomasx1 + nomasx1b each carry ~70 screens × dialog tabs × columns). The Screen
    Designer POSTs the *full* screens dict on every Save and waits on the response — at minutes
    per call the UI looks like an infinite loop, the browser tab gives up, and the operator can't
    recover. ``tomli-w`` rewrites the same file in milliseconds.

    Cost: comments / formatting between sections are not preserved. The screen file is
    **generated** content (Screen Designer + ``clone_app``); the few hand-written comments at
    the top of the file (a section divider above [screens.nomasx1.last_refresh] etc.) are nice
    but operators don't expect them to survive a UI save anyway — the round-trip through the
    visual builder has always normalised formatting.

    Re-parses the resulting text via :func:`parse_screens` before writing as a belt-and-braces
    guard. Does not reload — call ``POST /admin/reload`` afterwards."""
    try:
        # parse_screens injects each screen's `id` from its dict key — most operators won't repeat
        # it in TOML, and the wire payload follows the same convention. Then the model_validator
        # enforces that an explicit `id` (if present) matches its key.
        validated = parse_screens({"screens": body.screens})
    except ValueError as exc:                                # a ValidationError, or id != key, etc.
        raise config_invalid("screens", exc, {"screens": body.screens}, ScreensFile, language=request_language(request)) from exc

    # Only the screens the designer changed are rewritten (_merge_screens): the others keep their
    # table as on disk; a changed one is written without its defaults, the ``type`` discriminators
    # kept (the full dump used to write every default of every screen — +70 % of file, keys the
    # model ignores lost). tomli_w as before: milliseconds on the 600 kB file (tomlkit takes a minute).
    import tomli_w
    path = Path(request.app.state.settings.screens.config_path)
    new_text = tomli_w.dumps(_drop_none({"screens": _merge_screens(path, validated)}))
    try:
        parse_screens(tomllib.loads(new_text))   # belt-and-braces re-validation
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"resulting screens are invalid: {exc}") from exc

    path.parent.mkdir(parents=True, exist_ok=True)
    _snapshot_config(request, path)
    # Per-screen dependency bundles — captured from the PRE-save app.state (still live here), so a
    # later restore reverts the screen *with* the queries / lookups / DD entries it referenced.
    _capture_screen_bundles(request, body.screens)
    path.write_text(new_text, encoding="utf-8")
    return {"saved": True, "path": str(path)}
