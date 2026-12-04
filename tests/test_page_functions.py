"""A menu grant on an application's page gives the functions the page calls: in read, those the
application marks as reading only (``READ_ONLY`` in their module); in read and change, all of them
(liberty.web.page_functions + liberty.web.menu_access). And a dashboard on an API connector is read
with the endpoints' ``api:`` permissions, what a menu grant gives."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from liberty.auth import implied
from liberty.auth.principal import Principal
from liberty.menus.config import parse_menus
from liberty.web.menu_access import access_of
from liberty.web.page_functions import PageFunctions, calls_in, full_ref

APP = "pgfshop"


@pytest.fixture
def plugins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "plugins"
    (root / APP / "pages").mkdir(parents=True)
    (root / APP / "__init__.py").write_text("")
    (root / APP / "report.py").write_text(
        'READ_ONLY = frozenset({"j_totals", "j_gone"})\n\n'
        "def j_totals():\n    return {}\n\n"
        "def j_send():\n    return {}\n")
    (root / APP / "nomark.py").write_text("def j_list():\n    return {}\n")
    (root / APP / "pages" / "board.js").write_text(
        'const a = sdk.call("report:j_totals");\n'
        "const b = sdk.call('pgfshop.report:j_send');\n"
        "const c = useCall(`nomark:j_list`, {});\n"
        'const d = "missing:j_nothing";      // no such module: not a function\n'
        'const e = "report:j_totals";        // twice: once\n')
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(tmp_path / "config"))
    monkeypatch.syspath_prepend(str(root))
    yield root
    for name in [m for m in sys.modules if m == APP or m.startswith(APP + ".")]:
        del sys.modules[name]


def test_the_functions_a_built_page_names(plugins: Path) -> None:
    text = (plugins / APP / "pages" / "board.js").read_text()
    assert calls_in(text, APP, plugins) == (f"{APP}.nomark:j_list", f"{APP}.report:j_send", f"{APP}.report:j_totals")
    assert full_ref(APP, "report:j_x") == f"{APP}.report:j_x" and full_ref(APP, "other.mod:j_x") == "other.mod:j_x"


def test_read_gives_what_the_application_marks_as_reading_only(plugins: Path) -> None:
    funcs = PageFunctions()
    read, change = funcs.permissions(APP, "board")
    assert read == {f"plugin:{APP}.report:j_totals"}
    # not marked = acting: given by "read and change" only (a forgotten mark refuses, never exposes)
    assert change == {f"plugin:{APP}.report:j_send", f"plugin:{APP}.nomark:j_list"}
    assert funcs.permissions(APP, "absent") == (set(), set())        # a page not built gives nothing


def _state() -> SimpleNamespace:
    menus = {APP: {"label": "Shop", "items": [
        {"id": "reviews", "label": "Reviews"},
        {"id": "board", "parent": "reviews", "label": "Board", "type": "page", "target": f"/app/{APP}/board"},
    ]}}
    return SimpleNamespace(connectors=None, screens=None, menus=parse_menus({"menus": menus}), dashboards=None,
                           charts=None, actions=None, explorer=None)


def test_ticking_the_page_in_a_role_is_enough(plugins: Path) -> None:
    state = _state()
    implied.set_source(lambda: access_of(state))
    try:
        reader = Principal(id="1", username="r", permissions=[f"menu:{APP}:reviews"])
        assert reader.has_permission(f"page:{APP}:board")
        assert reader.has_permission(f"plugin:{APP}.report:j_totals")
        assert not reader.has_permission(f"plugin:{APP}.report:j_send")
        assert not reader.has_permission(f"plugin:{APP}.nomark:j_list")
        changer = Principal(id="2", username="c", permissions=[f"menu:{APP}:reviews", f"edit:{APP}:board"])
        assert changer.has_permission(f"plugin:{APP}.report:j_send") and changer.has_permission(f"plugin:{APP}.nomark:j_list")
        hidden = Principal(id="3", username="h", permissions=[f"menu:{APP}:reviews", f"!menu:{APP}:board"])
        assert not hidden.has_permission(f"plugin:{APP}.report:j_totals")
    finally:
        implied.set_source(None)


def test_a_dashboard_on_an_api_connector_is_read_with_its_endpoints_permission() -> None:
    from liberty.connectors.api import APIConnector
    from liberty.connectors.config import parse_connectors
    from liberty.dashboards.config import parse_dashboards
    from liberty.web.dashboards import readable, widget_permissions

    cfg = parse_connectors({"connectors": {"erp": {"type": "api", "base_url": "https://erp.example.com",
                                                   "endpoints": [{"name": "queue", "path": "/queue"}]}}}).connectors["erp"]
    registry = SimpleNamespace(get=lambda name: APIConnector("erp", cfg) if name == "erp" else None)
    board = parse_dashboards({"dashboards": {"erp": {"ops": {"label": "Ops", "widgets": [
        {"type": "list", "label": "Queue", "connector": "erp", "query": "queue", "title_column": "ID"}]}}}}).find("erp.ops")
    assert widget_permissions(board, None, registry) == (["api:erp:queue"], True)
    assert readable(Principal(id="1", username="u", permissions=["api:erp:queue"]), board, None, registry) is True
    # without the registry the check stays as it was (sql:), so nothing else changes meaning
    assert widget_permissions(board, None) == (["sql:erp:queue"], True)
