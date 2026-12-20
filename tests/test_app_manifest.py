"""An application's manifest (liberty.app_manifest): plugins/<app>/manifest.toml read and checked against its folder,
laid over the vendor's applications.toml (a field it sets wins, the others kept), the oldest Liberty it runs on (its
manifest's, else its catalogue's) — and the add job that refuses it on an older Liberty, nothing written."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from liberty.app_manifest import (
    MANIFEST_FILE,
    framework_too_old,
    load_manifest,
    load_manifests,
    plugins_dir_of,
    required_liberty,
    with_manifests,
)
from liberty.applications import VENDOR_FILE, read_declaration, shipped_declaration
from liberty.config_merge import skipped_parts
from liberty.jobs.steps.base import StepFailed
from tests.test_applications import FILES, _ctx, _install


def _manifest(root: Path, app: str, text: str) -> Path:
    path = root / app / MANIFEST_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


# ── read and checked ─────────────────────────────────────────────────────────────────────────
def test_a_manifest_is_read_only_when_it_names_its_folder(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    _manifest(tmp_path, "demo", 'id = "demo"\nlabel = "Demo"\nl = { fr = "Démo" }\noptional = true\nliberty = "7.0.132"\n')
    m = load_manifest("demo", tmp_path)
    assert m is not None and (m.label, m.l, m.optional, m.liberty) == ("Demo", {"fr": "Démo"}, True, "7.0.132")
    assert m.declared() == {"label": "Demo", "l": {"fr": "Démo"}, "optional": True}

    _manifest(tmp_path, "other", 'id = "demo"\n')                         # names another application
    _manifest(tmp_path, "typo", 'id = "typo"\noptionnal = true\n')        # a field it does not know
    _manifest(tmp_path, "broken", 'id = "broken\n')                       # not TOML
    with caplog.at_level("WARNING", logger="liberty.app_manifest"):
        assert load_manifest("other", tmp_path) is None
        assert load_manifest("typo", tmp_path) is None
        assert load_manifest("broken", tmp_path) is None
    assert "not its folder" in caplog.text and "optionnal" in caplog.text
    assert load_manifest("../demo", tmp_path) is None and load_manifest("absent", tmp_path) is None
    assert set(load_manifests(tmp_path)) == {"demo"} and load_manifests(tmp_path / "nowhere") == {}


def test_only_the_fields_a_manifest_sets_win(tmp_path: Path) -> None:
    declaration = {"demo": {"optional": True, "label": "Demo", "l": {"fr": "Démo"}}, "main": {"label": "Main"}}
    _manifest(tmp_path, "demo", 'id = "demo"\nlabel = "Sales demo"\n')       # optional and l left out: kept
    _manifest(tmp_path, "main", 'id = "main"\noptional = false\n')
    _manifest(tmp_path, "exch", 'id = "exch"\noptional = true\n')             # declared by its manifest only
    out = with_manifests(declaration, tmp_path)
    assert out["demo"] == {"optional": True, "label": "Sales demo", "l": {"fr": "Démo"}}
    assert out["main"] == {"label": "Main", "optional": False}
    assert out["exch"] == {"optional": True}
    assert declaration["demo"]["label"] == "Demo"                             # the given declaration untouched


# ── where it is read: the declaration of a configuration folder, of the last shipment ───────
def test_the_declaration_takes_the_manifests_beside_the_config(tmp_path: Path) -> None:
    s = _install(tmp_path)
    config = s.connectors.config_path.parent
    assert plugins_dir_of(config) == tmp_path / "plugins"
    assert shipped_declaration(config)["demo"] == {"optional": True, "label": "Demo"}
    _manifest(tmp_path / "plugins", "demo", 'id = "demo"\nlabel = "Sales demo"\nl = { fr = "Démo des ventes" }\n')
    assert shipped_declaration(config)["demo"] == {"optional": True, "label": "Sales demo", "l": {"fr": "Démo des ventes"}}
    # without a shipment on record: the live folder's own declaration, the manifests laid over it too
    shutil.rmtree(config / ".bundled")
    assert read_declaration(config)["demo"] == {"label": "Sales demo", "l": {"fr": "Démo des ventes"}}
    assert shipped_declaration(config) == read_declaration(config)


def test_an_application_optional_by_its_manifest_is_left_out_of_an_install(tmp_path: Path) -> None:
    wheel, live = tmp_path / "payload" / "config", tmp_path / "live" / "config"
    wheel.mkdir(parents=True)
    live.mkdir(parents=True)
    for f, text in FILES.items():
        (wheel / f).write_text(text)
    assert skipped_parts(wheel, live)[0] == []                                # no declaration: every application taken
    _manifest(tmp_path / "payload" / "plugins", "demo", 'id = "demo"\noptional = true\n')
    apps, keys = skipped_parts(wheel, live)
    assert apps == ["demo"] and ("screen/demo", "sales") in keys["screens.toml"]
    # and its manifest saying otherwise wins over applications.toml
    (wheel / VENDOR_FILE).write_text('[applications.demo]\noptional = true\n')
    _manifest(tmp_path / "payload" / "plugins", "demo", 'id = "demo"\noptional = false\n')
    assert skipped_parts(wheel, live)[0] == []


# ── the oldest Liberty it runs on ────────────────────────────────────────────────────────────
def test_the_liberty_it_needs_is_its_manifests_else_its_catalogues(tmp_path: Path) -> None:
    (tmp_path / "demo" / "catalog").mkdir(parents=True)
    (tmp_path / "demo" / "catalog" / "catalog.toml").write_text('liberty = "7.0.120"\n')
    assert required_liberty("demo", tmp_path) == "7.0.120"
    _manifest(tmp_path, "demo", 'id = "demo"\nliberty = "7.0.132"\n')
    assert required_liberty("demo", tmp_path) == "7.0.132"
    _manifest(tmp_path, "demo", 'id = "demo"\n')                              # the manifest says nothing: the catalogue
    assert required_liberty("demo", tmp_path) == "7.0.120"
    assert required_liberty("absent", tmp_path) is None


def test_too_old_only_when_both_versions_are_known() -> None:
    assert framework_too_old("7.0.132", "7.0.131") and framework_too_old("7.1.0", "7.0.200")
    assert not framework_too_old("7.0.132", "7.0.132") and not framework_too_old("7.0.99", "7.0.131")
    assert not framework_too_old(None, "7.0.1") and not framework_too_old("", "7.0.1")
    assert not framework_too_old("7.0.132", "0.0.0+dev") and not framework_too_old("7.0.132", "")


async def test_adding_is_refused_on_an_older_liberty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from liberty.jobs import applications as jobs_apps

    s = _install(tmp_path)
    await jobs_apps.remove_application("demo", settings=s, ctx=_ctx())
    config = s.connectors.config_path.parent
    before = {p.name: p.read_text() for p in config.glob("*.toml")}
    _manifest(tmp_path / "plugins", "demo", 'id = "demo"\nliberty = "7.0.200"\n')
    monkeypatch.setattr(jobs_apps, "__version__", "7.0.131")
    with pytest.raises(StepFailed, match=r"demo needs Liberty Next 7\.0\.200 or later; this server runs 7\.0\.131"):
        await jobs_apps.add_application("demo", settings=s, ctx=_ctx())
    assert {p.name: p.read_text() for p in config.glob("*.toml")} == before    # nothing written
    monkeypatch.setattr(jobs_apps, "__version__", "7.0.200")
    out = await jobs_apps.add_application("demo", settings=s, ctx=_ctx())
    assert out["added"]["screens.toml"] == 1
