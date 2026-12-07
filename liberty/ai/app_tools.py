"""The tools the applications ship — ``[ai.<app>.tools.<id>]`` of ``ai.toml``, each a function
of the application's plugins the model can call for the application's own subject (a JDE
object's access, a user's conflicts…), offered as ``<app>_<id>``.

Bounded the way the ``call_plugin`` action is: the callable must be one of the ``j_`` entry
points discovered under ``plugins/`` (a ``module:function`` string cannot import an arbitrary
module), the caller needs its permission (``plugin:<callable>`` unless the tool names another),
and the framework objects the function declares (``connectors``, ``settings``, ``ctx``) are
injected — the model never supplies them. Read-only by contract: nothing here can check that a
function writes nothing, so a tool is the application author's statement that it does not.

Unless the tool says ``writes`` (``[ai.<app>.tools.<id>] writes = true``): its function takes
``apply: bool`` — handed by the framework, never the model's — and does nothing with
``apply = false`` but check and say what it would do. In the Liberty chat the tool then
PROPOSES: the function's answer becomes a card (kind ``app_tool``: its ``summary``, its
``notes``, the rest kept as the preview) and the user applies it — ``POST /ai/app-tool`` calls
the function again, same arguments, with ``apply = true`` (:data:`applying`). Over MCP the
client asks its own user before a tool that is not read-only: the function is called with
``apply = true`` at once. A function whose check answers its own card (``{"proposal": …}``, a
``files`` card to download) is passed on as it is. A writing tool is offered only with
``[ai] write_tools`` on, and needs ``ai:write`` on top of its own permission.

The permission ``liberty:develop`` is the builders' gate — a developer or a superuser, as
:func:`liberty.auth.dependencies.require_developer` asks (``*`` does not give it).

Read at call time (:func:`app_tools_provider`): a reload of ``ai.toml`` or of the connectors is
seen without rebuilding the assistant. A tool whose application is not loaded (a licensed
connector without its key), not allowed to the assistant, or whose function cannot be imported
is left out, with a warning — one broken plugin never takes the assistant down.
"""

from __future__ import annotations

import logging
import os
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Callable

from liberty.ai.tools import Tool, ToolPermissionError, caller, current_channel, schema_of
from liberty.auth.principal import DEVELOP

_log = logging.getLogger(__name__)

WRITE_PERMISSION = "ai:write"
APPLY = "apply"                 # the parameter of a writing tool's function: false = check and say, true = do it

# Set by the route that applies a card (POST /ai/app-tool): the writing tool then does what it proposed.
applying: ContextVar[bool] = ContextVar("liberty_ai_app_tool_applying", default=False)

# What the framework passes to a plugin callable by name is never an argument of the model: each function's
# liberty.plugins.invoke.reserved_names, left out of its schema and of what the model gives.


def plugins_root() -> Path:
    """``${LIBERTY_APPS_DIR}/../plugins`` — the root the plugin callables are discovered under
    (same resolution as :mod:`liberty.web.plugins`)."""
    apps = os.environ.get("LIBERTY_APPS_DIR", "").strip()
    return Path(apps).parent / "plugins" if apps else Path("plugins")


def _plain(raw: Any) -> Any:
    """A callable's return value as a tool result: a job-style ``StepResult`` becomes a dict."""
    from liberty.jobs.steps.base import StepResult

    if isinstance(raw, StepResult):
        return {**({"rows_affected": raw.rows_affected} if raw.rows_affected is not None else {}), **dict(raw.extras or {})}
    return {"result": None} if raw is None else raw


def _write_tools_on(st: Any) -> bool:
    return bool(getattr(getattr(getattr(st, "settings", None), "ai", None), "write_tools", False))


def _proposed(name: str, app: str, arguments: dict[str, Any], out: Any) -> Any:
    """What a writing tool's check answered, as the card the user applies (kind ``app_tool``)."""
    from liberty.ai.proposal import Proposal, wrap

    if isinstance(out, dict) and isinstance(out.get("proposal"), dict):
        return out                      # the function proposes its own card (files to download…): as it is
    preview = out if isinstance(out, dict) else {"result": out}
    notes = [str(n) for n in preview.get("notes") or [] if str(n).strip()] if isinstance(preview.get("notes"), list) else []
    return wrap(
        Proposal(kind="app_tool", summary=str(preview.get("summary") or name)[:300], target_path=str(preview.get("target") or name)[:200],
                 app=app, payload={"tool": name, "arguments": arguments, "preview": preview}, notes=notes),
        message="Checked and proposed to the user, who applies or skips it on the card: nothing has been done yet. Stop here and wait.",
    )


def build_app_tools(ai_config: Any, *, state: Callable[[], Any], allowed: list[str] | None = None, root: Path | None = None) -> list[Tool]:
    """The tools of *ai_config* that can be offered now (see the module doc for what is left out)."""
    from liberty.jobs.discover import discover_callables
    from liberty.licensing import offered
    from liberty.plugins.invoke import (
        PluginInvocationError, build_kwargs, call_target, connector_arguments, reserved_names, resolve_callable,
    )

    declared = ai_config.tools() if ai_config is not None else []
    if not declared:
        return []
    st = state()
    connectors = getattr(st, "connectors", None)
    loaded = set(connectors.names()) if connectors is not None else set()
    allow = set(allowed or [])
    known = {c.callable for c in discover_callables(root or plugins_root())}
    tools: list[Tool] = []
    for app, tid, spec in declared:
        name = f"{app}_{tid}"
        if app not in loaded or not offered(connectors, app) or (allow and app not in allow):
            continue                    # the application is not here (license, allowed_connectors): silently
        if spec.writes and not _write_tools_on(st):
            continue                    # the operator has not turned the assistant's changes on ([ai] write_tools)
        if spec.callable not in known:
            _log.warning("ai.toml: tool %s — %s is not a plugin entry point (a `j_` function under plugins/); left out", name, spec.callable)
            continue
        try:
            target = resolve_callable(spec.callable)
            hidden = set(reserved_names(target)) | ({APPLY} if spec.writes else set())
            _doc, schema = schema_of(target, exclude=tuple(sorted(hidden)))
        except (PluginInvocationError, Exception) as exc:  # noqa: BLE001 — a broken plugin must not take the assistant down
            _log.warning("ai.toml: tool %s — %s cannot be loaded (%s); left out", name, spec.callable, exc)
            continue
        if spec.writes and APPLY not in _parameters_of(target):
            _log.warning("ai.toml: tool %s writes — %s must take `apply: bool` (false: check and say, true: do it); left out", name, spec.callable)
            continue

        def make(target: Callable[..., Any] = target, ref: str = spec.callable, writes: bool = spec.writes,
                 name: str = name, app: str = app) -> Callable[..., Any]:
            async def run(**arguments: Any) -> Any:
                from liberty.jobs.steps.base import RunContext
                from liberty.jobs.triggers import ManualTrigger

                live = state()
                who = caller()
                username = who.username if who is not None else "assistant"
                # what the framework injects is never the model's to give
                reserved = {n.casefold() for n in reserved_names(target)} | ({APPLY} if writes else set())
                args = {k: v for k, v in arguments.items() if str(k).casefold() not in reserved}
                # pointed at another connector than its own: one the user may use (as /api/plugins/run asks)
                if who is not None and not who.is_superuser:
                    for other in connector_arguments(target, args, getattr(live, "connectors", None) or ()):
                        if not who.may_use_connector(other):
                            raise ToolPermissionError(
                                f"permission denied: the signed-in user has no access to the connector {other} (a query or an endpoint of it). "
                                "Tell the user; do not try another tool to get the same data.")
                injections: list[tuple[str, Any]] = [
                    ("connectors", getattr(live, "connectors", None)), ("settings", getattr(live, "settings", None)), ("app_state", live)]
                act = False
                if writes:
                    if not _write_tools_on(live):
                        raise ToolPermissionError("permission denied: the assistant's changes are off on this server ([ai] write_tools). Tell the user.")
                    # the card applied, or an MCP client (which asked its own user): done; else checked and proposed
                    act = applying.get() or current_channel.get() == "mcp"
                    injections.append((APPLY, act))
                ctx = RunContext(run_id=f"ai:{username}", job_id="__ai__", trigger=ManualTrigger(triggered_by=username))
                kwargs = build_kwargs(target, args, injections=(*injections, ("ctx", ctx)))
                out = _plain(await call_target(target, kwargs))
                if writes and not act:
                    return _proposed(name, app, args, out)
                if writes:
                    _log.info("AI app tool: %s applied %s %s", username, name, sorted(args))
                return out

            run.__name__ = ref.rpartition(":")[2]
            return run

        required = spec.required_permission()
        tools.append(Tool(
            name=name, description=spec.description.strip(), input_schema=schema, func=make(), is_async=True,
            summary_keys=tuple(list(schema.get("properties", {}))[:2]),
            # liberty:develop is the builders' gate (is_developer: a deny wins, `*` does not give it)
            developer_only=required == DEVELOP, permission=None if required == DEVELOP else required,
            permissions=(WRITE_PERMISSION,) if spec.writes else (), read_only=not spec.writes,
        ))
    return tools


def _parameters_of(target: Callable[..., Any]) -> set[str]:
    import inspect

    try:
        return set(inspect.signature(target).parameters)
    except (TypeError, ValueError):  # pragma: no cover — builtins
        return set()


def writing_tool(registry: Any, name: str) -> Tool | None:
    """The application's tool *name* when it is one that changes something (``writes``) — what
    ``POST /ai/app-tool`` applies; None for any other tool."""
    provider = getattr(registry, "provider", None)
    found = next((t for t in (provider() if provider is not None else []) if t.name == name), None)
    return found if found is not None and not found.read_only and registry.get(name) is found else None


def app_tools_provider(state: Callable[[], Any], *, allowed: list[str] | None = None) -> Callable[[], list[Tool]]:
    """A provider for :class:`liberty.ai.tools.ToolRegistry`: the app tools of the live
    ``ai.toml``, rebuilt only when the configuration or the connector registry was replaced."""
    cache: dict[str, Any] = {"key": None, "tools": []}

    def provide() -> list[Tool]:
        st = state()
        cfg, connectors = getattr(st, "ai_config", None), getattr(st, "connectors", None)
        key = (id(cfg), id(connectors))
        if cache["key"] != key:
            try:
                cache["tools"] = build_app_tools(cfg, state=state, allowed=allowed)
            except Exception as exc:  # noqa: BLE001
                _log.warning("ai.toml: the applications' tools could not be built (%s)", exc)
                cache["tools"] = []
            cache["key"] = key
        return list(cache["tools"])

    return provide
