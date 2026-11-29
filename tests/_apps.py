"""A small application for the tests of the admin routes: SQLite, a superuser ``admin`` and a plain ``reader`` (the
database accounts, as init-db makes them), the configuration files in the test's own folder."""
from __future__ import annotations

import asyncio


def superuser_app(tmp_path):
    """An application on SQLite with a superuser and a plain user (the database accounts, as init-db makes them)."""
    from pathlib import Path

    from liberty.auth.db import AuthDatabase
    from liberty.auth.service import AuthService
    from liberty.config import AISettings, AppSettings, AuthSettings, ConnectorSettings, InterfacesSettings, JobsSettings, Settings
    from liberty.connectors.config import PoolConfig
    from liberty.connectors.db import PoolRegistry
    from liberty.jobs import JobDatabase
    from liberty.main import create_app

    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    conn = tmp_path / "connectors.toml"
    conn.write_text(f'[pools.default]\nurl = "{db_url}"\n\n[connectors.myapp]\ntype = "sql"\npool = "default"\n')

    async def seed() -> None:
        pools = PoolRegistry({"default": PoolConfig(url=db_url)})
        auth = AuthDatabase(pools, "default")
        await auth.create_schema()
        await JobDatabase(pools, "default").create_schema()
        async with auth.session() as s:
            svc = AuthService(s)
            await svc.create_user("admin", password="adminpw", is_superuser=True)
            await svc.create_user("reader", password="readerpw")
        await pools.dispose()
    asyncio.run(seed())
    (tmp_path / "jobs.toml").write_text("")
    return create_app(Settings(
        app=AppSettings(static_dir=""), connectors=ConnectorSettings(config_path=Path(conn)),
        auth=AuthSettings(backend="db", jwt_secret="x" * 40, pool="default"), ai=AISettings(enabled=False),
        jobs=JobsSettings(config_path=tmp_path / "jobs.toml", pool="default"),
        interfaces=InterfacesSettings(config_path=tmp_path / "interfaces.toml"),
    ))


