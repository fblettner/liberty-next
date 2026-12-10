"""``/admin`` — API connector test (split from ``liberty/web/admin.py``)."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException, Request
from liberty.web.admin._base import Developer, router
from pydantic import BaseModel, ValidationError

from liberty.config import (
    substitute_env,
)

_log = logging.getLogger(__name__)

# ── API connector test ──────────────────────────────────────────────────────────────────────


class ApiTestBody(BaseModel):
    """Submitted by the ConnectorsBuilder's Test button — the operator's *in-progress* API
    connector definition (may not be saved yet). The endpoint builds a temporary
    :class:`APIConnector` from it and runs the smallest meaningful test:

    * ``oauth2`` — POST the token endpoint, return the resolved token (or the error).
    * ``basic`` / ``bearer`` / ``api_key`` — no separate verifier; if the operator gave
      ``test_endpoint``, run that. Otherwise just confirm the auth headers build cleanly.
    * ``none`` — nothing to test; succeed immediately.

    The connector is built in-memory, used once, then disposed; nothing touches disk.
    """

    config: dict[str, Any]                                       # one ApiConnectorConfig dict
    test_endpoint: str | None = None                             # optional: name of an endpoint to fire as a smoke call
    params: dict[str, Any] | None = None                         # placeholder values forwarded to the smoke call
    # the connector's saved name, when it has one: a date format left blank is then detected as it runs
    # (``date_format_from`` asks the server through the saved connectors)
    name: str | None = None


@router.post("/config/api/test", summary="Test API connector")
async def test_api_connector(body: ApiTestBody, request: Request, _: Developer) -> dict[str, Any]:
    """Smoke-test the operator's API connector definition without saving. Two modes:

    * **OAuth2 token fetch** — the most useful test, since it confirms the token endpoint +
      auth_username/password + auth_token_body all work in concert. Returns the resolved
      token (truncated for display) or the error from the token endpoint.
    * **Endpoint smoke call** — if ``test_endpoint`` is provided AND it exists on the
      connector, fire it with no params and return the result. Useful for basic / bearer /
      api_key auth where the token fetch isn't a separate step.
    """
    from liberty.connectors.api import APIConnector
    from liberty.connectors.config import ApiConnectorConfig
    from liberty.web.deps import request_language
    from liberty.web.save_errors import config_invalid

    try:
        cfg = ApiConnectorConfig.model_validate(substitute_env(body.config))
    except ValidationError as exc:
        raise config_invalid("connectors", exc, body.config, ApiConnectorConfig, language=request_language(request)) from exc

    settings = request.app.state.settings
    # a connector that names a server pool is tested as it runs: with the pool's address, account and secrets
    from liberty.connectors.server import with_servers

    live = getattr(request.app.state, "connectors", None)
    cfg, problem = with_servers(cfg, getattr(getattr(live, "pools", None), "_configs", {}) or {})  # noqa: SLF001 — the framework's own registry
    if problem:
        return {"kind": "server", "success": False, "error": problem}
    saved = bool(body.name and live is not None and body.name in live)
    conn = APIConnector(
        body.name if saved and body.name else "__test__", cfg,
        master_key=settings.crypto.master_key,
    )
    if saved:
        conn.registry = live                                  # what ``date_format_from`` asks the server with
    try:
        if cfg.auth_type == "oauth2":
            # the sign-in first: its refusal said as the server gave it; with an endpoint picked, the call follows
            # with that token (the connector keeps it)
            token = await conn._get_token({"username": conn.auth_username, "password": conn.auth_password}, force=True)
            if token is None:
                return {
                    "kind": "oauth2_token",
                    "success": False,
                    "error": (conn.token_problem or "the token endpoint did not return a token")
                    + " (check auth_token_endpoint / auth_token_body / auth_token_field).",
                }
            if not body.test_endpoint:
                # Truncate for display — the full token isn't useful in the UI and may be sensitive.
                return {
                    "kind": "oauth2_token",
                    "success": True,
                    "token_preview": (token[:12] + "…") if len(token) > 16 else token,
                    "ttl_seconds": cfg.auth_token_ttl,
                }
        # If the operator named a test endpoint, fire it — forwarding any ``params`` they supplied at the Test tab.
        if body.test_endpoint:
            try:
                result = await conn.call(body.test_endpoint, body.params or {})
            except Exception as exc:                              # noqa: BLE001 — surface any error
                return {"kind": "smoke_call", "success": False, "error": f"call failed: {exc}"}
            return {
                "kind": "smoke_call",
                "success": result.success,
                "status_code": result.status_code,
                "url": result.url,
                "duration_ms": result.duration_ms,
                "error": result.error,
                "warnings": result.warnings,
                # how the dates were written (the connector's format, or the one detected): said beside the answer
                "date_format": conn.date_pattern(),
                "date_format_problem": conn.date_format_problem,
                "extracted": result.extracted,
                "mapped": result.mapped,
                "body": result.body[:4000] if isinstance(result.body, str) else result.body,
            }
        # Nothing to fire — auth headers build cleanly + the config validated; report so.
        return {
            "kind": "config_only",
            "success": True,
            "message": f"config is valid; pick an endpoint to fire a smoke call (auth_type={cfg.auth_type}).",
        }
    finally:
        await conn.aclose()


# ── How the server reads a date ─────────────────────────────────────────────────────────────


class DateFormatBody(BaseModel):
    """The API connector editor asks, beside a blank "Date format", what the connector's ``date_format_from`` detects."""

    connector: str                                               # a saved API connector
    refresh: bool = False                                        # ask the server again (else the format kept)


@router.post("/config/api/date-format", summary="Detect an API connector's date format")
async def detect_api_date_format(body: DateFormatBody, request: Request, _: Developer) -> dict[str, Any]:
    """How the **saved** connector *connector* writes a date for the environment picked (``X-Liberty-Pool``):

    * ``configured`` — its ``date_format`` (it always wins);
    * ``detected`` — the format its ``date_format_from`` function answers (asked now when not yet kept, or with
      ``refresh``), ``problem`` when it failed;
    * ``from`` — that function, ``None`` when there is none (a blank format then sends the dates as given)."""
    from liberty.connectors.base import ConnectorError

    live = getattr(request.app.state, "connectors", None)
    try:
        conn = live.api(body.connector) if live is not None else None
    except ConnectorError as exc:
        raise HTTPException(404, detail=f"{body.connector}: not a saved API connector — save it first ({exc})") from exc
    if conn is None:
        raise HTTPException(404, detail=f"{body.connector}: not a saved API connector — save it first")
    detected = await conn.detect_date_format(force=body.refresh) if conn.config.date_format_from else None
    return {
        "connector": body.connector,
        "pool": conn.config.pool,
        "configured": conn.config.date_format,
        "from": conn.config.date_format_from,
        "detected": detected,
        "problem": conn.date_format_problem if conn.config.date_format_from and detected is None else None,
    }


# ── Create an endpoint from what the server describes ───────────────────────────────────────


class EndpointGenerateBody(BaseModel):
    """One step of the endpoint editor's "Create from…" — see
    :class:`liberty.connectors.config.EndpointGenerator`."""

    connector: str                                               # a saved API connector
    generator: str                                               # one of its generators' ids
    step: str                                                    # search | options | build
    query: str | None = None                                     # search: the text typed
    candidate: str | None = None                                 # options / build: the candidate's id
    options: dict[str, Any] | None = None                        # build: the answers to the options


@router.post("/config/api/generate", summary="Create an endpoint from discovery")
async def generate_api_endpoint(body: EndpointGenerateBody, request: Request, _: Developer) -> dict[str, Any]:
    """Run one step of a connector's endpoint generator (a plugin function declared in the
    connector's ``generators``) against the **saved** connector — it calls the server, so it
    needs the stored credentials. Nothing is written: ``build`` answers with an endpoint
    definition the editor adds, unsaved, for the operator to review.

    * ``search`` → ``{"candidates": [{"id", "label", "description"}]}``
    * ``options`` → ``{"options": [{"name", "label", "kind": "text" | "choice" | "multi",
      "choices": [{"value", "label"}], "default", "help"}]}`` (may be empty)
    * ``build`` → ``{"endpoint": {…}}``, validated against the endpoint model — or, from a
      generator that builds a whole screen, ``{"endpoints": [{…}], "screen": {…}}``: the screen's
      read and save endpoints and the screen itself, which the editor creates in one pass
      (``POST /admin/assistant/scaffold``)
    """
    from liberty.connectors.generators import GeneratorError, run_generator

    try:
        return await run_generator(request.app.state.connectors, request.app.state.settings, connector=body.connector,
                                   generator=body.generator, step=body.step, query=body.query, candidate=body.candidate,
                                   options=body.options)
    except GeneratorError as exc:
        raise HTTPException(exc.status, detail=str(exc)) from exc


# ── Write an endpoint as files another tool imports ─────────────────────────────────────────


class EndpointExportBody(BaseModel):
    """One step of an endpoint's "Export…" — see :class:`liberty.connectors.config.EndpointExport`."""

    connector: str                                               # a saved API connector
    export: str                                                  # one of its exports' ids
    step: str                                                    # options | build | check | deliver
    endpoint: str | None = None                                  # a saved endpoint, by name…
    definition: dict[str, Any] | None = None                     # …or the endpoint as edited (saved or not)
    options: dict[str, Any] | None = None                        # build: the answers to the options


@router.post("/config/api/export", summary="Export an endpoint as files")
async def export_api_endpoint(body: EndpointExportBody, request: Request, who: Developer) -> dict[str, Any]:
    """Run one step of a connector's export (a plugin function declared in the connector's ``exports``)
    for one endpoint — the one being edited (``definition``) or a saved one (``endpoint``). It may read
    the connector's server (the **saved** connector's credentials). Nothing is written by Liberty: ``build``
    answers with the files, which the editor hands to the operator.

    * ``options`` → ``{"options": [{"name", "label", "kind", "choices", "default", "help"}], "note"}``
    * ``build`` → ``{"files": [{"path", "content", "encoding": "text" | "base64"}], "note", "deliver"}``
    * ``check`` / ``deliver`` — EXPERIMENTAL, only when the export says ``deliver = true``: the files handed
      to the other tool by the application's function (``check``: how it reads them, nothing created;
      ``deliver``: imported, with the connector's account) → ``{"rows", "ready", "done", "note"}``
    """
    from liberty.connectors.generators import GeneratorError, run_export

    if body.definition is None and not body.endpoint:
        raise HTTPException(422, detail="give the endpoint (its name) or its definition")
    if body.step == "deliver":
        _log.info("export %s/%s of %s delivered to the other tool by %s", body.connector, body.export,
                  body.endpoint or (body.definition or {}).get("name"), who.username)
    try:
        return await run_export(request.app.state.connectors, request.app.state.settings, connector=body.connector,
                                export=body.export, step=body.step, endpoint=body.endpoint, definition=body.definition,
                                options=body.options)
    except GeneratorError as exc:
        raise HTTPException(exc.status, detail=str(exc)) from exc
