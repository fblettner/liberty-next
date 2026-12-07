"""The Excel runbook of a cutover plan (:mod:`liberty.cutover.runbook`)."""

from __future__ import annotations

import io
from datetime import UTC, datetime

from openpyxl import load_workbook

from liberty.cutover import engine as e
from liberty.cutover.runbook import file_link, runbook_name, runbook_xlsx

PHASES = [{"label": "Preparation", "fr": "Préparation", "when": "before"},
          {"label": "Cut-off", "fr": "Arrêté", "when": "window"}]


def _task(code: str, phase: int, section: str, title: str, **kw) -> dict:
    return {"code": code, "phase": phase, "seq": int(code.replace(".", "")), "section": section, "section_fr": f"{section} (fr)",
            "title": title, "title_fr": f"{title} (fr)", "team": "Data", "owner": None, "kind": "manual", "minutes": 0, "after": "",
            "status": "todo", "comments": None, "due": None, "started_at": None, "finished_at": None, **kw}


def _data(t0: str | None = None, end_by: str | None = None) -> dict:
    plan = {"name": "ACME Go-live", "t0": t0, "end_by": end_by, "phases": PHASES, "notes": "Final cutover."}
    tasks = [
        _task("1.1.01", 0, "Project", "Fix the date", owner="Anna", referent="BPO", application="JDE", entity="ALL",
              file="Setup.xlsx (https://example.org/sites/x/Setup.xlsx)", due="2026-09-01T07:00:00Z", status="done",
              started_at="2026-08-30T08:00:00Z", finished_at="2026-08-30T10:30:00Z"),
        _task("1.1.02", 0, "Project", "Name the owners", owner="Bob"),
        _task("2.1.01", 1, "Stop", "Stop the interfaces", owner="Anna", minutes=60, kind="check", status="failed"),
        _task("2.1.02", 1, "Stop", "Back up", minutes=90, after="2.1.01", contributors="Anna, Bob"),
    ]
    sc = e.schedule(e.when(t0), e.when(end_by), PHASES, tasks)
    for t in tasks:
        t["timeline"] = sc["tasks"].get(t["code"])
    resources = [{"name": "anna", "organisation": "ACME", "role": "Key user", "email": "anna@acme.example", "phone": None, "username": "anna"},
                 {"name": "Carl", "organisation": None, "role": None, "email": None, "phone": "+33 1", "username": None}]
    return {"plan": plan, "tasks": tasks, "summary": sc["summary"], "resources": resources}


def _open(body: bytes):
    return load_workbook(io.BytesIO(body))


def _rows(ws) -> list[list]:
    return [[c.value for c in r] for r in ws.iter_rows(min_row=5)]


def test_the_runbook_lists_every_task_under_its_phase_and_section() -> None:
    wb = _open(runbook_xlsx(_data(), lang="en", tz="Europe/Paris", now=datetime(2026, 12, 7, 15, 0, tzinfo=UTC)))
    assert wb.sheetnames == ["Runbook", "Summary", "Resources", "Lists"] and wb["Lists"].sheet_state == "hidden"
    ws = wb["Runbook"]
    assert ws["A1"].value == "ACME Go-live" and "Exported 2026-12-07 16:00 (Europe/Paris)" in ws["A2"].value
    assert [c.value for c in ws[4]][:5] == ["Code", "Task", "Kind", "Team", "Owner"]
    firsts = [r[0] for r in _rows(ws)]
    assert firsts == ["Preparation", "Project", "1.1.01", "1.1.02", "Cut-off", "Stop", "2.1.01", "2.1.02"]
    levels = [ws.row_dimensions[r].outline_level for r in range(5, 13)]
    assert levels == [0, 1, 2, 2, 0, 1, 2, 2]                      # folded to phases (1) or sections (2) in Excel
    assert ws.freeze_panes == "C5" and ws.auto_filter.ref == "A4:T12"
    dv = ws.data_validations.dataValidation[0]
    assert str(dv.sqref) == "O5:O12" and dv.formula1 == "='Lists'!$A$1:$A$6"
    assert [wb["Lists"].cell(row=i, column=1).value for i in range(1, 7)] == ["To do", "In progress", "Done", "To review", "Failed", "Skipped"]
    assert [wb["Lists"].cell(row=i, column=2).value for i in range(1, 7)] == list(e.STATUSES)
    marker = {wb["Lists"].cell(row=i, column=3).value: wb["Lists"].cell(row=i, column=4).value for i in range(1, 11)}
    assert (marker["format"], marker["version"], marker["name"], marker["lang"], marker["tz"], marker["sheet"], marker["header_row"]) == (
        "liberty-cutover-runbook", 1, "ACME Go-live", "en", "Europe/Paris", "Runbook", 4)
    assert marker["columns"].split(",")[:3] == ["code", "title", "kind"] and len(marker["columns"].split(",")) == 20


def test_a_task_row_says_everything_and_the_time_it_took() -> None:
    ws = _open(runbook_xlsx(_data(), lang="en", tz="Europe/Paris"))["Runbook"]
    row = next(r for r in ws.iter_rows(min_row=5) if r[0].value == "1.1.01")
    v = {ws.cell(row=4, column=c.column).value: c for c in row}
    assert (v["Owner"].value, v["Referent"].value, v["Application"].value, v["Entity"].value, v["Status"].value) == ("Anna", "BPO", "JDE", "ALL", "Done")
    assert v["Planned end / due"].value == datetime(2026, 9, 1, 9, 0)            # its due date, in Paris time
    assert v["Started"].value == datetime(2026, 8, 30, 10, 0) and v["Finished"].value == datetime(2026, 8, 30, 12, 30)
    r = row[0].row
    assert v["Took"].value == f'=IF(AND(ISNUMBER(P{r}),ISNUMBER(Q{r})),Q{r}-P{r},"")' and v["Took"].number_format == "[h]:mm"
    assert v["File"].value == "Setup.xlsx" and v["File"].hyperlink.target == "https://example.org/sites/x/Setup.xlsx"


def test_window_times_from_t0_or_as_offsets() -> None:
    ws = _open(runbook_xlsx(_data(), lang="en"))["Runbook"]
    backup = next(r for r in ws.iter_rows(min_row=5) if r[0].value == "2.1.02")
    assert backup[10].value.total_seconds() == 90 * 60                                    # a duration Excel adds up
    assert backup[11].number_format == '"T0+"[h]:mm' and backup[13].value == "Yes"         # on the critical path
    dated = _open(runbook_xlsx(_data("2026-10-02T16:00:00Z", "2026-10-03T16:00:00Z"), lang="en", tz="Europe/Paris"))["Runbook"]
    backup = next(r for r in dated.iter_rows(min_row=5) if r[0].value == "2.1.02")
    assert (backup[11].value, backup[12].value) == (datetime(2026, 10, 2, 19, 0), datetime(2026, 10, 2, 20, 30))


def test_in_french_and_the_summary_counts_on_the_runbook() -> None:
    wb = _open(runbook_xlsx(_data("2026-10-02T16:00:00Z", "2026-10-03T16:00:00Z"), lang="fr", tz="UTC"))
    assert wb.sheetnames == ["Runbook", "Synthèse", "Ressources", "Listes"]
    ws = wb["Runbook"]
    assert [r[0] for r in _rows(ws)][:2] == ["Préparation", "Project (fr)"]
    assert next(r for r in _rows(ws) if r[0] == "1.1.02")[1] == "Name the owners (fr)"
    summary = [[c.value for c in r] for r in wb["Synthèse"].iter_rows()]
    labels = [r[0] for r in summary]
    assert "Tient dans la fin" in labels and "Marge" in labels
    phase = next(r for r in summary if r[0] == "Préparation")
    assert phase[1] == "=COUNTIFS('Runbook'!$O$6:$O$8,\"<>\")" and phase[2] == "=COUNTIFS('Runbook'!$O$6:$O$8,\"Faite\")"
    anna = next(r for r in summary if r[0] == "Anna")
    assert anna[1] == "=COUNTIFS('Runbook'!$E$5:$E$12,\"Anna\",'Runbook'!$O$5:$O$12,\"<>\")"
    assert any(r[0] == "(personne)" for r in summary)                              # the tasks without an owner


def test_the_resources_sheet_lists_the_people_and_their_tasks() -> None:
    """The plan's people after the Summary: their details, their Liberty user, how many tasks name them (a name matched
    whatever its case)."""
    wb = _open(runbook_xlsx(_data(), lang="en"))
    rows = [[c.value for c in r] for r in wb["Resources"].iter_rows()]
    assert rows[0] == ["Name", "Organisation", "Role", "E-mail", "Phone", "Liberty user", "Owner of", "Referent of", "Contributor to"]
    assert rows[1] == ["anna", "ACME", "Key user", "anna@acme.example", None, "anna", 2, 0, 1]
    assert rows[2] == ["Carl", None, None, None, "+33 1", None, 0, 0, 0]
    assert wb["Resources"]["D2"].hyperlink.target == "mailto:anna@acme.example"
    fr = _open(runbook_xlsx(_data(), lang="fr"))["Ressources"]
    assert fr["A1"].value == "Nom" and fr["F1"].value == "Utilisateur Liberty"


def test_file_link_and_name() -> None:
    assert file_link("Setup.xlsx (https://x.org/a/Setup.xlsx)") == ("Setup.xlsx", "https://x.org/a/Setup.xlsx")
    assert file_link("https://x.org/a/My%20File.xlsx?d=1") == ("My File.xlsx", "https://x.org/a/My%20File.xlsx?d=1")
    assert file_link("F0004 + F0004D") == ("F0004 + F0004D", None)
    assert file_link("javascript:alert(1)") == ("javascript:alert(1)", None)
    assert file_link(None) == ("", None)
    assert runbook_name("ACME / Go-live: été") == "ACME _ Go-live_ été.runbook.xlsx"
