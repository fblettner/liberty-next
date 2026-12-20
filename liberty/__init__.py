"""Liberty Next — connector-driven low-code framework."""
from importlib.metadata import PackageNotFoundError, version as _dist_version
from pathlib import Path as _Path


def _checkout_version() -> str | None:
    """The version of a source checkout: its ``pyproject.toml`` beside this package — what an editable install's
    metadata says only as of its last ``pip install -e`` (a laptop's venv kept reporting a version long gone, and an
    application needing a newer Liberty was refused there). None for an installed wheel (no pyproject beside it)."""
    pyproject = _Path(__file__).resolve().parent.parent / "pyproject.toml"
    try:
        import tomllib

        project = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project") or {}
    except (OSError, ValueError):
        return None
    return str(project["version"]) if project.get("name") == "liberty-next" and project.get("version") else None


# The single source of truth is pyproject's ``[project].version``: read from it in a source checkout, from the
# installed dist metadata otherwise — so ``__version__`` always matches the running code, and the upgrade detector
# can tell when the app's code/model version actually changed.
__version__ = _checkout_version() or ""
if not __version__:
    try:
        __version__ = _dist_version("liberty-next")
    except PackageNotFoundError:  # neither: fall back so imports still work
        __version__ = "0.0.0+dev"
