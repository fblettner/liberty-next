"""The watermarks of the interfaces read in delta (:mod:`liberty.etl.interfaces`, ``load = "delta"``).

A delta reads only the rows changed since the last successful run of THAT interface: the moment that run started is
kept here, one row per interface, in ``ly2_interface_mark`` on the framework's pool (the auth pool, ``default`` when
nothing says otherwise). The table is made at its first use through :func:`liberty.schema_sync.sync_tables` (and the
columns a later release adds are added the same way), its changes journaled like every framework table's
(:func:`liberty.runtime.journal_schema`).

A moment is the server's local time, without a zone (what a JD Edwards date and time, a DATE or a TIMESTAMP column of
the source say): the interface's ``overlap_minutes`` covers a clock or a zone that differs. The mark is written AFTER
the target's transaction is committed — a mark that could not be written leaves the previous one, and the next run
reads a little more (a merge takes the same rows twice without harm), never less.
"""
from __future__ import annotations

import logging
import weakref
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Integer, String, delete, insert, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from liberty.schema_sync import sync_tables

_log = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Own metadata so ``create_all`` touches only the watermark table."""


class InterfaceMark(Base):
    __tablename__ = "ly2_interface_mark"

    interface: Mapped[str] = mapped_column(String(255), primary_key=True)
    mark: Mapped[datetime] = mapped_column(DateTime)                     # when the last successful run started
    load: Mapped[str] = mapped_column(String(10), default="delta")       # what that run read: full | delta
    rows_read: Mapped[int | None] = mapped_column(Integer)
    rows_written: Mapped[int | None] = mapped_column(Integer)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime)


_TABLE = InterfaceMark.__table__
_ready: weakref.WeakSet[Any] = weakref.WeakSet()       # the engines whose table is known to be there


class MarkStore:
    """Read and write the watermarks on *pool_name* of *pools*."""

    def __init__(self, pools: Any, pool_name: str = "default", *, settings: Any = None) -> None:
        self._pools = pools
        self._pool_name = pool_name
        self._settings = settings

    @classmethod
    def of(cls, registry: Any) -> MarkStore:
        """The store of the framework's pool for *registry* (its settings' ``[auth] pool``, else ``default``)."""
        settings = getattr(registry, "settings", None)
        pool = getattr(getattr(settings, "auth", None), "pool", None) or "default"
        return cls(registry.pools, pool, settings=settings)

    @property
    def pool(self) -> str:
        return self._pool_name

    async def _engine(self) -> Any:
        if self._pool_name not in self._pools.names():
            raise LookupError(f"no pool {self._pool_name!r} to keep the delta interfaces' watermarks in")
        engine = self._pools.engine(self._pool_name)
        if engine not in _ready:
            async with engine.begin() as conn:
                changes = await conn.run_sync(sync_tables, Base.metadata)
            if changes and self._settings is not None:
                from liberty.runtime import journal_schema

                journal_schema(self._settings, changes)
            _ready.add(engine)
        return engine

    async def get(self, interface: str) -> dict[str, Any] | None:
        """``{mark, load, read, written, at}`` of *interface*'s last successful run, or ``None`` (never run in delta)."""
        engine = await self._engine()
        async with engine.connect() as conn:
            row = (await conn.execute(select(_TABLE).where(_TABLE.c.interface == interface))).mappings().first()
        return _said(row) if row is not None else None

    async def all(self) -> dict[str, dict[str, Any]]:
        """Every interface's mark, by interface."""
        engine = await self._engine()
        async with engine.connect() as conn:
            rows = (await conn.execute(select(_TABLE))).mappings().all()
        return {r["interface"]: _said(r) for r in rows}

    async def put(self, interface: str, mark: datetime, *, load: str, read: int, written: int) -> None:
        """*interface*'s mark set to *mark* (the start of the run that just succeeded)."""
        engine = await self._engine()
        async with engine.begin() as conn:
            await conn.execute(delete(_TABLE).where(_TABLE.c.interface == interface))
            await conn.execute(insert(_TABLE).values(interface=interface, mark=mark, load=load, rows_read=read,
                                                     rows_written=written, ended_at=datetime.now().replace(microsecond=0)))


def _said(row: Any) -> dict[str, Any]:
    return {"mark": row["mark"], "load": row["load"], "read": row["rows_read"], "written": row["rows_written"], "at": row["ended_at"]}
