"""The tables the applications own: each application's models (``plugins/<app>/db``: its SQLAlchemy ``Base`` — what
``liberty-admin migrate`` creates and upgrades, through its migrations) read as structures, so a connector's table shows
the columns its application gives it (Connectors → a table → Structure), read-only: the application's upgrade changes
them, never a declaration in connectors.toml (two owners of one table would drift apart).

An application's models are on the connector its schema work targets: ``DEFAULT_TARGET_CONNECTOR`` of its ``db`` module,
else the application's name — and every connector on that connector's pool sees them.
"""

from __future__ import annotations

import importlib
import logging
from typing import Any

_log = logging.getLogger(__name__)


def _pool_of(registry: Any, name: str) -> str | None:
    if name in registry.names():
        return getattr(registry.get(name), "pool_name", None)
    return name if name in registry.pools.names() else None


def _models_on_pool(registry: Any, pool: str | None) -> tuple[str, Any] | None:
    """``(app, metadata)`` of the application whose models live on *pool*'s database, or None."""
    from liberty.admin_cli import MIGRATE_MODULE, _plugins_dir, discover_migratable_apps

    for app in discover_migratable_apps(_plugins_dir(None)):
        try:
            mod = importlib.import_module(f"{app}.{MIGRATE_MODULE}")
        except Exception as exc:  # noqa: BLE001 — an application whose models cannot be imported here is not one to show
            _log.debug("app_schemas: %s.%s not imported (%s)", app, MIGRATE_MODULE, exc)
            continue
        target = getattr(mod, "DEFAULT_TARGET_CONNECTOR", None) or app
        base = getattr(mod, "Base", None)
        if base is None or not pool or _pool_of(registry, target) != pool:
            continue
        return app, base.metadata
    return None


def owned_tables(registry: Any, connector: str) -> dict[str, Any]:
    """``{app, tables: {<table, lower case>: structure}}`` the application owning *connector*'s database declares;
    ``{app: None, tables: {}}`` when no application's models are on it."""
    from liberty.connectors import ddl

    if connector not in registry.names():
        return {"app": None, "tables": {}}
    found = _models_on_pool(registry, getattr(registry.get(connector), "pool_name", None))
    if found is None:
        return {"app": None, "tables": {}}
    app, metadata = found
    return {"app": app, "tables": {t.name.lower(): ddl.structure_from_model(t) for t in metadata.tables.values()}}


#: the framework's own tables (accounts, job history, saved views, change packages…) and the migrations' version table
FRAMEWORK_PREFIXES = ("ly2_", "ly_", "nomaflow_", "alembic_version")


def owner_of(registry: Any, pool: str, table: str) -> str | None:
    """Who owns *table* (``schema.table`` or the name alone) on *pool*: ``liberty`` for the framework's own tables, the
    application whose models declare it, or None — a table nothing owns (one an interface may drop and make anew)."""
    name = table.rpartition(".")[2].strip().lower()
    if name.startswith(FRAMEWORK_PREFIXES):
        return "liberty"
    found = _models_on_pool(registry, pool)
    if found and any(t.name.lower() == name for t in found[1].tables.values()):
        return found[0]
    return None
