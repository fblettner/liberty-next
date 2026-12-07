from __future__ import annotations

import pytest

from liberty.config_changes import ChangeError, change_screen, rename_variables

SCREEN = {
    "id": "p4210", "label": "Orders", "connector": "ais", "read_query": "read", "insert_query": "old_add", "update_query": "change",
    "columns": [{"name": "DOCO", "key": True}, {"name": "AN8"}, {"name": "LITM", "disabled": True}, {"name": "OLD"}],
    "dialog": {"tabs": [{"id": "general", "type": "form", "fields": [{"name": "DOCO"}, {"name": "AN8"}, {"name": "LITM"}, {"name": "OLD"}]}]},
}


def test_a_screen_changed_in_part_keeps_the_rest() -> None:
    out = change_screen(SCREEN, set={"insert_query": "new_add", "update_query": None},
                        columns={"litm": {"disabled": None, "disable_on_edit": True}, "UORG": {"label": "Quantity"}},
                        remove_columns=["old"])
    assert out["insert_query"] == "new_add" and "update_query" not in out and out["label"] == "Orders"
    cols = {c["name"]: c for c in out["columns"]}
    assert cols["LITM"] == {"name": "LITM", "disable_on_edit": True}                 # matched without regard to case
    assert cols["UORG"] == {"name": "UORG", "label": "Quantity"} and "OLD" not in cols and cols["DOCO"]["key"]
    assert [f["name"] for f in out["dialog"]["tabs"][0]["fields"]] == ["DOCO", "AN8", "LITM", "UORG"]   # added in the form, removed from it
    assert SCREEN["insert_query"] == "old_add" and len(SCREEN["columns"]) == 4          # the given screen untouched


def test_a_screen_change_refuses_what_it_cannot_do() -> None:
    with pytest.raises(ChangeError, match="'id'"):
        change_screen(SCREEN, set={"id": "other"})
    with pytest.raises(ChangeError, match="use `columns`"):
        change_screen(SCREEN, set={"columns": []})
    with pytest.raises(ChangeError, match="no column 'GHOST'"):
        change_screen(SCREEN, remove_columns=["GHOST"])


ENDPOINT = {
    "name": "add_row", "method": "POST", "path": "/formservice/{{MCU}}", "writable": True,
    "body": '{"ALKY": "{{ALKY}}", "ship": "{{ALKY_2}}", "mcu": "{{MCU}}", "mcu2": "{{MCU_2}}", "keep": "{{ALKY_20}}"}',
    "params": [{"name": "ALKY", "label": "Sold To"}, {"name": "ALKY_2"}, {"name": "MCU", "label": "Branch"}, {"name": "MCU_2", "label": "Branch again"},
               {"name": "ALKY_20"}],
    "source": {"generator": "form", "candidate": "P4210_W4210A", "options": {"x": "{{ALKY}}"}},
}


def test_variables_renamed_everywhere_and_merged() -> None:
    out = rename_variables(ENDPOINT, {"ALKY": "AN8", "ALKY_2": "SHAN", "MCU_2": "MCU"})
    assert out["body"] == '{"ALKY": "{{AN8}}", "ship": "{{SHAN}}", "mcu": "{{MCU}}", "mcu2": "{{MCU}}", "keep": "{{ALKY_20}}"}'
    assert out["path"] == "/formservice/{{MCU}}"
    # one MCU: the variable that had the name keeps its settings; a longer name is not touched
    assert out["params"] == [{"name": "AN8", "label": "Sold To"}, {"name": "SHAN"}, {"name": "MCU", "label": "Branch"}, {"name": "ALKY_20"}]
    assert out["source"] == ENDPOINT["source"] and ENDPOINT["params"][0]["name"] == "ALKY"   # what the generator was asked kept; input untouched


def test_variables_renamed_refuses_unknown_and_bad_names() -> None:
    with pytest.raises(ChangeError, match="no variable 'NOPE'"):
        rename_variables(ENDPOINT, {"NOPE": "X"})
    with pytest.raises(ChangeError, match="not a variable name"):
        rename_variables(ENDPOINT, {"ALKY": "AN 8"})


def test_an_endpoint_changed_adds_changes_merges_and_removes_variables() -> None:
    from liberty.config_changes import change_endpoint, describe_endpoint_change, placeholders

    out = change_endpoint(ENDPOINT, rename={"MCU_2": "MCU"}, params={"LNTY": {"label": "Line type"}, "ALKY": {"label": None, "help": "h"}},
                          remove_params=["ALKY_20"], set={"label": "Add", "path": None})
    assert [p["name"] for p in out["params"]] == ["ALKY", "ALKY_2", "MCU", "LNTY"]
    assert out["params"][0] == {"name": "ALKY", "help": "h"} and out["label"] == "Add" and "path" not in out
    assert '"mcu2": "{{MCU}}"' in out["body"] and ENDPOINT["params"][3]["name"] == "MCU_2"            # the given endpoint untouched
    said = describe_endpoint_change(ENDPOINT, out)
    assert said[:3] == ["variable(s) added: LNTY", "variable(s) removed: MCU_2, ALKY_20", "variable(s) changed: ALKY"]
    assert "body changed" in said and "label set to 'Add'" in said and "path removed" in said
    assert describe_endpoint_change(ENDPOINT, ENDPOINT) == []
    assert placeholders(out) == {"ALKY", "ALKY_2", "MCU", "ALKY_20"}                  # what the body still writes; not the source
    with pytest.raises(ChangeError, match="use `params`"):
        change_endpoint(ENDPOINT, set={"params": []})
    with pytest.raises(ChangeError, match="no variable 'NOPE' to remove"):
        change_endpoint(ENDPOINT, remove_params=["NOPE"])
    with pytest.raises(ChangeError, match="not a variable name"):
        change_endpoint(ENDPOINT, params={"A B": {}})
