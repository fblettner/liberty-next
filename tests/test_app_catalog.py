"""What an application says of itself (plugins/<app>/catalog/catalog.toml, its pictures beside it) and Liberty →
Overview's routes that read it: the text in the request's language, only the pictures listed, the figures counted
from the configuration — never typed."""
from __future__ import annotations

import tomllib
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from liberty.app_catalog import AppCatalog, figures, load_catalog, picture_file, summary
from liberty.applications import application_parts
from tests.test_applications import JOBS, _ctx, _docs, _install

CATALOG = """
pitch = "Sales from Excel files."
description = "Loads the sales, shows them."
points = ["Loads", "Overview"]
needs = ["A PostgreSQL database"]
liberty = "7.0.1"

[l.fr]
pitch = "Les ventes depuis des fichiers Excel."
points = ["Chargements", "Vue d'ensemble"]

[[pictures]]
file = "overview.png"
caption = "The overview"
l = { fr = { caption = "La vue d'ensemble" } }

[[pictures]]
file = "missing.webp"
caption = "Not delivered"
"""

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 16


def _catalog(root: Path, app: str = "demo", text: str = CATALOG) -> Path:
    folder = root / app / "catalog"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "catalog.toml").write_text(text)
    (folder / "overview.png").write_bytes(PNG)
    (folder / "secret.png").write_bytes(PNG)            # beside it, but not listed: never served
    return folder


# ── the model ───────────────────────────────────────────────────────────────────────────────
def test_the_texts_in_a_language_fall_back_to_the_first_one() -> None:
    cat = AppCatalog.model_validate(tomllib.loads(CATALOG))
    fr = cat.in_language("fr-FR")
    assert fr["pitch"] == "Les ventes depuis des fichiers Excel." and fr["points"] == ["Chargements", "Vue d'ensemble"]
    assert fr["description"] == "Loads the sales, shows them." and fr["needs"] == ["A PostgreSQL database"]
    assert fr["pictures"][0] == {"file": "overview.png", "caption": "La vue d'ensemble"}
    assert fr["pictures"][1]["caption"] == "Not delivered" and fr["liberty"] == "7.0.1"
    en = cat.in_language(None)
    assert en["pitch"] == "Sales from Excel files." and en["pictures"][0]["caption"] == "The overview"
    assert summary(cat, "fr") == {"label": None, "pitch": "Les ventes depuis des fichiers Excel.", "cover": "overview.png"}
    assert summary(None, "fr") is None


@pytest.mark.parametrize("file", ["../x.png", "a/b.png", "x.svg", "x.toml", ".hidden.png", "x..png"])
def test_a_picture_is_a_plain_file_name_of_a_known_type(file: str) -> None:
    with pytest.raises(ValidationError):
        AppCatalog.model_validate({"pictures": [{"file": file}]})


def test_an_unknown_field_is_refused_and_an_unreadable_catalogue_is_none(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        AppCatalog.model_validate({"pitch": "x", "price": 3})
    _catalog(tmp_path, text='pitch = "x"\nprice = 3\n')
    assert load_catalog("demo", tmp_path) is None
    assert load_catalog("nothing", tmp_path) is None and load_catalog("../demo", tmp_path) is None


def test_only_a_listed_picture_of_the_folder_is_served(tmp_path: Path) -> None:
    folder = _catalog(tmp_path)
    assert picture_file("demo", "overview.png", tmp_path) == (folder / "overview.png").resolve()
    assert picture_file("demo", "secret.png", tmp_path) is None              # in the folder, not listed
    assert picture_file("demo", "missing.webp", tmp_path) is None            # listed, not delivered
    assert picture_file("demo", "../catalog/overview.png", tmp_path) is None
    assert picture_file("demo", "catalog.toml", tmp_path) is None
    assert picture_file("../demo", "overview.png", tmp_path) is None
    # a listed name that is a link leading out of the folder
    outside = tmp_path / "outside.png"
    outside.write_bytes(PNG)
    (folder / "missing.webp").symlink_to(outside)
    assert picture_file("demo", "missing.webp", tmp_path) is None


def test_the_figures_are_counted_from_the_configuration() -> None:
    docs = _docs(ai='[ai.demo]\nstarters = ["x"]\n[ai.demo.playbooks.load]\nlabel = "Load"\nsteps = "1."\n')
    parts = application_parts(docs, "demo", jobs=tomllib.loads(JOBS))
    assert figures(parts, docs, pages=2) == {
        "screens": 1, "pages": 2, "menu": 2, "dashboards": 1, "explorer": 1, "jobs": 2, "roles": 1, "playbooks": 1,
        "interfaces": 0, "connectors": 2,
    }


# ── the routes ──────────────────────────────────────────────────────────────────────────────
def _req(s: Any, lang: str = "en", license_: Any = None) -> Any:
    return NS(app=NS(state=NS(settings=s, license=license_)), headers={"x-liberty-lang": lang})


@pytest.fixture
def install(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    s = _install(tmp_path)
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(s.connectors.config_path.parent))     # plugins = <config>/../plugins
    _catalog(tmp_path / "plugins")
    pages = tmp_path / "plugins" / "demo" / "pages"
    pages.mkdir(parents=True)
    (pages / "board.js").write_text("export default 1")
    return s


async def test_the_list_says_each_applications_state_card_and_figures(install: Any) -> None:
    from liberty.jobs.applications import remove_application
    from liberty.web.admin.applications import list_applications

    out = await list_applications(_req(install, "fr"), None)
    demo = next(a for a in out["installed"] if a["app"] == "demo")
    assert demo["state"] == "installed" and demo["catalog"]["cover"] == "overview.png"
    assert demo["catalog"]["pitch"].startswith("Les ventes")
    assert demo["figures"]["screens"] == 1 and demo["figures"]["jobs"] == 2 and demo["figures"]["pages"] == 1
    main = next(a for a in out["installed"] if a["app"] == "main")
    assert main["catalog"] is None and main["label"] == "main"                 # no catalogue: still listed

    await remove_application("demo", settings=install, ctx=_ctx())
    out = await list_applications(_req(install), None)
    (back,) = out["addable"]
    assert back["state"] == "ready" and back["figures"]["screens"] == 1 and back["figures"]["menu"] >= 1   # from the shipment


async def test_the_page_of_an_application_installed_or_delivered(install: Any) -> None:
    from liberty.jobs.applications import remove_application
    from liberty.web.admin.applications import application_catalog

    page = await application_catalog("demo", _req(install, "fr"), None)
    assert page["state"] == "installed" and page["removable"] is True and page["not_removable"] is None
    assert page["pitch"].startswith("Les ventes") and page["pictures"][0]["caption"] == "La vue d'ensemble"
    assert page["liberty"] == "7.0.1" and page["line"]["app"] == "demo" and page["catalog"] is True
    assert page["figures"]["roles"] == 1 and "label" in page

    await remove_application("demo", settings=install, ctx=_ctx())
    page = await application_catalog("demo", _req(install), None)
    assert page["state"] == "ready" and page["removable"] is False and page["pitch"] == "Sales from Excel files."
    assert page["line"]["removed"] is True and page["licensed"] is False

    main = await application_catalog("main", _req(install), None)
    assert main["catalog"] is False and main["pictures"] == [] and main["liberty"] is None and main["liberty_ok"] is None

    with pytest.raises(HTTPException) as e:
        await application_catalog("nothing", _req(install), None)
    assert e.value.status_code == 404


async def test_the_frameworks_own_application_has_a_page_and_no_remove(install: Any) -> None:
    from liberty.web.admin.applications import application_catalog

    menus = install.menus.config_path
    menus.write_text(menus.read_text() + '\n[menus.nomaflow]\nlabel = "Jobs"\n[[menus.nomaflow.items]]\nid = "jobs"\nlabel = "Jobs"\n')
    page = await application_catalog("nomaflow", _req(install), None)
    assert page["state"] == "installed" and page["removable"] is False and page["not_removable"] == "framework"


async def test_an_application_the_licence_does_not_cover(install: Any) -> None:
    from liberty.jobs.applications import remove_application
    from liberty.web.admin.applications import application_catalog

    config = install.connectors.config_path.parent
    for p in (install.connectors.config_path, config / ".bundled" / "connectors.toml"):
        p.write_text(p.read_text().replace("[connectors.demo]\n", "[connectors.demo]\nlicensed = true\n", 1))
    await remove_application("demo", settings=install, ctx=_ctx())
    page = await application_catalog("demo", _req(install), None)
    assert page["state"] == "unlicensed" and page["covered"] is False and page["licensed"] is True


async def test_a_picture_is_served_only_when_listed(install: Any) -> None:
    from liberty.web.admin.applications import application_picture

    res = await application_picture("demo", "overview.png", _req(install), None)
    assert res.media_type == "image/png" and Path(res.path).name == "overview.png"
    for app, file in (("demo", "secret.png"), ("demo", "..%2Fcatalog.toml"), ("demo", "../catalog/catalog.toml"),
                      ("main", "overview.png"), ("../demo", "overview.png")):
        with pytest.raises(HTTPException) as e:
            await application_picture(app, file, _req(install), None)
        assert e.value.status_code == 404


def test_versions_compare_by_their_numbers() -> None:
    from liberty.app_manifest import version_tuple

    assert version_tuple("7.0.107") > version_tuple("7.0.99") and version_tuple("7.0.107rc1") == (7, 0, 107)
    assert version_tuple(None) == () and version_tuple("0.0.0+dev") == (0, 0, 0)
