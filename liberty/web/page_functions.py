"""The functions an application's page calls — what a menu grant on the page gives.

A page (``plugins/<app>/pages/<page>.js``) reads and acts through the application's functions
(``sdk.call('dbaudit:j_db_audit')`` → ``plugin:nomajde.dbaudit:j_db_audit``). A role that may open the
page in **read** is given the functions the application marks as reading only; in **read and change**,
every function the page calls. So ticking a page in a role is enough for it to work.

Which functions a page calls is read from the built page itself: each string written as
``'<module>:j_<name>'`` (relative to the application) or ``'<app>.<module>:j_<name>'`` that names a
module of the application's plugins. Nothing is declared twice.

Which ones only read is the application's word, next to the code, in each module::

    READ_ONLY = frozenset({"j_db_audit", "j_performance"})

A function the module does not list there acts: given by "read and change" only. A forgotten mark
refuses; it never exposes.
"""

from __future__ import annotations

import importlib
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

from liberty.web.app_pages import page_file

_log = logging.getLogger(__name__)

# a string in the built page naming a function: "dbaudit:j_db_audit" or "nomajde.dbaudit:j_db_audit"
_REF = re.compile(r"""["'`]([a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*):(j_[A-Za-z0-9_]+)["'`]""")


def full_ref(app: str, ref: str) -> str:
    """``dbaudit:j_x`` on the page of *app* → ``<app>.dbaudit:j_x`` (the browser's ``callableRef``)."""
    module, _, name = ref.partition(":")
    return f"{module}:{name}" if "." in module else f"{app}.{module}:{name}"


def _module_file(root: Path, module: str) -> bool:
    base = root.joinpath(*module.split("."))
    return base.with_suffix(".py").is_file() or (base / "__init__.py").is_file()


def calls_in(text: str, app: str, root: Path) -> tuple[str, ...]:
    """The functions *text* (a built page) names that exist as modules of the plugins under *root*,
    as ``<app>.<module>:<function>`` — sorted, each once."""
    out: set[str] = set()
    for m in _REF.finditer(text):
        ref = full_ref(app, f"{m.group(1)}:{m.group(2)}")
        if _module_file(root, ref.partition(":")[0]):          # a module of the plugins, not a word that looks like one
            out.add(ref)
    return tuple(sorted(out))


@dataclass
class PageFunctions:
    """The answer, kept for one build of the menu grants (a reload asks again)."""

    root: Path | None = None
    _pages: dict[tuple[str, str], tuple[str, ...]] = field(default_factory=dict)
    _read_only: dict[str, frozenset[str]] = field(default_factory=dict)

    def calls(self, app: str, page: str) -> tuple[str, ...]:
        """The functions the page calls (``<app>.<module>:<function>``); none when it is not built."""
        key = (app, page)
        if key not in self._pages:
            path = page_file(app, page, self.root)
            found: tuple[str, ...] = ()
            if path is not None:
                try:
                    found = calls_in(path.read_text(encoding="utf-8", errors="replace"), app, path.parents[2])
                except OSError as exc:
                    _log.warning("page %s/%s: cannot be read (%s) — a menu grant gives none of its functions", app, page, exc)
            self._pages[key] = found
        return self._pages[key]

    def reads_only(self, ref: str) -> bool:
        """Whether the application marks *ref* as reading only (its module's ``READ_ONLY``)."""
        module, _, name = ref.partition(":")
        if module not in self._read_only:
            marked: frozenset[str] = frozenset()
            try:
                declared = getattr(importlib.import_module(module), "READ_ONLY", None)
                if isinstance(declared, (set, frozenset, list, tuple)):
                    marked = frozenset(str(x) for x in declared)
            except Exception as exc:  # noqa: BLE001 — a module that cannot be imported reads nothing: its functions need "change"
                _log.warning("module %s: cannot be read for READ_ONLY (%s) — its functions need read and change", module, exc)
            self._read_only[module] = marked
        return name in self._read_only[module]

    def permissions(self, app: str, page: str) -> tuple[set[str], set[str]]:
        """``(read, change)``: the ``plugin:`` permissions a grant on the page gives in read, and in
        read and change on top."""
        read: set[str] = set()
        change: set[str] = set()
        for ref in self.calls(app, page):
            (read if self.reads_only(ref) else change).add(f"plugin:{ref}")
        return read, change
