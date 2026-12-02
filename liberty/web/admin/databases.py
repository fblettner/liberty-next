"""``/admin`` — the installation's PostgreSQL databases, read as an analysis (Liberty Next → Operate → Databases):
each database's size and growth, its largest tables, autovacuum, the connections, the jobs of the last days and what a
rule says of it. :mod:`liberty.databases` does the reading; a database can be backed up, or dropped — never one of
Liberty's own (:func:`liberty.databases.framework_pools`)."""

from __future__ import annotations

from typing import Any

from fastapi import Request
from liberty.web.admin._base import Developer, Superuser, router
from pydantic import BaseModel


@router.get("/databases", summary="Read the databases")
async def get_databases(request: Request, _: Developer, history_days: int = 90) -> dict[str, Any]:
    """``{databases, jobs, figures, findings}`` — every PostgreSQL database the pools point at (once per database),
    read side by side; a database that cannot be read is said and the others still read."""
    from liberty.databases import j_databases

    return await j_databases(connectors=request.app.state.connectors, settings=request.app.state.settings,
                             history_days=max(1, min(int(history_days), 400)))


@router.get("/databases/{pool}/backup", summary="Back up a database")
async def backup_database(pool: str, request: Request, principal: Superuser) -> Any:
    """A PostgreSQL database reached by *pool*, dumped by ``pg_dump`` (custom format: ``pg_restore`` reads it) and handed
    over as a file. Needs ``pg_dump`` beside the server, of the server's major version or newer: where it is missing
    (the Docker image), 503 says how — ``./liberty backup`` on Docker, the PostgreSQL client tools elsewhere."""
    import asyncio
    import logging
    import os
    import shutil
    import tempfile
    from datetime import UTC, datetime
    from pathlib import Path

    from fastapi import HTTPException, status
    from fastapi.responses import FileResponse
    from starlette.background import BackgroundTask

    registry = request.app.state.connectors
    if pool not in registry.pools.names():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"no pool {pool!r}")
    engine = registry.pools.engine(pool)
    if engine.dialect.name != "postgresql":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="a backup is made of a PostgreSQL database only")
    if shutil.which("pg_dump") is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=(
            "pg_dump is not installed beside the server. Docker: `./liberty backup` saves every database. "
            "A Python install: add the PostgreSQL client tools (postgresql16 or newer), then try again."))
    url = engine.url
    folder = Path(tempfile.mkdtemp(prefix="liberty-backup-"))
    out = folder / f"{url.database}-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}.dump"
    args = ["pg_dump", "--no-password", "--format=custom", "--file", str(out),
            "--host", url.host or "localhost", "--port", str(url.port or 5432), "--username", url.username or "", url.database or ""]
    proc = await asyncio.create_subprocess_exec(*args, env={**os.environ, "PGPASSWORD": url.password or ""},
                                                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    _o, err = await proc.communicate()
    if proc.returncode != 0:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"pg_dump: {err.decode(errors='replace').strip()[:400]}")
    logging.getLogger(__name__).info("database %s backed up through pool %s by %s (%d bytes)", url.database, pool, principal.username, out.stat().st_size)
    return FileResponse(out, filename=out.name, media_type="application/octet-stream",
                        background=BackgroundTask(shutil.rmtree, folder, ignore_errors=True))


class DropBody(BaseModel):
    confirm: str = ""   # the database's name, typed: what was read is what is dropped


@router.post("/databases/{pool}/drop", summary="Drop a database")
async def drop_database(pool: str, body: DropBody, request: Request, principal: Superuser) -> dict[str, Any]:
    """Drop the PostgreSQL database *pool* reaches — its name typed in ``confirm``. Refused for Liberty's own databases
    (the pools of ``default``, the accounts, the job history, the notifications, the change packages) and the server's
    maintenance ones. The pools that point at it are closed and stay in the configuration (``{steps, pools}`` names
    them: Administer → Pools removes them)."""
    import logging

    from fastapi import HTTPException, status
    from sqlalchemy.exc import DBAPIError

    from liberty.connectors.provision import ProvisionError, drop_postgres_database
    from liberty.databases import framework_pools, postgres_databases

    registry = request.app.state.connectors
    if pool not in registry.pools.names():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"no pool {pool!r}")
    engine = registry.pools.engine(pool)
    if engine.dialect.name != "postgresql":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="a database is dropped on PostgreSQL only")
    entry = next((d for d in postgres_databases(registry) if pool in d["pools"]), None)
    database = (entry or {}).get("database") or engine.url.database or ""
    if body.confirm.strip() != database:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"type the database's name, {database}, to drop it")
    pools = (entry or {}).get("pools") or [pool]
    own = sorted(set(pools) & framework_pools(request.app.state.settings))
    if own:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            detail=f"{database} holds Liberty's own tables (pool {', '.join(own)}): it is never dropped from here")
    for p in pools:                      # our connections first: nothing of ours keeps the database open
        await registry.pools.release(p)
    try:
        done = await drop_postgres_database(engine, database=database)
    except ProvisionError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except DBAPIError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail=str(getattr(exc, "orig", exc)).splitlines()[0][:400]) from exc
    logging.getLogger(__name__).warning("database %s dropped through pool %s by %s", database, pool, principal.username)
    return {**done, "pools": pools}
