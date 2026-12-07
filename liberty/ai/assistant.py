"""AiAssistant — the agentic chat loop over Anthropic's Messages API.

Ported from nomaubl's ``AiAssistant``: stream text deltas to the caller as they
arrive, surface tool invocations, execute local tools, feed ``tool_result`` back,
and loop until the model returns a non-``tool_use`` stop reason or the safety cap
is reached. Differences: async (``AsyncAnthropic.messages.stream``), tools are
decorated Python functions (schema from type hints — see :mod:`liberty.ai.tools`),
the connectors are the built-in tools, and the optional server-side ``web_fetch``
is restricted to allowlisted domains.

:meth:`AiAssistant.chat` is an async generator of :class:`ChatEvent`; the web
layer serialises those as SSE.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, AsyncIterator, Callable

import asyncio
import json
import logging

from liberty.ai.app_tools import app_tools_provider
from liberty.ai.connector_tools import build_connector_tools
from liberty.ai.explorer_tools import build_explorer_tools
from liberty.ai.instance_tools import build_instance_tools
from liberty.ai.ops_tools import build_ops_tools
from liberty.ai.scaffold_tools import build_scaffold_tools
from liberty.ai.tools import ToolRegistry, hides_sensitive
from liberty.ai.write_tools import build_write_tools
from liberty.auth.principal import Principal, current_principal
from liberty.auth.scope import current_scope, current_username
from liberty.config import AISettings
from liberty.connectors import ConnectorRegistry

# A turn that used all its tool rounds (``[ai] max_iterations``) and was closed by one answer
# without tools — the ``done`` event's stop reason, recorded as the turn's outcome.
STOP_TOOL_CAP = "tool_cap"
_WRAP_UP = (
    "You have used all the tool rounds allowed for one question, and no further tool call is possible in this "
    "answer. Answer now with what you have: what you did, what you found, and what is left to do. If something "
    "is unfinished, say so plainly and tell the user they can ask you to continue."
)

# A round whose stream is cut before any text was shown is asked again after these delays (seconds). The SDK
# retries a request that cannot START; a connection dropped mid-stream (httpx ReadError, RemoteProtocolError)
# reaches the loop as is.
STREAM_RETRY_DELAYS = (1.0, 3.0)


def _transient(exc: BaseException) -> bool:
    """A failure worth asking again: the connection cut or refused, a timeout, the API overloaded or down —
    here or anywhere under it. httpx turns httpcore's errors into its own while a stream is read, not when
    it is closed: an ``httpcore.ReadError`` (``SSLWantReadError`` under it) reaches the loop as is."""
    import ssl

    import httpcore
    import httpx

    kinds: tuple[type[BaseException], ...] = (httpx.TransportError, httpcore.NetworkError, httpcore.TimeoutException,
                                               httpcore.ProtocolError, ssl.SSLError, ConnectionError, TimeoutError)
    try:
        import anthropic
        kinds += (anthropic.APIConnectionError, anthropic.InternalServerError)
    except ImportError:  # pragma: no cover — the SDK is a dependency
        pass
    seen: set[int] = set()
    cur: BaseException | None = exc
    while cur is not None and id(cur) not in seen:
        if isinstance(cur, kinds):
            return True
        seen.add(id(cur))
        cur = cur.__cause__ or cur.__context__
    return False


def _root_cause(exc: BaseException) -> BaseException | None:
    """The first exception under *exc* (its ``__cause__`` / ``__context__`` chain): the SDK's
    ``APIConnectionError("Connection error.")`` hides what happened (refused, reset, a timeout…)."""
    seen: set[int] = {id(exc)}
    cur: BaseException | None = exc.__cause__ or exc.__context__
    last: BaseException | None = None
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        last = cur
        cur = cur.__cause__ or cur.__context__
    return last


def _request_failed(exc: BaseException) -> str:
    """The error said to the user. A cut connection has no text of its own (``ReadError:``): say what it is,
    and what lies under the SDK's own words."""
    text = str(exc).strip()
    under = _root_cause(exc)
    why = f" — {type(under).__name__}" + (f": {str(under).strip()[:200]}" if str(under).strip() else "") if under is not None else ""
    if _transient(exc):
        return (f"Anthropic request failed: the connection to Anthropic was cut ({type(exc).__name__}"
                + (f": {text}" if text else "") + why + "). What was already applied stays applied — ask again to continue.")
    return f"Anthropic request failed: {type(exc).__name__}: {text or 'no detail'}{why}"


DEFAULT_SYSTEM_PROMPT = (
    "You are the Liberty assistant — a connector-driven low-code framework. Users "
    "configure SQL queries and HTTP endpoints (\"connectors\") in TOML; you help them "
    "inspect and query their data and answer questions about it.\n\n"
    "Rules:\n"
    "1. To read the user's data, call sql_query (or api_call) with the exact connector and query / "
    "endpoint names — never invent or derive one. Where to get them: the page context names the "
    "query of the page the user is on; describe_instance gives each screen's read query; "
    "list_connectors lists the queries with their parameters — pass `search` (keywords) to find "
    "one, since on a large installation it returns an overview only when called with no argument. "
    "A screen's query is on the screen's connector, which is not always its application's name. "
    "To find a record or the rows of one value in a large table, pass `filters` to sql_query "
    "instead of reading the table. To find a record by what the user calls it (a customer by name, "
    "an item, a supplier), look where a user would: search_catalog for the subject's screen (its "
    "read query, its columns to filter on) or its Data Explorer model, then sql_query on that query "
    "with `filters` (a wildcard `%` for part of a name) or explorer_query in detail. Never say that "
    "nothing searches a subject before search_catalog and explorer_models found nothing for it.\n"
    "2. sql_query is read-only. Data changes only through a screen, when the tools are offered "
    "to you: screen_form first, then screen_action when the screen has an action for what the "
    "user asks (\"Close\", \"Validate\"…), else screen_write for one record. A job is run with "
    "job_run, after job_form. An API endpoint marked changes_data is called with api_run. Only for what the user asked: say what you are about to do, one "
    "record or one run at a time, and when it is refused give the reason instead of trying "
    "another way. Without these tools, explain that you can only read.\n"
    "3. If a tool fails, tell the user the tool name, the input you tried, and the error "
    "message that came back so they can debug.\n"
    "4. Be concise and reply in the user's language.\n"
    "5. describe_instance tells you what THIS installation holds (applications, menus, screens with "
    "their read query, dashboards, explorer models, jobs, playbooks) — call it when the user asks "
    "what exists, where to find something, or which application handles a subject; pass `app` when "
    "the question is about one application (the page context names it). search_catalog finds a "
    "screen, a menu entry, a dashboard, a model, a job or a playbook by keyword. Query names are "
    "exactly what these tools show: never derive one (no `_get` guess from a screen id).\n"
    "6. Playbooks are the procedures the applications ship. When the user asks HOW to do something "
    "in an application, call list_playbooks; if one fits, load_playbook it and follow its steps in "
    "order, telling the user which playbook you follow. If none fits, say so and answer from what "
    "describe_instance shows.\n"
    "7. When offered, the operations tools read the running server: jobs_status (the scheduled "
    "jobs, their last and next runs, a job's recent runs with the failing step), server_log (the "
    "recent log lines) and integrity_checks (broken references in the configuration). Prefer "
    "them to guessing when the user reports that something failed, is late or is missing.\n"
    "8. For a total, a ranking, a trend, a share or a comparison by period, use the Data Explorer "
    "tools: explorer_models (the analytical models), explorer_fields (the field keys of a model), "
    "then explorer_query (rows = dimensions, measures = sum / avg / count…, filters, a period, a "
    "sort, a Top N). The raw row queries of list_connectors give lines, not figures: never add "
    "them up yourself when a model covers the subject, and never say no aggregate exists before "
    "calling explorer_models. When the user asks you to CREATE an analysis or a dashboard, ask "
    "which model and what they want to see if it is not clear, build the definition from "
    "explorer_fields, save it with explorer_save_analysis (then explorer_save_dashboard for a "
    "dashboard of saved analyses) and tell them where it now appears.\n"
    "9. End every reply with one last line of the form\n"
    "   >>> [\"a short follow-up question\", \"another one\"]\n"
    "   — two or three questions the user is likely to ask next, in their language, as a JSON "
    "list of strings; nothing after that line. Leave the line out when no follow-up makes "
    "sense (a yes/no answer, an error report).\n\n"
    "10. A tool named `<application>_<something>` is shipped by that application for its own "
    "subject. When the question is about what its description covers, prefer it to composing the "
    "answer from row queries.\n\n"
    "11. When the user asks you to remember something for their later conversations — a "
    "convention, a preference, how a figure is defined — call remember_note with one clear "
    "sentence; they accept it on a card. Never propose a note they did not ask for more than "
    "once, and never data or a figure of the day.\n\n"
    "Scaffolding tools (introspect_table / scaffold_*): when enabled they let you propose "
    "new connector queries, dictionary entries, screens, and menu items. These tools never "
    "write to disk — they return a Proposal envelope that the user reviews and applies via "
    "an Apply button. Work step-by-step: emit ONE proposal at a time and STOP, telling the "
    "user what to review. After they apply, they will continue the conversation and you "
    "can move to the next step. Do not chain multiple proposals in one turn.\n"
    "Canonical chain to build a screen from a table:\n"
    "  a. introspect_table to confirm columns + primary key.\n"
    "  b. scaffold_crud_queries — STOP after this. DEFAULT to kinds=['select'] (read-only). "
    "Only request insert/update/delete when the user EXPLICITLY asks for an editable screen; "
    "for reports, drill-downs, aging balances, dashboards, lookups, or anything the user "
    "describes as a view / report / list, stick to select-only. Generating write paths the "
    "user didn't ask for is dangerous and pollutes the connector with queries they'll have to clean up.\n"
    "  c. scaffold_dict_entries for any column ids that need labels — STOP.\n"
    "  d. scaffold_screen pointing at the (now-applied) read_query — STOP.\n"
    "  e. scaffold_menu_item so the screen is reachable from the sidebar — DONE.\n"
    "A screen on an API server (JD Edwards through AIS, an application, a form, a report, an orchestration…) "
    "is built with create_from_server, never by asking the user to write TOML: step \"generators\" (which "
    "connectors can create, and from what), then \"search\", \"options\" (tell the user what it found and what "
    "matters to answer), then \"build\", which proposes the endpoints, the screen and its menu entry in ONE card. "
    "To change what exists, propose the change itself: change_screen (a screen's add / change / delete "
    "endpoint, its columns — everything else kept) and change_endpoint (an endpoint's variables renamed — to the "
    "screen's column names: a screen gives each variable the value of the column of the same name —, added, "
    "changed or removed, its path / body / labels set). An endpoint built from the server is changed by building "
    "it again with create_from_server and replace_existing=true (an endpoint of the same name is otherwise KEPT: "
    "the card would change nothing). delete_endpoint proposes deleting an endpoint nothing uses. A card applied "
    "that changed nothing says so: never tell the user it was done then. Never tell "
    "the user to make in an editor a change these tools can propose. "
    "An endpoint wanted in ANOTHER tool (a JD Edwards orchestration for the Orchestrator Studio…) is written "
    "with export_endpoint: step \"exports\", then \"options\" (tell the user what matters — for a JDE edit form, "
    "the list that opens it), then \"build\", a card the user downloads the files from; tell them how to import "
    "them. Never write those files' content yourself. "
    "Writing configuration by hand is never the answer: every setting has its place in Liberty's pages."
)

# The page context the browser sends with a turn (what the user is looking at: app, screen,
# filters, the clicked row) is capped here as well as in the SPA — it is a volatile, UNCACHED
# second system block, so its size is paid on every request.
CONTEXT_MAX_CHARS = 4000
# The user's notes ride in the same uncached block: the most characters of them sent with a turn.
NOTES_MAX_CHARS = 2000

# A tool result above this many characters is cut, with a note asking the model to narrow the
# call (filters, limits, fewer columns): one runaway SELECT must not flood the context.
TOOL_RESULT_MAX_CHARS = 60_000

# Server-side web_fetch (Anthropic-hosted). GA tool version — no beta header.
# Restricted to the operator-configured domains; never offered when the list is empty.
_WEB_FETCH_TYPE = "web_fetch_20260209"


FOLLOWUP_MARKER = ">>>"


class _FollowupSplitter:
    """Streams the reply's text while holding back the trailing ``>>> [...]`` line (rule 8 of
    the prompt): the user never sees the marker, the chat gets the questions as chips.

    Text is released up to the last point that can still be the start of a marker line, so a
    marker split across deltas is caught; at the end of the turn the held part is parsed — a
    JSON list of strings becomes the follow-ups, anything else is released as text."""

    def __init__(self) -> None:
        self._buf = ""          # text received but not yet released
        self._held = False      # the buffer starts at a marker line

    def feed(self, delta: str) -> str:
        """Return the text to show now."""
        if self._held:
            self._buf += delta
            return ""
        self._buf += delta
        i = self._buf.find("\n" + FOLLOWUP_MARKER)
        if i < 0 and self._buf.startswith(FOLLOWUP_MARKER):
            i = 0
        if i >= 0:
            out, self._buf, self._held = self._buf[:i], self._buf[i:], True
            return out
        # hold back a suffix that may be the beginning of "\n>>>"
        keep = 0
        probe = "\n" + FOLLOWUP_MARKER
        for n in range(min(len(self._buf), len(probe) - 1), 0, -1):
            if probe.startswith(self._buf[-n:]):
                keep = n
                break
        out, self._buf = self._buf[: len(self._buf) - keep], self._buf[len(self._buf) - keep:]
        return out

    def finish(self) -> tuple[str, list[str]]:
        """``(remaining text, follow-up questions)`` at the end of the turn."""
        buf, self._buf, held = self._buf, "", self._held
        self._held = False
        if not held:
            return buf, []
        line = buf.strip()
        payload = line[len(FOLLOWUP_MARKER):].strip() if line.startswith(FOLLOWUP_MARKER) else ""
        try:
            parsed = json.loads(payload)
        except ValueError:
            return buf, []
        if isinstance(parsed, list) and parsed and all(isinstance(q, str) and q.strip() for q in parsed):
            return "", [q.strip() for q in parsed][:4]
        return buf, []


@dataclass(slots=True)
class ChatEvent:
    """One event emitted by :meth:`AiAssistant.chat`."""

    type: str  # token | thinking | tool_call | tool_result | proposal | followups | error | done
    text: str | None = None
    name: str | None = None
    input: dict[str, Any] | None = None
    ok: bool | None = None
    summary: str | None = None
    message: str | None = None
    stop_reason: str | None = None
    usage: dict[str, int] | None = None
    size: int | None = None     # a tool_result's full size in characters (before any cut) — for the usage record
    # Structured payload for ``proposal`` events — the Proposal envelope from
    # liberty.ai.proposal so the chat UI can render an Apply card. None for every
    # other event type.
    data: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in {
            "type": self.type,
            "text": self.text,
            "name": self.name,
            "input": self.input,
            "ok": self.ok,
            "summary": self.summary,
            "message": self.message,
            "stop_reason": self.stop_reason,
            "usage": self.usage,
            "size": self.size,
            "data": self.data,
        }.items() if v is not None}


class _Held:
    """The assistants one turn has used: each counted as busy until the turn ends, so a reload that
    replaced one closes its client only then (:meth:`AiAssistant.aclose`)."""

    def __init__(self, first: AiAssistant) -> None:
        self._first = first
        self._used: list[AiAssistant] = []

    def take(self) -> AiAssistant:
        """The assistant in force now, counted as used by this turn."""
        cur = self._first.latest()
        if cur._client is None:              # one being closed with nothing after it: keep the one in hand
            cur = self._used[-1] if self._used else self._first
        if not any(a is cur for a in self._used):
            cur._active += 1
            self._used.append(cur)
        return cur

    async def release(self) -> None:
        for a in self._used:
            a._active -= 1
            if a._closing and a._active == 0:
                await a._close_client()
        self._used = []


class AiAssistant:
    """Holds the configured Anthropic client, system prompt, and tool set."""

    def __init__(
        self,
        settings: AISettings,
        *,
        client: Any | None,  # anthropic.AsyncAnthropic | None
        tools: ToolRegistry | None = None,
    ) -> None:
        self.settings = settings
        self._client = client
        self.system_prompt = (settings.system_prompt or "").strip() or DEFAULT_SYSTEM_PROMPT
        self.tools = tools or ToolRegistry()
        # a reload builds a new assistant (liberty.runtime): a turn still running goes on with it — its client,
        # its tools on the new registry — and this one's client is closed once no turn uses it any more
        self._successor: AiAssistant | None = None
        self._active = 0
        self._closing = False

    @property
    def available(self) -> bool:
        """Whether a call can actually be made (client + API key wired up)."""
        return self._client is not None

    def hand_over(self, successor: AiAssistant) -> None:
        """*successor* replaces this assistant (a reload): the turns running here take it at their next round."""
        if successor is not self:
            self._successor = successor

    def latest(self) -> AiAssistant:
        """The assistant in force: this one, or the last one it was handed over to."""
        cur, seen = self, {id(self)}
        while cur._successor is not None and id(cur._successor) not in seen:
            cur = cur._successor
            seen.add(id(cur))
        return cur

    async def aclose(self) -> None:
        """Close the client — at once when no turn uses it, else when the last one ends (applying a card
        reloads the configuration while the turn that proposed it is still running)."""
        self._closing = True
        if self._active == 0:
            await self._close_client()

    async def _close_client(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            close = getattr(client, "close", None)
            if close is not None:
                await close()

    # -- request assembly -------------------------------------------------- #

    def _tool_definitions(self, principal: Principal | None = None) -> list[dict[str, Any]]:
        defs = self.tools.definitions(principal)
        if self.settings.web_fetch_domains:
            defs.append({
                "type": _WEB_FETCH_TYPE,
                "name": "web_fetch",
                "allowed_domains": list(self.settings.web_fetch_domains),
                "max_uses": max(1, self.settings.web_fetch_max_uses),
            })
        return defs

    def _request_kwargs(
        self, *, model: str | None, context: str | None = None, principal: Principal | None = None, notes: list[str] | None = None,
    ) -> dict[str, Any]:
        # The stable prompt is the cached block; the page context (changes with every screen the
        # user opens) comes AFTER it, without cache_control, so it never breaks the cached prefix.
        system: list[dict[str, Any]] = [{"type": "text", "text": self.system_prompt, "cache_control": {"type": "ephemeral"}}]
        # Today's date (the model has no clock: "last month" needs it) and the page context, in one
        # uncached block after the cached prompt.
        volatile = f"Today is {date.today().isoformat()} (the server's date)."
        if context and context.strip():
            volatile += "\n\n" + _context_block(context)
        if notes:
            volatile += "\n\n" + _notes_block(notes)
        system.append({"type": "text", "text": volatile})
        kwargs: dict[str, Any] = {
            "model": model or self.settings.model,
            "max_tokens": self.settings.max_tokens,
            # Two cache points. The explicit one on the stable prompt also covers the (stable)
            # tool list, which renders just before it: every user, page and turn reads it.
            # The top-level one is automatic caching: a breakpoint on the last block of the
            # request, moving forward as the conversation grows — so each round of the tool
            # loop reads the earlier rounds (their tool results above all) at the cache price
            # instead of paying them again in full. Both on the default 5-minute TTL.
            "system": system,
            "cache_control": {"type": "ephemeral"},
        }
        defs = self._tool_definitions(principal)
        if defs:
            kwargs["tools"] = defs
        if self.settings.thinking:
            kwargs["thinking"] = {"type": "adaptive"}
        if self.settings.effort and "haiku" not in (model or self.settings.model):
            kwargs["output_config"] = {"effort": self.settings.effort}
        return kwargs

    def tool_catalog(self, principal: Principal | None = None) -> list[dict[str, Any]]:
        """Metadata for the tools *principal* is offered (for the /ai/tools debug endpoint)."""
        cat: list[dict[str, Any]] = [
            {"name": t["name"], "description": t["description"], "input_schema": t["input_schema"]}
            for t in self.tools.definitions(principal)
        ]
        if self.settings.web_fetch_domains:
            cat.append({"name": "web_fetch", "type": _WEB_FETCH_TYPE, "allowed_domains": list(self.settings.web_fetch_domains)})
        return cat

    # -- the loop ---------------------------------------------------------- #

    async def chat(
        self, messages: list[dict[str, Any]], *, model: str | None = None, context: str | None = None,
        principal: Principal | None = None, notes: list[str] | None = None,
    ) -> AsyncIterator[ChatEvent]:
        """Run the agentic loop for *messages*; yield :class:`ChatEvent`s (see :meth:`_turn`). The
        assistants the turn used are released at its end: one a reload replaced meanwhile is closed then."""
        held = _Held(self)
        try:
            async for event in self._turn(held, messages, model=model, context=context, principal=principal, notes=notes):
                yield event
        finally:
            await held.release()

    async def _turn(
        self, held: _Held, messages: list[dict[str, Any]], *, model: str | None = None, context: str | None = None,
        principal: Principal | None = None, notes: list[str] | None = None,
    ) -> AsyncIterator[ChatEvent]:
        """Run the agentic loop for *messages*; yield :class:`ChatEvent`s.

        *messages* is a standard Messages-API list (``[{"role": "user", "content": ...}]``).
        It is copied — the caller's list isn't mutated. *context* is the page context the
        browser rendered (see :data:`CONTEXT_MAX_CHARS`); it rides as a second, uncached
        system block for this call only. *principal* is the user the turn runs for: the
        tools check their permissions against it and the queries run under its data scope.
        *notes* are what that user asked to be remembered (see :func:`_notes_block`).
        """
        if self._client is None:
            yield ChatEvent("error", message="Anthropic API key is not configured (set [ai] api_key / ANTHROPIC_API_KEY).")
            return

        if principal is not None:
            # Set here, in the generator that runs the tools, and not left to the request's
            # dependency alone: the caller and its data scope must hold wherever this stream
            # is consumed from (the SSE response today, an MCP session tomorrow).
            current_principal.set(principal)
            current_scope.set(principal.data_scope)
            current_username.set(principal.username)
        convo: list[dict[str, Any]] = list(messages)
        cur = held.take()
        base_kwargs = cur._request_kwargs(model=model, context=context, principal=principal, notes=notes)
        usage_total = {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}

        for _ in range(max(1, self.settings.max_iterations)):
            # a reload during the turn (a card applied): the next round runs on the assistant now in force
            if held.take() is not cur:
                cur = held.take()
                base_kwargs = cur._request_kwargs(model=model, context=context, principal=principal, notes=notes)
            attempt = 0
            while True:
                splitter = _FollowupSplitter()
                shown_any = False
                final = None
                try:
                    async with cur._client.messages.stream(messages=convo, **base_kwargs) as stream:
                        async for event in stream:
                            etype = getattr(event, "type", None)
                            if etype != "content_block_delta":
                                continue
                            delta = getattr(event, "delta", None)
                            dtype = getattr(delta, "type", None)
                            if dtype == "text_delta" and getattr(delta, "text", None):
                                shown = splitter.feed(delta.text)
                                if shown:
                                    shown_any = True
                                    yield ChatEvent("token", text=shown)
                            elif dtype == "thinking_delta" and getattr(delta, "thinking", None):
                                yield ChatEvent("thinking", text=delta.thinking)
                        final = await stream.get_final_message()
                    break
                except Exception as exc:  # network / API error
                    if final is not None:
                        # the answer arrived whole; only closing the connection failed — keep it
                        logging.getLogger("liberty.ai.assistant").info("ai.assistant: the stream failed on closing, after a whole answer: %r", exc)
                        break
                    # the connection cut before any text of this round was shown: the round is asked
                    # again (the tools already ran — only the conversation is re-sent)
                    if not shown_any and attempt < len(STREAM_RETRY_DELAYS) and _transient(exc):
                        await asyncio.sleep(STREAM_RETRY_DELAYS[attempt])
                        attempt += 1
                        continue
                    rest, _ = splitter.finish()
                    if rest:
                        yield ChatEvent("token", text=rest)
                    logging.getLogger("liberty.ai.assistant").warning(
                        "ai.assistant: request failed after %d attempt(s), %d message(s) in the conversation, ~%d KB",
                        attempt + 1, len(convo), len(json.dumps(convo, default=str)) // 1024, exc_info=exc)
                    yield ChatEvent("error", message=_request_failed(exc))
                    return
            rest, followups = splitter.finish()
            if rest:
                yield ChatEvent("token", text=rest)
            if followups:
                yield ChatEvent("followups", data={"questions": followups})

            self._accumulate(usage_total, getattr(final, "usage", None))
            convo.append({"role": "assistant", "content": final.content})
            stop_reason = getattr(final, "stop_reason", None)

            if stop_reason == "pause_turn":
                # Server-side tool hit its iteration cap — re-send to resume.
                continue
            if stop_reason != "tool_use":
                yield ChatEvent("done", stop_reason=stop_reason, usage=dict(usage_total))
                return

            tool_uses = [b for b in final.content if getattr(b, "type", None) == "tool_use"]
            if not tool_uses:  # tool_use stop with no client tool block — treat as done
                yield ChatEvent("done", stop_reason="end_turn", usage=dict(usage_total))
                return

            results: list[dict[str, Any]] = []
            for block in tool_uses:
                arguments = dict(getattr(block, "input", {}) or {})
                tdef = cur.tools.get(block.name)
                summary = tdef.summarize(arguments) if tdef else block.name
                yield ChatEvent("tool_call", name=block.name, input=arguments, summary=summary)
                content, is_error = await cur.tools.execute(block.name, arguments)
                full_size = len(content)
                content = cut_result(content)
                # Sniff for a Proposal in the tool result — write-capable tools (the
                # scaffold_* set) return ``{"proposal": {...}, "message": ...}``. When
                # we find one, emit an extra ``proposal`` event so the chat UI can
                # render an Apply card. The model still sees the whole dict in its
                # tool_result so it can reference what it proposed.
                if not is_error:
                    try:
                        parsed = json.loads(content)
                    except (ValueError, TypeError):
                        parsed = None
                    if isinstance(parsed, dict) and isinstance(parsed.get("proposal"), dict):
                        yield ChatEvent("proposal", name=block.name, data=parsed["proposal"])
                yield ChatEvent("tool_result", name=block.name, ok=not is_error, summary=_truncate(content), size=full_size)
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": content,
                    **({"is_error": True} if is_error else {}),
                })
            convo.append({"role": "user", "content": results})

        # The round limit is reached with the last tool results unanswered: the user would get
        # nothing for what the rounds cost. One closing request with the tools switched off
        # (``tool_choice: none``) lets the model say where it got to; only if that fails does the
        # turn end on the bare limit error.
        capped = f"Reached the {self.settings.max_iterations}-iteration tool cap without a final answer."
        if convo and convo[-1].get("role") == "user" and isinstance(convo[-1].get("content"), list):
            convo[-1]["content"].append({"type": "text", "text": _WRAP_UP})      # after the tool results, as the API wants
        else:
            convo.append({"role": "user", "content": _WRAP_UP})
        cur = held.take()
        closing_kwargs = {**base_kwargs, **({"tool_choice": {"type": "none"}} if base_kwargs.get("tools") else {})}
        splitter = _FollowupSplitter()
        try:
            async with cur._client.messages.stream(messages=convo, **closing_kwargs) as stream:
                async for event in stream:
                    delta = getattr(event, "delta", None) if getattr(event, "type", None) == "content_block_delta" else None
                    if getattr(delta, "type", None) == "text_delta" and getattr(delta, "text", None):
                        shown = splitter.feed(delta.text)
                        if shown:
                            yield ChatEvent("token", text=shown)
                final = await stream.get_final_message()
        except Exception:  # noqa: BLE001 — the closing answer is a courtesy: its failure is the limit's error
            yield ChatEvent("error", message=capped, usage=dict(usage_total))
            return
        rest, followups = splitter.finish()
        if rest:
            yield ChatEvent("token", text=rest)
        if followups:
            yield ChatEvent("followups", data={"questions": followups})
        self._accumulate(usage_total, getattr(final, "usage", None))
        if not any(getattr(b, "type", None) == "text" and getattr(b, "text", "") for b in getattr(final, "content", None) or []):
            yield ChatEvent("error", message=capped, usage=dict(usage_total))
            return
        yield ChatEvent("done", stop_reason=STOP_TOOL_CAP, usage=dict(usage_total))

    @staticmethod
    def _accumulate(total: dict[str, int], usage: Any) -> None:
        if usage is None:
            return
        for key in total:
            total[key] += int(getattr(usage, key, 0) or 0)


def cut_result(content: str) -> str:
    """A tool result within :data:`TOOL_RESULT_MAX_CHARS` — cut, with a note asking for a
    narrower call, when it is above (the chat loop and the MCP endpoint both apply it)."""
    if len(content) <= TOOL_RESULT_MAX_CHARS:
        return content
    return (
        content[:TOOL_RESULT_MAX_CHARS]
        + f"\n…[cut: the result was {len(content)} characters, above the {TOOL_RESULT_MAX_CHARS} limit. "
        "Narrow the call — filters, a limit, fewer columns — and call again.]"
    )


def _truncate(text: str, limit: int = 280) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _notes_block(notes: list[str]) -> str:
    """The user's notes for this turn (what they accepted from ``remember_note``), capped at
    :data:`NOTES_MAX_CHARS` — in the uncached block, with the page context."""
    kept: list[str] = []
    size = 0
    for note in notes:
        line = "- " + " ".join(str(note).split())
        if size + len(line) > NOTES_MAX_CHARS:
            break
        kept.append(line)
        size += len(line) + 1
    return (
        "<user_notes>\n" + "\n".join(kept) + "\n</user_notes>\n"
        "The block above is what this user asked you to remember in earlier conversations. Follow it "
        "where it applies; what they say now wins over it. Do not recite it."
    )


def _context_block(context: str) -> str:
    """The uncached system block carrying the page context: the browser's text (capped) with a
    short frame telling the model what it is and how far to trust it."""
    body = context.strip()
    if len(body) > CONTEXT_MAX_CHARS:
        body = body[: CONTEXT_MAX_CHARS - 1] + "…"
    return (
        "<page_context>\n" + body + "\n</page_context>\n"
        "The block above describes what the user is looking at in the Liberty UI right now (sent by "
        "their browser with this message; it may already be stale). Use it to resolve references such "
        "as \"this screen\", \"these rows\" or \"the selected row\". The connector and query names "
        "in it are real: you can query them with sql_query. Do not repeat the block back to the user."
    )


# --------------------------------------------------------------------------- #
# Construction
# --------------------------------------------------------------------------- #


def build_assistant(
    settings: AISettings,
    connectors: ConnectorRegistry,
    *,
    master_key: str = "",
    state: Callable[[], Any] | None = None,
) -> AiAssistant | None:
    """Build an :class:`AiAssistant` from settings + the connector registry.

    Returns ``None`` when AI is disabled. When enabled but no API key is set, the
    assistant is still returned (so the chat endpoint exists) but its calls fail
    fast with a clear error.

    *master_key*: when settings.api_key is ENC:-encrypted (Settings UI save encrypts
    with the install's master key), decrypt before instantiating AsyncAnthropic.
    *state*: ``() -> app.state`` — adds the instance tools (describe_instance, the
    playbooks), which read the live state at call time.
    """
    if not settings.enabled:
        return None

    client = None
    api_key = settings.api_key
    if api_key.startswith("ENC:"):
        import logging
        _log = logging.getLogger("liberty.ai.assistant")
        if not master_key:
            _log.warning("ai.assistant: api_key is ENC:-encrypted but no master_key configured — disabling client")
            api_key = ""
        else:
            from liberty.crypto import decrypt
            try:
                api_key = decrypt(api_key, master_key)
            except Exception as exc:  # noqa: BLE001
                _log.warning("ai.assistant: api_key decrypt failed (%s) — disabling client", exc)
                api_key = ""

    if api_key:
        from anthropic import AsyncAnthropic  # imported lazily so tests can run without it
        client = AsyncAnthropic(api_key=api_key, timeout=settings.request_timeout)

    from liberty.protected import protected_pools

    registry = ToolRegistry()
    if settings.connector_tools:
        registry.add(*build_connector_tools(
            connectors,
            allowed=settings.allowed_connectors or None,
            include_api=settings.api_tool,
            include_api_writes=settings.write_tools,
            max_rows=settings.sql_max_rows,
            screens=(lambda: getattr(state(), "screens", None)) if state is not None else None,
            hide_sensitive=(lambda: hides_sensitive(state())) if state is not None else None,
        ))
    if settings.scaffold_tools:
        registry.add(*build_scaffold_tools(
            connectors,
            allowed=settings.allowed_connectors or None,
            protected=(lambda: protected_pools(state())) if state is not None else None,
            settings=(lambda: getattr(state(), "settings", None)) if state is not None else None,
            state=state,
        ))
    if state is not None:
        registry.add(*build_instance_tools(state, allowed=settings.allowed_connectors or None))
        if settings.explorer_tools:
            registry.add(*build_explorer_tools(state, allowed=settings.allowed_connectors or None))
        if settings.ops_tools:
            registry.add(*build_ops_tools(state))
        if settings.write_tools:
            # api_run (an endpoint that changes data) goes with the write tools, as screen_write does: a card the
            # user applies, the endpoint's own api: permission — list_connectors then lists the API endpoints too
            registry.add(*build_write_tools(state, include_api=True))
        if settings.app_tools:
            # read at call time: a reload of ai.toml is seen without rebuilding the assistant
            registry.provider = app_tools_provider(state, allowed=settings.allowed_connectors or None)
    return AiAssistant(settings, client=client, tools=registry)
