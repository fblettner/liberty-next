"""An application of the installation as a whole (liberty.applications): which entities are its own, the vendor's
optional applications and the installation's choice; the framework's jobs that add one from the last shipment and
remove one (its data kept) — liberty.jobs.applications."""

from __future__ import annotations

import shutil
import tomllib
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from liberty.applications import (
    CHOICE_FILE,
    VENDOR_FILE,
    application_parts,
    names_application,
    present_applications,
    read_choices,
    record_choice,
    skipped_applications,
)
from liberty.auth.principal import SUPERUSER_ONLY, Principal
from liberty.jobs.steps.base import StepFailed

CONNECTORS = """
[pools.default]
url = "postgresql+asyncpg://liberty@pg/liberty"

[pools.demo]
url = "postgresql+asyncpg://liberty:secret@pg:5432/demo"

[pools.shared_db]
url = "postgresql+asyncpg://liberty@pg/shared"

[connectors.demo]
type = "sql"
pool = "demo"
[connectors.demo.queries.sales_get]
sql = "SELECT 1"

[connectors.demo_api]
type = "api"
applications = ["demo"]
base_url = "http://x"

[connectors.both]
type = "sql"
pool = "shared_db"
applications = ["demo", "main"]

[connectors.main]
type = "sql"
pool = "shared_db"
"""

DICTIONARY = """
[entries.CODE]
label = "Code"
[connectors.demo.entries.AMOUNT]
label = "Amount"
[connectors.demo_api.entries.REF]
label = "Ref"
[connectors.main.entries.USER]
label = "User"
"""

SCREENS = """
[screens.demo.sales]
label = "Sales"
read_query = "sales_get"
[screens.main.users]
label = "Users"
read_query = "users_get"
"""

MENUS = """
[menus.demo]
label = "Demo"
[[menus.demo.items]]
id = "root"
label = "Demo"
[[menus.demo.items]]
id = "sales"
parent = "root"
type = "screen"
target = "sales"

[menus.main]
label = "Main"
[[menus.main.items]]
id = "users"
type = "screen"
target = "users"
"""

DASHBOARDS = """
[dashboards.demo.overview]
label = "Overview"
[dashboards.main.home]
label = "Home"
"""

EXPLORER = """
[explorer.demo.sales]
label = "Sales"
[explorer.main.users]
label = "Users"
"""

AI = """
[ai.demo]
starters = ["What sold?"]
[ai.main]
starters = ["Who?"]
"""

ROLES = """
[roles.demo_viewer]
app = "demo"
label = "Viewer"
permissions = ["menu:demo:*"]
[roles.main_admin]
app = "main"
label = "Admin"
permissions = ["menu:main:*"]
"""

NOTIFICATIONS = """
[notifications.demo_sale]
subject = "Sale"
trigger = { kind = "screen", app = "demo", screen = "sales" }
[notifications.main_user]
subject = "User"
trigger = { kind = "screen", app = "main", screen = "users" }
"""

JOBS = """
[[jobs]]
id = "demo-load"
applications = ["demo"]
tags = ["demo", "load", "install"]
[[jobs.steps]]
type = "python"
name = "load"
callable = "demo.load:run"

[[jobs]]
id = "demo-init"
applications = ["demo"]
tags = ["install"]
install_step = 1
[[jobs.steps]]
type = "python"
name = "init"
callable = "demo.db:init_schema"

[[jobs]]
id = "main-collect"
applications = ["main"]
[[jobs.steps]]
type = "python"
name = "collect"
callable = "main.collect:run"

[[jobs]]
id = "both-sync"
applications = ["demo", "main"]
[[jobs.steps]]
type = "python"
name = "sync"
callable = "main.sync:run"
"""

FILES = {
    "connectors.toml": CONNECTORS, "dictionary.toml": DICTIONARY, "screens.toml": SCREENS, "menus.toml": MENUS,
    "dashboards.toml": DASHBOARDS, "explorer.toml": EXPLORER, "ai.toml": AI, "roles.toml": ROLES,
    "notifications.toml": NOTIFICATIONS,
}


def _docs(**over: str) -> dict[str, Any]:
    return {f: tomllib.loads(over.get(f.replace(".toml", ""), text)) for f, text in FILES.items()}


# ── which entities belong to an application ─────────────────────────────────────────────────
def test_the_parts_of_an_application() -> None:
    parts = application_parts(_docs(), "demo", jobs=tomllib.loads(JOBS))
    assert parts.keys("connectors.toml") == {("connector", "demo"), ("connector", "demo_api"), ("pool", "demo")}
    assert parts.keys("dictionary.toml") == {("entry/demo", "AMOUNT"), ("entry/demo_api", "REF")}
    assert parts.keys("screens.toml") == {("screen/demo", "sales")}
    assert parts.keys("menus.toml") == {("menu_app", "demo"), ("menu_item/demo", "root"), ("menu_item/demo", "sales")}
    assert parts.keys("dashboards.toml") == {("dashboard/demo", "overview")}
    assert parts.keys("explorer.toml") == {("explorer/demo", "sales")}
    assert parts.keys("ai.toml") == {("ai", "demo")}
    assert parts.keys("roles.toml") == {("role_template", "demo_viewer")}
    assert parts.keys("notifications.toml") == {("notification_rule", "demo_sale")}
    assert parts.jobs == ["demo-load", "demo-init"] and parts.pools == ["demo"]
    # what it shares with another application stays, said
    assert any("connector: both" in s for s in parts.shared) and any("job: both-sync" in s for s in parts.shared)
    assert parts.dependents == []
    assert ("pool", "shared_db") not in parts.keys("connectors.toml") and ("pool", "default") not in parts.keys("connectors.toml")


def test_another_applications_use_is_a_dependent_and_keeps_the_pool() -> None:
    screens = SCREENS + '[screens.main.report]\nlabel = "Report"\nconnector = "demo"\nread_query = "sales_get"\n'
    connectors = CONNECTORS + '\n[connectors.main_extra]\ntype = "sql"\npool = "demo"\n'
    parts = application_parts(_docs(screens=screens, connectors=connectors), "demo")
    assert parts.dependents == ["screens.toml — screen/main: report (names 'demo')"]
    assert parts.pools == [] and any("pool: demo (kept: connector main_extra" in s for s in parts.shared)


def test_a_connector_named_after_another_application_is_not_taken() -> None:
    connectors = CONNECTORS + '\n[connectors.lent]\ntype = "sql"\napplications = ["demo"]\n'
    screens = SCREENS + '[screens.lent.x]\nlabel = "X"\nread_query = "x"\n'
    parts = application_parts(_docs(connectors=connectors, screens=screens), "demo")
    assert ("connector", "lent") not in parts.keys("connectors.toml") and any("connector: lent" in s for s in parts.shared)


def test_references_and_prose() -> None:
    assert names_application({"callable": "demo.db:init"}, "demo", ()) == "demo.db:init"
    assert names_application(["sql:demo:sales_get"], "demo", ()) == "sql:demo:sales_get"
    assert names_application({"link": "/screen/demo/sales"}, "demo", ()) == "/screen/demo/sales"
    assert names_application({"connector": "demo_api"}, "demo", {"demo_api"}) == "demo_api"
    assert names_application({"description": "files under plugins/demo/samples", "applications": ["demo"]}, "demo", ()) is None
    assert names_application({"target": "demography"}, "demo", ()) is None


def test_present_applications_leaves_the_frameworks_names_out() -> None:
    docs = _docs(menus=MENUS + '[menus.nomaflow]\nlabel = "Jobs"\n')
    assert present_applications(docs) == {"demo", "main"}


# ── the vendor's declaration, the installation's choice ─────────────────────────────────────
def test_which_applications_an_install_leaves_out() -> None:
    declared = {"demo": {"optional": True}, "main": {}}
    assert skipped_applications(declared, {}, present=set()) == {"demo"}                       # a fresh install
    assert skipped_applications(declared, {}, present={"demo"}) == set()                       # installed before: kept up to date
    assert skipped_applications(declared, {"demo": {"state": "added"}}, present=set()) == set()
    assert skipped_applications(declared, {"main": {"state": "removed"}}, present={"main", "demo"}) == {"main"}


def test_the_choice_is_recorded_beside_the_others(tmp_path: Path) -> None:
    record_choice(tmp_path, "demo", "removed", who="admin")
    record_choice(tmp_path, "main", "added")
    choices = read_choices(tmp_path)
    assert choices["demo"]["state"] == "removed" and choices["demo"]["by"] == "admin" and choices["demo"]["at"]
    assert choices["main"]["state"] == "added"
    assert (tmp_path / CHOICE_FILE).read_text().startswith("# The applications")
    with pytest.raises(ValueError):
        record_choice(tmp_path, "demo", "gone")


def test_only_a_superuser_holds_the_jobs_that_change_the_configuration() -> None:
    assert SUPERUSER_ONLY == {"job:liberty-app-add", "job:liberty-app-remove", "job:liberty-app-import", "job:liberty-app-upgrade-all"}
    everything = Principal(id="1", username="ops", permissions=("*", "job:*", "job:liberty-app-remove", "job:liberty-app-import"))
    assert not everything.has_permission("job:liberty-app-remove") and not everything.has_permission("job:liberty-app-add")
    assert not everything.has_permission("job:liberty-app-import")
    assert everything.has_permission("job:demo-load")
    assert Principal(id="0", username="root", is_superuser=True).has_permission("job:liberty-app-add")


def test_the_builtin_jobs() -> None:
    from liberty.jobs.builtin import APP_ADD_JOB_ID, APP_REMOVE_JOB_ID, builtin_jobs

    jobs = {j.id: j for j in builtin_jobs(SimpleNamespace(license=None))}
    for jid, choices, callable_ in ((APP_ADD_JOB_ID, "applications:addable", "liberty.jobs.applications:add_application"),
                                    (APP_REMOVE_JOB_ID, "applications:removable", "liberty.jobs.applications:remove_application")):
        job = jobs[jid]
        assert job.category == "maintenance" and job.l["fr"] and not job.schedules and not job.applications
        assert job.steps[0].callable == callable_
        (p,) = job.user_params
        assert p.name == "application" and p.required and p.choices_from == choices and p.step == job.steps[0].name
    from liberty.jobs.builtin import APP_IMPORT_JOB_ID

    job = jobs[APP_IMPORT_JOB_ID]
    assert job.steps[0].callable == "liberty.jobs.applications:import_application" and job.category == "maintenance"
    package, trust, older = job.user_params
    assert package.name == "package" and package.required and package.choices_from == "applications:packages"
    assert trust.name == "trust_code" and trust.choices == ["false", "true"] and trust.default == "false"
    assert older.name == "allow_older" and older.choices == ["false", "true"] and older.default == "false"
    assert {f"job:{APP_ADD_JOB_ID}", f"job:{APP_REMOVE_JOB_ID}", f"job:{APP_IMPORT_JOB_ID}", "job:liberty-app-upgrade-all"} == SUPERUSER_ONLY


# ── the jobs: remove, then add back from the last shipment ──────────────────────────────────
def _install(tmp_path: Path) -> SimpleNamespace:
    """A live configuration as `liberty-apps install` leaves it: the files, their shipment under .bundled/, the jobs
    file under plugins/nomaflow and its shipment."""
    config = tmp_path / "config"
    (config / ".bundled" / "plugins" / "nomaflow").mkdir(parents=True)
    for f, text in FILES.items():
        (config / f).write_text(text)
        (config / ".bundled" / f).write_text(text.replace("secret", ""))     # the shipment carries no password
    (config / ".bundled" / VENDOR_FILE).write_text('[applications.demo]\noptional = true\nlabel = "Demo"\n')
    jobs = tmp_path / "plugins" / "nomaflow" / "jobs.toml"
    jobs.parent.mkdir(parents=True)
    jobs.write_text("# the operator's comment\n" + JOBS)
    (config / ".bundled" / "plugins" / "nomaflow" / "jobs.toml").write_text(JOBS)

    def at(name: str) -> SimpleNamespace:
        return SimpleNamespace(config_path=config / f"{name}.toml", pool="default")

    return SimpleNamespace(
        connectors=SimpleNamespace(config_path=config / "connectors.toml", dictionary_path=None, pools_path=None),
        screens=at("screens"), menus=at("menus"), charts=at("charts"), dashboards=at("dashboards"),
        explorer=at("explorer"), ai=at("ai"), interfaces=at("interfaces"), notify=at("notifications"),
        auth=SimpleNamespace(roles_path=config / "roles.toml", pool="default"),
        jobs=SimpleNamespace(config_path=jobs, pool="default"), changesets=SimpleNamespace(pool="default"),
    )


def _ctx() -> SimpleNamespace:
    return SimpleNamespace(run_id="r1", job_id="liberty-app-remove", trigger=SimpleNamespace(triggered_by="admin"), parent_chain=[])


def _load(p: Path) -> dict[str, Any]:
    return tomllib.loads(p.read_text())


async def test_remove_then_add_back(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    from liberty.jobs.applications import (
        add_application, addable_applications, remove_application, removable_applications,
    )

    s = _install(tmp_path)
    config = s.connectors.config_path.parent
    assert removable_applications(s) == ["demo", "main"] and addable_applications(s) == []
    with caplog.at_level("INFO", logger="liberty.jobs.applications"):
        out = await remove_application("demo", settings=s, ctx=_ctx())
    assert out["removed"]["screens.toml"] == 1 and out["removed"]["jobs.toml"] == 2 and out["pools_removed"] == ["demo"]
    # its data is said to stay, where it is — never with its password
    assert out["data_kept"] == ["pool demo: postgresql+asyncpg://liberty:***@pg:5432/demo"]
    assert "DATA KEPT" in caplog.text and "secret" not in caplog.text
    conn = _load(config / "connectors.toml")
    assert set(conn["connectors"]) == {"both", "main"} and set(conn["pools"]) == {"default", "shared_db"}
    assert "demo" not in _load(config / "screens.toml")["screens"] and set(_load(config / "menus.toml")["menus"]) == {"main"}
    assert set(_load(config / "dictionary.toml")["connectors"]) == {"main"}
    assert set(_load(config / "roles.toml")["roles"]) == {"main_admin"}
    jobs_text = s.jobs.config_path.read_text()
    assert [j["id"] for j in tomllib.loads(jobs_text)["jobs"]] == ["main-collect", "both-sync"]
    assert jobs_text.startswith("# the operator's comment")                    # tomlkit: the operator's comments kept
    assert read_choices(config)["demo"]["state"] == "removed" and read_choices(config)["demo"]["by"] == "admin"
    # each file kept in the history first
    assert (config / ".versions").is_dir()
    assert removable_applications(s) == ["main"] and addable_applications(s) == ["demo"]

    out = await add_application("demo", settings=s, ctx=_ctx())
    assert out["added"]["screens.toml"] == 1 and out["added"]["jobs.toml"] == 2 and out["install_jobs"] == []
    conn = _load(config / "connectors.toml")
    assert "demo" in conn["connectors"] and conn["pools"]["demo"]["url"].endswith("/demo")
    assert [i["id"] for i in _load(config / "menus.toml")["menus"]["demo"]["items"]] == ["root", "sales"]   # the shipment's order
    assert read_choices(config)["demo"]["state"] == "added"
    # run again: nothing is added twice
    again = await add_application("demo", settings=s, ctx=_ctx())
    assert again["added"] == {} and again["kept"]


async def test_remove_refuses_what_another_application_uses(tmp_path: Path) -> None:
    from liberty.jobs.applications import remove_application

    s = _install(tmp_path)
    s.screens.config_path.write_text(SCREENS + '[screens.main.report]\nlabel = "R"\nconnector = "demo"\nread_query = "sales_get"\n')
    before = s.connectors.config_path.read_text()
    with pytest.raises(StepFailed, match="another application uses it — screens.toml — screen/main: report"):
        await remove_application("demo", settings=s, ctx=_ctx())
    assert s.connectors.config_path.read_text() == before and not (s.connectors.config_path.parent / CHOICE_FILE).exists()
    with pytest.raises(StepFailed, match="framework's own"):
        await remove_application("nomaflow", settings=s, ctx=_ctx())
    with pytest.raises(StepFailed, match="not an application"):
        await remove_application("nope", settings=s, ctx=_ctx())


async def test_add_needs_a_shipment(tmp_path: Path) -> None:
    from liberty.jobs.applications import add_application

    s = _install(tmp_path)
    shutil.rmtree(s.connectors.config_path.parent / ".bundled")
    with pytest.raises(StepFailed, match="no shipment on record"):
        await add_application("demo", settings=s, ctx=_ctx())


async def test_remove_reports_the_roles_naming_it_and_reloads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import liberty.runtime
    from liberty.jobs.applications import remove_application

    reloads: list[Any] = []

    async def rebuild(app: Any, **kw: Any) -> None:
        reloads.append(app.state)

    monkeypatch.setattr(liberty.runtime, "rebuild_runtime", rebuild)

    class Backend:
        async def list_roles(self):
            return [("analyst", ["menu:demo:*", "sql:main:*"], None, []), ("loader", ["job:demo-load"], None, []), ("other", ["sql:main:*"], None, [])]

    s = _install(tmp_path)
    state = SimpleNamespace(auth_backend=Backend())
    out = await remove_application("demo", settings=s, ctx=_ctx(), app_state=state)
    assert out["roles_naming_it"] == [{"role": "analyst", "permissions": ["menu:demo:*"]}, {"role": "loader", "permissions": ["job:demo-load"]}]
    assert reloads == [state]                                                  # through liberty.runtime, the one reload path


def test_install_jobs_order() -> None:
    from liberty.jobs.applications import install_jobs
    from liberty.jobs.registry import parse_jobs_data

    jobs = parse_jobs_data(tomllib.loads(JOBS)).jobs
    assert [j.id for j in install_jobs(jobs, "demo")] == ["demo-init", "demo-load"]
    assert install_jobs(jobs, "main") == []


async def test_install_jobs_run_one_after_the_other_and_stop_at_a_failure(tmp_path: Path) -> None:
    from liberty.applications import application_parts
    from liberty.jobs.applications import _check_and_install
    from liberty.jobs.registry import JobRegistry, parse_jobs_data

    ran: list[str] = []

    class Runner:
        def __init__(self, fail: str | None) -> None:
            self.fail = fail

        async def create_run(self, job, trigger):
            return SimpleNamespace(id=f"run-{job.id}", state="RUNNING", error_message=None)

        async def execute_run(self, job, trigger, run, *, parent_chain=None):
            ran.append(job.id)
            assert parent_chain == [("liberty-app-remove", "r1")] and trigger.triggered_by.startswith("call_job:")
            return SimpleNamespace(id=run.id, state="FAILED" if job.id == self.fail else "SUCCEEDED", error_message="boom")

    s = _install(tmp_path)
    parts = application_parts({}, "demo")
    registry = JobRegistry(parse_jobs_data(tomllib.loads(JOBS)))
    pools = SimpleNamespace(has=lambda name: False)
    state = SimpleNamespace(connectors=SimpleNamespace(pools=pools), jobs=SimpleNamespace(registry=registry, runner=Runner(None)))
    assert await _check_and_install("demo", parts, settings=s, ctx=_ctx(), app_state=state) == ["demo-init", "demo-load"]
    ran.clear()
    state.jobs.runner = Runner("demo-init")
    with pytest.raises(StepFailed, match="install job demo-init of demo ended FAILED .* not run: demo-load"):
        await _check_and_install("demo", parts, settings=s, ctx=_ctx(), app_state=state)
    assert ran == ["demo-init"]


async def test_a_database_that_does_not_answer_is_said(tmp_path: Path) -> None:
    from liberty.applications import application_parts
    from liberty.connectors.config import PoolConfig
    from liberty.connectors.db import PoolRegistry
    from liberty.jobs.applications import _check_and_install

    s = _install(tmp_path)
    parts = application_parts({"connectors.toml": tomllib.loads(CONNECTORS)}, "demo")
    missing = tmp_path / "nowhere" / "demo.db"
    pools = PoolRegistry({"demo": PoolConfig(url=f"sqlite+aiosqlite:///{missing}")})
    state = SimpleNamespace(connectors=SimpleNamespace(pools=pools), jobs=SimpleNamespace(registry=SimpleNamespace(jobs=lambda: []), runner=None))
    with pytest.raises(StepFailed, match="its database does not answer — pool demo"):
        await _check_and_install("demo", parts, settings=s, ctx=_ctx(), app_state=state)
    await pools.dispose()


async def test_a_database_its_install_job_creates_is_not_asked_to_answer_first(tmp_path: Path) -> None:
    # a new server: the pool's database does not exist yet — the install job that creates it runs, no refusal before
    from liberty.applications import application_parts
    from liberty.connectors.config import PoolConfig
    from liberty.connectors.db import PoolRegistry
    from liberty.jobs.applications import _check_and_install, created_pools
    from liberty.jobs.registry import JobRegistry, parse_jobs_data

    deploy = parse_jobs_data(tomllib.loads('''
[[jobs]]
id = "demo-deploy-database"
applications = ["demo"]
tags = ["install"]
install_step = 1
[[jobs.steps]]
type = "python"
name = "create-database"
callable = "liberty.connectors.provision:j_create_database"
[jobs.steps.op_kwargs]
pool = "demo"
'''))
    assert created_pools(deploy.jobs) == {"demo": "demo-deploy-database"}
    ran: list[str] = []

    class Runner:
        async def create_run(self, job, trigger):
            return SimpleNamespace(id=f"run-{job.id}", state="RUNNING", error_message=None)

        async def execute_run(self, job, trigger, run, *, parent_chain=None):
            ran.append(job.id)
            return SimpleNamespace(id=run.id, state="SUCCEEDED", error_message=None)

    s = _install(tmp_path)
    parts = application_parts({"connectors.toml": tomllib.loads(CONNECTORS)}, "demo")
    pools = PoolRegistry({"demo": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'nowhere' / 'demo.db'}")})
    state = SimpleNamespace(connectors=SimpleNamespace(pools=pools), jobs=SimpleNamespace(registry=JobRegistry(deploy), runner=Runner()))
    assert await _check_and_install("demo", parts, settings=s, ctx=_ctx(), app_state=state) == ["demo-deploy-database"]
    assert ran == ["demo-deploy-database"]
    await pools.dispose()


async def test_the_parameters_choices_read_the_installation(tmp_path: Path) -> None:
    from liberty.jobs.choices import param_choices
    from liberty.jobs.schema import UserParam

    s = _install(tmp_path)
    reg = SimpleNamespace(settings=s)
    removable = await param_choices(UserParam(name="application", choices_from="applications:removable"), connectors=reg)
    assert [c["value"] for c in removable] == ["demo", "main"] and removable[0]["label"] == "Demo (demo)"
    record_choice(s.connectors.config_path.parent, "main", "removed")
    for f, text in FILES.items():     # main taken out by hand: its removal recorded, it is in the shipment
        (s.connectors.config_path.parent / f).write_text(text.replace("main", "gone"))
    addable = await param_choices(UserParam(name="application", choices_from="applications:addable"), connectors=reg)
    assert [c["value"] for c in addable] == ["main"]


async def test_a_file_tomlkit_cannot_change_is_written_the_plain_way(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import liberty.jobs.applications as mod

    def refuse(text: str) -> Any:
        raise RuntimeError("Key already present")                             # tomlkit on sub-tables out of order

    monkeypatch.setattr(mod.tomlkit, "parse", refuse)
    s = _install(tmp_path)
    await mod.remove_application("demo", settings=s, ctx=_ctx())
    assert set(_load(s.connectors.config_path)["connectors"]) == {"both", "main"}
    assert [j["id"] for j in _load(s.jobs.config_path)["jobs"]] == ["main-collect", "both-sync"]


async def test_the_overview_lists_what_each_application_brings_or_takes(tmp_path: Path) -> None:
    """GET /admin/applications (Liberty → Overview): the installed applications with what removing one takes and the
    pools whose data stays; the applications of the shipment that may be added with what they bring."""
    from types import SimpleNamespace as NS

    from liberty.jobs.applications import remove_application
    from liberty.web.admin.applications import list_applications

    s = _install(tmp_path)
    req = NS(app=NS(state=NS(settings=s)), headers={"x-liberty-lang": "en"})
    out = await list_applications(req, None)
    assert out["shipment"] is True and out["addable"] == []
    demo = next(a for a in out["installed"] if a["app"] == "demo")
    assert demo["label"] == "Demo" and demo["optional"] is True and demo["removed"] is False
    assert demo["parts"]["files"]["screens.toml"] == 1 and len(demo["parts"]["jobs"]) == 2 and demo["parts"]["pools"] == ["demo"]
    assert demo["data"] == ["demo"] and demo["parts"]["dependents"] == []

    await remove_application("demo", settings=s, ctx=_ctx())
    out = await list_applications(req, None)
    assert [a["app"] for a in out["installed"]] == ["main"]
    back = out["addable"][0]
    assert back["app"] == "demo" and back["removed"] is True and back["parts"]["files"]["menus.toml"] >= 1



def test_a_predefined_role_granting_on_it_stays_and_never_blocks() -> None:
    """The Liberty developer (no ``app``: every application's menus) or another application's role naming this one:
    its grants give nothing while the application is away — the role stays as delivered, the removal goes on."""
    from liberty.applications import application_parts

    docs = {
        "connectors.toml": {"pools": {"ubl": {"url": "x"}}, "connectors": {"ubl": {"type": "sql", "pool": "ubl"}}},
        "menus.toml": {"menus": {"ubl": {"label": "UBL", "items": [{"id": "root", "label": "R"}]}}},
        "roles.toml": {"roles": {
            "liberty_developer": {"label": "Dev", "permissions": ["liberty:develop", "menu:ubl:*", "plugin:ubl.overview:*", "menu:main:*"]},
            "main_admin": {"app": "main", "label": "Admin", "permissions": ["menu:main:*", "sql:ubl:*"]},
            "ubl_viewer": {"app": "ubl", "label": "Viewer", "permissions": ["menu:ubl:*"]},
        }},
    }
    parts = application_parts(docs, "ubl")
    assert parts.dependents == []
    assert parts.keys("roles.toml") == {("role_template", "ubl_viewer")}         # its own role goes with it
    assert sorted(s for s in parts.shared if "role_template" in s) == [
        "roles.toml — role_template: liberty_developer (grants on ubl, inert while it is away: stays)",
        "roles.toml — role_template: main_admin (grants on ubl, inert while it is away: stays)",
    ]
    assert parts.pools == ["ubl"]


def test_another_applications_entry_about_this_one_stays_and_never_blocks() -> None:
    """NomaHub's menu holds an entry per application whose pools it manages (``applications = ["jde"]``): NomaHub's
    own, added and removed with NomaHub — left in place when jde goes, never a reason to refuse; an entry of
    another application that uses jde without saying so still blocks."""
    from liberty.applications import application_parts

    docs = {
        "connectors.toml": {"pools": {"jde": {"url": "x"}}, "connectors": {"jde": {"type": "sql", "pool": "jde"}, "hub": {"type": "sql", "pool": "jde"}}},
        "menus.toml": {"menus": {
            "jde": {"label": "JDE", "items": [{"id": "root", "label": "R"}]},
            "hub": {"label": "Hub", "items": [
                {"id": "jde", "label": "JDE setup", "type": "page", "target": "/app/hub/setup", "applications": ["jde"], "params": {"app": "jde"}},
                {"id": "other", "label": "Other", "type": "page", "target": "/app/hub/x", "params": {"app": "jde"}},
            ]},
        }},
    }
    parts = application_parts(docs, "jde")
    assert ("menu_item/hub", "jde") not in parts.keys("menus.toml")
    assert any("menu_item/hub: jde" in s and "stays" in s for s in parts.shared)
    assert not any("menu_item/hub: jde " in d for d in parts.dependents)
    assert any("menu_item/hub: other" in d for d in parts.dependents)        # a plain entry using it still blocks



async def test_an_application_the_licence_does_not_cover_is_said(tmp_path: Path) -> None:
    """A licensed application the key does not cover is listed ``covered: false`` (the page does not offer to add it:
    it would stay hidden); one with no licensed connector, or covered by the key, is ``covered: true``."""
    from types import SimpleNamespace as NS

    from liberty.jobs.applications import remove_application
    from liberty.licensing import LicenseResult
    from liberty.web.admin.applications import list_applications

    s = _install(tmp_path)
    for p in (s.connectors.config_path, s.connectors.config_path.parent / ".bundled" / "connectors.toml"):
        p.write_text(p.read_text().replace("[connectors.demo]\n", "[connectors.demo]\nlicensed = true\n", 1))
    await remove_application("demo", settings=s, ctx=_ctx())

    async def listed(license_: object) -> dict:
        out = await list_applications(NS(app=NS(state=NS(settings=s, license=license_)), headers={}), None)
        return {a["app"]: a["covered"] for a in [*out["installed"], *out["addable"]]}

    assert await listed(None) == {"main": True, "demo": False}                                  # no key: not offered
    assert await listed(LicenseResult(mode="full", apps=["main"])) == {"main": True, "demo": False}
    assert await listed(LicenseResult(mode="full", apps=["demo"])) == {"main": True, "demo": True}
    assert await listed(LicenseResult(mode="full")) == {"main": True, "demo": True}            # no apps claim: all
    assert await listed(LicenseResult(mode="restricted", apps=["demo"])) == {"main": True, "demo": False}
    # sold with main: main's key unlocks it too
    for p in (s.connectors.config_path, s.connectors.config_path.parent / ".bundled" / "connectors.toml"):
        p.write_text(p.read_text().replace("[connectors.demo]\nlicensed = true\n", '[connectors.demo]\nlicensed = true\nlicensed_with = ["main"]\n', 1))
    assert await listed(LicenseResult(mode="full", apps=["main"])) == {"main": True, "demo": True}
    assert await listed(LicenseResult(mode="full", apps=["other"])) == {"main": True, "demo": False}


def test_a_common_word_is_not_a_reference_to_an_application_of_that_name() -> None:
    """An application named with a common word (``test``): an endpoint parameter's ``example = "test"``, a path of
    another server ending in ``/test``, a word in a query — none is a use; ``connector = "test"``, ``test.module:fn``,
    ``sql:test:*`` and ``/app/test/page`` are."""
    from liberty.applications import names_application

    assert names_application({"params": [{"name": "app", "example": "test"}]}, "test", ()) is None
    assert names_application({"path": "/api/daily-digest/{{NAME}}/test", "sql": "SELECT 'test' FROM t"}, "test", ()) is None
    assert names_application({"value": "test"}, "test", ()) is None
    assert names_application({"lookup_connector": "test"}, "test", ()) == "test"
    assert names_application({"targets": ["a", "test"]}, "test", ()) == "test"
    assert names_application({"callable": "test.lib:j_go"}, "test", ()) == "test.lib:j_go"
    assert names_application({"permissions": ["sql:test:*"]}, "test", ()) == "sql:test:*"
    assert names_application({"target": "/app/test/setup"}, "test", ()) == "/app/test/setup"
    assert names_application({"link": "/screen/test/orders?x=1"}, "test", ()) == "/screen/test/orders?x=1"
