"""An API connector's endpoint generators run — "Create from…" (:class:`liberty.connectors.config.EndpointGenerator`).

A generator is a plugin function the application declares on its connector; it asks the connector's
server what exists (a JDE application, a form, a report version…) and writes the endpoint — or the
endpoints and a screen on them — in three steps: ``search`` → the candidates, ``options`` → what to ask
about the one picked, ``build`` → what to create. Nothing is written here: the editor adds what is
built for the operator to review (``POST /admin/config/api/generate``), the assistant proposes it as
an Apply card (``liberty.ai.scaffold_tools``) — both then save through ``POST /admin/assistant/scaffold``.
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

STEPS = ("search", "options", "build")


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
