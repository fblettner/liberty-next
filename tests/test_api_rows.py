"""An endpoint a screen can read: its rows served as a query's (liberty/connectors/api_rows.py),
with an answer shaped like a JD Edwards form's — rows under a path, keys that are not column
names, the columns' titles and a "more records" flag beside them."""

from __future__ import annotations

import json

import httpx
import pytest

from liberty.auth.scope import DataScope
from liberty.connectors.api import APIConnector
from liberty.connectors.api_rows import ApiRowsError, api_row_events, endpoint_params, operator_params, rows_endpoint, sort_params
from liberty.connectors.config import ApiConnectorConfig, ColumnHint, EndpointDef, ParamDef
from liberty.connectors.dictionary import DictionaryEntry, DictionaryFile
from liberty.connectors.sql import StreamDone, StreamMeta, StreamRows

ANSWER = {"fs_F": {"data": {"gridData": {
    "columns": {"z_AN8_19": "Address Number", "z_ALPH_20": "Alpha Name", "z_AT1_50": "Sch Typ"},
    "rowset": [{"z_AN8_19": 1001, "z_ALPH_20": "AB Common", "z_AT1_50": "E"},
               {"z_AN8_19": 1234, "z_ALPH_20": "Long, Ben", "z_AT1_50": "E"},
               {"z_AN8_19": 4242, "z_ALPH_20": "Capital System", "z_AT1_50": "C"}],
    "summary": {"records": 3, "moreRecords": True}}}, "errors": []}}

CFG = ApiConnectorConfig(type="api", base_url="https://erp.test/rest", endpoints=[
    EndpointDef(name="addresses", method="POST", path="/form", body='{"type": "{{AT1}}", "name": "{{ALPH}}", "max": "{{MAX}}"}',
                params=[ParamDef(name="AT1"), ParamDef(name="ALPH"), ParamDef(name="MAX", default="100")],
                rows_field="fs_F.data.gridData.rowset", row_map={"AN8": "z_AN8_19", "ALPH": "z_ALPH_20", "AT1": "z_AT1_50"},
                labels_field="fs_F.data.gridData.columns", more_field="fs_F.data.gridData.summary.moreRecords", limit_param="max",
                error_fields=["fs_F.errors"]),
    EndpointDef(name="plain", path="/list", rows_field="items"),
    EndpointDef(name="no_rows", path="/thing"),
])


def _conn(sent: list, answers: dict | None = None) -> APIConnector:
    def handler(request: httpx.Request) -> httpx.Response:
        sent.append((request.url.path, json.loads(request.content or b"null")))
        return httpx.Response(200, json=(answers or {}).get(request.url.path, ANSWER))

    return APIConnector("erp", CFG, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


async def _read(conn, name, params=None, **kw):
    events = [e async for e in api_row_events(conn, name, params, dictionary=kw.pop("dictionary", DictionaryFile()), **kw)]
    meta, done = events[0], events[-1]
    assert isinstance(meta, StreamMeta) and isinstance(done, StreamDone)
    return meta, [r for e in events if isinstance(e, StreamRows) for r in e.rows], done


@pytest.mark.asyncio
async def test_the_rows_of_an_endpoint_come_as_a_querys() -> None:
    sent: list = []
    conn = _conn(sent)
    meta, rows, done = await _read(conn, "addresses", {"at1": "E", "ALPH_op": "contains", "UNKNOWN": "x", "_screen": "s"}, chunk_size=2)
    # the columns are named by the map (JDE's aliases), titled by the server when nothing else names them
    assert [(c.name, c.label) for c in meta.columns] == [("AN8", "Address Number"), ("ALPH", "Alpha Name"), ("AT1", "Sch Typ")]
    assert rows == [{"AN8": 1001, "ALPH": "AB Common", "AT1": "E"}, {"AN8": 1234, "ALPH": "Long, Ben", "AT1": "E"},
                    {"AN8": 4242, "ALPH": "Capital System", "AT1": "C"}]
    assert done.total == 3 and done.truncated is True          # the server says there is more
    # only the endpoint's own parameters are sent, whatever the case; its defaults apply
    assert sent == [("/rest/form", {"type": "E", "name": "", "max": "100"})]
    assert endpoint_params(CFG.endpoints[0], {"alph": "A*", "x": 1, "MAX": ""}) == {"ALPH": "A*"}
    # a value a lookup offers as the database stores it (blank-padded) is sent without its padding
    assert endpoint_params(CFG.endpoints[0], {"AT1": "         E", "ALPH": "   "}) == {"AT1": "E"}
    # the cap is applied again here
    _meta, capped, done = await _read(conn, "addresses", max_rows=2)
    assert len(capped) == 2 and done.truncated is True
    # … and asked from the server, through the parameter the endpoint names (limit_param)
    assert sent[-1][1]["max"] == "2"
    await _read(conn, "addresses", {"MAX": "7"}, screen_max_rows=500)
    assert sent[-1][1]["max"] == "500"                         # the screen's limit, over a value sent
    # a limit of 0: the columns only (what the screen editor asks to list them)
    meta, none, _done = await _read(conn, "addresses", max_rows=0)
    assert none == [] and [c.name for c in meta.columns] == ["AN8", "ALPH", "AT1"]
    assert sent[-1][1]["max"] == "1"


@pytest.mark.asyncio
async def test_the_screens_columns_the_dictionary_and_the_filters_the_endpoint_has() -> None:
    conn = _conn([])
    dictionary = DictionaryFile(entries={"AN8": DictionaryEntry(label="Address"), "AT1": DictionaryEntry(label="Search type")})
    hints = [ColumnHint(name="ALPH", label="Name", filter=True), ColumnHint(name="AN8", filter=True), ColumnHint(name="AT1", filter=True)]
    meta, _rows, _done = await _read(conn, "addresses", column_hints=hints, dictionary=dictionary)
    # the screen's order and labels, then the dictionary's; every column the screen flags can be filtered —
    # by the server when it is a parameter of the endpoint (ALPH, AT1), on the rows returned otherwise (AN8)
    assert [(c.name, c.label, c.filter) for c in meta.columns] == [("ALPH", "Name", True), ("AN8", "Address", True), ("AT1", "Search type", True)]


@pytest.mark.asyncio
async def test_a_filter_the_endpoint_does_not_take_is_applied_to_its_rows() -> None:
    """What the SQL connector does with a WHERE: the value, its operator, and the bounds."""
    sent: list = []
    conn = _conn(sent)
    hints = [ColumnHint(name="ALPH", filter=True), ColumnHint(name="AN8", filter=True), ColumnHint(name="AT1", filter=True)]

    async def names(**params):
        return [r["ALPH"] for r in (await _read(conn, "addresses", params, column_hints=hints))[1]]

    assert await names() == ["AB Common", "Long, Ben", "Capital System"]
    assert await names(AN8="12") == ["Long, Ben"]                               # contains, the default
    assert await names(AN8="1001", AN8_op="equals") == ["AB Common"]            # a number as a number ("1001" = 1001)
    assert await names(AN8="1001", AN8_op="notEquals") == ["Long, Ben", "Capital System"]
    assert await names(AN8="42", AN8_op="startsWith") == ["Capital System"] and await names(AN8="34", AN8_op="endsWith") == ["Long, Ben"]
    assert await names(AN8_from="1200", AN8_to="5000") == ["Long, Ben", "Capital System"]
    # a column that IS a parameter is the server's to filter: sent, not applied again here
    sent.clear()
    assert await names(AT1="C") == ["AB Common", "Long, Ben", "Capital System"] and sent[-1][1]["type"] == "C"
    # an unflagged column is not a filter
    assert len((await _read(conn, "addresses", {"AN8": "12"}, column_hints=[ColumnHint(name="AN8")]))[1]) == 3


@pytest.mark.asyncio
async def test_the_callers_data_scope_applies_to_the_rows_returned() -> None:
    conn = _conn([])
    only_c = DataScope.from_claims([[{"column": "AT1", "values": ["C"], "mode": "deny"}]])
    _meta, rows, done = await _read(conn, "addresses", scope=only_c)
    assert rows == [{"AN8": 4242, "ALPH": "Capital System", "AT1": "C"}] and done.total == 1
    # a rule on a column the rows do not carry: its own mode decides, as for a query
    elsewhere = DataScope.from_claims([[{"column": "CO", "values": ["00001"], "mode": "deny"}]])
    assert (await _read(conn, "addresses", scope=elsewhere))[1] == []
    ignored = DataScope.from_claims([[{"column": "CO", "values": ["00001"], "mode": "ignore"}]])
    assert len((await _read(conn, "addresses", scope=ignored))[1]) == 3


@pytest.mark.asyncio
async def test_what_is_not_readable_and_what_fails() -> None:
    sent: list = []
    conn = _conn(sent, {"/rest/list": {"items": [{"id": 1, "name": "a"}, {"id": 2, "extra": True}]},
                        "/rest/form": {"fs_F": {"errors": [{"TITLE": "Error: Search Type Invalid"}], "data": {}}}})
    assert rows_endpoint(conn, "addresses") is not None and rows_endpoint(conn, "no_rows") is None
    assert rows_endpoint(conn, "nope") is None and rows_endpoint(object(), "addresses") is None
    # without a map the records' own keys are the columns (the union of the first ones)
    meta, rows, done = await _read(conn, "plain")
    assert [c.name for c in meta.columns] == ["id", "name", "extra"] and len(rows) == 2 and done.truncated is False
    # the server's refusal (its error fields) is the read's error
    with pytest.raises(ApiRowsError, match="Search Type Invalid"):
        await _read(conn, "addresses", {"AT1": "ZZ"})
    with pytest.raises(ApiRowsError, match="not an endpoint a screen can read"):
        await _read(conn, "no_rows")


@pytest.mark.asyncio
async def test_a_server_that_refuses_when_it_has_nothing_and_rows_that_are_not_where_the_endpoint_says() -> None:
    """Seen on JD Edwards' Server Manager: "no active users" comes as an HTTP 500 with a message,
    and the instances are under ``result`` where the documentation says ``instancesInfo``."""
    cfg = ApiConnectorConfig(type="api", base_url="https://sm.test/rest", endpoints=[
        EndpointDef(name="users", path="/useractivity", rows_field="userActivityDetail", error_fields=["errorMessage"],
                    empty_on=["no active users"]),
        EndpointDef(name="strict", path="/useractivity", rows_field="userActivityDetail", error_fields=["errorMessage"]),
        EndpointDef(name="missing", path="/missing", rows_field="items", empty_on=["404"]),
        EndpointDef(name="instances", path="/instancesinfo", rows_field="instancesInfo"),
        EndpointDef(name="deep", path="/instancesinfo", rows_field="result.0.nodes"),
    ])

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/useractivity"):
            return httpx.Response(500, json={"errorCode": 27, "errorMessage": "There are no active users that match the supplied criteria."})
        if request.url.path.endswith("/missing"):
            return httpx.Response(404, text="Not Found")
        return httpx.Response(200, json={"result": [{"instanceName": "EntServer"}]})

    conn = APIConnector("sm", cfg, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    # the refusal that means "nothing to list": an empty list — with the screen's own columns, so its grid
    # (and the toolbar that reads again) is drawn; without a screen, no column
    meta, rows, done = await _read(conn, "users", column_hints=[ColumnHint(name="userName", label="User")])
    assert rows == [] and done.total == 0 and [(c.name, c.label) for c in meta.columns] == [("userName", "User")]
    assert (await _read(conn, "users"))[0].columns == []
    assert (await _read(conn, "missing"))[1] == []                                   # … by its HTTP status
    # not declared: an error — with the server's own words (its error field), not a bare "HTTP 500"
    with pytest.raises(ApiRowsError, match="HTTP 500 — There are no active users"):
        await _read(conn, "strict")
    assert (await conn.call("strict")).error == "HTTP 500 — There are no active users that match the supplied criteria."
    # a list that is not where the endpoint says it is: said, with what the answer holds — not an empty screen
    with pytest.raises(ApiRowsError, match="the answer has no 'instancesInfo' — it holds: result"):
        await _read(conn, "instances")
    # … but a path that starts right and has nothing further is just empty
    assert (await _read(conn, "deep"))[1] == []
    await conn.aclose()


@pytest.mark.asyncio
async def test_an_endpoint_that_declares_it_receives_the_readers_language() -> None:
    """``LIBERTY_LANG``: labels in two languages read in the reader's (a lookup's list) — the server's value, never the
    caller's; an endpoint that does not declare it receives nothing."""
    sent: list = []
    cfg = ApiConnectorConfig(type="api", base_url="https://erp.test/rest", endpoints=[
        EndpointDef(name="labels", method="POST", path="/labels", body='{"lang": "{{LIBERTY_LANG}}"}',
                    params=[ParamDef(name="LIBERTY_LANG", default="en")], rows_field="items"),
        EndpointDef(name="plain", method="POST", path="/plain", body='{"lang": "{{LANG}}"}', params=[ParamDef(name="LANG")], rows_field="items")])

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content or b"null"))
        return httpx.Response(200, json={"items": [{"code": "213"}]})

    conn = APIConnector("ubl", cfg, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    await _read(conn, "labels", {"LIBERTY_LANG": "de"}, language="fr-FR")
    await _read(conn, "labels")
    await _read(conn, "plain", language="fr")
    assert sent == [{"lang": "fr"}, {"lang": "en"}, {"lang": ""}]


@pytest.mark.asyncio
async def test_a_jobs_parameter_takes_its_choices_from_an_endpoint_that_answers_rows() -> None:
    """``choices_from = "query:<api connector>/<endpoint>:<value>:<label>"``: an application whose data is an API offers
    its job parameters the same way one on SQL does — never from a writable endpoint."""
    from liberty.jobs.choices import query_choices

    cfg = ApiConnectorConfig(type="api", base_url="https://ubl.test", endpoints=[
        EndpointDef(name="jobs", path="/jobs", rows_field="rows"),
        EndpointDef(name="change", path="/jobs", method="POST", rows_field="rows", writable=True)])

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"rows": [{"id": "retention", "name": "Retention"}, {"id": "usage", "name": "usage"}, {"name": "no id"}]})

    conn = APIConnector("ubl", cfg, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))

    class Registry:
        def get(self, name: str) -> APIConnector:
            if name != "ubl":
                raise KeyError(name)
            return conn

    assert await query_choices(Registry(), "ubl/jobs:ID:NAME") == [{"value": "retention", "label": "Retention (retention)"}, {"value": "usage", "label": "usage"}]
    assert await query_choices(Registry(), "ubl/change:id:name") == []           # a writable endpoint is never read for a list
    assert await query_choices(Registry(), "ubl/unknown:id:name") == []
    await conn.aclose()


# ---- a list level with the server's own: its total, its sort, its operators

PAGED = EndpointDef(
    name="invoices", path="/invoices?customer={{CUSTOMER}}&customerOp={{CUSTOMER__op}}&sort={{sort}}&dir={{dir}}", rows_field="items", total_field="page.total", row_map={"NUMBER": "docNumber", "CUSTOMER": "buyer.name", "STATUS": "status"},
    params=[ParamDef(name="CUSTOMER"), ParamDef(name="CUSTOMER__op"), ParamDef(name="STATUS"), ParamDef(name="STATUS__op"),
            ParamDef(name="NUMBER"), ParamDef(name="sort"), ParamDef(name="dir")],
    sort_param="sort", sort_dir_param="dir", sort_desc="DESC", sort_asc="ASC", sort_map={"CUSTOMER": "buyerName"},
    filter_op_suffix="__op", filter_ops={"notEquals": "ne"})


def test_the_filters_operator_goes_to_a_server_that_takes_it() -> None:
    # the operator beside the value, in the server's words; empty / not empty without a value
    assert operator_params(PAGED, {"CUSTOMER": "acme", "CUSTOMER_op": "startsWith", "STATUS": "x", "STATUS_op": "notEquals"}) == {
        "CUSTOMER__op": "startsWith", "STATUS__op": "ne"}
    assert operator_params(PAGED, {"status_op": "empty"}) == {"STATUS__op": "empty"}
    # no value, an operator the framework does not know, a parameter without its operator parameter (NUMBER): nothing
    assert operator_params(PAGED, {"CUSTOMER_op": "equals", "STATUS": "x", "STATUS_op": "like", "NUMBER": "1", "NUMBER_op": "equals"}) == {}
    # a server that takes plain values
    assert operator_params(CFG.endpoints[0], {"AT1": "C", "AT1_op": "equals"}) == {}


def test_the_grids_sort_goes_to_a_server_that_sorts() -> None:
    # the column as the server knows it: sort_map, else the record's key, else the column's name
    assert sort_params(PAGED, {"_sort": "CUSTOMER", "_dir": "desc"}) == {"sort": "buyerName", "dir": "DESC"}
    assert sort_params(PAGED, {"_sort": "number"}) == {"sort": "docNumber", "dir": "ASC"}
    assert sort_params(PAGED, {"_sort": "OTHER", "_dir": "asc"}) == {"sort": "OTHER", "dir": "ASC"}
    assert sort_params(PAGED, {}) == {} and sort_params(CFG.endpoints[0], {"_sort": "AN8"}) == {}


@pytest.mark.asyncio
async def test_a_server_that_holds_more_than_it_returns_says_how_many_and_sorts_them_itself() -> None:
    asked: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(dict(request.url.params))
        return httpx.Response(200, json={"items": [{"docNumber": "F1", "buyer": {"name": "Acme"}, "status": ""},
                                                   {"docNumber": "F2", "buyer": {"name": "Zed"}, "status": "SENT"}],
                                         "page": {"total": 12480}})

    cfg = ApiConnectorConfig(type="api", base_url="https://pa.test", endpoints=[PAGED, EndpointDef(name="plain", path="/list", rows_field="items")])
    conn = APIConnector("pa", cfg, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    hints = [ColumnHint(name="NUMBER", filter=True), ColumnHint(name="CUSTOMER", filter=True), ColumnHint(name="STATUS", filter=True)]
    meta, rows, done = await _read(conn, "invoices", {"CUSTOMER": "a", "CUSTOMER_op": "startsWith", "_sort": "CUSTOMER", "_dir": "desc"}, column_hints=hints)
    assert asked[-1] == {"customer": "a", "customerOp": "startsWith", "sort": "buyerName", "dir": "DESC"}
    # what the server did is not done again on the rows; the screen knows the server sorts and how many it holds
    assert meta.server_sort and len(rows) == 2 and done.total == 2 and done.available == 12480 and done.truncated
    # a filter the server does not take is applied here on what came back: the rows are no longer the server's own,
    # so its figure is not said
    _meta, rows, done = await _read(conn, "invoices", {"number_from": "F2"}, column_hints=hints)
    assert [r["NUMBER"] for r in rows] == ["F2"] and done.available is None and done.truncated
    # a server that says nothing of the kind: as before
    meta, rows, done = await _read(conn, "plain", {"_sort": "NUMBER"})
    assert not meta.server_sort and done.available is None and not done.truncated and "sort" not in asked[-1]


@pytest.mark.asyncio
async def test_empty_and_not_empty_on_a_column_the_server_does_not_filter() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"items": [{"A": "x", "B": ""}, {"A": "y", "B": None}, {"A": "z", "B": "k"}]})

    cfg = ApiConnectorConfig(type="api", base_url="https://pa.test", endpoints=[EndpointDef(name="plain", path="/list", rows_field="items")])
    conn = APIConnector("pa", cfg, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    hints = [ColumnHint(name="B", filter=True)]
    assert [r["A"] for r in (await _read(conn, "plain", {"B_op": "empty"}, column_hints=hints))[1]] == ["x", "y"]
    assert [r["A"] for r in (await _read(conn, "plain", {"B_op": "notEmpty"}, column_hints=hints))[1]] == ["z"]


@pytest.mark.asyncio
async def test_a_save_carries_what_the_server_says_it_did() -> None:
    from liberty.connectors.api_rows import api_write

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": {"text": "Stored, validation failed"}, "findings": [{"message": "BR-01: no number"}, {"message": "BR-02: no date"}]})

    cfg = ApiConnectorConfig(type="api", base_url="https://pa.test", endpoints=[
        EndpointDef(name="save", method="POST", path="/doc", body='{"xml": "{{XML}}"}', params=[ParamDef(name="XML")], writable=True,
                    message_field="status.text", warning_fields=["findings"]),
        EndpointDef(name="quiet", method="POST", path="/doc", body='{"xml": "{{XML}}"}', params=[ParamDef(name="XML")], writable=True)])
    conn = APIConnector("pa", cfg, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    out = await api_write(conn, "save", {"XML": "<a/>"}, statement_type="UPDATE")
    assert out["message"] == "Stored, validation failed" and out["warnings"] == "BR-01: no number; BR-02: no date"
    assert "message" not in await api_write(conn, "quiet", {"XML": "<a/>"}, statement_type="UPDATE")     # a server that says nothing


@pytest.mark.asyncio
async def test_a_period_the_endpoint_takes_is_the_servers_to_apply() -> None:
    """``<COL>_from`` / ``<COL>_to`` declared as parameters go to the server and are not applied again here — a
    period on a date the rows do not even carry (an archive date) must not empty the list."""
    asked: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(dict(request.url.params))
        return httpx.Response(200, json={"items": [{"n": "F1", "day": "2026-01-10"}, {"n": "F2", "day": "2026-03-10"}]})

    cfg = ApiConnectorConfig(type="api", base_url="https://pa.test", endpoints=[
        EndpointDef(name="docs", path="/docs?from={{ARCHIVED_from}}&to={{ARCHIVED_to}}", rows_field="items", row_map={"N": "n", "DAY": "day"},
                    params=[ParamDef(name="ARCHIVED_from"), ParamDef(name="ARCHIVED_to")])])
    conn = APIConnector("pa", cfg, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    hints = [ColumnHint(name="N"), ColumnHint(name="DAY", filter=True), ColumnHint(name="ARCHIVED", filter=True)]
    _meta, rows, _done = await _read(conn, "docs", {"ARCHIVED_from": "2026-02-01", "ARCHIVED_to": "2026-02-28"}, column_hints=hints)
    assert asked[-1] == {"from": "2026-02-01", "to": "2026-02-28"} and [r["N"] for r in rows] == ["F1", "F2"]
    # a period the endpoint does not take is still applied on the rows
    _meta, rows, _done = await _read(conn, "docs", {"DAY_from": "2026-02-01"}, column_hints=hints)
    assert [r["N"] for r in rows] == ["F2"]


@pytest.mark.asyncio
async def test_a_server_that_pages_is_asked_for_the_page_the_grid_wants() -> None:
    from liberty.connectors.api_rows import page_params

    asked: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(dict(request.url.params))
        return httpx.Response(200, json={"items": [{"n": f"F{request.url.params.get('page')}"}], "total": 1200})

    paged = EndpointDef(name="docs", path="/docs?page={{PAGE}}&size={{MAX}}", rows_field="items", total_field="total", limit_param="MAX", page_param="PAGE",
                        params=[ParamDef(name="PAGE", default="1"), ParamDef(name="MAX", default="500")])
    cfg = ApiConnectorConfig(type="api", base_url="https://pa.test", endpoints=[paged, EndpointDef(name="plain", path="/list", rows_field="items")])
    conn = APIConnector("pa", cfg, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    assert page_params(paged, {"_page": "3"}) == {"PAGE": 3} and page_params(paged, {"_page": "x"}) == {"PAGE": 1} and page_params(paged, {}) == {"PAGE": 1}
    assert page_params(cfg.endpoints[1], {"_page": "3"}) == {}
    meta, rows, done = await _read(conn, "docs", {"_page": "3"}, max_rows=500)
    assert asked[-1] == {"page": "3", "size": "500"} and rows == [{"n": "F3"}]
    assert meta.server_pages and done.available == 1200
    meta, _rows, _done = await _read(conn, "plain", {"_page": "3"})
    assert not meta.server_pages and "page" not in asked[-1]


def test_a_dashboard_dictionary_bind_reaches_the_endpoint_parameter_of_its_name() -> None:
    from liberty.connectors.api_rows import endpoint_params
    from liberty.connectors.config import EndpointDef

    ep = EndpointDef.model_validate({"name": "parts", "callable": "app.mod:j_parts", "rows_field": "rows",
                                     "params": [{"name": "DIRECTION"}, {"name": "PERIOD_FROM"}]})
    assert endpoint_params(ep, {"_dd_DIRECTION": "I", "PERIOD_FROM": "2026-01-01", "_dd_OTHER": "x"}) == {"DIRECTION": "I", "PERIOD_FROM": "2026-01-01"}
    # a value given by its own name wins over the dictionary bind
    assert endpoint_params(ep, {"DIRECTION": "R", "_dd_DIRECTION": "I"}) == {"DIRECTION": "R"}


@pytest.mark.asyncio
async def test_what_the_server_says_about_its_list_comes_with_it() -> None:
    said = EndpointDef(name="said", path="/said", rows_field="rows", message_field="message")
    conn = APIConnector("erp", ApiConnectorConfig(type="api", base_url="https://erp.test/rest", endpoints=[said, CFG.endpoints[1]]),
                        client=httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={
                            "rows": [{"A": 1}], "items": [{"A": 1}], "message": "The scheduler is off."}))))
    meta, rows, _done = await _read(conn, "said")
    assert rows == [{"A": 1}] and meta.note == "The scheduler is off."
    # an endpoint without a message field says nothing, whatever its answer holds
    meta, _rows, _done = await _read(conn, "plain")
    assert meta.note is None


def test_a_text_column_offers_names_to_insert_from_a_lookup() -> None:
    """``insert_names``: the dictionary lookup that offers the names is resolved for the browser (a lookup rule)."""
    from liberty.connectors.dictionary import parse_dictionary
    from liberty.connectors.sql import Column, _apply_column_hints

    dictionary = parse_dictionary({"connectors": {"erp": {"lookups": {"names": {"connector": "erp", "query": "names", "value": "code", "label": "label"}}}}})
    cols = _apply_column_hints([Column(name="BODY", type=None)], [ColumnHint(name="BODY", insert_names="names")], dictionary, "en", connector="erp")
    d = cols[0].to_dict()
    assert d["insert_rule"]["kind"] == "lookup" and d["insert_rule"]["query"] == "names"
    plain = _apply_column_hints([Column(name="BODY", type=None)], [ColumnHint(name="BODY")], dictionary, "en", connector="erp")
    assert "insert_rule" not in plain[0].to_dict()


def test_a_text_column_offers_names_said_in_words_from_an_enum() -> None:
    """``insert_names`` naming an enum: its values offered with their label in the request's language (what a record's
    values are, in words — the names stay the ones inserted)."""
    from liberty.connectors.dictionary import parse_dictionary
    from liberty.connectors.sql import Column, _apply_column_hints

    dictionary = parse_dictionary({"connectors": {"erp": {"enums": {"VALUES": {"values": [
        {"value": "customer.an8", "label": "Customer — ERP number", "l": {"fr": "Client — numéro ERP"}}]}}}}})
    for lang, label in (("en", "Customer — ERP number"), ("fr", "Client — numéro ERP")):
        rule = _apply_column_hints([Column(name="BODY", type=None)], [ColumnHint(name="BODY", insert_names="VALUES")], dictionary, lang,
                                   connector="erp")[0].to_dict()["insert_rule"]
        assert rule["kind"] == "enum" and [(v["value"], v["label"]) for v in rule["values"]] == [("customer.an8", label)]


def test_a_field_says_its_help_in_the_language_asked() -> None:
    """``help``: the screen column's line wins, else the dictionary item's, each in the request's language."""
    from liberty.connectors.dictionary import parse_dictionary
    from liberty.connectors.sql import Column, _apply_column_hints

    dictionary = parse_dictionary({"connectors": {"erp": {"entries": {"DIR": {"label": "Directory", "help": "A mounted share.",
                                                                               "help_l": {"fr": "Un partage monté."}}}}}})
    def said(hint: ColumnHint, lang: str) -> str | None:
        return _apply_column_hints([Column(name="DIR", type=None)], [hint], dictionary, lang, connector="erp")[0].to_dict().get("help")

    assert said(ColumnHint(name="DIR"), "en") == "A mounted share."
    assert said(ColumnHint(name="DIR"), "fr") == "Un partage monté."
    assert said(ColumnHint(name="DIR", help="Here only.", help_l={"fr": "Ici seulement."}), "fr") == "Ici seulement."
    assert said(ColumnHint(name="DIR", help="Here only."), "de") == "Here only."
    assert said(ColumnHint(name="DIR", dd=""), "en") is None


def test_an_equals_on_several_values_and_a_column_holding_several() -> None:
    from liberty.connectors.api_rows import filter_rows
    ep = EndpointDef(name="keys", path="/keys")
    rows = [{"KEY": "a", "TEMPLATES": "global, db-nomaubl", "STATE": "ok"}, {"KEY": "b", "TEMPLATES": "e-invoicing", "STATE": "never read"},
            {"KEY": "c", "TEMPLATES": "db-nomaubl-old", "STATE": "ok"}]
    hints = [ColumnHint(name="TEMPLATES", filter=True, tags=True), ColumnHint(name="STATE", filter=True)]
    keys = lambda p: [r["KEY"] for r in filter_rows(rows, p, hints, ep)]  # noqa: E731
    # one of the values a column holds — not a part of another one
    assert keys({"TEMPLATES": "db-nomaubl", "TEMPLATES_op": "equals"}) == ["a"]
    # the values a facet's group ticks: one of them is enough
    assert keys({"STATE": "ok,never read", "STATE_op": "equals"}) == ["a", "b", "c"]
    assert keys({"STATE": "ok,never read", "STATE_op": "in"}) == ["a", "b", "c"]          # what the grid sends now
    assert keys({"STATE": "never read", "STATE_op": "in"}) == ["b"]
    assert keys({"STATE": "never read", "STATE_op": "notEquals"}) == ["a", "c"]
    # contains still reads the whole text
    assert keys({"TEMPLATES": "nomaubl"}) == ["a", "c"]
