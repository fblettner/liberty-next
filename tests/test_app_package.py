"""An application as one package (liberty.app_package): exported with its own entities only (secrets blanked, its
shared actions and jobs with it), opened safely, refused when it would touch another application, imported with the
rules of an upgrade (what the installation changed is kept, what the package withdrew is removed when untouched),
its code installed only when trusted — and the round trip: export, remove, import back gives the same configuration."""
from __future__ import annotations

import json
import shutil
import tomllib
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from liberty.app_package import (
    PackageError,
    action_refs,
    apply_import,
    blank_secrets,
    check_package,
    collect_app_config,
    export_application,
    foreign_entities,
    new_application_folder,
    open_package,
    plan_import,
    shadows_a_module,
)
from liberty.applications import application_parts, load_docs, read_choices
from liberty.config_merge import flatten
from tests.test_applications import FILES, JOBS, _ctx, _install

ACTIONS = """
[actions.notify_sale]
label = "Tell the team"
steps = [{ id = "log", type = "call_action", ref = "audit_log" }]

[actions.audit_log]
label = "Audit"

[actions.unrelated]
label = "Not demo's"
"""


#: tests.test_applications' files, made valid for the server's loaders (the check loads them): queries as a list,
#: every menu entry with a label — the same entities.
VALID = {
    "connectors.toml": FILES["connectors.toml"].replace(
        '[connectors.demo.queries.sales_get]\nsql = "SELECT 1"', '[[connectors.demo.queries]]\nname = "sales_get"\nsql = "SELECT 1"'),
    "menus.toml": FILES["menus.toml"].replace('id = "sales"\n', 'id = "sales"\nlabel = "Sales"\n')
                                     .replace('id = "users"\n', 'id = "users"\nlabel = "Users"\n'),
    "explorer.toml": '[explorer.demo.sales]\nlabel = "Sales"\nhub = "s"\n[explorer.demo.sales.entities.s]\nquery = "sales_get"\n'
                     '[explorer.main.users]\nlabel = "Users"\nhub = "u"\n[explorer.main.users.entities.u]\nquery = "users_get"\n',
}


def _settings(tmp_path: Path, **over: str) -> SimpleNamespace:
    """An installation (tests.test_applications._install) with demo's code folder and the shared actions."""
    s = _install(tmp_path)
    config = s.connectors.config_path.parent
    for f, text in VALID.items():
        (config / f).write_text(text)
        (config / ".bundled" / f).write_text(text.replace("secret", ""))
    (config / "actions.toml").write_text(ACTIONS)
    s.screens.config_path.write_text(over.get("screens", FILES["screens.toml"]) + """
[[screens.demo.sales.actions]]
id = "tell"
type = "call_action"
ref = "notify_sale"
""")
    code = tmp_path / "plugins" / "demo"
    (code / "pages").mkdir(parents=True)
    (code / "__init__.py").write_text('"""demo"""\n')
    (code / "load.py").write_text("def run():\n    return 1\n")
    (code / "pages" / "home.js").write_text("export default () => null\n")
    (code / "manifest.toml").write_text('id = "demo"\nlabel = "Demo"\nversion = "1.0.0"\n')
    (code / "__pycache__").mkdir()
    (code / "__pycache__" / "load.cpython-312.pyc").write_bytes(b"\0")
    return s


def _entities(s: Any, app: str = "demo") -> dict[str, dict]:
    from liberty.jobs.applications import framework_pools, live_paths

    docs = load_docs(live_paths(s))
    jobs = load_docs({"j": s.jobs.config_path})["j"]
    parts = application_parts(docs, app, jobs=jobs, keep_pools=framework_pools(s))
    out = {f: {k: flatten(docs[f], f)[k] for k in parts.keys(f)} for f in parts.entities}
    out["jobs"] = {j["id"]: j for j in jobs["jobs"] if j["id"] in parts.jobs}
    return out


def _zip(tmp_path: Path, members: dict[str, bytes], name: str = "p.zip") -> Path:
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as zf:
        for n, data in members.items():
            zf.writestr(n, data)
    return path


# ── export ────────────────────────────────────────────────────────────────────────────────────
def test_export_takes_only_its_own_with_secrets_blanked(tmp_path: Path) -> None:
    docs = {f: tomllib.loads(t) for f, t in FILES.items()}
    docs["connectors.toml"]["connectors"]["demo_api"].update(auth_password="ENC:abc", auth_token="plain-token",
                                                             auth_jwt_key="${DEMO_KEY}", targets={"prod": {"server": "x"}})
    docs["screens.toml"]["screens"]["demo"]["sales"]["actions"] = [{"id": "t", "type": "call_action", "ref": "notify_sale"}]
    out = collect_app_config(docs, tomllib.loads(ACTIONS), tomllib.loads(JOBS), "demo")
    conn = out.docs["connectors.toml"]
    assert set(conn["connectors"]) == {"demo", "demo_api"} and set(conn["pools"]) == {"demo"}
    assert conn["pools"]["demo"]["url"] == "postgresql+asyncpg://liberty@pg:5432/demo"       # its password left out
    api = conn["connectors"]["demo_api"]
    assert api["auth_password"] == "" and api["auth_token"] == "" and api["auth_jwt_key"] == "${DEMO_KEY}"
    assert "targets" not in api and out.secrets_blanked == 3
    assert set(out.docs["screens.toml"]["screens"]) == {"demo"} and set(out.docs["menus.toml"]["menus"]) == {"demo"}
    assert set(out.docs["roles.toml"]["roles"]) == {"demo_viewer"}
    assert out.actions == ["audit_log", "notify_sale"]                   # the one it calls, and the one that one calls
    assert [j["id"] for j in out.jobs["jobs"]] == ["demo-load", "demo-init"]              # both-sync is shared: not its
    with pytest.raises(PackageError, match="has nothing"):
        collect_app_config(docs, None, None, "nobody")


def test_secrets_and_action_references() -> None:
    node = {"password": "pw", "url": "oracle://u:pw@h/s", "inner": [{"token": "keep", "secret": "${S}"}, {"x": "ENC:1"}]}
    assert blank_secrets(node) == 3
    assert node == {"password": "", "url": "oracle://u@h/s", "inner": [{"token": "keep", "secret": "${S}"}, {"x": ""}]}
    assert action_refs({"a": [{"type": "call_action", "ref": "x"}], "endpoint": {"action": "y"}, "action": "z"},
                       {"x", "y"}) == {"x", "y"}


def test_export_writes_a_package_without_caches(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    res = export_application("demo", s, tmp_path / "out" / "demo.zip", version="1.1.0", who="admin")
    assert res.version == "1.1.0" and res.code == 3 and res.actions == ["audit_log", "notify_sale"]
    names = set(zipfile.ZipFile(res.path).namelist())
    assert {"demo/manifest.toml", "demo/package.json", "demo/config/screens.toml", "demo/config/jobs.toml",
            "demo/config/actions.toml", "demo/load.py", "demo/pages/home.js"} <= names
    assert not any("__pycache__" in n or n.endswith(".pyc") for n in names)
    with open_package(res.path) as pkg:
        assert pkg.app == "demo" and pkg.version == "1.1.0" and pkg.info["exported_by"] == "admin"
        assert pkg.info["files"]["load.py"] and set(pkg.code) == {"__init__.py", "load.py", "pages/home.js"}
        assert foreign_entities(pkg) == []
    for name in ("nomaflow", "liberty", "../x"):
        with pytest.raises(PackageError):
            export_application(name, s, tmp_path / "x.zip")


# ── opening a package safely ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("members, match", [
    ({"../evil.py": b"x"}, "outside its folder"),
    ({"/abs/manifest.toml": b"x"}, "outside its folder"),
    ({"demo/load.py": b"x"}, "one application folder"),
    ({"demo/manifest.toml": b'id = "other"\n'}, "names another application"),
    ({"demo/manifest.toml": b'id = "demo"\n', "demo/config/app.toml": b""}, "not a file a package may carry"),
    ({"demo/manifest.toml": b'id = "demo"\n', "demo/config/screens.toml": b"[x"}, "not valid TOML"),
])
def test_a_package_that_cannot_be_opened(tmp_path: Path, members: dict[str, bytes], match: str) -> None:
    with pytest.raises(PackageError, match=match):
        open_package(_zip(tmp_path, members))


def test_a_link_in_a_package_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "l.zip"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("demo/manifest.toml", 'id = "demo"\n')
        info = zipfile.ZipInfo("demo/link")
        info.external_attr = 0o120777 << 16
        zf.writestr(info, "/etc/passwd")
    with pytest.raises(PackageError, match="a link"):
        open_package(path)
    (tmp_path / "x.txt").write_text("not a zip")
    with pytest.raises(PackageError, match="not a package"):
        open_package(tmp_path / "x.txt")
    with pytest.raises(PackageError, match="no package at"):
        open_package(tmp_path / "missing.zip")


# ── refusals: another application's entities, a module's name, an older Liberty ──────────────
def _package_folder(tmp_path: Path, app: str, config: dict[str, str], manifest: str = "") -> Path:
    root = tmp_path / "pkg" / app
    (root / "config").mkdir(parents=True)
    (root / "manifest.toml").write_text(manifest or f'id = "{app}"\n')
    for f, text in config.items():
        (root / "config" / f).write_text(text)
    return root


def test_a_package_may_only_bring_its_own(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    root = _package_folder(tmp_path, "demo", {
        "screens.toml": '[screens.demo.x]\nlabel = "X"\n[screens.main.users]\nlabel = "Hijacked"\n',
        "connectors.toml": '[connectors.main]\ntype = "sql"\npool = "shared_db"\napplications = ["demo"]\n',
        "jobs.toml": '[[jobs]]\nid = "main-collect"\napplications = ["demo"]\n[[jobs.steps]]\ntype = "python"\nname = "x"\ncallable = "demo.x:y"\n',
    })
    with open_package(root) as pkg:
        assert foreign_entities(pkg) == ["connectors.toml — connector: main", "screens.toml — screen/main: users"]
        plan = plan_import(pkg, s)
    assert "not demo's: screens.toml — screen/main: users" in plan.problems
    assert "not demo's: connectors.toml — connector: main" in plan.problems
    assert "jobs.toml — job: main-collect exists here and is not demo's" in plan.problems
    before = s.screens.config_path.read_text()
    with open_package(root) as pkg, pytest.raises(PackageError, match="refused, nothing written"):
        apply_import(pkg, s, trust_code=True)
    assert s.screens.config_path.read_text() == before


def test_a_name_that_shadows_a_module_and_an_older_liberty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert shadows_a_module("json", tmp_path) == "the Python standard library"
    assert shadows_a_module("pydantic", tmp_path)                              # an installed package
    assert shadows_a_module("demo_unknown_zz", tmp_path) is None
    # an application's folder elsewhere on the path (another checkout of it): the application itself, not a clash
    other = tmp_path / "elsewhere" / "zz_other_app"
    (other / "catalog").mkdir(parents=True)
    (other / "__init__.py").write_text("")
    (other / "manifest.toml").write_text('id = "zz_other_app"\n')
    monkeypatch.syspath_prepend(str(tmp_path / "elsewhere"))
    assert shadows_a_module("zz_other_app", tmp_path / "plugins") is None
    (other / "manifest.toml").unlink()
    shutil.rmtree(other / "catalog")
    import importlib

    importlib.invalidate_caches()
    assert shadows_a_module("zz_other_app", tmp_path / "plugins")         # a plain module of that name: a clash
    s = _settings(tmp_path)
    with open_package(_package_folder(tmp_path, "json", {})) as pkg:
        assert any("is a Python module already" in p for p in plan_import(pkg, s).problems)
    import liberty

    monkeypatch.setattr(liberty, "__version__", "7.0.100")
    root = _package_folder(tmp_path, "newapp", {}, 'id = "newapp"\nliberty = "7.0.200"\n')
    with open_package(root) as pkg:
        assert "newapp needs Liberty Next 7.0.200 or later; this server runs 7.0.100" in plan_import(pkg, s).problems


# ── the round trip ────────────────────────────────────────────────────────────────────────────
async def test_export_remove_import_gives_the_same_configuration(tmp_path: Path) -> None:
    from liberty.jobs.applications import remove_application

    s = _settings(tmp_path)
    before = _entities(s)
    pkg_path = export_application("demo", s, tmp_path / "demo.zip").path
    await remove_application("demo", settings=s, ctx=_ctx())
    shutil.rmtree(tmp_path / "plugins" / "demo")
    assert "screens.toml" not in _entities(s)
    with open_package(pkg_path) as pkg:
        plan = plan_import(pkg, s)
        assert not plan.problems and not plan.installed and plan.previous == "delivery"
        assert plan.needs_trust and set(plan.code_changed) == {"__init__.py", "load.py", "pages/home.js"}
        with pytest.raises(PackageError, match="brings code"):
            apply_import(pkg, s)
        res = apply_import(pkg, s, trust_code=True, who="admin")
    assert res.code_written == 4                                             # the code files and the manifest
    after = _entities(s)
    # the one difference: the pool's password never travels (the import says to set it in Liberty Next → Pools)
    assert after["connectors.toml"].pop(("pool", "demo"))["url"] == "postgresql+asyncpg://liberty@pg:5432/demo"
    assert before["connectors.toml"].pop(("pool", "demo"))["url"] == "postgresql+asyncpg://liberty:secret@pg:5432/demo"
    assert after == before
    assert any("pool demo is new here" in w for w in plan.warnings)
    assert (tmp_path / "plugins" / "demo" / "load.py").is_file()
    choice = read_choices(s.connectors.config_path.parent)["demo"]
    assert choice["state"] == "added" and choice["source"] == "package" and choice["version"] == "1.0.0"
    # the shared actions came back, the one it does not use did not move
    actions = tomllib.loads((s.connectors.config_path.parent / "actions.toml").read_text())["actions"]
    assert set(actions) == {"notify_sale", "audit_log", "unrelated"}
    # the same package again: nothing to do, no code to trust
    with open_package(pkg_path) as pkg:
        again = plan_import(pkg, s)
    assert again.changes == 0 and not again.needs_trust and again.previous == "package" and again.installed


# ── an upgrade: the installation's changes kept, the package's withdrawals applied ───────────
async def test_a_new_version_upgrades_what_was_not_changed_here(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    v1 = export_application("demo", s, tmp_path / "v1.zip", version="1.0.0").path
    with open_package(v1) as pkg:                                      # recorded as the previous version
        apply_import(pkg, s, trust_code=True)
    # the vendor's next version: the menu entry renamed, the dashboard withdrawn, a new screen, the loader changed
    with zipfile.ZipFile(v1) as zf:
        zf.extractall(tmp_path / "v2")
    root = tmp_path / "v2" / "demo"
    menus = tomllib.loads((root / "config" / "menus.toml").read_text())
    menus["menus"]["demo"]["items"][1]["label"] = "Sales (new)"
    import tomli_w

    (root / "config" / "menus.toml").write_text(tomli_w.dumps(menus))
    screens = tomllib.loads((root / "config" / "screens.toml").read_text())
    screens["screens"]["demo"]["sales"]["label"] = "Sales v2"
    screens["screens"]["demo"]["returns"] = {"label": "Returns"}
    (root / "config" / "screens.toml").write_text(tomli_w.dumps(screens))
    (root / "config" / "dashboards.toml").unlink()
    (root / "load.py").write_text("def run():\n    return 2\n")
    (root / "pages" / "home.js").unlink()
    (root / "manifest.toml").write_text('id = "demo"\nlabel = "Demo"\nversion = "2.0.0"\n')
    # meanwhile, this installation renamed the Sales screen itself
    live = tomllib.loads(s.screens.config_path.read_text())
    live["screens"]["demo"]["sales"]["label"] = "Our sales"
    s.screens.config_path.write_text(tomli_w.dumps(live))
    (tmp_path / "plugins" / "demo" / "ours.py").write_text("# the customer's own\n")

    with open_package(root) as pkg:
        plan = plan_import(pkg, s)
        reports = {r.file: r for r in plan.files}
        assert reports["screens.toml"].kept_modified == ["screen/demo: sales"]
        assert reports["screens.toml"].added == ["screen/demo: returns"]
        assert reports["menus.toml"].refreshed == ["menu_item/demo: sales"]
        assert reports["dashboards.toml"].removed == ["dashboard/demo: overview"]
        assert plan.code_changed == ["load.py"] and plan.code_removed == ["pages/home.js"]
        apply_import(pkg, s, trust_code=True)
    screens_now = tomllib.loads(s.screens.config_path.read_text())["screens"]
    assert screens_now["demo"]["sales"]["label"] == "Our sales" and screens_now["demo"]["returns"]["label"] == "Returns"
    assert screens_now["main"]["users"]["label"] == "Users"                          # another application untouched
    assert "demo" not in (tomllib.loads(s.dashboards.config_path.read_text()).get("dashboards") or {})
    assert [i["label"] for i in tomllib.loads(s.menus.config_path.read_text())["menus"]["demo"]["items"]] == ["Demo", "Sales (new)"]
    code = tmp_path / "plugins" / "demo"
    assert "return 2" in (code / "load.py").read_text() and not (code / "pages" / "home.js").exists()
    assert (code / "ours.py").is_file()                                            # never the package's to remove
    assert read_choices(s.connectors.config_path.parent)["demo"]["version"] == "2.0.0"


async def test_the_first_package_of_a_delivered_application_is_an_upgrade(tmp_path: Path) -> None:
    """A customer has the application from the applications' bundle: the delivery is the previous version — what
    the customer did not change takes the package's, what they changed is kept."""
    import tomli_w

    s = _settings(tmp_path)
    pkg_path = export_application("demo", s, tmp_path / "demo.zip").path
    with zipfile.ZipFile(pkg_path) as zf:
        zf.extractall(tmp_path / "next")
    root = tmp_path / "next" / "demo"
    explorer = tomllib.loads((root / "config" / "explorer.toml").read_text())
    explorer["explorer"]["demo"]["sales"]["label"] = "Sales analysis"
    (root / "config" / "explorer.toml").write_text(tomli_w.dumps(explorer))
    roles = tomllib.loads((root / "config" / "roles.toml").read_text())
    roles["roles"]["demo_viewer"]["label"] = "Reader"
    (root / "config" / "roles.toml").write_text(tomli_w.dumps(roles))
    live = tomllib.loads(s.auth.roles_path.read_text())
    live["roles"]["demo_viewer"]["label"] = "Our viewers"
    s.auth.roles_path.write_text(tomli_w.dumps(live))
    with open_package(root) as pkg:
        plan = plan_import(pkg, s)
        assert plan.previous == "delivery" and plan.installed
        reports = {r.file: r for r in plan.files}
        assert reports["explorer.toml"].refreshed == ["explorer/demo: sales"]
        assert reports["roles.toml"].kept_modified == ["role_template: demo_viewer"]


# ── check ─────────────────────────────────────────────────────────────────────────────────────
async def test_check_says_what_the_package_would_break(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    good = export_application("demo", s, tmp_path / "demo.zip").path
    with open_package(good) as pkg:
        rep = await check_package(pkg, s)
    assert rep.ok, rep.problems
    root = _package_folder(tmp_path, "extra", {
        "screens.toml": '[screens.extra.list]\nlabel = "List"\nconnector = "nowhere"\nread_query = "list_get"\n',
        "menus.toml": '[menus.extra]\nlabel = "Extra"\n[[menus.extra.items]]\nid = "list"\ntype = "screen"\ntarget = "list"\n',
    })
    with open_package(root) as pkg:
        rep = await check_package(pkg, s)
    assert not rep.ok and any("nowhere" in p for p in rep.problems), rep.problems
    bad = _package_folder(tmp_path, "broken", {"screens.toml": '[screens.broken.x]\nlabel = 3\ncolumns = "no"\n'})
    with open_package(bad) as pkg:
        rep = await check_package(pkg, s)
    assert any(p.startswith("would not load — screens.toml") for p in rep.problems), rep.problems
    assert json.dumps(rep.to_dict())


# ── a new application's folder ────────────────────────────────────────────────────────────────
def test_a_new_application_starts_as_a_package(tmp_path: Path) -> None:
    root = new_application_folder("orders", tmp_path, label="Orders", label_fr="Commandes", pitch="Orders, followed.",
                                  author="Partner SA")
    manifest = tomllib.loads((root / "manifest.toml").read_text())
    assert manifest["id"] == "orders" and manifest["l"] == {"fr": "Commandes"} and manifest["author"] == "Partner SA"
    assert manifest["version"] == "0.1.0" and manifest["liberty"]
    assert (root / "catalog" / "catalog.toml").is_file() and (root / "__init__.py").is_file() and (root / "pages").is_dir()
    for bad in ("orders", "json", "Bad-Name", "nomaflow"):
        with pytest.raises(PackageError):
            new_application_folder(bad, tmp_path)


async def test_a_secret_blanked_by_the_export_keeps_the_installations_value(tmp_path: Path) -> None:
    """A job's literal password is blanked in the package: imported where the job is, it keeps this installation's
    value (as a connector's secrets do); imported where it is not, it is said — to be set after the import."""
    from liberty.jobs.applications import remove_application

    s = _settings(tmp_path)
    jobs = s.jobs.config_path.read_text().replace('callable = "demo.load:run"',
                                                  'callable = "demo.load:run"\n[jobs.steps.op_kwargs]\npassword = "s3cret"')
    s.jobs.config_path.write_text(jobs)
    pkg_path = export_application("demo", s, tmp_path / "demo.zip").path
    with open_package(pkg_path) as pkg:
        assert "s3cret" not in (pkg.root / "config" / "jobs.toml").read_text()
        plan = plan_import(pkg, s)
    assert plan.changes == 0 and not any("password" in w for w in plan.warnings)
    await remove_application("demo", settings=s, ctx=_ctx())
    with open_package(pkg_path) as pkg:
        plan = plan_import(pkg, s)
    assert "jobs.toml — job: demo-load: steps[0].op_kwargs.password: empty in the package — set it after the import" in plan.warnings


# ── versions and the applications it needs ───────────────────────────────────────────────────
def _with_manifest(tmp_path: Path, s: Any, name: str, manifest: str) -> Path:
    """The demo package of *s*, its manifest replaced."""
    pkg = export_application("demo", s, tmp_path / f"{name}.zip").path
    with zipfile.ZipFile(pkg) as zf:
        zf.extractall(tmp_path / name)
    root = tmp_path / name / "demo"
    (root / "manifest.toml").write_text(manifest)
    return root


async def test_an_older_version_goes_back_only_when_asked(tmp_path: Path) -> None:
    import tomli_w

    s = _settings(tmp_path)
    v2 = _with_manifest(tmp_path, s, "v2", 'id = "demo"\nversion = "2.0.0"\n')
    with open_package(v2) as pkg:
        apply_import(pkg, s, trust_code=True)                                   # installed: 2.0.0
    v1 = _with_manifest(tmp_path, s, "v1", 'id = "demo"\nversion = "1.5.0"\n')
    screens = tomllib.loads((v1 / "config" / "screens.toml").read_text())
    screens["screens"]["demo"]["sales"]["label"] = "Sales of 1.5"
    (v1 / "config" / "screens.toml").write_text(tomli_w.dumps(screens))
    with open_package(v1) as pkg:
        plan = plan_import(pkg, s)
        assert plan.older and plan.installed_version == "2.0.0" and not plan.problems
        assert "1.5.0 is older than the installed 2.0.0: importing it goes back" in plan.warnings
        with pytest.raises(PackageError, match="going back is done only when asked"):
            apply_import(pkg, s, trust_code=True)
        apply_import(pkg, s, trust_code=True, allow_older=True)
    assert tomllib.loads(s.screens.config_path.read_text())["screens"]["demo"]["sales"]["label"] == "Sales of 1.5"
    assert read_choices(s.connectors.config_path.parent)["demo"]["version"] == "1.5.0"
    # the same number, another content: said
    (v1 / "config" / "screens.toml").write_text((v1 / "config" / "screens.toml").read_text().replace("Sales of 1.5", "Other"))
    with open_package(v1) as pkg:
        assert "the same version (1.5.0) as the installed one, with another content" in plan_import(pkg, s).warnings


def test_the_applications_it_needs(tmp_path: Path) -> None:
    from liberty.app_package import installed_version, Places

    s = _settings(tmp_path)
    (tmp_path / "plugins" / "main").mkdir()
    (tmp_path / "plugins" / "main" / "manifest.toml").write_text('id = "main"\nversion = "0.1.80"\n')
    cases = {
        'requires = ["main"]': [],
        'requires = ["main>=0.1.80"]': [],
        'requires = ["main>=0.1.90"]': ["demo needs main 0.1.90 or later; installed here: 0.1.80"],
        'requires = ["billing"]': ["demo needs the application billing: install it first"],
        'requires = ["nomaflow"]': [],                                     # the framework's own: always here
    }
    for line, expected in cases.items():
        root = _with_manifest(tmp_path, s, "req", f'id = "demo"\n{line}\n')
        with open_package(root) as pkg:
            assert [p for p in plan_import(pkg, s).problems if "needs" in p] == expected, line
    assert installed_version(Places.of(s), "main") == "0.1.80"


async def test_adding_an_application_needs_what_it_requires(tmp_path: Path) -> None:
    from liberty.jobs.applications import add_application, remove_application
    from liberty.jobs.steps.base import StepFailed

    s = _settings(tmp_path)
    await remove_application("demo", settings=s, ctx=_ctx())
    (tmp_path / "plugins" / "demo" / "manifest.toml").write_text('id = "demo"\nrequires = ["billing", "main"]\n')
    with pytest.raises(StepFailed, match=r"demo needs the application\(s\) billing: add them first"):
        await add_application("demo", settings=s, ctx=_ctx())
    (tmp_path / "plugins" / "demo" / "manifest.toml").write_text('id = "demo"\nrequires = ["main"]\n')
    assert (await add_application("demo", settings=s, ctx=_ctx()))["added"]


def test_a_licensed_package_the_licence_does_not_cover_is_said(tmp_path: Path) -> None:
    """The library and the import say when a package's application needs a licence this installation lacks: imported,
    it would stay hidden until a key covers it."""
    from liberty.app_package import keep_in_library, library
    from liberty.licensing import LicenseResult

    s = _settings(tmp_path)
    conn = s.connectors.config_path
    conn.write_text(conn.read_text().replace('[connectors.demo]\n', '[connectors.demo]\nlicensed = true\n', 1))
    res = export_application("demo", s, tmp_path / "out" / "demo.zip", version="2.0.0")
    keep_in_library(res.path, conn.parent)
    (entry,) = [e for e in library(s) if e["app"] == "demo"]
    assert entry["licensed"] is True and entry["covered"] is False
    assert [e["covered"] for e in library(s, LicenseResult(mode="full", apps=["demo"])) if e["app"] == "demo"] == [True]
    assert [e["covered"] for e in library(s, LicenseResult(mode="full", apps=["other"])) if e["app"] == "demo"] == [False]
    with open_package(res.path) as pkg:
        plan = plan_import(pkg, s)
    assert any("needs a licence this installation does not have" in w for w in plan.warnings)
