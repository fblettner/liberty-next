"""Tables an application owns, declared in its connector (``TableDef.structure``) and kept up to date by the framework.

:func:`plan` compares the declaration with what the database has and says what would be done — every statement in
the database's own dialect — and what is refused:

* a missing table is created, with its key and indexes;
* a missing column is added (one that may not be empty needs a default: a filled table would refuse it);
* a text is widened, a number given more digits; a column that must no longer be required is made optional;
* a missing index is created.

Refused, and said: narrowing a column, changing what it holds, making an optional column required, changing the
key. Nothing is ever dropped: a column the database has and the declaration lacks is kept, and said.

:func:`apply` runs the plan's statements in one transaction. :func:`structure_from_database` reads an existing table
as a declaration (to start one from a table already there).
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    inspect,
    text,
    types as satypes,
)
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.schema import CreateIndex, CreateTable

from liberty.connectors.config import ColumnDef, TableDef, TableStructure

DEFAULT_TEXT_SIZE = 255
_NUMBER = re.compile(r"^-?\d+(\.\d+)?$")


class DdlError(ValueError):
    """A declaration that cannot be turned into a table (said as it is)."""


def table_name(td: TableDef) -> str:
    return (td.structure.table if td.structure and td.structure.table else td.name).strip()


def _sa_type(c: ColumnDef) -> Any:
    if c.type == "text":
        return String(c.size or DEFAULT_TEXT_SIZE)
    if c.type == "integer":
        return Integer()
    if c.type == "bigint":
        return BigInteger()
    if c.type == "number":
        return Numeric(c.precision, c.scale) if c.precision else Numeric()
    if c.type == "date":
        return Date()
    if c.type == "datetime":
        return DateTime()
    if c.type == "boolean":
        return Boolean()
    return Text()


def _sa_column(c: ColumnDef) -> Column:
    default = None
    if c.default is not None and str(c.default) != "":
        default = text(c.default) if _NUMBER.match(str(c.default)) else str(c.default)
    # no implicit numbering (SERIAL / IDENTITY): a key comes from the data or the dictionary's sequence, as the screens expect
    return Column(c.name, _sa_type(c), primary_key=c.key, nullable=c.nullable and not c.key, server_default=default, autoincrement=False)


def sa_table(td: TableDef) -> Table:
    """The declaration as a SQLAlchemy table (its key and indexes with it)."""
    st = td.structure
    if st is None or not st.columns:
        raise DdlError(f"table {td.name!r} declares no column")
    names = [c.name for c in st.columns]
    if len({n.lower() for n in names}) != len(names):
        raise DdlError(f"table {td.name!r}: a column is declared twice")
    meta = MetaData(schema=st.schema_ or None)
    table = Table(table_name(td), meta, *(_sa_column(c) for c in st.columns))
    for ix in st.indexes:
        unknown = [c for c in ix.columns if c.lower() not in {n.lower() for n in names}]
        if unknown:
            raise DdlError(f"index {ix.name!r} names a column the table does not declare: {', '.join(unknown)}")
        Index(ix.name, *(table.c[next(n for n in names if n.lower() == c.lower())] for c in ix.columns), unique=ix.unique)
    return table


def _kind(t: Any) -> str:
    """What a type the database reports holds, in the declaration's words."""
    if isinstance(t, satypes.Boolean):
        return "boolean"
    if isinstance(t, satypes.DateTime):
        return "datetime"
    if isinstance(t, satypes.Date):
        return "date"
    if isinstance(t, (satypes.Text, satypes.CLOB)) or (isinstance(t, satypes.String) and not getattr(t, "length", None)):
        return "clob"
    if isinstance(t, satypes.String):
        return "text"
    if isinstance(t, satypes.BigInteger):
        return "bigint"
    if isinstance(t, satypes.Integer):
        return "integer"
    if isinstance(t, satypes.Numeric):
        scale = getattr(t, "scale", None)
        precision = getattr(t, "precision", None)
        if (scale in (0, None)) and precision and precision <= 9 and not isinstance(t, satypes.Float):
            return "integer" if scale == 0 else "number"
        return "number"
    return "text"


def _alter_type(dialect: str, q_table: str, q_col: str, type_sql: str, nullable: bool | None = None) -> str:
    if dialect == "oracle":
        return f"ALTER TABLE {q_table} MODIFY ({q_col} {type_sql})"
    if dialect in ("mssql",):
        return f"ALTER TABLE {q_table} ALTER COLUMN {q_col} {type_sql}{'' if nullable is None else (' NULL' if nullable else ' NOT NULL')}"
    if dialect in ("mysql", "mariadb"):
        return f"ALTER TABLE {q_table} MODIFY {q_col} {type_sql}"
    if dialect == "sqlite":
        return ""                                       # SQLite: a column's type is not enforced; nothing to widen
    return f"ALTER TABLE {q_table} ALTER COLUMN {q_col} TYPE {type_sql}"


def _optional(dialect: str, q_table: str, q_col: str, type_sql: str) -> str:
    if dialect == "oracle":
        return f"ALTER TABLE {q_table} MODIFY ({q_col} NULL)"
    if dialect == "mssql":
        return f"ALTER TABLE {q_table} ALTER COLUMN {q_col} {type_sql} NULL"
    if dialect in ("mysql", "mariadb"):
        return f"ALTER TABLE {q_table} MODIFY {q_col} {type_sql} NULL"
    if dialect == "sqlite":
        return ""
    return f"ALTER TABLE {q_table} ALTER COLUMN {q_col} DROP NOT NULL"


def plan_sync(conn: Connection, td: TableDef) -> dict[str, Any]:
    """What applying *td* on *conn*'s database would do (see the module): ``{table, exists, statements, refused,
    kept}``. Reads only."""
    table = sa_table(td)
    dialect = conn.dialect
    st = td.structure
    assert st is not None
    schema = st.schema_ or None
    insp = inspect(conn)
    prep = dialect.identifier_preparer
    q_table = prep.format_table(table)
    out: dict[str, Any] = {"table": f"{schema}.{table.name}" if schema else table.name, "exists": False, "statements": [], "refused": [], "kept": []}
    if not insp.has_table(table.name, schema=schema):
        out["statements"].append(str(CreateTable(table).compile(dialect=dialect)).strip())
        out["statements"] += [str(CreateIndex(ix).compile(dialect=dialect)).strip() for ix in sorted(table.indexes, key=lambda i: i.name or "")]
        return out
    out["exists"] = True
    have = {c["name"].lower(): c for c in insp.get_columns(table.name, schema=schema)}
    ddl = dialect.ddl_compiler(dialect, None)
    types = dialect.type_compiler_instance
    declared = {c.name.lower(): c for c in st.columns}
    for c in st.columns:
        col = table.c[c.name]
        got = have.get(c.name.lower())
        q_col = prep.quote(c.name)
        if got is None:
            if not col.nullable and col.server_default is None:
                out["refused"].append(f"{c.name}: a new column that may not be empty needs a default (the table has rows already, perhaps)")
                continue
            out["statements"].append(f"ALTER TABLE {q_table} ADD {ddl.get_column_specification(col)}".strip())
            continue
        kind = _kind(got["type"])
        if kind != c.type and not (c.type == "bigint" and kind == "integer") and not (c.type == "number" and kind in ("integer", "bigint")):
            out["refused"].append(f"{c.name}: the database holds {kind}, the declaration says {c.type} — a type is not changed")
            continue
        type_sql = types.process(col.type)
        if c.type == "text":
            length = getattr(got["type"], "length", None) or 0
            want = c.size or DEFAULT_TEXT_SIZE
            if want > length and (stmt := _alter_type(dialect.name, q_table, q_col, type_sql, got.get("nullable"))):
                out["statements"].append(stmt)
            elif want < length:
                out["refused"].append(f"{c.name}: {length} characters in the database, {want} declared — a column is not narrowed")
        elif c.type == "number" and c.precision:
            p_have, s_have = getattr(got["type"], "precision", None), getattr(got["type"], "scale", None) or 0
            if p_have and (c.precision > p_have or (c.scale or 0) > s_have):
                if c.precision - (c.scale or 0) < p_have - s_have or (c.scale or 0) < s_have:
                    out["refused"].append(f"{c.name}: fewer digits than the database's ({p_have},{s_have}) — a number is not narrowed")
                elif stmt := _alter_type(dialect.name, q_table, q_col, type_sql, got.get("nullable")):
                    out["statements"].append(stmt)
            elif p_have and (c.precision < p_have or (c.scale or 0) < s_have):
                out["refused"].append(f"{c.name}: fewer digits than the database's ({p_have},{s_have}) — a number is not narrowed")
        if got.get("nullable") is False and col.nullable and not c.key:
            if stmt := _optional(dialect.name, q_table, q_col, type_sql):
                out["statements"].append(stmt)
        elif got.get("nullable") and not col.nullable and not c.key:
            out["refused"].append(f"{c.name}: may be empty in the database — made required by hand once every row has a value")
    out["kept"] = [name for name in (c["name"] for c in have.values()) if name.lower() not in declared]
    pk_have = [n.lower() for n in (insp.get_pk_constraint(table.name, schema=schema) or {}).get("constrained_columns") or []]
    pk_want = [c.name.lower() for c in st.columns if c.key]
    if pk_want and sorted(pk_have) != sorted(pk_want):
        out["refused"].append(f"the key: {', '.join(pk_have) or 'none'} in the database, {', '.join(pk_want)} declared — a key is not changed")
    have_ix = {(ix.get("name") or "").lower() for ix in insp.get_indexes(table.name, schema=schema)}
    for ix in sorted(table.indexes, key=lambda i: i.name or ""):
        if (ix.name or "").lower() not in have_ix:
            out["statements"].append(str(CreateIndex(ix).compile(dialect=dialect)).strip())
    return out


async def plan(engine: AsyncEngine, td: TableDef) -> dict[str, Any]:
    async with engine.connect() as conn:
        return await conn.run_sync(plan_sync, td)


async def apply(engine: AsyncEngine, td: TableDef) -> dict[str, Any]:
    """Run what :func:`plan` says, in one transaction; returns the plan that was run."""
    async with engine.begin() as conn:
        done = await conn.run_sync(plan_sync, td)
        for stmt in done["statements"]:
            await conn.execute(text(stmt))
    return done


def _column(name: str, t: Any, *, nullable: bool, key: bool) -> dict[str, Any]:
    """One column in the declaration's words, from its SQLAlchemy type."""
    kind = _kind(t)
    col: dict[str, Any] = {"name": name, "type": kind}
    if kind == "text":
        col["size"] = getattr(t, "length", None) or DEFAULT_TEXT_SIZE
    if kind == "number":
        if getattr(t, "precision", None):
            col["precision"] = t.precision
        if getattr(t, "scale", None):
            col["scale"] = t.scale
    if key:
        col["key"] = True
    if not nullable and not key:
        col["nullable"] = False
    return col


def structure_from_model(table: Table) -> dict[str, Any]:
    """A table an application's models declare (its SQLAlchemy ``Table``), in the declaration's words — shown, never
    applied: the application's own migrations create and change it. Each column also says its model's type as written
    (``model_type``: JSONB, ARRAY… that the declaration has no word for)."""
    columns = []
    for c in table.columns:
        t = c.type.impl_instance if isinstance(c.type, satypes.TypeDecorator) else c.type
        col = _column(c.name, t, nullable=bool(c.nullable), key=bool(c.primary_key))
        try:
            col["model_type"] = str(t)
        except Exception:  # noqa: BLE001 — a type that cannot say itself out of a dialect
            col["model_type"] = type(t).__name__
        columns.append(col)
    indexes = [{"name": ix.name, "columns": [c.name for c in ix.columns], **({"unique": True} if ix.unique else {})}
               for ix in sorted(table.indexes, key=lambda i: str(i.name)) if ix.name]
    return {"table": table.name, **({"schema": table.schema} if table.schema else {}), "columns": columns, "indexes": indexes}


def structure_from_database_sync(conn: Connection, name: str, schema: str | None = None) -> dict[str, Any]:
    """An existing table read as a declaration (``TableStructure`` as a dict): columns, key, indexes."""
    insp = inspect(conn)
    if not insp.has_table(name, schema=schema):
        raise DdlError(f"no table {name!r} in this database")
    pk = {n.lower() for n in (insp.get_pk_constraint(name, schema=schema) or {}).get("constrained_columns") or []}
    columns = [_column(c["name"], c["type"], nullable=c.get("nullable", True), key=c["name"].lower() in pk)
               for c in insp.get_columns(name, schema=schema)]
    indexes = [{"name": ix["name"], "columns": list(ix["column_names"]), **({"unique": True} if ix.get("unique") else {})}
               for ix in insp.get_indexes(name, schema=schema) if ix.get("name") and all(ix.get("column_names") or [None])]
    TableStructure.model_validate({"columns": columns, "indexes": indexes})
    return {"table": name, **({"schema": schema} if schema else {}), "columns": columns, "indexes": indexes}


async def structure_from_database(engine: AsyncEngine, name: str, schema: str | None = None) -> dict[str, Any]:
    async with engine.connect() as conn:
        return await conn.run_sync(structure_from_database_sync, name, schema)
