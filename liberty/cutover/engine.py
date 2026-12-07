"""The cutover engine: what a plan's window takes, its critical path, where a run stands — pure functions, no database.

A plan has phases ``before`` the go-live (its tasks have due dates), in its ``window`` (tasks have durations and wait for
others: the timeline is computed from T0) or ``after`` it. A task's kind says how it is done (``manual``, ``check``,
``job``, ``decision``); its status is followed. Beside its team and owner, a task may say the system it touches
(``application``), who validates it (``referent``), who works on it with the owner (``contributors``), the company or
entity concerned (``entity``) and the setup file or script it uses (``file``) — :data:`DETAILS`. :func:`schedule` lays
the window out — a task starts when the tasks it waits for (``after``) are over, a task that waits for none when the window phases before its own are — and finds the
chain that sets the end, the critical path. A RUN of the plan (a rehearsal, the go-live) is measured against it:
:func:`actual_minutes`, :func:`ready`, :func:`projection`, :func:`phase_spans`. The store (:mod:`liberty.cutover.store`)
keeps plans and runs; the templates a plan starts from are the applications' (:mod:`liberty.cutover.templates`).
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any

KINDS = ("manual", "check", "job", "decision")
STATUSES = ("todo", "in_progress", "done", "review", "failed", "skipped")
CLOSED = {"done", "skipped"}
STATES = ("draft", "planned", "running", "done", "cancelled")
WHEN = ("before", "window", "after")
RUN_KINDS = ("rehearsal", "golive")
RUN_STATES = ("running", "done", "cancelled")
# a task's optional details, with their columns' sizes (None: a text without limit)
DETAILS: dict[str, int | None] = {"application": 120, "referent": 200, "contributors": 400, "entity": 120, "file": None}


def details_of(*sources: Any) -> dict[str, str | None]:
    """A task's :data:`DETAILS` from dicts (a template's section, then its task: the last one given wins), each a text
    trimmed to its column — None when none gives it."""
    out: dict[str, str | None] = dict.fromkeys(DETAILS)
    for src in sources:
        if not isinstance(src, dict):
            continue
        for k, size in DETAILS.items():
            v = src.get(k)
            if v is not None and str(v).strip():
                out[k] = str(v).strip()[:size] if size else str(v).strip()
    return out


def people_of(text: str | None) -> list[str]:
    """The names in a task's ``contributors`` (or owner): separated by commas, semicolons or slashes, each once."""
    return list(dict.fromkeys(x.strip() for x in re.split(r"[,;/]+", text or "") if x.strip()))


def text_in(item: dict[str, Any], lang: str, key: str = "label") -> str:
    """An item's text in *lang*: ``fr`` (or ``<key>_fr``) for French, else the English one."""
    if lang.startswith("fr"):
        return str(item.get("fr" if key == "label" else f"{key}_fr") or item.get(key) or "")
    return str(item.get(key) or "")


def expand_sections(phase: dict[str, Any]) -> list[dict[str, Any]]:
    """A phase's sections, a migration section (``objects`` × ``steps``) made into one section per object."""
    out: list[dict[str, Any]] = []
    for s in phase.get("sections") or []:
        if s.get("objects"):
            for obj in s["objects"]:
                en, fr, minutes = obj[:3]
                own = obj[3] if len(obj) > 3 and isinstance(obj[3], dict) else {}       # an object's details: its steps'
                tasks = []
                for step in s.get("steps") or []:
                    row, extra = _split_row(step)
                    team, mins, kind, t_en, t_fr = row[:5]
                    tasks.append([team, mins or minutes, kind, f"{t_en} — {en}", f"{t_fr} — {fr}", *row[5:], {**own, **extra}])
                out.append({"label": f"{s['label']} — {en}", "fr": f"{s.get('fr') or s['label']} — {fr}", "days": s.get("days"), "tasks": tasks,
                            **{k: s[k] for k in DETAILS if k in s}})
        else:
            out.append(s)
    return out


def template_summary(t: dict[str, Any], lang: str = "en") -> dict[str, Any]:
    """What the "New plan" dialog shows of a template: its texts, its phases, how many tasks, the window's length
    (the tasks of its window chained as a new plan chains them) and the first sections, as examples."""
    phases = t.get("phases") or []
    tasks = tasks_from_template(t, None)
    window = schedule(None, None, [{"when": p.get("when")} for p in phases], tasks)["summary"]["minutes"]
    sections = [text_in(s, lang) for p in phases for s in p["sections"]]
    return {"id": t.get("id"), "label": text_in(t, lang), "description": text_in(t, lang, "description"),
            "phases": len(phases), "tasks": len(tasks), "window_minutes": window,
            "sections": list(dict.fromkeys(re.sub(r" — .*", "", s) for s in sections))[:6]}   # a migration's objects: its name once


def _split_row(row: Any) -> tuple[list[Any], dict[str, Any]]:
    """A template's task row and its details: an inline table at its end (``{application = "JDE", entity = "ALL"}``)."""
    items = list(row)
    if items and isinstance(items[-1], dict):
        return items[:-1], items[-1]
    return items, {}


def tasks_from_template(t: dict[str, Any], t0: datetime | None) -> list[dict[str, Any]]:
    """A new plan's tasks from template *t*, in English and French (``title`` / ``title_fr``, ``section`` / ``section_fr``):
    numbered ``phase.section.task``; in the window, each task waits
    for the one before it (a task marked ``with`` runs at the same time as the one before: it waits for what that one
    waits for); before and after the window, a task's due date is its section's ``days`` from *t0*. A task's details
    (:data:`DETAILS`) come from its section, then from an inline table ending its row."""
    out: list[dict[str, Any]] = []
    previous: dict[str, Any] | None = None             # the last task of the window, across its phases
    for pi, p in enumerate(t.get("phases") or []):
        window = p.get("when") == "window"
        for si, s in enumerate(p["sections"]):
            for ti, raw in enumerate(s.get("tasks") or []):
                row, extra = _split_row(raw)
                team, minutes, kind, en, fr = row[:5]
                parallel = len(row) > 5 and row[5] == "with"
                code = f"{pi + 1}.{si + 1}.{ti + 1:02d}"
                task = {"code": code, "phase": pi, "section": text_in(s, "en"), "section_fr": text_in(s, "fr"), "title": en, "title_fr": fr,
                        "team": team, "kind": kind if kind in KINDS else "manual", "minutes": int(minutes or 0), "after": "", "due": None,
                        **details_of(s, extra)}
                if window:
                    if previous is not None:
                        task["after"] = previous["after"] if parallel else previous["code"]
                    previous = task
                elif t0 is not None and s.get("days") is not None:
                    task["due"] = t0 + timedelta(days=int(s["days"]))
                out.append(task)
    return out


def codes_of(after: str | None) -> list[str]:
    return [c for c in re.split(r"[\s,;]+", after or "") if c]


def schedule(t0: datetime | None, end_by: datetime | None, phases: list[dict[str, Any]], tasks: list[dict[str, Any]]) -> dict[str, Any]:
    """The window's timeline: for each task of a ``window`` phase, its start and end in minutes from T0 (``start`` /
    ``end``, and ``start_at`` / ``end_at`` with a T0), whether it is on the critical path; each window phase's start
    and end; the summary — the window's length, its end, whether it fits *end_by* and by how much, the tasks in a
    loop of waits (``cycle``, left out of the timeline)."""
    window = {i for i, p in enumerate(phases) if p.get("when") == "window"}
    order = sorted(window)
    rows = [t for t in tasks if t.get("phase") in window]
    by_code = {t["code"]: t for t in rows}
    start: dict[str, int] = {}
    end: dict[str, int] = {}
    cause: dict[str, str | None] = {}

    def gate(phase: int) -> tuple[int, str | None]:
        """Where a task that waits for nothing starts: when the window phases before its own are over."""
        before = [t["code"] for t in rows if order.index(t["phase"]) < order.index(phase) and t["code"] in end]
        if not before:
            return 0, None
        last = max(before, key=lambda c: end[c])
        return end[last], last

    pending = list(rows)
    for _ in range(len(rows) + 1):
        progressed, left = False, []
        for t in pending:
            waits = [c for c in codes_of(t.get("after")) if c in by_code and c != t["code"]]
            if any(c not in end for c in waits):
                left.append(t)
                continue
            if waits:
                last = max(waits, key=lambda c: end[c])
                at, why = end[last], last
            else:
                earlier = [x for x in rows if order.index(x["phase"]) < order.index(t["phase"])]
                if any(x["code"] not in end for x in earlier):
                    left.append(t)
                    continue
                at, why = gate(t["phase"])
            start[t["code"]], end[t["code"]], cause[t["code"]] = at, at + max(int(t.get("minutes") or 0), 0), why
            progressed = True
        pending = left
        if not pending or not progressed:
            break
    total = max(end.values(), default=0)
    critical: set[str] = set()
    if end:
        code: str | None = max(end, key=lambda c: (end[c], -start[c]))
        while code:
            critical.add(code)
            code = cause.get(code)
    at = (lambda m: (t0 + timedelta(minutes=m)).isoformat()) if t0 else (lambda m: None)
    timeline = {c: {"start": start[c], "end": end[c], "start_at": at(start[c]), "end_at": at(end[c]), "critical": c in critical} for c in start}
    phase_span = {}
    for i in order:
        mine = [c for c, t in by_code.items() if t["phase"] == i and c in start]
        if mine:
            phase_span[i] = {"start": min(start[c] for c in mine), "end": max(end[c] for c in mine)}
    finish = t0 + timedelta(minutes=total) if t0 else None
    allowed = int((end_by - t0).total_seconds() // 60) if t0 and end_by else None
    return {"tasks": timeline, "phases": phase_span,
            "summary": {"minutes": total, "end_at": finish.isoformat() if finish else None, "allowed": allowed,
                        "margin": allowed - total if allowed is not None else None, "fits": allowed is None or total <= allowed,
                        "critical": len(critical), "cycle": sorted(t["code"] for t in pending)}}


def progress(tasks: list[dict[str, Any]]) -> dict[str, int]:
    out = {s: 0 for s in STATUSES}
    for t in tasks:
        out[t.get("status") or "todo"] = out.get(t.get("status") or "todo", 0) + 1
    out["total"] = len(tasks)
    return out


def when(value: Any) -> datetime | None:
    """A moment the page sends (ISO, UTC with its ``Z``) — or blank."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    d = datetime.fromisoformat(str(value))
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def iso(value: Any) -> str | None:
    if value is None:
        return None
    d = value if value.tzinfo else value.replace(tzinfo=UTC)
    return d.astimezone(UTC).isoformat().replace("+00:00", "Z")


def utcnow() -> datetime:
    return datetime.now(UTC)


def with_languages(plan: dict[str, Any], tasks: list[dict[str, Any]], t: dict[str, Any] | None) -> None:
    """The texts a plan made before it kept both languages lacks, found in its template: a phase by its place, a task by
    its code when its title is the template's in either language (a task changed since is left as it is). A plan made in
    French had its French texts in ``title`` / ``section``: they go to ``title_fr`` / ``section_fr``, the English one back."""
    if not t:
        return
    for p, tp in zip(plan["phases"], t.get("phases") or [], strict=False):
        if not p.get("fr") and p.get("label") in (text_in(tp, "en"), text_in(tp, "fr")):
            p["label"], p["fr"] = text_in(tp, "en"), text_in(tp, "fr")
    known = {x["code"]: x for x in tasks_from_template(t, None)}
    for task in tasks:
        k = known.get(task["code"])
        if not k or task.get("title_fr"):
            continue
        if task["title"] in (k["title"], k["title_fr"]):
            task["title"], task["title_fr"] = k["title"], k["title_fr"]
        if task["section"] in (k["section"], k["section_fr"]):
            task["section"], task["section_fr"] = k["section"], k["section_fr"]


def next_code(tasks: list[dict[str, Any]], phase: int, section: str) -> str:
    """The code of a task added to *section* of *phase*: the section's number (a new section: the phase's next one),
    then the next task number in it."""
    mine = [t for t in tasks if t["phase"] == phase]
    sections = list(dict.fromkeys(t["section"] for t in mine))
    s = sections.index(section) + 1 if section in sections else len(sections) + 1
    numbers = [int(m.group(1)) for t in mine if t["section"] == section and (m := re.search(r"\.(\d+)$", t["code"]))]
    return f"{phase + 1}.{s}.{(max(numbers) + 1 if numbers else 1):02d}"


def status_times(old: dict[str, Any], status: str) -> dict[str, Any]:
    """The status and the moments it sets: started when it goes in progress (or closes without having started),
    finished when it is done, failed or skipped; back to do clears both."""
    now = utcnow()
    out: dict[str, Any] = {"status": status}
    if status == "todo":
        out["started_at"] = out["finished_at"] = None
    elif status in ("in_progress", "review"):
        out["started_at"] = when(old.get("started_at")) or now
        out["finished_at"] = None
    else:
        out["started_at"] = when(old.get("started_at")) or now
        out["finished_at"] = when(old.get("finished_at")) if old.get("status") == status else now
    return out


def minutes_between(a: datetime | None, b: datetime | None) -> int | None:
    return int((b - a).total_seconds() // 60) if a and b else None


def actual_minutes(task: dict[str, Any], now: datetime) -> int:
    """What a run's task takes, as far as is known: its real duration once over (a skipped task: none), the time it
    has run so far while in progress (at least what was planned), else what was planned."""
    started, finished = when(task.get("started_at")), when(task.get("finished_at"))
    planned = int(task.get("minutes") or 0)
    if task.get("status") == "skipped":
        return 0
    if task.get("status") in ("done", "failed") and started and finished:
        return max(minutes_between(started, finished) or 0, 0)
    if task.get("status") in ("in_progress", "review") and started:
        return max(planned, minutes_between(started, now) or 0)
    return planned


def ready(tasks: list[dict[str, Any]], phases: list[dict[str, Any]]) -> list[str]:
    """The run's tasks that may start now: to do, and what they wait for is over (done or skipped) — a task that waits
    for nothing, once the window phases before its own are over."""
    status = {t["code"]: t.get("status") for t in tasks}
    window = [i for i, p in enumerate(phases) if p.get("when") == "window"]
    out = []
    for t in tasks:
        if t.get("status") != "todo":
            continue
        waits = [c for c in codes_of(t.get("after")) if c in status]
        if waits:
            if all(status[c] in CLOSED for c in waits):
                out.append(t["code"])
        elif all(x.get("status") in CLOSED for x in tasks if t["phase"] in window and x["phase"] in window and window.index(x["phase"]) < window.index(t["phase"])):
            out.append(t["code"])
    return out


def projection(t0: datetime, now: datetime, phases: list[dict[str, Any]], tasks: list[dict[str, Any]], ended: datetime | None = None) -> dict[str, Any]:
    """Where a run stands against its plan: the minutes since its T0 (to its end once over), what the plan takes, what
    the run will take with the real durations known so far (never less than the time already gone while it runs), how
    far behind (negative: ahead), the end expected."""
    planned = schedule(t0, None, phases, tasks)["summary"]["minutes"]
    adjusted = [{**t, "minutes": actual_minutes(t, now)} for t in tasks]
    expected = schedule(t0, None, phases, adjusted)["summary"]["minutes"]
    elapsed = max(minutes_between(t0, ended or now) or 0, 0)
    if ended is None and any(t.get("status") not in CLOSED for t in tasks):
        expected = max(expected, elapsed)
    return {"elapsed": elapsed, "planned": planned, "expected": expected, "behind": expected - planned,
            "expected_end_at": (t0 + timedelta(minutes=expected)).isoformat()}


def phase_spans(tasks: list[dict[str, Any]]) -> dict[int, int]:
    """A run's real time per phase: from the first task started to the last one finished, in minutes."""
    out: dict[int, int] = {}
    for p in sorted({t["phase"] for t in tasks}):
        starts = [s for t in tasks if t["phase"] == p and (s := when(t.get("started_at")))]
        ends = [e for t in tasks if t["phase"] == p and (e := when(t.get("finished_at")))]
        if starts and ends:
            out[p] = max(minutes_between(min(starts), max(ends)) or 0, 0)
    return out
