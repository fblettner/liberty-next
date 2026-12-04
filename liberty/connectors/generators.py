"""An API connector's endpoint generators run — "Create from…" (:class:`liberty.connectors.config.EndpointGenerator`).

A generator is a plugin function the application declares on its connector; it asks the connector's
server what exists (a JDE application, a form, a report version…) and writes the endpoint — or the
endpoints and a screen on them — in three steps: ``search`` → the candidates, ``options`` → what to ask
about the one picked, ``build`` → what to create. Nothing is written here: the editor adds what is
built for the operator to review (``POST /admin/config/api/generate``), the assistant proposes it as
an Apply card (``liberty.ai.scaffold_tools``) — both then save through ``POST /admin/assistant/scaffold``.

An EXPORT (:class:`liberty.connectors.config.EndpointExport`) goes the other way: a plugin function writes
one endpoint as files another tool imports (a JD Edwards endpoint as an Orchestrator Studio orchestration),
in two steps — ``options`` → what to ask about the endpoint, ``build`` → the files. Liberty writes nothing:
the editor hands the files to the operator (``POST /admin/config/api/export``), the assistant as a card
that downloads them. When the export says ``deliver = true`` (experimental, the customer's choice) the
function may also hand the files to the other tool itself: ``check`` → how the tool reads each one, nothing
created; ``deliver`` → imported.
"""

from __future__ import annotations

import base64
import binascii
import re
from typing import Any

from pydantic import ValidationError

STEPS = ("search", "options", "build")
EXPORT_STEPS = ("options", "build", "check", "deliver")
DELIVER_STEPS = ("check", "deliver")             # only when the export says deliver = true
_ROW_STATES = ("new", "exists", "refused", "done", "failed")
EXPORT_MAX_BYTES = 5 * 1024 * 1024          # every file of one export together
_FILE_PART = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._()-]*$")


class GeneratorError(Exception):
    """A step that cannot run or whose answer is refused: *status* is the HTTP status the route answers."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def generators_of(connectors: Any) -> list[dict[str, Any]]:
    """Every API connector that has generators, with them: ``[{connector, generators: [{id, label, description}]}]``."""
    out: list[dict[str, Any]] = []
    for desc in connectors.describe():
        if desc.get("type") != "api":
            continue
        try:
            conn = connectors.api(desc["name"])
        except Exception:  # noqa: BLE001 — a connector that cannot be read offers nothing
            continue
        gens = [{"id": g.id, "label": g.label, **({"description": g.description} if g.description else {})}
                for g in conn.config.generators]
        if gens:
            out.append({"connector": desc["name"], "generators": gens})
    return out


async def run_generator(connectors: Any, settings: Any, *, connector: str, generator: str, step: str,
                        query: str | None = None, candidate: str | None = None,
                        options: dict[str, Any] | None = None) -> dict[str, Any]:
    """One step of *connector*'s *generator*, against the SAVED connector (it calls the server with the
    stored credentials). The answer per step:

    * ``search`` → ``{"candidates": [{"id", "label", "description"}]}``
    * ``options`` → ``{"options": [{"name", "label", "kind", "choices", "default", "help"}], "note"}``
    * ``build`` → ``{"endpoint": {…}}``; ``{"endpoints": [{…}], "note"}``; or ``{"endpoints": [{…}],
      "screen": {…}, "app", "note"}`` — each validated against the endpoint / screen model.
    """
    from liberty.connectors.base import ConnectorError
    from liberty.connectors.config import EndpointDef, EndpointSource
    from liberty.jobs.discover import discover_callables
    from liberty.plugins.invoke import PluginInvocationError, build_kwargs, call_target, plugins_root, resolve_callable

    if step not in STEPS:
        raise GeneratorError(422, f"step must be one of {', '.join(STEPS)}")
    try:
        conn = connectors.api(connector)
    except ConnectorError as exc:
        raise GeneratorError(404, f"{connector}: not a saved API connector — save it first ({exc})") from exc
    gen = next((g for g in conn.config.generators if g.id == generator), None)
    if gen is None:
        raise GeneratorError(404, f"{connector} has no generator {generator!r} (saved)")
    # only a real plugin entry point: the module:function text cannot import anything else
    if gen.callable not in {c.callable for c in discover_callables(plugins_root())}:
        raise GeneratorError(404, f"Unknown plugin callable: {gen.callable}")
    try:
        target = resolve_callable(gen.callable)
        kwargs = build_kwargs(
            target,
            {"connector": connector, "step": step, "query": query or "", "candidate": candidate or "", "options": dict(options or {})},
            injections=(("connectors", connectors), ("settings", settings)),
        )
        out = await call_target(target, kwargs)
    except PluginInvocationError as exc:
        raise GeneratorError(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — the generator's own error (the server refused, nothing found…) as a message
        raise GeneratorError(400, f"{gen.label}: {exc}") from exc
    if not isinstance(out, dict):
        raise GeneratorError(400, f"{gen.callable} must answer an object for step {step}")
    if step == "search":
        return {"candidates": [c for c in out.get("candidates") or [] if isinstance(c, dict) and c.get("id")]}
    if step == "options":
        return {"options": [o for o in out.get("options") or [] if isinstance(o, dict) and o.get("name")], "note": out.get("note")}

    def sourced(e: Any) -> Any:
        # an endpoint says what it was built from ("Refresh" asks it again); the generator's own id is ours to fill
        if isinstance(e, dict) and isinstance(e.get("source"), dict):
            return {**e, "source": {**e["source"], "generator": e["source"].get("generator") or generator}}
        return e

    if out.get("screen") is not None:
        # a whole screen: its endpoints and the screen
        from liberty.screens.config import Screen
        try:
            many = [EndpointDef.model_validate(sourced(e)) for e in out.get("endpoints") or []]
            screen = Screen.model_validate(out["screen"])
        except ValidationError as exc:
            raise GeneratorError(400, f"{gen.callable} built an invalid screen: {exc}") from exc
        if not many:
            raise GeneratorError(400, f"{gen.callable} built a screen without an endpoint")
        return {"endpoints": [e.model_dump(mode="json", exclude_defaults=True) for e in many],
                "screen": screen.model_dump(mode="json", exclude_defaults=True), "app": out.get("app"), "note": out.get("note")}
    if out.get("endpoint") is None and out.get("endpoints"):
        # several endpoints and no screen (an application's read / add / change / delete)
        try:
            many = [EndpointDef.model_validate(sourced(e)) for e in out["endpoints"]]
        except ValidationError as exc:
            raise GeneratorError(400, f"{gen.callable} built an invalid endpoint: {exc}") from exc
        return {"endpoints": [e.model_dump(mode="json", exclude_defaults=True) for e in many], "note": out.get("note")}
    try:
        endpoint = EndpointDef.model_validate(out.get("endpoint"))
    except ValidationError as exc:
        raise GeneratorError(400, f"{gen.callable} built an invalid endpoint: {exc}") from exc
    # where it comes from, kept on the endpoint: "Refresh" asks the same thing again later
    endpoint.source = EndpointSource(generator=generator, candidate=candidate or "", options=dict(options or {}))
    return {"endpoint": endpoint.model_dump(mode="json", exclude_defaults=True)}


# ── exports: an endpoint written as files another tool imports ─────────────────────────────


def exports_of(connectors: Any) -> list[dict[str, Any]]:
    """Every API connector that has exports, with them: ``[{connector, exports: [{id, label, description}]}]``."""
    out: list[dict[str, Any]] = []
    for desc in connectors.describe():
        if desc.get("type") != "api":
            continue
        try:
            conn = connectors.api(desc["name"])
        except Exception:  # noqa: BLE001 — a connector that cannot be read offers nothing
            continue
        found = [{"id": e.id, "label": e.label, **({"description": e.description} if e.description else {})} for e in conn.config.exports]
        if found:
            out.append({"connector": desc["name"], "exports": found})
    return out


def export_files(raw: Any, where: str) -> list[dict[str, str]]:
    """The files an export answered, checked: a relative path of plain names (folders allowed, no ``..``),
    text or base64 content, all together under :data:`EXPORT_MAX_BYTES`. ``[{path, content, encoding}]``."""
    if not isinstance(raw, list) or not raw:
        raise GeneratorError(400, f"{where} answered no file")
    out: list[dict[str, str]] = []
    size = 0
    for f in raw:
        if not isinstance(f, dict):
            raise GeneratorError(400, f"{where}: a file is an object (path, content)")
        path, content, encoding = str(f.get("path") or ""), f.get("content"), str(f.get("encoding") or "text")
        parts = path.split("/")
        if not all(_FILE_PART.match(p) and p not in (".", "..") for p in parts):
            raise GeneratorError(400, f"{where}: {path!r} is not a file name (plain names, folders with /)")
        if not isinstance(content, str) or encoding not in ("text", "base64"):
            raise GeneratorError(400, f"{where}: {path}: its content is text, or base64 with encoding = base64")
        if encoding == "base64":
            try:
                size += len(base64.b64decode(content, validate=True))
            except (binascii.Error, ValueError):
                raise GeneratorError(400, f"{where}: {path}: its content is not base64") from None
        else:
            size += len(content.encode("utf-8"))
        out.append({"path": path, "content": content, "encoding": encoding})
    if size > EXPORT_MAX_BYTES:
        raise GeneratorError(400, f"{where}: {size} bytes — more than {EXPORT_MAX_BYTES} for one export")
    if len({f["path"] for f in out}) != len(out):
        raise GeneratorError(400, f"{where}: two files have the same path")
    return out


async def run_export(connectors: Any, settings: Any, *, connector: str, export: str, step: str, endpoint: str | None = None,
                     definition: dict[str, Any] | None = None, options: dict[str, Any] | None = None) -> dict[str, Any]:
    """One step of *connector*'s *export* for an endpoint: *definition* (the endpoint as edited, saved or not —
    validated against the endpoint model) or the saved endpoint called *endpoint*. The answer per step:

    * ``options`` → ``{"options": [{"name", "label", "kind", "choices", "default", "help"}], "note"}``
    * ``build`` → ``{"files": [{"path", "content", "encoding": "text" | "base64"}], "note", "deliver"}`` — ``deliver``
      (``{"label", "help"}``, what the import into the other tool is called) only when the export may deliver
    * ``check`` / ``deliver`` (the export's ``deliver`` on) → ``{"rows": [{"name", "object", "kind", "state", "message"}],
      "ready", "done", "note"}`` — ``state`` one of new / exists / refused / done / failed
    """
    from liberty.connectors.base import ConnectorError
    from liberty.connectors.config import EndpointDef
    from liberty.jobs.discover import discover_callables
    from liberty.plugins.invoke import PluginInvocationError, build_kwargs, call_target, plugins_root, resolve_callable

    if step not in EXPORT_STEPS:
        raise GeneratorError(422, f"step must be one of {', '.join(EXPORT_STEPS)}")
    try:
        conn = connectors.api(connector)
    except ConnectorError as exc:
        raise GeneratorError(404, f"{connector}: not a saved API connector — save it first ({exc})") from exc
    exp = next((e for e in conn.config.exports if e.id == export), None)
    if exp is None:
        raise GeneratorError(404, f"{connector} has no export {export!r} (saved)")
    if step in DELIVER_STEPS and not exp.deliver:
        raise GeneratorError(403, f"{exp.label}: importing into the other tool is not turned on for {connector} (the export's deliver)")
    if exp.callable not in {c.callable for c in discover_callables(plugins_root())}:
        raise GeneratorError(404, f"Unknown plugin callable: {exp.callable}")
    if definition is not None:
        try:
            ep = EndpointDef.model_validate(definition)
        except ValidationError as exc:
            raise GeneratorError(400, f"the endpoint is not valid: {exc}") from exc
    else:
        ep = next((e for e in conn.config.endpoints if e.name == (endpoint or "")), None)
        if ep is None:
            raise GeneratorError(404, f"{connector} has no endpoint {endpoint!r} (saved)")
    try:
        target = resolve_callable(exp.callable)
        kwargs = build_kwargs(
            target,
            {"connector": connector, "step": step, "endpoint": ep.name, "definition": ep.model_dump(mode="json"), "options": dict(options or {})},
            injections=(("connectors", connectors), ("settings", settings)),
        )
        out = await call_target(target, kwargs)
    except PluginInvocationError as exc:
        raise GeneratorError(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — the export's own refusal (what it cannot write) as a message
        raise GeneratorError(400, f"{exp.label}: {exc}") from exc
    if not isinstance(out, dict):
        raise GeneratorError(400, f"{exp.callable} must answer an object for step {step}")
    note = out.get("note") if isinstance(out.get("note"), str) else None
    if step == "options":
        return {"options": [o for o in out.get("options") or [] if isinstance(o, dict) and o.get("name")], "note": note}
    if step in DELIVER_STEPS:
        return {"rows": delivery_rows(out.get("rows"), exp.callable), "ready": bool(out.get("ready")), "done": bool(out.get("done")), "note": note}
    built: dict[str, Any] = {"files": export_files(out.get("files"), exp.callable), "note": note}
    offer = out.get("deliver")
    if exp.deliver and isinstance(offer, dict) and isinstance(offer.get("label"), str) and offer["label"].strip():
        built["deliver"] = {"label": offer["label"].strip()[:120], "help": str(offer.get("help") or "")[:600] or None}
    return built


def delivery_rows(raw: Any, where: str) -> list[dict[str, str]]:
    """What the other tool said of each file (``check`` / ``deliver``), kept to plain short texts."""
    if not isinstance(raw, list):
        raise GeneratorError(400, f"{where} answered no rows")
    out: list[dict[str, str]] = []
    for r in raw[:200]:
        if not isinstance(r, dict):
            continue
        state = str(r.get("state") or "")
        out.append({"name": str(r.get("name") or "")[:200], "object": str(r.get("object") or "")[:200], "kind": str(r.get("kind") or "")[:40],
                    "state": state if state in _ROW_STATES else "failed", "message": str(r.get("message") or "")[:400]})
    return out
