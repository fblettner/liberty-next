"""``liberty.cutover.transfer`` — a cutover plan as a file, to move it to another installation.

* round trip: a plan exported then imported (into another environment) has the same phases, tasks, owners, comments,
  waits, statuses (or every status back to do), due dates, details (application … file); runs and start / finish times
  are not carried; a file written before the details reads as before;
* refusals, naming the task: not the format, a newer version, an unknown phase / kind / status, a wait for an unknown
  code, a code used twice, negative minutes, a text longer than its column, a wrong date, the end before T0;
* the file name.
"""

from __future__ import annotations

import asyncio
import copy
import json
from datetime import UTC, datetime, timedelta

import pytest

from liberty.connectors.config import PoolConfig
from liberty.connectors.db import PoolRegistry
from liberty.cutover import CutoverStore
from liberty.cutover.transfer import FORMAT, file_name, plan_from_file, plan_to_file

T0 = datetime(2027, 3, 5, 19, 0, tzinfo=UTC)

TEMPLATE = {
    "id": "tiny", "label": "Tiny", "fr": "Petite",
    "phases": [
        {"label": "Prep", "fr": "Prép", "when": "before",
         "sections": [{"label": "A", "fr": "A fr", "days": -7, "tasks": [["CNC", 60, "manual", "prep", "prép"]]}]},
        {"label": "Freeze", "fr": "Gel", "when": "window",
         "sections": [{"label": "F", "fr": "F fr", "tasks": [["CNC", 30, "manual", "stop", "arrêt"], ["DBA", 60, "check", "backup", "sauvegarde"]]}]},
    ],
}


# The pool registries the helper opens, closed after each test (a SQLite connection left open is one its driver
# warns about when it is collected).
_REGISTRIES: list = []


@pytest.fixture(autouse=True)
def _close_pools():
    yield
    while _REGISTRIES:
        asyncio.run(_REGISTRIES.pop().dispose())


def _store(tmp_path) -> CutoverStore:
    pools = PoolRegistry({"default": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'c.db'}")})
    _REGISTRIES.append(pools)
    store = CutoverStore(pools, "default", templates=lambda app, tid: TEMPLATE if (app, tid) == ("erp", "tiny") else None)
    asyncio.run(store.create_schema())
    return store


def _file(**over) -> dict:
    data = {"format": FORMAT, "version": 1, "app": "erp", "name": "Go-live", "template": None, "t0": "2027-03-05T19:00:00Z", "end_by": None,
            "notes": None, "phases": [{"label": "Prep", "fr": "Prép", "when": "before"}, {"label": "Window", "fr": "Fenêtre", "when": "window"}],
            "tasks": [{"code": "1.1.01", "phase": 0, "section": "A", "title": "prep", "kind": "manual", "minutes": 60, "after": "", "status": "done",
                       "due": "2027-02-26T19:00:00Z"},
                      {"code": "2.1.01", "phase": 1, "section": "F", "title": "stop", "title_fr": "arrêt", "team": "CNC", "owner": "fb", "kind": "job",
                       "minutes": 30, "after": "1.1.01", "status": "in_progress", "comments": "slow"}]}
    data.update(over)
    return data


def test_round_trip(tmp_path) -> None:
    store = _store(tmp_path)

    async def go():
        pid = await store.create("erp", "", "fb", name="Go-live", template_id="tiny", t0=T0.isoformat(), end_by=(T0 + timedelta(hours=6)).isoformat())
        await store.save_plan("erp", "", pid, {"notes": "the notes"})
        d = await store.plan("erp", "", pid)
        backup = next(t for t in d["tasks"] if t["code"] == "2.1.02")
        await store.save_task("erp", "", pid, {**backup, "owner": "alice", "comments": "took 70 min", "after": "2.1.01, 1.1.01",
                                               "application": "JDE", "referent": "Anna", "contributors": "bob, carol", "entity": "EU01",
                                               "file": "Setup.xlsx (https://example.com/s/setup.xlsx)"})
        await store.set_status("erp", "", pid, backup["id"], "done")
        await store.run_start("erp", "", "fb", pid, kind="rehearsal")
        before = await store.plan("erp", "", pid)
        data = json.loads(json.dumps(plan_to_file(before["plan"], before["tasks"])))      # through JSON, as a file
        kept = await store.import_plan("erp", "other_db", "bob", *plan_from_file(data))
        reset = await store.import_plan("erp", "other_db", "bob", *plan_from_file(data, name="Moved", reset_status=True))
        return before, data, await store.plan("erp", "other_db", kept), await store.plan("erp", "other_db", reset), await store.runs("erp", "other_db", kept)

    before, data, after, fresh, runs = asyncio.run(go())
    assert data["format"] == FORMAT and data["version"] == 1 and data["app"] == "erp" and data["template"] == "tiny"
    assert [t["code"] for t in data["tasks"]] == ["1.1.01", "2.1.01", "2.1.02"]           # plan order
    fields = ("code", "phase", "section", "section_fr", "title", "title_fr", "team", "owner", "kind", "minutes", "after", "status", "comments", "due",
              "application", "referent", "contributors", "entity", "file")
    sent = next(t for t in data["tasks"] if t["code"] == "2.1.02")
    assert (sent["application"], sent["referent"], sent["contributors"], sent["entity"], sent["file"]) == (
        "JDE", "Anna", "bob, carol", "EU01", "Setup.xlsx (https://example.com/s/setup.xlsx)")
    assert next(t for t in data["tasks"] if t["code"] == "2.1.01")["application"] is None
    assert [{k: t[k] for k in fields} for t in after["tasks"]] == [{k: t[k] for k in fields} for t in before["tasks"]]
    moved = next(t for t in after["tasks"] if t["code"] == "2.1.02")
    assert moved["owner"] == "alice" and moved["comments"] == "took 70 min" and moved["after"] == "2.1.01, 1.1.01" and moved["status"] == "done"
    assert moved["started_at"] is None and moved["finished_at"] is None                    # when it happened is not carried
    assert after["plan"]["phases"] == before["plan"]["phases"] and after["plan"]["notes"] == "the notes"
    assert after["plan"]["t0"] == before["plan"]["t0"] and after["plan"]["end_by"] == before["plan"]["end_by"]
    assert after["plan"]["name"] == "Go-live" and after["plan"]["state"] == "draft" and after["plan"]["created_by"] == "bob"
    assert after["plan"]["environment"] == "other_db" and runs == []                       # the runs stay behind
    assert fresh["plan"]["name"] == "Moved" and {t["status"] for t in fresh["tasks"]} == {"todo"}
    assert next(t for t in fresh["tasks"] if t["code"] == "2.1.02")["comments"] == "took 70 min"


def test_a_file_read() -> None:
    plan, tasks = plan_from_file(_file())
    assert plan["app"] == "erp" and plan["t0"] == datetime(2027, 3, 5, 19, 0, tzinfo=UTC) and plan["end_by"] is None
    assert tasks[0]["section_fr"] == "A" and tasks[0]["title_fr"] == "prep" and tasks[0]["status"] == "done"   # the other language filled
    assert tasks[1]["after"] == "1.1.01" and tasks[1]["owner"] == "fb" and tasks[1]["kind"] == "job"
    # optional keys absent or null, an `after` as a list
    bare = _file(tasks=[{"code": "A", "phase": 0, "title": "x"}, {"code": "B", "phase": 1, "title_fr": "y", "after": ["A"], "minutes": None}])
    del bare["template"], bare["notes"], bare["end_by"]
    _, tasks = plan_from_file(bare)
    assert tasks[0]["kind"] == "manual" and tasks[0]["minutes"] == 0 and tasks[0]["status"] == "todo" and tasks[0]["due"] is None
    assert tasks[1]["after"] == "A" and tasks[1]["title"] == "y"
    assert {k: tasks[0][k] for k in ("application", "referent", "contributors", "entity", "file")} == dict.fromkeys(
        ("application", "referent", "contributors", "entity", "file"))                      # a file written before the details
    _, tasks = plan_from_file(_with_task(1, application=" JDE ", entity="ALL", file="https://example.com/x", contributors=None))
    assert (tasks[1]["application"], tasks[1]["entity"], tasks[1]["file"], tasks[1]["contributors"]) == ("JDE", "ALL", "https://example.com/x", None)
    assert plan_from_file(_file(tasks=[]))[1] == []


@pytest.mark.parametrize(("data", "message"), [
    ("[]", "a JSON object"),
    ({"format": "other", "version": 1}, "not a cutover plan"),
    ({"format": FORMAT}, "version is missing"),
    ({"format": FORMAT, "version": 2}, "newer Liberty"),
])
def test_not_a_plan(data, message) -> None:
    with pytest.raises(ValueError, match=message):
        plan_from_file(json.loads(data) if isinstance(data, str) else data)


def _with_task(i: int, **over) -> dict:
    data = _file()
    data["tasks"][i].update(over)
    return data


@pytest.mark.parametrize(("data", "message"), [
    (_with_task(1, after="1.1.01, 9.9.99"), r"task 2\.1\.01 \(line 2\): waits for 9\.9\.99, no such task"),
    (_with_task(1, code="1.1.01", after=""), r"task 1\.1\.01 \(line 2\): the code 1\.1\.01 is used by another task"),
    (_with_task(1, after="2.1.01"), r"task 2\.1\.01 \(line 2\): waits for itself"),
    (_with_task(1, phase=2), r"task 2\.1\.01 \(line 2\): phase must be the index"),
    (_with_task(1, kind="call"), r"kind must be one of manual, check, job, decision"),
    (_with_task(1, status="started"), r"status must be one of"),
    (_with_task(1, minutes=-5), r"minutes must be a whole number, 0 or more"),
    (_with_task(1, minutes="30"), r"minutes must be a whole number"),
    (_with_task(1, team="x" * 61), r"team is longer than 60 characters"),
    (_with_task(1, application="x" * 121), r"application is longer than 120 characters"),
    (_with_task(1, contributors="x" * 401), r"contributors is longer than 400 characters"),
    (_with_task(1, entity=3), r"entity must be a text"),
    (_with_task(1, code="x" * 21), r"code is longer than 20 characters"),
    (_with_task(1, due="next week"), r"due is not a date and time"),
    (_with_task(1, title=None, title_fr=""), r"title is missing"),
    (_with_task(0, code=""), r"task at line 1: code is missing"),
    (_file(phases=[{"label": "P", "when": "during"}]), r"phase 1: when must be one of before, window, after"),
    (_file(phases=[]), r"phases must be a list of at least one phase"),
    (_file(name=" "), r"the plan: name is missing"),
    (_file(app=None), r"the plan: app is missing"),
    (_file(end_by="2027-03-05T18:00:00Z"), r"must end after it starts"),
])
def test_refusals_name_the_problem(data, message) -> None:
    with pytest.raises(ValueError, match=message):
        plan_from_file(data)


def test_every_problem_said_at_once() -> None:
    data = _file()
    data["tasks"][0]["kind"] = "nope"
    data["tasks"][1]["after"] = "ZZ"
    with pytest.raises(ValueError) as caught:
        plan_from_file(data)
    assert "task 1.1.01 (line 1): kind" in str(caught.value) and "task 2.1.01 (line 2): waits for ZZ" in str(caught.value)
    many = _file(tasks=[{"code": f"T{i}", "phase": 0, "title": "x", "kind": "bad"} for i in range(30)])
    with pytest.raises(ValueError, match="and 18 more"):
        plan_from_file(many)


def test_a_name_given_wins_and_the_wrong_application_is_refused(tmp_path) -> None:
    plan, _ = plan_from_file(_file(name=""), name="  Taken  ")
    assert plan["name"] == "Taken"
    store = _store(tmp_path)
    with pytest.raises(ValueError, match="application 'crm'"):
        asyncio.run(store.import_plan("erp", "", "fb", *plan_from_file(_file(app="crm"))))
    data = copy.deepcopy(_file())
    assert plan_from_file(data) and data == _file()                                       # the file is left as it is


def test_file_name() -> None:
    assert file_name("Go-live 2027") == "Go-live 2027.cutover.json"
    assert file_name('a/b:c*?"<>|') == "a_b_c_.cutover.json"
    assert file_name("  ") == "plan.cutover.json"
    assert file_name("Bascule été") == "Bascule été.cutover.json"


def test_the_people_travel_with_the_plan(tmp_path) -> None:
    """``resources`` in the file: exported with the plan, imported with it (a file without them holds none); each
    checked — a name, once whatever its case, an e-mail that is one, a Liberty user linked once."""
    store = _store(tmp_path)

    async def go():
        pid = await store.create("erp", "", "fb", name="Go-live", template_id="tiny")
        await store.save_resource("erp", "", pid, {"name": "Anna", "organisation": "ACME", "role": "Key user", "email": "anna@acme.example", "username": "anna"})
        await store.save_resource("erp", "", pid, {"name": "Bob", "phone": "+33 1"})
        d = await store.plan("erp", "", pid)
        data = json.loads(json.dumps(plan_to_file(d["plan"], d["tasks"], d["resources"])))
        assert data["resources"] == [{"name": "Anna", "organisation": "ACME", "role": "Key user", "email": "anna@acme.example", "phone": None, "username": "anna"},
                                     {"name": "Bob", "organisation": None, "role": None, "email": None, "phone": "+33 1", "username": None}]
        plan, tasks = plan_from_file(data)
        moved = await store.import_plan("erp", "other", "fb", plan, tasks)
        again = await store.plan("erp", "other", moved)
        assert [(r["name"], r["organisation"], r["username"]) for r in again["resources"]] == [("Anna", "ACME", "anna"), ("Bob", None, None)]
        older = {k: v for k, v in data.items() if k != "resources"}
        assert plan_from_file(older)[0]["resources"] == []

    asyncio.run(go())


@pytest.mark.parametrize(("resources", "message"), [
    ("Anna", r"resources must be a list"),
    ([{"name": ""}], r"resource at line 1: a resource needs a name"),
    ([{"name": "Anna"}, {"name": " anna "}], r"resource anna \(line 2\): the name anna is used by another resource"),
    ([{"name": "Anna", "email": "not an address"}], r"is not an e-mail address"),
    ([{"name": "Anna, Bob"}], r"cannot hold , ; or /"),
    ([{"name": "x" * 129}], r"the name is longer than 128 characters"),
    ([{"name": "Anna", "phone": 33}], r"phone must be a text"),
    ([{"name": "Anna", "username": "fb"}, {"name": "Bob", "username": "FB"}], r"the Liberty user FB is linked to another resource"),
])
def test_people_refused_by_name(resources, message) -> None:
    with pytest.raises(ValueError, match=message):
        plan_from_file(_file(resources=resources))
