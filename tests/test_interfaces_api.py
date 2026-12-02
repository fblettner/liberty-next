"""An interface whose source is an API endpoint (liberty.etl.interfaces, kind ``api``): the endpoint's rows as a screen
reads them (``row_map``), every page of a server that pages, a parameter's ``{{TODAY-n}}`` written as the day, one call
for each row of a SELECT whose columns bind the parameters and are added to the rows — written to a SQLite target like
any other source. The server is httpx's MockTransport."""
from __future__ import annotations

import asyncio
import json
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import text

from liberty.connectors.config import ApiConnectorConfig, ConnectorsFile, EndpointDef, ParamDef, PoolConfig
from liberty.connectors.registry import ConnectorRegistry
from liberty.etl import interfaces as itf

INVOICES = [{"id": i, "amount": f"{i * 10}.50", "customer": {"name": f"C{i}"}} for i in range(1, 8)]
LINES = {1: [{"line": 1, "qty": 2, "meta": {"vat": "20"}}, {"line": 2, "qty": 1, "meta": {"vat": "5.5"}}], 2: [{"line": 1, "qty": 4, "meta": None}], 3: []}

CFG = ApiConnectorConfig(type="api", base_url="https://einvoice.test/api", endpoints=[
    EndpointDef(name="invoices", path="/invoices?page={{PAGE}}&size={{SIZE}}&from={{FROM}}", rows_field="items", total_field="total",
                page_param="PAGE", limit_param="SIZE", params=[ParamDef(name="PAGE"), ParamDef(name="SIZE", default="50"), ParamDef(name="FROM")],
                row_map={"INVOICE_ID": "id", "AMOUNT": "amount", "CUSTOMER": "customer.name"}),
    EndpointDef(name="lines", path="/invoices/{{INVOICE_ID}}/lines", rows_field="lines", params=[ParamDef(name="INVOICE_ID", required=True)]),
    EndpointDef(name="stuck", path="/stuck?page={{PAGE}}", rows_field="items", page_param="PAGE", params=[ParamDef(name="PAGE")]),
    EndpointDef(name="status", path="/status"),
])


def _server(sent: list):
    def handler(request: httpx.Request) -> httpx.Response:
        q = dict(request.url.params)
        sent.append((request.url.path, q))
        path = request.url.path.removeprefix("/api")
        if path == "/invoices":
            page, size = int(q["page"]), int(q["size"])
            return httpx.Response(200, json={"items": INVOICES[(page - 1) * size: page * size], "total": len(INVOICES)})
        if path == "/stuck":                                    # a server that does not page: the same rows every time
            return httpx.Response(200, json={"items": [{"a": 1}, {"a": 2}]})
        if path.startswith("/invoices/") and path.endswith("/lines"):
            n = int(path.split("/")[2])
            if n == 9:
                return httpx.Response(500, text="invoice 9 is locked")
            return httpx.Response(200, json={"lines": LINES.get(n, [])})
        return httpx.Response(404)
    return handler


@pytest.fixture
def setup(tmp_path):
    sent: list = []
    reg = ConnectorRegistry(ConnectorsFile(pools={
        "src": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'src.db'}"),
        "dst": PoolConfig(url=f"sqlite+aiosqlite:///{tmp_path / 'dst.db'}"),
    }, connectors={"einvoice": CFG}), http_client=httpx.AsyncClient(transport=httpx.MockTransport(_server(sent))))

    async def seed():
        async with reg.pools.engine("src").begin() as c:
            await c.execute(text("CREATE TABLE inv (invoice_id INTEGER, issuer VARCHAR(10))"))
            await c.execute(text("INSERT INTO inv VALUES (1, 'ACME'), (2, 'BOLT'), (3, 'COGS')"))
    asyncio.run(seed())
    yield reg, sent
    asyncio.run(reg.aclose())


async def _all(reg, sql: str) -> list[tuple]:
    async with reg.pools.engine("dst").connect() as c:
        return [tuple(r) for r in (await c.execute(text(sql))).all()]


def _iface(**source) -> itf.Interface:
    return itf.Interface.model_validate({
        "source": {"kind": "api", "connector": "einvoice", "endpoint": "invoices", "params": {"SIZE": "3", "FROM": "{{TODAY-7}}"}, **source},
        "target": {"pool": "dst", "table": "invoices", "create": True}})


def test_every_page_read_and_written_with_the_day_said(setup) -> None:
    reg, sent = setup
    done = asyncio.run(itf.run(reg, _iface(), name="invoices"))
    # 7 invoices, 3 a page: 3 calls, every page the same size (a page is an offset), the day written
    assert (done["read"], done["written"], done["calls"]) == (7, 7, 3) and "capped" not in done
    week_ago = (date.today() - timedelta(days=7)).isoformat()
    assert [(q["page"], q["size"], q["from"]) for _p, q in sent] == [("1", "3", week_ago), ("2", "3", week_ago), ("3", "3", week_ago)]
    # the rows are the endpoint's own (row_map: its column names, a nested key reached)
    assert asyncio.run(_all(reg, "SELECT invoice_id, amount, customer FROM invoices ORDER BY invoice_id"))[:2] == [(1, "10.50", "C1"), (2, "20.50", "C2")]   # a figure the API writes as text stays text (a mapping types it)
    # no page size given: the parameter's default (50) — one page holds them all, the total says it is the last
    sent.clear()
    asyncio.run(itf.run(reg, _iface(params={}), name="invoices"))
    assert [q["size"] for _p, q in sent] == ["50"]
    # a server that answers the same page again is not read forever
    sent.clear()
    stuck = itf.Interface.model_validate({"source": {"kind": "api", "connector": "einvoice", "endpoint": "stuck"},
                                          "target": {"pool": "dst", "table": "stuck", "create": True}})
    assert asyncio.run(itf.run(reg, stuck))["read"] == 2 and len(sent) == 2


def test_for_each_row_one_call_its_keys_added_merged_on_keys(setup) -> None:
    reg, sent = setup
    lines = itf.Interface.model_validate({
        "source": {"kind": "api", "connector": "einvoice", "endpoint": "lines", "each": {"pool": "src", "query": "SELECT invoice_id, issuer FROM inv ORDER BY invoice_id"}},
        "mapping": [{"target": "invoice_id", "source": "INVOICE_ID", "type": "integer"}, {"target": "issuer", "source": "issuer"},
                    {"target": "line", "source": "line", "type": "integer"}, {"target": "qty", "source": "qty", "type": "integer"},
                    {"target": "meta", "source": "meta"}],
        "target": {"pool": "dst", "table": "lines", "mode": "merge", "keys": ["invoice_id", "line"], "create": True}})
    done = asyncio.run(itf.run(reg, lines))
    # one call per invoice, its id bound by the column's name (whatever its case), the invoice's columns on its lines
    assert [p for p, _q in sent] == ["/api/invoices/1/lines", "/api/invoices/2/lines", "/api/invoices/3/lines"]
    assert (done["read"], done["written"], done["calls"]) == (3, 3, 3)
    rows = asyncio.run(_all(reg, "SELECT invoice_id, issuer, line, qty, meta FROM lines ORDER BY invoice_id, line"))
    assert rows == [(1, "ACME", 1, 2, '{"vat": "20"}'), (1, "ACME", 2, 1, '{"vat": "5.5"}'), (2, "BOLT", 1, 4, None)]
    asyncio.run(itf.run(reg, lines))                                          # merged on the keys: the same rows, not twice
    assert len(asyncio.run(_all(reg, "SELECT * FROM lines"))) == 3
    # a call that fails says which row it was made for, and nothing is written
    async def locked():
        async with reg.pools.engine("src").begin() as c:
            await c.execute(text("INSERT INTO inv VALUES (9, 'ZED')"))
    asyncio.run(locked())
    with pytest.raises(itf.InterfaceError, match=r"call 4 \(invoice_id=9\).*locked"):
        asyncio.run(itf.run(reg, lines.model_copy(update={"target": lines.target.model_copy(update={"mode": "replace"})})))
    assert len(asyncio.run(_all(reg, "SELECT * FROM lines"))) == 3


def test_preview_and_columns_read_the_first_calls_only(setup) -> None:
    reg, sent = setup
    each = {"pool": "src", "query": "SELECT invoice_id, issuer FROM inv"}
    draft = _iface(endpoint="lines", params={}, each=each)
    p = asyncio.run(itf.preview(reg, draft, rows=2))
    assert len(p["rows"]) == 2 and p["calls"] == 1 and p["target_exists"] is False
    assert p["rows"][0] == {"line": 1, "qty": 2, "meta": '{"vat": "20"}', "invoice_id": 1, "issuer": "ACME"}
    assert p["sql"] == "API einvoice.lines\nfor each row of (src): SELECT invoice_id, issuer FROM inv"
    assert asyncio.run(_all(reg, "SELECT name FROM sqlite_master WHERE name = 'invoices'")) == []      # nothing written
    # the paged endpoint previewed: its first page only, as many rows as asked
    sent.clear()
    p = asyncio.run(itf.preview(reg, _iface(), rows=2))
    assert len(p["rows"]) == 2 and len(sent) == 1 and p["source_columns"] == ["INVOICE_ID", "AMOUNT", "CUSTOMER"]
    # the columns the mapping offers: the row_map's (no call) — else one row of one call —, then each's
    sent.clear()
    assert asyncio.run(itf.source_columns(reg, _iface(each=each))) == ["INVOICE_ID", "AMOUNT", "CUSTOMER", "issuer"] and sent == []
    assert asyncio.run(itf.source_columns(reg, draft)) == ["line", "qty", "meta", "invoice_id", "issuer"] and len(sent) == 1


def test_the_run_stops_at_its_cap_and_says_so(setup, monkeypatch) -> None:
    reg, _sent = setup
    monkeypatch.setattr(itf, "ROW_CAP", 5)
    done = asyncio.run(itf.run(reg, _iface()))
    assert done["read"] == 5 and done["capped"] is True and "stopped at 5 rows" in done["note"]


def test_what_an_api_source_needs_said_in_words(setup) -> None:
    reg, _sent = setup
    target = {"pool": "dst", "table": "t"}
    for source, said in [({"kind": "api", "endpoint": "lines"}, "names its connector"),
                         ({"kind": "api", "connector": "einvoice"}, "names the endpoint"),
                         ({"kind": "api", "connector": "einvoice", "endpoint": "lines", "each": {"query": "SELECT 1"}}, "names the database"),
                         ({"kind": "api", "connector": "einvoice", "endpoint": "lines", "each": {"pool": "src", "query": "DELETE FROM inv"}}, "gives a SELECT"),
                         ({"table": "x"}, "names its database")]:
        with pytest.raises(ValueError, match=said):
            itf.Interface.model_validate({"source": source, "target": target})
    for source, said in [({"connector": "nope"}, "no API connector 'nope'"), ({"endpoint": "ghost"}, "no endpoint 'ghost'"),
                         ({"endpoint": "status"}, "gives no rows"), ({"each": {"pool": "elsewhere", "query": "SELECT 1"}}, "no pool 'elsewhere'")]:
        with pytest.raises(itf.InterfaceError, match=said):
            asyncio.run(itf.preview(reg, _iface(**source)))
    # the day a parameter says, as the server's day
    assert itf.dated("from {{TODAY}} to {{ today + 3 }}", date(2026, 12, 30)) == "from 2026-12-30 to 2027-01-02"
    assert itf.dated("{{TODAY-31}}", date(2026, 12, 2)) == "2026-11-01" and itf.dated(5) == 5 and itf.dated("{{OTHER}}") == "{{OTHER}}"


def test_a_job_step_says_the_calls(setup, tmp_path) -> None:
    from types import SimpleNamespace

    import tomli_w

    from liberty.jobs import ManualTrigger, RunContext
    from liberty.jobs.schema import Step
    from liberty.jobs.steps.interface_step import InterfaceStepExecutor

    reg, _sent = setup
    path = tmp_path / "interfaces.toml"
    path.write_text(tomli_w.dumps({"interfaces": {"invoices": _iface().model_dump(exclude_defaults=True, exclude_none=True)}}))
    assert json.loads(json.dumps(itf.load_interfaces(path).interfaces["invoices"].source.params)) == {"SIZE": "3", "FROM": "{{TODAY-7}}"}
    executor = InterfaceStepExecutor(reg, settings=SimpleNamespace(interfaces=SimpleNamespace(config_path=path)))
    ctx = RunContext(run_id="r1", job_id="j1", trigger=ManualTrigger(triggered_by="tests"))
    result = asyncio.run(executor.execute(Step.model_validate({"type": "interface", "name": "load", "interface": "invoices"}), ctx))
    assert result.rows_affected == 7 and result.extras["calls"] == 3
    assert result.log_excerpt == "7 row(s) read through 3 call(s), 7 written to invoices"


def test_an_api_source_reads_in_delta_through_since(setup, monkeypatch) -> None:
    """``{{SINCE}}`` in a parameter: 1900-01-01 on the first run (everything), then the day of the last run's start; a
    run stopped at its cap keeps the watermark where it was (what it did not read is read next time)."""
    from datetime import datetime

    from liberty.etl.marks import MarkStore

    reg, sent = setup
    marks = MarkStore(reg.pools, "src")
    delta = _iface(params={"SIZE": "3", "FROM": "{{SINCE}}"}).model_copy(update={"load": "delta"})
    itf.Interface.model_validate(delta.model_dump())                          # an API delta says {{SINCE}}: valid
    done = asyncio.run(itf.run(reg, delta, name="inv", marks=marks))
    assert done["load"] == "full" and {q["from"] for _p, q in sent} == {"1900-01-01"} and len(sent) == 3
    asyncio.run(marks.put("inv", datetime(2026, 11, 29, 22, 15), load="delta", read=0, written=0))
    sent.clear()
    done = asyncio.run(itf.run(reg, delta, name="inv", marks=marks))
    assert (done["load"], done["since"]) == ("delta", "2026-11-29 22:15:00") and {q["from"] for _p, q in sent} == {"2026-11-29"}
    assert asyncio.run(marks.get("inv"))["mark"].date() == date.today()
    asyncio.run(marks.put("inv", datetime(2026, 11, 29, 22, 15), load="delta", read=0, written=0))
    monkeypatch.setattr(itf, "ROW_CAP", 5)
    done = asyncio.run(itf.run(reg, delta, name="inv", marks=marks))
    assert done["capped"] and "watermark was kept" in done["note"]
    assert asyncio.run(marks.get("inv"))["mark"] == datetime(2026, 11, 29, 22, 15)
