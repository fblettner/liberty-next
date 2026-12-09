"""A list of rows an endpoint repeats (a ``rows`` parameter, ``{{#NAME}}…{{/NAME}}`` in a JSON body): a JD Edwards
form's grid filled with one row per item of a service's list input."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from liberty.connectors.api import ApiParamError, rows_of, substitute_json
from liberty.screens.actions import resolve_binds

BODY = ('{"token": "{{session}}", "grid": [{{#ROWS}}{"amount": "{{AG}}", "remark": "{{RMK}}", "unit": "{{MCU}}"}{{/ROWS}}], '
        '"customer": "{{AN8}}"}')


def test_a_block_is_written_once_per_row() -> None:
    rows = [{"AG": "120.00", "RMK": 'VAT 20% "standard"'}, {"AG": "10.55", "RMK": "VAT 5.5%"}]
    body = json.loads(substitute_json(BODY, {"ROWS": rows, "AN8": "4242", "MCU": "D30", "session": "tok"}))
    # each row's fields inside its copy, the other parameters too (MCU); a quote in a value stays in its string
    assert body == {"token": "tok", "customer": "4242", "grid": [{"amount": "120.00", "remark": 'VAT 20% "standard"', "unit": "D30"},
                                                                  {"amount": "10.55", "remark": "VAT 5.5%", "unit": "D30"}]}
    # no row: an empty array; a value holding a placeholder is not filled again (never the session's token)
    assert json.loads(substitute_json(BODY, {"ROWS": [], "AN8": "1"}))["grid"] == []
    leaked = json.loads(substitute_json(BODY, {"ROWS": [{"AG": "1", "RMK": "{{session}}"}], "session": "tok", "AN8": "1", "MCU": ""}))
    assert leaked["grid"][0]["remark"] == "{{session}}"
    # a field a row does not give: blank, never the placeholder's text
    assert json.loads(substitute_json(BODY, {"ROWS": [{"AG": "1"}], "AN8": "1", "MCU": "D30"}))["grid"] == [{"amount": "1", "remark": "", "unit": "D30"}]


def test_a_rows_parameter_takes_a_list_or_its_json() -> None:
    assert rows_of("ROWS", [{"AG": "1"}]) == [{"AG": "1"}]
    assert rows_of("ROWS", '[{"AG": "1"}]') == [{"AG": "1"}]
    assert rows_of("ROWS", "") == [] and rows_of("ROWS", None) == []
    with pytest.raises(ApiParamError, match="list of rows"):
        rows_of("ROWS", "[1, 2]")
    with pytest.raises(ApiParamError, match="not a list of rows"):
        rows_of("ROWS", "{broken")


def test_a_step_passes_a_list_input_as_it_is() -> None:
    """A service's list input bound to an endpoint's parameter reaches it as a list (not its text)."""
    deps = SimpleNamespace(inputs={}, display=None, ctx=None)
    binds = [SimpleNamespace(param="PAY_ITEMS", value=None, source="INPUT.PAY_ITEMS", default=None),
             SimpleNamespace(param="AN8", value=None, source="INPUT.AN8", default=None),
             SimpleNamespace(param="NONE", value=None, source="INPUT.EMPTY", default=None)]
    chain = {"INPUT": {"PAY_ITEMS": [{"AG": "1"}], "AN8": 4242, "EMPTY": []}}
    out = resolve_binds(binds, chain, {}, deps)
    assert out == {"PAY_ITEMS": [{"AG": "1"}], "AN8": "4242"}


def test_the_first_row_and_the_others_written_apart() -> None:
    """A grid whose first row is there already: the first row changed, the others added."""
    body = ('{"update": [{{#ROWS:first}}{"row": 0, "account": "{{ANI}}"}{{/ROWS:first}}], '
            '"insert": [{{#ROWS:rest}}{"account": "{{ANI}}"}{{/ROWS:rest}}]}')
    rows = [{"ANI": "D30.5010"}, {"ANI": "D30.5020"}, {"ANI": "D30.5030"}]
    assert json.loads(substitute_json(body, {"ROWS": rows})) == {"update": [{"row": 0, "account": "D30.5010"}],
                                                                  "insert": [{"account": "D30.5020"}, {"account": "D30.5030"}]}
    assert json.loads(substitute_json(body, {"ROWS": rows[:1]})) == {"update": [{"row": 0, "account": "D30.5010"}], "insert": []}
