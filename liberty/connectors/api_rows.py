"""The rows of an API endpoint, served the way a query's are — so a screen can read an endpoint.

A screen reads a named query of an SQL connector: the grid asks for it and receives the columns
(:class:`~liberty.connectors.sql.StreamMeta`), the rows by chunks (``StreamRows``) and a last line
(``StreamDone``). An endpoint whose answer holds a list of records can feed the same grid: it says
where the list is (``rows_field``), how its records' keys become column names (``row_map``), where
the columns' titles are (``labels_field``) and where the server says there is more
(``more_field``) — :class:`~liberty.connectors.config.EndpointDef`.

What differs from a query, and is by design:

* **the filters are the endpoint's parameters** — a request parameter that is not one of them is
  dropped (the screen's filter operators, a filter on a column the endpoint cannot filter), and
  the columns say which of them can be filtered;
* **the row limit is the endpoint's own**, capped again here — and the screen's when the endpoint
  names the parameter that carries it (``limit_param``); there is no paging — the answer says it
  is truncated when the server says there is more;
* **the row-level data scope** is applied to the rows returned, with the rules' own modes (a rule
  whose column the rows do not carry is ignored or denies, as for a query);
* sort, group and totals happen in the browser on what was returned.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from typing import Any

from liberty.auth.scope import DataScope
from liberty.connectors.api import APIConnector, _said, extract_path
from liberty.connectors.base import ConnectorError
from liberty.connectors.config import ColumnHint, EndpointDef
from liberty.connectors.dictionary import DictionaryFile
from liberty.connectors.sql import Column, StreamDone, StreamMeta, StreamRows, _apply_column_hints

DEFAULT_MAX_ROWS = 1000
#: the parameter an endpoint declares to receive the reader's language (``en``, ``fr``) when a screen or a lookup reads it
LANG_PARAM = "LIBERTY_LANG"
DEFAULT_CHUNK_SIZE = 100


class ApiRowsError(ConnectorError):
    """The endpoint's call failed, or its answer does not hold the rows it says it holds."""


def rows_endpoint(conn: Any, name: str) -> EndpointDef | None:
    """*name* on *conn* when it is an endpoint a screen can read (an API connector's endpoint with
    a ``rows_field``), else ``None`` — never raises: the caller decides what an unknown name is."""
    if not isinstance(conn, APIConnector):
        return None
    endpoint = next((e for e in conn.config.endpoints if e.name == name), None)
    return endpoint if endpoint is not None and endpoint.rows_field else None


def api_connector(connectors: Any, connector: str) -> APIConnector | None:
    """*connector* when it is an API connector, else ``None`` — an unknown / unlicensed one included."""
    try:
        conn = connectors.get(connector) if connectors is not None else None
    except Exception:  # noqa: BLE001 — an unknown / unlicensed connector: the SQL answer, as before
        return None
    return conn if isinstance(conn, APIConnector) else None


def endpoint_of(conn: Any, name: str | None) -> EndpointDef | None:
    """The endpoint *name* of an API connector, else ``None``."""
    if not isinstance(conn, APIConnector) or not name:
        return None
    return next((e for e in conn.config.endpoints if e.name == name), None)


def query_permission(connectors: Any, connector: str, query: str) -> str:
    """The permission that lets a caller run *query* on *connector* through a screen: ``api:…``
    when the connector is an API connector (the query is one of its endpoints — a screen's read
    or one of its saves), else the query's ``sql:…`` — one definition for the routes, the screen
    catalog, the menus and the server-side save."""
    return f"api:{connector}:{query}" if api_connector(connectors, connector) is not None else f"sql:{connector}:{query}"


read_permission = query_permission


#: a dashboard's dictionary bind (liberty/web/connectors.py ``DD_PARAM_PREFIX``)
DD_PREFIX = "_dd_"


def endpoint_params(endpoint: EndpointDef, params: dict[str, Any] | None) -> dict[str, Any]:
    """The request's parameters the endpoint has — matched without regard to case (a screen sends
    its filters by column name), a dashboard's dictionary bind on the parameter of its item's name, everything else
    dropped."""
    names = {p.name.lower(): p.name for p in endpoint.params}
    out: dict[str, Any] = {}
    for key, value in (params or {}).items():
        actual = names.get(str(key).lower())
        # a dictionary bind a dashboard sends for its filter (``_dd_<ITEM>``, ``_dd_<ITEM>_from`` / ``_to``): the
        # endpoint's own parameter of that name, when it has one — and a value given by name wins over it
        if actual is None and str(key).startswith(DD_PREFIX):
            actual = names.get(str(key)[len(DD_PREFIX):].lower())
            if actual is not None and any(str(k).lower() == actual.lower() for k in params or {}):
                continue
        if isinstance(value, str):
            # a screen's value may come padded — a lookup on a database that stores codes blank-padded
            # (JD Edwards: ``'         E'``) offers them as stored; an API takes the value itself
            value = value.strip()
        if actual is not None and value not in (None, ""):
            out[actual] = value
    return out


def columns_for(endpoint: EndpointDef, hints: list[ColumnHint] | None, prefix: int = 0,
                row: dict[str, Any] | None = None) -> dict[str, str]:
    """Which column of a screen feeds each variable of the endpoint that saves it, when the screen
    is not read from that endpoint (``Screen.save_connector``: a query's columns, a form's
    variables): the column carrying the variable's dictionary item — its hint's ``dd``, or, on a
    ``dd_prefix`` connector, its name minus the prefix (``ABALPH`` → ``ALPH``; from the hints, else
    from the names the *row* was sent with). ``{variable: column}``, both lower-cased; a variable
    that has a column of its own name is not listed — that column is it."""
    wanted = {p.name.lower() for p in endpoint.params}
    own = {h.name.lower() for h in hints or []} | {str(k).lower() for k in row or {}}
    out: dict[str, str] = {}
    names = [(h.name, h.dd) for h in hints or []] + [(str(k), None) for k in row or {} if not str(k).upper().endswith("_ORIGINAL")]
    for name, dd in names:
        low = name.lower()
        for item in ((dd or "").lower(), low[prefix:] if prefix and len(low) > prefix else ""):
            if item and item in wanted and item not in own:
                out.setdefault(item, low)
    return out


def write_params(endpoint: EndpointDef, params: dict[str, Any] | None, columns: dict[str, str] | None = None, *,
                 changed_only: bool = False) -> dict[str, Any]:
    """A saved row's values for the endpoint that saves it. A screen sends the row by column name,
    upper-cased, with what the row held when it was loaded under ``<COL>_ORIGINAL``: a variable
    takes the value of its own name (so a variable ``AN8_ORIGINAL`` gets the loaded key), without
    regard to case — or of the column *columns* gives it (:func:`columns_for`).

    A variable the row does NOT carry is left out — it keeps its default, and a function that
    serves the endpoint is told it was not given (a field nobody sent is not typed blank in the
    form). One the row carries BLANK is given blank: the user cleared it — unless it has a
    default, which then applies as it always did.

    *changed_only* (an UPDATE through an endpoint served by a function): a variable whose column
    still holds what the row was loaded with (``<COL>_ORIGINAL``) is left out too — the function
    types only what the user changed, as the user would (a form re-checks a field typed again:
    JDE warned of a duplicate name on every save). A required variable — the key — is always given."""
    given = {str(k).lower(): v for k, v in (params or {}).items()}

    def clean(value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value     # a code read from a database that pads it (JD Edwards)

    out: dict[str, Any] = {}
    for p in endpoint.params:
        low = p.name.lower()
        key = low if low in given else (columns or {}).get(low)
        if key is None or key not in given:
            continue
        value = clean(given[key])
        was = f"{key}_original"
        if changed_only and not p.required and was in given and str(clean(given[was]) if given[was] is not None else "") == str(value if value is not None else ""):
            continue
        if value in (None, ""):
            if p.default is None:
                out[p.name] = ""
            continue
        out[p.name] = value
    return out


async def api_write(conn: APIConnector, endpoint_name: str, params: dict[str, Any] | None, *, statement_type: str = "CALL",
                    columns: dict[str, str] | None = None) -> dict[str, Any]:
    """Call the endpoint that saves a screen's row and answer as a statement does (``rowcount`` 1,
    the values the endpoint maps out of its answer — ``response_map`` — as ``resolved_binds``, so
    a number the server assigned reaches the form). Raises :class:`ApiRowsError` when the call
    fails or the server refuses (the endpoint's ``error_fields``): the message is the server's."""
    endpoint = endpoint_of(conn, endpoint_name)
    if endpoint is None:
        raise ApiRowsError(f"{conn.name}.{endpoint_name}: no such endpoint")
    if not endpoint.writable:
        raise ApiRowsError(f"{conn.name}.{endpoint_name}: this endpoint is not marked as changing data (writable) — a screen cannot save through it")
    started = time.perf_counter()
    # an update served by a function types only what changed; an HTTP endpoint's template needs every value. What
    # the function then receives is what the user changed: a field cleared reaches it blank (``blanks``), a field
    # not sent was left as it was — the function keeps the record's own value there.
    only_changed = statement_type == "UPDATE" and bool(endpoint.callable)
    result = await conn.call(endpoint_name, write_params(endpoint, params, columns, changed_only=only_changed), untrusted=True,
                             blanks=only_changed)
    if not result.success:
        said = (result.body or "").strip() if result.json is None else ""
        raise ApiRowsError(f"{result.error or f'HTTP {result.status_code}'}" + (f" — {said[:300]}" if said else ""))
    out: dict[str, Any] = {
        "connector": conn.name, "query": endpoint_name, "statement_type": statement_type, "columns": [], "rows": [],
        "row_count": 1, "rowcount": 1, "truncated": False, "duration_ms": round((time.perf_counter() - started) * 1000.0, 3),
        "resolved_binds": {str(k).upper(): v for k, v in (result.mapped or {}).items() if v is not None},
    }
    if result.warnings:
        out["warnings"] = result.warnings
    if result.message:
        out["message"] = result.message        # what the server says it did: the screen shows it once the form is closed
    return out


def sensitive_names(dictionary: DictionaryFile, names: list[str], hints: list[ColumnHint] | None, dictionary_scope: str | None) -> set[str]:
    """Which of the columns *names* hold data flagged sensitive (returned as given): the screen
    column's own ``sensitive`` when it is set, else the dictionary item the column carries (its
    ``dd``, or its name) — :meth:`SQLConnector.sensitive_columns` without a connector's prefix."""
    by_name = {h.name.lower(): h for h in hints or []}
    out: set[str] = set()
    for name in names:
        h = by_name.get(name.lower())
        if h is not None and h.sensitive is not None:
            if h.sensitive:
                out.add(name)
            continue
        if h is not None and h.dd == "":
            continue
        item = (h.dd if h is not None and h.dd else None) or name
        entry = next((e for e in (dictionary.find_entry(k, connector=dictionary_scope) for k in dict.fromkeys((item, item.upper(), item.lower()))) if e is not None), None)
        if entry is not None and getattr(entry, "sensitive", False):
            out.add(name)
    return out


_TEXT_OPS = ("contains", "equals", "notEquals", "startsWith", "endsWith", "in")
#: the operators a filter may carry to a server that takes them (``filter_op_suffix``)
SERVER_OPS = (*_TEXT_OPS, "empty", "notEmpty")
#: the grid's sort, asked of the server: the column and its direction (``asc`` / ``desc``)
SORT_PARAM, DIR_PARAM = "_sort", "_dir"
#: the page of the server's rows the grid asks for (1 = the first), for an endpoint that pages (``page_param``)
PAGE_PARAM = "_page"


def page_params(endpoint: EndpointDef, params: dict[str, Any] | None) -> dict[str, Any]:
    """The page the grid asks for (``_page``) as the endpoint's own parameter, when its server pages (``page_param``)
    — a whole number from 1; anything else is the first page."""
    name = next((p.name for p in endpoint.params if endpoint.page_param and p.name.lower() == endpoint.page_param.lower()), None)
    if name is None:
        return {}
    try:
        page = int(str((params or {}).get(PAGE_PARAM) or 1))
    except ValueError:
        page = 1
    return {name: max(1, page)}


def operator_params(endpoint: EndpointDef, params: dict[str, Any] | None) -> dict[str, Any]:
    """The operators of the request's filters, for a server that takes them (``filter_op_suffix``): for each parameter
    of the endpoint the request filters (``<NAME>_op`` beside ``<NAME>``), its operator under ``<NAME><suffix>`` — in
    the server's words (``filter_ops``) — when the endpoint declares that parameter. *empty* / *notEmpty* go without
    a value. Nothing for a server that takes plain values."""
    suffix = endpoint.filter_op_suffix
    if not suffix:
        return {}
    names = {p.name.lower(): p.name for p in endpoint.params}
    given = {str(k).lower(): v for k, v in (params or {}).items()}
    out: dict[str, Any] = {}
    for low, actual in names.items():
        op = str(given.get(low + "_op") or "").strip()
        target = names.get((actual + suffix).lower())
        if op not in SERVER_OPS or target is None:
            continue
        if op in ("empty", "notEmpty") or given.get(low) not in (None, ""):
            out[target] = endpoint.filter_ops.get(op, op)
    return out


def sort_params(endpoint: EndpointDef, params: dict[str, Any] | None) -> dict[str, Any]:
    """The grid's sort (``_sort`` = a column, ``_dir`` = asc / desc) as the endpoint's own parameters, when its server
    sorts (``sort_param``): the column under the name the server knows it by (``sort_map``, else the record's key of
    ``row_map``, else the column's name)."""
    name = next((p.name for p in endpoint.params if endpoint.sort_param and p.name.lower() == endpoint.sort_param.lower()), None)
    column = str((params or {}).get(SORT_PARAM) or "").strip()
    if name is None or not column:
        return {}
    known = {str(k).lower(): v for k, v in {**endpoint.row_map, **endpoint.sort_map}.items()}
    out: dict[str, Any] = {name: known.get(column.lower(), column)}
    direction = next((p.name for p in endpoint.params if endpoint.sort_dir_param and p.name.lower() == endpoint.sort_dir_param.lower()), None)
    if direction is not None:
        out[direction] = endpoint.sort_desc if str((params or {}).get(DIR_PARAM) or "").strip().lower() == "desc" else endpoint.sort_asc
    return out


def _total(endpoint: EndpointDef, answer: Any) -> int | None:
    """How many rows the server holds for the request, where the endpoint says it tells (``total_field``)."""
    if not endpoint.total_field or answer is None:
        return None
    try:
        return int(extract_path(answer, endpoint.total_field))
    except (TypeError, ValueError):
        return None


def _as_number(value: Any) -> float | None:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def filter_rows(rows: list[dict[str, Any]], params: dict[str, Any] | None, hints: list[ColumnHint] | None,
                endpoint: EndpointDef) -> list[dict[str, Any]]:
    """The screen's filters applied to an endpoint's rows — what the SQL connector does with a
    ``WHERE`` around a query. A column flagged ``filter`` that IS a parameter of the endpoint was
    filtered by the server; any other is filtered here, on what came back: its value (``<COL>``)
    with its operator (``<COL>_op``: contains — the default — equals, notEquals, startsWith,
    endsWith; without regard to case, numbers compared as numbers on an equals; empty / notEmpty,
    which take no value), and
    ``<COL>_from`` / ``<COL>_to`` bounds on any hinted column.

    An endpoint whose server caps the rows (``limit_param``) is filtered within what it returned."""
    given = {str(k).lower(): v for k, v in (params or {}).items()}
    served = {p.name.lower() for p in endpoint.params}
    tests: list[Any] = []

    def cell(row: dict[str, Any], name: str) -> Any:
        if name in row:
            return row[name]
        low = name.lower()
        return next((v for k, v in row.items() if str(k).lower() == low), None)

    for h in hints or []:
        low = h.name.lower()
        for suffix, above in (("_from", True), ("_to", False)):
            bound = given.get(low + suffix)
            # a bound the endpoint takes as a parameter (``<COL>_from``) is the server's to apply — as a value is
            if bound in (None, "") or (low + suffix) in served:
                continue

            def within(row: dict[str, Any], name: str = h.name, bound: Any = bound, above: bool = above) -> bool:
                value = cell(row, name)
                if value in (None, ""):
                    return False
                a, b = _as_number(value), _as_number(bound)
                left, right = (a, b) if a is not None and b is not None else (str(value)[:len(str(bound))], str(bound))
                return left >= right if above else left <= right
            tests.append(within)
        wanted = given.get(low)
        presence = str(given.get(low + "_op") or "").strip()
        if h.filter and low not in served and presence in ("empty", "notEmpty"):
            def blank(row: dict[str, Any], name: str = h.name, empty: bool = presence == "empty") -> bool:
                value = cell(row, name)
                return (value is None or str(value).strip() == "") is empty
            tests.append(blank)
            continue
        if not h.filter or low in served or wanted in (None, ""):
            continue
        op = str(given.get(low + "_op") or "contains").strip()
        op = op if op in _TEXT_OPS else "contains"
        op = "equals" if op == "in" else op        # one of several values: the comma-split equals below
        text = str(wanted).strip().lower()
        # an equals on several values (``a,b`` — the values a facet's group ticks) holds when one of them is equal
        choices = [x.strip() for x in text.split(",") if x.strip()] if op in ("equals", "notEquals") else [text]
        # a column holding several values (``tags``, a multiple list): each is compared, not the whole text
        several = h.tags or h.multiple
        sep = h.separator or ","

        def match(row: dict[str, Any], name: str = h.name, op: str = op, text: str = text, choices: list[str] = choices,
                  several: bool = several, sep: str = sep) -> bool:
            value = cell(row, name)
            have = "" if value is None else str(value).strip().lower()
            if op in ("equals", "notEquals"):
                parts = [x.strip() for x in have.split(sep)] if several else [have]

                def equal(a: str, b: str) -> bool:
                    x, y = _as_number(a), _as_number(b)
                    return x == y if x is not None and y is not None else a == b
                same = any(equal(p, c) for p in parts for c in choices)
                return same if op == "equals" else not same
            return have.startswith(text) if op == "startsWith" else have.endswith(text) if op == "endsWith" else text in have
        tests.append(match)
    return [r for r in rows if all(t(r) for t in tests)] if tests else rows


def _means_empty(endpoint: EndpointDef, result: Any) -> bool:
    """A failed call that is the server's way of saying "nothing to list" (``EndpointDef.empty_on``):
    one of the texts is in its error, or is its HTTP status."""
    if not endpoint.empty_on:
        return False
    said = f"{result.error or ''} {(result.body or '')[:2000]}".lower()
    return any(t.strip() and (t.strip() == str(result.status_code) or t.strip().lower() in said) for t in endpoint.empty_on)


def _records(endpoint: EndpointDef, parsed: Any) -> list[dict[str, Any]]:
    found = extract_path(parsed, endpoint.rows_field)
    if found is None:
        # the list is not where the endpoint says: an empty answer — unless the answer plainly holds
        # something else at its top, which is a wrong ``rows_field`` and would show as a screen that
        # stays empty for no visible reason (a server whose documentation names the key differently)
        first = str(endpoint.rows_field or "").split(".")[0]
        if isinstance(parsed, dict) and parsed and first and first not in parsed:
            raise ApiRowsError(f"{endpoint.name}: the answer has no '{first}' — it holds: {', '.join(list(parsed)[:8])}. "
                               "Check where the endpoint says its rows are (rows_field).")
        return []
    if not isinstance(found, list):
        raise ApiRowsError(f"{endpoint.name}: '{endpoint.rows_field}' is not a list in the answer")
    records = [r for r in found if isinstance(r, dict)]
    if not endpoint.row_map:
        return records
    return [{column: extract_path(r, key) if "." in key else r.get(key) for column, key in endpoint.row_map.items()} for r in records]


def answer_rows(endpoint: EndpointDef, parsed: Any) -> list[dict[str, Any]]:
    """The rows of an endpoint's answer as a screen reads them — where ``rows_field`` says, named
    by ``row_map`` — for code that checks an answer rather than shows it (an application's tests).
    Raises :class:`ApiRowsError` like a read does when the rows are not where the endpoint says."""
    return _records(endpoint, parsed)


def _columns(endpoint: EndpointDef, parsed: Any, rows: list[dict[str, Any]], hints: list[ColumnHint] | None,
             dictionary: DictionaryFile, language: str | None, dictionary_scope: str | None) -> list[Column]:
    names = list(endpoint.row_map) if endpoint.row_map else list(dict.fromkeys(k for r in rows[:50] for k in r))
    if not names and not rows and hints:
        # nothing to list, and no map to know the columns from: the screen's own, so its grid is drawn empty
        names = [h.name for h in hints]
    titles = extract_path(parsed, endpoint.labels_field) if endpoint.labels_field else None
    key_of = endpoint.row_map or {n: n for n in names}
    discovered = [Column(name=n, label=str(titles[key_of[n]]) if isinstance(titles, dict) and titles.get(key_of[n]) else None) for n in names]
    if not hints and dictionary_scope:
        # read without a screen (a dashboard widget): a column the connector's dictionary names takes its entry — its
        # label, format and list — as a screen column of that name would
        hints = [ColumnHint(name=n) for n in names if dictionary.find_entry(n, connector=dictionary_scope) is not None]
    columns = _apply_column_hints(discovered, hints or [], dictionary, language, connector=dictionary_scope)
    by_name = {c.name: c for c in discovered}
    for c in columns:
        if c.label is None and by_name.get(c.name) is not None:
            c.label = by_name[c.name].label                       # the server's own title, when nothing else names the column
    flagged = sensitive_names(dictionary, [c.name for c in columns], hints, dictionary_scope)
    for c in columns:
        if c.name in flagged:
            c.sensitive = True                                    # left out of what the AI assistant reads, as for a query
    return columns


async def api_row_events(
    conn: APIConnector, endpoint_name: str, params: dict[str, Any] | None = None, *,
    dictionary: DictionaryFile, language: str | None = None, max_rows: int | None = None,
    column_hints: list[ColumnHint] | None = None, screen_max_rows: int | None = None,
    dictionary_scope: str | None = None, chunk_size: int = DEFAULT_CHUNK_SIZE, scope: DataScope | None = None,
) -> AsyncIterator[StreamMeta | StreamRows | StreamDone]:
    """Call *endpoint_name* and yield its rows as a query's stream does. The values come from a
    user (``untrusted``). Raises :class:`ApiRowsError` when the call fails."""
    endpoint = rows_endpoint(conn, endpoint_name)
    if endpoint is None:
        raise ApiRowsError(f"{conn.name}.{endpoint_name}: not an endpoint a screen can read (no rows_field)")
    started = time.perf_counter()
    # the filters' values, their operators for a server that takes them, the grid's sort for a server that sorts
    sent_params = {**endpoint_params(endpoint, params), **operator_params(endpoint, params), **sort_params(endpoint, params),
                   **page_params(endpoint, params)}
    limit = max_rows if max_rows is not None else screen_max_rows
    limit_name = next((p.name for p in endpoint.params if endpoint.limit_param and p.name.lower() == endpoint.limit_param.lower()), None)
    if limit_name is not None and limit is not None:
        # the screen's row limit is the server's: asked for there, instead of cutting what came back
        # (a limit of 0 = the columns only: one row is enough to know them)
        sent_params[limit_name] = str(max(1, min(limit, 100_000)))
    # the reader's language, for an endpoint that declares ``LIBERTY_LANG`` (labels in two languages, a lookup's list):
    # the server's, never the caller's — as ``:LIBERTY_POOL`` is for a query
    if any(p.name == LANG_PARAM for p in endpoint.params):
        sent_params[LANG_PARAM] = (language or "en")[:2].lower()
    result = await conn.call(endpoint_name, sent_params, untrusted=True)
    # the server refuses when it has nothing to list (``empty_on``): an empty list
    empty = not result.success and _means_empty(endpoint, result)
    if not result.success and not empty:
        # the server's own words when it gave some (an HTTP 500 with a text body), after the status
        said = (result.body or "").strip() if result.json is None else ""
        raise ApiRowsError(f"{conn.name}.{endpoint_name}: {result.error or f'HTTP {result.status_code}'}" + (f" — {said[:300]}" if said else ""))
    answer = None if empty else result.json
    # the screen's filters the endpoint does not take as parameters: applied to the rows it returned
    received = _records(endpoint, answer)
    rows = filter_rows(received, params, column_hints, endpoint)
    more = bool(extract_path(answer, endpoint.more_field)) if endpoint.more_field else False
    if scope is not None:
        dd_of = {h.name.lower(): (h.dd or h.name) for h in column_hints or [] if h.dd != ""}
        rows = [r for r in rows if scope.allows_row(r, dd_of, connector=conn.name)]
    cap = max(1, min(max_rows or screen_max_rows or DEFAULT_MAX_ROWS, 100_000))
    # what the server holds (``total_field``): more than it returned = a partial list. The figure is said only when
    # the rows shown are the server's own — a filter or a scope applied here on what came back counts something else
    available = _total(endpoint, answer)
    cut = available is not None and available > len(received)
    if len(rows) != len(received):
        available = None
    truncated = more or cut or len(rows) > cap
    columns = _columns(endpoint, answer, rows, column_hints, dictionary, language, dictionary_scope)
    # a limit of 0 asks for the columns only (the screen editor's column list), as for a query
    rows = [] if max_rows == 0 else rows[:cap]
    size = max(1, min(chunk_size or DEFAULT_CHUNK_SIZE, 5000))
    yield StreamMeta(columns=columns, cap=cap, chunk_size=size, server_sort=bool(sort_params(endpoint, {SORT_PARAM: "x"})),
                     server_pages=bool(page_params(endpoint, {})) and available is not None,
                     note=_said(answer, endpoint.message_field) if endpoint.message_field else None)
    sent = 0
    for start in range(0, len(rows), size):
        chunk = rows[start:start + size]
        sent += len(chunk)
        yield StreamRows(rows=chunk, sent=sent)
    yield StreamDone(total=sent, truncated=truncated, duration_ms=(time.perf_counter() - started) * 1000.0, available=available)
