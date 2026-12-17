"""``/api/dashboards`` route tests — chart-reference resolution, permission filtering of widgets,
the ``/info`` summary, and ``/admin/reload`` re-reads."""
from __future__ import annotations

import asyncio
import textwrap
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from liberty.auth.db import AuthDatabase
from liberty.auth.service import AuthService
from liberty.config import (
    AISettings,
    AppSettings,
    AuthSettings,
    ChartSettings,
    ConnectorSettings,
    DashboardSettings,
    Settings,
)
from liberty.connectors.config import PoolConfig
from liberty.connectors.db import PoolRegistry
from liberty.main import create_app

JWT_SECRET = "web-dash-test-secret"


def _connectors_toml(db_url: str) -> str:
    return textwrap.dedent(
        f"""
        [pools.default]
        url = "{db_url}"

        [connectors.app1]
        type = "sql"
        pool = "default"
        [[connectors.app1.queries]]
        name = "users_get"
        sql = "SELECT 1 AS id"
        [[connectors.app1.queries]]
        name = "secret_get"
        sql = "SELECT 1 AS id"
        """
    )


def _charts_toml() -> str:
    """A saved chart that a dashboard widget references by id — `users_per_app` lives on the
    readable query, so its widget surfaces to the `user` role."""
    return textwrap.dedent(
        """
        [charts.app1.users_per_app]
        label = "Users per app"
        query = "users_get"

          [charts.app1.users_per_app.spec]
          type = "bar"
          x = "APPS_ID"
          y = ["USR_ID"]
          aggregation = "count"
        """
    )


def _dashboards_toml() -> str:
    """Three widgets exercise everything in slice 3a:
    - A chart by id (resolves through charts.toml — readable by `user`)
    - An inline-spec chart (readable too)
    - A KPI widget against the `secret_get` query — the `user` role can't read it, so the
      widget drops out of the catalog (the dashboard still surfaces with two widgets).
    """
    # All dashboards live in scope `app1`; the `chart = "users_per_app"` reference resolves within
    # that scope (charts are now [charts.<scope>.<id>]). Public ids are the qualified `app1.<id>`.
    return textwrap.dedent(
        """
        [dashboards.app1.security_overview]
        label = "Security Overview"
        description = "Users + assignments at a glance"

          [[dashboards.app1.security_overview.widgets]]
          type = "chart"
          chart = "users_per_app"
          col_span = 6

          [[dashboards.app1.security_overview.widgets]]
          type = "chart"
          label = "Users by status"
          connector = "app1"
          query = "users_get"
          col_span = 6

            [dashboards.app1.security_overview.widgets.spec]
            type = "pie"
            x = "USR_STATUS"
            y = ["USR_ID"]
            aggregation = "count"

          [[dashboards.app1.security_overview.widgets]]
          type = "kpi"
          label = "Hidden users"
          connector = "app1"
          query = "secret_get"
          column = "USR_ID"
          aggregation = "count"
          compare_previous = true
          col_span = 3

        # The nomaflow controls: a jobs widget (superuser only) beside a readable chart.
        [dashboards.app1.runs_panel]
        label = "Runs"

          [[dashboards.app1.runs_panel.widgets]]
          type = "jobs"
          label = "Jobs"
          tags = ["main"]
          max_rows = 5
          col_span = 6

          [[dashboards.app1.runs_panel.widgets]]
          type = "chart"
          chart = "users_per_app"
          col_span = 6

        # A second dashboard that references a chart that DOESN'T exist — should drop the widget
        # with a warning and surface the dashboard with empty widgets.
        [dashboards.app1.orphan]
        label = "Orphan"

          [[dashboards.app1.orphan.widgets]]
          type = "chart"
          chart = "ghost"
          col_span = 12

        # Table widgets — one on a readable query, one on `secret_get` (pruned for `user`).
        [dashboards.app1.ops]
        label = "Ops"
        period = { dd = "SALES_DATE", default = "lastMonth", basis = [{ value = "doc", label = "Document date", dd = "SALES_DATE", l = { fr = "Date du document" } }, { value = "paid", label = "Paid on", column = "PAID_ON" }] }

          [[dashboards.app1.ops.widgets]]
          type = "table"
          label = "Users"
          connector = "app1"
          query = "users_get"
          columns = ["USR_ID", "USR_NAME"]
          max_rows = 25
          col_span = 12
          row_span = 3

          [[dashboards.app1.ops.widgets]]
          type = "table"
          label = "Secret rows"
          connector = "app1"
          query = "secret_get"
          col_span = 12
        """
    )


def _seed(db_url: str) -> None:
    async def go() -> None:
        pools = PoolRegistry({"default": PoolConfig(url=db_url)})
        db = AuthDatabase(pools, "default")
        await db.create_schema()
        async with db.session() as s:
            svc = AuthService(s)
            await svc.get_or_create_role("admin", permissions=["*"])
            await svc.get_or_create_role("user", permissions=["sql:app1:users_get"])
            await svc.create_user("admin", password="adminpw", is_superuser=True, roles=["admin"])
            await svc.create_user("user", password="userpw", roles=["user"])
            await svc.create_user("nobody", password="nobodypw")
        await pools.dispose()

    asyncio.run(go())


@pytest.fixture
def app(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    (tmp_path / "connectors.toml").write_text(_connectors_toml(db_url))
    (tmp_path / "charts.toml").write_text(_charts_toml())
    (tmp_path / "dashboards.toml").write_text(_dashboards_toml())
    _seed(db_url)
    settings = Settings(
        app=AppSettings(static_dir=""),
        connectors=ConnectorSettings(config_path=Path(tmp_path / "connectors.toml")),
        charts=ChartSettings(config_path=Path(tmp_path / "charts.toml")),
        dashboards=DashboardSettings(config_path=Path(tmp_path / "dashboards.toml")),
        auth=AuthSettings(backend="db", jwt_secret=JWT_SECRET, pool="default"),
        ai=AISettings(enabled=False),
    )
    return create_app(settings)


def _h(client: TestClient, username: str) -> dict[str, str]:
    tok = client.post("/auth/login", json={"username": username, "password": f"{username}pw"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_list_dashboards_admin_resolves_chart_refs(app) -> None:
    """Admin sees both dashboards. The reference widget gets the saved chart's connector/query/spec
    inlined server-side — the wire payload is uniform regardless of how the operator authored it."""
    with TestClient(app) as client:
        r = client.get("/api/dashboards", headers=_h(client, "admin"))
        assert r.status_code == 200
        dashboards = r.json()["dashboards"]
        # `security_overview` has 3 widgets; `orphan`'s sole widget references a missing chart → dropped
        sec = next(d for d in dashboards if d["id"] == "app1.security_overview")
        assert sec["label"] == "Security Overview" and sec["description"] == "Users + assignments at a glance"
        assert len(sec["widgets"]) == 3
        # The reference widget has the saved chart's bits inlined + the saved chart's label
        ref = sec["widgets"][0]
        assert ref["type"] == "chart" and ref["chart_id"] == "users_per_app"
        assert ref["connector"] == "app1" and ref["query"] == "users_get"
        assert ref["spec"]["type"] == "bar" and ref["spec"]["x"] == "APPS_ID"
        assert ref["label"] == "Users per app"  # inherited from the saved chart
        # The inline widget keeps its own label + inline spec
        inline = sec["widgets"][1]
        assert inline["type"] == "chart" and "chart_id" not in inline
        assert inline["label"] == "Users by status" and inline["spec"]["type"] == "pie"
        # The KPI is there for admin (admin has *)
        kpi = sec["widgets"][2]
        assert kpi["type"] == "kpi" and kpi["aggregation"] == "count" and kpi["column"] == "USR_ID"
        assert kpi["compare_previous"] is True          # echoed only when set (the default is left out)
        ops_kpis = [w for w in next(d for d in dashboards if d["id"] == "app1.ops")["widgets"] if w["type"] == "kpi"]
        assert all("compare_previous" not in w for w in ops_kpis)
        # `orphan` has the unresolved reference dropped — the dashboard surfaces with no widgets
        orphan = next(d for d in dashboards if d["id"] == "app1.orphan")
        assert orphan["widgets"] == []


def test_list_dashboards_filters_unreadable_widgets(app) -> None:
    """The `user` role can read `users_get` but not `secret_get` → the KPI drops out. The
    dashboard surfaces with the remaining two chart widgets."""
    with TestClient(app) as client:
        dashboards = client.get("/api/dashboards", headers=_h(client, "user")).json()["dashboards"]
        sec = next(d for d in dashboards if d["id"] == "app1.security_overview")
        # 3 widgets in TOML → 2 here (KPI on secret_get pruned)
        assert [w["type"] for w in sec["widgets"]] == ["chart", "chart"]
        # `nobody` has no perms → both chart widgets drop too
        ds = client.get("/api/dashboards", headers=_h(client, "nobody")).json()["dashboards"]
        sec = next(d for d in ds if d["id"] == "app1.security_overview")
        assert sec["widgets"] == []


def test_table_widget_admin_sees_full_shape(app) -> None:
    with TestClient(app) as client:
        ops = client.get("/api/dashboards/app1.ops", headers=_h(client, "admin")).json()
        assert [w["type"] for w in ops["widgets"]] == ["table", "table"]
        t = ops["widgets"][0]
        assert t["connector"] == "app1" and t["query"] == "users_get"
        assert t["columns"] == ["USR_ID", "USR_NAME"] and t["max_rows"] == 25
        assert t["col_span"] == 12 and t["row_span"] == 3


def test_table_widget_pruned_by_permission(app) -> None:
    """`user` can read `users_get` but not `secret_get` → only the first table survives."""
    with TestClient(app) as client:
        ops = client.get("/api/dashboards/app1.ops", headers=_h(client, "user")).json()
        assert [w["label"] for w in ops["widgets"]] == ["Users"]
        ops = client.get("/api/dashboards/app1.ops", headers=_h(client, "nobody")).json()
        assert ops["widgets"] == []


def test_get_one_dashboard_404_on_unknown(app) -> None:
    with TestClient(app) as client:
        h = _h(client, "admin")
        r = client.get("/api/dashboards/app1.security_overview", headers=h)
        assert r.status_code == 200 and r.json()["id"] == "app1.security_overview"
        assert client.get("/api/dashboards/app1.ghost", headers=h).status_code == 404


def test_dashboards_require_auth(app) -> None:
    with TestClient(app) as client:
        assert client.get("/api/dashboards").status_code == 401
        assert client.get("/api/dashboards/app1.security_overview").status_code == 401


def test_info_reports_dashboards(app) -> None:
    with TestClient(app) as client:
        info = client.get("/info").json()
        # security_overview + runs_panel + orphan + ops
        assert info["dashboards"] == {"total": 4}


def test_reload_rereads_dashboards(app, tmp_path) -> None:
    with TestClient(app) as client:
        h = _h(client, "admin")
        (tmp_path / "dashboards.toml").write_text("")
        r = client.post("/admin/reload", headers=h)
        assert r.status_code == 200 and r.json()["dashboards"] == []
        assert client.get("/api/dashboards", headers=h).json()["dashboards"] == []


# --- dashboard filters (Phase 8 slice 3b) ---------------------------------- #


def test_filter_surfaced_when_caller_can_read_options(tmp_path) -> None:
    """The filter bar appears for callers who can read its options query (and have at least
    one readable widget). Caller without permission on the options query → filter dropped; the
    dashboard itself still renders with its widgets."""
    import asyncio
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    (tmp_path / "connectors.toml").write_text(_connectors_toml(db_url))
    (tmp_path / "charts.toml").write_text("")  # no charts; filter is inline
    (tmp_path / "dashboards.toml").write_text(textwrap.dedent("""
        [dashboards.app1.ov]
        label = "Overview"

          [[dashboards.app1.ov.filters]]
          id = "app"
          label = "Application"
          dictionary_key = "APPS_ID"

            [dashboards.app1.ov.filters.options]
            connector = "app1"
            query = "users_get"
            value_column = "APPS_ID"
            label_column = "APPS_NAME"

          [[dashboards.app1.ov.widgets]]
          type = "kpi"
          label = "Users"
          connector = "app1"
          query = "users_get"
          column = "USR_ID"
          aggregation = "count"
    """))

    async def go() -> None:
        pools = PoolRegistry({"default": PoolConfig(url=db_url)})
        db = AuthDatabase(pools, "default")
        await db.create_schema()
        async with db.session() as s:
            svc = AuthService(s)
            await svc.get_or_create_role("admin", permissions=["*"])
            await svc.get_or_create_role("user", permissions=["sql:app1:users_get"])
            await svc.create_user("admin", password="adminpw", is_superuser=True, roles=["admin"])
            await svc.create_user("user", password="userpw", roles=["user"])
            await svc.create_user("nobody", password="nobodypw")
        await pools.dispose()

    asyncio.run(go())
    settings = Settings(
        app=AppSettings(static_dir=""),
        connectors=ConnectorSettings(config_path=Path(tmp_path / "connectors.toml")),
        charts=ChartSettings(config_path=Path(tmp_path / "charts.toml")),
        dashboards=DashboardSettings(config_path=Path(tmp_path / "dashboards.toml")),
        auth=AuthSettings(backend="db", jwt_secret=JWT_SECRET, pool="default"),
        ai=AISettings(enabled=False),
    )
    app = create_app(settings)
    with TestClient(app) as client:
        # Admin: filter surfaces with full options block
        d = client.get("/api/dashboards/app1.ov", headers=_h(client, "admin")).json()
        assert "filters" in d and len(d["filters"]) == 1
        f = d["filters"][0]
        assert f["id"] == "app" and f["dictionary_key"] == "APPS_ID"
        assert f["options"]["value_column"] == "APPS_ID" and f["options"]["label_column"] == "APPS_NAME"
        # user: can read users_get → both widget AND filter (filter's options query == widget's query)
        d = client.get("/api/dashboards/app1.ov", headers=_h(client, "user")).json()
        assert len(d["filters"]) == 1 and len(d["widgets"]) == 1
        # nobody: neither → no filter (key omitted), no widgets
        d = client.get("/api/dashboards/app1.ov", headers=_h(client, "nobody")).json()
        assert "filters" not in d and d["widgets"] == []


def test_dashboard_period_is_on_the_wire(app) -> None:
    """A dashboard's period rides in the catalog as declared; a dashboard without one carries no key."""
    with TestClient(app) as client:
        h = _h(client, "admin")
        d = client.get("/api/dashboards/app1.ops", headers=h).json()
        assert d["period"] == {
            "dd": "SALES_DATE", "default": "lastMonth",
            "basis": [{"value": "doc", "label": "Document date", "dd": "SALES_DATE"}, {"value": "paid", "label": "Paid on", "column": "PAID_ON"}],
        }
        assert "period" not in client.get("/api/dashboards/app1.security_overview", headers=h).json()
        # each date in the reader's language (its `l`), the declared label where it has none
        fr = client.get("/api/dashboards/app1.ops", headers={**h, "X-Liberty-Lang": "fr"}).json()["period"]["basis"]
        assert [b["label"] for b in fr] == ["Date du document", "Paid on"] and all("l" not in b for b in fr)


def test_export_dashboard_as_xlsx_and_pdf(app) -> None:
    """The export runs the readable widgets with the bar's picks: one sheet per widget, the KPIs
    together; a pruned widget is absent; the PDF needs the reports extra."""
    import io

    from openpyxl import load_workbook

    with TestClient(app) as client:
        h = _h(client, "admin")
        r = client.post("/api/dashboards/app1.security_overview/export", json={"format": "xlsx"}, headers=h)
        assert r.status_code == 200 and r.headers["content-disposition"].endswith('filename="Security_Overview.xlsx"')
        assert load_workbook(io.BytesIO(r.content)).sheetnames == ["Users per app", "Users by status", "Key figures"]
        r = client.post("/api/dashboards/app1.security_overview/export", json={"format": "xlsx"}, headers=_h(client, "user"))
        assert load_workbook(io.BytesIO(r.content)).sheetnames == ["Users per app", "Users by status"]      # the KPI on secret_get is pruned
        r = client.post("/api/dashboards/app1.ops/export", json={"format": "xlsx", "filters": {"x": "1"}, "period": {"from": "2026-09-01", "to": "2026-09-30", "basis": "paid"}}, headers=h)
        assert r.status_code == 200 and load_workbook(io.BytesIO(r.content)).sheetnames == ["Users", "Secret rows"]
        assert client.post("/api/dashboards/app1.nope/export", json={"format": "xlsx"}, headers=h).status_code == 404
        assert client.post("/api/dashboards/app1.ops/export", json={"format": "xlsx", "bogus": 1}, headers=h).status_code == 422
        r = client.post("/api/dashboards/app1.ops/export", json={"format": "pdf", "period": {"from": "2026-09-01", "to": "2026-09-30"}}, headers=h)
        assert r.status_code in (200, 503)
        if r.status_code == 200:
            assert r.content[:4] == b"%PDF"


def test_dashboard_texts_follow_the_request_language(tmp_path) -> None:
    """``l.fr`` blocks on the dashboard, a filter and a widget apply under X-Liberty-Lang: fr —
    including the column a list reads its titles from; the block itself never travels."""
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    (tmp_path / "connectors.toml").write_text(_connectors_toml(db_url))
    (tmp_path / "charts.toml").write_text(_charts_toml())
    (tmp_path / "dashboards.toml").write_text(textwrap.dedent(
        """
        [dashboards.app1.synth]
        label = "Synthesis"
        description = "What matters"
        l = { fr = { label = "Synthèse", description = "Ce qui compte" } }

          [[dashboards.app1.synth.filters]]
          id = "app"
          label = "Application"
          dictionary_key = "APPS_ID"
          l = { fr = { label = "Application (fr)" } }
            [dashboards.app1.synth.filters.options]
            connector = "app1"
            query = "users_get"
            value_column = "id"
            label_column = "id"

          [[dashboards.app1.synth.widgets]]
          type = "list"
          label = "Decisions"
          connector = "app1"
          query = "users_get"
          title_column = "TITLE"
          count_label = "{n} users"
          l = { fr = { label = "Décisions", title_column = "TITLE_FR", count_label = "{n} utilisateurs" } }

          [[dashboards.app1.synth.widgets]]
          type = "kpi"
          label = "Users"
          connector = "app1"
          query = "users_get"
          column = "id"
          l = { fr = { label = "Utilisateurs" } }
        """
    ))
    _seed(db_url)
    settings = Settings(
        app=AppSettings(static_dir=""),
        connectors=ConnectorSettings(config_path=Path(tmp_path / "connectors.toml")),
        charts=ChartSettings(config_path=Path(tmp_path / "charts.toml")),
        dashboards=DashboardSettings(config_path=Path(tmp_path / "dashboards.toml")),
        auth=AuthSettings(backend="db", jwt_secret=JWT_SECRET, pool="default"),
        ai=AISettings(enabled=False),
    )
    with TestClient(create_app(settings)) as client:
        h = _h(client, "admin")
        en = client.get("/api/dashboards/app1.synth", headers=h).json()
        assert en["label"] == "Synthesis" and en["filters"][0]["label"] == "Application" and en["widgets"][0]["title_column"] == "TITLE" and "l" not in en["widgets"][0]
        fr = client.get("/api/dashboards/app1.synth", headers={**h, "X-Liberty-Lang": "fr"}).json()
        assert fr["label"] == "Synthèse" and fr["description"] == "Ce qui compte" and fr["filters"][0]["label"] == "Application (fr)"
        assert fr["widgets"][0]["label"] == "Décisions" and fr["widgets"][0]["title_column"] == "TITLE_FR" and fr["widgets"][0]["count_label"] == "{n} utilisateurs"
        assert fr["widgets"][1]["label"] == "Utilisateurs" and "l" not in fr["widgets"][1]
        listed = client.get("/api/dashboards", headers={**h, "X-Liberty-Lang": "fr-FR"}).json()["dashboards"]
        assert next(d for d in listed if d["id"] == "app1.synth")["label"] == "Synthèse"


def test_jobs_widget_is_for_superusers(app) -> None:
    """A ``jobs`` widget (Run / Pause / Resume over /admin/jobs) travels as configured to a
    superuser and is dropped for anyone else — the rest of the dashboard stays."""
    with TestClient(app) as client:
        admin = next(d for d in client.get("/api/dashboards", headers=_h(client, "admin")).json()["dashboards"] if d["id"] == "app1.runs_panel")
        jobs = next(w for w in admin["widgets"] if w["type"] == "jobs")
        assert jobs["tags"] == ["main"] and jobs["max_rows"] == 5 and jobs["label"] == "Jobs"
        user = next(d for d in client.get("/api/dashboards", headers=_h(client, "user")).json()["dashboards"] if d["id"] == "app1.runs_panel")
        assert [w["type"] for w in user["widgets"]] == ["chart"]


def test_a_card_and_a_list_line_carry_actions_in_the_readers_language(tmp_path) -> None:
    """A stat card's ``actions`` and a list's ``row_actions`` (the screens' actions — a confirmation, a plugin function,
    a job followed in a window) travel with the widget, their texts in X-Liberty-Lang, their ``l`` tables left out."""
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    (tmp_path / "connectors.toml").write_text(_connectors_toml(db_url))
    (tmp_path / "charts.toml").write_text(_charts_toml())
    (tmp_path / "dashboards.toml").write_text(textwrap.dedent(
        """
        [dashboards.app1.ops]
        label = "Ops"

          [[dashboards.app1.ops.widgets]]
          type = "stat"
          label = "Failed"
          connector = "app1"
          query = "users_get"
          value_column = "id"
            [[dashboards.app1.ops.widgets.actions]]
            id = "resend"
            type = "chain"
            label = "Resend all {id}"
            l = { fr = "Tout renvoyer ({id})" }
              [[dashboards.app1.ops.widgets.actions.steps]]
              id = "ask"
              type = "confirm"
              message = "Resend?"
              message_l = { fr = "Renvoyer ?" }
              [[dashboards.app1.ops.widgets.actions.steps]]
              id = "start"
              type = "call_plugin"
              callable = "mod:start"
              bind_result = true
              [[dashboards.app1.ops.widgets.actions.steps]]
              id = "watch"
              type = "follow"
              callable = "mod:state"
              title = "Resending"
              title_l = { fr = "Renvoi" }
              cancel_callable = "mod:cancel"
              cancel_message = "Stop?"
              cancel_message_l = { fr = "Arrêter ?" }
              param_binds = [{ param = "job", source = "start.first_row.job_id" }]

          [[dashboards.app1.ops.widgets]]
          type = "list"
          label = "Processes"
          connector = "app1"
          query = "users_get"
          title_column = "id"
            [[dashboards.app1.ops.widgets.row_actions]]
            id = "stop"
            type = "call_plugin"
            label = "Stop"
            l = { fr = "Arrêter" }
            callable = "mod:stop"
            param_binds = [{ param = "pid", source = "id" }]
        """
    ))
    _seed(db_url)
    settings = Settings(
        app=AppSettings(static_dir=""),
        connectors=ConnectorSettings(config_path=Path(tmp_path / "connectors.toml")),
        charts=ChartSettings(config_path=Path(tmp_path / "charts.toml")),
        dashboards=DashboardSettings(config_path=Path(tmp_path / "dashboards.toml")),
        auth=AuthSettings(backend="db", jwt_secret=JWT_SECRET, pool="default"),
        ai=AISettings(enabled=False),
    )
    with TestClient(create_app(settings)) as client:
        h = _h(client, "admin")
        en = client.get("/api/dashboards/app1.ops", headers=h).json()["widgets"]
        assert en[0]["actions"][0]["label"] == "Resend all {id}" and en[1]["row_actions"][0]["label"] == "Stop"
        fr = client.get("/api/dashboards/app1.ops", headers={**h, "X-Liberty-Lang": "fr"}).json()["widgets"]
        resend = fr[0]["actions"][0]
        assert resend["label"] == "Tout renvoyer ({id})" and "l" not in resend
        ask, start, watch = resend["steps"]
        assert ask["message"] == "Renvoyer ?" and start["type"] == "call_plugin"
        assert watch["type"] == "follow" and watch["title"] == "Renvoi" and watch["cancel_message"] == "Arrêter ?" and watch["every_ms"] == 1500
        assert "title_l" not in watch and "cancel_message_l" not in watch
        assert fr[1]["row_actions"][0]["label"] == "Arrêter"



def test_a_card_offers_only_the_buttons_the_reader_may_run(tmp_path) -> None:
    """A button whose function (or the job it follows) the reader has no permission for would only answer a refusal: it
    is left out, as a screen's."""
    from liberty.web.screens import action_permissions
    follow = {"type": "chain", "steps": [{"type": "call_plugin", "callable": "m:start"},
                                         {"type": "follow", "callable": "m:state", "cancel_callable": "m:stop"}]}
    assert action_permissions(follow) == {"plugin:m:start", "plugin:m:state", "plugin:m:stop"}

def test_the_bar_carries_the_dashboards_own_buttons(tmp_path) -> None:
    """A dashboard's ``actions`` (a "Recompute" in its bar) travel with it in the reader's language, only those he may
    run; a dashboard without any carries none."""
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    (tmp_path / "connectors.toml").write_text(_connectors_toml(db_url))
    (tmp_path / "charts.toml").write_text(_charts_toml())
    (tmp_path / "dashboards.toml").write_text(textwrap.dedent(
        """
        [dashboards.app1.ops]
        label = "Ops"

          [[dashboards.app1.ops.actions]]
          id = "recompute"
          type = "chain"
          label = "Recompute"
          l = { fr = "Recalculer" }
            [[dashboards.app1.ops.actions.steps]]
            id = "count"
            type = "call_plugin"
            callable = "mod:recompute"
            bind_result = true
            [[dashboards.app1.ops.actions.steps]]
            id = "said"
            type = "notify"
            message = "Counted at {count.first_row.at}."
            message_l = { fr = "Compté à {count.first_row.at}." }

          [[dashboards.app1.ops.widgets]]
          type = "stat"
          label = "Users"
          connector = "app1"
          query = "users_get"
          value_column = "id"

        [dashboards.app1.plain]
        label = "Plain"

          [[dashboards.app1.plain.widgets]]
          type = "stat"
          label = "Users"
          connector = "app1"
          query = "users_get"
          value_column = "id"
        """
    ))
    _seed(db_url)
    settings = Settings(
        app=AppSettings(static_dir=""),
        connectors=ConnectorSettings(config_path=Path(tmp_path / "connectors.toml")),
        charts=ChartSettings(config_path=Path(tmp_path / "charts.toml")),
        dashboards=DashboardSettings(config_path=Path(tmp_path / "dashboards.toml")),
        auth=AuthSettings(backend="db", jwt_secret=JWT_SECRET, pool="default"),
        ai=AISettings(enabled=False),
    )
    with TestClient(create_app(settings)) as client:
        h = _h(client, "admin")
        assert client.get("/api/dashboards/app1.ops", headers=h).json()["actions"][0]["label"] == "Recompute"
        fr = client.get("/api/dashboards/app1.ops", headers={**h, "X-Liberty-Lang": "fr"}).json()["actions"]
        assert fr[0]["label"] == "Recalculer" and "l" not in fr[0] and fr[0]["steps"][1]["message"] == "Compté à {count.first_row.at}."
        assert "actions" not in client.get("/api/dashboards/app1.plain", headers=h).json()
        # the reader without the function's permission is not offered its button
        assert "actions" not in client.get("/api/dashboards/app1.ops", headers=_h(client, "user")).json()


_LINKS_MODULE = '''
from liberty.auth.principal import current_principal


async def j_links(**_: object) -> dict:
    """the links of the reader: a folder of his own, an address, and one that is not a link"""
    who = current_principal.get().username
    return {"links": [
        {"route": f"/app/files/browse?space=1&path={who}", "label": f"Folder of {who}", "l": {"fr": {"label": f"Dossier de {who}"}}},
        {"url": "https://example.com", "label": "Example", "icon": "globe"},
        {"route": "//elsewhere.example", "label": "Out"},
    ]}


async def j_boom(**_: object) -> dict:
    raise RuntimeError("the store is not reachable")


async def j_none(**_: object) -> dict:
    return {"links": []}
'''


def test_a_links_card_takes_its_links_from_a_function(tmp_path, monkeypatch) -> None:
    """``callable`` on a links card: the function is asked for the reader when the dashboard is read — its links after
    the card's own, localised, one that is not a link left out; a function that fails says so on its card and the
    dashboard still loads. Who may not open the dashboard (nor run the function) does not get the function's links."""
    (tmp_path / "config").mkdir()
    pkg = tmp_path / "plugins" / "dashlinks"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "links.py").write_text(textwrap.dedent(_LINKS_MODULE))
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(tmp_path / "config"))
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    (tmp_path / "connectors.toml").write_text(_connectors_toml(db_url))
    (tmp_path / "charts.toml").write_text(_charts_toml())
    (tmp_path / "dashboards.toml").write_text(textwrap.dedent(
        """
        [dashboards.app1.home]
        label = "Home"

          [[dashboards.app1.home.widgets]]
          type = "links"
          label = "Places"
          callable = "dashlinks.links:j_links"
            [[dashboards.app1.home.widgets.links]]
            route = "/app/files/browse"
            label = "All files"

          [[dashboards.app1.home.widgets]]
          type = "links"
          label = "Broken"
          callable = "dashlinks.links:j_boom"

          [[dashboards.app1.home.widgets]]
          type = "links"
          label = "Nothing set"
          callable = "dashlinks.links:j_none"

          [[dashboards.app1.home.widgets]]
          type = "kpi"
          label = "Users"
          connector = "app1"
          query = "users_get"
          column = "id"
        """
    ))
    _seed(db_url)

    async def reader() -> None:
        pools = PoolRegistry({"default": PoolConfig(url=db_url)})
        async with AuthDatabase(pools, "default").session() as s:
            svc = AuthService(s)
            await svc.get_or_create_role("home", permissions=["dashboard:app1.home"])
            await svc.create_user("reader", password="readerpw", roles=["home"])
        await pools.dispose()

    asyncio.run(reader())
    settings = Settings(
        app=AppSettings(static_dir=""),
        connectors=ConnectorSettings(config_path=Path(tmp_path / "connectors.toml")),
        charts=ChartSettings(config_path=Path(tmp_path / "charts.toml")),
        dashboards=DashboardSettings(config_path=Path(tmp_path / "dashboards.toml")),
        auth=AuthSettings(backend="db", jwt_secret=JWT_SECRET, pool="default"),
        ai=AISettings(enabled=False),
    )
    with TestClient(create_app(settings)) as client:
        r = client.get("/api/dashboards/app1.home", headers=_h(client, "reader"))
        assert r.status_code == 200
        places, broken = r.json()["widgets"]            # the KPI: not this reader's; the card given no link: left out
        assert [x.get("route") or x.get("url") for x in places["links"]] == ["/app/files/browse", "/app/files/browse?space=1&path=reader", "https://example.com"]
        assert places["links"][1]["label"] == "Folder of reader" and "error" not in places
        assert broken["links"] == [] and "the store is not reachable" in broken["error"]
        fr = client.get("/api/dashboards/app1.home", headers={**_h(client, "admin"), "X-Liberty-Lang": "fr"}).json()["widgets"]
        assert fr[0]["links"][1] == {"route": "/app/files/browse?space=1&path=admin", "label": "Dossier de admin"} and len(fr) == 3
        # who may neither open the dashboard nor run the function: the card's own links only, the function's card gone
        mine = client.get("/api/dashboards/app1.home", headers=_h(client, "user")).json()["widgets"]
        assert [w["label"] for w in mine] == ["Places", "Users"] and [x["route"] for x in mine[0]["links"]] == ["/app/files/browse"]
        # the list of dashboards does not ask the functions
        listed = next(d for d in client.get("/api/dashboards", headers=_h(client, "reader")).json()["dashboards"] if d["id"] == "app1.home")
        assert [x["route"] for x in listed["widgets"][0]["links"]] == ["/app/files/browse"]
