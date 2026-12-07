"""A cutover plan as an Excel runbook — for who follows the cutover in Excel rather than in Liberty's pages.

One workbook, written by :func:`runbook_xlsx` from what :meth:`liberty.cutover.store.CutoverStore.plan` answers:

* **Runbook** — every task, a row under its phase and its section (banner rows, grouped: Excel's ``1 2 3`` buttons fold
  the plan to its phases or its sections), with its owner, contributors, referent, application, entity, what it waits
  for, its duration, its planned start and end (dates from T0 when the plan has one, else ``T0+h:mm``; a task before or
  after the window shows its due date), whether it is on the critical path, its status (a list to pick from), the start
  and the finish to type, the time it really took (a formula, red when over the plan), its comments and its file (a link).
  The header stays in view, a filter on every column, the done / in progress / failed rows coloured, printed on A3
  landscape, one page wide.
* **Summary** — the plan's facts and its progress by phase, by team and by owner: formulas on the Runbook, so what is
  typed in the Runbook counts at once.
* **Resources** — the plan's people: organisation, role, e-mail, phone, the Liberty user each is, how many tasks name
  them as owner, referent, contributor. The import (:mod:`liberty.cutover.runbook_import`) does not read it.
* **Lists** (hidden) — the statuses to pick from (their keys beside) and the workbook's :func:`marker`: the filled
  runbook is brought back into the plan by :mod:`liberty.cutover.runbook_import`.

Texts in English or French (``lang``); times in the reader's time zone (``tz``, an IANA name — UTC when unknown).
"""

from __future__ import annotations

import io
import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from liberty.cutover import engine as e

_T: dict[str, dict[str, Any]] = {
    "en": {
        "runbook": "Runbook", "summary": "Summary", "lists": "Lists", "resources": "Resources",
        "people": {"name": "Name", "organisation": "Organisation", "role": "Role", "email": "E-mail", "phone": "Phone",
                   "username": "Liberty user", "owner": "Owner of", "referent": "Referent of", "contributor": "Contributor to"},
        "cols": {"code": "Code", "title": "Task", "kind": "Kind", "team": "Team", "owner": "Owner", "contributors": "Contributors",
                 "referent": "Referent", "application": "Application", "entity": "Entity", "after": "Waits for",
                 "minutes": "Duration", "start": "Planned start", "end": "Planned end / due", "critical": "Critical path",
                 "status": "Status", "started": "Started", "finished": "Finished", "actual": "Took", "comments": "Comments", "file": "File"},
        "status": {"todo": "To do", "in_progress": "In progress", "done": "Done", "review": "To review", "failed": "Failed", "skipped": "Skipped"},
        "kind": {"manual": "Manual", "check": "Check", "job": "Job", "decision": "Go / no-go"},
        "yes": "Yes", "t0": "T0 (go-live)", "end_by": "Must end by", "window": "Window length", "fits": "Fits the end",
        "margin": "Margin", "tasks": "Tasks", "critical": "Tasks on the critical path", "exported": "Exported",
        "by": "by", "none": "not set", "notes": "Notes", "phase": "Phase", "team": "Team", "owner": "Owner", "nobody": "(nobody)",
        "done_pct": "% done", "left": "Left", "total": "Total", "no": "No",
        "how": "How to use it: pick each task's status in the Runbook's Status column, type when it started and finished "
               "(the Took column computes the time it took, red when over the plan). This sheet counts as you type. "
               "The buttons 1 2 3 left of the Runbook fold it to its phases or its sections.",
        "date": "yyyy-mm-dd", "datetime": "yyyy-mm-dd hh:mm",
    },
    "fr": {
        "runbook": "Runbook", "summary": "Synthèse", "lists": "Listes", "resources": "Ressources",
        "people": {"name": "Nom", "organisation": "Organisation", "role": "Rôle", "email": "E-mail", "phone": "Téléphone",
                   "username": "Utilisateur Liberty", "owner": "Responsable de", "referent": "Référent de", "contributor": "Contributeur de"},
        "cols": {"code": "Code", "title": "Tâche", "kind": "Nature", "team": "Équipe", "owner": "Responsable", "contributors": "Contributeurs",
                 "referent": "Référent", "application": "Application", "entity": "Entité", "after": "Attend",
                 "minutes": "Durée", "start": "Début prévu", "end": "Fin prévue / échéance", "critical": "Chemin critique",
                 "status": "Statut", "started": "Commencée", "finished": "Terminée", "actual": "A pris", "comments": "Commentaires", "file": "Fichier"},
        "status": {"todo": "À faire", "in_progress": "En cours", "done": "Faite", "review": "À revoir", "failed": "En échec", "skipped": "Sautée"},
        "kind": {"manual": "Manuelle", "check": "Contrôle", "job": "Job", "decision": "Go / no-go"},
        "yes": "Oui", "t0": "T0 (bascule)", "end_by": "Doit finir avant", "window": "Durée de la fenêtre", "fits": "Tient dans la fin",
        "margin": "Marge", "tasks": "Tâches", "critical": "Tâches sur le chemin critique", "exported": "Exporté",
        "by": "par", "none": "non fixé", "notes": "Notes", "phase": "Phase", "team": "Équipe", "owner": "Responsable", "nobody": "(personne)",
        "done_pct": "% fait", "left": "Reste", "total": "Total", "no": "Non",
        "how": "Mode d'emploi : choisissez le statut de chaque tâche dans la colonne Statut du Runbook, tapez quand elle a commencé "
               "et terminé (la colonne A pris calcule le temps passé, en rouge au-delà du prévu). Cette feuille compte au fil de la "
               "saisie. Les boutons 1 2 3 à gauche du Runbook le replient sur ses phases ou ses sections.",
        "date": "dd/mm/yyyy", "datetime": "dd/mm/yyyy hh:mm",
    },
}

# the Runbook's columns: key, width
_COLS: tuple[tuple[str, float], ...] = (
    ("code", 9), ("title", 58), ("kind", 11), ("team", 13), ("owner", 22), ("contributors", 22), ("referent", 22),
    ("application", 12), ("entity", 12), ("after", 16), ("minutes", 9), ("start", 16), ("end", 16), ("critical", 9),
    ("status", 13), ("started", 16), ("finished", 16), ("actual", 9), ("comments", 50), ("file", 30),
)
# the Resources sheet's columns: key, width
_PEOPLE: tuple[tuple[str, float], ...] = (
    ("name", 26), ("organisation", 22), ("role", 22), ("email", 30), ("phone", 16), ("username", 16),
    ("owner", 11), ("referent", 11), ("contributor", 12),
)
_HEADER_ROW = 4
_DURATION = "[h]:mm"
_OFFSET = '"T0+"[h]:mm'
# colours (Excel, not the page's theme): header, phase and section banners, the status rows
_INK, _PHASE, _SECTION, _MUTED = "1F2937", "374151", "E5E7EB", "6B7280"
_ROW_FILL = {"done": "DCFCE7", "skipped": "F3F4F6", "in_progress": "FEF3C7", "review": "EDE9FE", "failed": "FEE2E2"}
_URL = re.compile(r"https?://\S+", re.I)
# the marker the hidden Lists sheet carries (columns C:D, one ``key | value`` per row): what the import checks and reads
FORMAT = "liberty-cutover-runbook"
VERSION = 1
HEADER_ROW = _HEADER_ROW
COLUMNS: tuple[str, ...] = tuple(k for k, _ in _COLS)


def marker(plan: dict[str, Any], *, lang: str, tz: str, sheet: str) -> list[tuple[str, Any]]:
    """The workbook's description, as ``(key, value)`` rows: the format and its version, the plan's application, id and
    name, the language and the time zone of its texts and times, the Runbook sheet, its header row and its column keys
    in order (comma separated) — so the import finds a column by its key, whatever its header says."""
    return [("format", FORMAT), ("version", VERSION), ("app", plan.get("app") or ""), ("plan", plan.get("id")),
            ("name", plan.get("name") or ""), ("lang", lang), ("tz", tz), ("sheet", sheet), ("header_row", _HEADER_ROW),
            ("columns", ",".join(COLUMNS))]


def _lang(lang: str | None) -> dict[str, Any]:
    return _T["fr"] if (lang or "").lower().startswith("fr") else _T["en"]


def _zone(tz: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(tz or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def _local(value: Any, zone: ZoneInfo) -> datetime | None:
    """A stored moment as the reader's wall-clock time (Excel has no time zones)."""
    try:
        d = e.when(value)
    except ValueError:
        return None
    return d.astimezone(zone).replace(tzinfo=None) if d else None


def file_link(text: str | None) -> tuple[str, str | None]:
    """A task's ``file`` as (what to show, the http(s) address to open — None when it holds none):
    ``Setup.xlsx (https://…)`` → the name and the address; an address alone → its last part, decoded."""
    raw = (text or "").strip()
    m = _URL.search(raw)
    if not m:
        return raw, None
    url = m.group(0).rstrip(")")
    name = (raw[: m.start()] + raw[m.end():]).strip().strip("()").strip()
    if not name:
        from urllib.parse import unquote, urlsplit
        parts = urlsplit(url)
        name = unquote(parts.path.rstrip("/").rsplit("/", 1)[-1]) or parts.netloc
    return name, url


def runbook_name(plan_name: str) -> str:
    """The workbook's file name: the plan's name, made safe, ``.runbook.xlsx``."""
    base = re.sub(r"[^\w .()-]+", "_", plan_name or "plan").strip(" ._") or "plan"
    return f"{base[:120]}.runbook.xlsx"


def runbook_xlsx(data: dict[str, Any], *, lang: str = "en", tz: str | None = None, by: str | None = None,
                 now: datetime | None = None) -> bytes:
    """The workbook of a plan — *data* as :meth:`CutoverStore.plan` answers it (``plan``, ``tasks`` with their
    ``timeline``, ``summary``)."""
    from openpyxl import Workbook
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    T = _lang(lang)
    zone = _zone(tz)
    plan = data["plan"]
    phases: list[dict[str, Any]] = plan.get("phases") or []
    summary = data.get("summary") or {}
    fr = T is _T["fr"]
    tasks = sorted(data.get("tasks") or [], key=lambda t: (int(t.get("phase") or 0), int(t.get("seq") or 0)))
    col = {k: i + 1 for i, (k, _) in enumerate(_COLS)}
    L = {k: get_column_letter(i) for k, i in col.items()}
    last_col = get_column_letter(len(_COLS))

    wb = Workbook()
    ws = wb.active
    ws.title = T["runbook"]
    lists = wb.create_sheet(T["lists"])
    lists.sheet_state = "hidden"
    status_labels = [T["status"][s] for s in e.STATUSES]
    for i, label in enumerate(status_labels, start=1):
        lists.cell(row=i, column=1, value=label)
        lists.cell(row=i, column=2, value=e.STATUSES[i - 1])
    # the marker: what the import reads back (liberty.cutover.runbook_import) — never the headers' wording
    for i, (k, v) in enumerate(marker(plan, lang="fr" if T is _T["fr"] else "en", tz=zone.key, sheet=T["runbook"]), start=1):
        lists.cell(row=i, column=3, value=k)
        lists.cell(row=i, column=4, value=v)

    bold = Font(bold=True)
    thin = Side(style="thin", color="D1D5DB")
    grid = Border(bottom=thin)
    wrap_top = Alignment(wrap_text=True, vertical="top")
    top = Alignment(vertical="top")

    # ── title ────────────────────────────────────────────────────────────────────────────────
    ws.cell(row=1, column=1, value=plan.get("name") or "").font = Font(bold=True, size=16)
    t0 = _local(plan.get("t0"), zone)
    facts = [f"{T['t0']}: {t0.strftime('%d/%m/%Y %H:%M' if fr else '%Y-%m-%d %H:%M') if t0 else T['none']}"]
    end_by = _local(plan.get("end_by"), zone)
    if end_by:
        facts.append(f"{T['end_by']}: {end_by.strftime('%d/%m/%Y %H:%M' if fr else '%Y-%m-%d %H:%M')}")
    facts.append(f"{T['window']}: {_hm(summary.get('minutes'))}")
    facts.append(f"{T['tasks']}: {len(tasks)}")
    stamp = (now or e.utcnow()).astimezone(zone)
    facts.append(f"{T['exported']} {stamp.strftime('%d/%m/%Y %H:%M' if fr else '%Y-%m-%d %H:%M')} ({zone.key})" + (f" {T['by']} {by}" if by else ""))
    ws.cell(row=2, column=1, value=" · ".join(facts)).font = Font(color=_MUTED)

    # ── header ───────────────────────────────────────────────────────────────────────────────
    head_fill = PatternFill("solid", fgColor=_INK)
    for k, width in _COLS:
        c = ws.cell(row=_HEADER_ROW, column=col[k], value=T["cols"][k])
        c.font, c.fill = Font(bold=True, color="FFFFFF"), head_fill
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[L[k]].width = width
    ws.row_dimensions[_HEADER_ROW].height = 30

    # ── rows ─────────────────────────────────────────────────────────────────────────────────
    phase_fill, section_fill = PatternFill("solid", fgColor=_PHASE), PatternFill("solid", fgColor=_SECTION)
    row = _HEADER_ROW
    first_task = _HEADER_ROW + 1
    phase_rows: list[tuple[str, int, int]] = []          # (label, first row, last row) of each phase's tasks
    current_phase: int | None = None
    current_section: str | None = None
    critical_font = Font(bold=True, color="B91C1C")

    def banner(text: str, fill: PatternFill, font: Font, level: int) -> None:
        nonlocal row
        row += 1
        for i in range(1, len(_COLS) + 1):
            ws.cell(row=row, column=i).fill = fill
        ws.cell(row=row, column=col["code"], value=text).font = font
        ws.row_dimensions[row].outline_level = level

    for t in tasks:
        p = int(t.get("phase") or 0)
        if p != current_phase:
            if phase_rows:
                phase_rows[-1] = (phase_rows[-1][0], phase_rows[-1][1], row)
            label = e.text_in(phases[p], lang) if p < len(phases) else str(p + 1)
            banner(label, phase_fill, Font(bold=True, size=12, color="FFFFFF"), 0)
            phase_rows.append((label, row + 1, row))
            current_phase, current_section = p, None
        section = (t.get("section_fr") if fr and t.get("section_fr") else t.get("section")) or ""
        if section != current_section:
            banner(section, section_fill, bold, 1)
            current_section = section
        row += 1
        ws.row_dimensions[row].outline_level = 2
        when = e.WHEN[0] if p >= len(phases) else phases[p].get("when")
        tl = t.get("timeline") or {}
        values: dict[str, Any] = {
            "code": t.get("code"), "title": (t.get("title_fr") if fr and t.get("title_fr") else t.get("title")),
            "kind": T["kind"].get(t.get("kind") or "manual", t.get("kind")), "team": t.get("team"), "owner": t.get("owner"),
            "contributors": t.get("contributors"), "referent": t.get("referent"), "application": t.get("application"),
            "entity": t.get("entity"), "after": t.get("after"),
            "minutes": (int(t.get("minutes") or 0) / 1440) if t.get("minutes") else None,
            "critical": T["yes"] if tl.get("critical") else None,
            "status": T["status"].get(t.get("status") or "todo"), "comments": t.get("comments"),
        }
        for k, v in values.items():
            c = ws.cell(row=row, column=col[k], value=v if v not in ("",) else None)
            c.alignment = wrap_top if k in ("title", "comments", "after", "contributors", "referent", "owner") else top
            c.border = grid
        ws.cell(row=row, column=col["minutes"]).number_format = _DURATION
        if tl and when == "window":
            if tl.get("start_at") and t0:
                ws.cell(row=row, column=col["start"], value=_local(tl["start_at"], zone)).number_format = T["datetime"]
                ws.cell(row=row, column=col["end"], value=_local(tl["end_at"], zone)).number_format = T["datetime"]
            else:
                ws.cell(row=row, column=col["start"], value=int(tl.get("start") or 0) / 1440).number_format = _OFFSET
                ws.cell(row=row, column=col["end"], value=int(tl.get("end") or 0) / 1440).number_format = _OFFSET
        elif t.get("due"):
            ws.cell(row=row, column=col["end"], value=_local(t["due"], zone)).number_format = T["date"]
        for k in ("started", "finished"):
            c = ws.cell(row=row, column=col[k], value=_local(t.get(f"{k}_at"), zone))
            c.number_format = T["datetime"]
        a, b = f"{L['started']}{row}", f"{L['finished']}{row}"
        took = ws.cell(row=row, column=col["actual"], value=f'=IF(AND(ISNUMBER({a}),ISNUMBER({b})),{b}-{a},"")')
        took.number_format = _DURATION
        name, url = file_link(t.get("file"))
        if name:
            c = ws.cell(row=row, column=col["file"], value=name)
            if url:
                c.hyperlink = url
                c.font = Font(color="2563EB", underline="single")
        if tl.get("critical"):
            ws.cell(row=row, column=col["code"]).font = critical_font
        for k in ("start", "end", "started", "finished", "actual", "file"):
            ws.cell(row=row, column=col[k]).border = grid
            ws.cell(row=row, column=col[k]).alignment = top
    if phase_rows:
        phase_rows[-1] = (phase_rows[-1][0], phase_rows[-1][1], row)
    last_row = max(row, first_task)

    # ── sheet behaviour: frozen header, filter, groups, the status list, colours, print ────────
    ws.freeze_panes = f"{L['kind']}{_HEADER_ROW + 1}"
    ws.auto_filter.ref = f"A{_HEADER_ROW}:{last_col}{last_row}"
    ws.sheet_properties.outlinePr.summaryBelow = False
    status_range = f"{L['status']}{first_task}:{L['status']}{last_row}"
    dv = DataValidation(type="list", formula1=f"='{T['lists']}'!$A$1:$A${len(status_labels)}", allow_blank=True)
    dv.add(status_range)
    ws.add_data_validation(dv)
    body = f"A{first_task}:{last_col}{last_row}"
    for s, colour in _ROW_FILL.items():
        ws.conditional_formatting.add(body, FormulaRule(formula=[f'${L["status"]}{first_task}="{T["status"][s]}"'],
                                                        fill=PatternFill("solid", fgColor=colour, bgColor=colour)))
    over = f"{L['actual']}{first_task}:{L['actual']}{last_row}"
    ws.conditional_formatting.add(over, FormulaRule(
        formula=[f'AND(ISNUMBER({L["actual"]}{first_task}),ISNUMBER({L["minutes"]}{first_task}),{L["actual"]}{first_task}>{L["minutes"]}{first_task})'],
        font=Font(bold=True, color="B91C1C")))
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A3
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{_HEADER_ROW}:{_HEADER_ROW}"

    _summary(wb.create_sheet(T["summary"], 1), T, plan, summary, tasks, phase_rows, ws.title, L, first_task, last_row, t0, end_by, fr)
    _people(wb.create_sheet(T["resources"], 2), T, data.get("resources") or [], tasks)
    wb.active = 0
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _hm(minutes: Any) -> str:
    m = int(minutes or 0)
    return f"{m // 60}h{m % 60:02d}"


def _summary(ws: Any, T: dict[str, Any], plan: dict[str, Any], summary: dict[str, Any], tasks: list[dict[str, Any]],
             phase_rows: list[tuple[str, int, int]], runbook: str, L: dict[str, str], first: int, last: int,
             t0: datetime | None, end_by: datetime | None, fr: bool) -> None:
    """The Summary sheet: the plan's facts, then its progress by phase, team and owner — COUNTIFS on the Runbook."""
    from openpyxl.styles import Alignment, Font, PatternFill

    ref = f"'{runbook}'!"
    st = f"{ref}${L['status']}${first}:${L['status']}${last}"
    head = (Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=_INK))
    ws.column_dimensions["A"].width = 46
    for c in "BCDEFGH":
        ws.column_dimensions[c].width = 13
    ws.cell(row=1, column=1, value=plan.get("name") or "").font = Font(bold=True, size=16)
    fmt = T["datetime"]
    facts: list[tuple[str, Any, str | None]] = [
        (T["t0"], t0 or T["none"], fmt), (T["end_by"], end_by or T["none"], fmt),
        (T["window"], int(summary.get("minutes") or 0) / 1440, _DURATION)]
    if end_by is not None and summary.get("margin") is not None:
        margin = int(summary["margin"])
        facts.append((T["fits"], T["yes"] if summary.get("fits", True) else T["no"], None))
        facts.append((T["margin"], abs(margin) / 1440, _DURATION if margin >= 0 else f"-{_DURATION}"))
    facts += [(T["tasks"], len(tasks), None), (T["critical"], summary.get("critical") or 0, None)]
    row = 2
    for label, value, number in facts:
        row += 1
        ws.cell(row=row, column=1, value=label).font = Font(bold=True)
        c = ws.cell(row=row, column=2, value=value)
        if number and not isinstance(value, str):
            c.number_format = number
        c.alignment = Alignment(horizontal="left")
    if plan.get("notes"):
        row += 1
        ws.cell(row=row, column=1, value=T["notes"]).font = Font(bold=True)
        c = ws.cell(row=row, column=2, value=plan["notes"])
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=8)
        ws.row_dimensions[row].height = 60
    row += 2
    c = ws.cell(row=row, column=1, value=T["how"])
    c.alignment = Alignment(wrap_text=True, vertical="top")
    c.font = Font(italic=True, color=_MUTED)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
    ws.row_dimensions[row].height = 48

    statuses = ("done", "in_progress", "todo", "review", "failed", "skipped")
    letters = "ABCDEFGHI"                       # A the item, B its tasks, C… one per status, I the share done
    skip_col = letters[2 + statuses.index("skipped")]

    def table(title: str, items: list[tuple[str, str, str]]) -> None:
        """One progress table: a row per item = (label, the Runbook's status range it counts on, a criteria before the
        status — ``<range>,"<value>",`` — or "")."""
        nonlocal row
        row += 2
        for i, h in enumerate([title, T["tasks"], *[T["status"][s] for s in statuses], T["done_pct"]], start=1):
            c = ws.cell(row=row, column=i, value=h)
            c.font, c.fill = head
        start = row + 1
        for label, rng, crit in items:
            row += 1
            ws.cell(row=row, column=1, value=label)
            ws.cell(row=row, column=2, value=f'=COUNTIFS({crit}{rng},"<>")')
            for i, s in enumerate(statuses, start=3):
                ws.cell(row=row, column=i, value=f'=COUNTIFS({crit}{rng},"{_quote(T["status"][s])}")')
            ws.cell(row=row, column=3 + len(statuses), value=f'=IF(B{row}=0,"",(C{row}+{skip_col}{row})/B{row})').number_format = "0%"
        row += 1
        ws.cell(row=row, column=1, value=T["total"]).font = Font(bold=True)
        for i in range(2, 3 + len(statuses)):
            ws.cell(row=row, column=i, value=f"=SUM({letters[i - 1]}{start}:{letters[i - 1]}{row - 1})").font = Font(bold=True)
        c = ws.cell(row=row, column=3 + len(statuses), value=f'=IF(B{row}=0,"",(C{row}+{skip_col}{row})/B{row})')
        c.number_format, c.font = "0%", Font(bold=True)

    # by phase: each phase counted on its own rows of the Runbook (its banners have no status)
    table(T["phase"], [(label, f"{ref}${L['status']}${a}:${L['status']}${b}", "") for label, a, b in phase_rows])

    def by(key: str, title: str) -> None:
        values = sorted({(t.get(key) or "").strip() for t in tasks}, key=lambda v: (v == "", v.lower()))
        rng = f"{ref}${L[key]}${first}:${L[key]}${last}"
        table(title, [(v or T["nobody"], st, f'{rng},"{_quote(v)}",' if v else f'{rng},"",') for v in values])

    by("team", T["team"])
    by("owner", T["owner"])


def _people(ws: Any, T: dict[str, Any], resources: list[dict[str, Any]], tasks: list[dict[str, Any]]) -> None:
    """The Resources sheet: the plan's people by name — organisation, role, e-mail, phone, the Liberty user each is and
    how many tasks name them as owner, referent, contributor (figures of the plan as exported)."""
    from openpyxl.styles import Alignment, Font, PatternFill

    from liberty.cutover.resources import uses
    head = (Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=_INK))
    for i, (k, width) in enumerate(_PEOPLE, start=1):
        c = ws.cell(row=1, column=i, value=T["people"][k])
        c.font, c.fill = head
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[c.column_letter].width = width
    for n, r in enumerate(resources, start=2):
        u = uses(tasks, r.get("name") or "")
        values = {"name": r.get("name"), "organisation": r.get("organisation"), "role": r.get("role"), "email": r.get("email"),
                  "phone": r.get("phone"), "username": r.get("username"), "owner": u["owner"], "referent": u["referent"],
                  "contributor": u["contributor"]}
        for i, (k, _) in enumerate(_PEOPLE, start=1):
            c = ws.cell(row=n, column=i, value=values[k] if values[k] not in ("", None) else None)
            if k == "email" and r.get("email"):
                c.hyperlink = f"mailto:{r['email']}"
                c.font = Font(color="2563EB", underline="single")
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = f"A1:{ws.cell(row=1, column=len(_PEOPLE)).column_letter}{max(len(resources) + 1, 1)}"


def _quote(value: str) -> str:
    """A text as an Excel criteria: quotes doubled, wildcards escaped (a name is matched as written)."""
    return value.replace('"', '""').replace("~", "~~").replace("*", "~*").replace("?", "~?")
