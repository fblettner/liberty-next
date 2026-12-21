"""A query an application's code reads by its name (its Python functions, its pages) is used: liberty.web.usages
code_literals / code_query_usage, read by Integrity's unused-query check and Find usages."""
from __future__ import annotations

import os
import time

from liberty.web import usages


def _plugins(tmp_path):
    root = tmp_path / "plugins"
    (root / "shop" / "pages").mkdir(parents=True)
    (root / "shop" / "orders.py").write_text('CONNECTOR = "shop_db"\n\nasync def f(c):\n    return await c.get(CONNECTOR).execute("open_orders")\n')
    (root / "shop" / "pages" / "board.tsx").write_text("export default () => sdk.sql('shop_db', 'order_lines')\n")
    (root / "shop" / "node_modules").mkdir()
    (root / "shop" / "node_modules" / "x.js").write_text('"never_read"\n')
    (root / "other").mkdir()
    (root / "other" / "x.py").write_text('Q = "closed_orders"\n')          # names the query, not the connector
    return root


def test_a_query_the_code_of_an_application_names_is_used(tmp_path) -> None:
    root = _plugins(tmp_path)
    lit = usages.code_literals(root)
    assert "never_read" not in lit["shop"]
    u = usages.code_query_usage("shop_db", "open_orders", lit)
    assert u is not None and u.type == "code_query" and "shop/orders.py" in u.label and u.deep_link["app"] == "shop"
    assert usages.code_query_usage("shop_db", "order_lines", lit) is not None                 # a page's source
    # the query named where the connector is not, or named nowhere: unused
    assert usages.code_query_usage("shop_db", "closed_orders", lit) is None
    assert usages.code_query_usage("shop_db", "nothing", lit) is None


def test_read_again_only_when_a_file_changed(tmp_path) -> None:
    root = _plugins(tmp_path)
    first = usages.code_literals(root)
    assert usages.code_literals(root) is first                                                 # cached
    f = root / "shop" / "orders.py"
    f.write_text(f.read_text() + '\nX = "late_query"\n')
    later = time.time() + 5
    os.utime(f, (later, later))
    assert "late_query" in usages.code_literals(root)["shop"]


def test_unused_queries_leaves_out_what_the_code_reads(tmp_path, monkeypatch) -> None:
    _plugins(tmp_path)
    monkeypatch.setenv("LIBERTY_APPS_DIR", str(tmp_path / "config"))      # the plugins beside it, as the server finds them
    assert usages.unused_queries(object(), [("shop_db", "open_orders"), ("shop_db", "stale")]) == [("shop_db", "stale")]
    assert [u.type for u in usages._find_query_usages(object(), "shop_db", "open_orders")] == ["code_query"]
