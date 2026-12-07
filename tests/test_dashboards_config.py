"""Unit tests for ``liberty.dashboards.config`` — the ``DashboardsFile`` parser + validator.

Dashboards are scoped to their owning connector — ``[dashboards.<scope>.<id>]`` — so the
top-level dict is two levels deep: ``dashboards[scope][id]``. Both ``id`` (inner key) and
``connector`` (scope key) are injected from the path; the public id is the qualified
``<scope>.<id>`` (``Dashboard.qualified_id``). The runtime side (``GET /api/dashboards``
permission filtering, chart reference resolution, admin/parsed round-trip) lives in
``test_web_dashboards.py`` and ``test_web_admin.py``.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from liberty.dashboards import (
    ChartWidget,
    DashboardsFile,
    KpiWidget,
    TableWidget,
    load_dashboards,
    parse_dashboards,
)


def test_parse_table_widget() -> None:
    data = {
        "dashboards": {
            "nomaflow": {
                "ops": {
                    "label": "Ops",
                    "widgets": [
                        {"type": "table", "label": "Recent failures", "connector": "nomaflow",
                         "query": "recent_failures", "columns": ["job_id", "state"], "max_rows": 20,
                         "col_span": 12, "row_span": 3},
                    ],
                },
            },
        },
    }
    w = parse_dashboards(data).dashboards["nomaflow"]["ops"].widgets[0]
    assert isinstance(w, TableWidget)
    assert w.connector == "nomaflow" and w.query == "recent_failures"
    assert w.columns == ["job_id", "state"] and w.max_rows == 20
    assert w.col_span == 12 and w.row_span == 3


def test_table_widget_defaults_columns_and_cap() -> None:
    w = parse_dashboards(
        {"dashboards": {"c": {"x": {"label": "X", "widgets": [
            {"type": "table", "connector": "c", "query": "q"}]}}}}
    ).dashboards["c"]["x"].widgets[0]
    assert isinstance(w, TableWidget) and w.columns == [] and w.max_rows is None


def test_table_widget_requires_connector_query() -> None:
    with pytest.raises(Exception):
        parse_dashboards({"dashboards": {"c": {"x": {"label": "X", "widgets": [{"type": "table", "connector": "c"}]}}}})


def test_parse_minimal_dashboard() -> None:
    data = {
        "dashboards": {
            "nomasx1": {
                "overview": {
                    "label": "Overview",
                    "widgets": [
                        {"type": "chart", "chart": "users_per_app", "col_span": 6, "row_span": 1},
                        {"type": "kpi", "label": "Active users", "connector": "nomasx1",
                         "query": "security_users_get", "column": "USR_ID", "aggregation": "count"},
                    ],
                },
            },
        },
    }
    df = parse_dashboards(data)
    d = df.dashboards["nomasx1"]["overview"]
    # id + connector are injected from the path keys; the public id is the qualified pair.
    assert d.id == "overview"
    assert d.connector == "nomasx1"
    assert d.qualified_id == "nomasx1.overview"
    assert len(d.widgets) == 2
    chart_w, kpi_w = d.widgets
    assert isinstance(chart_w, ChartWidget) and chart_w.chart == "users_per_app"
    assert chart_w.col_span == 6 and chart_w.row_span == 1
    assert isinstance(kpi_w, KpiWidget) and kpi_w.aggregation == "count" and kpi_w.column == "USR_ID"
    # KPI defaults the grid placement when unspecified
    assert kpi_w.col_span == 6 and kpi_w.row_span == 1
    # helpers
    assert df.get("nomasx1", "overview") is d
    assert df.find("nomasx1.overview") is d
    assert df.find("nomasx1.nope") is None
    assert list(df.iter_dashboards()) == [("nomasx1", "overview", d)]


def test_chart_widget_inline_or_reference_not_both() -> None:
    """A chart widget must pick exactly one mode — either `chart = "<id>"` or an inline triple
    (connector + query + spec). Both or neither → reject (a typo otherwise silently disappears)."""
    both = {
        "dashboards": {
            "s": {
                "x": {
                    "label": "X",
                    "widgets": [{
                        "type": "chart", "chart": "saved",
                        "connector": "c", "query": "q",
                        "spec": {"type": "bar", "x": "X", "y": ["Y"], "aggregation": "count"},
                    }],
                },
            },
        },
    }
    with pytest.raises(Exception, match=r"either"):
        parse_dashboards(both)
    neither = {"dashboards": {"s": {"x": {"label": "X", "widgets": [{"type": "chart"}]}}}}
    with pytest.raises(Exception, match=r"missing"):
        parse_dashboards(neither)


def test_chart_widget_inline_requires_full_triple() -> None:
    """A partial inline (`query` without `spec`) makes the runtime unable to render — rejected."""
    data = {
        "dashboards": {
            "s": {
                "x": {
                    "label": "X",
                    "widgets": [{
                        "type": "chart", "connector": "c", "query": "q",
                        # missing `spec`
                    }],
                },
            },
        },
    }
    with pytest.raises(Exception, match=r"connector.*query.*spec"):
        parse_dashboards(data)


def test_col_span_bounds() -> None:
    """col_span out of [1, 12] → 422; same for row_span out of [1, 8]."""
    bad = {"dashboards": {"s": {"x": {"label": "X", "widgets": [{"type": "chart", "chart": "c", "col_span": 0}]}}}}
    with pytest.raises(Exception):
        parse_dashboards(bad)
    too_wide = {"dashboards": {"s": {"x": {"label": "X", "widgets": [{"type": "chart", "chart": "c", "col_span": 13}]}}}}
    with pytest.raises(Exception):
        parse_dashboards(too_wide)


def test_id_mismatch_with_key_rejected() -> None:
    data = {"dashboards": {"s": {"overview": {"id": "different", "label": "X", "widgets": []}}}}
    with pytest.raises(Exception, match="must match its key"):
        parse_dashboards(data)


def test_connector_mismatch_with_scope_rejected() -> None:
    data = {"dashboards": {"nomasx1": {"overview": {"connector": "other", "label": "X", "widgets": []}}}}
    with pytest.raises(Exception, match="must match its scope"):
        parse_dashboards(data)


def test_load_missing_file_returns_empty(tmp_path: Path) -> None:
    df = load_dashboards(tmp_path / "nope.toml")
    assert isinstance(df, DashboardsFile)
    assert df.dashboards == {}


def test_load_roundtrip(tmp_path: Path) -> None:
    p = tmp_path / "dashboards.toml"
    p.write_text("""
[dashboards.nomasx1.security_overview]
label = "Security Overview"
description = "User counts + assignments at a glance"

  [[dashboards.nomasx1.security_overview.widgets]]
  type = "chart"
  chart = "users_per_app"
  col_span = 6
  row_span = 1

  [[dashboards.nomasx1.security_overview.widgets]]
  type = "kpi"
  label = "Active users"
  connector = "nomasx1"
  query = "security_users_get"
  column = "USR_ID"
  aggregation = "count"
  col_span = 3
""")
    df = load_dashboards(p)
    d = df.dashboards["nomasx1"]["security_overview"]
    assert d.connector == "nomasx1"
    assert d.qualified_id == "nomasx1.security_overview"
    assert d.description == "User counts + assignments at a glance"
    assert len(d.widgets) == 2
    assert isinstance(d.widgets[1], KpiWidget) and d.widgets[1].label == "Active users"


# --- dashboard filters (Phase 8 slice 3b) ---------------------------------- #


def test_parse_dashboard_filter() -> None:
    """A dashboard can declare optional filters; each carries an `options` block describing the
    lookup query. The model_validator enforces the options shape (every field required)."""
    from liberty.dashboards import DashboardFilter, DashboardFilterOptions
    data = {
        "dashboards": {
            "nomasx1": {
                "ov": {
                    "label": "Overview",
                    "filters": [{
                        "id": "app", "label": "Application", "dictionary_key": "APPS_ID",
                        "options": {
                            "connector": "nomasx1",
                            "query": "get_apps_id_from_settings_applications_get",
                            "value_column": "APPS_ID", "label_column": "APPS_NAME",
                        },
                    }],
                    "widgets": [],
                },
            },
        },
    }
    df = parse_dashboards(data)
    d = df.dashboards["nomasx1"]["ov"]
    assert len(d.filters) == 1
    f = d.filters[0]
    assert isinstance(f, DashboardFilter) and f.id == "app" and f.dictionary_key == "APPS_ID"
    assert f.default_value is None
    assert isinstance(f.options, DashboardFilterOptions)
    assert f.options.connector == "nomasx1" and f.options.value_column == "APPS_ID"


def test_dashboard_filter_options_required() -> None:
    """Filter must have an options block — without it the frontend can't render the dropdown."""
    data = {
        "dashboards": {
            "nomasx1": {
                "ov": {
                    "label": "Overview",
                    "filters": [{"id": "app", "label": "Application", "dictionary_key": "APPS_ID"}],
                    "widgets": [],
                },
            },
        },
    }
    with pytest.raises(Exception):  # pydantic ValidationError — options is required
        parse_dashboards(data)


def test_dashboards_without_filters_default_to_empty() -> None:
    """The `filters` field defaults to [] so existing dashboards keep working unchanged."""
    data = {"dashboards": {"s": {"ov": {"label": "Overview", "widgets": []}}}}
    df = parse_dashboards(data)
    assert df.dashboards["s"]["ov"].filters == []


def test_parse_synthesis_widgets() -> None:
    """stat / list / bars — the synthesis-page widgets — parse with their presentation fields; a
    subtitle (``description``) is accepted on every kind."""
    f = parse_dashboards({"dashboards": {"c": {"audit": {"label": "Audit", "widgets": [
        {"type": "stat", "label": "Users", "description": "Declared accounts", "connector": "c", "query": "q", "value_column": "USERS", "format": "integer", "sub": "{ENABLED:integer} enabled · {DISABLED:integer} disabled", "col_span": 3},
        {"type": "list", "label": "Decisions", "connector": "c", "query": "q", "title_column": "TITLE", "subtitle_column": "HINT", "value_column": "AMOUNT", "format": "currency", "count_column": "N", "count_label": "{n} users", "tone_column": "TONE", "tag_column": "STATUS", "max_rows": 5},
        {"type": "bars", "label": "Per component", "connector": "c", "query": "q", "label_column": "CPT", "sub_label_column": "CAT", "value_column": "USERS", "share": "max", "note": "Users per licence component."},
        {"type": "chart", "label": "Trend", "description": "Last 12 months", "connector": "c", "query": "q", "spec": {"type": "bar", "x": "M", "y": ["V"]}},
    ]}}}})
    stat, lst, bars, chart = f.dashboards["c"]["audit"].widgets
    assert stat.type == "stat" and stat.format == "integer" and "{ENABLED:integer}" in (stat.sub or "") and stat.description == "Declared accounts"
    assert lst.type == "list" and lst.max_rows == 5 and lst.tone_column == "TONE"
    assert bars.type == "bars" and bars.share == "max" and bars.max_rows == 10
    assert chart.description == "Last 12 months"
    with pytest.raises(Exception):  # pydantic ValidationError
        parse_dashboards({"dashboards": {"c": {"x": {"label": "X", "widgets": [{"type": "stat", "connector": "c", "query": "q"}]}}}})
    with pytest.raises(Exception):  # pydantic ValidationError
        parse_dashboards({"dashboards": {"c": {"x": {"label": "X", "widgets": [{"type": "bars", "connector": "c", "query": "q", "label_column": "A", "value_column": "V", "share": "half"}]}}}})


def test_text_and_links_widgets() -> None:
    """A text widget carries Markdown; a links widget its links — each a menu item id of the
    dashboard's app or a labelled url, localisable one by one."""
    import pytest as _pytest
    f = parse_dashboards({"dashboards": {"nomajde": {"overview": {"label": "Overview", "widgets": [
        {"type": "text", "markdown": "**Nomajde** is …", "col_span": 12},
        {"type": "links", "label": "Security", "columns": 2, "links": [
            {"menu": "user_management", "description": "Users", "l": {"fr": {"description": "Utilisateurs"}}},
            {"url": "https://nomana-it.fr/nomajde/", "label": "About", "icon": "globe"},
        ]},
    ]}}}})
    w = f.dashboards["nomajde"]["overview"].widgets
    assert w[0].type == "text" and w[0].markdown.startswith("**Nomajde**") and w[0].col_span == 12
    assert w[1].type == "links" and w[1].columns == 2 and [l.menu or l.url for l in w[1].links] == ["user_management", "https://nomana-it.fr/nomajde/"]
    with _pytest.raises(ValueError, match="exactly one of"):
        parse_dashboards({"dashboards": {"x": {"d": {"label": "d", "widgets": [{"type": "links", "links": [{"menu": "a", "url": "https://b"}]}]}}}})
    with _pytest.raises(ValueError, match="needs a `label`"):
        parse_dashboards({"dashboards": {"x": {"d": {"label": "d", "widgets": [{"type": "links", "links": [{"url": "https://b"}]}]}}}})
    with _pytest.raises(ValueError):
        parse_dashboards({"dashboards": {"x": {"d": {"label": "d", "widgets": [{"type": "links", "links": []}]}}}})


def test_links_by_route_and_from_a_function() -> None:
    """A link may be a route of Liberty (a page opened in a tab) — a path from its root, never another site —
    and a card may take its links from an application's function (``callable``), its own links then optional."""
    import pytest as _pytest

    from liberty.dashboards import is_static
    from liberty.dashboards.config import route_problem

    def card(**w: object) -> object:
        return parse_dashboards({"dashboards": {"x": {"d": {"label": "d", "widgets": [{"type": "links", **w}]}}}}).dashboards["x"]["d"].widgets[0]

    w = card(links=[{"route": "/app/nomafile/files?space=3&path=a/b", "label": "Invoices"}])
    assert w.links[0].route == "/app/nomafile/files?space=3&path=a/b" and is_static(w)
    w = card(callable="nomafile.files:j_links")
    assert w.callable == "nomafile.files:j_links" and w.links == [] and not is_static(w)
    for bad in ("app/x", "//evil.example/x", "/\\evil", "https://x", "/javascript:alert(1)", "/a\nb"):
        assert route_problem(bad) is not None, bad
    assert route_problem("/screen/app/users?KCO=00001") is None
    with _pytest.raises(ValueError, match="stays inside Liberty"):
        card(links=[{"route": "//evil.example", "label": "x"}])
    with _pytest.raises(ValueError, match="needs a `label`"):
        card(links=[{"route": "/app/a/b"}])
    with _pytest.raises(ValueError, match="exactly one of"):
        card(links=[{"route": "/app/a/b", "url": "https://b", "label": "x"}])
    with _pytest.raises(ValueError, match="module:function"):
        card(callable="nomafile_links")
    with _pytest.raises(ValueError, match="`links`, or a `callable`"):
        card()


def test_a_dashboard_that_reads_itself_again_and_a_live_widget() -> None:
    d = parse_dashboards({"dashboards": {"app": {"it": {"label": "IT", "refresh_seconds": 30, "widgets": [
        {"type": "stat", "connector": "c", "query": "health", "value_column": "VALUE", "tone_column": "TONE"},
        {"type": "list", "connector": "c", "query": "events", "title_column": "T", "refresh_seconds": 5}]}}}}).dashboards["app"]["it"]
    assert d.refresh_seconds == 30
    assert d.widgets[0].tone_column == "TONE" and d.widgets[1].refresh_seconds == 5
    # a rhythm too fast for the server is refused
    with pytest.raises(Exception):
        parse_dashboards({"dashboards": {"app": {"x": {"label": "X", "refresh_seconds": 1, "widgets": []}}}})


def test_a_list_line_may_lead_to_its_own_place() -> None:
    """``open_column``: each line's route read from its row (an error naming its invoice opens it, another the events
    where its detail opens), over the card's ``open``."""
    from liberty.dashboards import ListWidget
    w = ListWidget(type="list", connector="c", query="q", title_column="TITLE", open_column="OPEN")
    assert w.open_column == "OPEN" and w.open is None
    assert w.model_dump(mode="json", exclude_none=True)["open_column"] == "OPEN"
