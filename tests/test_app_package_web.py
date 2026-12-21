"""An application package through the web: exported by GET /admin/applications/{app}/export, uploaded and checked by
POST /admin/applications/packages (a superuser's), then imported by the framework's job liberty-app-import — its
configuration and folder written, the application recorded as added."""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from liberty.auth.dependencies import require_developer, require_superuser
from liberty.auth.principal import Principal
from liberty.jobs.steps.base import StepFailed
from tests.test_app_package import _entities, _settings
from tests.test_applications import _ctx

ROOT = Principal(id="0", username="root", is_superuser=True)


@pytest.fixture
def web(tmp_path: Path):
    from liberty.web.admin import router

    s = _settings(tmp_path)
    s.jobs.files_dir = tmp_path / "files"
    s.jobs.max_upload_mb = 5
    app = FastAPI()
    app.include_router(router)
    app.state.settings = s
    app.dependency_overrides[require_superuser] = lambda: ROOT
    app.dependency_overrides[require_developer] = lambda: ROOT
    return TestClient(app), s


async def test_export_upload_then_import(web, tmp_path: Path) -> None:
    from liberty.jobs.applications import import_application, remove_application, uploaded_packages

    client, s = web
    res = client.get("/admin/applications/demo/export")
    assert res.status_code == 200 and res.headers["content-type"] == "application/zip"
    assert 'filename="demo-1.0.0.zip"' in res.headers["content-disposition"]
    blob = res.content
    assert "demo/config/screens.toml" in zipfile.ZipFile(io.BytesIO(blob)).namelist()
    assert client.get("/admin/applications/nobody/export").status_code == 404

    before = _entities(s)
    await remove_application("demo", settings=s, ctx=_ctx())
    up = client.post("/admin/applications/packages", files={"file": ("demo-1.0.0.zip", blob, "application/zip")})
    assert up.status_code == 200, up.text
    body = up.json()
    assert body["manifest"]["id"] == "demo" and body["report"]["ok"] is True, body["report"]["problems"]
    plan = body["report"]["plan"]
    assert plan["installed"] is False and plan["needs_trust"] is False      # its code is the one already here
    assert uploaded_packages(s) == [body["package"]]

    with pytest.raises(StepFailed, match="no package"):
        await import_application("../../etc/passwd.zip", settings=s, ctx=_ctx())
    out = await import_application(body["package"], "false", settings=s, ctx=_ctx())
    assert out["application"] == "demo" and out["written"]["screens.toml"] == 1 and out["install_jobs"] == []
    after = _entities(s)
    after["connectors.toml"].pop(("pool", "demo")), before["connectors.toml"].pop(("pool", "demo"))
    assert after == before


async def test_a_package_with_new_code_needs_trust(web, tmp_path: Path) -> None:
    from liberty.jobs.applications import import_application

    client, s = web
    blob = client.get("/admin/applications/demo/export").content
    (tmp_path / "plugins" / "demo" / "load.py").write_text("def run():\n    return 'changed here'\n")
    body = client.post("/admin/applications/packages", files={"file": ("demo.zip", blob)}).json()
    assert body["report"]["plan"]["needs_trust"] and body["report"]["plan"]["code_changed"] == ["load.py"]
    with pytest.raises(StepFailed, match="brings code"):
        await import_application(body["package"], "false", settings=s, ctx=_ctx())
    await import_application(body["package"], "true", settings=s, ctx=_ctx())
    assert "return 1" in (tmp_path / "plugins" / "demo" / "load.py").read_text()


def test_what_is_not_a_package_is_refused(web) -> None:
    client, s = web
    assert client.post("/admin/applications/packages", files={"file": ("x.txt", b"hello")}).status_code == 422
    res = client.post("/admin/applications/packages", files={"file": ("x.zip", b"not a zip")})
    assert res.status_code == 422 and "not a package" in res.json()["detail"]
    assert client.post("/admin/applications/packages", files={"file": ("big.zip", b"0" * (6 * 1024 * 1024))}).status_code == 413
    from liberty.jobs.applications import uploaded_packages

    assert uploaded_packages(s) == []                                   # nothing refused is kept


def test_the_application_page_says_what_it_requires(web, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client, s = web
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(s.connectors.config_path.parent))      # its plugins/ beside the config
    (tmp_path / "plugins" / "main").mkdir()
    (tmp_path / "plugins" / "main" / "manifest.toml").write_text('id = "main"\nlabel = "Main"\nversion = "0.1.80"\n')
    (tmp_path / "plugins" / "demo" / "manifest.toml").write_text(
        'id = "demo"\nversion = "1.0.0"\nrequires = ["main>=0.1.90", "billing"]\n')
    data = client.get("/admin/applications/demo/catalog").json()
    assert data["requires"] == [
        {"app": "main", "label": "Main", "oldest": "0.1.90", "installed": True, "version": "0.1.80", "ok": False},
        {"app": "billing", "label": "billing", "oldest": None, "installed": False, "version": None, "ok": False},
    ]


async def test_the_library_keeps_each_version_and_offers_to_go_back(web, tmp_path: Path) -> None:
    """Each package imported is kept (<config>/../packages); the list says each one against what is installed; a kept
    one is checked for an import again (going back is then said), or taken out of the library."""
    from liberty.jobs.applications import import_application

    client, s = web
    for version in ("1.0.0", "2.0.0"):
        blob = client.get(f"/admin/applications/demo/export?version={version}").content
        body = client.post("/admin/applications/packages", files={"file": (f"demo-{version}.zip", blob)}).json()
        await import_application(body["package"], "true", "true", settings=s, ctx=_ctx())
    lib = tmp_path / "packages"
    assert sorted(p.name for p in lib.glob("*.zip")) == ["demo-1.0.0.zip", "demo-2.0.0.zip"]
    (lib / "notes.zip").write_bytes(b"not a package")                              # left aside
    library = client.get("/admin/applications").json()["library"]
    assert [(e["file"], e["state"], e["installed_version"]) for e in library] == [
        ("demo-2.0.0.zip", "installed", "2.0.0"), ("demo-1.0.0.zip", "older", "2.0.0")]
    assert library[0]["figures"]["screens"] == 1 and library[0]["label"] == "Demo"
    # going back from the library: checked as an upload is, the plan says it is older
    body = client.post("/admin/applications/library/demo-1.0.0.zip/check").json()
    assert body["report"]["plan"]["older"] is True and body["manifest"]["version"] == "1.0.0"
    assert client.post("/admin/applications/library/../etc.zip/check").status_code == 404
    assert client.post("/admin/applications/library/nothing.zip/check").status_code == 404
    assert client.delete("/admin/applications/library/demo-1.0.0.zip").json() == {"deleted": "demo-1.0.0.zip"}
    assert [e["file"] for e in client.get("/admin/applications").json()["library"]] == ["demo-2.0.0.zip"]


async def test_an_upgrade_runs_the_migrations_never_the_install_jobs(web, monkeypatch) -> None:
    """A package of an application already installed is an UPGRADE: what `liberty-admin migrate` runs for it (its schema,
    its declared tables) — never its install jobs (a reference data load, an audit trail's starting point), which ran
    when it was installed. A first import runs the install jobs."""
    from liberty.jobs import applications as appjobs
    from liberty.jobs.applications import import_application, remove_application

    client, s = web
    calls: list[str] = []

    async def install(app, parts, **_):
        calls.append(f"install {app}")
        return ["demo-init"]

    async def upgrade(app, parts, **_):
        calls.append(f"upgrade {app}")
        return ["schema: up-to-date"]

    monkeypatch.setattr(appjobs, "_check_and_install", install)
    monkeypatch.setattr(appjobs, "upgrade_schema", upgrade)
    blob = client.get("/admin/applications/demo/export").content
    up = client.post("/admin/applications/packages", files={"file": ("demo-1.0.0.zip", blob, "application/zip")}).json()
    out = await import_application(up["package"], settings=s, ctx=_ctx())         # installed already: an upgrade
    assert calls == ["upgrade demo"] and out["install_jobs"] == [] and out["schema"] == ["schema: up-to-date"]
    await remove_application("demo", settings=s, ctx=_ctx())
    up = client.post("/admin/applications/packages", files={"file": ("demo-1.0.0.zip", blob, "application/zip")}).json()
    out = await import_application(up["package"], settings=s, ctx=_ctx())         # not there: an install
    assert calls == ["upgrade demo", "install demo"] and out["install_jobs"] == ["demo-init"]
    # an application with no install job: its first install brings its databases up as an upgrade does
    calls.clear()

    async def nothing(app, parts, **_):
        calls.append(f"install {app}")
        return []

    monkeypatch.setattr(appjobs, "_check_and_install", nothing)
    await remove_application("demo", settings=s, ctx=_ctx())
    up = client.post("/admin/applications/packages", files={"file": ("demo-1.0.0.zip", blob, "application/zip")}).json()
    out = await import_application(up["package"], settings=s, ctx=_ctx())
    assert calls == ["install demo", "upgrade demo"] and out["schema"] == ["schema: up-to-date"]


def test_pending_upgrades_come_in_the_order_of_their_requirements(monkeypatch) -> None:
    from liberty.jobs import applications as appjobs

    lib = [
        {"app": "nomaexch", "file": "x2.zip", "version": "2", "state": "newer", "installed_version": "1", "requires": ["jdedwards", "nomajde >= 1.5"]},
        {"app": "nomajde", "file": "j2.zip", "version": "2", "state": "newer", "installed_version": "1", "requires": ["nomasx1"]},
        {"app": "nomajde", "file": "j3.zip", "version": "3", "state": "newer", "installed_version": "1", "requires": ["nomasx1"]},
        {"app": "nomasx1", "file": "s1.zip", "version": "1", "state": "installed", "installed_version": "1", "requires": []},
        {"app": "jdedwards", "file": "d2.zip", "version": "2", "state": "newer", "installed_version": "1", "requires": []},
        {"app": "shop", "file": "n.zip", "version": "1", "state": "new", "installed_version": None, "requires": []},
    ]
    monkeypatch.setattr("liberty.app_package.library", lambda settings, license=None: lib)
    got = appjobs.pending_upgrades(object())
    assert [(u["app"], u["file"]) for u in got] == [("jdedwards", "d2.zip"), ("nomajde", "j3.zip"), ("nomaexch", "x2.zip")]


async def test_upgrade_all_upgrades_what_the_library_holds_newer(web, monkeypatch) -> None:
    from liberty.app_package import keep_in_library, library
    from liberty.jobs import applications as appjobs
    from liberty.jobs.applications import upgrade_all

    client, s = web

    async def upgrade(app, parts, **_):
        return ["schema: up-to-date"]

    monkeypatch.setattr(appjobs, "upgrade_schema", upgrade)
    assert (await upgrade_all(settings=s, ctx=_ctx())) == {"upgraded": [], "failed": {}, "skipped": {}}
    blob = client.get("/admin/applications/demo/export", params={"version": "1.1.0"}).content
    pkg = s.connectors.config_path.parent / "demo-1.1.0-in.zip"
    pkg.write_bytes(blob)
    keep_in_library(pkg, s.connectors.config_path.parent)
    assert [e["state"] for e in library(s) if e["app"] == "demo"] == ["newer"]
    out = await upgrade_all("true", settings=s, ctx=_ctx())
    assert out["upgraded"] == ["demo 1.1.0"] and not out["failed"]
    assert [e["state"] for e in library(s) if e["app"] == "demo" and e["version"] == "1.1.0"] == ["installed"]


async def test_an_applications_history_and_database(web, monkeypatch) -> None:
    """GET /admin/applications/{app}/history: each package import journaled (from → to, who, its run); GET …/database:
    what migrate --dry-run says of it."""
    from liberty.jobs import applications as appjobs
    from liberty.jobs.applications import import_application

    client, s = web

    async def upgrade(app, parts, **_):
        return []

    monkeypatch.setattr(appjobs, "upgrade_schema", upgrade)
    assert client.get("/admin/applications/demo/history").json()["history"] == []
    blob = client.get("/admin/applications/demo/export", params={"version": "1.1.0"}).content
    up = client.post("/admin/applications/packages", files={"file": ("demo-1.1.0.zip", blob, "application/zip")}).json()
    ctx = _ctx()
    ctx.run_id = "run42"
    await import_application(up["package"], "true", settings=s, ctx=ctx)
    (row,) = client.get("/admin/applications/demo/history").json()["history"]
    assert (row["kind"], row["from"], row["to"], row["source"], row["run"]) == ("upgrade", "1.0.0", "1.1.0", "package", "run42")
    assert client.get("/admin/applications/demo/database").json()["status"] == "none"     # no runtime here


async def test_an_application_the_licence_does_not_cover_keeps_its_database_as_it_is() -> None:
    """Its connector held back (no licence for it): the upgrade passes its migrations over — never a failure — and
    they run once a key covers it."""
    from types import SimpleNamespace

    from liberty.jobs.applications import not_licensed, upgrade_schema

    held = SimpleNamespace(gated=frozenset({"nomasx1"}), unlicensed=frozenset({"nomajde"}))
    assert not_licensed(held, "nomasx1") and not_licensed(held, "nomajde") and not not_licensed(held, "nomahub")
    out = await upgrade_schema("nomasx1", SimpleNamespace(entities={}), settings=None,
                               app_state=SimpleNamespace(connectors=held))
    assert out == ["database: not licensed here"]
