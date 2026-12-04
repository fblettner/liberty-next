"""A part of an existing screen or API endpoint changed, the rest left as it is — what the assistant
proposes with ``change_screen`` / ``change_endpoint`` (``liberty.ai.scaffold_tools``) and what
``POST /admin/config/apply-proposal`` applies (``web/admin/proposals.py``). Pure: dicts in, dicts out;
the callers validate the result against the screen / endpoint model and save it through the
builders' own PUT routes.

A screen saves through an API endpoint by giving each variable the value of the column OF THE SAME
NAME (``connectors/api_rows.write_params``): an endpoint built from another form than the one the
screen reads names its variables otherwise (JD Edwards: ``ALKY`` for the sold-to the list calls
``AN8``) — :func:`rename_variables` gives them the screen's names.
"""

from __future__ import annotations

import copy
import re
from typing import Any

# what change_screen's ``set`` may not touch: the id is the screen's key, the columns go through ``columns``
SCREEN_SET_REFUSED = frozenset({"id", "columns"})
_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class ChangeError(ValueError):
    """A change that cannot apply (an unknown column or variable, a refused field…): the message says which."""


def change_screen(screen: dict[str, Any], *, set: dict[str, Any] | None = None,  # noqa: A002 — the tool's word
                  columns: dict[str, dict[str, Any]] | None = None, remove_columns: list[str] | None = None) -> dict[str, Any]:
    """*screen* (a dumped Screen) with: the fields of *set* given (``None`` = back to its default);
    each column of *columns* changed by name (case ignored; ``None`` drops a setting) — one the screen
    does not have is added, and put in the record form's first form tab; the *remove_columns* taken
    out of the columns and of the form. A new dict: *screen* is not touched."""
    out = copy.deepcopy(screen)
    for key, value in (set or {}).items():
        if key in SCREEN_SET_REFUSED:
            raise ChangeError(f"{key!r} is not changed through `set`" + (" — use `columns`" if key == "columns" else ""))
        if value is None:
            out.pop(key, None)
        else:
            out[key] = value
    cols: list[dict[str, Any]] = out.setdefault("columns", [])
    by_name = {str(c.get("name", "")).upper(): c for c in cols}
    for name in remove_columns or []:
        col = by_name.pop(str(name).upper(), None)
        if col is None:
            raise ChangeError(f"the screen has no column {name!r} to remove")
        cols.remove(col)
        for tab in (out.get("dialog") or {}).get("tabs") or []:
            if isinstance(tab.get("fields"), list):
                tab["fields"] = [f for f in tab["fields"] if str(f.get("name", "")).upper() != str(name).upper()]
    for name, changes in (columns or {}).items():
        if not isinstance(changes, dict):
            raise ChangeError(f"column {name!r}: give its settings as an object")
        col = by_name.get(str(name).upper())
        if col is None:
            col = {"name": name}
            cols.append(col)
            by_name[str(name).upper()] = col
            form = next((t for t in (out.get("dialog") or {}).get("tabs") or [] if t.get("type", "form") == "form"), None)
            if form is not None:
                form.setdefault("fields", []).append({"name": name})
        for key, value in changes.items():
            if key == "name":
                continue
            if value is None:
                col.pop(key, None)
            else:
                col[key] = value
    return out


def rename_variables(endpoint: dict[str, Any], renames: dict[str, str]) -> dict[str, Any]:
    """*endpoint* (a dumped EndpointDef) with its variables renamed: each ``{{OLD}}`` placeholder becomes
    ``{{NEW}}`` wherever it is written (path, body, headers, query…) and its parameter takes the new name.
    A variable renamed to one the endpoint already has is merged into it (both places then take the same
    value: ``MCU_2`` → ``MCU``). A new dict: *endpoint* is not touched."""
    out = copy.deepcopy(endpoint)
    params: list[dict[str, Any]] = out.get("params") or []
    have = {str(p.get("name")) for p in params}
    for old, new in renames.items():
        if old not in have:
            raise ChangeError(f"the endpoint has no variable {old!r} (its variables: {', '.join(sorted(have)) or 'none'})")
        if not _NAME.match(str(new)):
            raise ChangeError(f"{new!r} is not a variable name (letters, digits and _)")
    # one parameter per final name: the one that already had it (its label, its default), else the first renamed to it
    chosen: dict[str, dict[str, Any]] = {}
    for p in params:
        name = str(p.get("name"))
        final = renames.get(name, name)
        if final not in chosen or name == final:
            chosen[final] = {**p, "name": final}
    out["params"] = [chosen[f] for f in dict.fromkeys(renames.get(str(p.get("name")), str(p.get("name"))) for p in params)]
    if all(old == new for old, new in renames.items()):
        return out

    pattern = re.compile(r"\{\{(" + "|".join(re.escape(o) for o in renames) + r")\}\}")

    def walk(value: Any) -> Any:
        if isinstance(value, str):
            return pattern.sub(lambda m: "{{" + renames[m.group(1)] + "}}", value)
        if isinstance(value, list):
            return [walk(v) for v in value]
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items()}
        return value

    for key, value in list(out.items()):
        if key not in ("params", "name", "source"):          # source: what the generator was asked, kept as asked
            out[key] = walk(value)
    return out
