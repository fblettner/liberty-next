"""AST-based discovery of python-step callables from the ``plugins/`` tree.

The nomaflow runner resolves a step's ``callable = "module:function"`` at fire
time via :func:`importlib.import_module` + :func:`getattr` (see
:mod:`liberty.jobs.steps.python_step`). Operators authoring jobs through the
Job Designer want to PICK a callable from a dropdown rather than typing the
full ``module:function`` string by hand — same as every other reference field
in Liberty (queries / screens / dashboards / charts). This module supplies the
catalog the dropdown reads from.

**Discovery strategy** — walk ``plugins/`` for ``*.py`` files, parse each with
the stdlib ``ast`` module, find every top-level ``async def`` / ``def`` whose
NAME matches the convention ``j_<something>`` (the established v2 convention
for python-step entry points). Returns metadata (callable id, module path,
docstring) — no imports happen, so a broken plugin doesn't break discovery.

Why AST and not ``importlib.import_module``:

* **Fast** — string parse beats Python's import machinery (which would execute
  module top-level code, pulling in SQLAlchemy / oracledb / ldap3 / …).
* **Safe** — never executes plugin code. A plugin with a fatal import error
  still shows its callables in the dropdown; only the run-time invocation
  fails (where the operator gets a clear traceback instead of a silent
  "callable missing" 404 at design time).
* **No caching needed** — for the current plugin set (~30 files, ~70 callables)
  a fresh walk costs a few ms. If the catalog grows we can cache per app
  startup; the cost so far doesn't justify the invalidation complexity.

The ``j_`` convention is enforced by docstring + tests in the existing nomasx1
plugin set; future plugins should follow it for the Job Designer dropdown to
surface them. Callables that don't follow the convention can still be wired
via the freeform path (the dropdown's ``allowCustom`` lets operators type a
callable that wasn't discovered)."""

from __future__ import annotations

import ast
import time
import logging
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Callable:
    """One discovered python-step entry point — what the Job Designer surfaces
    in its callable dropdown.

    Fields mirror ``liberty.jobs.schema.Step.callable`` (a ``"module:function"``
    string) plus the bits the UI needs to render a useful row label + hover
    tooltip without a second round-trip per callable."""

    callable: str        # ``"module:function"`` — what goes into Step.callable
    module: str          # dotted module path, e.g. ``"nomasx1.security"``
    name: str            # function name, e.g. ``"j_security_users"``
    is_async: bool       # async vs sync (executor handles both; just informational)
    docstring: str | None  # first line of the function's docstring (None when missing)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


#: the framework's own entry points a job step may name (``module:function``) — offered in the picker beside the
#: applications' functions, which are the only ones discovered under ``plugins/``
FRAMEWORK_CALLABLES = ("liberty.kept:j_keep",)


def framework_callables() -> list[Callable]:
    """The framework's entry points of :data:`FRAMEWORK_CALLABLES`, described like a discovered one."""
    import importlib
    import inspect

    out: list[Callable] = []
    for ref in FRAMEWORK_CALLABLES:
        module, _, name = ref.partition(":")
        try:
            fn = getattr(importlib.import_module(module), name)
        except Exception:  # noqa: BLE001 — a function that cannot be read is only not offered
            continue
        out.append(Callable(callable=ref, module=module, name=name, is_async=inspect.iscoroutinefunction(fn), docstring=_first_line(inspect.getdoc(fn))))
    return out


#: how long the whole answer is reused without looking at the files again (a function added shows within this)
KEEP_S = 2.0
#: a parsed file's entry points, by resolved path: ``((mtime_ns, size), callables)``
_parsed: dict[str, tuple[tuple[int, int], list[Callable]]] = {}
#: the last answer per plugins root: ``(when, callables)``
_recent: dict[str, tuple[float, list[Callable]]] = {}


def forget_callables() -> None:
    """Drop what is kept (a reload, a test that rewrites a plugin file within the same second)."""
    _parsed.clear()
    _recent.clear()


def discover_callables(plugins_root: Path) -> list[Callable]:
    """Walk *plugins_root* and return every ``j_<name>`` entry point found.

    Each ``.py`` file is parsed independently; a file with a syntax error logs
    a warning and is skipped (the others still discover normally). The returned
    list is sorted alphabetically by ``callable`` for deterministic ordering in
    the UI.

    Module paths are derived from the file path relative to *plugins_root* —
    ``plugins/nomasx1/security.py`` → ``nomasx1.security``. Honours
    ``__init__.py`` (folder becomes a package, file is the package itself, not
    a separate ``<pkg>.__init__`` entry).

    Skips:
      * Files under ``__pycache__/``
      * Files starting with ``_`` (operator convention for "private helpers")
      * The dunder ``__init__.py`` of any package
      * Files outside the ``plugins/`` root after symlink resolution (defensive)
    """
    if not plugins_root.is_dir():
        return []
    # Asked at EVERY call of a plugin function (the allow-list of ``POST /api/plugins/run``, an endpoint served by a
    # function): reading and parsing every plugin file each time cost ~200 ms a call on a real install. The answer
    # is kept a moment, and a file is parsed again only when it changed (its time and size).
    root_key = str(plugins_root)
    kept = _recent.get(root_key)
    now = time.monotonic()
    if kept is not None and now - kept[0] < KEEP_S:
        return list(kept[1])
    results: list[Callable] = []
    seen: set[str] = set()
    for py in plugins_root.glob("**/*.py"):
        # Filter out the housekeeping + private files BEFORE doing any work.
        if "__pycache__" in py.parts:
            continue
        if py.name.startswith("_"):
            # Also catches ``__init__.py`` since "__" starts with "_".
            continue
        # Defensive: resolve and confirm still inside plugins_root (symlink guard).
        try:
            resolved = py.resolve()
            resolved.relative_to(plugins_root.resolve())
        except ValueError:
            continue

        rel = py.relative_to(plugins_root).with_suffix("")
        module = ".".join(rel.parts)
        file_key = str(resolved)
        seen.add(file_key)
        try:
            stat = resolved.stat()
            stamp = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            stamp = None
        parsed = _parsed.get(file_key)
        if stamp is not None and parsed is not None and parsed[0] == stamp:
            results.extend(parsed[1])
            continue
        found: list[Callable] = []
        try:
            source = py.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(py))
        except (OSError, SyntaxError) as exc:
            # Read or parse failure: skip this file but keep walking — one
            # broken plugin shouldn't hide the others from the operator.
            _log.warning("liberty.jobs.discover skip %s: %s", py, exc)
            continue

        # Top-level only — nested functions / methods inside classes aren't
        # python-step callables (the executor calls ``getattr(module, name)``
        # which only sees module-level attributes).
        for node in tree.body:
            if not isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)):
                continue
            if not node.name.startswith("j_"):
                continue
            found.append(Callable(
                callable=f"{module}:{node.name}",
                module=module,
                name=node.name,
                is_async=isinstance(node, ast.AsyncFunctionDef),
                docstring=_first_line(ast.get_docstring(node)),
            ))
        if stamp is not None:
            _parsed[file_key] = (stamp, found)
        results.extend(found)

    for gone in [k for k in _parsed if k.startswith(str(plugins_root.resolve())) and k not in seen]:
        del _parsed[gone]                       # a file removed since
    results.sort(key=lambda c: c.callable)
    _recent[root_key] = (now, results)
    return list(results)


def _first_line(text: str | None) -> str | None:
    """First non-empty line of a docstring — what we show as the dropdown's row
    subtitle / hover tooltip. The whole docstring would dominate a SearchSelect
    row; one line is enough to disambiguate two ``j_*`` callables sharing a
    similar name."""
    if not text:
        return None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return None
