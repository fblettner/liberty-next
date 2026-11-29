"""Interfaces: a source read, its rows transformed (or not), written to a target — the framework's small ETL.

An interface is declared in ``interfaces.toml`` (``[interfaces.<id>]``, edited in Liberty Next → Build → Interfaces)
and run from the studio or by a nomaflow job (a step of type ``interface``: several in order, on a schedule):

* **source** — a pool, then a table (joined to others on column pairs, the columns wanted, a filter) or a query of
  one's own (a SELECT);
* **mapping** — for each target column, the source column it takes and a rule (:data:`RULES`: trim, case, a constant,
  a default, a concatenation, part of a text, a replacement, a value mapping, a JD Edwards date, implied decimals, a
  number or a date read from text). No mapping: the columns the source and the target share, as they are — a copy;
* **target** — a pool and a table, written by adding the rows (``append``), replacing them (``replace``: emptied
  first) or merging them on keys (``merge``: the rows with the same keys replaced); created from the mapping when it
  is missing and ``create`` is set.

A run streams the source in batches and writes in one transaction: every row goes in, or — the first row a rule
cannot turn into the target's type stops it — none does, and that row is said. :func:`preview` transforms the first
rows and writes nothing. Not a replacement for an ETL product: no parallelism, no lookups across databases in a rule,
no change data capture — what the platform needs to bring data in, out and across its databases.
"""

from __future__ import annotations

import logging
import re
import time
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import text

_log = logging.getLogger(__name__)

PREVIEW_ROWS = 20
# schema.table — the schema may be the pool's ``#SCHEMA.<KEY>#`` (its ``schemas`` map: the interface follows the
# environment, as a query does)
_IDENT = re.compile(r"^(?:(?:#SCHEMA(?:\.[A-Za-z0-9_]+)?#|[A-Za-z_][A-Za-z0-9_$#]*)\.)?[A-Za-z_][A-Za-z0-9_$#]*$", re.IGNORECASE)


class InterfaceError(ValueError):
    """What stops an interface, said as it is."""


# ── the declaration ──────────────────────────────────────────────────────────────────────────────────

class JoinDef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table: str = Field(description="The table joined (schema.table).")
    alias: str = Field(description="Its short name in the columns, the filter and the join conditions.")
    type: Literal["inner", "left"] = Field(default="inner", description="inner: rows found on both sides; left: every row of the first.")
    on: list[str] = Field(min_length=1, description="The conditions, each 'a.COLUMN = b.COLUMN'.")


class SourceDef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pool: str = Field(description="The database read.")
    kind: Literal["table", "query"] = Field(default="table", description="A table (with its joins), or a query of one's own.")
    table: str | None = Field(default=None, description="table: the table read (schema.table); its short name is t.")
    joins: list[JoinDef] = Field(default_factory=list, description="table: the tables joined to it.")
    columns: list[str] = Field(default_factory=list, description="table: the columns read ('t.COL', 'a.COL AS NAME'); none: every one.")
    filter: str | None = Field(default=None, description="table: the rows read (a WHERE condition).")
    query: str | None = Field(default=None, description="query: the SELECT that gives the rows.")

    @model_validator(mode="after")
    def _says_what(self) -> SourceDef:
        if self.kind == "table" and not (self.table or "").strip():
            raise ValueError("a table source names its table")
        if self.kind == "query" and not (self.query or "").strip():
            raise ValueError("a query source gives its SELECT")
        return self


class MapDef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: str = Field(description="The target column.")
    source: str | None = Field(default=None, description="The source column it takes (none: a constant or a rule of its own).")
    rule: str = Field(default="none", description="What is done to the value (see RULES).")
    args: dict[str, Any] = Field(default_factory=dict, description="The rule's settings (value, columns, separator, start, length…).")
    type: Literal["text", "integer", "bigint", "number", "date", "datetime", "boolean"] | None = Field(
        default=None, description="The column's type when the target table is created (none: text).")
    size: int | None = Field(default=None, description="text: its size when the target table is created.")


class TargetDef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pool: str = Field(description="The database written.")
    table: str = Field(description="The table written (schema.table).")
    mode: Literal["append", "replace", "merge", "recreate"] = Field(default="append", description=(
        "append: add; replace: empty first; merge: replace the rows with the same keys; recreate: drop the table and create "
        "it anew at each run (its columns from the mapping, else the rows read) — for a table the interface owns, never "
        "one of Liberty's own nor one an application's models declare."))
    keys: list[str] = Field(default_factory=list, description="merge: the target columns that identify a row.")
    create: bool = Field(default=False, description="Create the table from the mapping when it is missing.")

    @model_validator(mode="after")
    def _merge_has_keys(self) -> TargetDef:
        if self.mode == "merge" and not self.keys:
            raise ValueError("a merge names the keys that identify a row")
        return self


class Interface(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, description="Its name in the lists.")
    l: dict[str, str] = Field(default_factory=dict, description="Its name in the other languages.")
    description: str | None = Field(default=None, description="What it brings where, in a sentence.")
    app: str | None = Field(default=None, description="The application it belongs to (lists group by it).")
    source: SourceDef
    mapping: list[MapDef] = Field(default_factory=list, description="The target columns and where each comes from; none: a copy of the shared columns.")
    target: TargetDef
    batch_size: int = Field(default=1000, ge=10, le=50_000, description="Rows written at a time.")

    @model_validator(mode="after")
    def _rules_known(self) -> Interface:
        for m in self.mapping:
            if m.rule not in RULES:
                raise ValueError(f"column {m.target}: unknown rule {m.rule!r} (one of {', '.join(sorted(RULES))})")
        return self


class InterfacesFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    interfaces: dict[str, Interface] = Field(default_factory=dict)


def load_interfaces(path: Path | str) -> InterfacesFile:
    """``interfaces.toml`` read (a missing file: no interface)."""
    import tomllib

    p = Path(path)
    if not p.exists():
        return InterfacesFile()
    try:
        return InterfacesFile.model_validate(tomllib.loads(p.read_text(encoding="utf-8")))
    except (ValidationError, ValueError) as exc:
        raise InterfaceError(f"{p.name}: {exc}") from exc


# ── the rules ────────────────────────────────────────────────────────────────────────────────────────

def _blank(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def _text(v: Any) -> str:
    return "" if v is None else str(v)


def _jde_date(v: Any) -> date | None:
    """JD Edwards' Julian date (CYYDDD: century 0 = 19xx, 1 = 20xx; year; day of the year) as a date; 0 / empty: none."""
    if _blank(v):
        return None
    n = int(Decimal(str(v).strip()))
    if n <= 0:
        return None
    year = 1900 + n // 1000
    return date(year, 1, 1) + timedelta(days=n % 1000 - 1)


def _number(v: Any, args: dict[str, Any]) -> Decimal | None:
    if _blank(v):
        return None
    if isinstance(v, (int, float, Decimal)):
        return Decimal(str(v))
    from liberty.jobs.steps.file_load import parse_number

    return parse_number(str(v), decimal=str(args.get("decimal") or "auto"))


def _divide(v: Any, args: dict[str, Any]) -> Decimal | None:
    n = _number(v, args)
    if n is None:
        return None
    if args.get("decimals") not in (None, ""):
        return n / (Decimal(10) ** int(args["decimals"]))
    return n / Decimal(str(args.get("by") or 1))


def _date(v: Any, args: dict[str, Any]) -> date | datetime | None:
    if _blank(v) or isinstance(v, (date, datetime)):
        return v or None
    fmt = str(args.get("format") or "%Y-%m-%d")
    moment = datetime.strptime(str(v).strip(), fmt)
    return moment if any(c in fmt for c in ("%H", "%M", "%S")) else moment.date()


def _substring(v: Any, args: dict[str, Any]) -> str | None:
    if v is None:
        return None
    s = _text(v)
    start = max(int(args.get("start") or 1), 1) - 1
    length = args.get("length")
    return s[start:start + int(length)] if length not in (None, "") else s[start:]


#: rule → (value, the whole source row, the rule's settings) → the target value
RULES: dict[str, Callable[[Any, dict[str, Any], dict[str, Any]], Any]] = {
    "none": lambda v, row, a: v,
    "trim": lambda v, row, a: _text(v).strip() if v is not None else None,
    "upper": lambda v, row, a: _text(v).upper() if v is not None else None,
    "lower": lambda v, row, a: _text(v).lower() if v is not None else None,
    "constant": lambda v, row, a: a.get("value"),
    "default": lambda v, row, a: a.get("value") if _blank(v) else v,
    "concat": lambda v, row, a: str(a.get("separator") or "").join(_text(row.get(str(c).lower())).strip() for c in (a.get("columns") or [])),
    "substring": lambda v, row, a: _substring(v, a),
    "replace": lambda v, row, a: _text(v).replace(str(a.get("from") or ""), str(a.get("to") or "")) if v is not None else None,
    "map": lambda v, row, a: (a.get("values") or {}).get(_text(v).strip(), a.get("else", v)),
    "jde_date": lambda v, row, a: _jde_date(v),
    "divide": lambda v, row, a: _divide(v, a),
    "number": lambda v, row, a: _number(v, a),
    "date": lambda v, row, a: _date(v, a),
}


# ── the run ──────────────────────────────────────────────────────────────────────────────────────────

def _checked(name: str, what: str) -> str:
    n = (name or "").strip()
    if not _IDENT.match(n):
        raise InterfaceError(f"{what} {name!r}: a table is written schema.table (letters, digits, _)")
    return n


def source_sql(src: SourceDef) -> str:
    """The SELECT that reads the source: the query given, or the table with its joins, columns and filter."""
    if src.kind == "query":
        return (src.query or "").strip().rstrip(";")
    sql = f"SELECT {', '.join(src.columns) if src.columns else '*'} FROM {_checked(src.table or '', 'table')} t"
    for j in src.joins:
        alias = (j.alias or "").strip()
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", alias):
            raise InterfaceError(f"join {j.table}: its short name must be letters, digits and _")
        sql += f" {'LEFT JOIN' if j.type == 'left' else 'JOIN'} {_checked(j.table, 'table')} {alias} ON {' AND '.join(f'({c})' for c in j.on)}"
    if (src.filter or "").strip():
        sql += f" WHERE {src.filter.strip()}"
    return sql


def transform(iface: Interface, row: dict[str, Any], target_columns: list[str] | None = None) -> dict[str, Any]:
    """One source row (its columns in lower case) turned into the target's: the mapping, else the shared columns."""
    if not iface.mapping:
        names = target_columns if target_columns is not None else list(row)
        return {c: row[c.lower()] for c in names if c.lower() in row}
    out: dict[str, Any] = {}
    for m in iface.mapping:
        value = row.get(m.source.lower()) if m.source else None
        try:
            out[m.target] = RULES[m.rule](value, row, m.args)
        except (ValueError, ArithmeticError, InvalidOperation, TypeError) as exc:
            raise InterfaceError(f"column {m.target} ({m.rule}): {value!r} — {exc}") from exc
    return out


def placed(registry: Any, iface: Interface, name: str = "") -> Interface:
    """*iface* with its ``#SCHEMA.<KEY>#`` replaced by the schemas of its pools — the source's in the tables, the query
    and the filter, the target's in its table. A key the pool does not map is said."""
    from liberty.connectors.sqltext import _apply_schema_placeholders

    pools = registry.pools

    def on(pool: str, value: str | None) -> str | None:
        if not value or "#" not in value or pool not in pools.names():
            return value
        try:
            return _apply_schema_placeholders(value, pools.schemas(pool), connector="interface", query=name or "?", pool=pool)
        except Exception as exc:  # noqa: BLE001 — ConnectorError: said as the interface's own problem
            raise InterfaceError(str(exc)) from exc

    s, t = iface.source, iface.target
    source = s.model_copy(update={"table": on(s.pool, s.table), "query": on(s.pool, s.query), "filter": on(s.pool, s.filter),
                                  "joins": [j.model_copy(update={"table": on(s.pool, j.table)}) for j in s.joins]})
    return iface.model_copy(update={"source": source, "target": t.model_copy(update={"table": on(t.pool, t.table)})})


def _fit(value: Any, col_type: Any, coerce_cell: Callable[[Any, Any], Any]) -> Any:
    """A value as the target column takes it (a driver such as asyncpg takes no int for a text column): a text into a
    text column kept as it is (JD Edwards' right-justified codes keep their leading spaces), anything else made the
    column's type — a number written as text, a number into a text column…"""
    from sqlalchemy import String, Text

    if value is None:
        return None
    if isinstance(col_type, (String, Text)) and isinstance(value, str):
        return value
    return coerce_cell(value, col_type)


def refuse_owned(registry: Any, iface: Interface) -> None:
    """``recreate`` drops the target: refused for a table Liberty or an application owns — said at the save, the
    preview and the run. *iface* with its ``#SCHEMA#`` placed, or not (it is placed here)."""
    if iface.target.mode != "recreate":
        return
    from liberty.app_schemas import owner_of

    table = placed(registry, iface).target.table
    owner = owner_of(registry, iface.target.pool, table)
    if owner:
        raise InterfaceError(f"{table} belongs to {owner}: an interface never drops it — write it another way")


def _engines(registry: Any, iface: Interface) -> tuple[Any, Any]:
    pools = registry.pools
    for p in (iface.source.pool, iface.target.pool):
        if p not in pools.names():
            raise InterfaceError(f"no pool {p!r}")
    return pools.engine(iface.source.pool), pools.engine(iface.target.pool)


def _split(table: str) -> tuple[str | None, str]:
    schema, _, name = table.rpartition(".")
    return (schema or None), name


async def _target_columns(engine: Any, table: str) -> list[Any]:
    from liberty.jobs.steps.sql_copy import _introspect_columns

    schema, name = _split(table)
    return await _introspect_columns(engine, schema=schema, table=name)


def _kind_of(values: list[Any]) -> str:
    """The column type the values read say: the first one given — a number (any: numeric), a date, a date and time, a
    yes / no; text otherwise (or when none is given)."""
    for v in values:
        if v is None:
            continue
        if isinstance(v, bool):
            return "boolean"
        if isinstance(v, (int, float, Decimal)):
            return "number"
        if isinstance(v, datetime):
            return "datetime"
        if isinstance(v, date):
            return "date"
        return "text"
    return "text"


async def _create_target(engine: Any, iface: Interface, rows: list[dict[str, Any]], names: list[str]) -> None:
    """The target table made from the mapping (or the source's columns, for a copy): each column's type as declared,
    else as the rows read say it (a number, a date…), else text."""
    from liberty.connectors import ddl
    from liberty.connectors.config import TableDef

    schema, name = _split(iface.target.table)

    def typed(col: str, declared: str | None = None, size: int | None = None) -> dict[str, Any]:
        kind = declared or _kind_of([r.get(col, r.get(col.lower())) for r in rows])
        return {"name": col, "type": kind, **({"size": size or 4000} if kind == "text" else {})}

    if iface.mapping:
        cols = [typed(m.target, m.type, m.size) for m in iface.mapping]
    else:
        cols = [typed(c) for c in names]
    for c in cols:
        if c["name"] in iface.target.keys:
            c["key"] = True
    td = TableDef.model_validate({"name": name, "structure": {"table": name, **({"schema": schema} if schema else {}), "columns": cols}})
    await ddl.apply(engine, td)


async def source_columns(registry: Any, iface: Interface) -> list[str]:
    """The columns the source gives, as the rows carry them — its SELECT run for no row (``WHERE 1 = 0`` around it):
    what the studio's mapping offers before any preview."""
    iface = placed(registry, iface)
    pools = registry.pools
    if iface.source.pool not in pools.names():
        raise InterfaceError(f"no pool {iface.source.pool!r}")
    async with pools.engine(iface.source.pool).connect() as conn:
        result = await conn.execute(text(f"SELECT * FROM ({source_sql(iface.source)}) lib_cols WHERE 1 = 0"))
        return list(result.keys())


async def preview(registry: Any, iface: Interface, rows: int = PREVIEW_ROWS) -> dict[str, Any]:
    """The first *rows* source rows, transformed — nothing written: ``{sql, source_columns, columns, rows}``."""
    iface = placed(registry, iface)
    refuse_owned(registry, iface)
    src_engine, tgt_engine = _engines(registry, iface)
    sql = source_sql(iface.source)
    target = [c.name for c in await _target_columns(tgt_engine, iface.target.table)] or None
    async with src_engine.connect() as conn:
        result = await conn.stream(text(sql), execution_options={"stream_results": True, "max_row_buffer": rows})
        source_columns = list(result.keys())
        raw = [r._mapping for r in await result.fetchmany(rows)]
        await result.close()
    out = [transform(iface, {str(k).lower(): v for k, v in r.items()}, target) for r in raw]
    columns = [m.target for m in iface.mapping] if iface.mapping else [c for c in (target or source_columns) if c.lower() in {s.lower() for s in source_columns}]
    return {"sql": sql, "source_columns": source_columns, "columns": columns, "target_exists": target is not None,
            "rows": [{k: (v.isoformat() if isinstance(v, (date, datetime)) else (str(v) if isinstance(v, Decimal) else v)) for k, v in r.items()} for r in out]}


async def run(registry: Any, iface: Interface, *, name: str = "") -> dict[str, Any]:
    """Run *iface*: ``{read, written, mode, target, seconds}``. One transaction on the target."""
    from liberty.jobs.steps.file_load import CellError, _adapt, coerce_cell

    started = time.perf_counter()
    iface = placed(registry, iface, name)
    src_engine, tgt_engine = _engines(registry, iface)
    sql = source_sql(iface.source)
    target = iface.target
    t_schema, t_name = _split(_checked(target.table, "target"))
    qualified = f"{t_schema}.{t_name}" if t_schema else t_name
    columns = await _target_columns(tgt_engine, target.table)
    if target.mode == "recreate" and columns:
        refuse_owned(registry, iface)
        async with tgt_engine.begin() as conn:
            await conn.execute(text(f"DROP TABLE {qualified}"))
        _log.info("interface %s: %s dropped, to be created anew", name or "?", target.table)
        columns = []
    read = written = 0
    async with src_engine.connect() as src:
        result = await src.stream(text(sql), execution_options={"stream_results": True, "max_row_buffer": iface.batch_size})
        first_batch: list[Any] | None = None
        batches = result.partitions(iface.batch_size)
        async for batch in batches:
            first_batch = list(batch)
            break
        if not columns:
            if not (target.create or target.mode == "recreate"):
                raise InterfaceError(f"no table {target.table} in the target database (set 'create' to have it made)")
            sample = [transform(iface, {str(k).lower(): v for k, v in r._mapping.items()}) for r in (first_batch or [])]
            await _create_target(tgt_engine, iface, sample, [m.target for m in iface.mapping] if iface.mapping else list(result.keys()))
            columns = await _target_columns(tgt_engine, target.table)
        types = {c.name.lower(): c for c in columns}
        names = [c.name for c in columns]
        dialect = tgt_engine.dialect.name

        def shaped(r: Any) -> dict[str, Any]:
            nonlocal read
            read += 1
            out = transform(iface, {str(k).lower(): v for k, v in r._mapping.items()}, names)
            row: dict[str, Any] = {}
            for k, v in out.items():
                col = types.get(k.lower())
                if col is None:
                    raise InterfaceError(f"column {k} is not in {target.table}")
                try:
                    row[col.name] = _fit(v, col.type, coerce_cell)
                except CellError as exc:
                    raise InterfaceError(f"source row {read}, column {col.name}: {exc} — nothing was written") from exc
            return _adapt(row, dialect)

        async with tgt_engine.begin() as tgt:
            if target.mode == "replace":
                await tgt.execute(text(f"DELETE FROM {qualified}"))
            insert_cols: list[str] | None = None

            quote = tgt.dialect.identifier_preparer.quote      # the database's own rule (Oracle: lower case unquoted)

            async def write(rows: list[dict[str, Any]]) -> None:
                nonlocal insert_cols, written
                if not rows:
                    return
                if insert_cols is None:
                    insert_cols = list(rows[0])
                bind = {c: f"p{i}" for i, c in enumerate(insert_cols)}      # neutral bind names: a column may hold $ or #
                if target.mode == "merge":
                    keys = [types[k.lower()].name for k in target.keys if k.lower() in types]
                    if len(keys) != len(target.keys):
                        raise InterfaceError(f"a key of the merge is not a column of {target.table}")
                    kb = {k: f"k{i}" for i, k in enumerate(keys)}
                    where = " AND ".join(f"{quote(k)} = :{kb[k]}" for k in keys)
                    await tgt.execute(text(f"DELETE FROM {qualified} WHERE {where}"), [{kb[k]: r.get(k) for k in keys} for r in rows])
                cols = ", ".join(quote(c) for c in insert_cols)
                await tgt.execute(text(f"INSERT INTO {qualified} ({cols}) VALUES ({', '.join(f':{bind[c]}' for c in insert_cols)})"),
                                  [{bind[c]: r.get(c) for c in insert_cols} for r in rows])
                written += len(rows)

            if first_batch:
                await write([shaped(r) for r in first_batch])
            async for batch in batches:
                await write([shaped(r) for r in batch])
    seconds = round(time.perf_counter() - started, 2)
    _log.info("interface %s: %d row(s) read, %d written to %s (%s) in %ss", name or "?", read, written, target.table, target.mode, seconds)
    return {"read": read, "written": written, "mode": target.mode, "target": target.table, "seconds": seconds}
