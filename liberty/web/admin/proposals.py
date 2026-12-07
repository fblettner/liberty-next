"""``/admin`` — apply an AI-assistant proposal (split from ``liberty/web/admin.py``)."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

import tomlkit
from fastapi import HTTPException, Request, status
from liberty.web.admin._base import Developer, _snapshot_config, router
from liberty.web.admin.builders import _dictionary_path
from liberty.web.admin.bundles import reload_connectors
from pydantic import BaseModel, ValidationError

from liberty.connectors.config import (
    SqlConnectorConfig,
    load_connectors_file,
)
from liberty.connectors.dictionary import (
    DictionaryFile,
    load_dictionary,
    parse_dictionary,
)
from liberty.menus.config import parse_menus
from liberty.screens import load_screens
from liberty.screens.config import parse_screens

# ── Apply an AI-assistant proposal ──────────────────────────────────────────────────────────
# The AI assistant's scaffold tools never write to disk — they return a Proposal envelope
# (see liberty.ai.proposal) which the chat UI surfaces as an Apply card. Clicking Apply POSTs
# the envelope here; this endpoint merges the payload into the right config file via the same
# validation + write paths the dedicated PUT endpoints use, then runs /admin/reload so the new
# config is live. Returns ``{applied: true}`` plus a short summary so the chat can confirm.
#
# Dispatching by ``kind`` keeps the chat UI from needing to know 4+ endpoint paths — one knob.


class ProposalApplyBody(BaseModel):
    """A Proposal envelope as emitted by ``liberty.ai.proposal.Proposal.to_dict()``."""

    kind: str  # dictionary_entries | connector_queries | screen | menu_item | api_build | screen_change | endpoint_change | endpoint_delete
    summary: str | None = None
    target_path: str | None = None
    payload: dict[str, Any]
    app: str | None = None
    connector: str | None = None
    notes: list[str] | None = None


def _edit_as_written(request: Request, path: Path, change: Any, validate: Any, what: str) -> None:
    """Change the file at *path* AS IT IS WRITTEN (tomllib + tomli_w), checked with *validate* (the file's own parse)
    before writing. Never by dumping the loaded model back: every other entry would be rewritten with its defaults
    spelled out, and at the next upgrade nothing shipped would look untouched (config_merge compares the files as
    written), so nothing would be refreshed."""
    import copy

    import tomli_w

    raw = tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    change(raw)
    try:
        validate(copy.deepcopy(raw))
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"merged {what} invalid: {exc}") from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    _snapshot_config(request, path)
    path.write_text(tomli_w.dumps(raw), encoding="utf-8")


def _apply_dictionary_entries(request: Request, payload: dict[str, Any]) -> str:
    """Merge dictionary entries into the shared scope or a connector overlay."""
    scope = payload.get("scope")
    entries = payload.get("entries") or {}
    if not scope or not isinstance(entries, dict) or not entries:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail="proposal payload must carry {scope, entries}")
    # Normalise common synonyms — the assistant occasionally uses ``type`` instead of the
    # DictionaryEntry's actual ``format`` field. Quietly rename so a sloppy proposal still
    # validates. Same kind of forgiveness the parsed-config PUTs already offer (extra=ignore
    # on ScreenField, etc.) but here Pydantic's extra='forbid' would reject the key outright.
    normalised: dict[str, dict[str, Any]] = {}
    for eid, rec in entries.items():
        if not isinstance(rec, dict):
            continue
        rec = dict(rec)
        if "type" in rec and "format" not in rec:
            rec["format"] = rec.pop("type")
        normalised[eid] = rec
    entries = normalised
    path = _dictionary_path(request.app.state.settings)
    cfg = load_dictionary(path)
    doc = cfg.model_dump(exclude_defaults=True)
    if scope == "shared":
        merged = {**(doc.get("entries") or {}), **entries}
        doc["entries"] = merged
    else:
        connectors = doc.get("connectors") or {}
        section = connectors.get(scope) or {}
        section_entries = {**(section.get("entries") or {}), **entries}
        section["entries"] = section_entries
        connectors[scope] = section
        doc["connectors"] = connectors
    # Re-validate + write — same pattern as put_dictionary_parsed
    try:
        validated = DictionaryFile.model_validate(doc)
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail=f"merged dictionary invalid: {exc}") from exc
    import tomli_w
    new_text = tomli_w.dumps(validated.model_dump(exclude_defaults=True))
    parse_dictionary(tomllib.loads(new_text))
    path.parent.mkdir(parents=True, exist_ok=True)
    _snapshot_config(request, path)
    path.write_text(new_text, encoding="utf-8")
    return f"merged {len(entries)} entries into {scope!r} scope"


def _apply_connector_queries(request: Request, payload: dict[str, Any]) -> str:
    """Append (or replace by name) queries on a SQL connector. Uses tomlkit so other
    connectors / comments in connectors.toml round-trip untouched."""
    connector = payload.get("connector")
    queries = payload.get("queries") or []
    if not connector or not isinstance(queries, list) or not queries:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail="proposal payload must carry {connector, queries}")
    path = Path(request.app.state.settings.connectors.config_path)
    cfg = load_connectors_file(path)
    conn = cfg.connectors.get(connector)
    if conn is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"connector {connector!r} not found")
    if conn.type != "sql":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail=f"connector {connector!r} is not a SQL connector")
    existing = conn.model_dump(exclude_defaults=True)
    # Bucket the incoming proposals into the four sections with the SAME classifier the loader
    # uses (``type`` field wins, else CRUD-suffix guess → table). It drops the stray ``type``
    # field, so an earlier scaffold revision's bad per-slot kind (select / insert / …) falls
    # through to the name-pattern fallback cleanly. Then merge per section:
    #   * queries / sequences / lookups — replace-by-name, append new.
    #   * tables — merge by table name: incoming slots + non-null label/description win, new
    #     tables are appended. (A clone of a CRUD screen re-forms its ``<base>_<suffix>_<crud>``
    #     slots back into one table here.)
    from liberty.connectors.config import _split_legacy_queries
    incoming = _split_legacy_queries(connector, [dict(q) for q in queries if q.get("name")])
    for section in ("queries", "sequences", "lookups"):
        by_name = {q.get("name"): q for q in (existing.get(section) or [])}
        for q in incoming.get(section) or []:
            by_name[q.get("name")] = q
        merged = list(by_name.values())
        if merged:
            existing[section] = merged
    tbl_by_name: dict[Any, dict[str, Any]] = {t.get("name"): t for t in (existing.get("tables") or [])}
    for t in incoming.get("tables") or []:
        cur = tbl_by_name.get(t.get("name"))
        if cur is None:
            tbl_by_name[t.get("name")] = t
            continue
        for meta_key in ("label", "description"):
            if t.get(meta_key) is not None:
                cur[meta_key] = t[meta_key]
        for crud in ("get", "put", "post", "delete"):
            if crud in t:
                cur[crud] = t[crud]
    if tbl_by_name:
        existing["tables"] = list(tbl_by_name.values())
    try:
        SqlConnectorConfig.model_validate(existing)
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail=f"merged connector invalid: {exc}") from exc

    text = path.read_text(encoding="utf-8") if path.exists() else ""
    doc = tomlkit.parse(text) if text.strip() else tomlkit.document()
    connectors_tbl = doc.get("connectors")
    if connectors_tbl is None:
        connectors_tbl = tomlkit.table(is_super_table=True)
        doc["connectors"] = connectors_tbl
    # Replace the connector's subtree wholesale — preserves [pools.*] + other connectors + comments
    # outside this connector. The connector's own subtree gets re-rendered (any inline columns become
    # nested tables — same trade-off as put_connectors_parsed).
    connectors_tbl[connector] = existing
    path.parent.mkdir(parents=True, exist_ok=True)
    _snapshot_config(request, path)
    path.write_text(tomlkit.dumps(doc), encoding="utf-8")
    return f"added/updated {len(queries)} queries on connector {connector!r}"


def _apply_screen(request: Request, payload: dict[str, Any]) -> str:
    """Add or replace a screen under [screens.<app>.<screen_id>]."""
    app = payload.get("app")
    screen_id = payload.get("screen_id")
    screen = payload.get("screen") or {}
    if not app or not screen_id or not isinstance(screen, dict):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail="proposal payload must carry {app, screen_id, screen}")

    def add(raw: dict[str, Any]) -> None:
        raw.setdefault("screens", {}).setdefault(app, {})[screen_id] = screen

    _edit_as_written(request, Path(request.app.state.settings.screens.config_path), add, parse_screens, "screens")
    return f"saved screen {app}.{screen_id}"


def _apply_menu_item(request: Request, payload: dict[str, Any]) -> str:
    """Append a menu item to [menus.<app>]. If an item with the same id already exists, replace it."""
    app = payload.get("app")
    item = payload.get("item") or {}
    if not app or not isinstance(item, dict) or not item.get("id"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail="proposal payload must carry {app, item: {id, ...}}")

    def add(raw: dict[str, Any]) -> None:
        app_doc = raw.setdefault("menus", {}).setdefault(app, {})
        items = [it for it in app_doc.get("items") or [] if not (isinstance(it, dict) and it.get("id") == item["id"])]
        app_doc["items"] = [*items, item]

    _edit_as_written(request, Path(request.app.state.settings.menus.config_path), add, parse_menus, "menus")
    return f"saved menu item {item['id']} under {app}"


async def _apply_change(request: Request, kind: str, payload: dict[str, Any], principal: Any) -> str:
    """A part of an existing screen (``screen_change``) or API endpoint (``endpoint_change``) changed, the
    rest kept (:mod:`liberty.config_changes`). A screen through the Screen Designer's own PUT route (validated,
    snapshotted, only that screen rewritten); an endpoint REPLACED by its changed self in connectors.toml as it is
    written (:func:`~liberty.web.admin.delete.edit_endpoint_as_written`: tomlkit, only that endpoint touched,
    validated, snapshotted). Returns what changed, in words."""
    from liberty.config_changes import ChangeError, change_endpoint, change_screen, describe_endpoint_change
    from liberty.web.admin._base import _dump_screen
    from liberty.web.admin.builders import ScreensBody, put_screens_parsed
    from liberty.web.admin.delete import edit_endpoint_as_written
    from liberty.web.protected_guard import refuse_protected_connector

    settings = request.app.state.settings
    try:
        if kind == "screen_change":
            app, sid = str(payload.get("app") or ""), str(payload.get("screen_id") or "")
            sfile = load_screens(Path(settings.screens.config_path))
            screens = {a: {i: _dump_screen(s) for i, s in scr.items()} for a, scr in sfile.screens.items()}
            if sid not in screens.get(app, {}):
                raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"no screen {app}.{sid}")
            screens[app][sid] = change_screen(screens[app][sid], set=payload.get("set") or {},
                                              columns=payload.get("columns") or {}, remove_columns=payload.get("remove_columns") or [])
            await put_screens_parsed(ScreensBody(screens=screens), request, principal)
            return f"changed the screen {app}.{sid}"
        connector, name = str(payload.get("connector") or ""), str(payload.get("endpoint") or "")
        refuse_protected_connector(request.app.state, connector, f"an endpoint of {connector!r}")

        def change(endpoint: dict[str, Any]) -> dict[str, Any]:
            return change_endpoint(endpoint, rename=dict(payload.get("rename_variables") or {}), set=payload.get("set") or {},
                                   params=payload.get("params") or {}, remove_params=list(payload.get("remove_params") or []))

        before, after = edit_endpoint_as_written(request, connector, name, change)
        said = describe_endpoint_change(before, after or {})
        return f"changed {connector}.{name}: " + "; ".join(said) if said else f"{connector}.{name} already reads so"
    except ChangeError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc


async def _apply_endpoint_delete(request: Request, payload: dict[str, Any], principal: Any) -> str:
    """An API endpoint removed — the assistant's ``delete_endpoint`` card. Checked again here: the endpoint is
    refused while anything uses it (:func:`liberty.web.usages.endpoint_users`), and the assistant's writing
    permission (``ai:write``) is needed beside the developer's. Removed from connectors.toml as it is written
    (:func:`~liberty.web.admin.delete._delete_endpoint`), snapshotted first."""
    from liberty.web.usages import endpoint_users
    from liberty.web.admin.delete import _delete_endpoint
    from liberty.web.protected_guard import refuse_protected_connector

    if not principal.has_permission("ai:write"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="deleting an endpoint from the assistant needs ai:write")
    connector, name = str(payload.get("connector") or ""), str(payload.get("endpoint") or "")
    refuse_protected_connector(request.app.state, connector, f"an endpoint of {connector!r}")
    users = endpoint_users(request.app.state, connector, name)
    if users:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            detail=f"{connector}.{name} is used by: {'; '.join(users)} — nothing deleted")
    _delete_endpoint(request, connector, name)
    return f"deleted the endpoint {connector}.{name}"


# ── did an apply change anything? ──────────────────────────────────────────────────────────────────
# A card applied must never say "applied" when the configuration reads as it did: the files an apply may write are
# read before it, and compared after it as they LOAD (a file rewritten with only its formatting changed is unchanged).


def _config_files(settings: Any) -> dict[str, tuple[Path, Any]]:
    from liberty.connectors.config import parse_connectors

    return {"connectors.toml": (Path(settings.connectors.config_path), parse_connectors),
            "dictionary.toml": (_dictionary_path(settings), parse_dictionary),
            "screens.toml": (Path(settings.screens.config_path), parse_screens),
            "menus.toml": (Path(settings.menus.config_path), parse_menus)}


def _read_config(settings: Any) -> dict[str, str]:
    return {label: (p.read_text(encoding="utf-8") if p.is_file() else "") for label, (p, _parse) in _config_files(settings).items()}


def _changed_files(settings: Any, before: dict[str, str]) -> list[str]:
    """The configuration files whose content is no longer what *before* (``_read_config``) read."""
    out: list[str] = []
    after = _read_config(settings)
    for label, (_path, parse) in _config_files(settings).items():
        if after[label] == before[label]:
            continue
        try:
            same = (parse(tomllib.loads(before[label])).model_dump() == parse(tomllib.loads(after[label])).model_dump())
        except Exception:  # noqa: BLE001 — a side that does not read: it changed
            same = False
        if not same:
            out.append(label)
    return out


def _scaffold_said(made: dict[str, Any], connector: str) -> str:
    """What an ``api_build`` card did, from what the scaffold route answers."""
    parts: list[str] = []
    if made.get("screen"):
        parts.append(f"created the screen {made['screen']}")
    added = [n for n in made.get("endpoints") or [] if n not in (made.get("replaced_endpoints") or [])]
    if added:
        parts.append(f"added {', '.join(added)} to {connector}")
    if made.get("replaced_endpoints"):
        parts.append(f"replaced {', '.join(made['replaced_endpoints'])} on {connector}")
    if made.get("kept_endpoints"):
        parts.append(f"{', '.join(made['kept_endpoints'])} already on {connector}: KEPT as it is, not changed "
                     "(to change it: create_from_server with replace_existing=true, or change_endpoint)")
    if made.get("menu_item"):
        parts.append(f"added the menu entry {made['menu_item']}")
    return "; ".join(parts) or "nothing to write"


_APPLY_DISPATCH: dict[str, Any] = {
    "dictionary_entries": _apply_dictionary_entries,
    "connector_queries": _apply_connector_queries,
    "screen": _apply_screen,
    "menu_item": _apply_menu_item,
}


@router.post("/config/apply-proposal", summary="Apply AI proposal")
async def apply_proposal(body: ProposalApplyBody, request: Request, _: Developer) -> dict[str, object]:
    """Apply a proposal emitted by the AI assistant's scaffold tools. Dispatches to the
    matching merge/write path based on ``kind``, then runs /admin/reload so the new config is
    live. Returns ``{applied, changed, kind, summary}``: ``summary`` says what was done — or, with
    ``applied`` / ``changed`` false, that NOTHING changed and why (the configuration read the same before
    and after: an endpoint kept as it was, a change already made…).

    All write paths are the same Pydantic-validated + tomli_w / tomlkit serialisers the
    dedicated PUT endpoints use — no fast paths, no skipped validation. A bad proposal lands
    as a 422 with the validation error, same as a hand-edited PUT."""
    settings = request.app.state.settings
    before = _read_config(settings)
    if body.kind == "api_build":
        # endpoints (and a screen, its menu entry) built from an API connector's server: the editor's own
        # one-pass route — validated, nothing written unless everything holds; it reloads
        from liberty.web.admin.assistant import ScaffoldBody, assistant_scaffold
        try:
            scaffold = ScaffoldBody.model_validate(body.payload)
        except ValidationError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"proposal payload: {exc}") from exc
        out = await assistant_scaffold(scaffold, request, _)
        summary = _scaffold_said(out.get("created") or {}, scaffold.connector)
    elif body.kind in ("screen_change", "endpoint_change", "endpoint_delete"):
        summary = (await _apply_endpoint_delete(request, body.payload, _) if body.kind == "endpoint_delete"
                   else await _apply_change(request, body.kind, body.payload, _))
    else:
        fn = _APPLY_DISPATCH.get(body.kind)
        if fn is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"unknown proposal kind: {body.kind!r}")
        summary = fn(request, body.payload)
    changed = _changed_files(settings, before)
    if not changed:
        return {"applied": False, "changed": False, "kind": body.kind,
                "summary": f"Nothing changed — the configuration reads as it did: {summary}"}
    if body.kind != "api_build":
        # Reload the live registries so the new config is in effect for the next chat turn (the
        # "applied; continue" follow-up the assistant gets needs to see the writes it just made).
        await reload_connectors(request, _)  # type: ignore[arg-type]
    return {"applied": True, "changed": True, "kind": body.kind, "files": changed, "summary": summary}
