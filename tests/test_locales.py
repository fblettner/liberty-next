"""Languages an installation holds: the locale files and what the browser is given."""
from __future__ import annotations

from pathlib import Path

from liberty.locales import installed, laid_over, languages, read_dir


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_a_language_is_a_file_named_by_its_code(tmp_path: Path) -> None:
    _write(tmp_path / "es.toml", '[_language]\nname = "Español"\n\n[common]\nsave = "Guardar"\n')
    _write(tmp_path / "pt-BR.toml", '[common]\nsave = "Salvar"\n')
    _write(tmp_path / "notes.toml", '[common]\nsave = "x"\n')              # not a language code: left out
    _write(tmp_path / "de.toml", "this is not toml [")                     # does not parse: left out, never an error
    found = read_dir(tmp_path)
    assert sorted(found) == ["es", "pt-BR"] and found["es"]["common"]["save"] == "Guardar"
    assert read_dir(tmp_path / "missing") == {} and read_dir(None) == {}
    assert languages(found) == [{"code": "es", "name": "Español"}, {"code": "pt-BR", "name": ""}]


def test_texts_lay_over_one_another_table_by_table() -> None:
    base = {"common": {"save": "Save", "cancel": "Cancel"}, "nav": {"home": "Home"}}
    assert laid_over(base, {"common": {"save": "Record"}}) == {"common": {"save": "Record", "cancel": "Cancel"}, "nav": {"home": "Home"}}
    assert base["common"]["save"] == "Save"                                 # the base is not changed


def test_an_applications_texts_come_under_its_name_and_the_installation_may_reword_them(tmp_path: Path) -> None:
    config, plugins = tmp_path / "config" / "locales", tmp_path / "plugins"
    _write(plugins / "shop" / "locales" / "fr.toml", '[orders]\ntitle = "Commandes"\nempty = "Aucune commande"\n')
    _write(plugins / "shop" / "locales" / "es.toml", '[orders]\ntitle = "Pedidos"\n')
    _write(plugins / "other" / "pages" / "x.js", "")                         # an application without texts
    _write(config / "fr.toml", '[common]\nsave = "Valider"\n\n[apps.shop.orders]\ntitle = "Bons de commande"\n')
    found = installed(config, plugins)
    assert found["fr"] == {"apps": {"shop": {"orders": {"title": "Bons de commande", "empty": "Aucune commande"}}}, "common": {"save": "Valider"}}
    assert found["es"] == {"apps": {"shop": {"orders": {"title": "Pedidos"}}}}
    assert installed(tmp_path / "nothing", tmp_path / "nothing") == {}


def test_the_route_is_public_and_empty_when_the_installation_adds_nothing(tmp_path: Path, monkeypatch) -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from liberty.web.locales import router

    class App:
        locales_dir = tmp_path / "locales"

    class Settings:
        app = App()

    monkeypatch.setenv("LIBERTY_APPS_DIR", str(tmp_path / "config"))
    api = FastAPI()
    api.state.settings = Settings()
    api.include_router(router)
    client = TestClient(api)
    assert client.get("/api/locales").json() == {"languages": [], "bundles": {}}
    _write(tmp_path / "locales" / "es.toml", '[_language]\nname = "Español"\n[login]\ntitle = "Entrar"\n')
    answer = client.get("/api/locales").json()
    assert answer["languages"] == [{"code": "es", "name": "Español"}] and answer["bundles"]["es"]["login"]["title"] == "Entrar"
