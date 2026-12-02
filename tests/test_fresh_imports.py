"""Each module an application's code or a job imports first loads on its own, in a fresh interpreter: no circular
import hidden by the order the server happens to load things in (liberty.plugins.invoke ↔ liberty.jobs, 7.0.106)."""
from __future__ import annotations

import subprocess
import sys

import pytest


@pytest.mark.parametrize("module", [
    "liberty.plugins.invoke", "liberty.jobs", "liberty.jobs.steps.python_step", "liberty.jobs.applications",
    "liberty.etl.interfaces", "liberty.applications", "liberty.main",
])
def test_a_module_loads_on_its_own(module: str) -> None:
    done = subprocess.run([sys.executable, "-c", f"import {module}"], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
