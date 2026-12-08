"""Pure SQL-text helpers of the SQL connector — string in, string out, no connection, no connector state:
the Oracle write target of a statement, a SET assignment removed, ORDER BY split / hoisted out of a wrap, the
aggregate (summary / Explorer) and filter wraps, the WHERE-bind scan, the ``#SCHEMA.<KEY>#`` / ``#DBLINK.<KEY>#``
placeholders. Moved verbatim from :mod:`liberty.connectors.sql`, which imports them back (every name stays
importable from there)."""

from __future__ import annotations

import re

from liberty.connectors.base import ConnectorError, StatementNotAllowedError

# Match the target table in a write statement. Handles unquoted / "quoted" identifiers and an
# optional schema prefix. The pattern is intentionally narrow — multi-statement queries or
# unusual DML shapes return None and the coalesce step is skipped (the operator can still use
# COALESCE / NVL in the SQL by hand).
_ORACLE_TARGET_RE = re.compile(
    r"\b(?:INSERT\s+INTO|UPDATE|MERGE\s+INTO|DELETE\s+FROM)\s+"
    r'(?:"?(?P<owner>[A-Za-z_][\w$]*(?:\.[A-Za-z_][\w$]*)?)"?\s*\.\s*)?'      # SCHEMA, or SQL Server's DATABASE.SCHEMA
    r'"?(?P<table>[A-Za-z_][\w$]*)"?',
    re.IGNORECASE,
)

def _oracle_target_table(sql: str) -> tuple[str | None, str] | None:
    m = _ORACLE_TARGET_RE.search(sql)
    if not m:
        return None
    owner = m.group("owner")
    table = m.group("table")
    return (owner.upper() if owner else None, table.upper())

def _remove_set_assignment(sql: str, col: str) -> tuple[str, bool]:
    """Remove a ``<col> = :<bind>`` assignment from an UPDATE's SET clause.

    Used to preserve an unchanged PASSWORD on UPDATE: dropping the assignment
    (and its adjacent comma) leaves the stored value untouched instead of
    overwriting it with NULL. Operates only on the SET clause (before the first
    ``WHERE``), matches case-insensitively, and removes the trailing comma for a
    mid-list assignment or the leading comma for the last one. Returns
    ``(new_sql, removed?)`` — ``removed`` is False when no assignment matched."""
    upper = sql.upper()
    widx = upper.find(" WHERE ")
    head, tail = (sql[:widx], sql[widx:]) if widx != -1 else (sql, "")
    c = re.escape(col)
    # mid-list: "<col> = :bind ,"  → drop assignment + trailing comma
    new, n = re.subn(rf"\b{c}\s*=\s*:\w+\s*,\s*", "", head, count=1, flags=re.IGNORECASE)
    if not n:
        # last in list: ", <col> = :bind"  → drop leading comma + assignment
        new, n = re.subn(rf",\s*\b{c}\s*=\s*:\w+\s*", " ", head, count=1, flags=re.IGNORECASE)
    return (new + tail, bool(n))

# ``COL = {{TOKEN}}`` — captures the assigned column (group 1, possibly schema/table-qualified or
# quoted) so the token coerces to that column's format. Then bare ``{{TOKEN}}`` (VALUES position,
# WHERE, …) resolves to the token's natural Python type.
_ASSIGN_TOKEN_RE = re.compile(
    r"""([A-Za-z_][\w."`\[\]]*?)\s*=\s*\{\{\s*([A-Za-z_]\w*)\s*\}\}""", re.IGNORECASE,
)

_TEXT_FORMATS = {"text", "textarea", "email", "url", "color", "password"}

_ORDER_ALIAS = re.compile(r"(?<![\w.\"])([A-Za-z_][\w]*)\.(?=[A-Za-z_\"])")

def _hoisted_order_by(order_clause: str) -> str:
    """The ORDER BY re-attached OUTSIDE a wrap (``SELECT * FROM (…) lib_flt WHERE …``) can only
    name the derived table's output columns: an author's ``ORDER BY s.company_name`` would fail
    with "missing FROM-clause entry for table s" once a filter or a scope wraps the query. Strip
    the ``alias.`` qualifiers (a qualified name is an output column of the inner SELECT unless the
    author aliased it — then the clause was wrong under a wrap anyway). Expressions such as
    ``SUM(f.quantity)`` stay the author's problem: order by the output alias instead."""
    return _ORDER_ALIAS.sub("", order_clause)

def _split_order_by(sql_text: str) -> tuple[str, str]:
    """Split *sql_text* at the **last top-level** ``ORDER BY`` (depth 0 in parens). Returns
    ``(body, order_clause)`` — the clause does *not* include the ``ORDER BY`` keyword.

    Used by :meth:`SQLConnector._apply_filter_wrap` so the dynamic wrap can re-attach the
    operator-supplied ordering after the wrap: the inner SELECT's ORDER BY would otherwise
    be lost (derived tables have unordered semantics in standard SQL).

    Best-effort and idempotent: when no top-level ORDER BY is found, returns
    ``(sql_text, "")`` so the caller can compose ``body + order_clause`` unconditionally.
    Skips ORDER BYs inside subqueries / function calls / window clauses by tracking paren depth.
    """
    s = sql_text.rstrip().rstrip(";").rstrip()
    depth = 0
    last_idx = -1
    sl_upper = s.upper()
    # Walk forward, recording the *last* top-level ORDER BY. We can't naively walk
    # backwards because that would misinterpret "ORDER BY" appearing inside a string
    # literal — but we don't need string-literal tracking for v1-migrated SQL (no
    # operator writes "ORDER BY" inside a string).
    i = 0
    n = len(s)
    while i < n - 7:
        c = s[i]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        elif depth == 0 and sl_upper[i:i + 8] == "ORDER BY" and (i == 0 or not s[i - 1].isalnum()) and (i + 8 == n or not s[i + 8].isalnum()):
            last_idx = i
        i += 1
    if last_idx < 0:
        return s, ""
    return s[:last_idx].rstrip(), s[last_idx + len("ORDER BY"):].strip()

# ── summary (aggregate) wrap ──────────────────────────────────────────────────────
# A screen can declare a "summary" view: parent rows are GROUP BY <dimensions> with a
# COUNT(*), expanding one lazily loads its detail rows. Both wrap the screen's read SQL as a
# derived table — same shape as the filter wrap above — so the count is computed in the DB
# over the whole result, not the row-capped grid. Dimension names come from operator config
# (the screen's summary block, relayed by the frontend) and are identifier-validated here.
_AGG_IDENT = re.compile(r"^[A-Za-z0-9_]+$")

def _validate_agg_column(name: str) -> str:
    """Reject anything that isn't a bare SQL identifier — the dimension is interpolated into
    the GROUP BY / WHERE, so it must not carry expressions, quotes, or whitespace."""
    if not _AGG_IDENT.match(name or ""):
        raise StatementNotAllowedError(f"summary: invalid group column {name!r}")
    return name

def _bucket_expr(col_ref: str, bucket: str, dialect: str) -> str:
    """Truncate a date/timestamp *col_ref* to *bucket* granularity, per dialect."""
    if dialect == "oracle":
        unit = {"day": None, "month": "MM", "year": "YYYY"}.get(bucket)
        return f"TRUNC({col_ref})" if unit is None else f"TRUNC({col_ref}, '{unit}')"
    # postgres / sqlite — DATE_TRUNC; cast to date so the dimension reads as a clean day/period.
    return f"DATE_TRUNC('{bucket}', {col_ref})::date"

def _dim_ref(name: str, bucket: str | None, owner: str, dialect: str) -> str:
    """Reference expression for a dimension (bucketed or raw), UNQUOTED so it folds
    case-insensitively against the derived table's columns (matches the filter wrap)."""
    ref = f"{owner}.{_validate_agg_column(name)}"
    return _bucket_expr(ref, bucket, dialect) if bucket else ref

def _apply_aggregate_wrap(
    sql_text: str, dims: list[tuple[str, str | None]], dialect: str, *, count_alias: str = "_count",
) -> str:
    """Wrap *sql_text* as ``SELECT <dims>, COUNT(*) AS "_count" FROM (<body>) lib_agg
    GROUP BY <dims> ORDER BY <dims>``. The inner ORDER BY is dropped (meaningless under
    aggregation)."""
    body, _order = _split_order_by(sql_text)
    selects, groups = [], []
    for name, bucket in dims:
        expr = _dim_ref(name, bucket, "lib_agg", dialect)
        selects.append(f"{expr} AS {name}")
        groups.append(expr)
    # The alias is quoted: an identifier starting with an underscore is refused unquoted by
    # Oracle (ORA-00911); quoted, the three dialects return the column as ``_count``.
    select_list = ", ".join(selects + [f'COUNT(*) AS "{count_alias}"'])
    group_list = ", ".join(groups)
    return (
        f"SELECT {select_list}\nFROM (\n{body}\n) lib_agg\n"
        f"GROUP BY {group_list}\nORDER BY {group_list}"
    )

def _apply_aggregate_detail_wrap(
    sql_text: str, dims: list[tuple[str, str | None, str]], dialect: str,
) -> str:
    """Wrap *sql_text* to the rows of ONE summary group: ``SELECT * FROM (<body>) lib_det
    WHERE <dim = :bind …> [ORDER BY <original>]``. *dims* carries ``(column, bucket, bind_name)``."""
    body, order = _split_order_by(sql_text)
    preds = [f"({_dim_ref(name, bucket, 'lib_det', dialect)} = :{bind})" for name, bucket, bind in dims]
    out = f"SELECT * FROM (\n{body}\n) lib_det\nWHERE {' AND '.join(preds)}"
    if order:
        out += f"\nORDER BY {order}"
    return out

def _filter_sql_type(fmt: str | None, dialect: str) -> str:
    """SQL type to cast a filter bind into for a non-text column — picked so the comparison
    can use a btree index on the column. Falls back to a wide VARCHAR when the format is
    unknown (matches the historic v1 behaviour but only for one bind, not every column)."""
    f = (fmt or "").strip().lower()
    if f in ("integer", "number", "jdedate", "jdetime", "jdenumber"):
        return "NUMBER" if dialect == "oracle" else "INTEGER"
    if f in ("decimal", "currency"):
        return "NUMBER" if dialect == "oracle" else "NUMERIC"
    if f in ("date",):
        return "DATE"
    if f in ("datetime", "timestamp"):
        return "TIMESTAMP"
    if f == "boolean":
        # Oracle has no native BOOLEAN type for SQL expressions outside PL/SQL; use a
        # short VARCHAR cast so the comparison works for the rule's true/false values.
        return "VARCHAR2(20)" if dialect == "oracle" else "BOOLEAN"
    return "VARCHAR2(4000)" if dialect == "oracle" else "VARCHAR(4000)"

def _build_filter_predicate(
    name: str, fmt: str | None, op: str, dialect: str, *, trim_text: bool = False, bind: str | None = None,
    ref: str | None = None, count: int = 0,
) -> str:
    """One filter predicate against ``lib_flt.<name>`` for *op* using a bind named ``:<name>``
    (or *bind* — the range ops ``gte`` / ``lte`` / ``lt`` bind ``<name>_from`` / ``<name>_to``).

    Text columns get the operator-aware ``LOWER(col) LIKE LOWER(...)`` family for
    contains/startsWith/endsWith plus ``=`` / ``<>`` for equals/notEquals. Crucially, we
    **don't CAST the column side** — Postgres can use a functional index on ``LOWER(col)``
    if defined, and the planner has the option to choose between seq-scan and index-scan;
    the previous universal CAST AS VARCHAR(4000) on every column kept it from ever using
    an index.

    ``trim_text`` (the pool's ``trim_strings`` flag) wraps the *text* column side in ``TRIM``.
    JDE stores CHAR(N) blank-padded, so ``DTSY`` comes back ``'01        '``; an ``equals``
    filter binding ``'01'`` would never match the raw column. The pool flag already trims the
    *result* rows — this makes the *filter* honour it too, so a query author no longer has to
    hand-write ``TRIM(DTSY)`` in the SELECT just to make its filters work. (Number / date columns
    aren't space-padded, so trimming is text-only.)

    Non-text columns (number / date / boolean / jdedate) only use ``equals``. The wrap
    helper coerces the bind to the right *Python* type before passing it down (so a
    string ``"10"`` becomes ``int(10)``) — asyncpg then sends the proper type code and
    the column's btree index applies natively. No SQL CAST on either side: pre-Phase-8
    we had ``col = CAST(:name AS INTEGER)`` which forced asyncpg's strict-type check to
    reject the string ``"10"`` even though Postgres would have accepted it.
    """
    text_format = (fmt or "").lower() in _TEXT_FORMATS or fmt is None or fmt == ""
    # *ref* is how the column is written when its name cannot stand bare — a column named like a
    # reserved word (``"USER"``), which also cannot name its bind: the caller gives *bind* too.
    column = ref or name
    col_ref = f"TRIM(lib_flt.{column})" if (text_format and trim_text) else f"lib_flt.{column}"
    b = bind or name
    raw = f"lib_flt.{column}"
    if op in ("empty", "notEmpty"):
        # No value: whether the column holds one. A text of blanks is empty (JDE's CHAR(N) is blank-padded; TRIM of
        # blanks is NULL on Oracle, '' elsewhere — both are tested); a JDE date of 0 is no date.
        if text_format:
            blank = f"(TRIM({raw}) IS NULL OR TRIM({raw}) = '')"
        elif (fmt or "").lower() == "jdedate":
            blank = f"({raw} IS NULL OR {raw} = 0)"
        else:
            blank = f"{raw} IS NULL"
        return blank if op == "empty" else f"NOT {blank}"
    if op == "in":
        # One of several values (a counted group's ticks): ``col IN (:b_in0, :b_in1…)`` — each value its own bind,
        # typed like an ``equals`` (text cast to the dialect's wide VARCHAR, other kinds bound as their Python type).
        if text_format:
            items = ", ".join(f"CAST(:{b}_in{i} AS {_filter_sql_type(None, dialect)})" for i in range(count))
        else:
            items = ", ".join(f":{b}_in{i}" for i in range(count))
        return f"{col_ref} IN ({items})" if count else "1=0"
    if op in ("gte", "lte", "lt"):
        # A range bound (a dashboard / filter-panel period on a date column): typed like the
        # column; a text date column (ISO strings) compares as text, which orders correctly.
        # ``lt`` is a date-only end bound on a date-time column (the next day, exclusive).
        rhs = f"CAST(:{b} AS {_filter_sql_type(None, dialect)})" if text_format else f":{b}"
        return f"{col_ref} {({'gte': '>=', 'lte': '<=', 'lt': '<'})[op]} {rhs}"
    if text_format:
        # The bind side still casts to a wide VARCHAR — asyncpg can't infer the type of a
        # bind otherwise (Postgres needs the cast to know whether to compare as text vs
        # bytea vs jsonb on an untyped TEXT column when the param type isn't pinned). The
        # column side stays as-is so the planner is free to use an index.
        pv = f"CAST(:{b} AS {_filter_sql_type(None, dialect)})"
        if op == "equals":
            return f"{col_ref} = {pv}"
        if op == "notEquals":
            # "different from" keeps the rows with no value: ``<>`` alone drops them (NULL compares to nothing)
            return f"({col_ref} IS NULL OR {col_ref} <> {pv})"
        if dialect == "mssql":
            # SQL Server joins text with CONCAT, not ``||`` — the same three patterns, for it alone
            if op == "startsWith":
                return f"LOWER({col_ref}) LIKE LOWER(CONCAT({pv}, '%'))"
            if op == "endsWith":
                return f"LOWER({col_ref}) LIKE LOWER(CONCAT('%', {pv}))"
            return f"LOWER({col_ref}) LIKE LOWER(CONCAT('%', {pv}, '%'))"
        if op == "startsWith":
            return f"LOWER({col_ref}) LIKE LOWER({pv} || '%')"
        if op == "endsWith":
            return f"LOWER({col_ref}) LIKE LOWER('%' || {pv})"
        # default → "contains"
        return f"LOWER({col_ref}) LIKE LOWER('%' || {pv} || '%')"
    if op == "notEquals":
        return f"({col_ref} IS NULL OR {col_ref} <> :{b})"
    # Non-text: equals (and notEquals above). The bind is *Python-coerced* upstream (see
    # ``SQLConnector._apply_filter_wrap``) so asyncpg gets an actual int / float / date /
    # bool. No SQL CAST — letting the driver send the proper type code is what makes the
    # column's native btree index apply, *and* avoids asyncpg's strict-type rejection of
    # a string value against an INTEGER-typed param.
    return f"{col_ref} = :{b}"

_WHERE_BIND_RE = re.compile(
    r"(?:"
    r"(\w+(?:\.\w+)?)\s*(?:=|<=|>=|<>|!=|<|>)\s*:(\w+)"     # COL <op> :BIND
    r"|:(\w+)\s*(?:=|<=|>=|<>|!=|<|>)\s*(\w+(?:\.\w+)?)"     # :BIND <op> COL
    r"|(\w+(?:\.\w+)?)\s+LIKE\s+:(\w+)"                       # COL LIKE :BIND
    r")",
    re.IGNORECASE,
)

def _where_bind_columns(sql: str) -> dict[str, str]:
    """Map a bind name → the column it's COMPARED to in *sql* (``RLTOROLE = :FROMUSER`` →
    ``{"FROMUSER": "RLTOROLE"}``). Lets :func:`_pad_char_binds` pad a WHERE/JOIN bind to the
    compared CHAR column's width even when the bind name differs from the column — the common case
    for an operator-authored query (a duplicate-relationship INSERT…SELECT WHERE ``RLTOROLE =
    :FROMUSER``) where ``_pad_char_binds``'s name-match can't reach it. Column qualifier
    (``A.RLTOROLE``) is dropped; bind names upper-cased to match the bound dict."""
    out: dict[str, str] = {}
    for m in _WHERE_BIND_RE.finditer(sql or ""):
        col, bind = (m.group(1), m.group(2)) if m.group(2) else \
                    (m.group(4), m.group(3)) if m.group(3) else (m.group(5), m.group(6))
        if not col or not bind:
            continue
        out.setdefault(bind.upper(), col.split(".")[-1].upper())
    return out

# `#SCHEMA.<NAME>#` (or bare `#SCHEMA#`) in a query's SQL, replaced at execution time with the pool's
# `schemas` mapping (v1's ly_db_schema). Case-insensitive on the literal and the name.
_SCHEMA_PLACEHOLDER = re.compile(r"#SCHEMA(?:\.([A-Za-z0-9_]+))?#", re.IGNORECASE)

# the replacement must be a plain (optionally dotted: catalog.schema) identifier — a config-injection guard
_SCHEMA_NAME = re.compile(r"[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)?")

def _apply_schema_placeholders(sql: str, schemas: dict[str, str], *, connector: str, query: str, pool: str) -> str:
    """Replace ``#SCHEMA.<NAME>#`` (and bare ``#SCHEMA#`` → the ``""`` key) in *sql* with the pool's
    ``schemas`` mapping. A referenced name with no mapping — or a mapping that isn't a plain
    identifier — raises :class:`ConnectorError` (the SQL would otherwise be silently wrong). When the
    query has no placeholders, *sql* is returned unchanged (so this is safe to call unconditionally)."""
    if "#" not in sql:  # cheap fast path — no `#…#` token at all
        return sql
    lookup = {k.upper(): v for k, v in schemas.items()}

    def _sub(m: re.Match[str]) -> str:
        key = (m.group(1) or "").upper()
        if key not in lookup:
            raise ConnectorError(
                f"{connector}.{query}: query references {m.group(0)} but pool {pool!r} has no schema "
                f"mapping for {key or '(default)'!r} — add it to [pools.{pool}] schemas in connectors.toml"
            )
        value = lookup[key].strip()
        if not _SCHEMA_NAME.fullmatch(value):
            raise ConnectorError(
                f"{connector}.{query}: schema mapping {key!r} = {value!r} (pool {pool!r}) is not a plain "
                "identifier — must be like 'SY920' or 'db.schema'"
            )
        return value

    return _SCHEMA_PLACEHOLDER.sub(_sub, sql)

# `#DBLINK.<NAME>#` (or bare `#DBLINK#`) in a query's SQL, replaced at execution time with the pool's
# `dblinks` mapping — a DB-link suffix appended to a table name (e.g. `F0092@ORCLPROD`). UNLIKE the
# schema token, an unmapped / empty name resolves to "" (the placeholder is dropped), so a pool with
# no DB links configured runs the query locally. Case-insensitive on the literal and the name.
_DBLINK_PLACEHOLDER = re.compile(r"#DBLINK(?:\.([A-Za-z0-9_]+))?#", re.IGNORECASE)

# a non-empty replacement must be a bare DB-link ref — `@name`, optionally domain-qualified
# (`@ORCLPROD.WORLD`) — a config-injection guard so nothing but a link suffix can reach the SQL.
_DBLINK_VALUE = re.compile(r"@[A-Za-z0-9_$#.]+")

def _apply_dblink_placeholders(sql: str, dblinks: dict[str, str], *, connector: str, query: str, pool: str) -> str:
    """Replace ``#DBLINK.<NAME>#`` (and bare ``#DBLINK#`` → the ``""`` key) in *sql* with the pool's
    ``dblinks`` mapping. A name with **no mapping, or an empty value, resolves to ``""``** — the
    placeholder is dropped (so the same query runs locally on a pool without DB links; this is the
    feature's whole point). A non-empty value that isn't a bare ``@link`` reference raises
    :class:`ConnectorError` (config-injection guard). When the query has no placeholders, *sql* is
    returned unchanged (safe to call unconditionally)."""
    if "#" not in sql:  # cheap fast path — no `#…#` token at all
        return sql
    lookup = {k.upper(): v for k, v in dblinks.items()}

    def _sub(m: re.Match[str]) -> str:
        key = (m.group(1) or "").upper()
        value = (lookup.get(key) or "").strip()
        if not value:  # unmapped or empty → drop the placeholder (dblink is optional by design)
            return ""
        if not _DBLINK_VALUE.fullmatch(value):
            raise ConnectorError(
                f"{connector}.{query}: dblink mapping {key or '(default)'!r} = {value!r} (pool {pool!r}) "
                "is not a bare DB-link reference — must be like '@ORCLPROD' or '@ORCLPROD.WORLD'"
            )
        return value

    return _DBLINK_PLACEHOLDER.sub(_sub, sql)


# ── the audit mirror: which column each bind of a write fills ─────────────────────────────────────
# A screen's ``audit_table`` copies each save into ``AUD_<table>``. The values are the statement's binds,
# but a query may name its binds otherwise than its columns (``SET type = :TICKET_TYPE``,
# ``WHERE id = :TICKET_ID_ORIGINAL``): the statement itself says which column each one fills.

_AUDIT_IDENT = r'(?:"[^"]*"|`[^`]*`|\[[^\]]*\]|[A-Za-z_][\w$#]*)'
_AUDIT_NAME = rf"{_AUDIT_IDENT}(?:\s*\.\s*{_AUDIT_IDENT})*"
_AUDIT_BIND = re.compile(r":([A-Za-z_]\w*)")
_AUDIT_HEAD = re.compile(rf"\s*(?P<verb>INSERT\s+INTO|UPDATE|DELETE(?:\s+FROM)?)\s+(?P<table>{_AUDIT_NAME})", re.IGNORECASE)
_AUDIT_ALIAS = re.compile(r"\s+(?:AS\s+)?(?P<alias>[A-Za-z_]\w*)", re.IGNORECASE)
_AUDIT_NOT_ALIAS = {"SET", "WHERE", "USING", "RETURNING", "FROM", "VALUES", "SELECT", "DEFAULT"}
_AUDIT_EQ_BIND = re.compile(rf"(?P<col>{_AUDIT_NAME})\s*=\s*:(?P<bind>[A-Za-z_]\w*)", re.IGNORECASE)
_AUDIT_SET_COL = re.compile(rf"\s*(?P<col>{_AUDIT_NAME})\s*=(?!=)", re.IGNORECASE)
_AUDIT_BIND_EQ = re.compile(rf":(?P<bind>[A-Za-z_]\w*)\s*=\s*(?P<col>{_AUDIT_NAME})", re.IGNORECASE)


class AuditShape:
    """What :func:`_audit_shape` read from a write statement.

    * ``kind`` — ``INSERT`` / ``UPDATE`` / ``DELETE``;
    * ``table`` / ``alias`` — the target as written (the DELETE copy selects from it);
    * ``values`` — ``COLUMN`` (upper case, unquoted) → bind, from ``INSERT (…) VALUES (…)`` or ``UPDATE … SET``;
    * ``keys`` — ``COLUMN`` → bind, from the WHERE's ``col = :BIND`` equalities (top-level, joined by AND);
    * ``where`` — the WHERE condition as written (no keyword), or None;
    * ``assigned`` — an UPDATE's SET columns (upper case), whatever their value — a bind or an expression;
      None when one of them could not be read (the row copy after an UPDATE is then not attempted)."""

    __slots__ = ("kind", "table", "alias", "values", "keys", "where", "assigned")

    def __init__(
        self, kind: str, table: str, alias: str | None, values: dict[str, str], keys: dict[str, str],
        where: str | None, assigned: frozenset[str] | None = frozenset(),
    ) -> None:
        self.kind = kind
        self.table = table
        self.alias = alias
        self.values = values
        self.keys = keys
        self.where = where
        self.assigned = assigned


def _mask_sql(sql: str) -> tuple[str, str]:
    """``(clean, masked)``, both as long as *sql*: *clean* has its comments blanked; *masked* also has the
    inside of its string literals and quoted identifiers replaced by ``_`` — so a keyword, a comma or a
    parenthesis found in *masked* is one of the statement's, and the text at the same place in *clean* is
    what the author wrote."""
    clean = list(sql)
    masked = list(sql)
    i, n = 0, len(sql)
    while i < n:
        c = sql[i]
        if c == "-" and i + 1 < n and sql[i + 1] == "-":
            end = sql.find("\n", i)
            end = n if end < 0 else end
            for k in range(i, end):
                clean[k] = masked[k] = " "
            i = end
            continue
        if c == "/" and i + 1 < n and sql[i + 1] == "*":
            end = sql.find("*/", i + 2)
            end = n if end < 0 else end + 2
            for k in range(i, end):
                clean[k] = masked[k] = " "
            i = end
            continue
        if c == "'":
            j = i + 1
            while j < n:
                if sql[j] == "'":
                    if j + 1 < n and sql[j + 1] == "'":
                        j += 2
                        continue
                    break
                j += 1
            for k in range(i + 1, min(j, n)):
                masked[k] = "_"
            i = j + 1
            continue
        if c in '"`[':
            close = {'"': '"', "`": "`", "[": "]"}[c]
            j = sql.find(close, i + 1)
            j = n if j < 0 else j
            for k in range(i + 1, j):
                masked[k] = "_"
            i = j + 1
            continue
        i += 1
    return "".join(clean), "".join(masked)


def _paren_depths(masked: str) -> list[int]:
    """``depth[i]`` = the parentheses open before position *i* (a top-level character has 0)."""
    out: list[int] = []
    d = 0
    for ch in masked:
        out.append(d)
        if ch == "(":
            d += 1
        elif ch == ")":
            d -= 1
    return out


def _closing_paren(masked: str, depths: list[int], i: int) -> int:
    """The ``)`` closing the ``(`` at *i*, or -1."""
    for j in range(i + 1, len(masked)):
        if masked[j] == ")" and depths[j] == depths[i] + 1:
            return j
    return -1


def _split_at(masked: str, depths: list[int], start: int, end: int, sep: re.Pattern[str]) -> list[tuple[int, int]]:
    """The spans of ``masked[start:end]`` between the matches of *sep* at the region's own depth."""
    base = depths[start] if start < len(depths) else 0
    spans: list[tuple[int, int]] = []
    cur = start
    for m in sep.finditer(masked, start, end):
        if depths[m.start()] == base:
            spans.append((cur, m.start()))
            cur = m.end()
    spans.append((cur, end))
    return spans


def _top_keyword(masked: str, depths: list[int], start: int, end: int, words: str) -> re.Match[str] | None:
    """The first of *words* (a regex alternation) at depth 0 in ``masked[start:end]``."""
    for m in re.compile(rf"\b(?:{words})\b", re.IGNORECASE).finditer(masked, start, end):
        if depths[m.start()] == 0:
            return m
    return None


def _ident_name(text: str) -> str:
    """The column / table name a (possibly qualified, possibly quoted) identifier ends with, upper-cased."""
    parts = re.findall(_AUDIT_IDENT, text)
    last = parts[-1] if parts else text
    if last[:1] in '"`[':
        last = last[1:-1]
    return last.upper()


def _equalities(clean: str, masked: str, depths: list[int], start: int, end: int) -> dict[str, str]:
    """``COLUMN`` → bind for each top-level ``col = :BIND`` (or ``:BIND = col``) conjunct of a WHERE."""
    out: dict[str, str] = {}
    for a, b in _split_at(masked, depths, start, end, re.compile(r"\bAND\b", re.IGNORECASE)):
        piece = clean[a:b].strip()
        m = _AUDIT_EQ_BIND.fullmatch(piece) or _AUDIT_BIND_EQ.fullmatch(piece)
        if m:
            out.setdefault(_ident_name(m.group("col")), m.group("bind"))
    return out


def _audit_shape(sql: str) -> AuditShape | None:
    """Read a single INSERT / UPDATE / DELETE for the audit mirror, or None when its shape is not one
    this reader knows (an INSERT … SELECT, several rows, an ``UPDATE … FROM``, a ``DELETE … USING``,
    several statements…) — the caller then falls back to "a bind fills the column of its name".

    Only a plain ``:BIND`` value maps to its column: an expression (``now()``, ``:A || :B``, ``:B::int``)
    fills its column with something no bind holds. Identifiers may be quoted or qualified (``t.col``,
    ``"Col"``), keywords any case, the statement on several lines with comments."""
    if not sql:
        return None
    clean, masked = _mask_sql(sql)
    end = len(masked.rstrip(" \t\r\n;"))
    if ";" in masked[:end]:
        return None                                    # several statements
    depths = _paren_depths(masked)
    head = _AUDIT_HEAD.match(masked, 0, end)
    if head is None:
        return None
    verb = head.group("verb").split()[0].upper()
    table = clean[head.start("table"):head.end("table")].strip()
    pos = head.end()

    if verb == "INSERT":
        m = re.compile(r"\s*\(").match(masked, pos, end)
        if m is None:
            return None                                # no column list
        open_cols = m.end() - 1
        close_cols = _closing_paren(masked, depths, open_cols)
        if close_cols < 0:
            return None
        m = re.compile(r"\s*VALUES\s*\(", re.IGNORECASE).match(masked, close_cols + 1, end)
        if m is None:
            return None                                # INSERT … SELECT
        open_vals = m.end() - 1
        close_vals = _closing_paren(masked, depths, open_vals)
        if close_vals < 0 or masked[close_vals + 1:end].lstrip().startswith(","):
            return None                                # several rows
        cols = _split_at(masked, depths, open_cols + 1, close_cols, re.compile(","))
        vals = _split_at(masked, depths, open_vals + 1, close_vals, re.compile(","))
        if len(cols) != len(vals):
            return None
        values: dict[str, str] = {}
        for (ca, cb), (va, vb) in zip(cols, vals, strict=True):
            col, val = clean[ca:cb].strip(), clean[va:vb].strip()
            if not re.fullmatch(_AUDIT_NAME, col):
                return None
            bm = _AUDIT_BIND.fullmatch(val)
            if bm:
                values.setdefault(_ident_name(col), bm.group(1))
        return AuditShape("INSERT", table, None, values, {}, None)

    alias: str | None = None
    am = _AUDIT_ALIAS.match(masked, pos, end)
    if am and am.group("alias").upper() not in _AUDIT_NOT_ALIAS:
        alias = clean[am.start("alias"):am.end("alias")]
        pos = am.end()

    if verb == "UPDATE":
        m = re.compile(r"\s+SET\s+", re.IGNORECASE).match(masked, pos, end)
        if m is None:
            return None
        set_start = m.end()
        stop = _top_keyword(masked, depths, set_start, end, "WHERE|FROM|RETURNING")
        if stop is not None and stop.group(0).upper() == "FROM":
            return None                                # UPDATE … FROM (a join)
        set_end = stop.start() if stop is not None else end
        values = {}
        assigned: set[str] | None = set()
        for a, b in _split_at(masked, depths, set_start, set_end, re.compile(",")):
            em = _AUDIT_EQ_BIND.fullmatch(clean[a:b].strip())
            if em:
                values.setdefault(_ident_name(em.group("col")), em.group("bind"))
            lm = _AUDIT_SET_COL.match(clean[a:b])
            if lm is None:
                assigned = None                        # ``(a, b) = (…)`` or another shape: not read
            elif assigned is not None:
                assigned.add(_ident_name(lm.group("col")))
        keys: dict[str, str] = {}
        where: str | None = None
        if stop is not None and stop.group(0).upper() == "WHERE":
            ret = _top_keyword(masked, depths, stop.end(), end, "RETURNING")
            w_end = ret.start() if ret is not None else end
            keys = _equalities(clean, masked, depths, stop.end(), w_end)
            where = clean[stop.end():w_end].strip() or None
        return AuditShape("UPDATE", table, alias, values, keys, where,
                          frozenset(assigned) if assigned is not None else None)

    # DELETE
    m = re.compile(r"\s+WHERE\b", re.IGNORECASE).match(masked, pos, end)
    if m is None:
        return None                                    # no WHERE, USING, a DB link…
    ret = _top_keyword(masked, depths, m.end(), end, "RETURNING")
    w_end = ret.start() if ret is not None else end
    where = clean[m.end():w_end].strip()
    if not where:
        return None
    keys = _equalities(clean, masked, depths, m.end(), w_end)
    return AuditShape("DELETE", table, alias, {}, keys, where)


def _audit_column_binds(sql: str | None, stmt_type: str, binds: list[str]) -> tuple[dict[str, str], bool]:
    """``COLUMN`` (upper case) → the bind that holds its value, for the audit row of *stmt_type*, and
    whether the statement was read.

    Read: an INSERT's VALUES; an UPDATE's SET, the WHERE's keys for the columns SET does not give (a
    key keeps its value: ``WHERE id = :ID_ORIGINAL`` records ``id``); a DELETE's WHERE keys. Then, as
    before, any other upper-case bind of *binds* (not an ``_ORIGINAL`` rebind) for the column of its own
    name. Not read: only that last rule (a bind named after its column — the v1 convention)."""
    shape = _audit_shape(sql) if sql else None
    out: dict[str, str] = {}
    parsed = shape is not None and shape.kind == stmt_type
    if parsed and shape is not None:
        if stmt_type == "UPDATE":
            out.update(shape.keys)
            out.update(shape.values)
        elif stmt_type == "INSERT":
            out.update(shape.values)
        else:
            out.update(shape.keys)
    used = {b.upper() for b in out.values()}
    for b in binds:
        if not b or not b.isupper() or b.endswith("_ORIGINAL") or b.upper() in used:
            continue
        out.setdefault(b.upper(), b)
    return out, parsed


def _split_table_name(name: str) -> tuple[str | None, str]:
    """``schema.table`` (each part maybe quoted) → ``(schema, table)`` as SQLAlchemy's inspector takes
    them: a quoted part exactly as written, an unquoted one in lower case (its case-insensitive form)."""
    parts = re.findall(_AUDIT_IDENT, name.strip())

    def _norm(p: str) -> str:
        return p[1:-1] if p[:1] in '"`[' else p.lower()

    if not parts:
        return None, name
    if len(parts) == 1:
        return None, _norm(parts[0])
    return ".".join(_norm(p) for p in parts[:-1]), _norm(parts[-1])
