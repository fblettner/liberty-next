"""A cutover plan as a file, to move it to another Liberty installation — pure functions, no database.

The file is JSON (``<plan name>.cutover.json``)::

    {"format": "liberty-cutover-plan", "version": 1, "app": "<app>", "name": "...", "template": "<id or null>",
     "t0": "<ISO or null>", "end_by": "<ISO or null>", "notes": "<text or null>",
     "phases": [{"label": "...", "fr": "...", "when": "before|window|after"}],
     "tasks": [{"code": "...", "phase": <index>, "section": "...", "section_fr": "...", "title": "...", "title_fr": "...",
                "team": "...", "owner": "...", "kind": "manual|check|job|decision", "minutes": <int>,
                "after": "<codes, comma-separated>", "status": "todo|...", "comments": "...", "due": "<ISO or null>",
                "application": "...", "referent": "...", "contributors": "...", "entity": "...", "file": "..."}],
     "resources": [{"name": "...", "organisation": "...", "role": "...", "email": "...", "phone": "...", "username": "..."}]}

Tasks in plan order; an optional key may be absent or null (a file written before a task had its details —
``application`` … ``file`` — reads as it did; one written before a plan had its people — ``resources`` — holds none).
A person's Liberty user (``username``) is kept by the import only when the installation has it (the route checks it).
What a plan's runs did is not carried, nor when a task was
started or finished (a plan moved to another platform is followed there). :func:`plan_from_file` checks everything a
plan's columns and the store would refuse, and says every problem at once, naming the task.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from liberty.cutover import engine as e
from liberty.cutover import resources as res

FORMAT = "liberty-cutover-plan"
VERSION = 1
MAX_TASKS = 5000
_MAX_PROBLEMS = 12

# the columns' sizes (liberty.cutover.store)
_SIZES = {"name": 200, "template": 64, "app": 64, "label": 120, "fr": 120, "code": 20, "section": 200, "section_fr": 200,
          "team": 60, "owner": 128, "after": 400, **{k: n for k, n in e.DETAILS.items() if n}}
# a person of the plan in the file (liberty.cutover.resources)
_RESOURCE_KEYS = ("name", "organisation", "role", "email", "phone", "username")


def plan_to_file(plan: dict[str, Any], tasks: list[dict[str, Any]], resources: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """The file of a plan (as the store reads it: ``plan`` with its phases, ``tasks`` in plan order, its ``resources``)."""
    return {
        "format": FORMAT, "version": VERSION, "app": plan["app"], "name": plan["name"], "template": plan.get("template") or None,
        "t0": e.iso(e.when(plan.get("t0"))), "end_by": e.iso(e.when(plan.get("end_by"))), "notes": plan.get("notes") or None,
        "phases": [{"label": str(p.get("label") or ""), "fr": str(p.get("fr") or p.get("label") or ""),
                    "when": p.get("when") if p.get("when") in e.WHEN else "window"} for p in plan.get("phases") or []],
        "tasks": [{"code": t["code"], "phase": int(t["phase"]), "section": t.get("section") or "", "section_fr": t.get("section_fr") or None,
                   "title": t.get("title") or "", "title_fr": t.get("title_fr") or None, "team": t.get("team") or None,
                   "owner": t.get("owner") or None, "kind": t.get("kind") or "manual", "minutes": int(t.get("minutes") or 0),
                   "after": ", ".join(e.codes_of(t.get("after"))), "status": t.get("status") or "todo",
                   "comments": t.get("comments") or None, "due": e.iso(e.when(t.get("due"))),
                   **{k: t.get(k) or None for k in e.DETAILS}} for t in tasks],
        "resources": [{k: r.get(k) or None for k in _RESOURCE_KEYS} for r in resources or []],
    }


def file_name(name: str) -> str:
    """``<plan name>.cutover.json`` — the characters a file name cannot hold replaced."""
    safe = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", (name or "").strip()).strip(" .") or "plan"
    return f"{safe[:120]}.cutover.json"


class _Problems:
    """The problems found, said together."""

    def __init__(self) -> None:
        self.items: list[str] = []

    def add(self, text: str) -> None:
        self.items.append(text)

    def raise_any(self) -> None:
        if not self.items:
            return
        shown = self.items[:_MAX_PROBLEMS]
        more = len(self.items) - len(shown)
        raise ValueError("the file cannot be imported: " + "; ".join(shown) + (f"; and {more} more" if more else ""))


def _text(where: str, value: Any, key: str, problems: _Problems, *, required: bool = False) -> str | None:
    """A text of the file: absent or null → None; too long or not a text → a problem."""
    if value is None or value == "":
        if required:
            problems.add(f"{where}: {key} is missing")
        return None
    if not isinstance(value, str):
        problems.add(f"{where}: {key} must be a text")
        return None
    value = value.strip()
    if required and not value:
        problems.add(f"{where}: {key} is missing")
        return None
    size = _SIZES.get(key)
    if size and len(value) > size:
        problems.add(f"{where}: {key} is longer than {size} characters")
        return None
    return value or None


def _moment(where: str, value: Any, key: str, problems: _Problems) -> datetime | None:
    if value is None or value == "":
        return None
    try:
        if isinstance(value, str):
            return e.when(value)
    except ValueError:
        pass
    problems.add(f"{where}: {key} is not a date and time (ISO 8601): {value!r}")
    return None


def _int(value: Any) -> int | None:
    """An integer of the file (``30``, ``30.0``); None when it is not one."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def plan_from_file(data: Any, *, name: str | None = None, reset_status: bool = False) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The plan and its tasks a file holds, checked — ``ValueError`` naming every problem otherwise.

    Returns ``(plan, tasks)``: ``plan`` = ``app``, ``name`` (*name* when given), ``template``, ``t0``, ``end_by``
    (datetimes or None), ``notes``, ``phases``; ``tasks`` in plan order, each with the columns of a plan's task
    (``status`` back to ``todo`` with *reset_status*)."""
    problems = _Problems()
    if not isinstance(data, dict):
        raise ValueError("the file cannot be imported: it is not a cutover plan (a JSON object is expected)")
    if data.get("format") != FORMAT:
        raise ValueError(f"the file cannot be imported: it is not a cutover plan (format {data.get('format')!r}, {FORMAT!r} expected)")
    version = _int(data.get("version"))
    if version is None or version < 1:
        raise ValueError("the file cannot be imported: its version is missing")
    if version > VERSION:
        raise ValueError(f"the file cannot be imported: it was written by a newer Liberty (version {version}; this one reads up to {VERSION})")

    app = _text("the plan", data.get("app"), "app", problems, required=True)
    given = (name or "").strip()
    if given:
        plan_name = _text("the name given", given, "name", problems)
    else:
        plan_name = _text("the plan", data.get("name"), "name", problems, required=True)
    template = _text("the plan", data.get("template"), "template", problems)
    t0 = _moment("the plan", data.get("t0"), "t0", problems)
    end_by = _moment("the plan", data.get("end_by"), "end_by", problems)
    if t0 and end_by and end_by <= t0:
        problems.add("the plan: the go-live must end after it starts (end_by before t0)")
    notes = data.get("notes")
    if notes is not None and not isinstance(notes, str):
        problems.add("the plan: notes must be a text")
        notes = None

    phases: list[dict[str, Any]] = []
    raw_phases = data.get("phases")
    if not isinstance(raw_phases, list) or not raw_phases:
        problems.add("the plan: phases must be a list of at least one phase")
        raw_phases = []
    for i, p in enumerate(raw_phases):
        where = f"phase {i + 1}"
        if not isinstance(p, dict):
            problems.add(f"{where}: not an object")
            phases.append({"label": "", "fr": "", "when": "window"})
            continue
        label = _text(where, p.get("label"), "label", problems)
        fr = _text(where, p.get("fr"), "fr", problems)
        if not (label or fr):
            problems.add(f"{where}: label is missing")
        when = p.get("when")
        if when not in e.WHEN:
            problems.add(f"{where}: when must be one of {', '.join(e.WHEN)} (not {when!r})")
        phases.append({"label": label or fr or "", "fr": fr or label or "", "when": when if when in e.WHEN else "window"})

    raw_tasks = data.get("tasks")
    if raw_tasks is None:
        raw_tasks = []
    if not isinstance(raw_tasks, list):
        problems.add("the plan: tasks must be a list")
        raw_tasks = []
    if len(raw_tasks) > MAX_TASKS:
        problems.add(f"the plan: {len(raw_tasks)} tasks, at most {MAX_TASKS}")
        raw_tasks = []

    codes: list[str] = [str(t.get("code")).strip() if isinstance(t, dict) and isinstance(t.get("code"), str) else "" for t in raw_tasks]
    known = set(codes)
    seen: set[str] = set()
    tasks: list[dict[str, Any]] = []
    for i, t in enumerate(raw_tasks):
        code = codes[i]
        where = f"task {code} (line {i + 1})" if code else f"task at line {i + 1}"
        if not isinstance(t, dict):
            problems.add(f"{where}: not an object")
            continue
        if not code:
            problems.add(f"{where}: code is missing")
        elif len(code) > _SIZES["code"]:
            problems.add(f"{where}: code is longer than {_SIZES['code']} characters")
        elif code in seen:
            problems.add(f"{where}: the code {code} is used by another task")
        seen.add(code)
        phase = _int(t.get("phase"))
        if phase is None or not 0 <= phase < len(phases):
            problems.add(f"{where}: phase must be the index of a phase of the plan (0 to {max(len(phases) - 1, 0)}), not {t.get('phase')!r}")
            phase = 0
        section = _text(where, t.get("section"), "section", problems)
        section_fr = _text(where, t.get("section_fr"), "section_fr", problems)
        title = _text(where, t.get("title"), "title", problems)
        title_fr = _text(where, t.get("title_fr"), "title_fr", problems)
        if not (title or title_fr):
            problems.add(f"{where}: title is missing (what is to be done)")
        team = _text(where, t.get("team"), "team", problems)
        owner = _text(where, t.get("owner"), "owner", problems)
        kind = t.get("kind") or "manual"
        if kind not in e.KINDS:
            problems.add(f"{where}: kind must be one of {', '.join(e.KINDS)} (not {kind!r})")
        raw_minutes = t.get("minutes")
        minutes = 0 if raw_minutes is None else _int(raw_minutes)
        if minutes is None or minutes < 0:
            problems.add(f"{where}: minutes must be a whole number, 0 or more (not {raw_minutes!r})")
            minutes = 0
        raw_after = t.get("after")
        if isinstance(raw_after, list) and all(isinstance(x, str) for x in raw_after):
            raw_after = ", ".join(raw_after)
        if raw_after is not None and not isinstance(raw_after, str):
            problems.add(f"{where}: after must be a text (codes separated by commas)")
            raw_after = ""
        waits = e.codes_of(raw_after)
        unknown = [x for x in waits if x not in known]
        if unknown:
            problems.add(f"{where}: waits for {', '.join(unknown)}, no such task in the file")
        if code and code in waits:
            problems.add(f"{where}: waits for itself")
        after = ", ".join(dict.fromkeys(waits))
        if len(after) > _SIZES["after"]:
            problems.add(f"{where}: after is longer than {_SIZES['after']} characters")
        status = t.get("status") or "todo"
        if status not in e.STATUSES:
            problems.add(f"{where}: status must be one of {', '.join(e.STATUSES)} (not {status!r})")
        comments = t.get("comments")
        if comments is not None and not isinstance(comments, str):
            problems.add(f"{where}: comments must be a text")
            comments = None
        due = _moment(where, t.get("due"), "due", problems)
        details = {k: _text(where, t.get(k), k, problems) for k in e.DETAILS}
        tasks.append({"code": code, "phase": phase, "section": section or section_fr or "", "section_fr": section_fr or section,
                      "title": title or title_fr or "", "title_fr": title_fr or title, "team": team, "owner": owner,
                      "kind": kind if kind in e.KINDS else "manual", "minutes": minutes, "after": after or None,
                      "status": "todo" if reset_status or status not in e.STATUSES else status,
                      "comments": comments or None, "due": due, **details})
    resources = _resources(data.get("resources"), problems)
    problems.raise_any()
    plan = {"app": app, "name": plan_name, "template": template, "t0": t0, "end_by": end_by, "notes": notes or None, "phases": phases,
            "resources": resources}
    return plan, tasks


def _resources(raw: Any, problems: _Problems) -> list[dict[str, Any]]:
    """The people of the file (an optional key: a file without it holds none), each checked
    (:func:`liberty.cutover.resources.clean`): a name each, once whatever its case, a Liberty user linked once."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        problems.add("the plan: resources must be a list")
        return []
    if len(raw) > res.MAX_RESOURCES:
        problems.add(f"the plan: {len(raw)} resources, at most {res.MAX_RESOURCES}")
        return []
    out: list[dict[str, Any]] = []
    names: set[str] = set()
    users: set[str] = set()
    for i, r in enumerate(raw):
        where = f"resource {r['name'].strip()} (line {i + 1})" if isinstance(r, dict) and isinstance(r.get("name"), str) and r["name"].strip() else f"resource at line {i + 1}"
        if not isinstance(r, dict):
            problems.add(f"{where}: not an object")
            continue
        wrong = [k for k in _RESOURCE_KEYS if r.get(k) is not None and not isinstance(r.get(k), str)]
        if wrong:
            problems.add(f"{where}: {', '.join(wrong)} must be a text")
            continue
        try:
            clean = res.clean({k: r.get(k) for k in _RESOURCE_KEYS})
        except ValueError as exc:
            problems.add(f"{where}: {exc}")
            continue
        if res.key(clean["name"]) in names:
            problems.add(f"{where}: the name {clean['name']} is used by another resource")
            continue
        if clean["username"] and res.key(clean["username"]) in users:
            problems.add(f"{where}: the Liberty user {clean['username']} is linked to another resource")
            continue
        names.add(res.key(clean["name"]))
        if clean["username"]:
            users.add(res.key(clean["username"]))
        out.append({k: clean[k] for k in _RESOURCE_KEYS})
    return out
