from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from liberty.ai.assistant import AiAssistant
from liberty.ai.tools import ToolRegistry, tool
from liberty.config import AISettings


# --------------------------------------------------------------------------- #
# minimal fakes for the Anthropic streaming API
# --------------------------------------------------------------------------- #


def _text_delta(t: str):
    return SimpleNamespace(type="content_block_delta", delta=SimpleNamespace(type="text_delta", text=t))


def _thinking_delta(t: str):
    return SimpleNamespace(type="content_block_delta", delta=SimpleNamespace(type="thinking_delta", thinking=t))


def _text_block(t: str):
    return SimpleNamespace(type="text", text=t)


def _tool_block(block_id: str, name: str, payload: dict[str, Any]):
    return SimpleNamespace(type="tool_use", id=block_id, name=name, input=payload)


def _usage(i: int = 10, o: int = 5):
    return SimpleNamespace(input_tokens=i, output_tokens=o, cache_read_input_tokens=0, cache_creation_input_tokens=0)


def _msg(content: list, stop_reason: str):
    return SimpleNamespace(content=content, stop_reason=stop_reason, usage=_usage())


class _FakeStream:
    def __init__(self, events: list, final):
        self._events, self._final = events, final

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    def __aiter__(self):
        async def gen():
            for e in self._events:
                yield e

        return gen()

    async def get_final_message(self):
        if self._final is None:
            raise RuntimeError("stream broke")
        return self._final


class _FakeMessages:
    def __init__(self, turns: list, raise_on: int | None = None):
        self._turns = list(turns)
        self._i = 0
        self._raise_on = raise_on
        self.calls: list[dict] = []

    def stream(self, **kwargs):
        if self._raise_on is not None and self._i == self._raise_on:
            self._i += 1
            raise RuntimeError("connection reset")
        self.calls.append(kwargs)
        turn = self._turns[self._i] if self._i < len(self._turns) else self._turns[-1]
        self._i += 1
        return _FakeStream(*turn)


class FakeAnthropic:
    def __init__(self, turns: list, raise_on: int | None = None):
        self.messages = _FakeMessages(turns, raise_on)

    async def close(self):
        pass


def _assistant(turns, *, tools: ToolRegistry | None = None, raise_on=None, **settings_kw) -> AiAssistant:
    return AiAssistant(
        AISettings(api_key="x", model="claude-opus-4-7", **settings_kw),
        client=FakeAnthropic(turns, raise_on=raise_on),
        tools=tools or ToolRegistry(),
    )


async def _collect(assistant: AiAssistant, messages=None):
    return [e async for e in assistant.chat(messages or [{"role": "user", "content": "hi"}])]


# --------------------------------------------------------------------------- #
# tests
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_plain_text_response() -> None:
    a = _assistant([([_text_delta("Hello "), _text_delta("world")], _msg([_text_block("Hello world")], "end_turn"))])
    events = await _collect(a)
    assert [e.type for e in events] == ["token", "token", "done"]
    assert [e.text for e in events[:2]] == ["Hello ", "world"]
    assert events[-1].stop_reason == "end_turn"
    assert events[-1].usage == {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}


@pytest.mark.asyncio
async def test_thinking_deltas_surface() -> None:
    a = _assistant([([_thinking_delta("hmm "), _text_delta("answer")], _msg([_text_block("answer")], "end_turn"))])
    events = await _collect(a)
    assert [e.type for e in events] == ["thinking", "token", "done"]


@pytest.mark.asyncio
async def test_tool_use_round_trip() -> None:
    @tool
    def echo(text: str) -> dict:
        return {"echoed": text}

    a = _assistant(
        [
            ([], _msg([_tool_block("tu1", "echo", {"text": "hi"})], "tool_use")),
            ([_text_delta("ok")], _msg([_text_block("ok")], "end_turn")),
        ],
        tools=ToolRegistry().add(echo),
    )
    events = await _collect(a)
    assert [e.type for e in events] == ["tool_call", "tool_result", "token", "done"]
    assert events[0].name == "echo" and events[0].input == {"text": "hi"}
    assert events[1].ok is True and "echoed" in events[1].summary
    # the loop ran two turns
    assert a._client.messages._i == 2


@pytest.mark.asyncio
async def test_a_reload_during_a_turn_hands_it_over_and_closes_the_old_client_at_its_end() -> None:
    """Applying a card reloads the configuration while the turn that proposed it still runs: the reload
    builds a new assistant and closes the old one. The turn goes on with the new one (its client, its
    tools); the old client is closed only when the turn ends — it was closed under it ("Cannot send a
    request, as the client has been closed")."""
    closed: list[str] = []
    new_turns = [([_text_delta("done")], _msg([_text_block("done")], "end_turn"))]
    holder: dict = {}

    @tool
    async def apply_card() -> dict:
        """What the apply route does: rebuild_runtime → a new assistant, the old one handed over and closed."""
        old = holder["a"]
        new = _assistant(new_turns, tools=ToolRegistry().add(apply_card))
        new._client.close = lambda: _note(closed, "new")
        old.hand_over(new)
        await old.aclose()
        assert closed == []                      # the turn still uses it: not closed yet
        holder["b"] = new
        return {"applied": True}

    a = _assistant([([], _msg([_tool_block("tu1", "apply_card", {})], "tool_use"))], tools=ToolRegistry().add(apply_card))
    a._client.close = lambda: _note(closed, "old")
    holder["a"] = a
    old_client = a._client
    events = await _collect(a)
    assert [e.type for e in events] == ["tool_call", "tool_result", "token", "done"] and events[2].text == "done"
    assert len(old_client.messages.calls) == 1                            # the old client served the first round only
    assert len(holder["b"]._client.messages.calls) == 1                   # the next round went to the new one
    assert closed == ["old"]                                                # closed when the turn ended; the new one kept
    assert a._client is None and holder["b"]._client is not None


async def _note(closed: list[str], name: str) -> None:
    closed.append(name)


@pytest.mark.asyncio
async def test_closing_an_idle_assistant_is_at_once() -> None:
    a = _assistant([([], _msg([_text_block("x")], "end_turn"))])
    closed: list[str] = []
    a._client.close = lambda: _note(closed, "a")
    await a.aclose()
    assert closed == ["a"] and a._client is None


@pytest.mark.asyncio
async def test_tool_error_is_reported_then_loop_continues() -> None:
    @tool
    def boom() -> str:
        raise RuntimeError("nope")

    a = _assistant(
        [
            ([], _msg([_tool_block("tu1", "boom", {})], "tool_use")),
            ([_text_delta("recovered")], _msg([_text_block("recovered")], "end_turn")),
        ],
        tools=ToolRegistry().add(boom),
    )
    events = await _collect(a)
    assert [e.type for e in events] == ["tool_call", "tool_result", "token", "done"]
    assert events[1].ok is False and "RuntimeError" in events[1].summary


@pytest.mark.asyncio
async def test_unknown_tool_call() -> None:
    a = _assistant(
        [
            ([], _msg([_tool_block("tu1", "ghost", {})], "tool_use")),
            ([_text_delta("done")], _msg([_text_block("done")], "end_turn")),
        ]
    )
    events = await _collect(a)
    assert [e.type for e in events] == ["tool_call", "tool_result", "token", "done"]
    assert events[1].ok is False and "unknown tool" in events[1].summary


@pytest.mark.asyncio
async def test_max_iterations_cap() -> None:
    @tool
    def loop_tool() -> str:
        return "again"

    a = _assistant(
        [([], _msg([_tool_block("t", "loop_tool", {})], "tool_use"))],  # always tool_use
        tools=ToolRegistry().add(loop_tool),
        max_iterations=2,
    )
    events = await _collect(a)
    assert events[-1].type == "error" and "iteration" in events[-1].message
    # max_iterations rounds, then one closing request without tools — which found nothing to say here
    assert a._client.messages._i == 3
    assert a._client.messages.calls[-1]["tool_choice"] == {"type": "none"} and "tool_choice" not in a._client.messages.calls[0]


@pytest.mark.asyncio
async def test_the_round_limit_ends_on_an_answer_not_on_nothing() -> None:
    """The rounds are used up: one more request, tools off, says where the work stands — the
    user gets an answer for what the rounds cost (it ended on "(no response)")."""
    @tool
    def loop_tool() -> str:
        return "again"

    again = ([], _msg([_tool_block("t", "loop_tool", {})], "tool_use"))
    closing = ([_text_delta("Done so far: A. "), _text_delta("Left: B.")], _msg([_text_block("Done so far: A. Left: B.")], "end_turn"))
    a = _assistant([again, again, closing], tools=ToolRegistry().add(loop_tool), max_iterations=2)
    events = await _collect(a)
    assert [e.type for e in events][-3:] == ["token", "token", "done"] and events[-1].stop_reason == "tool_cap"
    last = a._client.messages.calls[-1]
    assert last["tool_choice"] == {"type": "none"}
    # the closing instruction rides after the last tool results, in the same user message
    tail = last["messages"][-1]
    assert tail["role"] == "user" and tail["content"][0]["type"] == "tool_result" and "tool rounds" in tail["content"][-1]["text"]


@pytest.mark.asyncio
async def test_pause_turn_resumes() -> None:
    a = _assistant(
        [
            ([], _msg([], "pause_turn")),  # server tool hit its cap → re-send
            ([_text_delta("finally")], _msg([_text_block("finally")], "end_turn")),
        ]
    )
    events = await _collect(a)
    assert [e.type for e in events] == ["token", "done"]
    assert a._client.messages._i == 2


@pytest.mark.asyncio
async def test_no_client_yields_error() -> None:
    a = AiAssistant(AISettings(api_key=""), client=None)
    events = await _collect(a)
    assert len(events) == 1 and events[0].type == "error" and "not configured" in events[0].message


@pytest.mark.asyncio
async def test_api_error_during_stream() -> None:
    a = _assistant([([], _msg([_text_block("x")], "end_turn"))], raise_on=0)
    events = await _collect(a)
    assert events[-1].type == "error" and "Anthropic request failed" in events[-1].message


@pytest.mark.asyncio
async def test_api_error_getting_final_message() -> None:
    a = _assistant([([_text_delta("partial")], None)])  # final=None → get_final_message raises
    events = await _collect(a)
    assert [e.type for e in events] == ["token", "error"]
    assert "Anthropic request failed" in events[-1].message


class _CutStream(_FakeStream):
    """A stream whose connection drops after *after* events (httpx.ReadError carries no text)."""

    def __init__(self, events: list, final, after: int):
        super().__init__(events, final)
        self._after = after

    def __aiter__(self):
        import httpx

        async def gen():
            for i, e in enumerate(self._events):
                if i == self._after:
                    raise httpx.ReadError("")
                yield e
            if self._after >= len(self._events):
                raise httpx.ReadError("")

        return gen()


@pytest.mark.asyncio
async def test_a_stream_cut_before_any_text_is_asked_again(monkeypatch) -> None:
    import liberty.ai.assistant as mod

    monkeypatch.setattr(mod, "STREAM_RETRY_DELAYS", (0.0, 0.0))
    good = ([_text_delta("Done.")], _msg([_text_block("Done.")], "end_turn"))
    a = _assistant([good])
    real = a._client.messages.stream
    cuts = iter([_CutStream([], None, 0)])                       # the first attempt is cut, the second answers

    def stream(**kw):
        nxt = next(cuts, None)
        return nxt if nxt is not None else real(**kw)

    a._client.messages.stream = stream
    events = await _collect(a)
    assert [e.type for e in events] == ["token", "done"] and events[0].text == "Done."


@pytest.mark.asyncio
async def test_a_stream_cut_that_persists_says_so_in_words(monkeypatch) -> None:
    import liberty.ai.assistant as mod

    monkeypatch.setattr(mod, "STREAM_RETRY_DELAYS", (0.0, 0.0))
    a = _assistant([([], None)])
    a._client.messages.stream = lambda **kw: _CutStream([], None, 0)
    events = await _collect(a)
    assert [e.type for e in events] == ["error"]
    assert "connection to Anthropic was cut (ReadError)" in events[0].message and "ask again" in events[0].message


class _CloseFails(_FakeStream):
    """The whole answer arrives, then closing the connection fails — httpx does not wrap httpcore's
    errors on close: an ``httpcore.ReadError`` (``SSLWantReadError`` under it) comes out of the ``async with``."""

    async def __aexit__(self, *a):
        import ssl

        import httpcore
        try:
            raise ssl.SSLWantReadError("The operation did not complete (read)")
        except ssl.SSLWantReadError as low:
            raise httpcore.ReadError("") from low


@pytest.mark.asyncio
async def test_a_whole_answer_is_kept_when_closing_the_stream_fails() -> None:
    a = _assistant([([_text_delta("Done.")], _msg([_text_block("Done.")], "end_turn"))])
    a._client.messages.stream = lambda **kw: _CloseFails([_text_delta("Done.")], _msg([_text_block("Done.")], "end_turn"))
    events = await _collect(a)
    assert [e.type for e in events] == ["token", "done"]


@pytest.mark.asyncio
async def test_an_httpcore_cut_before_any_text_is_asked_again(monkeypatch) -> None:
    import httpcore

    import liberty.ai.assistant as mod

    monkeypatch.setattr(mod, "STREAM_RETRY_DELAYS", (0.0, 0.0))
    good = ([_text_delta("Done.")], _msg([_text_block("Done.")], "end_turn"))
    a = _assistant([good])
    real = a._client.messages.stream
    calls = []

    class _Cut(_FakeStream):
        def __aiter__(self):
            async def gen():
                raise httpcore.ReadError("")
                yield  # pragma: no cover

            return gen()

    def stream(**kw):
        calls.append(1)
        return _Cut([], None) if len(calls) == 1 else real(**kw)

    a._client.messages.stream = stream
    events = await _collect(a)
    assert len(calls) == 2 and [e.type for e in events] == ["token", "done"]


def test_the_cause_under_the_sdk_error_is_said() -> None:
    """The SDK's "Connection error." says nothing: what lies under it is named."""
    import httpx

    from liberty.ai.assistant import _request_failed

    try:
        try:
            raise httpx.RemoteProtocolError("Server disconnected without sending a response.")
        except httpx.RemoteProtocolError as low:
            raise httpx.ConnectError("Connection error.") from low
    except httpx.ConnectError as exc:
        said = _request_failed(exc)
    assert "Connection error." in said and "RemoteProtocolError: Server disconnected without sending a response." in said


@pytest.mark.asyncio
async def test_a_stream_cut_after_text_is_not_asked_again(monkeypatch) -> None:
    import liberty.ai.assistant as mod

    monkeypatch.setattr(mod, "STREAM_RETRY_DELAYS", (0.0, 0.0))
    a = _assistant([([], None)])
    calls = []

    def stream(**kw):
        calls.append(1)
        return _CutStream([_text_delta("Half an ans")], None, 1)

    a._client.messages.stream = stream
    events = await _collect(a)
    assert len(calls) == 1 and [e.type for e in events] == ["token", "error"]    # never the same text twice


@pytest.mark.asyncio
async def test_caller_messages_not_mutated() -> None:
    a = _assistant([([], _msg([_text_block("x")], "end_turn"))])
    original = [{"role": "user", "content": "hi"}]
    await _collect(a, original)
    assert original == [{"role": "user", "content": "hi"}]


def test_request_kwargs_shape() -> None:
    a = _assistant([], thinking=True, effort="high", web_fetch_domains=["docs.test"], web_fetch_max_uses=3)
    kw = a._request_kwargs(model=None)
    assert kw["model"] == "claude-opus-4-7"
    assert kw["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert kw["cache_control"] == {"type": "ephemeral"}      # automatic caching of the growing history (the tool rounds)
    assert kw["thinking"] == {"type": "adaptive"}
    assert kw["output_config"] == {"effort": "high"}
    wf = [t for t in kw["tools"] if t.get("name") == "web_fetch"][0]
    assert wf["type"].startswith("web_fetch_") and wf["allowed_domains"] == ["docs.test"] and wf["max_uses"] == 3


def test_request_kwargs_minimal() -> None:
    a = _assistant([])
    kw = a._request_kwargs(model="claude-haiku-4-5")
    assert kw["model"] == "claude-haiku-4-5"
    assert "thinking" not in kw and "output_config" not in kw and "tools" not in kw


def test_effort_skipped_for_haiku() -> None:
    a = _assistant([], effort="high")
    assert "output_config" not in a._request_kwargs(model="claude-haiku-4-5")
    assert a._request_kwargs(model="claude-opus-4-7")["output_config"] == {"effort": "high"}


def test_page_context_is_a_second_uncached_system_block() -> None:
    a = _assistant([])
    # always two blocks: the cached prompt, then an uncached one with today's date (+ the page context)
    plain = a._request_kwargs(model=None)["system"]
    assert len(plain) == 2 and "cache_control" in plain[0] and "cache_control" not in plain[1]
    assert plain[1]["text"].startswith("Today is 20") and "<page_context>" not in plain[1]["text"]
    assert "<page_context>" not in a._request_kwargs(model=None, context="   ")["system"][1]["text"]   # blank → date only
    system = a._request_kwargs(model=None, context="app: shop\nscreen: orders")["system"]
    assert len(system) == 2 and "<page_context>\napp: shop\nscreen: orders\n</page_context>" in system[1]["text"]
    # capped: the browser's text never grows the block past CONTEXT_MAX_CHARS
    from liberty.ai.assistant import CONTEXT_MAX_CHARS
    big = a._request_kwargs(model=None, context="x" * (CONTEXT_MAX_CHARS * 3))["system"][1]["text"]
    body = big.split("<page_context>\n", 1)[1].split("\n</page_context>", 1)[0]
    assert len(body) == CONTEXT_MAX_CHARS and body.endswith("…")


@pytest.mark.asyncio
async def test_page_context_reaches_the_request() -> None:
    a = _assistant([([_text_delta("ok")], _msg([_text_block("ok")], "end_turn"))])
    events = [e async for e in a.chat([{"role": "user", "content": "hi"}], context="screen: f0092")]
    assert events[-1].type == "done"
    sent = a._client.messages.calls[0]["system"]
    assert len(sent) == 2 and "screen: f0092" in sent[1]["text"]


def test_followup_splitter_holds_the_marker_line_back() -> None:
    from liberty.ai.assistant import _FollowupSplitter
    sp = _FollowupSplitter()
    shown = "".join(sp.feed(d) for d in ["Here is the answer.\n", "Done.", "\n>", ">> [\"Next step?\", ", "\"Why?\"]"])
    assert shown == "Here is the answer.\nDone."
    assert sp.finish() == ("", ["Next step?", "Why?"])
    # a line that is not valid JSON comes back as text
    sp = _FollowupSplitter()
    sp.feed("Hello\n>>> not json")
    assert sp.finish() == ("\n>>> not json", [])
    # no marker: a held-back newline is released at the end
    sp = _FollowupSplitter()
    out = sp.feed("Plain reply\n")
    rest, qs = sp.finish()
    assert out + rest == "Plain reply\n" and qs == []
    # a marker at the very start of the reply
    sp = _FollowupSplitter()
    assert sp.feed('>>> ["Only?"]') == "" and sp.finish() == ("", ["Only?"])


@pytest.mark.asyncio
async def test_followups_become_an_event_and_never_a_token() -> None:
    a = _assistant([([_text_delta("The job ran.\n>>"), _text_delta('> ["When is the next run?", "Show the log"]')], _msg([_text_block("x")], "end_turn"))])
    events = await _collect(a)
    assert [e.type for e in events] == ["token", "followups", "done"]
    assert events[0].text == "The job ran." and events[1].data == {"questions": ["When is the next run?", "Show the log"]}
