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
