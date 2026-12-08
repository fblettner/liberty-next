"""docker/deps.py — what the image's pip installs before the code, read from pyproject.toml."""
from __future__ import annotations

import importlib.util
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _deps():
    spec = importlib.util.spec_from_file_location("docker_deps", ROOT / "docker" / "deps.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_all_is_the_base_and_every_extra_it_names() -> None:
    """`--base all` = the base dependencies + the extras `all` names, the project's own reference expanded."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    got = _deps().requirements(project, ["all"], base=True)
    optional = project["optional-dependencies"]
    want = list(project["dependencies"]) + [r for e in ("reports", "ldap", "alembic", "mcp") for r in optional[e]]
    assert sorted(got) == sorted(want)
    assert not any(r.lower().startswith("liberty-next") for r in got)       # never the project itself


def test_the_drivers_alone() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    deps = _deps()
    assert deps.requirements(project, ["mssql", "db2"], base=False) == ["pymssql>=2.3", "ibm_db_sa>=0.4.1"]
    assert deps.requirements(project, ["mssql"], base=False) == ["pymssql>=2.3"]


def test_nested_references_and_an_unknown_extra() -> None:
    project = {
        "name": "Liberty_Next",
        "dependencies": ["a>=1"],
        "optional-dependencies": {"x": ["b"], "y": ["liberty-next[x]", "c", "b"], "z": ["LIBERTY.NEXT[y, x]"]},
    }
    deps = _deps()
    assert deps.requirements(project, ["z"], base=True) == ["a>=1", "c", "b"]
    with pytest.raises(SystemExit):
        deps.requirements(project, ["nope"], base=False)
