"""Seed data: a spreadsheet or a delimited file loaded into a table, from the table's editor (Liberty Next → Connectors →
a table → Structure → "Load a file…").

The file is read as the job step ``file_load`` reads it (:mod:`liberty.jobs.steps.file_load`: the first row is the
header, a column is matched by its name, each value coerced to the column's type). One transaction: every row goes in,
or — the first row that cannot be read stops it — none does, and that row is said. ``replace`` empties the table
first (in the same transaction). For a file that comes back, every day or every month, a nomaflow job with a
``file_load`` step is the tool (rejects kept, partitions, a watched folder).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

MAX_ROWS = 200_000


class SeedError(ValueError):
    """What stops the load, said as it is."""


async def load_file(engine: AsyncEngine, *, table: str, schema: str | None, path: Path, replace: bool = False,
                    sheet: str | None = None) -> dict[str, Any]:
    """Load *path* into *table*: ``{rows, columns, replaced}`` — the rows written and the columns they filled."""
    from liberty.jobs.steps.base import StepFailed
    from liberty.jobs.steps.file_load import CellError, _adapt, _row_values, build_plan, open_reader
    from liberty.jobs.steps.sql_copy import _introspect_columns, _qualified

    columns = await _introspect_columns(engine, schema=schema, table=table)
    if not columns:
        raise SeedError(f"no table {table!r} in this database — apply its structure first")
    reader = open_reader(path, sheet=sheet, delimiter=None, encoding="utf-8-sig")
    try:
        _line, header = next(reader)
    except StopIteration:
        raise SeedError(f"{path.name} is empty") from None
    try:
        plan = build_plan(header, columns, mapping={}, constants={}, path_name=path.name)
    except StepFailed as exc:
        raise SeedError(str(exc).removeprefix("file_load: ")) from exc
    names = plan.loaded
    sql = text(f"INSERT INTO {_qualified(schema, table)} ({', '.join(f'\"{n}\"' for n in names)}) "
               f"VALUES ({', '.join(f':{n}' for n in names)})")
    dialect = engine.dialect.name
    rows: list[dict[str, Any]] = []
    for line, cells in reader:
        if not any(c not in (None, "") for c in cells):
            continue                                   # a blank line
        try:
            rows.append(_adapt(_row_values(plan, cells), dialect))
        except CellError as exc:
            raise SeedError(f"{path.name}, line {line}: {exc} — nothing was loaded") from exc
        if len(rows) > MAX_ROWS:
            raise SeedError(f"{path.name} holds more than {MAX_ROWS:,} rows: load it with a nomaflow job (file_load)")
    async with engine.begin() as conn:
        if replace:
            await conn.execute(text(f"DELETE FROM {_qualified(schema, table)}"))
        for i in range(0, len(rows), 1000):
            await conn.execute(sql, rows[i:i + 1000])
    return {"rows": len(rows), "columns": names, "replaced": replace}
