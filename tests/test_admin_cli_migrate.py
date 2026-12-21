"""``liberty-admin migrate`` — drives each app plugin's ``db.upgrade_schema`` (the contract
nomasx1.db already exposes) from the CLI, so an upgrade can apply / check schema migrations
without opening the nomaflow UI. Exercised against a fake plugin written into tmp_path."""

from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path

import pytest

from liberty.admin_cli import discover_migratable_apps, main

PLUGIN_DB = textwrap.dedent(
    '''
    """Fake app schema module — records every call in calls.json next to the package."""
    import json
    from pathlib import Path

    _LOG = Path(__file__).parent / "calls.json"
    PENDING = ["0001_init", "0002_more"]


    def _log(entry):
        data = json.loads(_LOG.read_text()) if _LOG.exists() else []
        data.append(entry)
        _LOG.write_text(json.dumps(data))


    def pending_revisions(*, connectors, target_connector):
        _log({"fn": "pending_revisions", "target": target_connector, "names": connectors.names()})
        return list(PENDING)


    async def upgrade_schema(*, connectors, target_connector, revision="head"):
        _log({"fn": "upgrade_schema", "target": target_connector, "revision": revision})
        PENDING.clear()
        return 7
    '''
)


@pytest.fixture(autouse=True)
def _isolate_imports():
    """The fake plugin is imported by name — drop it from sys.modules / sys.path afterwards so
    one test's package can't shadow the next one's."""
    saved_path, saved_mods = list(sys.path), set(sys.modules)
    yield
    sys.path[:] = saved_path
    for name in set(sys.modules) - saved_mods:
        if name.startswith(("fakeapp", "bareapp")):
            del sys.modules[name]


@pytest.fixture
def env(tmp_path: Path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'fw.db'}"
    app_toml = tmp_path / "app.toml"
    app_toml.write_text('[auth]\nbackend = "toml"\n' f'toml_path = "{tmp_path / "auth.toml"}"\n')
    conn_toml = tmp_path / "connectors.toml"
    conn_toml.write_text(
        f'[pools.default]\nurl = "{db_url}"\n\n'
        '[connectors.fakeapp]\ntype = "sql"\npool = "default"\n\n'
        '[connectors.other]\ntype = "sql"\npool = "default"\n'
    )
    plugins = tmp_path / "plugins"
    (plugins / "fakeapp" / "db").mkdir(parents=True)
    (plugins / "fakeapp" / "__init__.py").write_text("")
    (plugins / "fakeapp" / "db" / "__init__.py").write_text(PLUGIN_DB)
    # a plugin with no db module is simply not migratable
    (plugins / "bareapp").mkdir()
    (plugins / "bareapp" / "__init__.py").write_text("")
    base = ["--config-app", str(app_toml), "--config-connectors", str(conn_toml)]
    return base, plugins


def _run(base, plugins, *args, capsys):
    rc = main([*base, "migrate", "--plugins-dir", str(plugins), *args])
    out = capsys.readouterr().out
    return rc, (json.loads(out) if out.strip() else None)


def _calls(plugins: Path) -> list[dict]:
    log = plugins / "fakeapp" / "db" / "calls.json"
    return json.loads(log.read_text()) if log.exists() else []


def test_discovery_needs_a_db_module(env) -> None:
    _, plugins = env
    assert discover_migratable_apps(plugins) == ["fakeapp"]
    assert discover_migratable_apps(plugins / "nope") == []
    assert discover_migratable_apps(None) == []


def test_dry_run_lists_pending_and_applies_nothing(env, capsys) -> None:
    base, plugins = env
    rc, out = _run(base, plugins, "--dry-run", capsys=capsys)
    assert rc == 2  # pending revisions → a pre-flight can gate on it
    (app,) = out["apps"]
    assert app == {
        "app": "fakeapp", "target_connector": "fakeapp", "revision": "head",
        "pending": ["0001_init", "0002_more"], "status": "pending",
    }
    assert out["pending_total"] == 2 and out["errors"] == 0
    assert [c["fn"] for c in _calls(plugins)] == ["pending_revisions"]


def test_apply_calls_upgrade_schema_with_the_app_connector(env, capsys) -> None:
    base, plugins = env
    rc, out = _run(base, plugins, capsys=capsys)
    assert rc == 0
    (app,) = out["apps"]
    assert app["status"] == "applied" and app["result"] == 7
    calls = _calls(plugins)
    assert calls[-1] == {"fn": "upgrade_schema", "target": "fakeapp", "revision": "head"}
    # the registry handed to the plugin is the real one, loaded from --config-connectors
    assert sorted(calls[0]["names"]) == ["fakeapp", "other"]


def test_apply_records_the_upgrade_in_history(env, capsys, tmp_path) -> None:
    from liberty.versioning import ConfigVersionStore

    base, plugins = env
    assert _run(base, plugins, capsys=capsys)[0] == 0
    rows = ConfigVersionStore(tmp_path).list_upgrades()
    assert rows and rows[0]["component"] == "fakeapp-schema" and rows[0]["to_version"] == "0002_more"


def test_target_connector_and_revision_are_forwarded(env, capsys) -> None:
    base, plugins = env
    rc, out = _run(base, plugins, "--target-connector", "other", "--revision", "0001_init", capsys=capsys)
    assert rc == 0
    assert _calls(plugins)[-1] == {"fn": "upgrade_schema", "target": "other", "revision": "0001_init"}
    assert out["apps"][0]["target_connector"] == "other"


def test_unknown_connector_is_an_error_not_a_crash(env, capsys) -> None:
    base, plugins = env
    rc, out = _run(base, plugins, "--target-connector", "ghost", capsys=capsys)
    assert rc == 1
    assert out["apps"][0]["status"] == "error" and "ghost" in out["apps"][0]["reason"]
    assert _calls(plugins) == []  # never got as far as the plugin


def test_an_application_not_installed_here_is_said_not_an_error(env, capsys, tmp_path) -> None:
    # the delivery brings every application's plugin; one whose connector this installation does not have (never
    # installed, or uninstalled) has nothing to migrate — the upgrade's "migrations" line must not say error
    base, plugins = env
    conn_toml = Path(base[3])
    conn_toml.write_text(conn_toml.read_text().replace("[connectors.fakeapp]", "[connectors.gone]"))
    for args in ((), ("--dry-run",)):
        rc, out = _run(base, plugins, *args, capsys=capsys)
        assert rc == 0, args
        assert out["errors"] == 0 and out["apps"][0]["status"] == "not-installed"
        assert "fakeapp is not installed here" in out["apps"][0]["reason"]
    assert _calls(plugins) == []  # the plugin is never asked


def test_an_application_whose_database_is_not_set_up_is_said_not_an_error(env, capsys) -> None:
    # the delivery declares the application's pool, the installation never gave it an address (an application it does
    # not use): the upgrade's migrations go on — "not-set-up", exit 0, the plugin never asked
    base, plugins = env
    conn_toml = Path(base[3])
    conn_toml.write_text(conn_toml.read_text().replace('[connectors.fakeapp]\ntype = "sql"\npool = "default"',
                                                       '[pools.fakeapp]\nurl = ""\n\n[connectors.fakeapp]\ntype = "sql"\npool = "fakeapp"'))
    for args in ((), ("--dry-run",)):
        rc, out = _run(base, plugins, *args, capsys=capsys)
        assert rc == 0, (args, out)
        assert out["errors"] == 0 and out["apps"][0]["status"] == "not-set-up"
        assert "pool fakeapp has no address" in out["apps"][0]["reason"]
    assert _calls(plugins) == []


def test_unknown_app_fails_fast(env, capsys) -> None:
    base, plugins = env
    rc = main([*base, "migrate", "--plugins-dir", str(plugins), "--app", "bareapp"])
    err = capsys.readouterr().err
    assert rc == 1 and "bareapp" in err and "fakeapp" in err


def test_plugin_exception_is_reported_per_app(env, capsys) -> None:
    base, plugins = env
    (plugins / "fakeapp" / "db" / "__init__.py").write_text(
        "async def upgrade_schema(*, connectors, target_connector, revision='head'):\n"
        "    raise RuntimeError('boom')\n"
    )
    rc, out = _run(base, plugins, capsys=capsys)
    assert rc == 1
    assert out["apps"][0] == {"app": "fakeapp", "status": "error", "reason": "RuntimeError: boom"}


def test_stamp_then_apply(env, capsys) -> None:
    """--stamp REV sets the version through the plugin's stamp_revision, then applies what is pending
    (or just lists it with --dry-run)."""
    base, plugins = env
    (plugins / "fakeapp" / "db" / "__init__.py").write_text(PLUGIN_DB + '''

def stamp_revision(*, connectors, target_connector, revision):
    _log({"fn": "stamp_revision", "target": target_connector, "revision": revision})
    return 1
''')
    rc, out = _run(base, plugins, "--app", "fakeapp", "--stamp", "0006_x", "--dry-run", capsys=capsys)
    assert rc == 2 and out["apps"][0]["stamped"] == "0006_x" and out["apps"][0]["status"] == "pending"
    assert [c["fn"] for c in _calls(plugins)] == ["stamp_revision", "pending_revisions"]
    rc, out = _run(base, plugins, "--app", "fakeapp", "--stamp", "0006_x", capsys=capsys)
    assert rc == 0 and out["apps"][0]["status"] == "applied"
    assert [c["fn"] for c in _calls(plugins)][-2:] == ["pending_revisions", "upgrade_schema"]
    # without --app it refuses; a plugin without stamp_revision is an error, not a crash
    assert main([*base, "migrate", "--plugins-dir", str(plugins), "--stamp", "x"]) == 1
    (plugins / "fakeapp" / "db" / "__init__.py").write_text(PLUGIN_DB)
    sys.modules.pop("fakeapp.db", None)  # re-import the rewritten module
    rc, out = _run(base, plugins, "--app", "fakeapp", "--stamp", "x", capsys=capsys)
    assert rc == 1 and "stamp_revision" in out["apps"][0]["reason"]


def test_nothing_pending_still_runs_the_upgrade_as_a_repair(env, capsys) -> None:
    """With no revision pending, the app's upgrade still runs to head — it creates what a stamped revision never did
    (a table missing from a v1 database) — and the app is said up to date, nothing journaled as applied."""
    base, plugins = env
    assert _run(base, plugins, capsys=capsys)[0] == 0                  # applies the two pending revisions
    rc, out = _run(base, plugins, capsys=capsys)                        # nothing pending now
    app = out["apps"][0]
    assert rc == 0 and app["status"] == "up-to-date" and app["pending"] == []
    assert [c["fn"] for c in _calls(plugins)][-2:] == ["pending_revisions", "upgrade_schema"]


def test_the_tables_the_connectors_declare_are_applied(tmp_path, capsys) -> None:
    """migrate creates / completes the tables a connector declares (TableDef.structure); --dry-run lists them."""
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    app_toml = tmp_path / "app.toml"
    app_toml.write_text('[auth]\nbackend = "toml"\n' f'toml_path = "{tmp_path / "auth.toml"}"\n')
    conn_toml = tmp_path / "connectors.toml"
    conn_toml.write_text(
        f'[pools.default]\nurl = "{db_url}"\n\n[connectors.myapp]\ntype = "sql"\npool = "default"\n\n'
        '[[connectors.myapp.tables]]\nname = "items"\n[connectors.myapp.tables.structure]\n'
        'columns = [{name = "id", type = "integer", key = true}, {name = "label", type = "text", size = 40}]\n')
    base = ["--config-app", str(app_toml), "--config-connectors", str(conn_toml)]
    (tmp_path / "plugins").mkdir()
    rc, out = _run(base, tmp_path / "plugins", "--dry-run", capsys=capsys)
    assert rc == 2 and out["tables"][0]["status"] == "pending" and out["tables"][0]["table"] == "items"
    rc, out = _run(base, tmp_path / "plugins", capsys=capsys)
    assert rc == 0 and out["tables"][0]["status"] == "applied"
    rc, out = _run(base, tmp_path / "plugins", capsys=capsys)
    assert rc == 0 and out["tables"][0]["status"] == "up-to-date"


def test_the_cli_loads_the_connectors_as_the_server_does(tmp_path, monkeypatch) -> None:
    """``liberty-admin`` (migrate, run-install-jobs during an upgrade) passes what the server passes — Oracle thick
    mode above all: a database that requires Native Network Encryption refuses a thin connection (DPY-3001)."""
    import liberty.runtime as runtime
    from liberty.admin_cli import _load_registry
    from liberty.config import Settings
    from liberty.licensing import LicenseResult

    seen: dict = {}
    monkeypatch.setattr(runtime, "load_connectors", lambda path, **kw: seen.update(path=Path(path), **kw) or type("R", (), {})())
    settings = Settings()
    settings = settings.model_copy(update={
        "app": settings.app.model_copy(update={"oracle_thick": True}),
        "connectors": settings.connectors.model_copy(update={"config_path": tmp_path / "connectors.toml"}),
    })
    lic = LicenseResult(mode="full")
    _load_registry(settings, tmp_path / "connectors.toml", lic)
    assert seen["oracle_thick"] is True and seen["license"] is lic and seen["path"] == tmp_path / "connectors.toml"
    _load_registry(settings, tmp_path / "other.toml", lic)                 # --config-connectors
    assert seen["path"] == tmp_path / "other.toml" and seen["oracle_thick"] is True
