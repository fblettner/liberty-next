"""``liberty-app`` (liberty.app_cli): a new application's folder, an export, the check and the import of a package —
refused without --trust-code when it brings code — and a folder packed."""
from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from liberty import app_cli
from tests.test_app_package import _settings


@pytest.fixture
def installation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    s = _settings(tmp_path)
    monkeypatch.setattr(app_cli, "_settings", lambda args: s)
    return s


def test_export_check_import(tmp_path: Path, installation, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "demo.zip"
    assert app_cli.main(["export", "demo", "-o", str(out), "--version", "1.2.0"]) == 0
    text = capsys.readouterr().out
    assert str(out) in text and "shared actions taken with it: audit_log, notify_sale" in text
    assert app_cli.main(["check", str(out)]) == 0
    assert "OK — it can be imported" in capsys.readouterr().out
    # its code changed here: the import asks to trust it
    (tmp_path / "plugins" / "demo" / "load.py").write_text("def run():\n    return 9\n")
    assert app_cli.main(["import", str(out), "--dry-run"]) == 0
    assert "dry run: nothing written" in capsys.readouterr().out
    assert app_cli.main(["import", str(out)]) == 1
    assert "--trust-code" in capsys.readouterr().out
    assert app_cli.main(["import", str(out), "--trust-code"]) == 0
    assert "migrate --app demo" in capsys.readouterr().out     # an upgrade: its migrations, not its install jobs
    assert "return 1" in (tmp_path / "plugins" / "demo" / "load.py").read_text()
    assert app_cli.main(["export", "nomaflow", "-o", str(tmp_path / "x.zip")]) == 1


def test_new_then_pack(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    plugins = tmp_path / "plugins"
    assert app_cli.main(["new", "orders", "--label", "Orders", "--plugins", str(plugins)]) == 0
    root = plugins / "orders"
    (root / "config").mkdir()
    (root / "config" / "menus.toml").write_text('[menus.orders]\nlabel = "Orders"\n')
    out = tmp_path / "orders.zip"
    capsys.readouterr()
    assert app_cli.main(["pack", str(root), "-o", str(out)]) == 0
    names = set(zipfile.ZipFile(out).namelist())
    assert {"orders/manifest.toml", "orders/package.json", "orders/config/menus.toml"} <= names
    (root / "config" / "screens.toml").write_text('[screens.other.x]\nlabel = "X"\n')
    assert app_cli.main(["pack", str(root), "-o", str(out)]) == 1
    assert "not orders's — screens.toml — screen/other: x" in capsys.readouterr().out
    assert app_cli.main(["new", "orders", "--plugins", str(plugins)]) == 1


def test_force_takes_the_packages_version_of_what_was_changed_here(tmp_path: Path, installation,
                                                                    capsys: pytest.CaptureFixture[str]) -> None:
    """A developer's loop: export, edit the package, import it back — without --force their edit is kept out (this
    installation changed the entity since the previous version), with --force it lands."""
    import tomli_w
    import tomllib

    folder = tmp_path / "work"
    assert app_cli.main(["export", "demo", "--folder", str(folder)]) == 0
    screens = folder / "demo" / "config" / "screens.toml"
    doc = tomllib.loads(screens.read_text())
    doc["screens"]["demo"]["sales"]["label"] = "Sales (edited in the package)"
    screens.write_text(tomli_w.dumps(doc))
    live = tomllib.loads(installation.screens.config_path.read_text())
    live["screens"]["demo"]["sales"]["label"] = "Sales (changed here)"
    installation.screens.config_path.write_text(tomli_w.dumps(live))
    capsys.readouterr()
    assert app_cli.main(["import", str(folder / "demo")]) == 0
    assert "kept (changed here): screen/demo: sales" in capsys.readouterr().out
    assert tomllib.loads(installation.screens.config_path.read_text())["screens"]["demo"]["sales"]["label"] == "Sales (changed here)"
    assert app_cli.main(["import", str(folder / "demo"), "--force"]) == 0
    assert tomllib.loads(installation.screens.config_path.read_text())["screens"]["demo"]["sales"]["label"] == "Sales (edited in the package)"


def test_the_kit_of_a_workspace(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """CLAUDE.md and the two skills, generic — none of Nomana's repositories named — written into a workspace; a file
    the workspace changed is kept unless --force; shipped in the wheel."""
    import tomllib

    from liberty.app_kit import FILES, KIT_DIR

    ws = tmp_path / "ws"
    assert app_cli.main(["kit", str(ws)]) == 0
    for rel in FILES:
        text = (ws / rel).read_text()
        assert "liberty-apps" not in text and "../liberty" not in text and "build-wheel" not in text, rel
    assert "name: evolve-app" in (ws / ".claude/skills/evolve-app/SKILL.md").read_text()
    (ws / "CLAUDE.md").write_text("# ours\n")
    capsys.readouterr()
    assert app_cli.main(["kit", str(ws)]) == 0
    assert "kept (it differs" in capsys.readouterr().out and (ws / "CLAUDE.md").read_text() == "# ours\n"
    assert app_cli.main(["kit", str(ws), "--force"]) == 0 and (ws / "CLAUDE.md").read_bytes() == (KIT_DIR / "CLAUDE.md").read_bytes()
    data = tomllib.loads((Path(__file__).resolve().parent.parent / "pyproject.toml").read_text())
    shipped = data["tool"]["setuptools"]["package-data"]["liberty.app_kit"]
    assert "CLAUDE.md" in shipped and any("SKILL.md" in g for g in shipped)
