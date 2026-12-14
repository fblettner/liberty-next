"""Interfaces: a source read, its rows transformed (or not), written to a target — the framework's small ETL.

An interface is declared in ``interfaces.toml`` (``[interfaces.<id>]``, edited in Liberty Next → Build → Interfaces)
and run from the studio or by a nomaflow job (a step of type ``interface``: several in order, on a schedule):

* **source** — a pool, then a table (joined to others on column pairs, the columns wanted, a filter) or a query of
  one's own (a SELECT) — or an **API endpoint** that gives rows (``rows_field``: the rows a screen reads,
  :mod:`liberty.connectors.api_rows`), called with fixed parameters (``{{TODAY}}`` / ``{{TODAY-n}}`` written as the day),
  every page read when its server pages, and optionally once **for each row** of a SELECT on a pool — that row's
  columns bind the endpoint's parameters of their names and are added to the rows the call returns (an invoice's
  lines carry its keys). Up to :data:`ROW_CAP` rows a run, said in its outcome when reached;
* **mapping** — for each target column, the source column it takes and a rule (:data:`RULES`: trim, case, a constant,
  a default, a concatenation, part of a text, a replacement, a value mapping, a JD Edwards date, implied decimals, a
  number or a date read from text). No mapping: the columns the source and the target share, as they are — a copy;
* **target** — a pool and a table, written by adding the rows (``append``), replacing them (``replace``: emptied
  first) or merging them on keys (``merge``: the rows with the same keys replaced); created from the mapping when it
  is missing and ``create`` is set. A merge says what becomes of the target's rows the source no longer has
  (``missing``): kept (the default — a source purged, the target keeps its history), deleted, or flagged (a date-time
  column of the target set to the moment they went; a row that comes back is merged with it empty). The keys read go
  to a work table and the rows whose key is not there are deleted or flagged in the same transaction — on a run that
  read every row only (a delta's own runs leave them: its full runs check them).

**Full or delta** (``load``): a full load reads every row; a delta reads only the rows changed since the last
successful run of that interface (``delta``: the column that says when a row changed — a date, a timestamp or a JD
Edwards Julian date, with its time column —, the WHERE written here with bind parameters only, so it reads the same on
every database; the watermark kept by :mod:`liberty.etl.marks`). A delta merges or adds, never replaces; its first run,
and a run asked ``full``, read everything and set the watermark anew. ``{{TODAY}}`` / ``{{TODAY-n}}`` / ``{{SINCE}}``
in a SQL source's condition or query are bound parameters (the day; the watermark), in an API source's parameter the
day written YYYY-MM-DD — an API source reads in delta through ``{{SINCE}}``. A table may be read through a database
link: ``#DBLINK.<KEY>#`` after its name, the source pool's ``dblinks`` (as a connector's query).

**Per environment**: ``#ENVIRONMENT.<connector>#`` anywhere in an interface (a constant, a condition, a query, a
parameter, ``missing_where``) is the environment the run is on — the job's Environment, the step's, the one picked on
the page — when it is one of that connector's, else the connector's own pool: an application that keeps its rows per
environment (as ``:LIBERTY_POOL`` in its queries) syncs each one with the same interface, a job (or a schedule) per
environment. A delta keeps a watermark per environment.

A run streams the source in batches and writes in one transaction: every row goes in, or — the first row a rule
cannot turn into the target's type stops it — none does, and that row is said. :func:`preview` transforms the first
rows and writes nothing. Not a replacement for an ETL product: no parallelism, no lookups across databases in a rule,
no log-based change data capture — what the platform needs to bring data in, out and across its databases.
"""

from __future__ import annotations

import contextlib
import json
import logging
import re
import secrets
import time
from collections.abc import AsyncIterator
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import text

_log = logging.getLogger(__name__)

PREVIEW_ROWS = 20
#: an API source: the rows a run reads at most (the run's outcome says when it stopped there), the page asked of a
#: server that pages when the interface does not say its size, the calls a preview makes at most (``each``)
ROW_CAP = 100_000
DEFAULT_PAGE = 1000
PREVIEW_CALLS = 5
_SELECT = re.compile(r"^\s*(?:select|with)\b", re.IGNORECASE)
#: ``{{TODAY}}``, ``{{TODAY-7}}``, ``{{TODAY+1}}``, ``{{SINCE}}`` in an API source's parameter: the day, YYYY-MM-DD
_DAY_TOKEN = re.compile(r"\{\{\s*(TODAY|SINCE)\s*(?:([+-])\s*(\d{1,5}))?\s*\}\}", re.IGNORECASE)
#: the same in a SQL source's condition or query — a bound parameter (written between quotes or not)
_SQL_TOKEN = re.compile(r"('?)\{\{\s*(TODAY|SINCE)\s*(?:([+-])\s*(\d{1,5}))?\s*\}\}\1", re.IGNORECASE)
_SINCE = re.compile(r"\{\{\s*SINCE\b", re.IGNORECASE)
#: what ``{{SINCE}}`` is when there is no watermark (a full load, a delta's first run): everything
EPOCH = datetime(1900, 1, 1)
# schema.table — the schema may be the pool's ``#SCHEMA.<KEY>#`` (its ``schemas`` map: the interface follows the
# environment, as a query does)
_IDENT = re.compile(r"^(?:(?:#SCHEMA(?:\.[A-Za-z0-9_]+)?#|[A-Za-z_][A-Za-z0-9_$#]*)\.)?[A-Za-z_][A-Za-z0-9_$#]*$", re.IGNORECASE)
# a source table read through a database link: ``@LINK`` (``@LINK.DOMAIN``) after its name, or the pool's
# ``#DBLINK.<KEY>#`` not placed yet
_LINK = re.compile(r"(?:@[A-Za-z0-9_$#.]+|#DBLINK(?:\.[A-Za-z0-9_]+)?#)$", re.IGNORECASE)
# a column a delta reads: COL, or t.COL / a.COL (a table source's short names)
_COLUMN = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_]*\.)?[A-Za-z_][A-Za-z0-9_$#]*$")
#: ``#ENVIRONMENT.<connector>#``, anywhere in an interface (a constant, a condition, a query, a parameter, missing_where):
#: the environment the run is on — the job's, the step's, the one picked on the page — when it is one of that
#: connector's, else the connector's own pool. What an application keeping its rows per environment of another
#: connector writes (as ``:LIBERTY_POOL`` in a query): one interface, the job's Environment says which rows
_ENV_TOKEN = re.compile(r"#ENVIRONMENT\.([A-Za-z0-9_]+)#", re.IGNORECASE)
_POOL_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")


class InterfaceError(ValueError):
    """What stops an interface, said as it is."""


# ── the declaration ──────────────────────────────────────────────────────────────────────────────────

class JoinDef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table: str = Field(description="The table joined (schema.table).")
    alias: str = Field(description="Its short name in the columns, the filter and the join conditions.")
    type: Literal["inner", "left"] = Field(default="inner", description="inner: rows found on both sides; left: every row of the first.")
    on: list[str] = Field(min_length=1, description="The conditions, each 'a.COLUMN = b.COLUMN'.")


class EachDef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pool: str = Field(default="", description="The database the rows are read from.")
    query: str = Field(default="", description=(
        "The SELECT whose rows each make one call: a column named as a parameter of the endpoint (whatever its case) gives "
        "it its value, and every column is added to the rows that call returns (unless they carry one of that name)."))

    @model_validator(mode="after")
    def _says_what(self) -> EachDef:
        if not self.pool.strip():
            raise ValueError("'for each row of' names the database its rows are read from")
        if not _SELECT.match(self.query or ""):
            raise ValueError("'for each row of' gives a SELECT")
        return self


class SourceDef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pool: str = Field(default="", description="table / query: the database read.")
    kind: Literal["table", "query", "api"] = Field(default="table", description="A table (with its joins), a query of one's own, or an API endpoint that gives rows.")
    table: str | None = Field(default=None, description=(
        "table: the table read (schema.table); its short name is t. Through a database link: #DBLINK.<KEY># after its "
        "name (the pool's dblinks)."))
    joins: list[JoinDef] = Field(default_factory=list, description="table: the tables joined to it.")
    columns: list[str] = Field(default_factory=list, description="table: the columns read ('t.COL', 'a.COL AS NAME'); none: every one.")
    filter: str | None = Field(default=None, description=(
        "table: the rows read (a WHERE condition); {{TODAY}} / {{TODAY-n}} / {{SINCE}} in it are bound parameters "
        "(the day; the last successful run, a delta's watermark)."))
    query: str | None = Field(default=None, description="query: the SELECT that gives the rows ({{TODAY}} / {{SINCE}} bound as in a condition).")
    connector: str | None = Field(default=None, description="api: the API connector called.")
    endpoint: str | None = Field(default=None, description="api: its endpoint read — one that gives rows (rows_field).")
    params: dict[str, Any] = Field(default_factory=dict, description=(
        "api: the endpoint's parameters, name → value; {{TODAY}} / {{TODAY-n}} / {{TODAY+n}} in a value is the day "
        "(YYYY-MM-DD), {{SINCE}} the day of a delta's watermark."))
    each: EachDef | None = Field(default=None, description="api: one call for each row of a SELECT, its columns binding the parameters of their names.")

    @model_validator(mode="after")
    def _says_what(self) -> SourceDef:
        if self.kind == "api":
            if not (self.connector or "").strip():
                raise ValueError("an API source names its connector")
            if not (self.endpoint or "").strip():
                raise ValueError("an API source names the endpoint it reads (one that gives rows)")
            return self
        if not self.pool.strip():
            raise ValueError("the source names its database (pool)")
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
        "append: add; replace: empty first; merge: the rows with the same keys rewritten — the columns the interface writes "
        "replaced, the others kept (a value set by hand on a synced row stays); recreate: drop the table and create "
        "it anew at each run (its columns from the mapping, else the rows read) — for a table the interface owns, never "
        "one of Liberty's own nor one an application's models declare."))
    keys: list[str] = Field(default_factory=list, description="merge: the target columns that identify a row.")
    create: bool = Field(default=False, description="Create the table from the mapping when it is missing.")
    missing: Literal["keep", "delete", "flag"] = Field(default="keep", description=(
        "merge: the target's rows whose keys the source no longer gives — keep: left as they are (a source purged, the "
        "target keeps them); delete: deleted; flag: their 'missing_column' set to the moment they went (a row that comes "
        "back is merged with it empty). Checked on a run that read every row (a full load, or a delta's full run), in the "
        "same transaction; never when the source gave no row."))
    missing_column: str | None = Field(default=None, description=(
        "flag: the target's date-time column set when a row is no longer in the source (deleted_at when left out); "
        "added to the table when it lacks it and 'create' is set."))
    missing_kind: Literal["datetime", "jdedate"] = Field(default="datetime", description=(
        "flag: what the flag column holds — datetime: the moment the row went; jdedate: that day as JD Edwards' Julian "
        "date (CYYDDD as a number), for a table that follows JD Edwards' rules (no date-time column)."))
    missing_where: str | None = Field(default=None, description=(
        "delete / flag: the target's rows the check covers, as a condition on its columns (e.g. origin = 'jde') — the rows "
        "this interface brings in, when the table also holds others (rows typed by hand, another source's, another "
        "environment's: env = '#ENVIRONMENT.<connector>#', the environment the job runs on). Left out: every row of the table."))

    @model_validator(mode="before")
    @classmethod
    def _older_delete_missing(cls, data: Any) -> Any:
        # ``delete_missing = true`` (the first form of this setting) = ``missing = "delete"``
        if isinstance(data, dict) and "delete_missing" in data:
            data = dict(data)
            if data.pop("delete_missing"):
                data.setdefault("missing", "delete")
        return data

    @model_validator(mode="after")
    def _merge_has_keys(self) -> TargetDef:
        if self.mode == "merge" and not self.keys:
            raise ValueError("a merge names the keys that identify a row")
        if self.missing != "keep" and self.mode != "merge":
            raise ValueError("what becomes of the rows no longer in the source needs the merge on keys (it compares the keys read)")
        if self.missing_column is not None and not re.match(r"^[A-Za-z_][A-Za-z0-9_$#]*$", self.missing_column):
            raise ValueError("missing_column: a column's name (letters, digits and _)")
        if self.missing_where is not None:
            cond = self.missing_where.strip()
            if not cond or ";" in cond or "--" in cond or "/*" in cond or re.search(r"(?<!:):\w", cond):
                raise ValueError("missing_where: one condition on the target's columns, with values written in it "
                                 "(no ';', no comment, no bind parameter)")
            if re.search(r"\b(select|insert|update|delete|drop|alter|create|exec|execute|merge|truncate|grant)\b", cond, re.IGNORECASE):
                raise ValueError("missing_where: a condition on the target's columns, never a statement")
        return self

    @property
    def flag_column(self) -> str:
        return self.missing_column or "deleted_at"


class DeltaDef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    column: str | None = Field(default=None, description=(
        "The source column that says when a row last changed (a table: COL or t.COL; a query: as it names it). None: "
        "the condition's or the query's own {{SINCE}}."))
    kind: Literal["date", "timestamp", "jdedate"] = Field(default="date", description=(
        "date: a DATE column; timestamp: a date and time; jdedate: JD Edwards' Julian date (CYYDDD as a number)."))
    time_column: str | None = Field(default=None, description=(
        "date / jdedate: the column of the time of the change, HHMMSS as a number (JD Edwards' UPMT) — the rows of the "
        "watermark's day changed before its time are not read again."))
    overlap_minutes: int = Field(default=0, ge=0, le=100_000, description=(
        "Read this many minutes before the last run's start — a clock or a time zone that differs from the server's."))

    @model_validator(mode="after")
    def _names(self) -> DeltaDef:
        self.column = (self.column or "").strip() or None
        self.time_column = (self.time_column or "").strip() or None
        for c in (self.column, self.time_column):
            if c is not None and not _COLUMN.match(c):
                raise ValueError(f"delta: {c!r} is a column's name (COL, or t.COL in a table source)")
        if self.time_column and self.kind == "timestamp":
            raise ValueError("delta: a timestamp carries its time — no time column")
        if self.time_column and not self.column:
            raise ValueError("delta: a time column goes with the date column it completes")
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
    load: Literal["full", "delta"] = Field(default="full", description=(
        "full: every row read at each run; delta: only the rows changed since the last successful run of this "
        "interface (its watermark) — merged on keys or added, never replaced."))
    delta: DeltaDef | None = Field(default=None, description="delta: the column that says when a row changed, its kind, its time, the overlap.")
    override: bool = Field(default=False, description=(
        "The installation's own version: an upgrade of the application that ships this interface leaves it as it is."))

    @model_validator(mode="after")
    def _rules_known(self) -> Interface:
        for m in self.mapping:
            if m.rule not in RULES:
                raise ValueError(f"column {m.target}: unknown rule {m.rule!r} (one of {', '.join(sorted(RULES))})")
        return self

    @model_validator(mode="after")
    def _load_fits(self) -> Interface:
        if self.load == "delta":
            if self.target.mode in ("replace", "recreate"):
                raise ValueError(f"a delta reads only the rows changed: it merges them on keys or adds them — never '{self.target.mode}', "
                                 "which would leave only those")
            column = self.delta.column if self.delta else None
            if self.source.kind == "api":
                if column:
                    raise ValueError("an API source reads in delta through {{SINCE}} in its parameters — no delta column")
                if not uses_since(self.source):
                    raise ValueError("an API source reads in delta through {{SINCE}} in one of its parameters (or in 'for each row of')")
            elif not column and not uses_since(self.source):
                raise ValueError("a delta names the column that says when a row changed (delta.column) — or uses {{SINCE}} in its condition or query")
            elif self.source.kind == "query" and any("." in (c or "") for c in (column, self.delta.time_column if self.delta else None)):
                raise ValueError("a query's delta columns are named as the query gives them (no t.)")
        return self


def uses_since(src: SourceDef) -> bool:
    """Whether the source says ``{{SINCE}}`` — its condition, its query, an API parameter, 'for each row of'."""
    if src.kind == "api":
        said = [*(v for v in src.params.values() if isinstance(v, str)), src.each.query if src.each else None]
    else:
        said = [src.filter if src.kind == "table" else src.query]
    return any(_SINCE.search(s or "") for s in said)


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
def _on(v: Any) -> bool:
    """A yes / no setting as the studio types it (``yes``, ``true``, ``1``) or as TOML writes it."""
    return v is True or str(v or "").strip().lower() in ("1", "true", "yes", "y", "on", "oui")


RULES: dict[str, Callable[[Any, dict[str, Any], dict[str, Any]], Any]] = {
    "none": lambda v, row, a: v,
    "trim": lambda v, row, a: _text(v).strip() if v is not None else None,
    "upper": lambda v, row, a: _text(v).upper() if v is not None else None,
    "lower": lambda v, row, a: _text(v).lower() if v is not None else None,
    "constant": lambda v, row, a: a.get("value"),
    "default": lambda v, row, a: a.get("value") if _blank(v) else v,
    # ``skip_blank``: a blank part left out with its separator (an account without its subsidiary: D30.5010, not D30.5010.)
    "concat": lambda v, row, a: str(a.get("separator") or "").join(
        x for x in (_text(row.get(str(c).lower())).strip() for c in (a.get("columns") or [])) if x or not _on(a.get("skip_blank"))),
    "substring": lambda v, row, a: _substring(v, a),
    "replace": lambda v, row, a: _text(v).replace(str(a.get("from") or ""), str(a.get("to") or "")) if v is not None else None,
    "map": lambda v, row, a: (a.get("values") or {}).get(_text(v).strip(), a.get("else", v)),
    "jde_date": lambda v, row, a: _jde_date(v),
    "divide": lambda v, row, a: _divide(v, a),
    "number": lambda v, row, a: _number(v, a),
    "date": lambda v, row, a: _date(v, a),
}


# ── the run ──────────────────────────────────────────────────────────────────────────────────────────

def _checked(name: str, what: str, *, link: bool = False) -> str:
    """*name* as a table is written (``schema.table``); a source's (*link*) may end with a database link — ``@LINK``,
    or the pool's ``#DBLINK.<KEY>#`` —, a target's never (a link is read, not written)."""
    n = (name or "").strip()
    if not link and ("@" in n or "#DBLINK" in n.upper()):
        raise InterfaceError(f"{what} {name!r}: a table through a database link is read, never written")
    if not _IDENT.match(_LINK.sub("", n) if link else n):
        raise InterfaceError(f"{what} {name!r}: a table is written schema.table (letters, digits, _)"
                             + (", a database link after it (#DBLINK.<KEY>#)" if link else ""))
    return n


def _jde_julian(day: date) -> int:
    """*day* as JD Edwards writes it: CYYDDD (century 0 = 19xx, 1 = 20xx; year; day of the year)."""
    return (day.year - 1900) * 1000 + day.timetuple().tm_yday


def delta_condition(delta: DeltaDef, alias: str = "") -> str:
    """The WHERE a delta adds — bind parameters only (``:liberty_since…``, :func:`delta_binds`), no date function of a
    dialect: a JD Edwards date is a number compared, a date or a timestamp a bound value. With a time column, the
    rows of the watermark's day changed before its time are left out."""
    def col(name: str) -> str:
        return name if "." in name or not alias else f"{alias}.{name}"

    c = col(delta.column or "")
    if delta.kind == "timestamp":
        return f"{c} >= :liberty_since"
    day = ":liberty_since_day" if delta.kind == "jdedate" else ":liberty_since_date"
    if delta.time_column:
        return f"({c} > {day} OR ({c} = {day} AND {col(delta.time_column)} >= :liberty_since_time))"
    return f"{c} >= {day}"


def delta_binds(delta: DeltaDef, since: datetime) -> dict[str, Any]:
    """The values :func:`delta_condition` binds for the watermark *since*."""
    if delta.kind == "timestamp":
        return {"liberty_since": since}
    out: dict[str, Any] = {"liberty_since_day": _jde_julian(since.date())} if delta.kind == "jdedate" else {"liberty_since_date": since.date()}
    if delta.time_column:
        out["liberty_since_time"] = since.hour * 10000 + since.minute * 100 + since.second
    return out


def source_sql(src: SourceDef, delta: DeltaDef | None = None) -> str:
    """The SELECT that reads the source: the query given, or the table with its joins, columns and filter — and, with
    *delta* (a column named), only the rows changed (:func:`delta_condition`; a query wrapped to say it)."""
    cond = delta_condition(delta, "" if src.kind == "query" else "t") if delta is not None and delta.column else None
    if src.kind == "query":
        sql = (src.query or "").strip().rstrip(";")
        return f"SELECT * FROM ({sql}) lib_delta WHERE {cond}" if cond else sql
    sql = f"SELECT {', '.join(src.columns) if src.columns else '*'} FROM {_checked(src.table or '', 'table', link=True)} t"
    for j in src.joins:
        alias = (j.alias or "").strip()
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", alias):
            raise InterfaceError(f"join {j.table}: its short name must be letters, digits and _")
        sql += f" {'LEFT JOIN' if j.type == 'left' else 'JOIN'} {_checked(j.table, 'table', link=True)} {alias} ON {' AND '.join(f'({c})' for c in j.on)}"
    if (src.filter or "").strip():
        sql += f" WHERE ({src.filter.strip()}) AND {cond}" if cond else f" WHERE {src.filter.strip()}"
    elif cond:
        sql += f" WHERE {cond}"
    return sql


def bound(sql: str, since: datetime | None = None, today: date | None = None) -> tuple[str, dict[str, Any]]:
    """*sql* with its ``{{TODAY}}`` / ``{{TODAY-n}}`` / ``{{TODAY+n}}`` / ``{{SINCE}}`` (between quotes or not) made bind
    parameters — ``:liberty_today``, ``:liberty_today_m7``, ``:liberty_since``… — and their values: the day (a date),
    the watermark (a date and time; :data:`EPOCH` when there is none: everything)."""
    binds: dict[str, Any] = {}
    if "{{" not in sql:
        return sql, binds
    day, moment = today or date.today(), since or EPOCH

    def one(m: re.Match[str]) -> str:
        word = m.group(2).upper()
        shift = int(m.group(4)) * (-1 if m.group(3) == "-" else 1) if m.group(3) else 0
        name = f"liberty_{word.lower()}" + (f"_{'m' if shift < 0 else 'p'}{abs(shift)}" if shift else "")
        binds[name] = (day if word == "TODAY" else moment) + timedelta(days=shift)
        return f":{name}"
    return _SQL_TOKEN.sub(one, sql), binds


def source_statement(iface: Interface, since: datetime | None = None, today: date | None = None) -> tuple[str, dict[str, Any]]:
    """``(sql, binds)`` that read a table / query source: its SELECT (:func:`source_sql`), the changed rows only when
    *since* is a delta's watermark, its tokens bound (:func:`bound`)."""
    delta = iface.delta if iface.load == "delta" and since is not None else None
    sql, binds = bound(source_sql(iface.source, delta), since, today)
    if delta is not None and delta.column:
        binds.update(delta_binds(delta, since))  # type: ignore[arg-type] — since is set with delta
    return sql, binds


def _driver_binds(binds: dict[str, Any], dialect: str) -> dict[str, Any]:
    """Bind values as the driver takes them: sqlite3 takes no date object through a textual statement (written as the
    ISO text a SQLite column holds — a moment with a space, as SQLAlchemy writes it)."""
    if dialect != "sqlite":
        return binds
    return {k: (v.isoformat(sep=" ") if isinstance(v, datetime) else v.isoformat() if isinstance(v, date) else v) for k, v in binds.items()}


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


def environment_of(registry: Any, connector: str) -> tuple[str, bool]:
    """``(environment, own)`` that ``#ENVIRONMENT.<connector>#`` stands for: the pool the run is on (``current_pool``:
    the step's, the job's, the one picked) when *connector* runs on it, else the connector's own pool (*own*)."""
    from liberty.connectors.api import current_pool

    try:
        conn = registry.get(connector)
    except Exception as exc:  # noqa: BLE001 — UnknownConnectorError: said as the interface's problem
        raise InterfaceError(f"#ENVIRONMENT.{connector}#: no connector {connector!r}") from exc
    own = str(getattr(getattr(conn, "config", None), "pool", None) or "")
    known = {*(getattr(conn, "allowed_pools", None) or ()), *(getattr(conn, "governed_pools", None) or ())}
    pool = current_pool.get()
    env = pool if pool and pool in known else own
    if not env or not _POOL_NAME.match(env):
        raise InterfaceError(f"#ENVIRONMENT.{connector}#: the connector {connector!r} names no pool of its own")
    return env, env == own


def environments(registry: Any, iface: Interface) -> dict[str, tuple[str, bool]]:
    """The connectors *iface* names in ``#ENVIRONMENT.<connector>#`` → :func:`environment_of` each."""
    return {c: environment_of(registry, c) for c in sorted({m.group(1) for m in _ENV_TOKEN.finditer(iface.model_dump_json())})}


def mark_key(name: str, envs: dict[str, tuple[str, bool]]) -> str:
    """The name a delta's watermark is kept under: *name*, ``name@<environment>`` when the run is on another environment
    than the connectors' own — each environment reads from its own last run."""
    others = sorted({env for env, own in envs.values() if not own})
    return f"{name}@{'+'.join(others)}" if name and others else name


def _with_environments(iface: Interface, envs: dict[str, tuple[str, bool]]) -> Interface:
    if not envs:
        return iface

    def sub(v: Any) -> Any:
        if isinstance(v, str):
            return _ENV_TOKEN.sub(lambda m: envs[m.group(1)][0], v) if "#" in v else v
        if isinstance(v, dict):
            return {k: sub(x) for k, x in v.items()}
        if isinstance(v, list):
            return [sub(x) for x in v]
        return v
    return Interface.model_validate(sub(iface.model_dump(exclude_unset=True)))


def placed(registry: Any, iface: Interface, name: str = "") -> Interface:
    """*iface* with its ``#ENVIRONMENT.<connector>#`` replaced by the environment of the run (:func:`environment_of`),
    its ``#SCHEMA.<KEY>#`` by the schemas of its pools — the source's in the tables, the query and the filter, the
    target's in its table — and the source's ``#DBLINK.<KEY>#`` by its pool's database links (as a connector's query: a
    key the pool leaves out or blank is dropped — the table read locally). A schema key the pool does not map is said."""
    from liberty.connectors.sqltext import _apply_dblink_placeholders, _apply_schema_placeholders

    iface = _with_environments(iface, environments(registry, iface))
    pools = registry.pools

    def on(pool: str, value: str | None, *, links: bool = True) -> str | None:
        if not value or "#" not in value or pool not in pools.names():
            return value
        try:
            out = _apply_schema_placeholders(value, pools.schemas(pool), connector="interface", query=name or "?", pool=pool)
            if links and "#DBLINK" in out.upper():
                out = _apply_dblink_placeholders(out, pools.dblinks(pool), connector="interface", query=name or "?", pool=pool)
            return out
        except Exception as exc:  # noqa: BLE001 — ConnectorError: said as the interface's own problem
            raise InterfaceError(str(exc)) from exc

    s, t = iface.source, iface.target
    each = s.each.model_copy(update={"query": on(s.each.pool, s.each.query) or ""}) if s.each is not None else None
    source = s.model_copy(update={"table": on(s.pool, s.table), "query": on(s.pool, s.query), "filter": on(s.pool, s.filter),
                                  "joins": [j.model_copy(update={"table": on(s.pool, j.table)}) for j in s.joins], "each": each})
    return iface.model_copy(update={"source": source, "target": t.model_copy(update={"table": on(t.pool, t.table, links=False)})})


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
    """The source's engine (none for an API source: its connector and endpoint checked instead) and the target's."""
    pools = registry.pools
    api = iface.source.kind == "api"
    if api:
        api_source(registry, iface.source)
    for p in ([] if api else [iface.source.pool]) + [iface.target.pool]:
        if p not in pools.names():
            raise InterfaceError(f"no pool {p!r}")
    return (None if api else pools.engine(iface.source.pool)), pools.engine(iface.target.pool)


# ── an API source ────────────────────────────────────────────────────────────────────────────────────

def dated(value: Any, today: date | None = None, since: datetime | None = None) -> Any:
    """*value* with its ``{{TODAY}}`` / ``{{TODAY-n}}`` / ``{{TODAY+n}}`` written as that day (YYYY-MM-DD, the server's
    day) — what a parameter fixed in the configuration says of a day that moves (the invoices of the last 7 days) —
    and its ``{{SINCE}}`` as the day of *since* (a delta's watermark; none: :data:`EPOCH`, everything)."""
    if not isinstance(value, str) or "{{" not in value:
        return value
    day = today or date.today()

    def one(m: re.Match[str]) -> str:
        shift = int(m.group(3)) * (-1 if m.group(2) == "-" else 1) if m.group(2) else 0
        base = day if m.group(1).upper() == "TODAY" else (since or EPOCH).date()
        return (base + timedelta(days=shift)).isoformat()
    return _DAY_TOKEN.sub(one, value)


def api_source(registry: Any, src: SourceDef) -> tuple[Any, Any]:
    """``(connector, endpoint)`` an ``api`` source reads — said when the connector is not an API connector loaded
    here, when it has no such endpoint, or when the endpoint does not say where its rows are."""
    from liberty.connectors.api_rows import api_connector, endpoint_of

    conn = api_connector(registry, src.connector or "")
    if conn is None:
        raise InterfaceError(f"no API connector {src.connector!r} here (an API source reads an endpoint of an API connector)")
    endpoint = endpoint_of(conn, src.endpoint)
    if endpoint is None:
        raise InterfaceError(f"the connector {src.connector} has no endpoint {src.endpoint!r}")
    if not endpoint.rows_field:
        raise InterfaceError(f"{src.connector}.{src.endpoint} gives no rows: the endpoint does not say where its list is (rows_field)")
    if src.each is not None and src.each.pool not in registry.pools.names():
        raise InterfaceError(f"no pool {src.each.pool!r} ('for each row of')")
    return conn, endpoint


def _param_named(endpoint: Any, name: str | None) -> str | None:
    """The endpoint's parameter *name* as it declares it (whatever the case), else ``None``."""
    return next((p.name for p in endpoint.params if name and p.name.lower() == name.lower()), None)


def _whole(value: Any) -> int | None:
    try:
        n = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _flat(row: dict[str, Any]) -> dict[str, Any]:
    """A record's value that is itself an object or a list (no ``row_map`` picked inside it) as its JSON text."""
    return {k: json.dumps(v, ensure_ascii=False, default=str) if isinstance(v, (dict, list)) else v for k, v in row.items()}


def _with_keys(row: dict[str, Any], keys: dict[str, Any]) -> dict[str, Any]:
    """*row* with the columns of the ``each`` row it was called for, where it has none of that name (whatever the case)."""
    if not keys:
        return row
    have = {str(k).lower() for k in row}
    return {**row, **{k: v for k, v in keys.items() if str(k).lower() not in have}}


def _add_names(columns: list[str], names: Any) -> None:
    have = {c.lower() for c in columns}
    for n in names:
        if str(n).lower() not in have:
            columns.append(str(n))
            have.add(str(n).lower())


async def _each_rows(registry: Any, each: EachDef, limit: int, stats: dict[str, Any],
                     since: datetime | None = None) -> tuple[list[str], list[dict[str, Any]]]:
    """The columns and the rows (up to *limit*) of ``each``'s SELECT (its tokens bound): one call each."""
    sql, binds = bound(each.query.strip().rstrip(";"), since)
    engine = registry.pools.engine(each.pool)
    async with engine.connect() as conn:
        result = await conn.execute(text(sql), _driver_binds(binds, engine.dialect.name))
        names = [str(k) for k in result.keys()]
        rows = [dict(r._mapping) for r in result.fetchmany(limit + 1)]
    if len(rows) > limit:
        stats["capped"] = True
        rows = rows[:limit]
    return names, rows


async def _one_call(registry: Any, conn: Any, endpoint: Any, params: dict[str, Any], max_rows: int) -> tuple[list[dict[str, Any]], Any]:
    """One call of the endpoint, its rows as a screen reads them (``row_map`` applied) and its last line (what the
    server holds, whether it says there is more)."""
    from liberty.connectors.api_rows import ApiRowsError, api_row_events
    from liberty.connectors.sql import StreamDone, StreamRows

    rows: list[dict[str, Any]] = []
    done: Any = None
    try:
        async for ev in api_row_events(conn, endpoint.name, params, dictionary=registry.dictionary, max_rows=max_rows):
            if isinstance(ev, StreamRows):
                rows.extend(ev.rows)
            elif isinstance(ev, StreamDone):
                done = ev
    except ApiRowsError as exc:
        raise InterfaceError(str(exc)) from exc
    return rows, done


async def _call_pages(registry: Any, conn: Any, endpoint: Any, params: dict[str, Any], *, room: int, pages: bool,
                      stats: dict[str, Any]) -> AsyncIterator[list[dict[str, Any]]]:
    """The rows of one call of the endpoint with *params*, up to *room* — every page when its server pages
    (``page_param``; the page's size the interface's value of ``limit_param``, else its default, else
    :data:`DEFAULT_PAGE`), until a page comes back short or empty, the server's total is reached, it says there is no
    more, or it answers the same page again (a server that does not page)."""
    from liberty.connectors.api_rows import PAGE_PARAM

    paged = pages and _param_named(endpoint, endpoint.page_param) is not None
    limit_name = _param_named(endpoint, endpoint.limit_param)
    given = _whole(next((v for k, v in params.items() if limit_name and str(k).lower() == limit_name.lower()), None))
    if paged:
        default = next((p.default for p in endpoint.params if p.name == limit_name), None)
        size = (given or _whole(default) or DEFAULT_PAGE) if limit_name else None
        asked = min(size, ROW_CAP) if size else ROW_CAP          # the same size on every page: a page is an offset
    else:
        size, asked = None, min(given or room, room)
    got, page, previous = 0, 1, None
    while True:
        stats["calls"] += 1
        rows, done = await _one_call(registry, conn, endpoint, {**params, PAGE_PARAM: page} if paged else params, asked)
        if paged and previous is not None and rows == previous:
            break
        take = rows[:room - got]
        if len(take) < len(rows):
            stats["capped"] = True
        got += len(take)
        if take:
            yield take
        if not paged or not rows or len(take) < len(rows):
            break
        size = size or len(rows)                                  # no page size said: the first page's
        if len(rows) < size:
            break
        if done is not None and done.available is not None and page * size >= done.available:
            break
        if endpoint.more_field and done is not None and not done.truncated:
            break
        if got >= room:
            stats["capped"] = True
            break
        previous, page = rows, page + 1


async def _api_rows(registry: Any, src: SourceDef, *, room: int, pages: bool, calls: int | None, stats: dict[str, Any],
                    columns: list[str], since: datetime | None = None) -> AsyncIterator[list[dict[str, Any]]]:
    """The rows of an API source, call after call (one, or one for each row of ``each``), up to *room* rows and
    *calls* calls; *columns* says the columns met so far — the endpoint's (its ``row_map``'s, else its records'),
    then ``each``'s. *since*: a delta's watermark (``{{SINCE}}``)."""
    conn, endpoint = api_source(registry, src)
    fixed = {k: dated(v, since=since) for k, v in src.params.items()}
    own: list[str] = list(endpoint.row_map)
    each_names: list[str] = []
    keys_list: list[dict[str, Any]] = [{}]
    if src.each is not None:
        each_names, keys_list = await _each_rows(registry, src.each, calls if calls is not None else ROW_CAP, stats, since)

    def said() -> None:
        columns[:] = []
        _add_names(columns, own)
        _add_names(columns, each_names)
    said()
    named = {p.name.lower() for p in endpoint.params}
    got = 0
    for n, keys in enumerate(keys_list):
        if got >= room:                                            # rows left to ask for: the run stops at its cap
            stats["capped"] = True
            break
        if calls is not None and stats["calls"] >= calls:
            break
        try:
            async for page in _call_pages(registry, conn, endpoint, {**fixed, **keys}, room=room - got, pages=pages, stats=stats):
                rows = [_with_keys(_flat(r), keys) for r in page]
                _add_names(own, (k for r in rows for k in r if not any(str(k).lower() == e.lower() for e in keys)))
                said()
                got += len(rows)
                yield rows
        except InterfaceError as exc:
            if src.each is None:
                raise
            bound = ", ".join(f"{k}={v}" for k, v in keys.items() if str(k).lower() in named) or ", ".join(f"{k}={v}" for k, v in list(keys.items())[:3])
            raise InterfaceError(f"call {n + 1} ({bound}): {exc}") from exc


def describe_api(src: SourceDef, since: datetime | None = None) -> str:
    """What an API source reads, in a few lines — what the preview shows where a query shows its SELECT."""
    params = ", ".join(f"{k}={dated(v, since=since)}" for k, v in src.params.items())
    out = f"API {src.connector}.{src.endpoint}" + (f" ({params})" if params else "")
    if src.each is not None:
        out += f"\nfor each row of ({src.each.pool}): {src.each.query.strip()}"
    return out


async def _source_batches(registry: Any, iface: Interface, size: int, stats: dict[str, Any], columns: list[str], *,
                          preview: bool = False, since: datetime | None = None) -> AsyncIterator[list[dict[str, Any]]]:
    """The source's rows by batches of *size* (each a ``{column: value}`` as the source names them); *columns* the
    source's columns, said once the first batch is asked for. A preview of an API source: the first page of the first
    calls only (at most :data:`PREVIEW_CALLS`), *size* rows. *since*: a delta's watermark (none: every row)."""
    src = iface.source
    if src.kind == "api":
        buffer: list[dict[str, Any]] = []
        async for page in _api_rows(registry, src, room=size if preview else ROW_CAP, pages=not preview,
                                    calls=PREVIEW_CALLS if preview else None, stats=stats, columns=columns, since=since):
            buffer.extend(page)
            while len(buffer) >= size:
                yield buffer[:size]
                buffer = buffer[size:]
        if buffer:
            yield buffer
        return
    sql, binds = source_statement(iface, since)
    engine = registry.pools.engine(src.pool)
    async with engine.connect() as conn:
        result = await conn.stream(text(sql), _driver_binds(binds, engine.dialect.name),
                                   execution_options={"stream_results": True, "max_row_buffer": size})
        try:
            columns.extend(str(k) for k in result.keys())
            async for batch in result.partitions(size):
                yield [dict(r._mapping) for r in batch]
        finally:
            await result.close()


def _split(table: str) -> tuple[str | None, str]:
    schema, _, name = table.rpartition(".")
    return (schema or None), name


def _key_of(row: dict[str, Any], keys: list[str]) -> tuple[str, ...]:
    """A row's merge key, compared as text (a database may give back a number or a padded string for what was bound)."""
    return tuple("" if row.get(k) is None else str(row.get(k)).strip() for k in keys)


async def _kept_values(conn: Any, qualified: str, quote: Any, keys: list[str], kept: list[str], rows: list[dict[str, Any]]) -> dict[tuple[str, ...], dict[str, Any]]:
    """The *kept* columns of the target rows a merge is about to rewrite, by key — read in chunks small enough for any
    database's limit on parameters (SQL Server: 2100)."""
    out: dict[tuple[str, ...], dict[str, Any]] = {}
    step = max(1, 900 // max(1, len(keys)))
    cols = ", ".join(quote(c) for c in [*keys, *kept])
    for at in range(0, len(rows), step):
        chunk = rows[at:at + step]
        binds: dict[str, Any] = {}
        terms = []
        for i, r in enumerate(chunk):
            terms.append("(" + " AND ".join(f"{quote(k)} = :w{i}_{j}" for j, k in enumerate(keys)) + ")")
            binds.update({f"w{i}_{j}": r.get(k) for j, k in enumerate(keys)})
        for found in (await conn.execute(text(f"SELECT {cols} FROM {qualified} WHERE {' OR '.join(terms)}"), binds)).mappings():
            got = {str(k).lower(): v for k, v in found.items()}
            out[_key_of({k: got.get(k.lower()) for k in keys}, keys)] = {c: got.get(c.lower()) for c in kept}
    return out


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
    src = iface.source
    if src.kind == "api":
        # the endpoint's columns: its row_map's, else those of one row of one call (the first row of 'each');
        # then the columns of 'each', read without a row
        _conn, endpoint = api_source(registry, src)
        columns: list[str] = list(endpoint.row_map)
        if not columns:
            stats: dict[str, Any] = {"calls": 0, "capped": False}
            batches = _source_batches(registry, iface, 1, stats, columns, preview=True)
            async with contextlib.aclosing(batches):
                await anext(batches, None)
        if src.each is not None:
            sql, binds = bound(src.each.query.strip().rstrip(";"))
            engine = pools.engine(src.each.pool)
            async with engine.connect() as conn:
                result = await conn.execute(text(f"SELECT * FROM ({sql}) lib_cols WHERE 1 = 0"), _driver_binds(binds, engine.dialect.name))
                _add_names(columns, result.keys())
        return columns
    if src.pool not in pools.names():
        raise InterfaceError(f"no pool {src.pool!r}")
    sql, binds = source_statement(iface)
    engine = pools.engine(src.pool)
    async with engine.connect() as conn:
        result = await conn.execute(text(f"SELECT * FROM ({sql}) lib_cols WHERE 1 = 0"), _driver_binds(binds, engine.dialect.name))
        return list(result.keys())


async def _since(registry: Any, iface: Interface, name: str, *, full: bool, marks: Any = None) -> tuple[Any, datetime | None]:
    """``(store, since)`` of a run: for a delta interface its watermark store and what it reads from — the last
    successful run's start less the overlap; ``None`` on its first run or when *full* is asked (everything read). A
    full load: ``(None, None)``."""
    if iface.load != "delta":
        return None, None
    if not name:
        raise InterfaceError("a delta interface is run by its name (its watermark is kept under it): save it, then run it")
    from liberty.etl.marks import MarkStore

    store = marks or MarkStore.of(registry)
    if full:
        return store, None
    try:
        last = await store.get(name)
    except LookupError as exc:
        raise InterfaceError(str(exc)) from exc
    if last is None or last.get("mark") is None:
        return store, None
    return store, last["mark"] - timedelta(minutes=iface.delta.overlap_minutes if iface.delta else 0)


def _moment(v: Any) -> Any:
    return v.isoformat(sep=" ") if isinstance(v, datetime) else v.isoformat() if isinstance(v, date) else v


async def preview(registry: Any, iface: Interface, rows: int = PREVIEW_ROWS, *, name: str = "", marks: Any = None) -> dict[str, Any]:
    """The first *rows* source rows, transformed — nothing written: ``{sql, binds, source_columns, columns, rows}`` (an
    API source: the first page of its first calls, ``calls`` said, its ``sql`` what it reads). A delta interface named
    *name* is previewed as its next run reads (``since``: its watermark, none when it would read everything)."""
    key = mark_key(name, environments(registry, iface))
    iface = placed(registry, iface, name)
    refuse_owned(registry, iface)
    _src_engine, tgt_engine = _engines(registry, iface)
    since: datetime | None = None
    if iface.load == "delta" and name:
        try:
            _store, since = await _since(registry, iface, key, full=False, marks=marks)
        except InterfaceError:                                # no store to read: previewed as a first run
            since = None
    api = iface.source.kind == "api"
    sql, binds = (describe_api(iface.source, since), {}) if api else source_statement(iface, since)
    target = [c.name for c in await _target_columns(tgt_engine, iface.target.table)] or None
    stats: dict[str, Any] = {"calls": 0, "capped": False}
    source_columns: list[str] = []
    batches = _source_batches(registry, iface, rows, stats, source_columns, preview=True, since=since)
    async with contextlib.aclosing(batches):
        raw = await anext(batches, None) or []
    out = [transform(iface, {str(k).lower(): v for k, v in r.items()}, target) for r in raw]
    columns = [m.target for m in iface.mapping] if iface.mapping else [c for c in (target or source_columns) if c.lower() in {s.lower() for s in source_columns}]
    return {"sql": sql, "binds": {k: _moment(v) for k, v in binds.items()}, "source_columns": source_columns, "columns": columns,
            "target_exists": target is not None, "load": "delta" if since is not None else "full", "since": _moment(since),
            **({"calls": stats["calls"]} if api else {}),
            "rows": [{k: (v.isoformat() if isinstance(v, (date, datetime)) else (str(v) if isinstance(v, Decimal) else v)) for k, v in r.items()} for r in out]}


async def _key_table(engine: Any, columns: list[Any], keys: list[str], table: str) -> str:
    """A work table for the keys a run reads (``missing``: delete or flag), made — and committed — before the run's
    transaction, in the account's own schema: its columns the target's keys, of their types. Its name is the run's own
    (``lib_keys_<8 hex>``): two runs never share one. Dropped by :func:`_drop_key_table` whatever happens."""
    from sqlalchemy import Column, MetaData, Table

    by = {c.name.lower(): c for c in columns}
    if any(k.lower() not in by for k in keys):
        raise InterfaceError(f"a key of the merge is not a column of {table}")
    name = f"lib_keys_{secrets.token_hex(4)}"
    work = Table(name, MetaData(), *[Column(by[k.lower()].name, by[k.lower()].type) for k in keys])
    async with engine.begin() as conn:
        await conn.run_sync(work.create)
    return name


def _jde_julian(moment: datetime | date) -> int:
    """*moment*'s day as JD Edwards' Julian date: CYYDDD (2026-12-08 → 126342)."""
    return (moment.year - 1900) * 1000 + moment.timetuple().tm_yday


async def _flag_column(engine: Any, iface: Interface, columns: list[Any]) -> list[Any]:
    """The target's columns, its flag column (``missing = "flag"``) among them: added — a date-time, empty — when the
    table lacks it and the interface may create (``create``), else said."""
    from liberty.connectors import ddl
    from liberty.connectors.config import TableDef

    target = iface.target
    if any(c.name.lower() == target.flag_column.lower() for c in columns):
        return columns
    if not target.create:
        raise InterfaceError(f"{target.table} has no column {target.flag_column} to flag the rows no longer in the source: "
                             "add it (a date-time), or let the interface create what it needs ('create')")
    schema, name = _split(target.table)
    await ddl.apply(engine, TableDef.model_validate({"name": name, "structure": {
        "table": name, **({"schema": schema} if schema else {}),
        "columns": [{"name": target.flag_column, "type": "integer" if target.missing_kind == "jdedate" else "datetime"}]}}))
    _log.info("interface: column %s added to %s (the rows no longer in the source are flagged there)", target.flag_column, target.table)
    return await _target_columns(engine, target.table)


async def _drop_key_table(engine: Any, name: str) -> None:
    try:
        async with engine.begin() as conn:
            await conn.execute(text(f"DROP TABLE {name}"))
    except Exception as exc:  # noqa: BLE001 — a work table left behind is said, never the run's failure
        _log.warning("interface: the work table %s could not be dropped (%s) — drop it by hand", name, exc)


async def run(registry: Any, iface: Interface, *, name: str = "", full: bool = False, marks: Any = None) -> dict[str, Any]:
    """Run *iface*: ``{read, written, mode, target, seconds, load, since}`` — ``load`` what was read (``full``: every
    row; ``delta``: the rows changed since ``since``, the watermark used), ``deleted`` the target's rows removed
    (``missing = "delete"``) or ``flagged`` (``"flag"``), an API source the ``calls`` made, and ``capped`` with a ``note`` when it stopped at
    :data:`ROW_CAP` rows. One transaction on the target. A delta interface (named *name*) reads from its watermark —
    every row on its first run or when *full* is asked — and, once the target is committed, sets it to this run's
    start (not when an API source stopped at its cap: what it did not read is read next time)."""
    from liberty.jobs.steps.file_load import CellError, _adapt, coerce_cell

    started = time.perf_counter()
    began = datetime.now().replace(microsecond=0)
    envs = environments(registry, iface)
    key = mark_key(name, envs)                       # a delta on another environment: its own watermark
    iface = placed(registry, iface, name)
    _src_engine, tgt_engine = _engines(registry, iface)
    store, since = await _since(registry, iface, key, full=full, marks=marks)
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
    # the rows no longer in the source (deleted or flagged): the keys read go to a work table — on a run that reads every
    # row only (a delta's run does not read the rows that did not change); a table this run creates has nothing to check
    checks = target.missing != "keep" and target.mode == "merge" and since is None
    if checks and target.missing == "flag" and columns:
        columns = await _flag_column(tgt_engine, iface, columns)
    work = await _key_table(tgt_engine, columns, target.keys, target.table) if checks and columns else None
    read = written = 0
    deleted: int | None = None
    flagged: int | None = None
    notes: list[str] = []
    stats: dict[str, Any] = {"calls": 0, "capped": False}
    source_columns: list[str] = []
    try:
        batches = _source_batches(registry, iface, iface.batch_size, stats, source_columns, since=since)
        async with contextlib.aclosing(batches):
            first_batch = await anext(batches, None)
            if not columns:
                if not (target.create or target.mode == "recreate"):
                    raise InterfaceError(f"no table {target.table} in the target database (set 'create' to have it made)")
                sample = [transform(iface, {str(k).lower(): v for k, v in r.items()}) for r in (first_batch or [])]
                await _create_target(tgt_engine, iface, sample, [m.target for m in iface.mapping] if iface.mapping else list(source_columns))
                columns = await _target_columns(tgt_engine, target.table)
                if target.missing == "flag":                   # made with its flag column, for the runs to come
                    columns = await _flag_column(tgt_engine, iface, columns)
            types = {c.name.lower(): c for c in columns}
            names = [c.name for c in columns]
            dialect = tgt_engine.dialect.name

            def shaped(r: Any) -> dict[str, Any]:
                nonlocal read
                read += 1
                out = transform(iface, {str(k).lower(): v for k, v in r.items()}, names)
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
                quote = tgt.dialect.identifier_preparer.quote      # the database's own rule (Oracle: lower case unquoted)
                keys = [types[k.lower()].name for k in target.keys if k.lower() in types]
                kb = {k: f"k{i}" for i, k in enumerate(keys)}

                async def write(rows: list[dict[str, Any]]) -> None:
                    nonlocal written
                    if not rows:
                        return
                    # the columns of the batch's rows (an API's records need not all carry every key: one missing is null)
                    insert_cols = list(dict.fromkeys(c for r in rows for c in r))
                    # the rows written with more columns (a merge's rows already there: the columns it keeps)
                    extended: list[dict[str, Any]] = []
                    extra: list[str] = []
                    if target.mode == "merge":
                        if len(keys) != len(target.keys):
                            raise InterfaceError(f"a key of the merge is not a column of {target.table}")
                        # the columns this interface does not write keep their values (read before the rows are
                        # rewritten) — never the 'gone' flag: a row back in the source is no longer gone
                        kept = [c for c in names if c not in insert_cols and c not in keys
                                and not (target.missing == "flag" and c.lower() == target.flag_column.lower())]
                        if kept:
                            had = await _kept_values(tgt, qualified, quote, keys, kept, rows)
                            extended = [{**r, **had[_key_of(r, keys)]} for r in rows if _key_of(r, keys) in had]
                            extra = kept
                        where = " AND ".join(f"{quote(k)} = :{kb[k]}" for k in keys)
                        await tgt.execute(text(f"DELETE FROM {qualified} WHERE {where}"), [{kb[k]: r.get(k) for k in keys} for r in rows])
                    there = {_key_of(e, keys) for e in extended}
                    fresh = [r for r in rows if _key_of(r, keys) not in there] if there else rows
                    # a new row: the table's own defaults for what the interface does not write (no NULL forced)
                    for group, names_of in ((fresh, insert_cols), (extended, list(dict.fromkeys([*insert_cols, *extra])))):
                        if not group:
                            continue
                        bind = {c: f"p{i}" for i, c in enumerate(names_of)}      # neutral bind names: a column may hold $ or #
                        cols = ", ".join(quote(c) for c in names_of)
                        await tgt.execute(text(f"INSERT INTO {qualified} ({cols}) VALUES ({', '.join(f':{bind[c]}' for c in names_of)})"),
                                          [{bind[c]: r.get(c) for c in names_of} for r in group])
                    if work is not None:                       # the keys read, for the rows deleted at the source
                        await tgt.execute(text(f"INSERT INTO {work} ({', '.join(quote(k) for k in keys)}) VALUES ({', '.join(f':{kb[k]}' for k in keys)})"),
                                          [{kb[k]: r.get(k) for k in keys} for r in rows])
                    written += len(rows)

                if first_batch:
                    await write([shaped(r) for r in first_batch])
                async for batch in batches:
                    await write([shaped(r) for r in batch])
                if work is not None:
                    what = "removed from" if target.missing == "delete" else "flagged in"
                    if not read:                               # a source that gave nothing never empties the target
                        notes.append(f"the source gave no row: nothing was {what} the target")
                    elif stats["capped"]:
                        notes.append(f"the source was not read to its end: nothing was {what} the target")
                    else:
                        same = " AND ".join(f"w.{quote(k)} = {qualified}.{quote(k)}" for k in keys)
                        absent = f"NOT EXISTS (SELECT 1 FROM {work} w WHERE {same})"
                        if target.missing_where:                # only the rows this interface brings in
                            absent = f"({target.missing_where.strip()}) AND {absent}"
                        if target.missing == "delete":
                            gone = await tgt.execute(text(f"DELETE FROM {qualified} WHERE {absent}"))
                            deleted = max(gone.rowcount or 0, 0)
                        else:                                  # flagged once: the moment it went is kept
                            flag = quote(types[target.flag_column.lower()].name)
                            gone = await tgt.execute(text(f"UPDATE {qualified} SET {flag} = :liberty_gone WHERE {flag} IS NULL AND {absent}"),
                                                     {"liberty_gone": _jde_julian(began) if target.missing_kind == "jdedate" else began})
                            flagged = max(gone.rowcount or 0, 0)
    finally:
        if work is not None:
            await _drop_key_table(tgt_engine, work)
    seconds = round(time.perf_counter() - started, 2)
    out: dict[str, Any] = {"read": read, "written": written, "mode": target.mode, "target": target.table, "seconds": seconds,
                           "load": "delta" if since is not None else "full", "since": _moment(since)}
    if envs:
        out["environment"] = ", ".join(sorted({env for env, _own in envs.values()}))
    if deleted is not None:
        out["deleted"] = deleted
    if flagged is not None:
        out["flagged"] = flagged
    if iface.source.kind == "api":
        out["calls"] = stats["calls"]
        if stats["capped"]:
            out["capped"], out["cap"] = True, ROW_CAP
            cap = f"{ROW_CAP:,}".replace(",", " ")
            notes.insert(0, f"stopped at {cap} rows read: the rest was not read — narrow the endpoint's parameters "
                            "or the rows of 'for each row of', or run it in parts")
    if store is not None:
        if stats["capped"]:
            notes.append("the watermark was kept: the next run reads from the same point")
        else:
            try:
                await store.put(key, began, load=out["load"], read=read, written=written)
                out["mark"] = _moment(began)
            except Exception as exc:  # noqa: BLE001 — the rows are written: the next run reads a little more, never less
                notes.append(f"the watermark could not be kept ({str(getattr(exc, 'orig', exc)).splitlines()[0][:200]}): the next run reads from the previous one")
    if notes:
        out["note"] = "; ".join(notes)
        _log.warning("interface %s: %s", name or "?", out["note"])
    _log.info("interface %s: %d row(s) read (%s%s), %d written to %s (%s)%s in %ss%s", name or "?", read, out["load"],
              f" since {out['since']}" if since is not None else "", written, target.table, target.mode,
              f", {deleted} removed" if deleted is not None else "", seconds,
              f", {stats['calls']} call(s)" if iface.source.kind == "api" else "")
    return out
