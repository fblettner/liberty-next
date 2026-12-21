"""Which functions a nomaflow ``python`` step may name.

A python step runs ``module:function`` in the server's process: naming ``os:system`` or
``subprocess:run`` would run anything. The step is therefore held to two kinds of function:

* an **application's** function — a module of the applications' plugins (``nomasx1.security``,
  ``nomajde.db``…): anything that is neither the Python standard library nor an installed
  package (the plugins are a folder on the path, not an installed distribution);
* one of the **framework's own** job functions (:data:`FRAMEWORK_JOB_CALLABLES`): the built-in
  jobs' (:mod:`liberty.jobs.builtin`) and the few the applications' jobs name (the kept answers,
  the dictionary refresh, the versions purge, the cutover samples) — by name, nothing else of
  ``liberty``.

Asked when a job is read or saved (:class:`liberty.jobs.schema.Step` — a refused function never
reaches the file) and again when the step runs (:class:`liberty.jobs.steps.python_step.PythonStepExecutor`,
which also refuses a module found in the standard library's or the installed packages' folders).
A superuser's approval of the step (:mod:`liberty.jobs.approval`) comes on top of this.
"""

from __future__ import annotations

import sys
import sysconfig
from functools import lru_cache
from pathlib import Path

#: The framework's functions a python step may name — the built-in jobs' and those the applications' jobs use.
FRAMEWORK_JOB_CALLABLES: frozenset[str] = frozenset({
    "liberty.licensing.usage:send_usage_report",
    "liberty.databases:j_snapshot",
    "liberty.jobs.applications:add_application",
    "liberty.jobs.applications:remove_application",
    "liberty.jobs.applications:import_application",
    "liberty.jobs.applications:upgrade_all",
    "liberty.kept:j_keep",
    "liberty.jobs.dictionary:refresh_model_dictionary",
    "liberty.jobs.maintenance:purge_config_versions",
    "liberty.cutover.samples:j_sample_plans",
    "liberty.connectors.provision:j_create_database",
})

#: Top-level names never taken as an application's module, whatever the installation holds.
_NEVER = frozenset({"builtins", "__main__", "__future__", "liberty", "liberty_apps", "importlib", "os", "sys",
                    "subprocess", "shutil", "socket", "pty", "ctypes", "pickle", "marshal", "runpy", "code", "codeop"})


@lru_cache(maxsize=1)
def _installed_top_levels() -> frozenset[str]:
    """The top-level module names the installed distributions provide (third-party packages)."""
    try:
        from importlib.metadata import packages_distributions

        return frozenset(packages_distributions())
    except Exception:  # noqa: BLE001 — without the metadata, the standard library check still holds
        return frozenset()


def callable_refusal(ref: str | None) -> str | None:
    """Why a python step may not name *ref* (``module:function``), or None when it may."""
    if not ref:
        return None
    module, _, function = ref.partition(":")
    top = module.split(".", 1)[0]
    if module == "liberty" or module.startswith("liberty."):
        if ref in FRAMEWORK_JOB_CALLABLES:
            return None
        return (f"{ref!r} is not one of the framework's job functions — a python step runs an application's "
                f"function (its plugins) or one of: {', '.join(sorted(FRAMEWORK_JOB_CALLABLES))}")
    if function.startswith("__"):
        return f"{ref!r}: a python step does not run a special name"
    if top in _NEVER or top in sys.stdlib_module_names or top in sys.builtin_module_names:
        return (f"{ref!r} is in the Python standard library: a python step runs an application's function "
                f"(its plugins) or one of the framework's job functions")
    if top in _installed_top_levels():
        return (f"{ref!r} is an installed package, not an application's module: a python step runs an "
                f"application's function (its plugins) or one of the framework's job functions")
    return None


def _system_folders() -> list[Path]:
    """The standard library's and the installed packages' folders."""
    out: list[Path] = []
    for key in ("stdlib", "platstdlib", "purelib", "platlib"):
        p = sysconfig.get_paths().get(key)
        if p:
            try:
                out.append(Path(p).resolve())
            except OSError:
                continue
    return out


def module_refusal(ref: str, module_file: str | None) -> str | None:
    """At run time, once the module is imported: one that lives in the standard library's or the installed
    packages' folders (or has no file — a built-in) is refused, unless it is one of the framework's functions."""
    if ref in FRAMEWORK_JOB_CALLABLES:
        return None
    if not module_file:
        return f"{ref!r} is a built-in module: a python step runs an application's function"
    try:
        where = Path(module_file).resolve()
        from liberty.plugins.invoke import plugins_root

        plugins = plugins_root().resolve()
    except OSError:
        return None
    if plugins == where or plugins in where.parents:        # the applications' plugins, wherever they were put
        return None
    for folder in _system_folders():
        if folder == where or folder in where.parents:
            return f"{ref!r} lives in {folder} (the standard library or an installed package): a python step runs an application's function"
    return None
