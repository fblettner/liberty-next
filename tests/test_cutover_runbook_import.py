"""A filled Excel runbook read back against its plan (:mod:`liberty.cutover.runbook_import`)."""

from __future__ import annotations

import io
from datetime import datetime, time, timedelta

import pytest
from openpyxl import Workbook, load_workbook

from liberty.cutover import engine as e
from liberty.cutover.runbook import runbook_xlsx
from liberty.cutover.runbook_import import _minutes, changes, check_app, other_plan, read_runbook, stored_values

PHASES = [{"label": "Preparation", "fr": "Préparation", "when": "before"},
          {"label": "Cut-off", "fr": "Arrêté", "when": "window"}]


def _task(code: str, phase: int, section: str, title: str, **kw) -> dict:
    return {"id": int(code.replace(".", "")), "code": code, "phase": phase, "seq": int(code.replace(".", "")), "section": section,
            "section_fr": f"{section} (fr)", "title": title, "title_fr": f"{title} (fr)", "team": "Data", "owner": None, "kind": "manual",
            "minutes": 0, "after": "", "status": "todo", "comments": None, "due": None, "started_at": None, "finished_at": None,
            "application": None, "referent": None, "contributors": None, "entity": None, "file": None, **kw}


def _data() -> dict:
    plan = {"id": 7, "app": "erp", "name": "ACME Go-live", "t0": "2026-10-02T16:00:00Z", "end_by": "2026-10-03T16:00:00Z", "phases": PHASES}
    tasks = [
        _task("1.1.01", 0, "Project", "Fix the date", owner="Anna", referent="BPO", status="done",
              started_at="2026-08-30T08:00:00Z", finished_at="2026-08-30T10:30:00Z", file="Setup.xlsx (https://x.org/Setup.xlsx)"),
        _task("1.1.02", 0, "Project", "Name the owners", owner="Bob"),
        _task("2.1.01", 1, "Stop", "Stop the interfaces", owner="Anna", minutes=60, kind="check", comments="check the logs"),
        _task("2.1.02", 1, "Stop", "Back up", minutes=90, after="2.1.01", contributors="Anna, Bob"),
    ]
    sc = e.schedule(e.when(plan["t0"]), e.when(plan["end_by"]), PHASES, tasks)
    for t in tasks:
        t["timeline"] = sc["tasks"].get(t["code"])
    return {"plan": plan, "tasks": tasks, "summary": sc["summary"]}


def _edit(body: bytes, fn) -> bytes:
    """The workbook as Excel would give it back once someone typed in it."""
    wb = load_workbook(io.BytesIO(body))
    ws = wb["Runbook"]
    head = {c.value: c.column for c in ws[4]}
    rows = {ws.cell(row=r, column=1).value: r for r in range(5, ws.max_row + 1)}
    fn(ws, head, rows)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def test_a_runbook_read_back_unchanged_changes_nothing() -> None:
    d = _data()
    for lang in ("en", "fr"):
        meta, rows = read_runbook(runbook_xlsx(d, lang=lang, tz="Europe/Paris"))
        assert (meta["format"], meta["app"], meta["plan"], meta["name"], meta["lang"], meta["tz"]) == (
            "liberty-cutover-runbook", "erp", 7, "ACME Go-live", lang, "Europe/Paris")
        assert [r["code"] for r in rows] == ["1.1.01", "1.1.02", "2.1.01", "2.1.02"]           # the banners left out
        result = changes(d["tasks"], rows, meta)
        assert result["changes"] == [] and result["problems"] == [] and result["rows"] == 4


def test_what_was_typed_in_excel_comes_back_as_changes() -> None:
    d = _data()

    def fill(ws, head, rows) -> None:
        r = rows["1.1.02"]
        ws.cell(row=r, column=head["Statut"], value="Faite")                                  # a French label
        ws.cell(row=r, column=head["Commencée"], value=datetime(2026, 10, 2, 18, 0))          # Paris time
        ws.cell(row=r, column=head["Terminée"], value="02/10/2026 19:15")                     # typed as text
        ws.cell(row=r, column=head["Responsable"], value="Chloé")
        ws.cell(row=rows["2.1.02"], column=head["Durée"], value="1:45")
        ws.cell(row=rows["2.1.01"], column=head["Commentaires"]).value = None                 # cleared
        ws.cell(row=rows["2.1.01"], column=head["Statut"], value="Finie")                     # not in the list
        ws.cell(row=ws.max_row + 1, column=1, value="9.9.99").offset(column=1).value = "A task added in Excel"
        ws.cell(row=ws.max_row + 1, column=2, value="A line without a code")

    meta, rows = read_runbook(_edit(runbook_xlsx(d, lang="fr", tz="Europe/Paris"), fill))
    result = changes(d["tasks"], rows, meta)
    got = {(c["code"], c["field"]): (c["before"], c["after"]) for c in result["changes"]}
    assert got == {
        ("1.1.02", "status"): ("todo", "done"),
        ("1.1.02", "started_at"): (None, "2026-10-02T16:00:00Z"),
        ("1.1.02", "finished_at"): (None, "2026-10-02T17:15:00Z"),
        ("1.1.02", "owner"): ("Bob", "Chloé"),
        ("2.1.01", "comments"): ("check the logs", None),
        ("2.1.02", "minutes"): (90, 105),
    }
    assert next(c for c in result["changes"] if c["code"] == "1.1.02")["title"] == "Name the owners"
    kinds = {(p["kind"], p["code"], p["blocking"]) for p in result["problems"]}
    assert kinds == {("status", "2.1.01", True), ("unknown_code", "9.9.99", False)}
    assert next(p for p in result["problems"] if p["kind"] == "status")["value"] == "Finie"
    assert (result["blocking"], result["ignored"], result["tasks"], result["unknown"]) == (1, 1, 3, ["9.9.99"])


def test_bad_dates_and_durations_a_code_twice_block() -> None:
    d = _data()

    def fill(ws, head, rows) -> None:
        ws.cell(row=rows["1.1.02"], column=head["Started"], value="tomorrow")
        ws.cell(row=rows["2.1.02"], column=head["Duration"], value="long")
        ws.cell(row=ws.max_row + 1, column=1, value="1.1.01").offset(column=1).value = "Again"
        ws.cell(row=rows["1.1.01"], column=head["Status"]).value = None                       # blank: to do

    meta, rows = read_runbook(_edit(runbook_xlsx(d, lang="en", tz="UTC"), fill))
    result = changes(d["tasks"], rows, meta)
    assert sorted((p["kind"], p["code"]) for p in result["problems"]) == [("date", "1.1.02"), ("duplicate", "1.1.01"), ("duration", "2.1.02")]
    assert result["blocking"] == 3
    assert ("1.1.01", "status", "todo") in {(c["code"], c["field"], c["after"]) for c in result["changes"]}


def test_columns_found_by_header_or_by_the_marker() -> None:
    d = _data()

    def renamed(ws, head, rows) -> None:                    # a header reworded: found where the marker says it was
        ws.cell(row=4, column=head["Owner"], value="Who")
        ws.cell(row=rows["1.1.02"], column=head["Owner"], value="Dan")

    meta, rows = read_runbook(_edit(runbook_xlsx(d, lang="en"), renamed))
    assert [(c["field"], c["after"]) for c in changes(d["tasks"], rows, meta)["changes"]] == [("owner", "Dan")]

    def moved(ws, head, rows) -> None:                      # a column inserted, another removed: found by their headers
        ws.delete_cols(head["Owner"])
        ws.insert_cols(2)
        ws.cell(row=4, column=2, value="My notes")
        ws.cell(row=rows["1.1.02"], column=2, value="not read")
        ws.cell(row=rows["1.1.02"], column=head["Status"], value="In progress")      # Status: -1 deleted +1 inserted

    meta, rows = read_runbook(_edit(runbook_xlsx(d, lang="en"), moved))
    assert "owner" not in meta["columns"]
    result = changes(d["tasks"], rows, meta)
    assert [(c["code"], c["field"], c["after"]) for c in result["changes"]] == [("1.1.02", "status", "in_progress")]   # owner left as it is


def test_a_file_that_is_not_a_runbook_is_refused() -> None:
    wb = Workbook()
    wb.active["A1"] = "Code"
    out = io.BytesIO()
    wb.save(out)
    for body in (out.getvalue(), b"not a workbook"):
        with pytest.raises(ValueError, match="not a Liberty cutover runbook"):
            read_runbook(body)

    def newer(ws, head, rows) -> None:
        ws.parent["Lists"]["D2"] = 2

    with pytest.raises(ValueError, match="newer Liberty"):
        read_runbook(_edit(runbook_xlsx(_data(), lang="en"), newer))


def test_another_application_is_refused_another_plan_said() -> None:
    meta = {"app": "erp", "plan": 7}
    check_app(meta, "erp")
    with pytest.raises(ValueError, match="application erp, not of crm"):
        check_app(meta, "crm")
    assert other_plan(meta, 7) is False and other_plan(meta, 8) is True and other_plan({"plan": None}, 8) is False


def test_durations_and_stored_values() -> None:
    assert _minutes(timedelta(hours=1, minutes=30)) == 90 and _minutes(0.0625) == 90 and _minutes(time(1, 30)) == 90
    assert _minutes("1 h 30") == 90 and _minutes("2h") == 120 and _minutes("45") == 45 and _minutes(None) == 0
    with pytest.raises(ValueError):
        _minutes("-1:00")
    v = stored_values({"status": "done", "started_at": "2026-10-02T16:00:00Z", "minutes": 105, "owner": "x" * 300, "comments": "  "})
    assert v["started_at"] == datetime.fromisoformat("2026-10-02T16:00:00+00:00") and v["minutes"] == 105
    assert len(v["owner"]) == 128 and v["comments"] is None
    with pytest.raises(ValueError):
        stored_values({"status": "finished"})
