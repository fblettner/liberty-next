"""The starter application and its workspace (liberty.app_kit.write_workspace, ``liberty-app new <app> --workspace``):
the files a developer starts from in VS Code with Claude Code — and the starter really works: imported into an
installation, its table is created from its structure, its screen's queries write and read it, the function its page
calls answers, and its menu, screen and role load."""
from __future__ import annotations

import importlib
import sys
import tomllib
from pathlib import Path

import pytest

from liberty.app_kit import FILES, write_starter, write_workspace
from liberty.app_package import apply_import, check_package, open_package
from tests.test_app_package import _settings
from tests.test_app_package_web import web as _web_fixture


def test_a_workspace_holds_the_kit_a_readme_and_the_starter(tmp_path: Path) -> None:
    root = write_workspace(tmp_path / "ws", "shop", label="Shop", liberty="7.0.132")
    ws = tmp_path / "ws"
    assert root == ws / "shop"
    for rel in FILES:
        assert (ws / rel).is_file()
    assert "liberty-app check shop" in (ws / "README.md").read_text() and (ws / ".gitignore").is_file()
    assert (root / "pages" / "sdk.d.ts").is_file() and (root / "pages" / "home.tsx").is_file()
    manifest = tomllib.loads((root / "manifest.toml").read_text())
    assert manifest == {"id": "shop", "label": "Shop", "version": "0.1.0", "liberty": "7.0.132"}
    text = "".join(p.read_text() for p in root.rglob("*") if p.is_file() and p.suffix in (".toml", ".py", ".tsx"))
    assert "__app__" not in text and "__Label__" not in text and "__liberty__" not in text
    with pytest.raises(FileExistsError):
        write_starter(ws, "shop")
    # an exported application instead of the starter
    other = tmp_path / "exported" / "crm"
    other.mkdir(parents=True)
    (other / "manifest.toml").write_text('id = "crm"\n')
    got = write_workspace(tmp_path / "ws2", "crm", folder=other)
    assert (got / "manifest.toml").read_text() == 'id = "crm"\n' and (got / "pages" / "sdk.d.ts").is_file()


async def test_the_starter_works_once_imported(tmp_path: Path) -> None:
    from liberty.connectors import load_connectors
    from liberty.connectors import ddl
    from liberty.menus import load_menus
    from liberty.screens import load_screens

    write_workspace(tmp_path / "ws", "shop", label="Shop")
    s = _settings(tmp_path / "inst")
    with open_package(tmp_path / "ws" / "shop") as pkg:
        rep = await check_package(pkg, s)
        assert rep.ok, rep.problems
        assert not [w for w in rep.warnings if "Unused" in w]           # the page's function reads item_counts
        apply_import(pkg, s, trust_code=True, who="test")
    config = s.connectors.config_path
    # the installation sets the pool's address (Liberty Next → Pools): a database here
    text = config.read_text().replace('[pools.shop]\nurl = ""', f'[pools.shop]\nurl = "sqlite+aiosqlite:///{tmp_path / "shop.db"}"')
    config.write_text(text)
    reg = load_connectors(config, dictionary_path=config.parent / "dictionary.toml")
    try:
        conn = reg.sql("shop")
        (td,) = [t for t in conn.config.tables if t.structure is not None]
        done = await ddl.apply(reg.pools.engine("shop"), td)              # what liberty-admin migrate does
        assert done["statements"]
        for code, name, status in (("A1", "First", "open"), ("A2", "Second", "open"), ("B1", "Third", "closed")):
            await conn.execute("shop_item_post", {"ITEM_CODE": code, "ITEM_NAME": name, "STATUS": status, "NOTE": None})
        await conn.execute("shop_item_put", {"ITEM_CODE_ORIGINAL": "A2", "ITEM_NAME": "Second", "STATUS": "closed", "NOTE": "x"})
        rows = (await conn.execute("shop_item_get", {})).rows
        assert [dict(r)["item_code"].upper() if "item_code" in dict(r) else dict(r)["ITEM_CODE"] for r in rows] == ["A1", "A2", "B1"]
        # the function the home page calls, from the installed code
        plugins = str(tmp_path / "inst" / "plugins")
        sys.path.insert(0, plugins)
        try:
            functions = importlib.import_module("shop.functions")
            summary = await functions.j_summary(connectors=reg)
        finally:
            sys.path.remove(plugins)
            for name in [m for m in sys.modules if m == "shop" or m.startswith("shop.")]:
                del sys.modules[name]
        assert summary["total"] == 3
        assert {r["STATUS"]: int(r["ITEMS"]) for r in summary["statuses"]} == {"closed": 2, "open": 1}
    finally:
        await reg.aclose()
    screens = load_screens(s.screens.config_path)
    assert "items" in screens.screens["shop"]
    menus = load_menus(config.parent / "menus.toml")
    assert [i.id for i in menus.menus["shop"].items] == ["home", "items"]


web = _web_fixture    # an installation with the demo application, its admin routes


def test_the_workspace_routes(web) -> None:
    """GET /admin/application-workspace: a new application's workspace; GET /admin/applications/{app}/workspace: an
    installed one as a workspace — a zip with the kit, the README and the application."""
    import io
    import zipfile

    client, _s = web
    r = client.get("/admin/application-workspace", params={"app": "shop", "label": "Shop"})
    assert r.status_code == 200 and 'filename="shop-workspace.zip"' in r.headers["content-disposition"]
    names = set(zipfile.ZipFile(io.BytesIO(r.content)).namelist())
    assert {"shop-workspace/CLAUDE.md", "shop-workspace/README.md", "shop-workspace/shop/manifest.toml",
            "shop-workspace/shop/pages/home.tsx", "shop-workspace/shop/pages/sdk.d.ts",
            "shop-workspace/.claude/skills/build-app/SKILL.md"} <= names
    for bad in ("Shop", "nomaflow", "1abc", ""):
        assert client.get("/admin/application-workspace", params={"app": bad}).status_code == 422
    r = client.get("/admin/applications/demo/workspace")
    assert r.status_code == 200
    names = set(zipfile.ZipFile(io.BytesIO(r.content)).namelist())
    assert {"demo-workspace/demo/manifest.toml", "demo-workspace/demo/config/screens.toml", "demo-workspace/demo/load.py",
            "demo-workspace/demo/pages/sdk.d.ts", "demo-workspace/CLAUDE.md"} <= names
    assert client.get("/admin/applications/nobody/workspace").status_code == 404


async def test_the_job_step_that_creates_an_applications_database(tmp_path: Path) -> None:
    """liberty.connectors.provision:j_create_database — what an application's install job runs to create its own
    database (PostgreSQL: the pool's account and database on the admin pool's server); another database is said."""
    from liberty.connectors.config import PoolConfig
    from liberty.connectors.db import PoolRegistry
    from liberty.connectors.provision import ProvisionError, j_create_database
    from types import SimpleNamespace

    pools = PoolRegistry({"default": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'a.db'}"),
                          "shop": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'shop.db'}")})
    try:
        reg = SimpleNamespace(pools=pools)
        assert "not PostgreSQL" in (await j_create_database(connectors=reg, pool="shop"))["skipped"]
        with pytest.raises(ProvisionError):
            await j_create_database(connectors=reg, pool="nowhere")
    finally:
        await pools.dispose()
