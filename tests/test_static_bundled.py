"""The web interface of a pip / pipx install: no ``frontend/dist`` beside the working directory, the one built into
the package (``liberty/static``, :func:`liberty.main.bundled_static`) is served; a ``frontend/dist`` that is there (a
checkout, the Docker image) still wins; with neither, the API alone."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import liberty.main as main
from liberty.config import AISettings, AppSettings, AuthSettings, ChartSettings, ConnectorSettings, DashboardSettings, JobsSettings, MenuSettings, ScreenSettings, Settings


def _app(tmp_path: Path, static_dir: Path) -> object:
    conn = tmp_path / "connectors.toml"
    conn.write_text(f'[pools.default]\nurl = "sqlite+aiosqlite:///{tmp_path / "app.db"}"\n')
    jobs = tmp_path / "jobs.toml"
    jobs.write_text("")
    return main.create_app(Settings(
        app=AppSettings(static_dir=str(static_dir)), connectors=ConnectorSettings(config_path=conn),
        menus=MenuSettings(config_path=tmp_path / "menus.toml"), screens=ScreenSettings(config_path=tmp_path / "screens.toml"),
        charts=ChartSettings(config_path=tmp_path / "charts.toml"), dashboards=DashboardSettings(config_path=tmp_path / "dashboards.toml"),
        auth=AuthSettings(backend="toml", jwt_secret="static-bundled-test-secret-0123456789", config_path=tmp_path / "auth.toml"),
        ai=AISettings(enabled=False), jobs=JobsSettings(config_path=jobs, pool="default"),
    ))


def _page(folder: Path, text: str) -> Path:
    folder.mkdir(parents=True)
    (folder / "index.html").write_text(f"<html><body>{text}</body></html>")
    return folder


@pytest.fixture
def bundled(tmp_path, monkeypatch) -> Path:
    folder = _page(tmp_path / "package_static", "bundled")
    monkeypatch.setattr(main, "bundled_static", lambda: folder)
    return folder


def test_a_pipx_install_serves_the_interface_of_the_package(tmp_path, bundled) -> None:
    with TestClient(_app(tmp_path, tmp_path / "frontend" / "dist")) as client:     # no frontend/dist there
        r = client.get("/")
        assert r.status_code == 200 and "bundled" in r.text
        assert client.get("/health").status_code == 200                              # the API still wins


def test_a_frontend_dist_beside_it_still_wins(tmp_path, bundled) -> None:
    beside = _page(tmp_path / "frontend" / "dist", "checkout")
    with TestClient(_app(tmp_path, beside)) as client:
        assert "checkout" in client.get("/").text


def test_with_neither_the_api_alone(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(main, "bundled_static", lambda: tmp_path / "nothing")
    with TestClient(_app(tmp_path, tmp_path / "frontend" / "dist")) as client:
        assert client.get("/").status_code == 404 and client.get("/health").status_code == 200
