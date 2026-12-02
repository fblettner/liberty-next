"""The ``ask_assistant`` action — a screen's row-menu entry that opens the chat on a question built from the row:
its shape, its texts per language, who is offered it, and what the server's run of the action does with it."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import TypeAdapter, ValidationError

from liberty.auth.principal import Principal
from liberty.screens.actions import ChainDeps, outline, run_chain
from liberty.screens.config import Action, AskAssistantAction, parse_screens
from liberty.screens.save import WriteContext
from liberty.web.screens import action_permissions, assistant_offered, localize_actions, offered_actions

ASK = {"id": "why", "type": "ask_assistant", "label": "Ask the assistant", "l": {"fr": "Demander à l’assistant"},
       "question": "Help me understand this error: rule {RULE}, message {MESSAGE}, document {DOC} {DCT}",
       "question_l": {"fr": "Aide-moi à comprendre cette erreur : règle {RULE}, message {MESSAGE}, document {DOC} {DCT}"}}


def test_the_shape_and_its_defaults() -> None:
    a = TypeAdapter(Action).validate_python({"id": "why", "type": "ask_assistant", "question": "Why {RULE}?"})
    assert isinstance(a, AskAssistantAction) and a.send is True and a.question_l == {} and a.stop_on_error is True
    assert TypeAdapter(Action).validate_python({**ASK, "send": False}).send is False
    with pytest.raises(ValidationError, match="question is empty"):
        AskAssistantAction(id="x", question="  ")
    with pytest.raises(ValidationError):                       # a question is required
        AskAssistantAction(id="x")  # type: ignore[call-arg]
    with pytest.raises(ValidationError):                       # no prompt of its own (a chain's prompt feeds it: {INPUT.x})
        AskAssistantAction(id="x", question="q", prompt_fields=[])  # type: ignore[call-arg]


def test_it_sits_on_a_screens_row_menu_and_in_a_chain() -> None:
    file = parse_screens({"screens": {"app": {"errors": {"read_query": "errors_get", "row_menu": [
        ASK,
        {"id": "explain", "type": "chain", "steps": [
            {"id": "read", "type": "call_plugin", "callable": "app.errors:j_detail", "bind_result": True},
            {"id": "ask", "type": "ask_assistant", "question": "Explain {read.first_row.TEXT}", "send": False}]}]}}}})
    menu = file.screens["app"]["errors"].row_menu
    assert [a.type for a in menu] == ["ask_assistant", "chain"] and menu[1].steps[1].send is False
    assert menu[0].question_l["fr"].startswith("Aide-moi")


def test_the_question_is_said_in_the_readers_language() -> None:
    fr = localize_actions([ASK], "fr")[0]
    assert fr["label"] == "Demander à l’assistant" and fr["question"].startswith("Aide-moi") and "question_l" not in fr
    en = localize_actions([ASK], "de")[0]                      # a language without a text: the record's own
    assert en["question"].startswith("Help me") and en["label"] == "Ask the assistant"
    nested = localize_actions([{"id": "c", "type": "chain", "steps": [ASK]}], "fr")[0]
    assert nested["steps"][0]["question"].startswith("Aide-moi")


def test_it_is_offered_only_to_who_may_chat_and_when_the_assistant_is_on() -> None:
    menu = [{"id": "open", "type": "navigate", "screen": "other"}, ASK,
            {"id": "c", "type": "chain", "steps": [{"id": "n", "type": "notify", "message": "m"}, ASK]}]
    assert action_permissions(ASK) == {"ai:chat"} and action_permissions(menu[2]) == {"ai:chat"}

    def ids(*permissions: str, superuser: bool = False, assistant: bool = True) -> list[str]:
        who = Principal(id="1", username="u", permissions=tuple(permissions), is_superuser=superuser)
        return [a["id"] for a in offered_actions(menu, who, assistant=assistant)]

    assert ids() == ["open"]                                   # who may not chat: neither the entry nor a chain asking
    assert ids("ai:chat") == ["open", "why", "c"]
    assert ids("ai:*") == ["open", "why", "c"]
    assert ids("ai:chat", assistant=False) == ["open"]         # the assistant off: nobody is offered it
    assert ids(superuser=True, assistant=False) == ["open"]
    assert [a["id"] for a in offered_actions(menu, None, assistant=False)] == ["open"]
    assert offered_actions(menu, None) == menu                 # no caller known, the assistant on: everything


def test_the_assistant_is_on_when_it_can_call_the_model() -> None:
    assert assistant_offered(SimpleNamespace(ai=None)) is False             # [ai] enabled = false
    assert assistant_offered(SimpleNamespace()) is False
    assert assistant_offered(SimpleNamespace(ai=SimpleNamespace(available=False))) is False   # no API key
    assert assistant_offered(SimpleNamespace(ai=SimpleNamespace(available=True))) is True


def _deps() -> ChainDeps:
    who = Principal(id="1", username="writer", permissions=("*",))
    ctx = WriteContext(connectors=None, screens=None, principal=who, state=SimpleNamespace(actions=None))
    return ChainDeps(ctx=ctx, default_connector="app")


async def test_the_servers_run_says_it_is_for_the_browser_and_ends_there() -> None:
    steps = TypeAdapter(list[Action]).validate_python([
        {"id": "n", "type": "notify", "message": "Asking about {DOC}"},
        ASK,
        {"id": "after", "type": "run_query", "query": "never_run"},            # not reached: the chain ends at the question
    ])
    row = {"RULE": "R12", "MESSAGE": "Missing tax", "DOC": "9012", "DCT": "RI"}
    out = await run_chain(steps, row, _deps())
    assert out.ok is True and out.error is None and out.ran == [] and out.messages == ["Asking about 9012"]
    assert out.skipped == ["Ask the assistant: only in the browser — the screen would ask the assistant: "
                           "Help me understand this error: rule R12, message Missing tax, document 9012 RI"]
    # what the assistant reads of the action before it runs it: nothing done on the server, a browser step
    assert outline(steps[1:2], None) == {"browser": [f"ask_assistant {ASK['question']}"]}
