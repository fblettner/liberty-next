"""``liberty.cutover`` — the engine, the templates the applications ship, the store.

* the engine: a plan from a template (codes, the window's tasks chained, ``with``, due dates), the timeline and its
  critical path, a loop of waits, a run's real durations, what may start, where it stands (:func:`projection`);
* the templates: found in ``plugins/<app>/cutover``, ordered, a migration section one section per object;
* the store (SQLite): a plan made, read, changed, its tasks changed and removed (the chain kept), moved with T0, kept per
  application and environment; a run started, followed, compared, its durations taken; an older plan's languages.
"""

from __future__ import annotations

import asyncio
import textwrap
from datetime import UTC, datetime, timedelta

import pytest

from liberty.connectors.config import PoolConfig
from liberty.connectors.db import PoolRegistry
from liberty.cutover import CutoverStore
from liberty.cutover import engine as e
from liberty.cutover.templates import template_of, templates_for

T0 = datetime(2027, 3, 5, 19, 0, tzinfo=UTC)

TEMPLATE = """
id = "tiny"
order = 1
label = "Tiny upgrade"
fr = "Petite montée"
description = "A short one."
description_fr = "Une courte."

[[phases]]
label = "Prep"
fr = "Prép"
when = "before"
[[phases.sections]]
label = "A"
fr = "A fr"
days = -7
tasks = [["CNC", 60, "manual", "prep", "prép"]]

[[phases]]
label = "Freeze"
fr = "Gel"
when = "window"
[[phases.sections]]
label = "F"
fr = "F fr"
tasks = [["CNC", 30, "manual", "stop", "arrêt"], ["DBA", 60, "manual", "backup", "sauvegarde"], ["Ops", 120, "manual", "interfaces", "interfaces", "with"]]

[[phases]]
label = "Run"
fr = "Lancement"
when = "window"
[[phases.sections]]
label = "Migration"
fr = "Reprise"
objects = [["Items", "Articles", 90], ["Customers", "Clients", 40]]
steps = [["Data", 0, "manual", "Load", "Charger"], ["Finance", 15, "check", "Reconcile", "Rapprocher"]]

[[phases]]
label = "Care"
fr = "Suivi"
when = "after"
[[phases.sections]]
label = "H"
fr = "H fr"
days = 2
tasks = [["CNC", 60, "manual", "watch", "surveiller"]]
"""


@pytest.fixture
def root(tmp_path):
    folder = tmp_path / "plugins" / "erp" / "cutover"
    folder.mkdir(parents=True)
    (folder / "tiny.toml").write_text(textwrap.dedent(TEMPLATE))
    (folder / "big.toml").write_text('id = "big"\norder = 2\nlabel = "Big"\n[[phases]]\nlabel = "W"\nwhen = "window"\n')
    (folder / "broken.toml").write_text("id = [")
    return tmp_path / "plugins"


def test_templates_are_found_ordered_and_expanded(root) -> None:
    assert [t["id"] for t in templates_for("erp", root)] == ["tiny", "big"]          # a broken file is said and left out
    assert templates_for("other", root) == [] and templates_for("../erp", root) == []
    t = template_of("erp", "tiny", root)
    assert [s["label"] for s in t["phases"][2]["sections"]] == ["Migration — Items", "Migration — Customers"]
    s = e.template_summary(t, "fr")
    assert s["label"] == "Petite montée" and s["tasks"] == 9 and s["phases"] == 4
    assert s["sections"].count("Reprise") == 1                                     # a migration's objects: its name once


def test_a_plan_from_a_template(root) -> None:
    tasks = e.tasks_from_template(template_of("erp", "tiny", root), T0)
    by = {t["code"]: t for t in tasks}
    assert list(by)[:4] == ["1.1.01", "2.1.01", "2.1.02", "2.1.03"]
    assert by["2.1.02"]["after"] == "2.1.01" and by["2.1.03"]["after"] == "2.1.01"       # "with": what the one before waits for
    assert by["3.1.01"]["after"] == "2.1.03" and by["3.1.01"]["minutes"] == 90 and by["3.1.01"]["title_fr"] == "Charger — Articles"
    assert by["1.1.01"]["due"] == T0 - timedelta(days=7) and by["4.1.01"]["due"] == T0 + timedelta(days=2) and by["2.1.01"]["due"] is None


def test_the_timeline_and_its_critical_path(root) -> None:
    t = template_of("erp", "tiny", root)
    tasks = e.tasks_from_template(t, T0)
    s = e.schedule(T0, T0 + timedelta(hours=6), [{"when": p["when"]} for p in t["phases"]], tasks)
    x = s["tasks"]
    assert (x["2.1.01"]["start"], x["2.1.02"]["start"], x["2.1.03"]["start"], x["3.1.01"]["start"]) == (0, 30, 30, 150)
    assert s["summary"]["minutes"] == 150 + 90 + 15 + 40 + 15
    assert x["2.1.03"]["critical"] and not x["2.1.02"]["critical"]
    assert s["summary"]["allowed"] == 360 and s["summary"]["fits"] and s["summary"]["margin"] == 50
    loop = e.schedule(None, None, [{"when": "window"}], [{"code": "a", "phase": 0, "minutes": 5, "after": "b"}, {"code": "b", "phase": 0, "minutes": 5, "after": "a"}])
    assert loop["summary"]["cycle"] == ["a", "b"]


def test_a_run_against_its_plan() -> None:
    phases = [{"when": "window"}, {"when": "window"}]
    tasks = [{"code": "a", "phase": 0, "minutes": 60, "after": "", "status": "done", "started_at": T0.isoformat(), "finished_at": (T0 + timedelta(minutes=90)).isoformat()},
             {"code": "b", "phase": 0, "minutes": 30, "after": "a", "status": "in_progress", "started_at": (T0 + timedelta(minutes=90)).isoformat()},
             {"code": "c", "phase": 0, "minutes": 10, "after": "a", "status": "todo"},
             {"code": "d", "phase": 1, "minutes": 20, "after": "", "status": "todo"}]
    now = T0 + timedelta(minutes=100)
    assert [e.actual_minutes(t, now) for t in tasks] == [90, 30, 10, 20]
    assert e.ready(tasks, phases) == ["c"]
    p = e.projection(T0, now, phases, tasks)
    assert (p["planned"], p["expected"], p["behind"], p["elapsed"]) == (110, 140, 30, 100)
    assert e.projection(T0, T0 + timedelta(minutes=500), phases, tasks)["expected"] >= 500
    assert e.phase_spans(tasks) == {0: 90}


# The pool registries the helper opens, closed after each test (a SQLite connection left open is one its driver
# warns about when it is collected).
_REGISTRIES: list = []


@pytest.fixture(autouse=True)
def _close_pools():
    yield
    while _REGISTRIES:
        asyncio.run(_REGISTRIES.pop().dispose())


def _store(tmp_path, root) -> CutoverStore:
    pools = PoolRegistry({"default": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'c.db'}")})
    _REGISTRIES.append(pools)
    store = CutoverStore(pools, "default", templates=lambda app, tid: template_of(app, tid, root))
    asyncio.run(store.create_schema())
    return store


def test_plans_kept_per_application_and_environment(tmp_path, root) -> None:
    store = _store(tmp_path, root)

    async def go():
        a = await store.create("erp", "", "fb", name="Main", template_id="tiny", t0=T0.isoformat(), end_by=(T0 + timedelta(hours=6)).isoformat())
        await store.create("erp", "second_db", "fb", name="Other db")
        await store.create("crm", "", "fb", name="Other app")
        assert [p["name"] for p in await store.plans("erp", "")] == ["Main"]
        with pytest.raises(LookupError):
            await store.plan("erp", "second_db", a)
        with pytest.raises(ValueError, match="no template"):
            await store.create("crm", "", "fb", name="x", template_id="tiny")
        return a

    plan_id = asyncio.run(go())
    d = asyncio.run(store.plan("erp", "", plan_id))
    assert d["progress"]["total"] == 9 and d["summary"]["fits"] and "CNC" in d["teams"]
    assert d["plan"]["phases"][0] == {"label": "Prep", "fr": "Prép", "when": "before"}


def test_a_plan_changed(tmp_path, root) -> None:
    store = _store(tmp_path, root)

    async def go():
        pid = await store.create("erp", "", "fb", name="Main", template_id="tiny", t0=T0.isoformat(), end_by=(T0 + timedelta(hours=6)).isoformat())
        d = await store.plan("erp", "", pid)
        first = next(t for t in d["tasks"] if t["code"] == "2.1.01")
        new = await store.save_task("erp", "", pid, {"phase": 1, "section": "F", "title": "check queues", "kind": "check", "minutes": 5, "after": "2.1.01"})
        with pytest.raises(ValueError, match="no task 9.9.99"):
            await store.save_task("erp", "", pid, {"phase": 1, "title": "x", "after": "9.9.99"})
        await store.set_status("erp", "", pid, first["id"], "in_progress")
        await store.set_status("erp", "", pid, first["id"], "done", "ok")
        d = await store.plan("erp", "", pid)
        added = next(t for t in d["tasks"] if t["id"] == new)
        assert added["code"] == "2.1.04" and added["timeline"]["start"] == 30
        done = next(t for t in d["tasks"] if t["id"] == first["id"])
        assert done["status"] == "done" and done["started_at"] and done["finished_at"] and done["comments"] == "ok"
        await store.delete_task("erp", "", pid, first["id"])
        d = await store.plan("erp", "", pid)
        assert next(t for t in d["tasks"] if t["code"] == "2.1.02")["after"] == ""            # waited for 2.1.01: now for what it waited for
        prep = next(t for t in d["tasks"] if t["due"])
        await store.save_plan("erp", "", pid, {"t0": (T0 + timedelta(days=7)).isoformat()})
        d = await store.plan("erp", "", pid)
        assert datetime.fromisoformat(next(t for t in d["tasks"] if t["id"] == prep["id"])["due"]) == datetime.fromisoformat(prep["due"]) + timedelta(days=7)
        assert datetime.fromisoformat(d["plan"]["end_by"]) == T0 + timedelta(days=7, hours=6)    # the window moved whole
        await store.delete_plan("erp", "", pid)
        assert await store.plans("erp", "") == []

    asyncio.run(go())


def test_a_run_followed_compared_and_taken(tmp_path, root) -> None:
    store = _store(tmp_path, root)

    async def go():
        pid = await store.create("erp", "", "fb", name="Main", template_id="tiny", t0=T0.isoformat())
        run_id = await store.run_start("erp", "", "fb", pid, target="PY")
        live = await store.run("erp", "", run_id)
        assert live["run"]["name"] == "Rehearsal 1" and len(live["tasks"]) == 7 and live["ready"] == ["2.1.01"]
        rt = {t["code"]: t for t in live["tasks"]}
        await store.run_status("erp", "", "fb", run_id, rt["2.1.01"]["id"], "in_progress")
        done = await store.run_status("erp", "", "fb", run_id, rt["2.1.01"]["id"], "done", "late notice")
        assert done["freed"] == ["2.1.02", "2.1.03"]
        await store.run_event("erp", "", "fb", run_id, "note", "freeze notice sent late")
        live = await store.run("erp", "", run_id)
        assert [x["event"] for x in live["events"]][:3] == ["note", "done", "in_progress"] and live["progress"]["done"] == 1
        cmp_ = await store.compare("erp", "", pid)
        assert cmp_["runs"][0]["lessons"] == [{"code": "2.1.01", "comments": "late notice"}, {"code": "", "comments": "freeze notice sent late"}]
        assert await store.take_durations("erp", "", pid, run_id) == 1
        assert next(t for t in (await store.plan("erp", "", pid))["tasks"] if t["code"] == "2.1.01")["minutes"] == 5
        await store.run_end("erp", "", "fb", run_id, "done")
        with pytest.raises(ValueError, match="run is over"):
            await store.run_status("erp", "", "fb", run_id, rt["2.1.02"]["id"], "done")
        assert (await store.runs("erp", "", pid))[0]["state"] == "done"
        golive = await store.run_start("erp", "", "fb", pid, kind="golive")
        assert (await store.plan("erp", "", pid))["plan"]["state"] == "running"
        await store.delete_plan("erp", "", pid)                                              # its runs go with it
        with pytest.raises(LookupError):
            await store.run("erp", "", golive)

    asyncio.run(go())


DETAILED = """
id = "detailed"
label = "Detailed"
[[phases]]
label = "W"
when = "window"
[[phases.sections]]
label = "F"
application = "JDE"
entity = "ALL"
tasks = [["CNC", 30, "manual", "stop", "arrêt"],
         ["DBA", 60, "manual", "backup", "sauvegarde", "with", {entity = "EU01", referent = "Anna", contributors = "fb, bob", file = "setup.xlsx"}]]
[[phases.sections]]
label = "Migration"
objects = [["Items", "Articles", 90, {entity = "EU01"}], ["Customers", "Clients", 40]]
steps = [["Data", 0, "manual", "Load", "Charger", {application = "LEGACY"}], ["Finance", 15, "check", "Reconcile", "Rapprocher"]]
"""


def test_a_task_s_details_from_its_template(tmp_path, root) -> None:
    """application / referent / contributors / entity / file: from the section, then an inline table ending the row
    (a migration's object and step too); kept by the store, copied into a run, changed with the task."""
    (root / "erp" / "cutover" / "detailed.toml").write_text(textwrap.dedent(DETAILED))
    t = template_of("erp", "detailed", root)
    by = {x["code"]: x for x in e.tasks_from_template(t, None)}
    assert (by["1.1.01"]["application"], by["1.1.01"]["entity"], by["1.1.01"]["referent"]) == ("JDE", "ALL", None)
    second = by["1.1.02"]
    assert (second["application"], second["entity"], second["referent"], second["contributors"], second["file"]) == ("JDE", "EU01", "Anna", "fb, bob", "setup.xlsx")
    assert second["after"] == by["1.1.01"]["after"]                                           # "with" still read before the table
    assert (by["1.2.01"]["application"], by["1.2.01"]["entity"], by["1.2.02"]["application"], by["1.2.02"]["entity"]) == ("LEGACY", "EU01", None, "EU01")
    assert by["1.3.01"]["entity"] is None and by["1.3.01"]["minutes"] == 40
    assert e.template_summary(t)["tasks"] == 6
    store = _store(tmp_path, root)

    async def go():
        pid = await store.create("erp", "", "fb", name="D", template_id="detailed", t0=T0.isoformat())
        d = await store.plan("erp", "", pid)
        task = next(x for x in d["tasks"] if x["code"] == "1.1.02")
        assert (task["entity"], task["contributors"], task["file"]) == ("EU01", "fb, bob", "setup.xlsx")
        await store.save_task("erp", "", pid, {**task, "application": " Excel ", "entity": "", "file": "x" * 5000, "referent": "r" * 300})
        task = next(x for x in (await store.plan("erp", "", pid))["tasks"] if x["code"] == "1.1.02")
        assert task["application"] == "Excel" and task["entity"] is None and len(task["file"]) == 5000 and len(task["referent"]) == 200
        run_id = await store.run_start("erp", "", "fb", pid)
        copied = next(x for x in (await store.run("erp", "", run_id))["tasks"] if x["code"] == "1.1.02")
        assert (copied["application"], copied["contributors"]) == ("Excel", "fb, bob")

    asyncio.run(go())


def test_people_of_and_details_of() -> None:
    assert e.people_of("fb, bob; Jean Dupont / fb,,") == ["fb", "bob", "Jean Dupont"]
    assert e.people_of(None) == [] and e.people_of(" ") == []
    assert e.details_of({"application": "JDE", "entity": "A"}, {"entity": " B ", "file": ""}, None) == {
        "application": "JDE", "referent": None, "contributors": None, "entity": "B", "file": None}


def test_an_older_plan_gets_both_languages(root) -> None:
    t = template_of("erp", "tiny", root)
    known = e.tasks_from_template(t, None)
    a = known[0]
    plan = {"phases": [{"label": "Prép", "when": "before"}]}
    tasks = [{"code": a["code"], "title": a["title_fr"], "title_fr": None, "section": a["section_fr"], "section_fr": None},
             {"code": "9.9.99", "title": "mine", "title_fr": None, "section": "x", "section_fr": None}]
    e.with_languages(plan, tasks, t)
    assert (tasks[0]["title"], tasks[0]["title_fr"]) == (a["title"], a["title_fr"]) and tasks[1]["title_fr"] is None
    assert plan["phases"][0] == {"label": "Prep", "fr": "Prép", "when": "before"}


def test_status_times_and_codes() -> None:
    started = e.status_times({}, "in_progress")
    assert started["started_at"] and started["finished_at"] is None
    assert e.status_times({"started_at": started["started_at"].isoformat()}, "todo") == {"status": "todo", "started_at": None, "finished_at": None}
    tasks = [{"code": "2.1.01", "phase": 1, "section": "F"}, {"code": "2.1.04", "phase": 1, "section": "F"}]
    assert e.next_code(tasks, 1, "F") == "2.1.05" and e.next_code(tasks, 1, "G") == "2.2.01"


def test_sample_plans_one_per_template_alive_and_replaced(tmp_path, root, monkeypatch) -> None:
    from types import SimpleNamespace

    from liberty.cutover.samples import j_sample_plans

    monkeypatch.setenv("LIBERTY_APPS_DIR", str(root.parent / "config"))
    store = _store(tmp_path, root)
    state = SimpleNamespace(cutover=store)

    async def go():
        await store.create("erp", "", "fb", name="Mine")                                     # not a sample: kept
        first = await j_sample_plans(app_state=state, app="erp")
        assert [p["name"] for p in first["plans"]] == ["Tiny upgrade — sample", "Big — sample"]
        again = await j_sample_plans(app_state=state, app="erp")                              # replaced, not doubled
        names = sorted(p["name"] for p in await store.plans("erp", ""))
        assert names == ["Big — sample", "Mine", "Tiny upgrade — sample"]
        tiny = next(p for p in again["plans"] if p["template"] == "tiny")
        d = await store.plan("erp", "", tiny["plan"])
        assert d["plan"]["state"] == "planned" and d["summary"]["fits"]
        live = await store.run("erp", "", tiny["rehearsal"])
        done = [t for t in live["tasks"] if t["status"] == "done"]
        assert len(done) == 5 and any(t["status"] == "in_progress" for t in live["tasks"])
        assert live["projection"]["elapsed"] > 0 and live["events"][0]["event"] == "note"
        with pytest.raises(ValueError, match="ships no cutover template"):
            await j_sample_plans(app_state=state, app="crm")

    asyncio.run(go())


def test_resources_pure() -> None:
    """``liberty.cutover.resources``: a name matched whatever its case, renamed inside a task's texts (the separators
    kept), counted per role, the Liberty user it is, how it is told and who is notified."""
    from liberty.cutover import resources as res

    assert res.rename_in("Anna; bob / Carl", "BOB", "Robert") == "Anna; Robert / Carl"
    assert res.rename_in("Anna", "anna", "Anna M.") == "Anna M." and res.rename_in("Annabel", "Anna", "x") is None
    tasks = [{"code": "1", "owner": "anna", "referent": "Bob", "contributors": "Carl, ANNA"},
             {"code": "2", "owner": "Bob", "contributors": "Dan / anna"}, {"code": "3", "owner": None}]
    assert res.uses(tasks, "Anna") == {"owner": 1, "referent": 0, "contributor": 2, "tasks": ["1", "2"]}
    assert res.names_in(tasks) == ["anna", "Bob", "Carl", "Dan"]
    assert res.new_names(tasks, [{"name": "BOB"}]) == ["anna", "Carl", "Dan"]
    with pytest.raises(ValueError, match="longer than 400"):
        res.renamed({"code": "1", "contributors": "a, " + "b" * 390}, "a", "x" * 20)
    users = [{"username": "fb", "name": "Franck B", "email": "fb@x.example"}, {"username": "anna", "name": "Anna Martin", "email": "am@x.example"}]
    assert (res.user_for("FB", users), res.user_for("anna martin", users), res.user_for("AM@x.example", users), res.user_for("Zoe", users)) == (
        "fb", "anna", "anna", None)
    assert res.suggestion({"name": "Someone", "email": "FB@x.example"}, users) == "fb"
    assert res.suggestion({"name": "Franck B"}, users) == "fb" and res.suggestion({"name": "Franck B", "username": "fb"}, users) is None
    names = {"fb": "fb", "anna": "anna"}
    assert res.told({"name": "Franck", "username": "fb"}, names) == "liberty" and res.told({"name": "ANNA"}, names) == "liberty"
    assert res.told({"name": "Eve", "email": "e@x.example"}, names) == "email" and res.told({"name": "Eve"}, names) == "none"
    assert res.told({"name": "Gone", "username": "left"}, names) == "none"                  # a user no more
    resources = [{"name": "Franck", "username": "fb"}, {"name": "Eve", "email": "eve@x.example"}, {"name": "Gone", "username": "left", "email": "g@x.example"}]
    assert res.recipients(["franck", "Eve", "Anna", "Zoe", "Gone", "fb"], resources, names) == [
        ("franck", "user:fb", ["portal", "email"]), ("Eve", "email:eve@x.example", ["email"]), ("Anna", "user:anna", ["portal", "email"]),
        ("Gone", "email:g@x.example", ["email"])]                                            # Zoe: nobody; fb: told once already
    assert res.clean({"name": " Anna ", "email": " a@x.example ", "role": ""}) == {
        "name": "Anna", "organisation": None, "role": None, "email": "a@x.example", "phone": None, "username": None, "notes": None}
    for bad, message in (({"name": ""}, "needs a name"), ({"name": "A/B"}, "cannot hold"), ({"name": "A", "email": "a@"}, "not an e-mail")):
        with pytest.raises(ValueError, match=message):
            res.clean(bad)


def test_a_plan_s_resources(tmp_path, root) -> None:
    """Added, unique by name whatever its case, a user linked once; renamed in every task of the plan; removed only when
    confirmed while tasks name it (their texts kept); taken from the tasks' names, linked to the users they are; gone
    with the plan."""
    store = _store(tmp_path, root)

    async def go():
        pid = await store.create("erp", "", "fb", name="Main", template_id="tiny", t0=T0.isoformat())
        d = await store.plan("erp", "", pid)
        by = {t["code"]: t for t in d["tasks"]}
        await store.save_task("erp", "", pid, {**by["2.1.01"], "owner": "anna", "referent": "Bob", "contributors": "Carl; ANNA / fb"})
        await store.save_task("erp", "", pid, {**by["2.1.02"], "owner": "Bob", "contributors": "Anna"})
        assert d["resources"] == []
        first = await store.save_resource("erp", "", pid, {"name": "Anna", "organisation": "ACME", "email": "anna@acme.example"})
        assert first["renamed"] == 0
        with pytest.raises(ValueError, match="already has a resource named"):
            await store.save_resource("erp", "", pid, {"name": " ANNA "})
        bob = await store.save_resource("erp", "", pid, {"name": "Bob", "username": "bob"})
        with pytest.raises(ValueError, match="already linked to Bob"):
            await store.save_resource("erp", "", pid, {"name": "Robert", "username": "BOB"})
        with pytest.raises(LookupError):
            await store.save_resource("erp", "", pid, {"id": 999, "name": "X"})
        done = await store.save_resource("erp", "", pid, {"id": first["id"], "name": "Anna Martin", "organisation": "ACME", "email": "anna@acme.example"})
        assert done["renamed"] == 2
        tasks = {t["code"]: t for t in (await store.plan("erp", "", pid))["tasks"]}
        assert (tasks["2.1.01"]["owner"], tasks["2.1.01"]["contributors"], tasks["2.1.02"]["contributors"]) == ("Anna Martin", "Carl; Anna Martin / fb", "Anna Martin")
        assert (await store.delete_resource("erp", "", pid, bob["id"])) == {"deleted": None, "tasks": 2}     # asked first
        assert (await store.delete_resource("erp", "", pid, bob["id"], force=True)) == {"deleted": bob["id"], "tasks": 2}
        assert (await store.plan("erp", "", pid))["tasks"][1]["referent"] == "Bob"                         # the texts stay

        users = [{"username": "fb", "name": "Franck", "email": "fb@x.example"}, {"username": "carl", "name": "Carl", "email": None}]
        preview = await store.take_from_tasks("erp", "", pid, users)
        assert preview == {"names": ["Bob", "Carl", "fb"], "created": 0, "linked": 0}
        taken = await store.take_from_tasks("erp", "", pid, users, apply=True)
        assert taken == {"names": ["Bob", "Carl", "fb"], "created": 3, "linked": 2}
        rs = {r["name"]: r for r in (await store.resources("erp", "", pid))["resources"]}
        assert (rs["Carl"]["username"], rs["fb"]["username"], rs["Bob"]["username"]) == ("carl", "fb", None)
        assert (await store.take_from_tasks("erp", "", pid, users))["names"] == []
        await store.delete_plan("erp", "", pid)
        other = await store.create("erp", "", "fb", name="Other")
        assert (await store.resources("erp", "", other))["resources"] == []

    asyncio.run(go())
