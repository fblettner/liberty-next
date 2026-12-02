"""A screen's shared views as ways of reading the list: a name per language, the parameters a view sets, and the
switch that offers them above the grid (``Screen.views_switch``)."""

from __future__ import annotations

from liberty.connectors.dictionary import DictionaryFile
from liberty.screens.config import Screen
from liberty.web.screens import _full_view


def _screen() -> Screen:
    return Screen.model_validate({
        "id": "events", "read_query": "events", "views_switch": True,
        "views": [
            {"name": "Events", "default": True, "l": {"fr": "Événements"}, "params": {"WHOLE": ""}},
            {"name": "By invoice", "group_by": ["INVOICE"], "params": {"WHOLE": "true"}},
        ],
    })


def test_a_view_sets_parameters_and_the_screen_offers_a_switch() -> None:
    s = _screen()
    assert s.views_switch is True
    assert s.views[1].params == {"WHOLE": "true"}
    assert s.views[0].l == {"fr": "Événements"}
    assert Screen.model_validate({"id": "x", "read_query": "x"}).views_switch is False


def test_a_view_is_named_in_the_readers_language_and_keeps_its_name() -> None:
    body = _full_view(_screen(), app="app", language="fr", dictionary=DictionaryFile())
    first, second = body["views"]
    assert first["name"] == "Events" and first["label"] == "Événements" and "l" not in first
    assert second["label"] == "By invoice"                     # no French given: its name
    assert second["params"] == {"WHOLE": "true"}
    assert body["views_switch"] is True
    en = _full_view(_screen(), app="app", language="en", dictionary=DictionaryFile())
    assert en["views"][0]["label"] == "Events"
