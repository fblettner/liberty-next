"""connectors.toml saved by the editor: only the connectors that changed are rewritten (tomlkit), the others, the
pools and the comments stay as they were; nothing changed, nothing written."""
from __future__ import annotations

import tomllib
from pathlib import Path

from liberty.web.admin.builders import _connectors_text

FILE = """# the operator's own note
[pools.erp]
url = "postgresql+asyncpg://u@db/erp"   # kept as written

[connectors.erp]
type = "sql"
pool = "erp"
queries = [ { name = "a_get", sql = "SELECT 1" } ]   # an inline array the operator wrote

# the API connector
[connectors.api]
type = "api"
base_url = "https://example.test"
"""


def _docs(path: Path) -> tuple[dict, dict]:
    held = tomllib.loads(path.read_text(encoding="utf-8"))
    return held, {"pools": held["pools"], "connectors": {k: dict(v) for k, v in held["connectors"].items()}}


def test_only_the_changed_connector_is_rewritten(tmp_path: Path) -> None:
    path = tmp_path / "connectors.toml"
    path.write_text(FILE, encoding="utf-8")
    held, new = _docs(path)
    assert _connectors_text(path, held, new) is None                     # nothing changed: nothing written
    new["connectors"]["api"]["base_url"] = "https://other.test"
    text = _connectors_text(path, held, new)
    assert text is not None and 'base_url = "https://other.test"' in text
    before, _, _ = FILE.partition("[connectors.api]")
    assert text.startswith(before)                                       # the pools, the other connector, the comments: as written
    assert tomllib.loads(text)["connectors"]["erp"] == held["connectors"]["erp"]


def test_a_dropped_connector_goes_and_a_new_one_comes(tmp_path: Path) -> None:
    path = tmp_path / "connectors.toml"
    path.write_text(FILE, encoding="utf-8")
    held, new = _docs(path)
    del new["connectors"]["api"]
    new["connectors"]["crm"] = {"type": "api", "base_url": "https://crm.test"}
    loaded = tomllib.loads(_connectors_text(path, held, new) or "")
    assert set(loaded["connectors"]) == {"erp", "crm"} and loaded["pools"] == held["pools"]
