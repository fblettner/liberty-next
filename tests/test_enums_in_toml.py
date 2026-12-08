"""The framework's enums are written into the TOML files by their value, whatever the TOML library.

tomlkit 0.15.3 writes a ``class X(str, Enum)`` member as ``str(member)`` — ``"StepType.PYTHON"`` on
Python 3.11+ — and the jobs file it wrote no longer loaded. A ``StrEnum`` member's ``str()`` is its value.
"""
from __future__ import annotations

import ast
import enum
import tomllib
from pathlib import Path

import tomli_w
import tomlkit

from liberty.jobs.schema import Job, JobsFile, StepType

ROOT = Path(__file__).resolve().parent.parent / "liberty"


def test_no_enum_is_a_plain_str_mixin() -> None:
    """Every ``(str, Enum)`` of the framework is a ``StrEnum``: its ``str()`` / f-string is its value."""
    found = []
    for path in ROOT.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ClassDef):
                bases = [ast.unparse(b) for b in node.bases]
                if "str" in bases and any(b in ("Enum", "enum.Enum") for b in bases):
                    found.append(f"{path.relative_to(ROOT.parent)}:{node.lineno} {node.name}")
    assert found == [], "use enum.StrEnum: " + ", ".join(found)


def test_a_job_written_by_tomlkit_and_tomli_w_loads_back() -> None:
    job = Job.model_validate({"id": "j", "steps": [{"name": "s", "type": "python", "callable": "m:f"}]})
    assert isinstance(job.steps[0].type, enum.Enum) and str(job.steps[0].type) == "python"
    dumped = job.model_dump(by_alias=True, exclude_defaults=True, exclude_none=True)
    doc = tomlkit.document()
    doc["jobs"] = tomlkit.aot()
    doc["jobs"].append(tomlkit.item(dumped))
    for text in (tomlkit.dumps(doc), tomli_w.dumps({"jobs": [dumped]})):
        assert 'type = "python"' in text
        assert JobsFile.model_validate(tomllib.loads(text)).jobs[0].steps[0].type is StepType.PYTHON
