"""A filled Excel runbook brought back into its plan — pure functions, no database.

Who follows the cutover in Excel fills the runbook :mod:`liberty.cutover.runbook` wrote (status, started, finished,
comments, owners…) and imports it on the plan's page. :func:`read_runbook` reads the workbook: it must carry the
marker of the hidden Lists sheet (:func:`liberty.cutover.runbook.marker`) — else it is not a runbook — and its columns
are found by their header in English or French, else by the marker's column keys (a header renamed is still found
where it was written; a column inserted is found by its header). :func:`changes` compares its task rows with the plan's
tasks, by code, and says each change (``code``, ``field``, ``before``, ``after``) and each problem.

Taken from the workbook: the status (its label in either language, or its key), when it started and finished (the
workbook's wall-clock times, in the time zone the marker names, back to UTC), the comments, owner, contributors,
referent, application, entity and the duration (``[h]:mm``, a fraction of a day, or typed ``h:mm`` / ``1 h 30`` /
minutes). A blank cell clears the value (a blank status is *to do*, a blank duration 0); a column the workbook no longer
has changes nothing. Never taken: the code, the title, the phase and section, the kind, what it waits for, the planned
dates, the critical path, the time it took (a formula) and the file (a link's name).

Problems: a status not in the list, a date or a duration that cannot be read, a code twice — they BLOCK the import
until the workbook is fixed; a code that is not in the plan is only reported (its row is left out). A row without a
code (a line typed below) is ignored and counted; the plan's tasks the workbook does not list are left as they are.
"""

from __future__ import annotations

import io
import re
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from liberty.cutover import engine as e
from liberty.cutover.runbook import _T, COLUMNS, FORMAT, HEADER_ROW, VERSION

# the plan's fields the workbook gives, with the column each is read from
FIELDS: dict[str, str] = {"status": "status", "started_at": "started", "finished_at": "finished", "minutes": "minutes",
                          "owner": "owner", "contributors": "contributors", "referent": "referent", "application": "application",
                          "entity": "entity", "comments": "comments"}
DATES = ("started_at", "finished_at")
# the text fields and their columns' sizes (None: a text without limit)
SIZES: dict[str, int | None] = {"owner": 128, **{k: v for k, v in e.DETAILS.items() if k != "file"}, "comments": None}
BLOCKING = ("status", "date", "duration", "duplicate")
NOT_RUNBOOK = ("this file is not a Liberty cutover runbook: download the plan's Excel runbook, fill it in Excel "
               "and import it (its hidden Lists sheet must be kept)")
_DATE_FORMATS = ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%d/%m/%Y %H:%M",
                 "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %Hh%M", "%Y-%m-%d", "%d/%m/%Y")
_HOURS = re.compile(r"^(\d+)\s*(?::|h)\s*(\d{1,2})?\s*(?:min)?$", re.I)


class _Bad(ValueError):
    """A cell that cannot be read: its problem's kind."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


def _blank(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def _text(v: Any) -> str:
    """A cell as a text: trimmed; a whole number without its ``.0``."""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).replace("\r\n", "\n").strip()


def _zone(tz: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(tz or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


# ── reading the workbook ────────────────────────────────────────────────────────────────────────

def _marker(wb: Any) -> tuple[dict[str, Any], dict[str, str]]:
    """The marker (``key | value`` in columns C:D of a sheet, the hidden Lists one) and the status labels beside it
    (label in A, key in B)."""
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(min_row=1, max_row=20, min_col=1, max_col=4, values_only=True))
        pairs = {_text(r[2]): r[3] for r in rows if len(r) >= 4 and not _blank(r[2])}
        if _text(pairs.get("format")) == FORMAT:
            labels = {_text(r[0]): _text(r[1]) for r in rows if len(r) >= 2 and not _blank(r[0]) and _text(r[1]) in e.STATUSES}
            return pairs, labels
    raise ValueError(NOT_RUNBOOK)


def _columns(header: tuple[Any, ...], keys: list[str]) -> dict[str, int]:
    """Where each column is: by its header (English or French labels); a column whose header no label names, at the
    marker's place when no other column claims it."""
    labels = {label.casefold(): k for T in _T.values() for k, label in T["cols"].items()}
    out: dict[str, int] = {}
    for i, h in enumerate(header):
        k = labels.get(_text(h).casefold())
        if k and k not in out:
            out[k] = i
    claimed = set(out.values())
    for i, k in enumerate(keys):
        if k in COLUMNS and k not in out and i not in claimed and i < len(header):
            out[k] = i
            claimed.add(i)
    return out


def read_runbook(data: bytes) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The runbook's marker (``app``, ``plan``, ``name``, ``lang``, ``tz``, ``sheet``, ``columns`` = the column keys
    found, ``statuses`` = its list's labels) and its rows: ``{row, code, values}`` — ``values`` the cells of the columns
    found that the import takes, ``code`` None on a row without one. The phase and section banners (a text in the first
    column, nothing else) and the empty rows are left out. ``ValueError`` when the file is not a runbook."""
    from openpyxl import load_workbook

    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 — not a workbook at all (a zip, a csv, a broken file): said as such
        raise ValueError(NOT_RUNBOOK) from exc
    try:
        pairs, statuses = _marker(wb)
        try:
            version = int(pairs.get("version") or 0)
        except (TypeError, ValueError):
            version = 0
        if version > VERSION:
            raise ValueError("this runbook was written by a newer Liberty: upgrade this installation first")
        try:
            header_row = int(pairs.get("header_row") or HEADER_ROW)
        except (TypeError, ValueError):
            header_row = HEADER_ROW
        sheet = _text(pairs.get("sheet"))
        ws = wb[sheet] if sheet in wb.sheetnames else wb.worksheets[0]
        rows = ws.iter_rows(min_row=header_row, values_only=True)
        header = next(rows, None) or ()
        cols = _columns(tuple(header), [k.strip() for k in _text(pairs.get("columns")).split(",") if k.strip()])
        if "code" not in cols:
            raise ValueError("the runbook has no Code column: the tasks cannot be matched with the plan's")
        taken = [k for k in FIELDS.values() if k in cols]
        out: list[dict[str, Any]] = []
        for n, values in enumerate(rows, start=header_row + 1):
            values = tuple(values or ())
            code = _text(values[cols["code"]]) if cols["code"] < len(values) else ""
            others = any(not _blank(v) for i, v in enumerate(values) if i != cols["code"])
            if not others:
                continue                                    # an empty row, or a phase / section banner
            out.append({"row": n, "code": code or None,
                        "values": {k: (values[cols[k]] if cols[k] < len(values) else None) for k in taken}})
    finally:
        wb.close()
    try:
        plan_id: int | None = int(pairs["plan"]) if not _blank(pairs.get("plan")) else None
    except (TypeError, ValueError):
        plan_id = None
    meta = {"format": FORMAT, "version": version, "app": _text(pairs.get("app")), "plan": plan_id, "name": _text(pairs.get("name")),
            "lang": "fr" if _text(pairs.get("lang")).lower().startswith("fr") else "en", "tz": _zone(_text(pairs.get("tz"))).key,
            "sheet": ws.title, "columns": sorted(cols, key=cols.get), "statuses": statuses}
    return meta, out


def check_app(meta: dict[str, Any], app: str) -> None:
    """A runbook of another application is refused (its codes would match tasks of another plan by chance)."""
    if meta.get("app") and meta["app"] != app:
        raise ValueError(f"this runbook is of a plan of the application {meta['app']}, not of {app}: import it in its own application")


def other_plan(meta: dict[str, Any], plan_id: int) -> bool:
    """Whether the runbook was downloaded from another plan (of the same application): applied only when confirmed."""
    return meta.get("plan") is not None and int(meta["plan"]) != int(plan_id)


# ── the cells as the plan's values ──────────────────────────────────────────────────────────────

def _status_of(statuses: dict[str, str] | None) -> dict[str, str]:
    out = {k.casefold(): k for k in e.STATUSES}
    for T in _T.values():
        out.update({label.casefold(): k for k, label in T["status"].items()})
    out.update({label.casefold(): k for label, k in (statuses or {}).items()})
    return out


def _moment(raw: Any, zone: ZoneInfo) -> str | None:
    """A started / finished cell (the reader's wall-clock time) as the stored moment: ISO, UTC, to the second."""
    if _blank(raw):
        return None
    if isinstance(raw, datetime):
        d = raw
    elif isinstance(raw, date):
        d = datetime.combine(raw, time())
    elif isinstance(raw, (int, float)) and not isinstance(raw, bool):
        from openpyxl.utils.datetime import from_excel
        try:
            d = from_excel(raw)
        except (OverflowError, ValueError, TypeError) as exc:
            raise _Bad("date") from exc
        if not isinstance(d, datetime):
            raise _Bad("date")
    elif isinstance(raw, str):
        text = re.sub(r"\s+", " ", raw.strip())
        for fmt in _DATE_FORMATS:
            try:
                d = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
        else:
            raise _Bad("date")
    else:
        raise _Bad("date")
    if d.tzinfo is None:
        d = d.replace(tzinfo=zone)
    d = (d + timedelta(microseconds=500_000)).replace(microsecond=0)
    return e.iso(d.astimezone(UTC))


def _minutes(raw: Any) -> int:
    """A duration cell in minutes: ``[h]:mm`` (read as a duration), a time, a fraction of a day, or typed."""
    if _blank(raw):
        return 0
    if isinstance(raw, timedelta):
        m = raw.total_seconds() / 60
    elif isinstance(raw, time):
        m = raw.hour * 60 + raw.minute + raw.second / 60
    elif isinstance(raw, datetime):                     # a duration over a day whose format was lost: from Excel's day 0
        m = (raw - datetime(1899, 12, 30)).total_seconds() / 60
    elif isinstance(raw, (int, float)) and not isinstance(raw, bool):
        m = float(raw) * 1440
    elif isinstance(raw, str):
        text = raw.strip()
        hm = _HOURS.match(text)
        if hm:
            m = int(hm.group(1)) * 60 + int(hm.group(2) or 0)
        elif text.isdigit():
            m = int(text)                               # minutes, as the task's form takes them
        else:
            raise _Bad("duration")
    else:
        raise _Bad("duration")
    if m < 0:
        raise _Bad("duration")
    return int(round(m))


def _value(field: str, raw: Any, zone: ZoneInfo, status_of: dict[str, str]) -> Any:
    if field == "status":
        if _blank(raw):
            return "todo"
        key = status_of.get(_text(raw).casefold())
        if key is None:
            raise _Bad("status")
        return key
    if field in DATES:
        return _moment(raw, zone)
    if field == "minutes":
        return _minutes(raw)
    size = SIZES[field]
    text = _text(raw)
    return (text[:size] if size else text) or None


def _stored(field: str, v: Any) -> Any:
    """A task's value as the comparison and the preview show it."""
    if field == "status":
        return v or "todo"
    if field in DATES:
        try:
            return e.iso(e.when(v))
        except ValueError:
            return None
    if field == "minutes":
        return int(v or 0)
    return _text(v) or None


def _same(field: str, before: Any, after: Any) -> bool:
    if field in DATES:
        if before is None or after is None:
            return before is after
        a, b = e.when(before), e.when(after)
        return a is not None and b is not None and a.replace(second=0, microsecond=0) == b.replace(second=0, microsecond=0)
    return before == after


def changes(tasks: list[dict[str, Any]], rows: list[dict[str, Any]], meta: dict[str, Any]) -> dict[str, Any]:
    """What the workbook *rows* change in the plan's *tasks* (matched by code), in the workbook's order:
    ``changes`` (``{code, title, title_fr, row, field, before, after}`` — moments ISO UTC, minutes, a status key),
    ``problems`` (``{kind, row, code, field, value, blocking}``: kind ``status`` / ``date`` / ``duration`` / ``duplicate``
    block, ``unknown_code`` does not), ``blocking`` (how many block), ``ignored`` (rows without a code), ``rows`` (task
    rows read), ``tasks`` (tasks changed), ``unknown`` (the codes not in the plan)."""
    zone = _zone(meta.get("tz"))
    status_of = _status_of(meta.get("statuses"))
    by_code = {t["code"]: t for t in tasks}
    seen: dict[str, int] = {}
    out: list[dict[str, Any]] = []
    problems: list[dict[str, Any]] = []
    ignored = read = 0

    def problem(kind: str, r: dict[str, Any], field: str | None = None, value: Any = None) -> None:
        problems.append({"kind": kind, "row": r["row"], "code": r["code"], "field": field,
                         "value": _text(value)[:80] if value is not None else None, "blocking": kind in BLOCKING})

    for r in rows:
        code = r["code"]
        if not code:
            ignored += 1
            continue
        if code in seen:
            problem("duplicate", r, value=seen[code])
            continue
        seen[code] = r["row"]
        task = by_code.get(code)
        if task is None:
            problem("unknown_code", r)
            continue
        read += 1
        for field, key in FIELDS.items():
            if key not in r["values"]:
                continue                                    # the column is gone: the field stays as it is
            raw = r["values"][key]
            try:
                after = _value(field, raw, zone, status_of)
            except _Bad as bad:
                problem(bad.kind, r, field, raw)
                continue
            before = _stored(field, task.get(field))
            if not _same(field, before, after):
                out.append({"code": code, "title": task.get("title"), "title_fr": task.get("title_fr"), "row": r["row"],
                            "field": field, "before": before, "after": after})
    return {"changes": out, "problems": problems, "blocking": sum(1 for p in problems if p["blocking"]), "ignored": ignored,
            "rows": read, "tasks": len({c["code"] for c in out}), "unknown": [p["code"] for p in problems if p["kind"] == "unknown_code"]}


def blocking_message(problems: list[dict[str, Any]], limit: int = 5) -> str:
    """Why the runbook cannot be applied, the first problems named by their row."""
    why = {"status": "is not a status of the list", "date": "is not a date", "duration": "is not a duration",
           "duplicate": "the task is in the workbook twice (first on row {value})"}
    shown = []
    for p in [p for p in problems if p["blocking"]][:limit]:
        what = why[p["kind"]].format(value=p["value"])
        shown.append(f"row {p['row']} ({p['code']}): {what}" if p["kind"] == "duplicate"
                     else f"row {p['row']} ({p['code']}), {p['field']}: “{p['value']}” {what}")
    n = sum(1 for p in problems if p["blocking"])
    more = f" — and {n - limit} more" if n > limit else ""
    return f"the runbook cannot be applied, fix the workbook first: {'; '.join(shown)}{more}"


def stored_values(values: dict[str, Any]) -> dict[str, Any]:
    """A task's changed fields (``after`` of :func:`changes`) as the columns take them — checked again, trimmed to size."""
    out: dict[str, Any] = {}
    for field, v in values.items():
        if field == "status":
            if v not in e.STATUSES:
                raise ValueError(f"unknown status {v!r}")
            out[field] = v
        elif field in DATES:
            out[field] = e.when(v)
        elif field == "minutes":
            out[field] = max(int(v or 0), 0)
        elif field in SIZES:
            size = SIZES[field]
            text = _text(v)
            out[field] = (text[:size] if size else text) or None
    return out
