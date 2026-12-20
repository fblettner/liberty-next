"""The choices of a job's user parameter (``UserParam``): fixed ``choices``, an app's Explorer
models (``choices_from = "explorer_models:<app>"``), the rows of a read query
(``"query:<connector>/<query>:<value column>:<label column>"``) or the test suites
(``"test_suites"`` / ``"test_suites:<connector>"``) the databases (``"pools"`` — every pool of the
installation — / ``"pools:<connector>"`` — the databases a connector runs on, its main one first) or the connectors
(``"connectors"`` / ``"connectors:sql"`` / ``"connectors:api"``) or the applications (``"applications:addable"`` — of the
last shipment, not here — / ``"applications:removable"`` — those here: :mod:`liberty.jobs.applications`). Shared by the job pages (the
dropdowns / checkboxes) and the fan-out of a ``for_each`` job, where "all" means every choice."""

from __future__ import annotations

import logging
from typing import Any

from liberty.jobs.schema import UserParam

_log = logging.getLogger(__name__)


async def _rows(connectors: Any, connector: str, query: str) -> list[dict[str, Any]]:
    """The rows of a read query, or of an API connector's endpoint that answers rows (never a writable one)."""
    from liberty.connectors.api_rows import answer_rows, api_connector, rows_endpoint

    api = api_connector(connectors, connector)
    if api is not None:
        endpoint = rows_endpoint(api, query)
        if endpoint is None or endpoint.writable:
            return []
        result = await api.call(query, {})
        return answer_rows(endpoint, result.json) if result.success else []
    conn = connectors.sql(connector)
    if conn.get_query(query).writable:
        return []
    return list((await conn.execute(query, {})).rows)


async def query_choices(connectors: Any, spec: str) -> list[dict[str, str]]:
    """``<connector>/<query>:<value column>:<label column>`` → ``[{value, label}]`` (columns
    matched without case) — the query of a SQL connector, or an API connector's endpoint that answers rows; []
    when it is missing, writable or fails (logged)."""
    target, _, cols = spec.partition(":")
    connector, _, query = target.partition("/")
    value_col, _, label_col = cols.partition(":")
    if not (connector and query and value_col) or connectors is None:
        return []
    try:
        rows = await _rows(connectors, connector, query)
    except Exception as exc:  # noqa: BLE001 — a choice list never breaks the page
        _log.warning("nomaflow job choices %s: %s", spec, exc)
        return []
    out: list[dict[str, str]] = []
    for row in rows:
        low = {str(k).lower(): v for k, v in row.items()}
        v = low.get(value_col.lower())
        if v is None:
            continue
        val = str(v).strip()
        lab = low.get((label_col or value_col).lower())
        out.append({"value": val, "label": f"{lab} ({val})" if lab not in (None, "") and str(lab) != str(v) else val})
    return out


async def param_choices(p: UserParam, *, connectors: Any, explorer: Any = None, cache: dict | None = None) -> list[dict[str, str]]:
    """Every choice of *p*, resolved. *cache* shares query results between params / jobs."""
    cache = {} if cache is None else cache
    choices: list[dict[str, str]] = [{"value": c, "label": c} for c in p.choices]
    if p.choices_from:
        kind, _, arg = p.choices_from.partition(":")
        if kind == "explorer_models":
            for app, mid, m in (explorer.items() if explorer is not None else []):
                if app == arg:
                    choices.append({"value": mid, "label": m.label or mid})
        elif kind == "test_suites":
            # the test suites of the installation (Liberty Next → Tests) — those of one connector when named
            try:
                from liberty.apptests import store

                settings = getattr(connectors, "settings", None)
                for name in (store.suite_names(settings) if settings is not None else []):
                    suite = store.read_suite(settings, name)
                    if not arg or suite.connector == arg:
                        choices.append({"value": name, "label": f"{suite.label} ({name})" if suite.label else name})
            except Exception as exc:  # noqa: BLE001 — a choice list never breaks the page
                _log.warning("nomaflow job choices %s: %s", p.choices_from, exc)
        elif kind == "pools":
            # the databases: a connector's own (its main one, then its others), else every pool of the installation
            try:
                if arg:
                    conn = connectors.get(arg)
                    cfg = getattr(conn, "config", None)
                    if str(getattr(cfg, "type", "") or "") == "api":
                        # an API connector with a server per environment: its own pool, then each target's
                        main = str(getattr(cfg, "pool", "") or "")
                        names = [main, *sorted(str(p) for p in (getattr(cfg, "targets", None) or {}) if p != main)]
                    else:
                        main = str(getattr(conn, "pool_name", "") or "")
                        names = [main, *sorted(p for p in (getattr(conn, "allowed_pools", None) or ()) if p != main)]
                else:
                    names = sorted(connectors.pools.names())
                choices.extend({"value": n, "label": n} for n in names if n)
            except Exception as exc:  # noqa: BLE001 — a choice list never breaks the page
                _log.warning("nomaflow job choices %s: %s", p.choices_from, exc)
        elif kind == "connectors":
            # the connectors of the installation, of one type when named (sql / api), by name
            try:
                for name in sorted(connectors.names()):
                    conn = connectors.get(name)
                    if not arg or str(getattr(getattr(conn, "config", None), "type", "") or "") == arg:
                        choices.append({"value": name, "label": name})
            except Exception as exc:  # noqa: BLE001 — a choice list never breaks the page
                _log.warning("nomaflow job choices %s: %s", p.choices_from, exc)
        elif kind == "applications":
            # the applications that can be added (of the last shipment, not here) or removed (those here)
            try:
                from liberty.applications import label_of, shipped_declaration
                from liberty.jobs.applications import addable_applications, config_dir, removable_applications

                settings = getattr(connectors, "settings", None)
                if settings is not None and arg == "packages":      # the packages uploaded for an import
                    from liberty.jobs.applications import uploaded_packages

                    choices += [{"value": n, "label": n} for n in uploaded_packages(settings)]
                elif settings is not None:
                    names = addable_applications(settings) if arg == "addable" else removable_applications(settings)
                    declared = shipped_declaration(config_dir(settings))
                    for n in names:
                        label = label_of(n, declared)
                        choices.append({"value": n, "label": label if label == n else f"{label} ({n})"})
            except Exception as exc:  # noqa: BLE001 — a choice list never breaks the page
                _log.warning("nomaflow job choices %s: %s", p.choices_from, exc)
        elif kind == "query":
            if arg not in cache:
                cache[arg] = await query_choices(connectors, arg)
            choices.extend(cache[arg])
    return choices
