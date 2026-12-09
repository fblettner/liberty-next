from __future__ import annotations

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

from liberty.connectors.base import (
    QueryNotFoundError,
    StatementNotAllowedError,
    UnknownPoolError,
    WriteNotAllowedError,
)
from liberty.connectors.config import ColumnHint, FilterDep, ParamDef, PoolConfig, QueryDef, SqlConnectorConfig, VisibleWhen
from liberty.connectors.db import PoolRegistry
from liberty.connectors.dictionary import DictionaryEntry, DictionaryFile
from liberty.connectors.sql import SQLConnector


def test_pool_registry_unknown_and_empty_url() -> None:
    pools = PoolRegistry({"blank": PoolConfig(url="   ")})
    with pytest.raises(UnknownPoolError, match="empty url"):
        pools.engine("blank")
    with pytest.raises(UnknownPoolError, match="Unknown pool"):
        pools.engine("nope")


def test_pool_registry_resolves_password() -> None:
    from liberty.crypto import encrypt
    mk = "pool-pw-test-key"
    cfgs = {
        # a separate `password` field — ENC: gets decrypted; URL-special chars are escaped, not mangled
        "enc": PoolConfig(url="postgresql+asyncpg://u@h:5432/db", password=encrypt("p@ss/w:rd", mk)),
        "plain": PoolConfig(url="postgresql+asyncpg://u@h:5432/db", password="p@ss/w:rd"),
        # an ENC: password embedded in the URL is still decrypted (legacy form)
        "url_enc": PoolConfig(url=f"oracle+oracledb://system:{encrypt('hunter2', mk)}@h:1521/?service_name=X"),
        # no password to touch → URL passed through unchanged
        "asis": PoolConfig(url="postgresql+asyncpg://u:plainpw@h:5432/db"),
    }
    reg = PoolRegistry(cfgs, master_key=mk)
    assert reg._resolved_url("enc", cfgs["enc"]).password == "p@ss/w:rd"
    assert reg._resolved_url("plain", cfgs["plain"]).password == "p@ss/w:rd"
    assert reg._resolved_url("url_enc", cfgs["url_enc"]).password == "hunter2"
    u = reg._resolved_url("asis", cfgs["asis"])
    assert u.password == "plainpw" and u.username == "u"
    # a wrong/missing key leaves the ENC: value as-is (logged warning, not a crash)
    bad = PoolRegistry(cfgs, master_key="wrong")
    assert bad._resolved_url("enc", cfgs["enc"]).password == cfgs["enc"].password  # still the ENC:… string


def _connector(pools: PoolRegistry, *queries: QueryDef, max_rows: int = 1000) -> SQLConnector:
    cfg = SqlConnectorConfig(type="sql", pool="test", max_rows=max_rows, queries=list(queries))
    return SQLConnector("db", cfg, pools)


@pytest.mark.asyncio
async def test_schema_placeholder_substitution(tmp_path) -> None:
    from liberty.connectors.base import ConnectorError
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'sch.db'}")
    async with engine.begin() as c:
        await c.execute(text("CREATE TABLE item (id INTEGER PRIMARY KEY)"))
        await c.execute(text("INSERT INTO item (id) VALUES (1),(2)"))
    # SQLite's default schema is "main" → `#SCHEMA.DTA#.item` resolves to `main.item` = `item`.
    pools = PoolRegistry({
        "ok": PoolConfig(url="sqlite://", schemas={"DTA": "main"}),
        "noschemas": PoolConfig(url="sqlite://"),
        "badval": PoolConfig(url="sqlite://", schemas={"X": "bad name"}),  # not a plain identifier
    })
    for n in ("ok", "noschemas", "badval"):
        pools.register_engine(n, engine)
    q = QueryDef(name="q", sql="SELECT id FROM #SCHEMA.DTA#.item ORDER BY id")
    qx = QueryDef(name="qx", sql="SELECT id FROM #SCHEMA.X#.item")

    r = await SQLConnector("db", SqlConnectorConfig(type="sql", pool="ok", queries=[q]), pools).execute("q")
    assert [row["id"] for row in r.rows] == [1, 2]                      # placeholder resolved
    with pytest.raises(ConnectorError, match="no schema mapping for 'DTA'"):
        await SQLConnector("db", SqlConnectorConfig(type="sql", pool="noschemas", queries=[q]), pools).execute("q")
    with pytest.raises(ConnectorError, match="not a plain identifier"):
        await SQLConnector("db", SqlConnectorConfig(type="sql", pool="badval", queries=[qx]), pools).execute("qx")
    # a query with no #SCHEMA placeholders is untouched even when the pool has a `schemas` map
    plain = QueryDef(name="p", sql="SELECT id FROM item ORDER BY id")
    r = await SQLConnector("db", SqlConnectorConfig(type="sql", pool="ok", queries=[plain]), pools).execute("p")
    assert [row["id"] for row in r.rows] == [1, 2]
    await engine.dispose()


def test_apply_dblink_placeholders_unit() -> None:
    from liberty.connectors.base import ConnectorError
    from liberty.connectors.sql import _apply_dblink_placeholders

    def sub(sql, links):
        return _apply_dblink_placeholders(sql, links, connector="c", query="q", pool="p")

    # mapped name → the DB-link suffix appended to the table
    assert sub("SELECT * FROM SY920.F0092#DBLINK.SY#", {"SY": "@ORCLPROD"}) == "SELECT * FROM SY920.F0092@ORCLPROD"
    # domain-qualified link is allowed
    assert sub("F0092#DBLINK.SY#", {"SY": "@ORCLPROD.WORLD"}) == "F0092@ORCLPROD.WORLD"
    # UNMAPPED name → dropped (a pool without DB links runs locally). This is the core requirement.
    assert sub("SELECT * FROM SY920.F0092#DBLINK.SY#", {}) == "SELECT * FROM SY920.F0092"
    # empty value → dropped too
    assert sub("F0092#DBLINK.SY#", {"SY": ""}) == "F0092"
    # bare #DBLINK# uses the "" key
    assert sub("F0092#DBLINK#", {"": "@ORCLPROD"}) == "F0092@ORCLPROD"
    # case-insensitive on the literal and the name
    assert sub("F0092#dblink.sy#", {"SY": "@ORCLPROD"}) == "F0092@ORCLPROD"
    # no placeholder → untouched even when the pool has dblinks
    assert sub("SELECT * FROM item", {"SY": "@ORCLPROD"}) == "SELECT * FROM item"
    # injection guard: a value that isn't a bare @link reference raises
    with pytest.raises(ConnectorError, match="not a bare DB-link reference"):
        sub("F0092#DBLINK.SY#", {"SY": "@ORCLPROD; DROP TABLE x"})
    with pytest.raises(ConnectorError, match="not a bare DB-link reference"):
        sub("F0092#DBLINK.SY#", {"SY": "ORCLPROD"})  # missing the leading @


@pytest.mark.asyncio
async def test_dblink_placeholder_dropped_end_to_end(tmp_path) -> None:
    """A #DBLINK.<NAME># token with no pool mapping is removed, so the same query runs locally."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'dbl.db'}")
    async with engine.begin() as c:
        await c.execute(text("CREATE TABLE item (id INTEGER PRIMARY KEY)"))
        await c.execute(text("INSERT INTO item (id) VALUES (1),(2)"))
    pools = PoolRegistry({"local": PoolConfig(url="sqlite://")})  # no dblinks configured
    pools.register_engine("local", engine)
    assert pools.dblinks("local") == {}
    q = QueryDef(name="q", sql="SELECT id FROM item#DBLINK.SY# ORDER BY id")
    r = await SQLConnector("db", SqlConnectorConfig(type="sql", pool="local", queries=[q]), pools).execute("q")
    assert [row["id"] for row in r.rows] == [1, 2]  # placeholder dropped → ran against local `item`
    await engine.dispose()


@pytest_asyncio.fixture
async def pools(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    async with engine.begin() as conn:
        await conn.execute(text("CREATE TABLE item (id INTEGER PRIMARY KEY, name TEXT, status TEXT)"))
        await conn.execute(
            text("INSERT INTO item (id, name, status) VALUES (1,'a','on'),(2,'b','on'),(3,'c','off')")
        )
    registry = PoolRegistry()
    registry.register_engine("test", engine)
    yield registry
    await engine.dispose()


@pytest.mark.asyncio
async def test_select_returns_rows_and_columns(pools: PoolRegistry) -> None:
    conn = _connector(pools, QueryDef(name="all", sql="SELECT id, name FROM item ORDER BY id"))
    result = await conn.execute("all")
    assert result.statement_type == "SELECT"
    assert [c.name for c in result.columns] == ["id", "name"]
    assert result.rows == [
        {"id": 1, "name": "a"},
        {"id": 2, "name": "b"},
        {"id": 3, "name": "c"},
    ]
    assert result.rowcount == -1
    assert result.row_count == 3
    assert result.truncated is False
    assert "columns" in result.to_dict()


@pytest.mark.asyncio
async def test_column_hints_reorder_label_and_hide(pools: PoolRegistry) -> None:
    conn = _connector(
        pools,
        QueryDef(
            name="all",
            sql="SELECT id, name, status FROM item ORDER BY id"),
    )
    result = await conn.execute("all", column_hints=[
                ColumnHint(name="name", label="Item Name", align="left", wrap=True, card="title", params_of="ID",
                           filter_from=[FilterDep(source="status", column="ST")]),  # cascading dep
                ColumnHint(name="status", hidden=True),
                ColumnHint(name="id", visible_when=VisibleWhen(field="status", value=["on", "off"])),  # conditional
                ColumnHint(name="zzz", label="ignored — not a result column"),
            ])
    # hinted columns first (in hint order), then un-hinted ones in discovery order; the
    # stale `zzz` hint is dropped (a hint never fabricates a column)
    assert [c.name for c in result.columns] == ["name", "status", "id"]
    by_name = {c.name: c for c in result.columns}
    assert by_name["name"].label == "Item Name" and by_name["name"].align == "left"
    assert by_name["name"].filter_from == [{"source": "status", "column": "ST"}]
    assert by_name["status"].hidden is True
    assert by_name["id"].label is None and by_name["id"].hidden is False
    assert by_name["id"].visible_when == [{"field": "status", "value": ["on", "off"]}]  # normalized to a list
    # the hints surface in to_dict() (only when non-default)
    cols = {c["name"]: c for c in result.to_dict()["columns"]}
    assert cols["name"]["label"] == "Item Name" and cols["name"]["align"] == "left" and cols["name"]["wrap"] is True
    assert cols["name"]["card"] == "title" and "card" not in cols["id"]          # its place in a row's card on a phone
    assert cols["name"]["params_of"] == "ID" and "params_of" not in cols["id"]   # a pairs column filled as an endpoint's parameters
    assert cols["name"]["filter_from"] == [{"source": "status", "column": "ST"}]
    assert cols["status"]["hidden"] is True
    assert cols["id"]["visible_when"] == [{"field": "status", "value": ["on", "off"]}]
    assert "label" not in cols["id"] and "hidden" not in cols["id"] and "filter_from" not in cols["id"] and "wrap" not in cols["id"]
    # rows are unaffected — every column's data is still present
    assert result.rows[0] == {"id": 1, "name": "a", "status": "on"}
    # Phase 3 — column hints left ``QueryDef``; describe() no longer surfaces them. The hints
    # ride through ``execute(column_hints=…)``, and the read-result wire payload above already
    # verifies the resolved columns. The screens API ships ``Screen.columns`` on its own route.
    qd = next(q for q in conn.describe()["queries"] if q["name"] == "all")
    assert "columns" not in qd


@pytest.mark.asyncio
async def test_column_hints_resolve_from_dictionary(pools: PoolRegistry) -> None:
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(default_language="en", entries={
        "name": DictionaryEntry(label="Item Name", format="text", l={"fr": "Nom"}),  # shared / common
        "status": DictionaryEntry(label="Status", format="boolean"),
    }, connectors={
        # the "db" connector has its own `name` entry (entry-level — wins outright, not a field merge);
        # it has no `status` entry → that one falls back to the shared one
        "db": DictionarySection(entries={"name": DictionaryEntry(label="DB Item Name", format="text", l={"fr": "Article DB"})}),
    })
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[QueryDef(
        name="all", sql="SELECT id, name, status FROM item ORDER BY id")])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    cols = {c.name: c for c in (await conn.execute("all", column_hints=[ColumnHint(name="name"), ColumnHint(name="status", dd="status", hidden=True), ColumnHint(name="id", label="ID")])).columns}  # default language
    assert cols["name"].label == "DB Item Name" and cols["name"].format == "text"  # the [connectors.db] entry
    assert cols["status"].label == "Status" and cols["status"].hidden is True and cols["status"].format == "boolean"  # shared
    assert cols["id"].label == "ID" and cols["id"].format is None  # inline label, no dict entry → no format
    cols = {c.name: c for c in (await conn.execute("all", language="fr", column_hints=[ColumnHint(name="name"), ColumnHint(name="status", dd="status", hidden=True), ColumnHint(name="id", label="ID")])).columns}
    assert cols["name"].label == "Article DB"  # the [connectors.db] translation
    assert cols["status"].label == "Status"    # no fr translation → default label
    # Phase 3 — describe() no longer surfaces column hints (they live on Screen). The wire
    # payload above already verifies resolution from the dictionary in both languages.
    qd = next(q for q in conn.describe()["queries"] if q["name"] == "all")
    assert "columns" not in qd


@pytest.mark.asyncio
async def test_column_hints_attach_display_rule(pools: PoolRegistry) -> None:
    # The dictionary's entries can carry a display rule (BOOLEAN / ENUM / LOOKUP — v1's dd_rules).
    # The SQL connector resolves it at result time and emits it as Column.rule for the frontend.
    from liberty.connectors.dictionary import (
        DictionaryEntry, DictionaryFile, DictionarySection, EnumDef, EnumValue, LookupDef,
    )
    d = DictionaryFile(connectors={"db": DictionarySection(
        entries={
            "status": DictionaryEntry(label="Status", format="boolean", rules="BOOLEAN", rules_values="on"),
            "kind": DictionaryEntry(label="Kind", rules="ENUM", rules_values="1"),
            "owner": DictionaryEntry(label="Owner", rules="LOOKUP", rules_values="users"),
            "password": DictionaryEntry(label="Password", rules="PASSWORD"),  # form-layer → no display rule
        },
        enums={"1": EnumDef(values=[EnumValue(value="A", label="Active", l={"fr": "Actif"}),
                                    EnumValue(value="I", label="Inactive")])},
        lookups={"users": LookupDef(query="users_get", value="USR_ID", label="USR_NAME")},
    )})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[QueryDef(
        name="q", sql="SELECT id, status, status AS kind, status AS owner, status AS password FROM item ORDER BY id")])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    cols = {c.name: c for c in (await conn.execute("q", language="fr", column_hints=[ColumnHint(name="status"), ColumnHint(name="kind"), ColumnHint(name="owner"), ColumnHint(name="password")])).columns}
    assert cols["status"].rule == {"kind": "boolean", "true_value": "on"}
    assert cols["kind"].rule == {
        "kind": "enum",
        "values": [{"value": "A", "label": "Actif"}, {"value": "I", "label": "Inactive"}],  # fr falls back per-value
    }
    assert cols["owner"].rule == {
        "kind": "lookup", "connector": "db", "query": "users_get", "value": "USR_ID", "label": "USR_NAME",
    }
    assert cols["password"].rule is None  # PASSWORD is a form-layer rule — not a display transform
    # the resolved rule rides along in to_dict() (so the frontend gets it via /api/sql/...)
    cols_d = {c["name"]: c for c in (await conn.execute("q", column_hints=[ColumnHint(name="status"), ColumnHint(name="kind"), ColumnHint(name="owner"), ColumnHint(name="password")])).to_dict()["columns"]}
    assert cols_d["status"]["rule"]["kind"] == "boolean"
    assert "rule" not in cols_d["password"]  # no rule → no key emitted


@pytest.mark.asyncio
async def test_column_hint_rules_override_wins_over_dictionary(pools: PoolRegistry) -> None:
    """A column hint's own ``rules`` override wins over the dictionary entry's rule. The bug:
    APPS_ID is a global LOOKUP in the dictionary, but a screen that CREATES the row overrides the
    column to SEQUENCE — yet the grid kept rendering the LOOKUP. SEQUENCE resolves to no display
    rule (it's insert-time), so the grid should show the raw value, not a lookup label."""
    from liberty.connectors.dictionary import DictionaryEntry, DictionaryFile, DictionarySection, LookupDef
    d = DictionaryFile(connectors={"db": DictionarySection(
        entries={"id": DictionaryEntry(label="App", rules="LOOKUP", rules_values="apps")},
        lookups={"apps": LookupDef(query="all", value="id", label="name")},
    )})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[QueryDef(name="all", sql="SELECT id, name FROM item ORDER BY id")])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    # No override → the dictionary's LOOKUP rule applies.
    base = {c.name: c for c in (await conn.execute("all", column_hints=[ColumnHint(name="id"), ColumnHint(name="name")])).columns}
    assert base["id"].rule and base["id"].rule["kind"] == "lookup"
    # Column overrides rules → SEQUENCE: the LOOKUP must NOT win — SEQUENCE has no display rule.
    over = {c.name: c for c in (await conn.execute("all", column_hints=[
        ColumnHint(name="id", rules="SEQUENCE", rules_values="seq_app"), ColumnHint(name="name"),
    ])).columns}
    assert over["id"].rule is None


@pytest.mark.asyncio
async def test_sequence_param_bind_narrows_by_sibling_column(pools: PoolRegistry) -> None:
    """A SEQUENCE column's ``lookup_param_binds`` binds the sequence query's :param from a sibling
    column even when the param NAME differs (f0093's 'next id for a role' → ``:R`` from the ROLE
    column). Without the bind the param is NULL and the sequence ignores the narrowing → returns 1."""
    from liberty.connectors.config import ParamBind
    from liberty.connectors.dictionary import DictionaryEntry, DictionaryFile, DictionarySection, SequenceDef
    engine = pools.engine("test")
    async with engine.begin() as c:
        await c.execute(text("CREATE TABLE counter (env TEXT, role TEXT, num INTEGER)"))
        await c.execute(text("INSERT INTO counter VALUES ('e1','r1',5),('e1','r2',9)"))
    d = DictionaryFile(connectors={"db": DictionarySection(
        entries={"NUM": DictionaryEntry(rules="SEQUENCE", rules_values="seq_role")},
        sequences={"seq_role": SequenceDef(query="next_num_for_role")},
    )})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="ins", writable=True, sql="INSERT INTO counter (env, role, num) VALUES (:ENV, :ROLE, :NUM)"),
        QueryDef(name="next_num_for_role", sql="SELECT COALESCE(MAX(num), 0) + 1 AS n FROM counter WHERE role = :R"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    base = [ColumnHint(name="ENV"), ColumnHint(name="ROLE"), ColumnHint(name="NUM", dd="NUM")]
    bound_hints = [*base[:2], ColumnHint(name="NUM", dd="NUM", lookup_param_binds=[ParamBind(param="R", source="ROLE")])]

    res = await conn.execute("ins", {"ENV": "e1", "ROLE": "r2", "NUM": 0}, column_hints=bound_hints)
    assert res.bound_params.get("NUM") == 10   # MAX(num where role='r2')=9 → 10; the bind passed r2 to :R

    # Without the bind, :R stays NULL → WHERE role=NULL matches nothing → next num = 1.
    res2 = await conn.execute("ins", {"ENV": "e1", "ROLE": "r1", "NUM": 0}, column_hints=base)
    assert res2.bound_params.get("NUM") == 1


@pytest.mark.asyncio
async def test_sequence_group_by_filtered_by_param_and_hint_override(pools: PoolRegistry) -> None:
    """f0093's exact shape: the rule is on the COLUMN HINT (the dictionary entry carries no rule), and
    the sequence query has NO ``:param`` — it ``GROUP BY``s and returns every role's max+1. The param
    bind doubles as a result-row FILTER (like a lookup), so the current row's role is picked. Without
    the fixes the sequence wouldn't fire (hint-only rule) or would return the wrong group's value."""
    from liberty.connectors.config import ParamBind
    from liberty.connectors.dictionary import DictionaryEntry, DictionaryFile, DictionarySection
    engine = pools.engine("test")
    async with engine.begin() as c:
        await c.execute(text("CREATE TABLE f0093 (lluser TEXT, llseq INTEGER)"))
        await c.execute(text("INSERT INTO f0093 VALUES ('r1',5),('r1',7),('r2',9),('r2',3)"))
    d = DictionaryFile(connectors={"db": DictionarySection(
        entries={"SEQ": DictionaryEntry(label="Seq", format="number")},  # no rule — like the real SEQ entry
    )})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="ins", writable=True, sql="INSERT INTO f0093 (lluser, llseq) VALUES (:LLUSER, :LLSEQ)"),
        QueryDef(name="get_seq", sql="SELECT COALESCE(MAX(LLSEQ), 0) + 1 AS SEQ_VALUE, LLUSER FROM f0093 GROUP BY LLUSER"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    hints = [ColumnHint(name="LLUSER"),
             ColumnHint(name="LLSEQ", dd="SEQ", rules="SEQUENCE", rules_values="get_seq",
                        lookup_param_binds=[ParamBind(param="LLUSER", source="LLUSER")])]
    res = await conn.execute("ins", {"LLUSER": "r2", "LLSEQ": 0}, column_hints=hints)
    assert res.bound_params.get("LLSEQ") == 10   # MAX(llseq where lluser='r2')=9 → 10, the r2 group
    res1 = await conn.execute("ins", {"LLUSER": "r1", "LLSEQ": 0}, column_hints=hints)
    assert res1.bound_params.get("LLSEQ") == 8    # r1's max is 7 → 8 — proves the per-role filter
    # A brand-new role has no GROUP BY row → no records yet → the FIRST id is 1 (not 0/NULL).
    new = await conn.execute("ins", {"LLUSER": "rNEW", "LLSEQ": 0}, column_hints=hints)
    assert new.bound_params.get("LLSEQ") == 1


@pytest.mark.asyncio
async def test_column_hints_match_case_insensitively(pools: PoolRegistry) -> None:
    # The database may report column names in a different case than the hints use
    # (Postgres folds unquoted identifiers to lowercase; v1's migrated col_target/dd are
    # uppercase) — hints still match, and the emitted column keeps the *discovered* case
    # so it lines up with the row dict's keys.
    conn = _connector(
        pools,
        QueryDef(
            name="all",
            sql='SELECT id AS "ID", name AS "Name", status AS "STATUS" FROM item ORDER BY id'),
    )
    result = await conn.execute("all", column_hints=[
                ColumnHint(name="name", label="Item Name"),
                ColumnHint(name="ID", label="Identifier"),       # hint upper, result upper — fine
                ColumnHint(name="status", hidden=True),          # hint lower, result "STATUS"
            ])
    assert [c.name for c in result.columns] == ["Name", "ID", "STATUS"]   # discovered case, hint order
    by = {c.name: c for c in result.columns}
    assert by["Name"].label == "Item Name"
    assert by["ID"].label == "Identifier"
    assert by["STATUS"].hidden is True
    assert result.rows[0] == {"ID": 1, "Name": "a", "STATUS": "on"}        # row keys = discovered case


@pytest.mark.asyncio
async def test_named_params_and_missing_param_binds_null(pools: PoolRegistry) -> None:
    conn = _connector(
        pools,
        QueryDef(
            name="filtered",
            sql="SELECT id FROM item WHERE (:status IS NULL OR status = :status) ORDER BY id",
            params=[ParamDef(name="status")]),
    )
    assert [r["id"] for r in (await conn.execute("filtered", {"status": "on"})).rows] == [1, 2]
    # No param supplied → :status bound to SQL NULL → filter is a no-op.
    assert [r["id"] for r in (await conn.execute("filtered")).rows] == [1, 2, 3]


@pytest.mark.asyncio
async def test_the_pool_bind_is_the_servers(pools: PoolRegistry) -> None:
    """``:LIBERTY_POOL`` = the environment picked ('' for the main database); what the caller sends for it is ignored."""
    from liberty.connectors.api import current_pool

    conn = _connector(pools, QueryDef(name="where", sql="SELECT :LIBERTY_POOL AS env FROM item WHERE id = 1"))
    assert (await conn.execute("where", {"LIBERTY_POOL": "forged"})).rows[0]["env"] == ""
    token = current_pool.set("jde_test")
    try:
        assert (await conn.execute("where", {"liberty_pool": "forged"})).rows[0]["env"] == "jde_test"
    finally:
        current_pool.reset(token)


@pytest.mark.asyncio
async def test_param_default_applied(pools: PoolRegistry) -> None:
    conn = _connector(
        pools,
        QueryDef(
            name="def",
            sql="SELECT id FROM item WHERE status = :status ORDER BY id",
            params=[ParamDef(name="status", default="off")]),
    )
    assert [r["id"] for r in (await conn.execute("def")).rows] == [3]


@pytest.mark.asyncio
async def test_max_rows_truncation(pools: PoolRegistry) -> None:
    conn = _connector(pools, QueryDef(name="all", sql="SELECT id FROM item ORDER BY id"), max_rows=2)
    result = await conn.execute("all", column_hints=[
                ColumnHint(name="name", label="Item Name"),
                ColumnHint(name="ID", label="Identifier"),       # hint upper, result upper — fine
                ColumnHint(name="status", hidden=True),          # hint lower, result "STATUS"
            ])
    assert len(result.rows) == 2
    assert result.truncated is True


@pytest.mark.asyncio
async def test_row_cap_precedence(pools: PoolRegistry) -> None:
    # connector leaves max_rows unset → its effective default falls back to the pool's (passed here as 1)
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="all", sql="SELECT id FROM item ORDER BY id"),
        QueryDef(name="cap2", sql="SELECT id FROM item ORDER BY id"),  # per-query override
    ])
    conn = SQLConnector("db", cfg, pools, pool_max_rows=1)
    r = await conn.execute("all", column_hints=[
                ColumnHint(name="name", label="Item Name"),
                ColumnHint(name="ID", label="Identifier"),       # hint upper, result upper — fine
                ColumnHint(name="status", hidden=True),          # hint lower, result "STATUS"
            ])
    assert len(r.rows) == 1 and r.truncated is True            # pool default (1)
    r = await conn.execute("cap2", screen_max_rows=2)
    assert len(r.rows) == 2 and r.truncated is True            # query's max_rows (2)
    r = await conn.execute("all", max_rows=3, column_hints=[
                ColumnHint(name="name", label="Item Name"),
                ColumnHint(name="ID", label="Identifier"),       # hint upper, result upper — fine
                ColumnHint(name="status", hidden=True),          # hint lower, result "STATUS"
            ])
    assert len(r.rows) == 3 and r.truncated is False           # per-request override (3) — all rows
    r = await conn.execute("all", max_rows=10_000_000, column_hints=[
                ColumnHint(name="name", label="Item Name"),
                ColumnHint(name="ID", label="Identifier"),       # hint upper, result upper — fine
                ColumnHint(name="status", hidden=True),          # hint lower, result "STATUS"
            ])
    assert len(r.rows) == 3                                     # clamped to HARD_MAX_ROWS, but only 3 rows exist


@pytest.mark.asyncio
async def test_write_requires_writable(pools: PoolRegistry) -> None:
    conn = _connector(pools, QueryDef(name="ins", sql="INSERT INTO item (id, name) VALUES (9, 'z')"))
    with pytest.raises(WriteNotAllowedError):
        await conn.execute("ins")


@pytest.mark.asyncio
async def test_write_when_writable(pools: PoolRegistry) -> None:
    conn = _connector(
        pools,
        QueryDef(name="ins", sql="INSERT INTO item (id, name) VALUES (:id, :name)", writable=True),
        QueryDef(name="count", sql="SELECT COUNT(*) AS n FROM item"),
    )
    result = await conn.execute("ins", {"id": 9, "name": "z"})
    assert result.statement_type == "INSERT"
    assert result.rowcount == 1
    assert (await conn.execute("count")).rows == [{"n": 4}]


def test_pad_char_binds_right_justifies_flagged_columns() -> None:
    """A column in ``justify_map`` is RIGHT-justified (left-padded) to its CHAR width — both the SET
    value and the ``_ORIGINAL`` WHERE bind — so a JDE right-adjusted code matches the stored value.
    Unflagged columns keep the default LEFT-justify (right-pad)."""
    from liberty.connectors.sql import _pad_char_binds
    col_types = {"KY": {"kind": "char_fixed", "length": 10}, "DESCR": {"kind": "char_fixed", "length": 5}}
    out = _pad_char_binds(
        {"KY": "DMY", "KY_ORIGINAL": "DMY", "DESCR": "hi"}, col_types, justify_map={"KY": " "},
    )
    assert out["KY"] == "       DMY"          # right-justified to width 10
    assert out["KY_ORIGINAL"] == "       DMY"  # WHERE bind padded the same way → matches the stored key
    assert out["DESCR"] == "hi   "             # no justify rule → left-justified (right-padded)


def test_pad_char_binds_zero_fill_and_blank_guard() -> None:
    from liberty.connectors.sql import _pad_char_binds
    col_types = {"NUM": {"kind": "char_fixed", "length": 5}}
    assert _pad_char_binds({"NUM": "42"}, col_types, justify_map={"NUM": "0"})["NUM"] == "00042"
    # A blank value is never zero-filled — it stays the NULL/space sentinel, not "0000 ".
    assert _pad_char_binds({"NUM": " "}, col_types, justify_map={"NUM": "0"})["NUM"] == "     "


def test_build_justify_map_hint_overrides_dictionary() -> None:
    """The dictionary entry's ``justify`` is the default; a column hint overrides it — ``left`` forces
    left even when the data item is dictionary-right-adjust (KY in F0005 vs trimmed elsewhere)."""
    from liberty.connectors.sql import _build_justify_map
    d = DictionaryFile(entries={"KY": DictionaryEntry(justify="right_blank")})
    hints = [
        ColumnHint(name="DRKY", dd="KY"),                       # inherits dict → right_blank
        ColumnHint(name="OTHERKY", dd="KY", justify="left"),    # forces left → absent from the map
        ColumnHint(name="ZCOL", dd="KY", justify="right_zero"),  # hint wins → zero fill
        ColumnHint(name="PLAIN", dd="NOPE"),                    # no entry → left
    ]
    assert _build_justify_map(hints, d, scope="x") == {"DRKY": " ", "ZCOL": "0"}


def test_apply_dynamic_justify_from_sibling_data_item() -> None:
    """A generic value column (justify_from) right-justifies to the WIDTH of the data item named in a
    sibling column, per row — F00950 FSFRDV/FSTHDV ← FSDTAI. The _ORIGINAL bind follows the same item
    (so the WHERE matches), and a non-right-adjust item leaves the value untouched (left-justified)."""
    from liberty.connectors.sql import _apply_dynamic_justify
    d = DictionaryFile(entries={
        "MCU": DictionaryEntry(justify="right_blank", size=12),
        "AN8": DictionaryEntry(size=8),  # no justify → left
    })
    hints = [ColumnHint(name="FSFRDV", justify_from="FSDTAI"), ColumnHint(name="FSTHDV", justify_from="FSDTAI")]
    # Row keyed on an MCU data item → FSFRDV / FSTHDV right-justified to 12.
    out = _apply_dynamic_justify(
        {"FSDTAI": "MCU", "FSDTAI_ORIGINAL": "MCU", "FSFRDV": "12345", "FSFRDV_ORIGINAL": "12345", "FSTHDV": "99"},
        hints, d, scope="x",
    )
    assert out["FSFRDV"] == "       12345"          # rjust to MCU's size (12)
    assert out["FSFRDV_ORIGINAL"] == "       12345"  # WHERE bind padded the same way
    assert out["FSTHDV"] == "          99"
    # A left-justified data item (AN8) leaves the value alone.
    out2 = _apply_dynamic_justify({"FSDTAI": "AN8", "FSFRDV": "P01012"}, hints, d, scope="x")
    assert out2["FSFRDV"] == "P01012"


@pytest.mark.asyncio
async def test_dry_run_executes_then_rolls_back(pools: PoolRegistry) -> None:
    """``execute(dry_run=True)`` runs the write (rowcount is real) but rolls the transaction back —
    the Excel-import validator relies on this to try each row against the DB without mutating it."""
    conn = _connector(
        pools,
        QueryDef(name="ins", sql="INSERT INTO item (id, name) VALUES (:id, :name)", writable=True),
        QueryDef(name="count", sql="SELECT COUNT(*) AS n FROM item"),
    )
    before = (await conn.execute("count")).rows
    result = await conn.execute("ins", {"id": 9, "name": "z"}, dry_run=True)
    assert result.statement_type == "INSERT"
    assert result.rowcount == 1                       # the INSERT really executed…
    assert (await conn.execute("count")).rows == before  # …but left no row behind


@pytest.mark.asyncio
async def test_dry_run_surfaces_db_error(pools: PoolRegistry) -> None:
    """A dry-run that violates a constraint raises the SAME DB error a real write would — that's how
    the import validator reports a bad row instead of silently swallowing it."""
    conn = _connector(
        pools,
        QueryDef(name="ins", sql="INSERT INTO item (id, name) VALUES (:id, :name)", writable=True),
    )
    with pytest.raises(SQLAlchemyError):
        await conn.execute("ins", {"id": 1, "name": "dup"}, dry_run=True)  # id=1 already exists (PK clash)


@pytest.mark.asyncio
async def test_audit_mirrors_writes_into_aud_table(pools: PoolRegistry) -> None:
    """A writable query with ``audit = "AUD_<table>"`` set mirrors each write into the named
    table — same transaction (a failing mirror rolls back the main write too), capturing the
    bound row's UPPERCASE params + ``AUD_ACTION`` / ``AUD_USER`` / ``AUD_DATE``. ``_ORIGINAL``
    keys (the rebound WHERE for `_put`s) are skipped on the audit row — they're context for
    finding the row to update, not the row's data."""
    # The audit target — operator-provided in real deployments; here we create it inline. SQLite
    # preserves DDL case in result keys, so we use lowercase to match the existing `item` fixture
    # (Postgres / Oracle would fold unquoted identifiers their own way; this test is environment-
    # agnostic because the assertions use lowercase end-user keys).
    async with pools.engine("test").begin() as c:
        await c.execute(text(
            "CREATE TABLE aud_item ("
            "id INTEGER, name TEXT, status TEXT, aud_action TEXT, aud_user TEXT, aud_date TIMESTAMP)"
        ))

    conn = _connector(
        pools,
        QueryDef(name="ins", writable=True, sql="INSERT INTO item (id, name, status) VALUES (:ID, :NAME, :STATUS)"),
        QueryDef(name="upd", writable=True, sql="UPDATE item SET name = :NAME WHERE id = :ID_ORIGINAL"),
        QueryDef(name="aud_all", sql="SELECT * FROM aud_item ORDER BY rowid"),
    )

    # INSERT — full row in params (uppercase, matching the migrated _post convention).
    r = await conn.execute("ins", {"ID": 100, "NAME": "alpha", "STATUS": "on"}, user="bob", audit_table="aud_item")
    assert r.statement_type == "INSERT" and r.rowcount == 1

    # UPDATE — new value for NAME, plus :ID_ORIGINAL to find the row (the v2 _put convention).
    # The audit row should record the *new* values (NAME) and skip the _ORIGINAL key.
    r = await conn.execute("upd", {"NAME": "alpha-2", "ID_ORIGINAL": 100}, user="alice", audit_table="aud_item")
    assert r.statement_type == "UPDATE" and r.rowcount == 1

    aud = await conn.execute("aud_all")
    rows = aud.rows
    assert len(rows) == 2
    # INSERT audit row — all bound columns logged, action + user threaded through.
    assert rows[0]["aud_action"] == "INSERT" and rows[0]["aud_user"] == "bob"
    assert rows[0]["id"] == 100 and rows[0]["name"] == "alpha" and rows[0]["status"] == "on"
    assert rows[0]["aud_date"] is not None
    # UPDATE audit row — the new NAME, and the key the statement found the row by (``WHERE id =
    # :ID_ORIGINAL`` → id): the statement says which column each bind fills.
    assert rows[1]["aud_action"] == "UPDATE" and rows[1]["aud_user"] == "alice"
    assert rows[1]["name"] == "alpha-2" and rows[1]["id"] == 100


@pytest.mark.asyncio
async def test_audit_auto_creates_missing_aud_table(pools: PoolRegistry) -> None:
    """v1 parity: an audit table that doesn't exist yet is **auto-created** from the source
    table's schema on the first write. v1's ``tbl_audit = 'Y'`` flag never required the
    operator to pre-create the AUD_<table>; the framework did it lazily. v2 keeps the same
    contract — without this, every migrated screen with ``audit`` set would fail its first
    INSERT until the operator manually ran DDL.

    The auto-create copies the source columns via ``CREATE TABLE … AS SELECT * FROM <source>
    WHERE 1=0`` and appends three audit columns (``AUD_ACTION`` / ``AUD_USER`` / ``AUD_DATE``).
    Verified once per (pool, audit-table) per process — a process cache skips the probe on
    subsequent writes."""
    from liberty.connectors.sql import reset_audit_table_cache
    reset_audit_table_cache()
    async with pools.engine("test").begin() as c:
        # Make sure the audit table really doesn't exist beforehand.
        await c.execute(text("DROP TABLE IF EXISTS aud_item_auto"))
    conn = _connector(
        pools,
        QueryDef(name="ins", writable=True, sql="INSERT INTO item (id, name, status) VALUES (:ID, :NAME, :STATUS)"),
    )
    # First write triggers the auto-create + the audit INSERT — must succeed end-to-end.
    r = await conn.execute("ins", {"ID": 500, "NAME": "first", "STATUS": "on"}, user="bob", audit_table="aud_item_auto")
    assert r.rowcount == 1
    # The audit table now exists with the source columns + the three AUD_ columns; the row
    # landed. The auto-create's ``CAST(NULL AS …) AS AUD_ACTION`` aliases keep their *uppercase*
    # case on SQLite (Postgres would fold to lowercase). We assert via lowercase aliases in the
    # SELECT to be dialect-portable.
    async with pools.engine("test").connect() as c:
        rows = (await c.execute(text(
            "SELECT id, name, status, AUD_ACTION AS aud_action, AUD_USER AS aud_user, "
            "AUD_DATE AS aud_date FROM aud_item_auto"
        ))).mappings().all()
    assert len(rows) == 1
    row = rows[0]
    assert row["id"] == 500 and row["name"] == "first" and row["status"] == "on"
    assert row["aud_action"] == "INSERT" and row["aud_user"] == "bob" and row["aud_date"] is not None
    # Second write skips the probe (cache hit) — still lands cleanly.
    await conn.execute("ins", {"ID": 501, "NAME": "second", "STATUS": "off"}, user="alice", audit_table="aud_item_auto")
    async with pools.engine("test").connect() as c:
        rows = (await c.execute(text("SELECT id FROM aud_item_auto ORDER BY id"))).mappings().all()
    assert [r["id"] for r in rows] == [500, 501]


@pytest.mark.asyncio
async def test_audit_date_is_naive_for_tz_naive_columns(pools: PoolRegistry) -> None:
    """Regression — the ``AUD_DATE`` bind must be a **naive** datetime (local server time).
    The auto-create DDL emits ``CAST(NULL AS TIMESTAMP) AS AUD_DATE`` (TIMESTAMP without time
    zone on Postgres); a tz-aware ``now`` against that column trips asyncpg with
    ``can't subtract offset-naive and offset-aware datetimes`` and rolls the *entire*
    audited write back — main statement + auto-create + audit INSERT all gone, leaving the
    operator with no audit table created and the same error on retry. Matches the same
    naive local-time convention SYSDATE uses in ``_apply_form_rules``."""
    from datetime import datetime as dt
    from liberty.connectors.sql import reset_audit_table_cache
    reset_audit_table_cache()
    async with pools.engine("test").begin() as c:
        await c.execute(text("DROP TABLE IF EXISTS aud_tz_test"))
    conn = _connector(
        pools,
        QueryDef(name="ins", writable=True, sql="INSERT INTO item (id, name) VALUES (:ID, :NAME)"),
    )
    await conn.execute("ins", {"ID": 800, "NAME": "tz-check"}, user="x", audit_table="aud_tz_test")
    async with pools.engine("test").connect() as c:
        rows = (await c.execute(text("SELECT AUD_DATE AS aud_date FROM aud_tz_test"))).mappings().all()
    assert len(rows) == 1
    audit_date = rows[0]["aud_date"]
    # SQLite stores datetimes as ISO strings — convert + assert naivety. On Postgres /
    # Oracle the driver returns a Python datetime directly.
    if isinstance(audit_date, str):
        audit_date = dt.fromisoformat(audit_date)
    assert isinstance(audit_date, dt)
    assert audit_date.tzinfo is None, (
        f"AUD_DATE bind must be tz-naive (matches TIMESTAMP column); got tzinfo={audit_date.tzinfo!r} — "
        "asyncpg will reject this against a TIMESTAMP WITHOUT TIME ZONE column"
    )


@pytest.mark.asyncio
async def test_audit_probe_uses_metadata_table_not_select_against_missing_table(pools: PoolRegistry) -> None:
    """Regression — the existence probe must use a metadata table (``information_schema`` /
    ``all_tables`` / ``sqlite_master``), not ``SELECT 1 FROM <audit>``. On Postgres a SELECT
    against a non-existent relation **aborts the entire transaction** (asyncpg's
    ``InFailedSQLTransactionError`` — "current transaction is aborted, commands ignored
    until end of transaction block"); the subsequent ``CREATE TABLE`` then fails and the
    whole audited write rolls back, defeating the lazy auto-create.

    The metadata-table probe returns zero rows on a miss without poisoning the transaction.

    We can't easily reproduce the transaction-poison behaviour on SQLite (it doesn't enforce
    it), but we *can* assert the probe's SQL shape — when the audit table doesn't exist, the
    next operation in the transaction must still succeed. This catches a future regression
    that reintroduces a ``SELECT 1 FROM <audit>`` probe."""
    from liberty.connectors.sql import reset_audit_table_cache
    reset_audit_table_cache()
    async with pools.engine("test").begin() as c:
        await c.execute(text("DROP TABLE IF EXISTS aud_for_probe_test"))
    conn = _connector(
        pools,
        QueryDef(name="ins", writable=True, sql="INSERT INTO item (id, name, status) VALUES (:ID, :NAME, :STATUS)"),
    )
    # First write — probes the metadata, creates the audit table, runs main + audit INSERT.
    # On Postgres the SELECT-on-missing-table approach would have aborted the txn here, the
    # CREATE TABLE would fail with "current transaction is aborted", and the whole audit
    # path would roll back. Asserting the probe-then-create-then-insert succeeds end-to-end
    # locks in the metadata-table behaviour.
    r = await conn.execute("ins", {"ID": 700, "NAME": "probe-test", "STATUS": "on"}, user="x", audit_table="aud_for_probe_test")
    assert r.rowcount == 1
    async with pools.engine("test").connect() as c:
        rows = (await c.execute(text("SELECT id FROM aud_for_probe_test"))).mappings().all()
    assert [r["id"] for r in rows] == [700]


@pytest.mark.asyncio
async def test_audit_skips_a_value_with_no_column(pools: PoolRegistry, caplog: pytest.LogCaptureFixture) -> None:
    """Schema drift — the source table grew columns the audit table lacks: the save goes through,
    the audit row records the columns it has, and each value with no column is skipped with ONE
    warning per (query, bind) — never a failed save because of a column."""
    from liberty.connectors.sql import reset_audit_table_cache
    reset_audit_table_cache()
    async with pools.engine("test").begin() as c:
        await c.execute(text("DROP TABLE IF EXISTS aud_wrong_shape"))
        await c.execute(text(
            "CREATE TABLE aud_wrong_shape (id INTEGER, aud_action TEXT, aud_user TEXT, aud_date TIMESTAMP)"
        ))
    conn = _connector(
        pools,
        QueryDef(name="ins", writable=True, sql="INSERT INTO item (id, name, status) VALUES (:ID, :NAME, :STATUS)"),
        QueryDef(name="count", sql="SELECT COUNT(*) AS n FROM item"),
    )
    before = (await conn.execute("count")).rows[0]["n"]
    with caplog.at_level("WARNING", logger="liberty.connectors.sql"):
        await conn.execute("ins", {"ID": 600, "NAME": "z", "STATUS": "on"}, user="x", audit_table="aud_wrong_shape")
        await conn.execute("ins", {"ID": 601, "NAME": "y", "STATUS": "on"}, user="x", audit_table="aud_wrong_shape")
    assert (await conn.execute("count")).rows[0]["n"] == before + 2
    async with pools.engine("test").connect() as c:
        rows = (await c.execute(text("SELECT id, aud_action FROM aud_wrong_shape ORDER BY id"))).mappings().all()
    assert [(r["id"], r["aud_action"]) for r in rows] == [(600, "INSERT"), (601, "INSERT")]
    skipped = [r.getMessage() for r in caplog.records if "it is not recorded" in r.getMessage()]
    assert len(skipped) == 2 and any(":NAME" in m for m in skipped) and any(":STATUS" in m for m in skipped)


@pytest.mark.asyncio
async def test_audit_failure_rolls_back_the_main_write(pools: PoolRegistry) -> None:
    """An audit table that cannot say who and when (no ``AUD_USER``) is misconfigured: the audit
    INSERT fails and, in the same transaction, the main write rolls back with it — loud rather
    than silently dropped, so an operator notices their AUD table needs fixing.

    (A *missing* audit table is auto-created by :meth:`_ensure_audit_table`; a data column the
    audit table lacks is skipped — see the test above.)"""
    from liberty.connectors.sql import reset_audit_table_cache
    reset_audit_table_cache()
    async with pools.engine("test").begin() as c:
        await c.execute(text("DROP TABLE IF EXISTS aud_no_user"))
        await c.execute(text("CREATE TABLE aud_no_user (id INTEGER, aud_action TEXT, aud_date TIMESTAMP)"))
    conn = _connector(
        pools,
        QueryDef(name="ins", writable=True, sql="INSERT INTO item (id, name, status) VALUES (:ID, :NAME, :STATUS)"),
        QueryDef(name="count", sql="SELECT COUNT(*) AS n FROM item"),
    )
    before = (await conn.execute("count")).rows[0]["n"]
    with pytest.raises(Exception):  # the audit INSERT names AUD_USER, which the audit table doesn't have
        await conn.execute("ins", {"ID": 600, "NAME": "z", "STATUS": "on"}, user="x", audit_table="aud_no_user")
    assert (await conn.execute("count")).rows[0]["n"] == before  # the main write rolled back too


@pytest.mark.asyncio
async def test_audit_anonymous_when_no_user(pools: PoolRegistry) -> None:
    """``execute()`` without a ``user`` (an unauthenticated path / internal call) records
    ``"anonymous"`` on ``AUD_USER`` — the column is never NULL."""
    async with pools.engine("test").begin() as c:
        await c.execute(text("CREATE TABLE aud_item2 (id INTEGER, aud_action TEXT, aud_user TEXT, aud_date TIMESTAMP)"))
    conn = _connector(
        pools,
        QueryDef(name="ins", writable=True, sql="INSERT INTO item (id) VALUES (:ID)"),
        QueryDef(name="all", sql="SELECT aud_user FROM aud_item2"),
    )
    await conn.execute("ins", {"ID": 7}, audit_table="aud_item2")  # no user kwarg
    assert (await conn.execute("all", column_hints=[
                ColumnHint(name="name", label="Item Name"),
                ColumnHint(name="ID", label="Identifier"),       # hint upper, result upper — fine
                ColumnHint(name="status", hidden=True),          # hint lower, result "STATUS"
            ])).rows == [{"aud_user": "anonymous"}]


def test_audit_shape_reads_which_column_each_bind_fills() -> None:
    """The audit's statement reader: plain ``:BIND`` values map to their column — qualified, quoted,
    any case, on several lines with comments; an expression is not a bind; a shape it does not know
    answers None (the caller falls back to "a bind fills the column of its name")."""
    from liberty.connectors.sqltext import _audit_column_binds, _audit_shape, _split_table_name

    up = _audit_shape(
        "update nomadoc.ticket t\n"
        "   set t.type = :TICKET_TYPE, -- the kind\n"
        '       "Title" = :TITLE, updated_at = now(), note = :A || :B, n = :N::int\n'
        " where t.id = :TICKET_ID_ORIGINAL and :ACCOUNT_ID_ORIGINAL = account_id\n"
        " returning id"
    )
    assert up is not None and up.kind == "UPDATE" and up.table == "nomadoc.ticket" and up.alias == "t"
    assert up.values == {"TYPE": "TICKET_TYPE", "TITLE": "TITLE"}
    assert up.keys == {"ID": "TICKET_ID_ORIGINAL", "ACCOUNT_ID": "ACCOUNT_ID_ORIGINAL"}

    ins = _audit_shape(
        "INSERT /*+ APPEND */ INTO PRODDTA.F0101 (ABAN8, \"ABALPH\", ABUPMJ, ABDC)\n"
        "VALUES (:AN8, :NAME, :__tok_1, coalesce(:DC, 'a:b'))"
    )
    assert ins is not None and ins.values == {"ABAN8": "AN8", "ABALPH": "NAME", "ABUPMJ": "__tok_1"}

    dl = _audit_shape("DELETE proddta.F0101 WHERE ABAN8 = :AN8 AND ABAT1 IN ('C', 'V');")
    assert dl is not None and dl.kind == "DELETE" and dl.table == "proddta.F0101" and dl.alias is None
    assert dl.keys == {"ABAN8": "AN8"} and dl.where == "ABAN8 = :AN8 AND ABAT1 IN ('C', 'V')"

    for unknown in (
        "INSERT INTO t (a) SELECT :A FROM dual",                    # INSERT … SELECT
        "INSERT INTO t (a, b) VALUES (:A, :B), (:C, :D)",           # several rows
        "INSERT INTO t VALUES (:A, :B)",                            # no column list
        "UPDATE t SET a = :A FROM u WHERE t.id = u.id",             # a join
        "DELETE FROM t USING u WHERE t.id = u.id",
        "DELETE FROM t",                                            # no WHERE
        "UPDATE t SET a = :A; DELETE FROM t WHERE id = :ID",        # two statements
        "WITH x AS (SELECT 1) UPDATE t SET a = :A",
    ):
        assert _audit_shape(unknown) is None, unknown

    # UPDATE: SET wins over the WHERE key; then the v1 rule for the other upper-case binds
    cols, parsed = _audit_column_binds(
        "UPDATE t SET id = :NEW_ID, total = :QTY * 2 WHERE id = :ID_ORIGINAL", "UPDATE", ["NEW_ID", "QTY", "ID_ORIGINAL"],
    )
    assert parsed and cols == {"ID": "NEW_ID", "QTY": "QTY"}
    cols, parsed = _audit_column_binds("MERGE INTO t USING …", "UPDATE", ["ID", "NAME_ORIGINAL", "lower"])
    assert not parsed and cols == {"ID": "ID"}

    assert _split_table_name("nomadoc.ticket") == ("nomadoc", "ticket")
    assert _split_table_name('"Nomadoc"."Ticket"') == ("Nomadoc", "Ticket")
    assert _split_table_name("AUD_TICKET") == (None, "aud_ticket")


async def _ticket_table(pools: PoolRegistry) -> None:
    from liberty.connectors.sql import reset_audit_table_cache
    reset_audit_table_cache()
    async with pools.engine("test").begin() as c:
        await c.execute(text(
            "CREATE TABLE ticket (id INTEGER, account_id INTEGER, type TEXT, title TEXT, updated_at TIMESTAMP, "
            "PRIMARY KEY (id, account_id))"
        ))


def _ticket_connector(pools: PoolRegistry) -> SQLConnector:
    return _connector(
        pools,
        QueryDef(name="ins", writable=True, sql=(
            "INSERT INTO main.ticket (id, account_id, type, title, updated_at)\n"
            "VALUES (:TICKET_ID, :ACCOUNT_ID, :TICKET_TYPE, :TITLE, CURRENT_TIMESTAMP)"
        )),
        QueryDef(name="upd", writable=True, sql=(
            "UPDATE main.ticket\n"
            '   SET type = :TICKET_TYPE, "title" = :TITLE, updated_at = CURRENT_TIMESTAMP\n'
            " WHERE id = :TICKET_ID_ORIGINAL AND account_id = :ACCOUNT_ID_ORIGINAL"
        )),
        QueryDef(name="del", writable=True, sql=(
            "DELETE FROM main.ticket WHERE id = :TICKET_ID_ORIGINAL AND account_id = :ACCOUNT_ID_ORIGINAL"
        )),
    )


async def _audit_rows(pools: PoolRegistry, table: str = "AUD_TICKET") -> list[dict]:
    async with pools.engine("test").connect() as c:
        rows = (await c.execute(text(
            f"SELECT id, account_id, type, title, AUD_ACTION AS aud_action, AUD_USER AS aud_user FROM {table} ORDER BY rowid"
        ))).mappings().all()
    return [dict(r) for r in rows]


@pytest.mark.asyncio
async def test_audit_maps_binds_named_otherwise(pools: PoolRegistry) -> None:
    """A query whose binds are not named after its columns (``SET type = :TICKET_TYPE``, ``WHERE id =
    :TICKET_ID_ORIGINAL``) is audited: each value lands in the column the statement fills with it —
    where the old rule (bind name = column name) failed the audit INSERT and rolled the save back."""
    await _ticket_table(pools)
    conn = _ticket_connector(pools)
    await conn.execute("ins", {"TICKET_ID": 1, "ACCOUNT_ID": 7, "TICKET_TYPE": "bug", "TITLE": "Crash"},
                       user="bob", audit_table="AUD_TICKET")
    r = await conn.execute(
        "upd", {"TICKET_TYPE": "question", "TITLE": "Crash?", "TICKET_ID_ORIGINAL": 1, "ACCOUNT_ID_ORIGINAL": 7},
        user="alice", audit_table="AUD_TICKET",
    )
    assert r.rowcount == 1
    assert await _audit_rows(pools) == [
        {"id": 1, "account_id": 7, "type": "bug", "title": "Crash", "aud_action": "INSERT", "aud_user": "bob"},
        {"id": 1, "account_id": 7, "type": "question", "title": "Crash?", "aud_action": "UPDATE", "aud_user": "alice"},
    ]


@pytest.mark.asyncio
async def test_audit_delete_copies_the_whole_row(pools: PoolRegistry) -> None:
    """A DELETE's audit copies the row as it was, BEFORE the delete, in the same transaction — not
    only the keys the statement was given; a dry run leaves neither the delete nor the copy."""
    await _ticket_table(pools)
    conn = _ticket_connector(pools)
    await conn.execute("ins", {"TICKET_ID": 2, "ACCOUNT_ID": 7, "TICKET_TYPE": "bug", "TITLE": "Gone soon"},
                       user="bob", audit_table="AUD_TICKET")
    keys = {"TICKET_ID_ORIGINAL": 2, "ACCOUNT_ID_ORIGINAL": 7}
    await conn.execute("del", keys, user="carol", audit_table="AUD_TICKET", dry_run=True)
    assert len(await _audit_rows(pools)) == 1                       # the dry run rolled the copy back too
    r = await conn.execute("del", keys, user="carol", audit_table="AUD_TICKET")
    assert r.rowcount == 1
    rows = await _audit_rows(pools)
    assert rows[-1] == {"id": 2, "account_id": 7, "type": "bug", "title": "Gone soon",
                        "aud_action": "DELETE", "aud_user": "carol"}
    async with pools.engine("test").connect() as c:
        assert (await c.execute(text("SELECT COUNT(*) FROM ticket"))).scalar() == 0


@pytest.mark.asyncio
async def test_audit_delete_first_on_a_fresh_audit_table(pools: PoolRegistry) -> None:
    """The first write of a screen may be a DELETE: the audit table is created, then the row copied."""
    await _ticket_table(pools)
    async with pools.engine("test").begin() as c:
        await c.execute(text("INSERT INTO ticket (id, account_id, type, title) VALUES (3, 8, 'doc', 'Old')"))
    conn = _ticket_connector(pools)
    await conn.execute("del", {"TICKET_ID_ORIGINAL": 3, "ACCOUNT_ID_ORIGINAL": 8}, user="dan", audit_table="AUD_TICKET")
    assert await _audit_rows(pools) == [
        {"id": 3, "account_id": 8, "type": "doc", "title": "Old", "aud_action": "DELETE", "aud_user": "dan"},
    ]


@pytest.mark.asyncio
async def test_audit_update_copies_the_whole_row_after_it(pools: PoolRegistry) -> None:
    """An UPDATE's audit copies the row as it is AFTER the update — a column set by an expression
    included — found by the keys read BEFORE it, so a WHERE the update itself falsifies (``AND
    deleted_at IS NULL``) still finds it. Run as the screen's delete_query (``audit_action``), a soft
    delete reads as a deletion, with its ``deleted_at``."""
    from liberty.connectors.sql import reset_audit_table_cache
    reset_audit_table_cache()
    async with pools.engine("test").begin() as c:
        await c.execute(text(
            "CREATE TABLE account (account_id INTEGER PRIMARY KEY, name TEXT, owner TEXT, deleted_at TEXT, updated_by TEXT)"
        ))
        await c.execute(text("INSERT INTO account (account_id, name, owner) VALUES (5, 'Acme', 'ann')"))
    conn = _connector(
        pools,
        QueryDef(name="upd", writable=True, sql=(
            "UPDATE account SET name = :ACCOUNT_NAME, updated_by = 'x' || :WHO WHERE account_id = :ACCOUNT_ID_ORIGINAL"
        )),
        QueryDef(name="soft_del", writable=True, sql=(
            "UPDATE account SET deleted_at = '2026-12-08' WHERE account_id = :ACCOUNT_ID AND deleted_at IS NULL"
        )),
    )
    await conn.execute("upd", {"ACCOUNT_NAME": "Acme SA", "WHO": "bob", "ACCOUNT_ID_ORIGINAL": 5},
                       user="bob", audit_table="AUD_ACCOUNT", audit_action="UPDATE")
    await conn.execute("soft_del", {"ACCOUNT_ID": 5}, user="carol", audit_table="AUD_ACCOUNT", audit_action="DELETE")
    await conn.execute("soft_del", {"ACCOUNT_ID": 5}, user="dan", audit_table="AUD_ACCOUNT", audit_action="DELETE")
    async with pools.engine("test").connect() as c:
        rows = (await c.execute(text(
            "SELECT account_id, name, owner, deleted_at, updated_by, AUD_ACTION, AUD_USER FROM AUD_ACCOUNT ORDER BY rowid"
        ))).all()
    assert [tuple(r) for r in rows] == [
        (5, "Acme SA", "ann", None, "xbob", "UPDATE", "bob"),          # owner (not in the statement), updated_by (an expression)
        (5, "Acme SA", "ann", "2026-12-08", "xbob", "DELETE", "carol"),  # the soft delete: a deletion, with its deleted_at
        (5, None, None, None, None, "DELETE", "dan"),                    # matched nothing: the bound key, as before
    ]


@pytest.mark.asyncio
async def test_audit_update_falls_back_to_the_bound_values(pools: PoolRegistry) -> None:
    """No copy — the values the statement wrote are recorded, as before — when the UPDATE changes a key
    column or the table has no primary key; without ``audit_action`` the verb is the statement's."""
    await _ticket_table(pools)
    async with pools.engine("test").begin() as c:
        await c.execute(text("INSERT INTO ticket (id, account_id, type, title) VALUES (1, 7, 'bug', 'Crash')"))
        await c.execute(text("CREATE TABLE note (id INTEGER, body TEXT, extra TEXT)"))
        await c.execute(text("INSERT INTO note (id, body, extra) VALUES (1, 'a', 'kept')"))
    conn = _connector(
        pools,
        QueryDef(name="rekey", writable=True, sql="UPDATE ticket SET id = :TICKET_ID WHERE id = :TICKET_ID_ORIGINAL AND account_id = :ACCOUNT_ID"),
        QueryDef(name="note_upd", writable=True, sql="UPDATE note SET body = :BODY WHERE id = :NOTE_ID"),
    )
    await conn.execute("rekey", {"TICKET_ID": 2, "TICKET_ID_ORIGINAL": 1, "ACCOUNT_ID": 7}, user="u", audit_table="AUD_TICKET")
    assert await _audit_rows(pools) == [
        {"id": 2, "account_id": 7, "type": None, "title": None, "aud_action": "UPDATE", "aud_user": "u"},
    ]
    await conn.execute("note_upd", {"BODY": "b", "NOTE_ID": 1}, user="u", audit_table="AUD_NOTE", audit_action="bogus")
    async with pools.engine("test").connect() as c:
        rows = (await c.execute(text("SELECT id, body, extra, AUD_ACTION FROM AUD_NOTE"))).all()
    assert [tuple(r) for r in rows] == [(1, "b", None, "UPDATE")]


def test_the_audit_action_follows_the_screen_slot() -> None:
    """The route records a screen's delete_query as a deletion whatever its SQL; a query of no slot keeps its verb."""
    from types import SimpleNamespace

    from liberty.web.connectors import _audit_action_for
    s = SimpleNamespace(insert_query="t_post", update_query="t_put", delete_query="t_delete")
    assert [_audit_action_for(s, q) for q in ("t_post", "t_put", "t_delete", "other")] == ["INSERT", "UPDATE", "DELETE", None]
    assert _audit_action_for(None, "t_delete") is None


def test_audit_shape_reads_the_assigned_columns() -> None:
    from liberty.connectors.sqltext import _audit_shape
    s = _audit_shape('UPDATE s.t a SET a."Name" = :N, updated_at = now(), n = n + 1 WHERE a.id = :ID')
    assert s is not None and s.assigned == frozenset({"NAME", "UPDATED_AT", "N"})
    s = _audit_shape("UPDATE t SET (a, b) = (SELECT 1, 2) WHERE id = :ID")
    assert s is None or s.assigned is None


@pytest.mark.asyncio
async def test_audit_old_convention_and_unread_statement_fall_back(pools: PoolRegistry) -> None:
    """The v1 convention (bind = column) records the same row as before; a statement the reader does
    not know (an INSERT … SELECT) falls back to that rule."""
    from liberty.connectors.sql import reset_audit_table_cache
    reset_audit_table_cache()
    async with pools.engine("test").begin() as c:
        await c.execute(text(
            "CREATE TABLE aud_conv (id INTEGER, name TEXT, status TEXT, aud_action TEXT, aud_user TEXT, aud_date TIMESTAMP)"
        ))
    conn = _connector(
        pools,
        QueryDef(name="ins", writable=True, sql="INSERT INTO item (id, name, status) VALUES (:ID, :NAME, :STATUS)"),
        QueryDef(name="ins_sel", writable=True, sql="INSERT INTO item (id, name) SELECT :ID, :NAME"),
        QueryDef(name="del", writable=True, sql="DELETE FROM item WHERE id = :ID"),
    )
    await conn.execute("ins", {"ID": 40, "NAME": "conv", "STATUS": "on"}, user="u", audit_table="aud_conv")
    await conn.execute("ins_sel", {"ID": 41, "NAME": "sel"}, user="u", audit_table="aud_conv")
    await conn.execute("del", {"ID": 1}, user="u", audit_table="aud_conv")      # fixture row (1, 'a', 'on')
    async with pools.engine("test").connect() as c:
        rows = (await c.execute(text("SELECT id, name, status, aud_action FROM aud_conv ORDER BY rowid"))).mappings().all()
    assert [dict(r) for r in rows] == [
        {"id": 40, "name": "conv", "status": "on", "aud_action": "INSERT"},
        {"id": 41, "name": "sel", "status": None, "aud_action": "INSERT"},
        {"id": 1, "name": "a", "status": "on", "aud_action": "DELETE"},
    ]


@pytest.mark.asyncio
@pytest.mark.skipif(not __import__("os").environ.get("LIBERTY_TEST_PG_URL"),
                    reason="LIBERTY_TEST_PG_URL (a throwaway PostgreSQL, postgresql+asyncpg://…) not set")
async def test_audit_on_postgres_schema_qualified() -> None:
    """PostgreSQL: a schema-qualified source and audit table, binds named otherwise, a DELETE copied."""
    import os
    from liberty.connectors.sql import reset_audit_table_cache
    reset_audit_table_cache()
    engine = create_async_engine(os.environ["LIBERTY_TEST_PG_URL"])
    try:
        async with engine.begin() as c:
            await c.execute(text("DROP SCHEMA IF EXISTS lib_audit_test CASCADE"))
            await c.execute(text("CREATE SCHEMA lib_audit_test"))
            await c.execute(text(
                "CREATE TABLE lib_audit_test.ticket (id integer, account_id integer, type text, title text, "
                "updated_at timestamp, PRIMARY KEY (id, account_id))"
            ))
        pools = PoolRegistry()
        pools.register_engine("test", engine)
        cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
            QueryDef(name="ins", writable=True, sql=(
                "INSERT INTO lib_audit_test.ticket (id, account_id, type, title, updated_at) "
                "VALUES (:TICKET_ID, :ACCOUNT_ID, :TICKET_TYPE, :TITLE, now())"
            )),
            QueryDef(name="upd", writable=True, sql=(
                "UPDATE lib_audit_test.ticket SET type = :TICKET_TYPE, title = :TITLE, updated_at = now() "
                "WHERE id = :TICKET_ID_ORIGINAL AND account_id = :ACCOUNT_ID_ORIGINAL"
            )),
            QueryDef(name="del", writable=True, sql=(
                "DELETE FROM lib_audit_test.ticket t WHERE t.id = :TICKET_ID_ORIGINAL AND t.account_id = :ACCOUNT_ID_ORIGINAL"
            )),
        ])
        conn = SQLConnector("db", cfg, pools)
        aud = "lib_audit_test.AUD_TICKET"
        await conn.execute("ins", {"TICKET_ID": 1, "ACCOUNT_ID": 7, "TICKET_TYPE": "bug", "TITLE": "Crash", "EXTRA": 1},
                           user="bob", audit_table=aud)
        await conn.execute("upd", {"TICKET_TYPE": "q", "TITLE": "Crash?", "TICKET_ID_ORIGINAL": 1, "ACCOUNT_ID_ORIGINAL": 7},
                           user="alice", audit_table=aud)
        await conn.execute("del", {"TICKET_ID_ORIGINAL": 1, "ACCOUNT_ID_ORIGINAL": 7}, user="carol", audit_table=aud)
        async with engine.connect() as c:
            rows = (await c.execute(text(
                "SELECT id, account_id, type, title, aud_action, aud_user FROM lib_audit_test.aud_ticket ORDER BY aud_date, aud_action DESC"
            ))).mappings().all()
        assert [tuple(r.values()) for r in rows] == [
            (1, 7, "bug", "Crash", "INSERT", "bob"),
            (1, 7, "q", "Crash?", "UPDATE", "alice"),
            (1, 7, "q", "Crash?", "DELETE", "carol"),
        ]
    finally:
        async with engine.begin() as c:
            await c.execute(text("DROP SCHEMA IF EXISTS lib_audit_test CASCADE"))
        await engine.dispose()


@pytest.mark.asyncio
async def test_disallowed_statement_rejected_before_connecting(pools: PoolRegistry) -> None:
    conn = _connector(pools, QueryDef(name="bad", sql="DROP TABLE item", writable=True))
    with pytest.raises(StatementNotAllowedError):
        await conn.execute("bad")
    # The table is still there.
    ok = _connector(pools, QueryDef(name="c", sql="SELECT COUNT(*) AS n FROM item"))
    assert (await ok.execute("c")).rows == [{"n": 3}]


@pytest.mark.asyncio
async def test_dialect_variant_selected(pools: PoolRegistry) -> None:
    # The fixture pool is SQLite → a query carrying a `sqlite` variant resolves to it;
    # one with only `default` + `oracle` falls back to `default`.
    c1 = _connector(pools, QueryDef(name="v", sql={"default": "SELECT 1 AS x", "sqlite": "SELECT 2 AS x"}))
    assert (await c1.execute("v")).rows == [{"x": 2}]
    c2 = _connector(pools, QueryDef(name="v", sql={"default": "SELECT 9 AS x", "oracle": "SELECT 8 AS x"}))
    assert (await c2.execute("v")).rows == [{"x": 9}]
    # describe() surfaces the dialect list
    assert c2.describe()["queries"][0]["dialects"] == ["default", "oracle"]


@pytest.mark.asyncio
async def test_cte_select_runs(pools: PoolRegistry) -> None:
    # A WITH ... SELECT resolves to SELECT — not rejected by the allow-list, runs as a read.
    conn = _connector(pools, QueryDef(name="cte", sql="WITH on_items AS (SELECT id FROM item WHERE status = 'on') SELECT COUNT(*) AS n FROM on_items"))
    result = await conn.execute("cte")
    assert result.statement_type == "SELECT" and result.rows == [{"n": 2}]


@pytest.mark.asyncio
async def test_cte_write_requires_writable(pools: PoolRegistry) -> None:
    # A WITH ... DELETE resolves to DELETE → still gated by `writable` (the writability
    # check is the orthogonal gate, regardless of the CTE prefix).
    sql = "WITH gone AS (SELECT id FROM item WHERE status = 'off') DELETE FROM item WHERE id IN (SELECT id FROM gone)"
    with pytest.raises(WriteNotAllowedError):
        await _connector(pools, QueryDef(name="cte_del", sql=sql)).execute("cte_del")
    result = await _connector(pools, QueryDef(name="cte_del", sql=sql, writable=True)).execute("cte_del")
    assert result.statement_type == "DELETE"  # (sqlite doesn't report rowcount for WITH-DML)
    count = _connector(pools, QueryDef(name="n", sql="SELECT COUNT(*) AS n FROM item"))
    assert (await count.execute("n")).rows == [{"n": 2}]  # the 'off' row was deleted


@pytest.mark.asyncio
async def test_unknown_query(pools: PoolRegistry) -> None:
    conn = _connector(pools, QueryDef(name="x", sql="SELECT 1"))
    with pytest.raises(QueryNotFoundError):
        await conn.execute("nope")


def test_describe_no_longer_surfaces_screen_fields(pools: PoolRegistry) -> None:
    """Phase 3 — companion-query refs (update/insert/delete_query), columns, auto_load,
    audit, key_columns, and max_rows all moved off ``QueryDef`` onto :class:`Screen`. The
    connector's describe() output no longer carries them — the frontend reads them from
    ``GET /api/screens/{app}/{id}`` instead."""
    conn = _connector(
        pools,
        QueryDef(name="item_get", sql="SELECT id, name FROM item ORDER BY id"),
        QueryDef(name="item_put", sql="UPDATE item SET name = :name WHERE id = :id", writable=True),
    )
    q = next(q for q in conn.describe()["queries"] if q["name"] == "item_get")
    for k in ("update_query", "insert_query", "delete_query", "columns",
              "auto_load", "audit", "key_columns", "max_rows"):
        assert k not in q, f"describe() should not surface {k!r} after Phase 3"
    # The SQL-layer bits stay.
    assert q.keys() >= {"name", "writable", "sql", "params", "bind_params", "statement_type", "dialects"}


def test_describe_lists_metadata(pools: PoolRegistry) -> None:
    conn = _connector(
        pools,
        QueryDef(name="all", sql="SELECT id FROM item WHERE status = :status", params=[ParamDef(name="status")]),
    )
    desc = conn.describe()
    assert desc["type"] == "sql"
    assert desc["pool"] == "test"
    q = desc["queries"][0]
    assert q["name"] == "all"
    assert q["statement_type"] == "SELECT"
    assert q["bind_params"] == ["status"]


# --------------------------------------------------------------------------- #
# Oracle compat — trim on read + null coalesce on write (v1's NCHAR/NUMBER quirks)
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_trim_strings_strips_trailing_whitespace_when_enabled() -> None:
    """v1's automatic trim for Oracle CHAR/NCHAR — re-enable on any pool via the explicit
    ``trim_strings = true`` flag. SQLite (used in tests) doesn't space-pad on its own, so we
    feed pre-padded values to verify the strip logic runs. TRAILING only: leading padding on a
    right-justified JDE code (KY/MCU) is preserved so an edit-then-write-back round trip restores
    the right justification (the filter bind is trimmed separately for comparison)."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as c:
        await c.execute(text("CREATE TABLE lbl (id INTEGER PRIMARY KEY, name TEXT)"))
        await c.execute(text("INSERT INTO lbl VALUES (1, 'role   '), (2, 'demo'), (3, '      01')"))
    pools = PoolRegistry({"on": PoolConfig(url="sqlite://", trim_strings=True)})
    pools.register_engine("on", engine)
    conn = SQLConnector("c", SqlConnectorConfig(type="sql", pool="on", queries=[
        QueryDef(name="all", sql="SELECT id, name FROM lbl ORDER BY id"),
    ]), pools)
    r = await conn.execute("all", column_hints=[
                ColumnHint(name="name", label="Item Name"),
                ColumnHint(name="ID", label="Identifier"),       # hint upper, result upper — fine
                ColumnHint(name="status", hidden=True),          # hint lower, result "STATUS"
            ])
    # trailing stripped; leading padding on the right-justified code preserved for write-back
    assert [row["name"] for row in r.rows] == ["role", "demo", "      01"]
    await engine.dispose()


@pytest.mark.asyncio
async def test_trim_strings_off_keeps_whitespace() -> None:
    """Explicit ``trim_strings = false`` (or non-Oracle pool with no override) preserves the
    raw cell value. Required for pools where trailing whitespace is data, not padding."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as c:
        await c.execute(text("CREATE TABLE lbl (id INTEGER PRIMARY KEY, name TEXT)"))
        await c.execute(text("INSERT INTO lbl VALUES (1, 'role   ')"))
    pools = PoolRegistry({"off": PoolConfig(url="sqlite://", trim_strings=False)})
    pools.register_engine("off", engine)
    conn = SQLConnector("c", SqlConnectorConfig(type="sql", pool="off", queries=[
        QueryDef(name="all", sql="SELECT id, name FROM lbl"),
    ]), pools)
    r = await conn.execute("all", column_hints=[
                ColumnHint(name="name", label="Item Name"),
                ColumnHint(name="ID", label="Identifier"),       # hint upper, result upper — fine
                ColumnHint(name="status", hidden=True),          # hint lower, result "STATUS"
            ])
    assert r.rows[0]["name"] == "role   "   # untouched
    await engine.dispose()


@pytest.mark.asyncio
async def test_oracle_coalesce_nulls_replaces_with_typed_sentinels() -> None:
    """``coalesce_nulls = true`` introspects ``ALL_TAB_COLUMNS`` and replaces *empty* bind
    values (``None`` *or* ``""``) with a single space (char) or ``0`` (number) before the
    bind. SQLite can't impersonate Oracle's all_tab_columns, so the test sets the cache
    manually via the helpers and verifies the coalesce step transforms the params dict."""
    from liberty.connectors.sql import _coalesce_oracle_nulls, _oracle_target_table

    # Target-table extraction handles unquoted, quoted, schema-prefixed names + MERGE / DELETE.
    assert _oracle_target_table("INSERT INTO foo VALUES (:a, :b)") == (None, "FOO")
    assert _oracle_target_table('INSERT INTO "MyTbl" VALUES (:a)') == (None, "MYTBL")
    assert _oracle_target_table("update prodlib.f0092 SET ulnam = :n WHERE ulid = :id") == ("PRODLIB", "F0092")
    assert _oracle_target_table("MERGE INTO crp.f00921 t USING (...)") == ("CRP", "F00921")
    assert _oracle_target_table("DELETE FROM prodlib.f0093 WHERE id = :id") == ("PRODLIB", "F0093")
    # Garbage in → None out (skip coalesce; operator hand-rolls NVL).
    assert _oracle_target_table("/* hello */ SELECT 1") is None

    # Coalesce: None *and* "" values get the column's sentinel; non-empty values + unknown
    # columns pass through. The migration's `:<COL>_ORIGINAL` rebind on _put queries resolves
    # to the source column's type — so an empty CHAR ORIGINAL bind becomes " " (space).
    # Char sentinel is " " (space) not "" because Oracle treats "" as NULL on every string
    # type — binding "" to a NCHAR NOT-NULL column still violates the constraint.
    # Cache shape carries ``{kind, length}`` per column — kind distinguishes fixed-width
    # CHAR / NCHAR (``char_fixed``) from VARCHAR2 / NVARCHAR2 (``char``); both trigger the
    # space sentinel here, but only ``char_fixed`` triggers the WHERE-bind right-padding
    # (covered by the separate ``_pad_char_binds`` test below).
    col_types = {
        "NAME": {"kind": "char_fixed", "length": 10},
        "AMOUNT": {"kind": "number", "length": None},
        "STATUS": {"kind": "char", "length": None},
    }
    bound = {
        "NAME": None,            # CHAR none → space
        "AMOUNT": "",            # NUMBER empty → 0 (frontend sends "" for blank inputs)
        "STATUS": "active",      # non-empty untouched
        "EXTRA": None,           # column unknown — pass through
        "NAME_ORIGINAL": "",     # _ORIGINAL suffix strip → still CHAR → space
    }
    out = _coalesce_oracle_nulls(bound, col_types)
    assert out == {
        "NAME": " ",                # CHAR none → space
        "AMOUNT": 0,                # NUMBER empty → 0
        "STATUS": "active",         # non-empty untouched
        "EXTRA": None,              # column unknown — pass through
        "NAME_ORIGINAL": " ",       # _ORIGINAL suffix strip → still CHAR → space
    }


def test_pad_char_binds_right_pads_to_declared_char_width() -> None:
    """``trim_strings = true`` rounds out the JDE round-trip: reads strip trailing whitespace,
    writes pad the bind back to the column's declared CHAR(N) width before binding. Without
    it, a DELETE / UPDATE WHERE bound from a trimmed read value matches 0 rows on Oracle
    (CHAR(10) stored ``"JDE       "`` vs VARCHAR2 bind ``"JDE"`` is non-blank-padded → unequal).

    Only touches fixed-width ``CHAR`` / ``NCHAR`` — VARCHAR2 binds stay untouched (padding
    would BREAK the comparison; stored ``"JDE"`` ≠ bind ``"JDE       "`` on VARCHAR2).
    Already-long-enough values pass through; ``_ORIGINAL``-suffixed UPDATE rebinds resolve
    to the source column's metadata."""
    from liberty.connectors.sql import _pad_char_binds

    col_types = {
        "ULUSER": {"kind": "char_fixed", "length": 10},     # CHAR(10) — pad
        "ULMNI":  {"kind": "char_fixed", "length": 1},      # CHAR(1)  — already fits
        "NOTES":  {"kind": "char",       "length": None},   # VARCHAR2 — never pad
        "AMOUNT": {"kind": "number",     "length": None},   # numbers untouched
    }
    bound = {
        "ULUSER": "JDE",                # CHAR(10) → "JDE       " (7 spaces)
        "ULMNI": "Y",                   # CHAR(1)  → unchanged (length already met)
        "NOTES": "free text",           # VARCHAR2 → unchanged (mustn't pad)
        "AMOUNT": "123",                # number → unchanged
        "ULUSER_ORIGINAL": "JDE",       # _ORIGINAL → resolves to ULUSER → pad to 10
        "UNKNOWN": "value",             # column not in cache → unchanged
        "ULUSER_EMPTY": "",             # empty string → left to coalesce, not this step
        "ULUSER_NONE": None,            # None → not a string → unchanged
    }
    out = _pad_char_binds(bound, col_types)
    assert out["ULUSER"] == "JDE       "
    assert len(out["ULUSER"]) == 10
    assert out["ULMNI"] == "Y"
    assert out["NOTES"] == "free text"
    assert out["AMOUNT"] == "123"
    assert out["ULUSER_ORIGINAL"] == "JDE       "
    assert out["UNKNOWN"] == "value"
    assert out["ULUSER_EMPTY"] == ""
    assert out["ULUSER_NONE"] is None

    # Empty col_types → no-op (introspection failed or no schema → skip silently).
    assert _pad_char_binds({"X": "val"}, {}) == {"X": "val"}


def test_pad_char_binds_trims_over_wide_set_value_to_fit_column() -> None:
    """A UDC code read from F0005's 10-char DRKY (right-justified, e.g. ``"       DMY"``) written to
    a narrower DD-sized column (``F00921.ULFRMT`` CHAR(3)) is ORA-12899 unless trimmed. The write
    (non-_ORIGINAL) value is stripped to its logical content so it fits; Oracle re-pads CHAR on
    storage. A WHERE (_ORIGINAL) bind keeps its padded form, a blank stays a space (NULL guard),
    and a genuinely-too-long value is left for the DB to reject."""
    from liberty.connectors.sql import _pad_char_binds

    col_types = {
        "ULFRMT": {"kind": "char_fixed", "length": 3},
        "CODE": {"kind": "char_fixed", "length": 3},
    }
    bound = {
        "ULFRMT": "       DMY",          # 10-char right-justified UDC value → strip → "DMY"
        "ULFRMT_ORIGINAL": "       DMY", # WHERE bind → left alone (must match stored form)
        "BLANK": " " * 6,                # over-wide pure blank → kept as a single space, not ""
        "CODE": "ABCDE",                 # 5 non-blank chars into CHAR(3) → can't fit → unchanged (DB errors)
    }
    # BLANK / CODE need a char_fixed entry to be considered
    col_types["BLANK"] = {"kind": "char_fixed", "length": 3}
    out = _pad_char_binds(bound, col_types)
    assert out["ULFRMT"] == "DMY"                 # stripped to fit CHAR(3)
    assert out["ULFRMT_ORIGINAL"] == "       DMY" # WHERE bind untouched
    assert out["BLANK"] == " "                    # blank → single space (NULL guard), fits
    assert out["CODE"] == "ABCDE"                 # too long even stripped → left for the DB

    # Length-missing or zero → skip (can't pad without a width).
    assert _pad_char_binds(
        {"X": "val"},
        {"X": {"kind": "char_fixed", "length": None}},
    ) == {"X": "val"}
    assert _pad_char_binds(
        {"X": "val"},
        {"X": {"kind": "char_fixed", "length": 0}},
    ) == {"X": "val"}


def test_pad_char_binds_pads_where_bind_compared_to_char_column() -> None:
    """A WHERE/JOIN bind whose NAME differs from the column it's compared to (an operator-authored
    ``RLTOROLE = :FROMUSER`` in a duplicate-relationship INSERT…SELECT) is padded to that CHAR
    column's width — otherwise the blank-padded JDE value never matches and the write affects 0 rows."""
    from liberty.connectors.sql import _where_bind_columns, _pad_char_binds
    sql = "INSERT INTO F95921 SELECT RLFRROLE, :TOUSER, :RLUSER FROM F95921 WHERE RLTOROLE = :FROMUSER"
    mp = _where_bind_columns(sql)
    assert mp == {"FROMUSER": "RLTOROLE"}
    ct = {"RLTOROLE": {"kind": "char_fixed", "length": 10}, "RLUSER": {"kind": "char_fixed", "length": 10}}
    out = _pad_char_binds({"FROMUSER": "DEMO", "TOUSER": "DEMO2", "RLUSER": "admin"}, ct, where_col_map=mp)
    assert out["FROMUSER"] == "DEMO      "   # padded to RLTOROLE(10) via the comparison
    assert out["RLUSER"] == "admin     "     # direct name match still pads
    assert out["TOUSER"] == "DEMO2"          # not compared to a column → untouched (Oracle pads on store)
    # A compared bind is a WHERE bind — over-wide is NOT trimmed (must equal the stored padded form)
    assert _pad_char_binds({"FROMUSER": "TOOLONGVALUE"}, ct, where_col_map=mp)["FROMUSER"] == "TOOLONGVALUE"
    # reversed order + qualified column both map
    assert _where_bind_columns("WHERE A.RLTOROLE = :X AND :Y = B.RLFRROLE") == {"X": "RLTOROLE", "Y": "RLFRROLE"}


def test_trim_strings_and_coalesce_nulls_are_explicit_per_pool() -> None:
    """``trim_strings`` / ``coalesce_nulls`` are plain bool flags on the pool — no dialect-based
    auto-enable. Off by default; the operator opts in per pool (typically Oracle pools whose
    schema uses space-padded CHAR / NCHAR — JD Edwards). An unknown pool reports both off."""
    cfgs = {
        "ora_default": PoolConfig(url="oracle+oracledb://x@h/?service_name=s"),               # unset → off
        "ora_on":      PoolConfig(url="oracle+oracledb://x@h/?service_name=s",
                                   trim_strings=True, coalesce_nulls=True),
        "pg_default":  PoolConfig(url="postgresql+asyncpg://x@h/db"),                          # unset → off
        "pg_on":       PoolConfig(url="postgresql+asyncpg://x@h/db", coalesce_nulls=True),
    }
    pools = PoolRegistry(cfgs)
    assert pools.coalesce_nulls("ora_default") is False    # off by default — no auto-on
    assert pools.coalesce_nulls("ora_on") is True
    assert pools.coalesce_nulls("pg_default") is False
    assert pools.coalesce_nulls("pg_on") is True
    assert pools.trim_strings("ora_default") is False
    assert pools.trim_strings("ora_on") is True
    assert pools.trim_strings("pg_default") is False
    # Unknown pool — both flags report off (defensive default).
    assert pools.coalesce_nulls("missing") is False
    assert pools.trim_strings("missing") is False


# --------------------------------------------------------------------------- #
# Write-time type coercion + form-layer rules (LOGIN / SYSDATE / PASSWORD /
# DEFAULT / SEQUENCE). The frontend submits everything as strings; v2's SQL
# connector consults the column's resolved format and rules to coerce + stamp
# server-side values, so the same path covers dialog Save, batch-edit grid,
# and any future API caller.
# --------------------------------------------------------------------------- #


def test_coerce_value_numbers_dates_booleans() -> None:
    """Round-trip the module-level coercer for every format family. Empty strings
    become None (NULL); unknown / blank format passes through; coercion failures
    leave the original so the DB error is the actionable message."""
    from datetime import date, datetime
    from liberty.connectors.sql import _coerce_value
    # integer family
    assert _coerce_value("123", "number") == 123
    assert _coerce_value("123", "integer") == 123
    assert _coerce_value("123.0", "number") == 123       # zero-decimal allowed → int
    assert _coerce_value("123.5", "integer") == 123.5    # non-integer → float (DB rejects loudly)
    # decimal / currency
    assert _coerce_value("12.34", "decimal") == 12.34
    assert _coerce_value("9.99", "currency") == 9.99
    # date / datetime / timestamp
    assert _coerce_value("2026-05-18", "date") == date(2026, 5, 18)
    assert _coerce_value("2026-05-18T12:34:56", "datetime") == datetime(2026, 5, 18, 12, 34, 56)
    assert _coerce_value("2026-05-18 12:34:56", "timestamp") == datetime(2026, 5, 18, 12, 34, 56)
    # boolean (no rule attached — permissive fallback)
    assert _coerce_value("true", "boolean") is True
    assert _coerce_value("N", "boolean") is False
    # empty string → None
    assert _coerce_value("", "number") is None
    assert _coerce_value("", "text") is None
    # None passes through
    assert _coerce_value(None, "number") is None
    # already-typed values pass through (a recursive sequence call may pre-coerce)
    assert _coerce_value(42, "number") == 42
    # unparseable → original (DB raises its own clearer error)
    assert _coerce_value("not-a-date", "date") == "not-a-date"
    # unknown / blank format → pass through
    assert _coerce_value("anything", None) == "anything"
    assert _coerce_value("anything", "") == "anything"


@pytest.mark.asyncio
async def test_write_query_without_columns_hint_still_gets_coercion(pools: PoolRegistry) -> None:
    """The migration emits ``_post`` / ``_put`` / ``_delete`` queries **without** a ``columns``
    block (the column layout lives on the matching ``_get``). The form-rule resolver must
    still find each bind's metadata — by falling back to ``DictionaryFile.find_entry(name)``
    keyed off the bind name — otherwise the user's reported asyncpg ``'str' object cannot
    be interpreted as an integer`` slips right through to the driver. Exact user case:
    LICENSE_CSI_APPS INSERT with LCA_CSI_ID (number) bound as ``"123456"``."""
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        # The actual dictionary entries the user has — note: no `LCA_AUDIT_*` here, that's
        # the operator's data; we're only proving the bind-fallback works for the format ones.
        "LCA_CSI_ID": DictionaryEntry(label="CSI Number", format="number"),
        "LCA_APPS_ID": DictionaryEntry(label="Application ID", format="number"),
    })})
    # Mimic the migrated _post query exactly — no `columns` block.
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="lca_post", writable=True,
                 sql="INSERT INTO item (id, name) VALUES (:LCA_CSI_ID, :LCA_APPS_ID)"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    # The bind-name fallback (no qdef.columns) resolves both binds via find_entry()
    # and coerces both string numerics to int.
    bound = conn._apply_form_rules(
        {"LCA_CSI_ID": "123456", "LCA_APPS_ID": "10"}, cfg.queries[0],
        stmt_type="INSERT", user="bob",
    )
    assert bound == {"LCA_CSI_ID": 123456, "LCA_APPS_ID": 10}


@pytest.mark.asyncio
async def test_write_coerces_number_string_to_int(pools: PoolRegistry) -> None:
    """The frontend sends "123" but the column's dictionary format says number — the SQL
    connector coerces before binding so asyncpg / oracledb get a real Python int (the user's
    reported bug: ``'str' object cannot be interpreted as an integer``)."""
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "ID": DictionaryEntry(label="ID", format="number"),
        "NAME": DictionaryEntry(label="Name", format="text"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="ins", writable=True,
                 sql="INSERT INTO item (id, name) VALUES (:ID, :NAME)"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    # Submit a string — would crash on a strict driver; sqlite happens to accept it but the
    # coercion still applies. The assertion is on the connector's bound dict, not the row.
    bound = conn._apply_form_rules(
        {"ID": "42", "NAME": "alpha"}, cfg.queries[0],
        stmt_type="INSERT", user="bob",
    )
    assert bound == {"ID": 42, "NAME": "alpha"}  # number coerced; text untouched
    # Round-trip the actual INSERT to prove SQLAlchemy + driver accept the coerced value.
    r = await conn.execute("ins", {"ID": "999", "NAME": "z"}, column_hints=[ColumnHint(name="ID"), ColumnHint(name="NAME")])
    assert r.rowcount == 1


@pytest.mark.asyncio
async def test_write_coerces_empty_string_to_null(pools: PoolRegistry) -> None:
    """An empty string in a number/date field becomes SQL NULL (Postgres rejects ``''`` for
    INTEGER / DATE; Oracle accepts it on VARCHAR2 but not on NUMBER / DATE)."""
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "ID": DictionaryEntry(label="ID", format="number"),
        "NAME": DictionaryEntry(label="Name", format="text"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="ins", writable=True,
                 sql="INSERT INTO item (id, name) VALUES (:ID, :NAME)"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    bound = conn._apply_form_rules(
        {"ID": "", "NAME": ""}, cfg.queries[0], stmt_type="INSERT", user=None,
    )
    assert bound == {"ID": None, "NAME": None}  # both empty strings → NULL


@pytest.mark.asyncio
async def test_write_surfaces_resolved_bound_params_for_capture(pools: PoolRegistry) -> None:
    """A write's result carries the FULL resolved bind set on ``bound_params`` — what actually hit
    the DB, with DD defaults / audit stamps filled server-side. Change-capture records THIS (not the
    empty binds the form sent), so a default set on save lands in the package and on apply. Never
    leaked to the client via to_dict()."""
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "STATUS": DictionaryEntry(default="active"),     # filled when the form sends empty
        "WHO": DictionaryEntry(rules="LOGIN"),            # audit stamp
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="ins", writable=True, sql="INSERT INTO item (id, status, name) VALUES (:ID, :STATUS, :WHO)"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    res = await conn.execute(
        "ins", {"ID": 9101, "STATUS": "", "WHO": None}, user="franck",
        column_hints=[ColumnHint(name="ID"), ColumnHint(name="STATUS"), ColumnHint(name="WHO")],
    )
    assert res.bound_params.get("STATUS") == "active"    # DD default filled — and surfaced for capture
    assert res.bound_params.get("WHO") == "FRANCK"       # LOGIN stamp filled
    assert res.bound_params.get("ID") == 9101
    assert "bound_params" not in res.to_dict()           # server-only — never sent to the client


@pytest.mark.asyncio
async def test_form_rule_login_stamps_user_uppercase(pools: PoolRegistry) -> None:
    """``rules = "LOGIN"`` substitutes the caller's username on INSERT and UPDATE — used by
    the v1 audit columns (e.g. TV_AUDIT_USER, ACL_AUDIT_USER). The value is **uppercased**
    to match v1's convention ("ADMIN" not "admin" — every audit table + downstream report
    expects uppercase). Unauthenticated paths land as ``"ANONYMOUS"`` so the column is
    never NULL."""
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "USR": DictionaryEntry(rules="LOGIN"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="ins", writable=True, sql="INSERT INTO item (id, name) VALUES (1, :USR)"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    out = conn._apply_form_rules({"USR": None}, cfg.queries[0], stmt_type="INSERT", user="alice")
    assert out["USR"] == "ALICE"  # uppercased
    # Even a caller-supplied value is overwritten — LOGIN is server-trusted, not user input.
    out = conn._apply_form_rules({"USR": "evil-spoof"}, cfg.queries[0], stmt_type="INSERT", user="Bob")
    assert out["USR"] == "BOB"
    # Unauthenticated → "ANONYMOUS"
    out = conn._apply_form_rules({"USR": None}, cfg.queries[0], stmt_type="INSERT", user=None)
    assert out["USR"] == "ANONYMOUS"


@pytest.mark.asyncio
async def test_form_rule_sysdate_format_aware(pools: PoolRegistry) -> None:
    """SYSDATE / CURRENT_DATE coerces the ``now()`` to match the column's format — a
    ``format = "date"`` column gets a ``date``, ``datetime`` gets a ``datetime``, ``jdedate``
    gets the JDE Julian integer. This keeps the driver from rejecting a datetime bind on a
    DATE column (Postgres errors loudly; Oracle silently truncates the time) and matches
    JDE's CYYDDD storage convention without extra wiring on the operator's side."""
    from datetime import date, datetime as dt
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "CREATED_AT": DictionaryEntry(format="datetime", rules="SYSDATE"),
        "CREATED_ON": DictionaryEntry(format="date", rules="SYSDATE"),
        "JDE_DATE": DictionaryEntry(format="jdedate", rules="SYSDATE"),
        "JDE_TIME": DictionaryEntry(format="jdetime", rules="SYSDATE"),
        "PLAIN": DictionaryEntry(rules="SYSDATE"),  # no format — fall through to bare datetime
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="ins", writable=True,
                 sql="INSERT INTO item (id, name, status) VALUES (:CREATED_AT, :CREATED_ON, :PLAIN)"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    out = conn._apply_form_rules(
        {"CREATED_AT": None, "CREATED_ON": None, "JDE_DATE": None, "JDE_TIME": None, "PLAIN": None},
        cfg.queries[0], stmt_type="INSERT", user="x",
        column_hints=[ColumnHint(name="CREATED_AT"), ColumnHint(name="CREATED_ON"),
                      ColumnHint(name="JDE_DATE"), ColumnHint(name="JDE_TIME"), ColumnHint(name="PLAIN")],
    )
    # datetime column → datetime, date column → date (no time), jdedate → CYYDDD int.
    assert isinstance(out["CREATED_AT"], dt) and not isinstance(out["CREATED_AT"], date.__class__)
    assert isinstance(out["CREATED_ON"], date) and not isinstance(out["CREATED_ON"], dt)
    assert isinstance(out["JDE_DATE"], int)
    # The SYSDATE rule stamps **local** ``datetime.now()`` (JDE/Oracle SYSDATE semantics) —
    # compare against the local date. ``today`` is captured around the call; the only flake
    # window is the rare sub-call tick across local midnight, accepted as negligible.
    today = dt.now().date()
    assert out["JDE_DATE"] == (today.year - 1900) * 1000 + today.timetuple().tm_yday
    # jdetime column → a valid HHMMSS int from the same instant that decodes cleanly.
    from liberty.connectors.sql import _from_jde_time
    assert isinstance(out["JDE_TIME"], int) and 0 <= out["JDE_TIME"] <= 235959
    assert isinstance(_from_jde_time(out["JDE_TIME"]), str)   # in range → "HH:MM:SS", not raw
    # All resolve to the same instant (the same ``now()`` per call).
    assert out["CREATED_AT"].date() == out["CREATED_ON"] == today
    # No format → bare datetime (the pre-coercion fallback).
    assert isinstance(out["PLAIN"], dt)


@pytest.mark.asyncio
async def test_form_rule_sysdate_skipped_on_delete_where_key(pools: PoolRegistry) -> None:
    """A DELETE is WHERE-only — its binds are key matches against the stored row, so the SYSDATE /
    CURRENT_DATE rule must NOT fire (else a jdedate key like F95921.RLEFFDATE binds to *today*
    instead of the row's saved effective date, and the DELETE matches 0 rows). The provided value
    is still type-coerced (ISO date → CYYDDD), just not substituted with now()."""
    from datetime import datetime as dt
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        # RLEFFDATE defaults to today on INSERT (correct) — but on DELETE it's a WHERE key.
        "RLEFFDATE": DictionaryEntry(format="jdedate", rules="SYSDATE"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="del", writable=True,
                 sql="DELETE FROM f95921 WHERE RLFRROLE = :RLFRROLE AND RLEFFDATE = :RLEFFDATE"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    hints = [ColumnHint(name="RLFRROLE"), ColumnHint(name="RLEFFDATE")]
    # The row carries its stored effective date (2024-05-26, read back as ISO from the Julian).
    out = conn._apply_form_rules(
        {"RLFRROLE": "APMGRJDE", "RLEFFDATE": "2024-05-26"},
        cfg.queries[0], stmt_type="DELETE", user="x", column_hints=hints,
    )
    # Coerced to the ROW's Julian — NOT today's. (2024-05-26 → (2024-1900)*1000 + 147 = 124147.)
    assert out["RLEFFDATE"] == 124147
    today_cyyddd = (dt.now().year - 1900) * 1000 + dt.now().timetuple().tm_yday
    assert out["RLEFFDATE"] != today_cyyddd
    # Sanity: the SAME column on INSERT still stamps today (the rule fires on SET-clause writes).
    ins = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="ins", writable=True, sql="INSERT INTO f95921 (RLEFFDATE) VALUES (:RLEFFDATE)"),
    ])
    conn2 = SQLConnector("db", ins, pools, dictionary=d)
    out2 = conn2._apply_form_rules({"RLEFFDATE": None}, ins.queries[0], stmt_type="INSERT", user="x",
                                   column_hints=[ColumnHint(name="RLEFFDATE")])
    assert out2["RLEFFDATE"] == today_cyyddd


@pytest.mark.asyncio
async def test_form_rule_passed_date_wins_but_login_stays_forced(pools: PoolRegistry) -> None:
    """A passed value wins over a SYSDATE rule (it's a data value — an editable date the operator
    set must not be overwritten with today); an *absent* SYSDATE bind still re-stamps (audit columns
    the form never sends). LOGIN is the exception — server-trusted identity, always forced (a passed
    value is ignored, anti-spoof)."""
    from datetime import datetime as dt
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "RLEFFDATE": DictionaryEntry(format="jdedate", rules="SYSDATE"),
        "UPDATED_BY": DictionaryEntry(rules="LOGIN"),
        "UPDATED_AT": DictionaryEntry(format="jdedate", rules="SYSDATE"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="upd", writable=True,
                 sql="UPDATE f95921 SET RLEFFDATE = :RLEFFDATE, UPDATED_BY = :UPDATED_BY, UPDATED_AT = :UPDATED_AT WHERE id = :id"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    hints = [ColumnHint(name="RLEFFDATE"), ColumnHint(name="UPDATED_BY"), ColumnHint(name="UPDATED_AT")]
    today_cyyddd = (dt.now().year - 1900) * 1000 + dt.now().timetuple().tm_yday
    out = conn._apply_form_rules(
        # operator passes RLEFFDATE explicitly; a spoofed UPDATED_BY; UPDATED_AT absent (audit col).
        {"RLEFFDATE": "2024-05-26", "UPDATED_BY": "evil-spoof", "UPDATED_AT": None},
        cfg.queries[0], stmt_type="UPDATE", user="admin", column_hints=hints,
    )
    assert out["RLEFFDATE"] == 124147          # passed date kept (coerced), NOT today
    assert out["UPDATED_BY"] == "ADMIN"        # LOGIN forced to the authenticated user (anti-spoof)
    assert out["UPDATED_AT"] == today_cyyddd   # absent → SYSDATE still re-stamps


@pytest.mark.asyncio
async def test_query_tokens_format_aware(pools: PoolRegistry) -> None:
    """``{{TOKEN}}`` placeholders resolve to bound, format-coerced values: LOGIN → uppercased user;
    SYSDATE/SYSTIME coerce to the ASSIGNED column's DD format (jdedate → CYYDDD, jdetime → HHMMSS,
    date → date). An unknown ``{{x}}`` is left untouched (a typo surfaces as a SQL error)."""
    from datetime import datetime as dt
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "ULUPMJ": DictionaryEntry(format="jdedate"),
        "ULUPMT": DictionaryEntry(format="jdetime"),
        "CREATED_ON": DictionaryEntry(format="date"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="post", writable=True,
                 sql=("UPDATE f SET ULMUSE = {{LOGIN}}, ULUPMJ = {{SYSDATE}}, "
                      "ULUPMT = {{SYSTIME}}, CREATED_ON = {{SYSDATE}}, NOTE = {{BOGUS}} WHERE id = :id")),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    hints = [ColumnHint(name="ULMUSE"), ColumnHint(name="ULUPMJ"),
             ColumnHint(name="ULUPMT"), ColumnHint(name="CREATED_ON")]
    sql, binds = conn._resolve_query_tokens(cfg.queries[0].sql, cfg.queries[0], user="franck", column_hints=hints)
    # Known tokens replaced by binds; the unknown one is left literal; the :id bind is untouched.
    assert ":__tok_" in sql and "{{BOGUS}}" in sql and "{{LOGIN}}" not in sql and ":id" in sql
    now = dt.now()
    cyyddd = (now.year - 1900) * 1000 + now.timetuple().tm_yday
    vals = list(binds.values())
    assert "FRANCK" in vals                       # LOGIN, uppercased
    assert cyyddd in vals                          # SYSDATE on a jdedate column → CYYDDD int
    assert now.date() in vals                      # SYSDATE on a date column → date object
    assert any(isinstance(v, int) and 0 <= v <= 235959 and v != cyyddd for v in vals)  # SYSTIME jdetime → HHMMSS


@pytest.mark.asyncio
async def test_jde_tokens_always_julian_without_column_format(pools: PoolRegistry) -> None:
    """{{JDEDATE}} / {{JDETIME}} always resolve to the Julian CYYDDD / HHMMSS integer — independent
    of any column-format lookup. This is the JDE audit-column case: ULUPMJ / ULUPMT aren't in the
    dictionary (only the data items UPMJ / UPMT are) and aren't screen fields, so {{SYSDATE}}'s
    adapt-to-column coercion can't find a format and would emit a raw date/time (oracledb rejects)."""
    from datetime import datetime as dt
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="post", writable=True,
                 sql=("UPDATE F00921 SET ULUPMJ = {{JDEDATE}}, ULUPMT = {{JDETIME}}, "
                      "ULPID = {{PID}}, ULJOBN = {{JOBN}} WHERE ULUSER = :ULUSER")),
    ])
    conn = SQLConnector("jdedwards", cfg, pools)  # NO dictionary, NO hints — formats can't be resolved
    sql, binds = conn._resolve_query_tokens(cfg.queries[0].sql, cfg.queries[0], user="admin")
    now = dt.now()
    cyyddd = (now.year - 1900) * 1000 + now.timetuple().tm_yday
    vals = list(binds.values())
    assert cyyddd in vals                                              # JDEDATE → CYYDDD int
    assert any(isinstance(v, int) and 0 <= v <= 235959 and v != cyyddd for v in vals)  # JDETIME → HHMMSS int
    assert "JDEDWARDS" in vals                                         # PID → connector name uppercased
    assert "LIBERTY" in vals                                           # JOBN → "LIBERTY"


@pytest.mark.asyncio
async def test_write_when_neutralizes_non_applicable_column(pools: PoolRegistry) -> None:
    """A column whose ``write_when`` does NOT hold for the row is written as its type-neutral value
    (blank / 0), overriding the DD default — so a field irrelevant to the row's kind isn't dirtied.
    When the condition holds, the column writes normally (DD default still fills an empty bind). A
    column with no ``write_when`` is untouched (opt-in)."""
    from liberty.connectors.dictionary import DictionarySection
    from liberty.connectors.config import ColumnHint
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "VWYN": DictionaryEntry(rules="DEFAULT", default="Y"),   # the F00950 over-fill source
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="ins", writable=True,
                 sql="INSERT INTO item (id, name, status) VALUES (:SETY, :VWYN, :OTHER)"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    hints = [
        ColumnHint(name="SETY"),
        ColumnHint(name="VWYN", dd="VWYN", write_when={"field": "SETY", "value": ["A", "M"]}),
        ColumnHint(name="OTHER"),   # no write_when → always written
    ]
    # Type "2" → VWYN not applicable → neutralized to " " (NOT the DD default "Y").
    out = conn._apply_form_rules({"SETY": "2", "VWYN": None, "OTHER": "x"}, cfg.queries[0],
                                 stmt_type="INSERT", user="u", column_hints=hints)
    out = conn._apply_write_when(out, cfg.queries[0], stmt_type="INSERT", column_hints=hints,
                                 context={"SETY": "2", "VWYN": None, "OTHER": "x"})
    assert out["VWYN"] == " "          # neutralized — DD default "Y" suppressed
    assert out["OTHER"] == "x"          # no write_when → untouched
    # Type "A" → VWYN applicable → DD default fills it; write_when leaves it alone.
    out2 = conn._apply_form_rules({"SETY": "A", "VWYN": None, "OTHER": "x"}, cfg.queries[0],
                                  stmt_type="INSERT", user="u", column_hints=hints)
    out2 = conn._apply_write_when(out2, cfg.queries[0], stmt_type="INSERT", column_hints=hints,
                                  context={"SETY": "A", "VWYN": None, "OTHER": "x"})
    assert out2["VWYN"] == "Y"          # applicable → DD default kept


@pytest.mark.asyncio
async def test_write_when_uses_derived_discriminator_from_context(pools: PoolRegistry) -> None:
    """The discriminator may be a SUBMITTED field that isn't itself a written column (e.g. F00950's
    derived SEC_TYPE) — write_when reads it from the full submitted ``context``. A row whose
    discriminator field is absent entirely fails open (never neutralized)."""
    from liberty.connectors.config import ColumnHint
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="ins", writable=True, sql="INSERT INTO item (id, name) VALUES (1, :THDV)"),
    ])
    conn = SQLConnector("db", cfg, pools)
    hints = [ColumnHint(name="THDV", write_when={"field": "SEC_TYPE", "value": "ALIAS"})]
    out = conn._apply_write_when({"THDV": "somevalue"}, cfg.queries[0], stmt_type="INSERT",
                                 column_hints=hints, context={"SEC_TYPE": "OBJECTS", "THDV": "somevalue"})
    assert out["THDV"] == " "                                  # OBJECTS ≠ ALIAS → neutralized
    out2 = conn._apply_write_when({"THDV": "somevalue"}, cfg.queries[0], stmt_type="INSERT",
                                  column_hints=hints, context={"SEC_TYPE": "ALIAS", "THDV": "somevalue"})
    assert out2["THDV"] == "somevalue"                         # ALIAS → applicable → kept
    out3 = conn._apply_write_when({"THDV": "somevalue"}, cfg.queries[0], stmt_type="INSERT",
                                  column_hints=hints, context={"THDV": "somevalue"})
    assert out3["THDV"] == "somevalue"                         # discriminator absent → fail open


@pytest.mark.asyncio
async def test_query_tokens_execute_roundtrip(pools: PoolRegistry) -> None:
    """End-to-end: a writable query with ``{{LOGIN}}`` binds the resolved (server) value and writes
    it — proving the rewrite → bind → execute path, not just the resolver."""
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="setname", writable=True, sql="UPDATE item SET name = {{LOGIN}} WHERE id = :id"),
        QueryDef(name="get", sql="SELECT name FROM item WHERE id = :id"),
    ])
    conn = SQLConnector("db", cfg, pools)
    await conn.execute("setname", {"id": 1}, user="alice")
    r = await conn.execute("get", {"id": 1})
    assert r.rows[0]["name"] == "ALICE"


def test_jdedate_coercion() -> None:
    """``_coerce_value(x, "jdedate")`` accepts ``date`` / ``datetime`` / ISO string / int —
    all collapse to CYYDDD. Out-of-range years (< 1900) return None (can't encode). The
    same path runs on read in Phase 5's `DynamicResultMapper` parity (deferred), so this
    is the symmetric write-time half — the migration's JDE-date columns roundtrip cleanly."""
    from datetime import date, datetime as dt
    from liberty.connectors.sql import _coerce_value, _to_jde_julian
    # 2026-05-18 → CYYDDD = 126138 ((2026-1900)*1000 + 138)
    assert _coerce_value(date(2026, 5, 18), "jdedate") == 126138
    assert _coerce_value(dt(2026, 5, 18, 12, 0, 0), "jdedate") == 126138
    assert _coerce_value("2026-05-18", "jdedate") == 126138
    # Already-Julian int passes through.
    assert _coerce_value(126138, "jdedate") == 126138
    assert _coerce_value("126138", "jdedate") == 126138
    # Empty / unparseable → None.
    assert _coerce_value("", "jdedate") is None
    assert _coerce_value(None, "jdedate") is None
    assert _coerce_value("not-a-date", "jdedate") is None
    # Year < 1900 can't survive the encoding.
    assert _to_jde_julian(date(1899, 12, 31)) is None
    # First and last days of a JDE year.
    assert _to_jde_julian(date(2000, 1, 1)) == 100001    # century 1, year 0, day 1
    assert _to_jde_julian(date(2024, 12, 31)) == 124366  # 2024 is a leap year


def test_jdetime_coercion_roundtrip() -> None:
    """``_coerce_value(x, "jdetime")`` collapses time / datetime / "HH:MM:SS" / HHMMSS-int to the
    JDE HHMMSS integer, and ``_from_jde_time`` decodes it back to "HH:MM:SS" on read — symmetric
    with jdedate. This is what lets an audit time column (UPMT) stamp the current time via
    SYSDATE + format=jdetime and render readably in the grid."""
    from datetime import time, datetime as dt
    from liberty.connectors.sql import _coerce_value, _to_jde_time, _from_jde_time
    # 14:30:52 → 143052
    assert _coerce_value(time(14, 30, 52), "jdetime") == 143052
    assert _coerce_value(dt(2026, 5, 18, 14, 30, 52), "jdetime") == 143052
    assert _coerce_value("14:30:52", "jdetime") == 143052
    assert _coerce_value("14:30", "jdetime") == 143000           # bare HH:MM → seconds 0
    assert _coerce_value("2026-05-18 14:30:52", "jdetime") == 143052
    assert _coerce_value(143052, "jdetime") == 143052            # already HHMMSS
    assert _coerce_value("143052", "jdetime") == 143052
    assert _coerce_value(time(0, 0, 0), "jdetime") == 0          # midnight
    # Empty / unparseable / out-of-range → None.
    assert _coerce_value("", "jdetime") is None
    assert _coerce_value(None, "jdetime") is None
    assert _coerce_value("not-a-time", "jdetime") is None
    assert _to_jde_time(995959) is None                          # hour 99 out of range
    # Read-side decode is the exact inverse.
    assert _from_jde_time(143052) == "14:30:52"
    assert _from_jde_time(0) == "00:00:00"
    assert _from_jde_time("143052") == "14:30:52"
    assert _from_jde_time(None) is None
    assert _from_jde_time(146099) == 146099                      # minute 60 invalid → raw value back


def test_infer_false_value_pairs() -> None:
    """The well-known v1 boolean pairs Y/N, 1/0, true/false (case-preserved). Everything else
    returns None — the operator sets ``DictionaryEntry.false_value`` explicitly for non-standard
    pairs like NOMASX1's 01/null user-status convention."""
    from liberty.connectors.dictionary import infer_false_value
    assert infer_false_value("Y") == "N"
    assert infer_false_value("y") == "n"
    assert infer_false_value("1") == "0"
    assert infer_false_value("true") == "false"
    assert infer_false_value("True") == "False"
    assert infer_false_value("TRUE") == "FALSE"
    # No inference — the operator must set false_value explicitly (or leave as null on uncheck).
    assert infer_false_value("01") is None
    assert infer_false_value("YES") is None
    assert infer_false_value("A") is None
    assert infer_false_value(None) is None
    assert infer_false_value("") is None


def test_resolve_rule_boolean_surfaces_false_value() -> None:
    """``resolve_rule`` exposes the BOOLEAN's false counterpart so the frontend dialog's
    checkbox knows what to send on uncheck. ``false_value`` is the operator's explicit
    override; falls back to ``infer_false_value(true_value)`` (Y→N etc.); omitted entirely
    when no obvious counterpart (the frontend then sends null — v1's default behaviour)."""
    from liberty.connectors.dictionary import DictionaryEntry, DictionaryFile
    d = DictionaryFile()
    # Explicit false_value wins
    e = DictionaryEntry(rules="BOOLEAN", rules_values="01", false_value="X")
    assert d.resolve_rule(e) == {"kind": "boolean", "true_value": "01", "false_value": "X"}
    # Standard Y → N inference (most common case)
    e = DictionaryEntry(rules="BOOLEAN", rules_values="Y")
    assert d.resolve_rule(e) == {"kind": "boolean", "true_value": "Y", "false_value": "N"}
    # No counterpart: 01 → no false_value key — frontend sends null on uncheck
    e = DictionaryEntry(rules="BOOLEAN", rules_values="01")
    assert d.resolve_rule(e) == {"kind": "boolean", "true_value": "01"}
    # Empty rules_values defaults true_value to "Y" → infers "N"
    e = DictionaryEntry(rules="BOOLEAN")
    assert d.resolve_rule(e) == {"kind": "boolean", "true_value": "Y", "false_value": "N"}


def test_resolve_rule_form_layer_auto_fill() -> None:
    """v1's `dd_rules` form-layer cases (SYSDATE / CURRENT_DATE / LOGIN) resolve to an
    ``auto_fill`` rule that carries a stable source id the frontend dispatches against its
    auth-builtins layer. PASSWORD and SEQUENCE / NN don't auto-fill — PASSWORD is driven by
    the `format = "password"` flag (masking only), and SEQUENCE / NN are server-side (the
    SQL connector fires them inside the INSERT transaction). Unknown / blank rules stay None
    so the existing widget-detection path isn't perturbed."""
    from liberty.connectors.dictionary import DictionaryEntry, DictionaryFile
    d = DictionaryFile()
    assert d.resolve_rule(DictionaryEntry(rules="SYSDATE")) == {"kind": "auto_fill", "source": "current_date"}
    # CURRENT_DATE was a retired alias of SYSDATE — the migrator normalises it, so the runtime no
    # longer recognises it directly (returns None like any unknown rule).
    assert d.resolve_rule(DictionaryEntry(rules="CURRENT_DATE")) is None
    # LOGIN — the current user's username (auth-installed at the frontend layer).
    assert d.resolve_rule(DictionaryEntry(rules="LOGIN")) == {"kind": "auto_fill", "source": "login_user"}
    # PASSWORD intentionally returns None — masking is driven by ``format = "password"``, not
    # by the rule kind. Treating it as auto_fill would seed the column with whatever the source
    # resolves to (typically the username), which is the v1 / v2 bug we already fixed.
    assert d.resolve_rule(DictionaryEntry(rules="PASSWORD")) is None
    # SEQUENCE is server-side (fired in SQLConnector._resolve_sequences during INSERT) — no auto_fill.
    assert d.resolve_rule(DictionaryEntry(rules="SEQUENCE", rules_values="1")) is None
    # NN — retired alias of SEQUENCE; the migrator normalises it, so it's just an unknown rule now.
    assert d.resolve_rule(DictionaryEntry(rules="NN", rules_values="1")) is None
    # Unknown rule still returns None (existing behaviour — widget-detection won't fire).
    assert d.resolve_rule(DictionaryEntry(rules="UNKNOWN_RULE")) is None
    # Blank / missing rule → None.
    assert d.resolve_rule(DictionaryEntry()) is None
    assert d.resolve_rule(DictionaryEntry(rules="")) is None


@pytest.mark.asyncio
async def test_boolean_rule_value_not_coerced_to_python_bool(pools: PoolRegistry) -> None:
    """Regression — a column with ``format = "boolean"`` *and* ``rules = "BOOLEAN"`` stores
    its true / false value as a **string** in the DB (``"Y"`` / ``"N"`` on NOMASX1's
    CSI_STATUS, ``"01"`` / null on user status). v2 must not coerce that bind to a Python
    ``bool``: asyncpg rejects ``True`` on a varchar column with ``expected str, got bool``
    (the user's actual error on LICENSE_CSI's UPDATE).

    The check lives in :meth:`SQLConnector._apply_form_rules` — when ``rule == "BOOLEAN"``,
    the type-coercion pass is skipped because the rule already tells us the column is
    string-typed. Pure ``format = "boolean"`` columns *without* a rule still coerce
    (a real PG ``bool`` column needs Python ``bool``)."""
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "CSI_STATUS": DictionaryEntry(format="boolean", rules="BOOLEAN", rules_values="Y", false_value="N"),
        # A pure-format column (no rule) still coerces — that path serves real PG bool columns.
        "ACTIVE": DictionaryEntry(format="boolean"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="upd", writable=True,
                 sql="UPDATE item SET status = :CSI_STATUS, name = :ACTIVE WHERE id = :ID_ORIGINAL"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    # Frontend sends the rule's true_value ("Y") on check, "N" on uncheck — both must stay as
    # strings on the bind so the driver hands a string to the varchar column.
    out = conn._apply_form_rules(
        {"CSI_STATUS": "Y", "ACTIVE": "true", "ID_ORIGINAL": "123"},
        cfg.queries[0], stmt_type="UPDATE", user="admin",
    )
    assert out["CSI_STATUS"] == "Y"      # not Python True — would break the varchar column
    assert out["ACTIVE"] is True          # no rule → coerced normally (real bool column path)
    # The :CSI_STATUS_ORIGINAL bind (if it existed) would also stay as a string — same code path.
    out = conn._apply_form_rules(
        {"CSI_STATUS": "N", "CSI_STATUS_ORIGINAL": "Y"}, cfg.queries[0], stmt_type="UPDATE", user="admin",
    )
    assert out["CSI_STATUS"] == "N" and out["CSI_STATUS_ORIGINAL"] == "Y"


@pytest.mark.asyncio
async def test_form_rule_boolean_substitutes_false_value(pools: PoolRegistry) -> None:
    """Backend safety net: a BOOLEAN-ruled column receiving NULL gets the rule's ``false_value``
    substituted before binding. Handles the NOMASX1 CSI_STATUS case (DB needs 'Y' / 'N', dialog
    might send null if the rule hasn't loaded yet, batch-edit grid sends raw text). Explicit
    ``false_value`` wins; the standard Y → N inference covers the common case."""
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        # Y / N (inferred) — most common
        "STATUS": DictionaryEntry(format="text", rules="BOOLEAN", rules_values="Y"),
        # Explicit false_value (operator override)
        "FLAG": DictionaryEntry(format="text", rules="BOOLEAN", rules_values="A", false_value="B"),
        # 01 / null (no inference, no override) — null passes through, v1 default
        "ACTIVE": DictionaryEntry(format="text", rules="BOOLEAN", rules_values="01"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="ins", writable=True,
                 sql="INSERT INTO item (id, name, status) VALUES (:STATUS, :FLAG, :ACTIVE)"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    # All three checked → true_value passes through.
    out = conn._apply_form_rules(
        {"STATUS": "Y", "FLAG": "A", "ACTIVE": "01"}, cfg.queries[0], stmt_type="INSERT", user="x",
    )
    assert out == {"STATUS": "Y", "FLAG": "A", "ACTIVE": "01"}
    # All three unchecked → null on the wire. STATUS → "N" (inferred), FLAG → "B" (explicit),
    # ACTIVE → still null (no false_value, no inference for "01").
    out = conn._apply_form_rules(
        {"STATUS": None, "FLAG": None, "ACTIVE": None}, cfg.queries[0], stmt_type="INSERT", user="x",
    )
    assert out == {"STATUS": "N", "FLAG": "B", "ACTIVE": None}


@pytest.mark.asyncio
async def test_sequence_resolved_via_dictionary_sequence_id(pools: PoolRegistry) -> None:
    """The SQL connector resolves a SEQUENCE-ruled column's ``rules_values`` as a *sequence id*
    (first-class entity in ``DictionaryFile.sequences``), not the raw query name. Mirrors the
    v1 → v2 migration where ``ly_sequence`` lands as ``[sequences.<id>]`` and entries reference
    them. The named query runs in the same write transaction as the INSERT."""
    from liberty.connectors.dictionary import DictionarySection, SequenceDef
    d = DictionaryFile(connectors={"db": DictionarySection(
        sequences={
            "item_next_id": SequenceDef(
                description="Next item id", query="item_next_id_q",
            ),
        },
        entries={
            "ID": DictionaryEntry(format="number", rules="SEQUENCE", rules_values="item_next_id"),
        },
    )})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="item_next_id_q", sql="SELECT COALESCE(MAX(id), 0) + 1 FROM item"),
        QueryDef(name="ins", writable=True, sql="INSERT INTO item (id, name) VALUES (:ID, 'seq')"),
        QueryDef(name="all", sql="SELECT id, name FROM item ORDER BY id"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    # Fixture has rows 1, 2, 3 → next id should be 4.
    r = await conn.execute("ins", {"ID": None}, column_hints=[ColumnHint(name="CREATED_AT"), ColumnHint(name="CREATED_ON"), ColumnHint(name="JDE_DATE"), ColumnHint(name="PLAIN")])
    assert r.rowcount == 1
    rows = (await conn.execute("all", column_hints=[
                ColumnHint(name="name", label="Item Name"),
                ColumnHint(name="ID", label="Identifier"),       # hint upper, result upper — fine
                ColumnHint(name="status", hidden=True),          # hint lower, result "STATUS"
            ])).rows
    assert rows[-1] == {"id": 4, "name": "seq"}


@pytest.mark.asyncio
async def test_form_rule_disabled_opts_out_of_inherited_rule(pools: PoolRegistry) -> None:
    """``rules = "DISABLED"`` short-circuits every form-rule on this column — used to opt
    out of an inherited dictionary rule for a specific screen (a bulk-import / archive /
    backfill that wants to keep the row's pre-computed audit / PK values). Type coercion
    still applies; only the rule substitution is disabled."""
    from liberty.connectors.dictionary import DictionarySection
    # The dictionary entry for AUDIT_USER says LOGIN — but the operator wants this
    # screen's INSERT to keep whatever the row carries (a v1-style archive load).
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "AUDIT_USER": DictionaryEntry(rules="DISABLED"),  # per-screen override (operator-edited)
        "AUDIT_DATE": DictionaryEntry(format="date", rules="DISABLED"),
        "ID": DictionaryEntry(format="number", rules="DISABLED"),  # also defuses any DEFAULT
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="ins", writable=True,
                 sql="INSERT INTO item (id, name, status) VALUES (:ID, :AUDIT_USER, :AUDIT_DATE)"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    out = conn._apply_form_rules(
        {"ID": "42", "AUDIT_USER": "imported-as-is", "AUDIT_DATE": "2024-01-01"},
        cfg.queries[0], stmt_type="INSERT", user="alice",
    )
    # AUDIT_USER kept as the caller supplied (would have been "ALICE" with LOGIN).
    assert out["AUDIT_USER"] == "imported-as-is"
    # ID still coerced (number format → int) — DISABLED suppresses *rules*, not types.
    assert out["ID"] == 42
    # AUDIT_DATE coerced to a Python date.
    from datetime import date
    assert out["AUDIT_DATE"] == date(2024, 1, 1)


@pytest.mark.asyncio
async def test_form_rule_sysdate_stamps_now(pools: PoolRegistry) -> None:
    """``rules = "SYSDATE"`` stamps local ``datetime.now()`` on an absent bind (one value per call,
    so every audit column in the same write lands on the same instant). (CURRENT_DATE — its retired
    alias — is normalised to SYSDATE by the migrator.)"""
    from datetime import datetime
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "CREATED": DictionaryEntry(format="datetime", rules="SYSDATE"),
        "UPDATED": DictionaryEntry(format="datetime", rules="SYSDATE"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="ins", writable=True,
                 sql="INSERT INTO item (id, name, status) VALUES (1, :CREATED, :UPDATED)"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    out = conn._apply_form_rules({"CREATED": None, "UPDATED": ""}, cfg.queries[0], stmt_type="INSERT", user="x")
    assert isinstance(out["CREATED"], datetime) and isinstance(out["UPDATED"], datetime)
    # Both columns get the *same* timestamp (one ``datetime.now`` per call).
    assert out["CREATED"] == out["UPDATED"]


@pytest.mark.asyncio
async def test_form_rule_password_encrypts_value(pools: PoolRegistry) -> None:
    """``rules = "PASSWORD"`` **encrypts** the value (reversible AES-GCM ``ENC:``) so the
    secret can be decrypted to connect — these are connection passwords, NOT login
    credentials, so they must never be one-way hashed. Idempotent on an already-``ENC:``
    value; blank → NULL; no master key → plaintext (not a failed save)."""
    from liberty.crypto import decrypt, is_encrypted
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "PWD": DictionaryEntry(format="password", rules="PASSWORD"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="ins", writable=True, sql="INSERT INTO item (id, name) VALUES (1, :PWD)"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)

    # With a master key → ENC: ciphertext that decrypts back to the plaintext.
    pools._master_key = "test-master-key"
    out = conn._apply_form_rules({"PWD": "hunter2"}, cfg.queries[0], stmt_type="INSERT", user="x")
    assert is_encrypted(out["PWD"]) and decrypt(out["PWD"], "test-master-key") == "hunter2"
    # Idempotent — re-saving an already-encrypted value passes it through unchanged.
    again = conn._apply_form_rules({"PWD": out["PWD"]}, cfg.queries[0], stmt_type="INSERT", user="x")
    assert again["PWD"] == out["PWD"]
    # Blank password → None (dialog drops blanks; the bind matches the dialog's intent).
    out = conn._apply_form_rules({"PWD": ""}, cfg.queries[0], stmt_type="INSERT", user="x")
    assert out["PWD"] is None
    # No master key → plaintext (read side's decrypt_or_keep passes it through; save never fails).
    pools._master_key = ""
    out = conn._apply_form_rules({"PWD": "hunter2"}, cfg.queries[0], stmt_type="INSERT", user="x")
    assert out["PWD"] == "hunter2"


@pytest.mark.asyncio
async def test_blank_password_preserved_on_update(pools: PoolRegistry) -> None:
    """A PASSWORD column submitted blank/omitted on an UPDATE must NOT overwrite the
    stored secret with NULL — its assignment is dropped from the SET clause so the
    existing value is preserved. A real new value is kept (and encrypted)."""
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "PWD": DictionaryEntry(format="password", rules="PASSWORD"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="upd", writable=True,
                 sql="UPDATE item SET name = :NAME, PWD = :PWD WHERE id = :ID_ORIGINAL"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    q = cfg.queries[0]

    # Blank → assignment + bind dropped (other columns still update).
    sql, params = conn._strip_blank_password_updates(q.sql, q, {"NAME": "x", "PWD": "", "ID_ORIGINAL": 1})
    assert "PWD = :PWD" not in sql and "PWD" not in params and "name = :NAME" in sql
    # Omitted entirely → also preserved.
    sql, _ = conn._strip_blank_password_updates(q.sql, q, {"NAME": "x", "ID_ORIGINAL": 1})
    assert "PWD = :PWD" not in sql
    # A real new value → kept; _apply_form_rules then encrypts it.
    sql, params = conn._strip_blank_password_updates(q.sql, q, {"NAME": "x", "PWD": "secret", "ID_ORIGINAL": 1})
    assert "PWD = :PWD" in sql and params["PWD"] == "secret"


@pytest.mark.asyncio
async def test_form_rule_default_fills_empty_on_insert_and_update(pools: PoolRegistry) -> None:
    """The dictionary entry's ``default`` seeds an empty bind on any SET-clause write
    (INSERT/UPDATE/MERGE) — this is what re-stamps audit constants like PID/JOBN on UPDATE,
    matching how LOGIN/SYSDATE already fire on every write. An explicit user value always wins,
    so editable defaults (FSTP/OUTQ) keep the value the dialog sends."""
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "STATUS": DictionaryEntry(default="active"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="ins", writable=True, sql="INSERT INTO item (id, status) VALUES (1, :STATUS)"),
        QueryDef(name="upd", writable=True, sql="UPDATE item SET status = :STATUS WHERE id = :ID_ORIGINAL"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    # INSERT + missing value → use default
    out = conn._apply_form_rules({"STATUS": None}, cfg.queries[0], stmt_type="INSERT", user="x")
    assert out["STATUS"] == "active"
    # INSERT + explicit value → keep it
    out = conn._apply_form_rules({"STATUS": "draft"}, cfg.queries[0], stmt_type="INSERT", user="x")
    assert out["STATUS"] == "draft"
    # UPDATE + missing/blank value → now fills the default (the audit-field fix)
    out = conn._apply_form_rules({"STATUS": None, "ID_ORIGINAL": 1}, cfg.queries[1], stmt_type="UPDATE", user="x")
    assert out["STATUS"] == "active"
    out = conn._apply_form_rules({"STATUS": "", "ID_ORIGINAL": 1}, cfg.queries[1], stmt_type="UPDATE", user="x")
    assert out["STATUS"] == "active"
    # UPDATE + explicit value → keep it (editable defaults aren't clobbered)
    out = conn._apply_form_rules({"STATUS": "draft", "ID_ORIGINAL": 1}, cfg.queries[1], stmt_type="UPDATE", user="x")
    assert out["STATUS"] == "draft"
    # The _ORIGINAL WHERE bind never gets a default — it carries the pre-edit key untouched
    out = conn._apply_form_rules({"STATUS": "x", "STATUS_ORIGINAL": None}, cfg.queries[1], stmt_type="UPDATE", user="x")
    assert out["STATUS_ORIGINAL"] is None


@pytest.mark.asyncio
async def test_form_rule_skips_original_suffix(pools: PoolRegistry) -> None:
    """The migration's ``_put`` WHERE-clause re-bindings use ``:NAME_ORIGINAL`` — these hold
    the row's *pre-edit* values and must not be overwritten by LOGIN / SYSDATE / DEFAULT
    (which would corrupt the WHERE). Type coercion still applies — the WHERE compares to a
    real column type."""
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "ID": DictionaryEntry(format="number"),
        "USR": DictionaryEntry(rules="LOGIN"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="upd", writable=True,
                 sql="UPDATE item SET name = :USR WHERE id = :ID_ORIGINAL"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    out = conn._apply_form_rules(
        {"USR": None, "ID_ORIGINAL": "42"}, cfg.queries[0], stmt_type="UPDATE", user="alice",
    )
    # SET clause's LOGIN bind got stamped (uppercased per v1 convention); WHERE clause's
    # _ORIGINAL got coerced (number) but *not* substituted by the rule (it's not the SET-clause column).
    assert out["USR"] == "ALICE"
    assert out["ID_ORIGINAL"] == 42


@pytest.mark.asyncio
async def test_form_rule_sequence_resolves_in_same_transaction(pools: PoolRegistry) -> None:
    """``rules = "SEQUENCE"`` / ``"NN"`` runs the named v2 query inside the *same* transaction
    as the INSERT — a separate ``MAX(col)+1`` query whose first column is the next number.
    The bind picks it up automatically; a caller-supplied explicit value still wins."""
    from liberty.connectors.dictionary import DictionarySection
    # The sequence query: SELECT COALESCE(MAX(id), 0) + 1 FROM item. Lives on the same
    # connector. ``rules_values`` names the v2 query (the migration resolved it from v1's
    # seq_id → seq_query_id → migrated query name).
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "ID": DictionaryEntry(format="number", rules="SEQUENCE", rules_values="item_next_id"),
        "NAME": DictionaryEntry(label="Name", format="text"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="item_next_id", sql="SELECT COALESCE(MAX(id), 0) + 1 AS next_id FROM item"),
        QueryDef(name="ins", writable=True,
                 sql="INSERT INTO item (id, name) VALUES (:ID, :NAME)"),
        QueryDef(name="all", sql="SELECT id, name FROM item ORDER BY id"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    # The fixture has rows 1, 2, 3 already → next id should be 4.
    r = await conn.execute("ins", {"ID": None, "NAME": "from-seq"}, column_hints=[ColumnHint(name="ID"), ColumnHint(name="NAME")])
    assert r.rowcount == 1
    rows = (await conn.execute("all", column_hints=[
                ColumnHint(name="name", label="Item Name"),
                ColumnHint(name="ID", label="Identifier"),       # hint upper, result upper — fine
                ColumnHint(name="status", hidden=True),          # hint lower, result "STATUS"
            ])).rows
    assert rows[-1] == {"id": 4, "name": "from-seq"}
    # A caller-supplied explicit value should NOT trigger the sequence — keeps the explicit value.
    r = await conn.execute("ins", {"ID": 99, "NAME": "explicit"}, column_hints=[ColumnHint(name="ID"), ColumnHint(name="NAME")])
    assert r.rowcount == 1
    rows = (await conn.execute("all", column_hints=[
                ColumnHint(name="name", label="Item Name"),
                ColumnHint(name="ID", label="Identifier"),       # hint upper, result upper — fine
                ColumnHint(name="status", hidden=True),          # hint lower, result "STATUS"
            ])).rows
    assert {"id": 99, "name": "explicit"} in rows
    # Two more INSERTs with NULL IDs — should land on 5 then 100 (max(99,4)+1, then +1).
    await conn.execute("ins", {"ID": None, "NAME": "from-seq-2"}, column_hints=[ColumnHint(name="ID"), ColumnHint(name="NAME")])
    await conn.execute("ins", {"ID": None, "NAME": "from-seq-3"}, column_hints=[ColumnHint(name="ID"), ColumnHint(name="NAME")])
    final = (await conn.execute("all", column_hints=[
                ColumnHint(name="name", label="Item Name"),
                ColumnHint(name="ID", label="Identifier"),       # hint upper, result upper — fine
                ColumnHint(name="status", hidden=True),          # hint lower, result "STATUS"
            ])).rows
    ids = sorted(r["id"] for r in final if r["name"].startswith("from-seq"))
    assert ids == [4, 100, 101]  # each call ran ``MAX(id) + 1`` in its own transaction


@pytest.mark.asyncio
async def test_sequence_fires_when_numeric_bind_is_zero(pools: PoolRegistry) -> None:
    """JDE has no NULLs — the form posts an unassigned numeric key as ``0`` (e.g. AUSEQNO=0), not
    NULL. A sequence number is never legitimately 0, so a posted 0 (int / float / "0") must still
    fire the SEQUENCE; only a real, non-zero value short-circuits it."""
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "ID": DictionaryEntry(format="number", rules="SEQUENCE", rules_values="item_next_id"),
        "NAME": DictionaryEntry(label="Name", format="text"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="item_next_id", sql="SELECT COALESCE(MAX(id), 0) + 1 AS next_id FROM item"),
        QueryDef(name="ins", writable=True, sql="INSERT INTO item (id, name) VALUES (:ID, :NAME)"),
        QueryDef(name="all", sql="SELECT id, name FROM item ORDER BY id"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    hints = [ColumnHint(name="ID"), ColumnHint(name="NAME")]
    # fixture has 1,2,3 → 0-bind should be reassigned to 4 (not kept as 0)
    await conn.execute("ins", {"ID": 0, "NAME": "zero-int"}, column_hints=hints)
    await conn.execute("ins", {"ID": "0", "NAME": "zero-str"}, column_hints=hints)
    rows = (await conn.execute("all", column_hints=hints)).rows
    seq = {r["name"]: r["id"] for r in rows}
    assert seq["zero-int"] == 4 and seq["zero-str"] == 5   # both got fresh sequence numbers
    assert 0 not in (seq["zero-int"], seq["zero-str"])


@pytest.mark.asyncio
async def test_resolved_binds_surfaces_sequence_assigned_pk(pools: PoolRegistry) -> None:
    """An INSERT whose PK the server fills from a SEQUENCE returns that value in
    ``resolved_binds`` (uppercased key) so a caller can chain a dependent child write to the
    parent's brand-new key. A caller-supplied explicit value is NOT echoed (nothing was assigned),
    and a non-sequence INSERT returns an empty ``resolved_binds``."""
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "ID": DictionaryEntry(format="number", rules="SEQUENCE", rules_values="item_next_id"),
        "NAME": DictionaryEntry(label="Name", format="text"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="item_next_id", sql="SELECT COALESCE(MAX(id), 0) + 1 AS next_id FROM item"),
        QueryDef(name="ins", writable=True, sql="INSERT INTO item (id, name) VALUES (:ID, :NAME)"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    hints = [ColumnHint(name="ID"), ColumnHint(name="NAME")]
    # Sequence-assigned PK → surfaced (fixture has 1,2,3 → next is 4).
    r = await conn.execute("ins", {"ID": None, "NAME": "from-seq"}, column_hints=hints)
    assert r.resolved_binds == {"ID": 4}
    assert r.to_dict()["resolved_binds"] == {"ID": 4}
    # Caller supplied the value → nothing was assigned → not echoed.
    r2 = await conn.execute("ins", {"ID": 50, "NAME": "explicit"}, column_hints=hints)
    assert r2.resolved_binds == {}


@pytest.mark.asyncio
async def test_form_rule_sequence_missing_query_logs_and_falls_through(pools: PoolRegistry, caplog) -> None:
    """A SEQUENCE rule pointing at a query that doesn't exist on this connector logs a
    warning and leaves the bind as NULL — the DB will reject the row if the column is NOT NULL,
    which surfaces the misconfiguration clearly without crashing on an unrelated request."""
    import logging
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "ID": DictionaryEntry(format="number", rules="SEQUENCE", rules_values="nope_not_a_query"),
    })})
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="ins", writable=True,
                 sql="INSERT INTO item (id, name) VALUES (:ID, 'x')"),
    ])
    conn = SQLConnector("db", cfg, pools, dictionary=d)
    with caplog.at_level(logging.WARNING, logger="liberty.connectors.sql"):
        r = await conn.execute("ins", {"ID": None}, column_hints=[ColumnHint(name="ID")])
        assert r.rowcount == 1
    # The warning names whichever of {sequence, query} failed to resolve. Phase 8 looks the id
    # up in ``DictionaryFile.sequences`` first; a missing entry there → "unknown sequence".
    assert any(
        "references unknown sequence" in rec.message or "references unknown query" in rec.message
        for rec in caplog.records
    )


# --------------------------------------------------------------------------- #
# Phase 8: runtime filter wrap. The migrator stores the inner SELECT clean; the
# SQL connector wraps dynamically based on caller-supplied filter params. Type-aware:
# text columns get operator support, non-text get a typed equals.
# --------------------------------------------------------------------------- #


def test_split_order_by_top_level() -> None:
    """``_split_order_by`` splits at the last top-level ORDER BY (depth 0 in parens). A
    subquery's ORDER BY isn't taken (depth > 0). When the SQL has no top-level ORDER BY,
    returns ``(sql, "")`` so the caller can compose unconditionally."""
    from liberty.connectors.sql import _split_order_by
    body, ob = _split_order_by("SELECT id, name FROM t ORDER BY name")
    assert body == "SELECT id, name FROM t" and ob == "name"
    # Subquery's ORDER BY left alone — last top-level is the outer one.
    body, ob = _split_order_by(
        "SELECT * FROM (SELECT id FROM t ORDER BY id) sub ORDER BY id DESC"
    )
    assert body.endswith(") sub") and ob == "id DESC"
    # No top-level ORDER BY → empty clause
    body, ob = _split_order_by("SELECT id FROM t")
    assert body == "SELECT id FROM t" and ob == ""


@pytest.mark.asyncio
async def test_filter_wrap_text_column_default_op_contains(pools: PoolRegistry) -> None:
    """A ``filter = true`` text column with no operator hint → ``contains`` predicate
    (``LOWER(col) LIKE LOWER('%v%')``). The wrap fires only because the caller sent a
    value; without it the stored SELECT runs unwrapped."""
    q = QueryDef(
        name="users", sql="SELECT id, name, status FROM item")
    conn = _connector(pools, q)
    # No filter param → unwrapped: returns all rows (3 in fixture).
    assert len(((await conn.execute("users", column_hints=[ColumnHint(name="name", filter=True)])).rows)) == 3
    # With a `name = "b"` filter → wraps with `contains` → matches just 'b'.
    rs = (await conn.execute("users", {"name": "b"}, column_hints=[ColumnHint(name="name", filter=True)])).rows
    assert [r["name"] for r in rs] == ["b"]
    # An operator hint: startsWith picks 'a' / 'b' / 'c' depending on input.
    rs = (await conn.execute("users", {"name": "a", "name_op": "startsWith"}, column_hints=[ColumnHint(name="name", filter=True)])).rows
    assert [r["name"] for r in rs] == ["a"]


@pytest.mark.asyncio
async def test_filter_wrap_non_text_column_typed_equals(pools: PoolRegistry) -> None:
    """A ``filter = true`` non-text column (here ``integer``) — the wrap emits a plain
    ``col = :bind`` and **coerces the bind to a Python int** before binding. asyncpg's
    strict type check rejects a string against an integer-typed param (the user's bug:
    ``invalid input for query argument $1: '10' ('str' object cannot be interpreted as
    an integer)``), so the Python-side coercion is what makes the comparison work on
    Postgres natively. The column index applies because there's no SQL CAST."""
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "id": DictionaryEntry(format="integer"),
    })})
    q = QueryDef(
        name="users", sql="SELECT id, name, status FROM item")
    conn = SQLConnector("db", SqlConnectorConfig(type="sql", pool="test", queries=[q]), pools, dictionary=d)
    rs = (await conn.execute("users", {"id": 2}, column_hints=[ColumnHint(name="id", filter=True)])).rows
    assert [r["id"] for r in rs] == [2]
    # The string "2" works too — the wrap helper coerces it to int(2) Python-side
    # before binding. SQLite is permissive so this would even work without coercion;
    # the real test is the dict-level coercion check below.
    rs = (await conn.execute("users", {"id": "2"}, column_hints=[ColumnHint(name="id", filter=True)])).rows
    assert [r["id"] for r in rs] == [2]
    # Direct check on ``_apply_filter_wrap`` itself: the returned params carry the
    # coerced int, not the original string. This is what fixes the asyncpg
    # ``'str' object cannot be interpreted as an integer`` error on Postgres.
    qdef = conn.get_query("users")
    new_sql, new_params = conn._apply_filter_wrap(
        "SELECT id, name, status FROM item", qdef, {"id": "10"}, stmt_type="SELECT",
        column_hints=[ColumnHint(name="id", filter=True)],
    )
    assert new_params == {"id": 10}    # str → int
    # And the SQL is wrapped with a plain ``col = :id`` (no CAST around the bind, so
    # asyncpg sends the int with its native type code and the index applies).
    assert "lib_flt.id = :id" in new_sql
    assert "CAST(:id" not in new_sql


@pytest.mark.asyncio
async def test_filter_wrap_multiple_active_columns_anded(pools: PoolRegistry) -> None:
    """Multiple active filter columns → ``AND``-ed predicates. Empty / null filter binds
    are dropped (no predicate for them) so the stored SELECT stays unencumbered when the
    operator only filters one column."""
    q = QueryDef(
        name="users",
        sql="SELECT id, name, status FROM item ORDER BY id")
    conn = _connector(pools, q)
    # Only `name` set → only one predicate fires
    rs = (await conn.execute("users", {"name": "a"}, column_hints=[
            ColumnHint(name="name", filter=True),
            ColumnHint(name="status", filter=True),
        ])).rows
    assert [r["name"] for r in rs] == ["a"]
    # Both → AND-ed
    rs = (await conn.execute("users", {"name": "a", "status": "on"}, column_hints=[
            ColumnHint(name="name", filter=True),
            ColumnHint(name="status", filter=True),
        ])).rows
    assert rs == [{"id": 1, "name": "a", "status": "on"}]
    # Empty string treated as no filter — picks up the other one only
    rs = (await conn.execute("users", {"name": "", "status": "off"}, column_hints=[
            ColumnHint(name="name", filter=True),
            ColumnHint(name="status", filter=True),
        ])).rows
    assert [r["name"] for r in rs] == ["c"]
    # ORDER BY preserved (the wrap re-attaches it)
    rs = (await conn.execute("users", {"name": ""}, column_hints=[
            ColumnHint(name="name", filter=True),
            ColumnHint(name="status", filter=True),
        ])).rows
    assert [r["id"] for r in rs] == [1, 2, 3]


@pytest.mark.asyncio
async def test_filter_wrap_resolves_format_from_dictionary(pools: PoolRegistry) -> None:
    """Regression: a filter-flagged column without an inline ``format`` on the hint must
    pick up the format from its dictionary entry (via ``col.dd``, or ``col.name`` when
    unset). Otherwise a numeric column gets the *text* operator path
    (``LOWER(integer)``) and Postgres rejects it — the exact error the user hit on the
    LICENSE_CSI nested table where ``LCA_CSI_ID`` was hinted as
    ``{ name = "LCA_CSI_ID", dd = "CSI_ID", filter = true }`` (format on the CSI_ID
    dictionary entry, not the hint).

    The dictionary's CSI_ID entry has ``format = "number"`` → typed equals path, no
    LOWER, and the column-side stays as its native int type so a btree index applies."""
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        # Dictionary says CSI_ID is a number — the column hint inherits this via `dd`.
        "CSI_ID": DictionaryEntry(format="number"),
    })})
    q = QueryDef(
        name="csi_list", sql="SELECT id, name, status FROM item")
    conn = SQLConnector("db", SqlConnectorConfig(type="sql", pool="test", queries=[q]), pools, dictionary=d)
    # A "contains" op on a number column would have failed pre-fix (LOWER(integer)).
    # Post-fix the runtime emits a typed equals regardless of the op the caller sent —
    # non-text columns ignore the operator hint and run as equals (the FilterPanel
    # already restricts the operator picker for non-text columns; this is defence-in-
    # depth for a stray op value from another caller).
    rs = (await conn.execute("csi_list", {"id": 2}, column_hints=[ColumnHint(name="id", dd="CSI_ID", filter=True)])).rows
    assert [r["id"] for r in rs] == [2]
    rs = (await conn.execute("csi_list", {"id": "2", "id_op": "contains"}, column_hints=[ColumnHint(name="id", dd="CSI_ID", filter=True)])).rows
    assert [r["id"] for r in rs] == [2]


@pytest.mark.asyncio
async def test_filter_wrap_strips_op_binds_from_sql(pools: PoolRegistry) -> None:
    """The ``:NAME_op`` value comes from the caller as a *signal* (which operator to use),
    not a bind that ends up in the SQL. The wrap reads it but doesn't emit it as a
    SQLAlchemy bind — confirms the migrated SQL no longer has ``:NAME_op`` cluttering it
    and the request-side ``_op`` doesn't trip the `text()` parser."""
    q = QueryDef(
        name="users", sql="SELECT id, name FROM item")
    conn = _connector(pools, q)
    # _op should be consumed by the wrap and not emit a `:name_op` bind — verify there
    # are no spurious errors when sending an op alongside the value.
    rs = (await conn.execute("users", {"name": "b", "name_op": "equals"}, column_hints=[ColumnHint(name="name", filter=True)])).rows
    assert [r["name"] for r in rs] == ["b"]


@pytest.mark.asyncio
async def test_filter_wrap_empty_not_empty_and_exclude(pools: PoolRegistry) -> None:
    """A filter's "is empty" / "is not empty" need no value (a text of blanks is empty), and "different from" keeps the
    rows with no value — on a text column and on a number one alike (a list of codes excluded)."""
    q = QueryDef(name="mixed", sql="SELECT 1 AS id, 'a' AS name, 10 AS code UNION ALL SELECT 2, NULL, NULL "
                                   "UNION ALL SELECT 3, '  ', 20 UNION ALL SELECT 4, 'b', 10 ORDER BY id")
    conn = _connector(pools, q)
    hints = [ColumnHint(name="name", filter=True), ColumnHint(name="code", format="integer", filter=True)]

    async def ids(**params: str) -> list[int]:
        return [r["id"] for r in (await conn.execute("mixed", params, column_hints=hints)).rows]

    assert await ids(name_op="empty") == [2, 3]
    assert await ids(name_op="notEmpty") == [1, 4]
    assert await ids(name="a", name_op="notEquals") == [2, 3, 4]
    assert await ids(code_op="empty") == [2]
    assert await ids(code_op="notEmpty") == [1, 3, 4]
    assert await ids(code="10", code_op="notEquals") == [2, 3]
    assert await ids(code="10", code_op="equals") == [1, 4]
    assert await ids(name_op="equals") == [1, 2, 3, 4]          # an operator that needs a value, sent without one


@pytest.mark.asyncio
async def test_filter_wrap_one_of_several_values(pools: PoolRegistry) -> None:
    """``in`` — a counted group with several values ticked (``a,b``): the rows equal to one of them, on a text and on a
    number column; ``equals`` keeps its whole value (a value holding a comma is not split)."""
    q = QueryDef(name="mixed2", sql="SELECT 1 AS id, 'a' AS name, 10 AS code UNION ALL SELECT 2, 'b', 20 "
                                    "UNION ALL SELECT 3, 'c', 30 UNION ALL SELECT 4, 'a,b', 40 ORDER BY id")
    conn = _connector(pools, q)
    hints = [ColumnHint(name="name", filter=True), ColumnHint(name="code", format="integer", filter=True)]

    async def ids(**params: str) -> list[int]:
        return [r["id"] for r in (await conn.execute("mixed2", params, column_hints=hints)).rows]

    assert await ids(name="a,b", name_op="in") == [1, 2]
    assert await ids(name=" a , c ", name_op="in") == [1, 3]
    assert await ids(code="10,30", code_op="in") == [1, 3]
    assert await ids(name="a,b", name_op="equals") == [4]            # equals: the whole value, comma included
    assert await ids(name=" , ", name_op="in") == [1, 2, 3, 4]       # no value left: no filter


# --------------------------------------------------------------------------- #
# JDE Julian date conversion on read (mirror of write-side `_coerce_value`).
# --------------------------------------------------------------------------- #


def test_from_jde_julian_helper() -> None:
    """``_from_jde_julian`` mirrors ``_to_jde_julian``: CYYDDD int → ``"YYYY-MM-DD"``
    ISO string. Pass-through on null / non-julian / out-of-range values so bad data
    surfaces instead of silently corrupting."""
    from liberty.connectors.sql import _from_jde_julian
    # 2026-05-18: (2026 - 1900) * 1000 + 138 = 126138
    assert _from_jde_julian(126138) == "2026-05-18"
    # 2024-12-31 (leap year, day 366)
    assert _from_jde_julian(124366) == "2024-12-31"
    # First day of the 21st century: 2000-01-01 → C=1, YY=00, DDD=001 = 100001
    assert _from_jde_julian(100001) == "2000-01-01"
    # String of digits — same conversion.
    assert _from_jde_julian("126138") == "2026-05-18"
    # 0 → "no date" in JDE; pass-through so the operator sees the raw 0
    assert _from_jde_julian(0) == 0
    # None → None
    assert _from_jde_julian(None) is None
    # Non-numeric → pass-through (returns raw)
    assert _from_jde_julian("not-a-date") == "not-a-date"
    # Out-of-range day → pass-through
    assert _from_jde_julian(126999) == 126999


@pytest.mark.asyncio
async def test_jdedate_columns_converted_to_iso_on_read(pools: PoolRegistry) -> None:
    """Columns whose resolved ``format`` is ``"jdedate"`` get their CYYDDD integers
    converted to ISO date strings on read — the grid shows ``"2026-05-18"`` instead of
    ``126138``. Round-trip with the write-side coercion: the dialog sends the ISO string
    back, ``_coerce_value`` re-encodes the CYYDDD integer on bind."""
    async with pools.engine("test").begin() as c:
        await c.execute(text("CREATE TABLE jde (id INTEGER, upmj INTEGER)"))
        await c.execute(text("INSERT INTO jde (id, upmj) VALUES (1, 126138), (2, 0), (3, NULL)"))
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "upmj": DictionaryEntry(format="jdedate"),
    })})
    q = QueryDef(name="all", sql="SELECT id, upmj FROM jde ORDER BY id")
    conn = SQLConnector("db", SqlConnectorConfig(type="sql", pool="test", queries=[q]), pools, dictionary=d)
    rs = (await conn.execute("all", column_hints=[ColumnHint(name="upmj")])).rows
    assert rs[0] == {"id": 1, "upmj": "2026-05-18"}
    # JDE 0 = "no date" → pass-through as-is so it's visible
    assert rs[1] == {"id": 2, "upmj": 0}
    # NULL stays NULL
    assert rs[2] == {"id": 3, "upmj": None}


def test_filter_predicate_trims_text_column_under_trim_strings() -> None:
    """The runtime filter wrap must honour the pool's ``trim_strings`` on TEXT columns — JDE
    CHAR(N) is blank-padded, so ``DTSY`` comes back ``'01      '`` and an ``equals`` filter
    binding ``'01'`` would never match the raw column. With trim on, the column side is wrapped
    in TRIM so the filter works without the query hand-TRIMming its SELECT. Numbers aren't padded,
    so they stay untrimmed (preserves index usage / typed binds)."""
    from liberty.connectors.sql import _build_filter_predicate

    # text + trim → TRIM(col); LIKE family too
    assert _build_filter_predicate("DTSY", "text", "equals", "postgresql", trim_text=True) == \
        "TRIM(lib_flt.DTSY) = CAST(:DTSY AS VARCHAR(4000))"
    assert "LOWER(TRIM(lib_flt.DTSY))" in _build_filter_predicate("DTSY", "text", "contains", "postgresql", trim_text=True)
    # text + no trim → raw column (default, unchanged behaviour)
    assert _build_filter_predicate("DTSY", "text", "equals", "postgresql") == \
        "lib_flt.DTSY = CAST(:DTSY AS VARCHAR(4000))"
    # numeric column is never trimmed, even with trim on
    assert _build_filter_predicate("AN8", "integer", "equals", "postgresql", trim_text=True) == "lib_flt.AN8 = :AN8"


@pytest.mark.asyncio
async def test_filter_bind_trimmed_to_match_trimmed_column() -> None:
    """End-to-end counterpart to the predicate test: a padded filter value (a right-justified JDE
    UDC code arrives as ``'      01'``) must match the ``TRIM()``'d column. The wrap trims BOTH the
    column and the bind, so the comparison is symmetric — without the bind trim the equals filter
    returns 0 rows (the bug the operator hit moving f0004 to read jdedwards directly)."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as c:
        await c.execute(text("CREATE TABLE f0004 (id INTEGER PRIMARY KEY, dtsy TEXT)"))
        await c.execute(text("INSERT INTO f0004 VALUES (1, '01'), (2, '02')"))
    pools = PoolRegistry({"on": PoolConfig(url="sqlite://", trim_strings=True)})
    pools.register_engine("on", engine)
    conn = SQLConnector("c", SqlConnectorConfig(type="sql", pool="on", queries=[
        QueryDef(name="get", sql="SELECT id, dtsy FROM f0004 ORDER BY id"),
    ]), pools)
    hints = [ColumnHint(name="dtsy", label="System", filter=True, format="text")]
    r = await conn.execute("get", {"dtsy": "      01", "dtsy_op": "equals"}, column_hints=hints)
    assert [row["id"] for row in r.rows] == [1]   # leading-space bind still matches TRIM(dtsy)='01'
    await engine.dispose()


def test_jsonable_number_coerces_decimal_to_json_number() -> None:
    """Postgres ``numeric``/Oracle ``NUMBER`` come back from the driver as ``Decimal``. The result
    layer serializes them as JSON numbers (not the string ``default=str`` would emit), so a
    ``numeric`` column returns ``123`` not ``"123"`` and queries don't need ``CAST(col AS INTEGER)``.
    Integral → int (lossless), fractional → float, non-finite → str, everything else untouched."""
    from decimal import Decimal
    from liberty.connectors.sql import _jsonable_number

    assert _jsonable_number(Decimal("123")) == 123 and isinstance(_jsonable_number(Decimal("123")), int)
    assert _jsonable_number(Decimal("123.00")) == 123 and isinstance(_jsonable_number(Decimal("123.00")), int)
    assert _jsonable_number(Decimal("-7")) == -7
    v = _jsonable_number(Decimal("1.5"))
    assert v == 1.5 and isinstance(v, float)
    # non-finite isn't a JSON number → string
    assert _jsonable_number(Decimal("NaN")) == "NaN"
    # non-Decimal passes through unchanged (identity for str / int / float / None)
    for x in ("abc", 42, 3.14, None):
        assert _jsonable_number(x) is x


@pytest.mark.asyncio
async def test_declared_param_wraps_as_optional_lookup_filter(pools: PoolRegistry) -> None:
    """A plain lookup query that declares a ``params`` entry gets an optional equality filter
    applied by the framework when a value is supplied — so the lookup query stays a plain
    ``SELECT col… FROM table`` (no lib_lkp wrap / CAST baked into the TOML). No value → all rows;
    value → filtered."""
    conn = _connector(pools, QueryDef(
        name="lkp",
        sql="SELECT id, name, status FROM item ORDER BY id",
        params=[ParamDef(name="status")],
    ))
    assert [r["id"] for r in (await conn.execute("lkp", {"status": "off"})).rows] == [3]      # filtered
    assert [r["id"] for r in (await conn.execute("lkp", {})).rows] == [1, 2, 3]                # no value → all
    assert [r["id"] for r in (await conn.execute("lkp", {"status": ""})).rows] == [1, 2, 3]    # empty → all


@pytest.mark.asyncio
async def test_declared_param_that_is_a_sql_bind_is_not_wrapped(pools: PoolRegistry) -> None:
    """When the declared param is already a ``:placeholder`` in the SQL, the author owns it — the
    framework must NOT also wrap it (which could reference a non-result column and error)."""
    conn = _connector(pools, QueryDef(
        name="own",
        sql="SELECT id, name FROM item WHERE status = :status ORDER BY id",
        params=[ParamDef(name="status")],
    ))
    assert [r["id"] for r in (await conn.execute("own", {"status": "on"})).rows] == [1, 2]


# ── summary (aggregate) view ──────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_summary_aggregate_groups_and_counts(pools: PoolRegistry) -> None:
    """``summary_dims`` wraps the read query into GROUP BY <dims> + COUNT(*) AS _count."""
    conn = _connector(pools, QueryDef(name="rows", sql="SELECT id, name, status FROM item ORDER BY id"))
    r = await conn.execute("rows", summary_dims=[("status", None)])
    assert {c.name for c in r.columns} == {"status", "_count"}
    by_status = {row["status"]: row["_count"] for row in r.rows}
    assert by_status == {"on": 2, "off": 1}


@pytest.mark.asyncio
async def test_summary_detail_filters_to_one_group(pools: PoolRegistry) -> None:
    """A detail request (``detail_filters``) returns just the rows of one group."""
    conn = _connector(pools, QueryDef(name="rows", sql="SELECT id, name, status FROM item ORDER BY id"))
    r = await conn.execute("rows", detail_filters=[("status", None, "on")])
    assert [row["id"] for row in r.rows] == [1, 2]


@pytest.mark.asyncio
async def test_summary_unknown_dimension_rejected(pools: PoolRegistry) -> None:
    """A dimension that isn't one of the screen's column hints is rejected (not interpolated)."""
    conn = _connector(pools, QueryDef(name="rows", sql="SELECT id, status FROM item"))
    with pytest.raises(StatementNotAllowedError):
        await conn.execute(
            "rows", summary_dims=[("bogus", None)],
            column_hints=[ColumnHint(name="id"), ColumnHint(name="status")],
        )


def test_aggregate_wrap_sql_shapes() -> None:
    """Unit-level: the generated SQL for a day bucket + identifier rejection."""
    from liberty.connectors.sql import _apply_aggregate_wrap, _apply_aggregate_detail_wrap
    sql = "SELECT seg, ts FROM t ORDER BY id DESC"
    agg = _apply_aggregate_wrap(sql, [("seg", None), ("ts", "day")], "postgres")
    assert 'COUNT(*) AS "_count"' in agg          # quoted: Oracle refuses an unquoted leading underscore
    assert "DATE_TRUNC('day', lib_agg.ts)::date AS ts" in agg
    assert "GROUP BY lib_agg.seg, DATE_TRUNC('day', lib_agg.ts)::date" in agg
    det = _apply_aggregate_detail_wrap(sql, [("seg", None, "g0"), ("ts", "day", "g1")], "postgres")
    assert "(lib_det.seg = :g0)" in det and "DATE_TRUNC('day', lib_det.ts)::date = :g1" in det
    assert det.rstrip().endswith("ORDER BY id DESC")  # original ORDER BY preserved
    with pytest.raises(StatementNotAllowedError):
        _apply_aggregate_wrap(sql, [("seg; DROP TABLE t", None)], "postgres")


@pytest.mark.asyncio
async def test_for_pool_routes_to_selected_pool(tmp_path) -> None:
    """A multi-pool connector runs the SAME query against different pools via ``for_pool`` —
    the shallow clone re-binds ``pool_name``; the allowed set is ``[pool] + pools``; a pool
    outside it is refused even if it exists in the registry."""
    from liberty.connectors.base import ConnectorError
    engines = {}
    for name, marker in (("prod", "PROD"), ("test", "TEST")):
        eng = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / (name + '.db')}")
        async with eng.begin() as c:
            await c.execute(text("CREATE TABLE t (v TEXT)"))
            await c.execute(text(f"INSERT INTO t (v) VALUES ('{marker}')"))
        engines[name] = eng
    pools = PoolRegistry({
        "prod": PoolConfig(url="sqlite://"),
        "test": PoolConfig(url="sqlite://"),
        "other": PoolConfig(url="sqlite://"),
    })
    for n, e in engines.items():
        pools.register_engine(n, e)
    q = QueryDef(name="get", sql="SELECT v FROM t")
    conn = SQLConnector("db", SqlConnectorConfig(type="sql", pool="prod", pools=["test"], queries=[q]), pools)

    assert (await conn.execute("get")).rows[0]["v"] == "PROD"               # default pool
    assert (await conn.for_pool("test").execute("get")).rows[0]["v"] == "TEST"  # override → other DB
    assert conn.pool_name == "prod"                                         # original unchanged
    assert conn.for_pool(None) is conn and conn.for_pool("prod") is conn    # no-op cases
    assert conn.allowed_pools == frozenset({"prod", "test"})
    with pytest.raises(ConnectorError, match="not one of this connector's pools"):
        conn.for_pool("other")   # exists in the registry but not this connector's set
    for e in engines.values():
        await e.dispose()


def test_describe_exposes_allowed_pools() -> None:
    pools = PoolRegistry({"a": PoolConfig(url="sqlite://"), "b": PoolConfig(url="sqlite://")})
    conn = SQLConnector("db", SqlConnectorConfig(type="sql", pool="a", pools=["b"],
                        queries=[QueryDef(name="q", sql="SELECT 1")]), pools)
    d = conn.describe()
    assert d["pool"] == "a"
    assert d["pools"] == ["a", "b"]   # sorted allowed pool names (identifiers, not URLs)


def test_oracle_thick_detection() -> None:
    """Thick is an app-wide (process-global) flag passed into the registry — not per pool."""
    thick = PoolRegistry(
        {
            "jde": PoolConfig(url="oracle+oracledb://u@h:1521/?service_name=X"),
            "app": PoolConfig(url="postgresql+asyncpg://u@h:5432/db"),
        },
        oracle_thick=True,
    )
    assert thick._oracle_thick is True
    thin = PoolRegistry({"jde": PoolConfig(url="oracle+oracledb://u@h:1521/?service_name=X")})
    assert thin._oracle_thick is False


@pytest.mark.asyncio
async def test_connector_runs_through_thick_adapter(tmp_path) -> None:
    """SQLConnector executes transparently through the ThickAsyncEngine adapter (sync engine +
    threadpool) — the exact path a thick Oracle pool takes for NNE, validated on sqlite."""
    from sqlalchemy import create_engine
    from liberty.connectors.thick_engine import ThickAsyncEngine
    db = tmp_path / "thick.db"
    sync = create_engine(f"sqlite:///{db}")
    with sync.begin() as c:
        c.execute(text("CREATE TABLE item (id INTEGER, name TEXT)"))
        c.execute(text("INSERT INTO item VALUES (1, 'a'), (2, 'b')"))
    pools = PoolRegistry({"p": PoolConfig(url=f"sqlite:///{db}")})
    pools.register_engine("p", ThickAsyncEngine(sync))       # inject a thick-style engine
    conn = SQLConnector("db", SqlConnectorConfig(type="sql", pool="p",
                        queries=[QueryDef(name="get", sql="SELECT id, name FROM item ORDER BY id")]), pools)
    r = await conn.execute("get")
    assert [row["name"] for row in r.rows] == ["a", "b"]     # rows flowed through the adapter
    assert r.columns[0].name == "id"
    await pools.dispose()


@pytest.mark.asyncio
async def test_connector_streams_through_thick_adapter(tmp_path) -> None:
    """execute_stream (NDJSON path) works through the ThickAsyncEngine adapter — mappings() +
    partitions() on the thick stream result mirror the SQLAlchemy streaming surface. Regression
    for the TableView grid load on a thick Oracle pool (was AttributeError: no 'mappings')."""
    from sqlalchemy import create_engine
    from liberty.connectors.sql import StreamDone, StreamMeta, StreamRows
    from liberty.connectors.thick_engine import ThickAsyncEngine
    db = tmp_path / "thick_stream.db"
    sync = create_engine(f"sqlite:///{db}")
    with sync.begin() as c:
        c.execute(text("CREATE TABLE item (id INTEGER, name TEXT)"))
        c.execute(text("INSERT INTO item VALUES (1, 'a'), (2, 'b'), (3, 'c')"))
    pools = PoolRegistry({"p": PoolConfig(url=f"sqlite:///{db}")})
    pools.register_engine("p", ThickAsyncEngine(sync))
    conn = SQLConnector("db", SqlConnectorConfig(type="sql", pool="p",
                        queries=[QueryDef(name="get", sql="SELECT id, name FROM item ORDER BY id")]), pools)
    events = [ev async for ev in conn.execute_stream("get", chunk_size=2)]
    assert isinstance(events[0], StreamMeta) and events[0].columns[0].name == "id"
    rows = [row for ev in events if isinstance(ev, StreamRows) for row in ev.rows]
    assert [r["name"] for r in rows] == ["a", "b", "c"]       # rows streamed through the adapter
    assert isinstance(events[-1], StreamDone) and events[-1].total == 3
    await pools.dispose()


@pytest.mark.asyncio
async def test_filter_wrap_range_bounds_on_a_hinted_column(pools: PoolRegistry) -> None:
    """``<COL>_from`` / ``<COL>_to`` (a dashboard period) bound a hinted column with ``>=`` / ``<=``,
    with or without the ``filter`` flag, typed like the column; a lone bound works too."""
    q = QueryDef(name="items", sql="SELECT id, name, status FROM item")
    conn = _connector(pools, q)
    hints = [ColumnHint(name="id", format="number")]          # no filter flag on purpose
    assert [r["id"] for r in (await conn.execute("items", {"id_from": "2", "id_to": "3"}, column_hints=hints)).rows] == [2, 3]
    assert [r["id"] for r in (await conn.execute("items", {"id_from": "3"}, column_hints=hints)).rows] == [3]
    assert [r["id"] for r in (await conn.execute("items", {"id_to": "1"}, column_hints=hints)).rows] == [1]
    # a text column bounds as text (ISO dates order correctly that way); blanks are ignored
    rows = (await conn.execute("items", {"name_from": "b", "name_to": "", "id_from": ""}, column_hints=[ColumnHint(name="name"), ColumnHint(name="id")])).rows
    assert [r["name"] for r in rows] == ["b", "c"]
    # the SQL carries the predicates with their own bind names
    sql, params = conn._apply_filter_wrap("SELECT id, name FROM item", q, {"id_from": "2", "id_to": "3"}, stmt_type="SELECT", column_hints=hints)
    assert "lib_flt.id >= :id_from" in sql and "lib_flt.id <= :id_to" in sql and params == {"id_from": 2, "id_to": 3}


def test_filter_wrap_date_only_end_bound_covers_the_whole_day(pools: PoolRegistry) -> None:
    """A period ending on a date: ``< next day`` — ``<= 2026-10-28`` would stop at 00:00 and drop the
    28th's rows (a date-time column, or a ``date`` one holding a time). A full timestamp, a start bound: as is."""
    from datetime import datetime as _dt
    q = QueryDef(name="h", sql="SELECT checked_at, day FROM health")
    conn = _connector(pools, q)
    hints = [ColumnHint(name="checked_at", format="datetime"), ColumnHint(name="day", format="date")]
    sql, params = conn._apply_filter_wrap(q.sql, q, {"checked_at_from": "2026-10-22", "checked_at_to": "2026-10-28"}, stmt_type="SELECT", column_hints=hints)
    assert "lib_flt.checked_at >= :checked_at_from" in sql and "lib_flt.checked_at < :checked_at_to" in sql
    assert params["checked_at_from"] == _dt(2026, 10, 22) and params["checked_at_to"] == _dt(2026, 10, 29)
    sql, params = conn._apply_filter_wrap(q.sql, q, {"checked_at_to": "2026-10-28T12:00:00"}, stmt_type="SELECT", column_hints=hints)
    assert "lib_flt.checked_at <= :checked_at_to" in sql and params["checked_at_to"] == _dt(2026, 10, 28, 12)
    from datetime import date as _date
    sql, params = conn._apply_filter_wrap(q.sql, q, {"day_from": "2026-10-28", "day_to": "2026-10-28"}, stmt_type="SELECT", column_hints=hints)
    assert "lib_flt.day >= :day_from" in sql and "lib_flt.day < :day_to" in sql
    assert params["day_from"] == _date(2026, 10, 28) and params["day_to"] == _date(2026, 10, 29)


def test_sysdate_stamp_keeps_the_dictionary_time_format_under_a_number_override(pools: PoolRegistry) -> None:
    """A screen showing a JDE time as ``format = "number"`` (F00950.FSUPMT, dd UPMT = jdetime +
    SYSDATE): an UPDATE that does not send it stamps the HHMMSS integer — not the raw datetime, which
    Oracle refused for the NUMBER column (ORA-00932, every "Update or insert" import of F00950)."""
    from liberty.connectors.dictionary import DictionaryFile
    dic = DictionaryFile.model_validate({"connectors": {"app": {"entries": {
        "UPMT": {"format": "jdetime", "rules": "SYSDATE"}, "UPMJ": {"format": "jdedate", "rules": "SYSDATE"}}}}})
    q = QueryDef(name="put", sql="UPDATE t SET FSUPMT = :FSUPMT, FSUPMJ = :FSUPMJ WHERE K = :K_ORIGINAL", writable=True)
    conn = SQLConnector("db", SqlConnectorConfig(type="sql", pool="test", queries=[q]), pools, dictionary=dic)
    hints = [ColumnHint(name="FSUPMT", dd="UPMT", format="number"), ColumnHint(name="FSUPMJ", dd="UPMJ", format="number")]
    out = conn._apply_form_rules({"FSUPMT": None, "FSUPMJ": None, "K_ORIGINAL": "1"}, q, stmt_type="UPDATE", user="u",
                                 column_hints=hints, dict_scope="app")
    assert isinstance(out["FSUPMT"], int) and 0 <= out["FSUPMT"] <= 235959
    assert isinstance(out["FSUPMJ"], int) and out["FSUPMJ"] > 100000          # CYYDDD
    # a value passed is kept (no stamp)
    out = conn._apply_form_rules({"FSUPMT": "101500", "FSUPMJ": None, "K_ORIGINAL": "1"}, q, stmt_type="UPDATE", user="u",
                                 column_hints=hints, dict_scope="app")
    assert out["FSUPMT"] in (101500, "101500")


def test_binary_values_are_json_safe() -> None:
    """A BLOB's bytes reach JSON: UTF-8 text as that text, binary as ``(binary, N bytes)`` — the
    encoder's UTF-8 decode failed on them (a bare HTTP 500 on F98OWSEC.SCSRVBLOBA)."""
    from fastapi.encoders import jsonable_encoder
    from liberty.connectors.sql import _jsonable_number
    assert _jsonable_number(b"plain text") == "plain text"
    assert _jsonable_number(bytes([0xFF, 0x00, 0x81])) == "(binary, 3 bytes)"
    assert _jsonable_number(memoryview(b"\xfe\xff")) == "(binary, 2 bytes)"
    assert jsonable_encoder({"blob": _jsonable_number(bytes(range(256)))}) == {"blob": "(binary, 256 bytes)"}
    assert _jsonable_number("text") == "text" and _jsonable_number(None) is None


def test_filter_period_reaches_the_column() -> None:
    """``filter_period`` (the preset a date filter's period opens on) is carried to the column the
    screen API serves, and left out when unset."""
    from liberty.connectors.dictionary import DictionaryFile
    from liberty.connectors.sql import _hint_to_dict
    d = _hint_to_dict(ColumnHint(name="check_date", format="date", filter=True, filter_period="last7"), DictionaryFile(), None)
    assert d["filter"] is True and d["filter_period"] == "last7"
    assert "filter_period" not in _hint_to_dict(ColumnHint(name="x", filter=True), DictionaryFile(), None)

    with pytest.raises(Exception):
        ColumnHint(name="x", filter_period="nextweek")


def test_a_column_says_what_narrows_its_own_lookup() -> None:
    """The base rule's lookup binds reach the page: the import's check asks for each row's own list (a child task by its
    view and parent), never for the whole list."""
    from liberty.connectors.sql import _hint_to_dict
    hint = ColumnHint(name="CHILD", lookup_param_binds=[{"param": "VIEW", "source": "VIEW_ID"}, {"param": "KIND", "value": "T"}])
    assert _hint_to_dict(hint, DictionaryFile(), None)["lookup_param_binds"] == [{"param": "VIEW", "source": "VIEW_ID"}, {"param": "KIND", "value": "T"}]
    assert "lookup_param_binds" not in _hint_to_dict(ColumnHint(name="x"), DictionaryFile(), None)


@pytest.mark.asyncio
async def test_period_binds_are_bound_as_dates(pools: PoolRegistry) -> None:
    """``:PERIOD_FROM`` & co. arrive as ISO text from the browser and bind as ``date`` objects
    (asyncpg refuses a string against a DATE column); other binds and non-ISO values pass through."""
    from datetime import date as _date
    q = QueryDef(name="p", sql="SELECT :PERIOD_FROM AS a, :PERIOD_TO AS b, :PREV_FROM AS c, :PERIOD_BASIS AS d, :OTHER AS e")
    conn = _connector(pools, q)
    bound = conn._build_params(q.sql, q, {"PERIOD_FROM": "2026-10-01", "PERIOD_TO": "2026-10-27", "PREV_FROM": "not-a-date", "PERIOD_BASIS": "doc", "OTHER": "2026-01-01"})
    assert bound["PERIOD_FROM"] == _date(2026, 10, 1) and bound["PERIOD_TO"] == _date(2026, 10, 27)
    assert bound["PREV_FROM"] == "not-a-date" and bound["PERIOD_BASIS"] == "doc" and bound["OTHER"] == "2026-01-01"
    assert bound["PREV_TO"] is None if "PREV_TO" in bound else True


@pytest.mark.asyncio
async def test_build_params_matches_binds_without_case(pools: PoolRegistry) -> None:
    """A declared default or a supplied value reaches its bind whatever the case: ``status``
    declared, ``:STATUS`` in the SQL (the editor and the migration differ)."""
    cfg = SqlConnectorConfig(type="sql", pool="test", queries=[
        QueryDef(name="q", sql="SELECT 1 WHERE :STATUS = :STATUS AND :Other = :Other", params=[ParamDef(name="status", default="open")]),
    ])
    conn = SQLConnector("db", cfg, pools)
    q = cfg.queries[0]
    assert conn._build_params(q.default_sql, q, None)["STATUS"] == "open"          # the declared default
    assert conn._build_params(q.default_sql, q, {"status": "closed"})["STATUS"] == "closed"
    assert conn._build_params(q.default_sql, q, {"STATUS": "x", "status": "y"})["STATUS"] == "x"   # exact wins
    assert conn._build_params(q.default_sql, q, {"other": 5})["Other"] == 5


def test_jdenumber_coercion() -> None:
    """``jdenumber`` + decimals: the real value the form sends → the stored integer (half up), and
    back on read; no decimals → a plain number; empty / None → None."""
    from liberty.connectors.sql import _coerce_value, _from_jde_number
    assert _coerce_value("123.45", "jdenumber", 2) == 12345
    assert _coerce_value(123.455, "jdenumber", 2) == 12346
    assert _coerce_value(-7, "jdenumber", 3) == -7000
    assert _coerce_value("12345", "jdenumber", None) == 12345
    assert _coerce_value("", "jdenumber", 2) is None and _coerce_value(None, "jdenumber", 2) is None
    assert _from_jde_number(12345, 2) == 123.45 and _from_jde_number(12300, 2) == 123 and _from_jde_number(None, 2) is None
    assert _from_jde_number(12345, None) == 12345 and _from_jde_number("x", 2) == "x"


@pytest.mark.asyncio
async def test_jdenumber_columns_scaled_on_read_and_in_filters(pools: PoolRegistry) -> None:
    """A column whose dictionary entry is ``jdenumber`` with 2 decimals reads as the real amount
    (``12345`` → ``123.45``), the wire column carries ``decimals``, and a filter typed in real units
    is bound as the stored integer."""
    async with pools.engine("test").begin() as c:
        await c.execute(text("CREATE TABLE amt (id INTEGER, rpag INTEGER)"))
        await c.execute(text("INSERT INTO amt (id, rpag) VALUES (1, 12345), (2, 100), (3, NULL)"))
    from liberty.connectors.dictionary import DictionarySection
    d = DictionaryFile(connectors={"db": DictionarySection(entries={
        "rpag": DictionaryEntry(label="Gross Amount", format="jdenumber", decimals=2),
    })})
    q = QueryDef(name="all", sql="SELECT id, rpag FROM amt ORDER BY id")
    conn = SQLConnector("db", SqlConnectorConfig(type="sql", pool="test", queries=[q]), pools, dictionary=d)
    res = await conn.execute("all", column_hints=[ColumnHint(name="rpag", filter=True)])
    assert [r["rpag"] for r in res.rows] == [123.45, 1, None]
    col = next(c for c in res.columns if c.name == "rpag")
    assert col.to_dict()["decimals"] == 2 and col.format == "jdenumber" and col.label == "Gross Amount"
    # a filter in real units: 123.45 equals the stored 12345
    res = await conn.execute("all", {"rpag": "123.45", "rpag_op": "equals"}, column_hints=[ColumnHint(name="rpag", filter=True)])
    assert [r["id"] for r in res.rows] == [1]
    res = await conn.execute("all", {"rpag_from": "1", "rpag_to": "2"}, column_hints=[ColumnHint(name="rpag", filter=True)])
    assert [r["id"] for r in res.rows] == [2]


@pytest.mark.asyncio
async def test_wraps_refer_to_a_reserved_word_column_quoted(pools: PoolRegistry) -> None:
    """A result column named like a reserved word (``ULUSER "USER"`` on JD Edwards; ``"ORDER"``
    here) exists only quoted, and cannot name a bind either: the screen filter wrap, the
    dictionary-bind wrap and the data-scope wrap all referred to it bare (ORA-01747)."""
    from liberty.auth.scope import DataScope

    q = QueryDef(name="aliased", sql='SELECT id, name AS "ORDER", status FROM item')
    conn = _connector(pools, q)
    hints = [ColumnHint(name="ORDER", filter=True)]
    # the screen's column filter: equals, the default contains, a range bound
    rows = (await conn.execute("aliased", {"ORDER": "b", "ORDER_op": "equals"}, column_hints=hints)).rows
    assert [r["ORDER"] for r in rows] == ["b"]
    assert [r["ORDER"] for r in (await conn.execute("aliased", {"ORDER": "c"}, column_hints=hints)).rows] == ["c"]
    assert [r["ORDER"] for r in (await conn.execute("aliased", {"ORDER_from": "b"}, column_hints=hints)).rows] == ["b", "c"]
    # a dictionary bind (a dashboard's filter, the assistant's `filters`), with and without the hint
    assert [r["ORDER"] for r in (await conn.execute("aliased", dd_binds={"ORDER": "a"}, column_hints=hints)).rows] == ["a"]
    assert [r["ORDER"] for r in (await conn.execute("aliased", dd_binds={"ORDER": "a"})).rows] == ["a"]
    # the data scope of the caller
    scope = DataScope.from_claims([[{"column": "ORDER", "values": ["a", "c"]}]])
    assert [r["ORDER"] for r in (await conn.execute("aliased", scope=scope)).rows] == ["a", "c"]
    assert [r["ORDER"] for r in (await conn.execute("aliased", column_hints=hints, scope=scope)).rows] == ["a", "c"]
    # a column that is not a reserved word is written as before
    plain = QueryDef(name="plain", sql="SELECT id, name, status FROM item")
    conn2 = _connector(pools, plain)
    assert [r["name"] for r in (await conn2.execute("plain", {"name": "b"}, column_hints=[ColumnHint(name="name", filter=True)])).rows] == ["b"]


@pytest.mark.asyncio
async def test_a_form_only_column_is_in_the_form_not_the_grid(pools: PoolRegistry) -> None:
    """``form_only``: hidden in the grid by default (its Columns menu still offers it), shown in the record form — where
    ``hidden`` hides it in both."""
    from liberty.connectors.dictionary import DictionaryFile
    from liberty.web.screens import _resolve_screen_field

    conn = _connector(pools, QueryDef(name="all", sql="SELECT id, name, status FROM item ORDER BY id"))
    hints = [ColumnHint(name="name", form_only=True), ColumnHint(name="status", hidden=True)]
    result = await conn.execute("all", column_hints=hints)
    by_name = {c.name: c for c in result.columns}
    assert by_name["name"].hidden is True and by_name["status"].hidden is True        # the grid: both hidden at first
    by_hint = {h.name: h for h in hints}
    field = lambda n: _resolve_screen_field({"name": n}, column_hints=by_hint, connector="db", language=None, dictionary=DictionaryFile())  # noqa: E731
    assert field("name")["hidden"] is False and field("status")["hidden"] is True     # the form: only the hidden one hidden
