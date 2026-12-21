"""TOML schema for ``config/connectors.toml`` — pools and connector definitions.

This is the v2 replacement for v1's ``ly_qry_sql`` / ``ly_api`` / ``ly_api_conn``
metadata tables: executable definitions live in a hot-reloadable file on disk,
not in the database. The result *schema* is still discovered at query time
(``cursor.description``), never stored here.

Example::

    [pools.default]
    url = "postgresql+asyncpg://liberty:liberty@localhost/liberty"

    [connectors.liberty]
    type = "sql"
    pool = "default"

    [[connectors.liberty.queries]]
    name = "users_list"
    sql = "SELECT usr_id, usr_name FROM ly_users WHERE usr_status = :status"
    writable = false
    params = [{ name = "status", default = "ENABLED" }]

    [connectors.github]
    type = "api"
    base_url = "https://api.github.com"
    auth_type = "bearer"
    auth_token = "${GITHUB_TOKEN}"
    default_headers = { Accept = "application/vnd.github+json" }

    [[connectors.github.endpoints]]
    name = "get_repo"
    method = "GET"
    path = "/repos/{{owner}}/{{repo}}"
    params = [{ name = "owner" }, { name = "repo" }]
    response_field = "full_name"
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator, model_validator

from liberty.config import substitute_env
from liberty.framework_enums import RULE_SOURCE_TITLE_WHEN, RULE_SOURCE_WHEN

# Connector auth configs must reference secrets, never inline them — an
# unresolved ``${NAME}`` becomes the empty string (see :func:`substitute_env`)
# so a missing secret fails loudly at call time rather than using literal text.

# --------------------------------------------------------------------------- #
# Pools
# --------------------------------------------------------------------------- #


class PoolConfig(BaseModel):
    """A named database pool — one SQLAlchemy async engine per entry. (Field docs are in
    ``description=`` so the config-builder UI shows them as form hints; see ``GET /admin/config/schema``.)"""

    model_config = ConfigDict(extra="forbid")

    package: str | None = Field(default=None, json_schema_extra={"x_group": "Pool"}, description="The application package that delivers it (`plugins/<app>`): it travels, installs, upgrades and is removed with that application, whatever else uses it — shared pieces (a JD Edwards connection several applications read) are given one. Empty: the usual rule (a connector named after its application, or serving it alone; a pool with its connectors). Nothing else changes: the licence still follows `applications`.")
    url: str = Field(description=(
        "SQLAlchemy *async* URL. Pick a **Dialect** to seed a template, then fill in user / host / db. "
        "A special-character password (@ / : / …) goes in the separate `password` field; supports ${ENV} refs."
    ))
    password: str | None = Field(
        default=None,
        description=(
            "DB password kept out of the URL — substituted in (URL-escaped) when the engine connects. "
            "May be an ENC: value (decrypted at runtime via the master key), plain text, or a ${ENV} "
            "reference. Leave blank if the password is already in the URL."
        ),
        json_schema_extra={"format": "password"},
    )
    dialect: str = Field(
        default="",
        description=(
            "SQLAlchemy backend name (postgresql / oracle / sqlite / mysql / mssql / …). Empty → derived from "
            "the URL. Used to pick a query's per-dialect SQL variant."
        ),
        json_schema_extra={"x_enum_ref": "DATASOURCE_TYPE"},
    )
    # An HTTP server pool (a URL in http:// or https://, the server an API connector names as its
    # ``server``): what belongs to the installation besides the address, the account and the password.
    signing_key: str | None = Field(
        default=None,
        description=(
            "HTTP server pool, for a connector that makes each call as the signed-in user: the private key "
            "that signs the tokens — the PEM text, or the path of a PEM file on the server. May be an ENC: "
            "value. Whoever holds it can act as any user of that server: protect it like the master key."
        ),
        json_schema_extra={"x_group": "Server", "format": "password"},
    )
    certificate: str | None = Field(
        default=None,
        description=(
            "HTTP server pool: optional — the certificate of the signing key (the PEM text or the path of the "
            ".cer / .pem file given to the server); its fingerprint is then written in the token's header."
        ),
        json_schema_extra={"x_group": "Server"},
    )
    verify_ssl: bool = Field(
        default=True,
        description="HTTP server pool: verify the server's TLS certificate (turn off only for a test server with a self-signed one).",
        json_schema_extra={"x_group": "Server"},
    )
    schemas: dict[str, str] = Field(default_factory=dict, json_schema_extra={"x_group": "Schemas"}, description=(
        "Map ``#SCHEMA.<NAME>#`` placeholders in this pool's queries to real schema names. Lets the "
        "same query target dev vs prod (or several schemas under one DB user) without editing SQL."
    ))
    dblinks: dict[str, str] = Field(default_factory=dict, json_schema_extra={"x_group": "DB Links"}, description=(
        "Map ``#DBLINK.<NAME>#`` placeholders in this pool's queries to a database-link suffix "
        "(e.g. ``SY = \"@ORCLPROD\"``) — appended to a table name so the same query reads a remote "
        "schema over a DB link in one environment and a local table in another (``…F0092#DBLINK.SY#`` "
        "→ ``…F0092@ORCLPROD``). A token with **no entry or an empty value resolves to nothing** — the "
        "placeholder is simply dropped, so a pool without DB links runs the query locally. Typically "
        "paired with a ``#SCHEMA.<NAME>#`` mapping on the same NAME."
    ))
    pool_size: int = Field(default=5, description="Persistent connections kept open.", json_schema_extra={"x_group": "Pool"})
    max_overflow: int = Field(default=10, description="Extra connections allowed beyond ``pool_size`` under load.", json_schema_extra={"x_group": "Pool"})
    pool_pre_ping: bool = Field(default=True, description="Test connection liveness before handing it out.", json_schema_extra={"x_group": "Pool"})
    pool_recycle: int = Field(default=-1, description="Recycle a connection after this many seconds (-1 = never).", json_schema_extra={"x_group": "Pool"})
    echo: bool = Field(default=False, description="Log every SQL statement (debug only).", json_schema_extra={"x_group": "Pool"})
    jit: bool = Field(default=False, json_schema_extra={"x_group": "Pool"}, description=(
        "PostgreSQL only. Let the database compile a query it believes heavy before running it (JIT). Off by "
        "default: Liberty runs the short queries of screens, searches and dashboards, where the compilation "
        "costs more than it saves — measured on a search: 145 ms of compilation for 4 ms of work, redone at "
        "every run, and seconds on a server with one processor. ``true`` leaves the database's own setting."
    ))
    max_rows: int | None = Field(default=None, json_schema_extra={"x_group": "Pool"}, description=(
        "Default row cap for SELECTs on this pool. Falls back to 1000. Per-screen / per-request overrides win."
    ))
    arraysize: int | None = Field(default=None, json_schema_extra={"x_group": "Pool"}, description=(
        "Oracle only — rows fetched per DB round-trip (cursor ``arraysize``). The oracledb driver "
        "defaults to 100, which is conservative for large reads; raise it (e.g. 500–1000) to cut "
        "round-trips and speed up big tables. Ignored on non-Oracle pools (asyncpg/Postgres already "
        "batches larger). Blank → the driver default."
    ))
    trim_strings: bool = Field(default=False, json_schema_extra={"x_group": "Pool"}, description=(
        "Strip trailing whitespace from string cells on SELECT. Enable for Oracle pools with "
        "space-padded CHAR / NCHAR columns (JD Edwards is the canonical case)."
    ))
    coalesce_nulls: bool = Field(default=False, json_schema_extra={"x_group": "Pool"}, description=(
        "On INSERT / UPDATE, replace empty binds with type-appropriate defaults (a space for "
        "CHAR-family columns, 0 for numerics). Enable for Oracle pools with NOT-NULL string "
        "columns (Oracle treats ``''`` as NULL)."
    ))
    debug_sql: bool = Field(default=False, json_schema_extra={"x_group": "Pool"}, description=(
        "Log every executed statement on this pool — the resolved SQL (schema placeholders + "
        "filter wrap applied) and the final bound parameters (after trim / coalesce / sequence "
        "resolution), i.e. exactly what reaches the driver. Turn on to debug writes that affect "
        "0 rows; leave off in production (binds may contain sensitive values)."
    ))
    # NB: an earlier iteration carried ``strip_both_columns`` on the pool — moved to the
    # sql_copy step (Step.strip_both_columns) because JDE column names embed a 2-letter
    # table prefix (F0005's right-justified code is ``DRKY``, not ``KY``), so the right
    # column-name list is per-table. The step is where that distinction lives.


# --------------------------------------------------------------------------- #
# Shared bits
# --------------------------------------------------------------------------- #


class ParamDef(BaseModel):
    """A declared parameter — gives a `:name` placeholder a UI label and a default value."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(description="The `:name` placeholder in the SQL / `{{name}}` in the endpoint.")
    label: str | None = Field(default=None, description="Form label for the parameter input (defaults to the name).")
    default: str | None = Field(default=None, description="Pre-filled value; blank means the caller omits it (→ SQL NULL for a query).")
    help: str | None = Field(default=None, description="What to put in it, in a sentence — shown under the field where the parameter is filled, and given to the AI assistant.")
    example: str | None = Field(default=None, description="An example value (for a JSON parameter, an example of the JSON) — shown with the help and offered as a starting point.")
    choices: list[str] = Field(default_factory=list, description="The only values allowed, when there are a few (table, view) — a dropdown where the parameter is filled. For an endpoint the value is checked: another one is refused, and its letter case is corrected (VIEW → view).")
    type: Literal["text", "date", "rows"] = Field(default="text", description="date: a date given in ISO form (2026-12-04 — as Liberty's date fields and the AI assistant give it) is sent in the API connector's `date_format` (or the one its `date_format_from` detects); a value in another form is sent as given. rows: a list of rows (a service's list input, or its JSON) that the body repeats — `{{#NAME}}…{{/NAME}}` written once per row, each row's fields as placeholders inside, the copies separated by commas (a JSON array's items). For an API endpoint.")
    required: bool = Field(default=False, description="A call without a value for it (and without a default) is refused before anything is sent — for a value the server would otherwise take as blank and act on (the key of the record a form changes).")
    lookup: str | None = Field(default=None, description="A lookup of the dictionary: where the parameter is filled, its value is picked in that list — code, label, the lookup's display fields and its filters — instead of typed. Another value may still be typed (a `{{captured}}` value in a test).")
    lookup_connector: str | None = Field(default=None, description="The connector the lookup belongs to (its dictionary scope, and where its query runs when the lookup names none). Blank: this parameter's own connector — to give for an API connector.", json_schema_extra={"x_enum_ref": "CONNECTOR_NAMES"})
    lookup_binds: dict[str, str] = Field(default_factory=dict, description="What narrows the list: a `:parameter` of the lookup's query → the name of another parameter here (its current value is sent), or a fixed value.")


class FilterDep(BaseModel):
    """A cascading filter — narrow this column's lookup options based on another filter's value.
    Example: pick an Application in one filter, the Role dropdown then shows only that
    application's roles. Only meaningful when this column's rule is LOOKUP."""

    model_config = ConfigDict(extra="forbid")

    source: str = Field(
        description="Another filter-flagged column on the same screen — its current value is the input.",
        json_schema_extra={"x_enum_ref": "DD_ENTRIES"},
    )
    column: str = Field(
        description="Column of the lookup query's result to match the source's value against.",
        json_schema_extra={"x_enum_ref": "DD_ENTRIES"},
    )


class VisibleWhen(BaseModel):
    """Show this column only when a server-filter has a given value. Useful when the same grid
    serves several modes — e.g. show the "From / To date" column only when "Status" is filtered
    to "Active". The column disappears from the grid entirely when the rule doesn't hold.
    Set multiple rules to AND them. ``field`` must be another filter-flagged column on the
    same screen."""

    model_config = ConfigDict(extra="forbid")

    field: str = Field(
        description="The column whose value is tested (the condition holds when it is one of the values below).",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS", "x_case": "upper"},
    )
    value: str | list[str] = Field(description="The allowed value, or list of allowed values.")

    def as_dict(self) -> dict[str, Any]:
        return {"field": self.field, "value": self.value}


class DefaultWhen(BaseModel):
    """A conditional forced default — when sibling column ``field`` equals ``value``, THIS column's
    value is set to ``default`` and locked (read-only) on the dialog + grid, so the operator can't
    change a value the row's kind determines (e.g. on f00950: FSSETY='S' → FSDTAI=0; FSSETY='2' →
    FSRUN='N'). Lives on the TARGET column, like ``visible_when``. Reactive — applies on add and
    edit and re-applies when the discriminator changes. UI-only (the write path is unchanged).
    Multiple rules: the FIRST whose condition holds wins."""

    model_config = ConfigDict(extra="forbid")

    field: str = Field(
        description="The sibling column whose value gates this default.",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS", "x_case": "upper"},
    )
    value: str | list[str] = Field(description="The discriminator value, or list of values, that triggers this default.")
    default: str = Field(description="The value forced into this column (and locked) while the condition holds.")
    lock: bool = Field(
        default=True,
        description=(
            "Lock the column (read-only) while this default holds. True (default) = force the value "
            "AND disable the field — the value is system-determined. false = SEED the value when the "
            "condition becomes active but leave the field editable (the operator can override it; a "
            "good fit for a default like ``*ALL`` on a lookup column they may want to narrow)."
        ),
    )

    def as_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"field": self.field, "value": self.value, "default": self.default}
        if not self.lock:
            d["lock"] = False  # emit only when overriding the default so existing payloads are unchanged
        return d


class ParamBind(BaseModel):
    """Bind a parameter of a target query — for a lookup combo, an action argument, a row
    context-menu trigger, or a nested-tab filter. Two modes: bind a literal value, or bind
    another column's / field's current value (resolved at call time). Set exactly one of
    ``value`` or ``source``. ``source = "#LOGIN_USER#"`` and ``#SYSDATE#`` are reserved
    built-ins.

    ``default`` is the fallback bound when *source mode* resolves to NULL / empty at call
    time — v2's port of v1's ``ly_act_tasks_params.map_default``. Useful when a workflow
    step needs a sane fallback for an optional input (e.g. JDE F0092 inserts where a blank
    ``UPMJ`` should default to today). Ignored in value mode."""

    model_config = ConfigDict(extra="forbid")

    param: str = Field(
        description="Target parameter name (the ``:placeholder`` on the destination query).",
        # Param + source are column-name references. Normalise to UPPERCASE on save
        # so action chains / nested_table tabs / lookup binds all use one convention.
        # In a lookup_param_binds context the enclosing column/rule's ``rules_values`` picks the
        # lookup → its query's :params (LOOKUP_PARAMS__<lookup id>). Resolves to nothing (free text)
        # in non-lookup contexts (action / nested-table binds) — no enclosing ``rules_values``.
        json_schema_extra={"x_case": "upper", "x_enum_ref_ancestor": {"field": "rules_values", "prefix": "LOOKUP_PARAMS__"}},
    )
    value: str | None = Field(default=None, description="Literal value to bind.")
    source: str | None = Field(
        default=None,
        description="Read the value at call time from a column / form field / chain context path.",
        # Offer the screen's columns as a dropdown (still free-text — a chain step can read a dotted
        # context path like ``step1.first_row.col`` that isn't a column).
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS", "x_case": "upper"},
    )
    default: str | None = Field(
        default=None,
        description="Fallback bound when the source resolves to NULL / empty. Ignored in value mode.",
    )



def _drop_blank_binds(v: Any) -> Any:
    """A bind naming no parameter binds nothing: dropped (the editors' Add leaves a blank row, saved as
    ``{param = "", source = ""}`` when nobody filled it)."""
    if isinstance(v, list):
        return [b for b in v if not (isinstance(b, dict) and not str(b.get("param") or "").strip())]
    return v


#: Every list of binds: a blank row is dropped as it is read.
ParamBinds = Annotated[list[ParamBind], BeforeValidator(_drop_blank_binds)]

class ReturnBind(BaseModel):
    """Fill a sibling column from a LOOKUP's picked row. When this column's lookup value is
    chosen, the picked row's ``param`` column is written into ``column`` on the SAME row. The
    explicit, per-screen-column replacement for v1's implicit auto-by-dd return-param mapping —
    so the operator says exactly which returned field fills which column. Applies uniformly in
    the dialog form, the grid bulk-edit, and on Excel import (where it fills only when the target
    cell is empty, so an explicit imported value wins)."""

    model_config = ConfigDict(extra="forbid")

    param: str = Field(
        description=(
            "A column returned by the lookup query whose value flows back — one of the lookup's "
            "``return_params`` (the picked row's column with this name)."
        ),
        # The enclosing column/rule's ``rules_values`` picks the lookup → its ``return_params``
        # (LOOKUP_RETURN_PARAMS__<lookup id>), so the dropdown is narrowed to THIS lookup's fields.
        json_schema_extra={"x_enum_ref_ancestor": {"field": "rules_values", "prefix": "LOOKUP_RETURN_PARAMS__"}, "x_case": "upper"},
    )
    column: str = Field(
        description="The screen column on this row to fill with the returned value.",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS", "x_case": "upper"},
    )


class RulesWhen(BaseModel):
    """A conditional RULE override — when sibling column ``field`` equals ``value``, render THIS
    column with ``rules`` / ``rules_values`` instead of the column's base rule. The first matching
    entry wins; no match → the base ``rules``. ``rules = ""`` → plain input (no widget) — e.g. a JDE
    alias row where the value is typed directly, not looked up. Reactive per row / form state, in the
    dialog AND grid. Lives on the TARGET column, like ``default_when`` / ``visible_when``.

    **Per-rule binds.** Each conditional lookup gets its OWN ``lookup_param_binds`` + ``return_binds``
    — NOT the column's shared ones — because two rules on the same discriminator usually need
    different params: on f00950's FSDTAI, FSSETY 6/8 → ``get_form_name`` narrowed by ``OBNM``, while
    FSSETY 2/4 → ``get_data_item`` which must NOT be narrowed by OBNM (it would return nothing). The
    column-level ``lookup_param_binds`` / ``return_binds`` then apply only to the BASE rule (when no
    entry matches). Every referenced lookup is still loaded ONCE per distinct bind value (and cached);
    only the per-cell rule choice is per-row."""

    # x_summary → the editor's list row reads "FSSETY · 2/4 · get_data_item" so two entries on the
    # same discriminator are distinguishable (without it both rows just showed "FSSETY").
    model_config = ConfigDict(extra="forbid", json_schema_extra={"x_summary": ["field", "value", "rules_values"]})

    field: str = Field(
        description="The sibling column whose value selects the rule (e.g. FSSETY).",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS", "x_case": "upper"},
    )
    value: str | list[str] = Field(description="The discriminator value, or list of values, that selects this rule.")
    rules: str | None = Field(
        default=None,
        json_schema_extra={"x_enum_ref": "DICTIONARY_RULES"},
        description="The rule to apply: BOOLEAN / ENUM / LOOKUP / SEQUENCE — or blank for a plain input (no widget).",
    )
    rules_values: str | None = Field(
        default=None,
        json_schema_extra={
            "x_visible_when": RULE_SOURCE_WHEN,
            "x_title_when": RULE_SOURCE_TITLE_WHEN,
            "x_enum_ref_when": {
                "field": "rules",
                "map": {
                    "BOOLEAN": "BOOLEAN_TRUE_VALUES",
                    "ENUM": "ENUM_IDS",
                    "LOOKUP": "LOOKUP_IDS",
                    "POOL": "CONNECTOR_NAMES",
                    "SEQUENCE": "SEQUENCE_IDS",
                    "NN": "SEQUENCE_IDS",
                },
            },
        },
        description="The rule's id: ENUM → enum id; LOOKUP → lookup id; SEQUENCE/NN → sequence id; BOOLEAN → true marker.",
    )
    false_value: str | None = Field(
        default=None,
        description=(
            "BOOLEAN-only — value to write when the checkbox is unchecked, for THIS conditional rule "
            "(independent of the column's base false value). Blank infers it from the true value "
            "(Y→N, 1→0, true→false)."
        ),
        json_schema_extra={"x_visible_when": {"field": "rules", "value": "BOOLEAN"}},
    )
    lookup_param_binds: list["ParamBind"] = Field(
        default_factory=list,
        description=(
            "Params bound into THIS rule's LOOKUP query (when ``rules = LOOKUP``) — independent of the "
            "column's base binds and of any sibling rule's. Same shape as ``ColumnHint.lookup_param_binds``."
        ),
    )
    return_binds: list["ReturnBind"] = Field(
        default_factory=list,
        description="Fill sibling columns from THIS rule's LOOKUP pick — independent of the column's base return_binds.",
    )

    def as_dict(self) -> dict[str, Any]:
        return {
            "field": self.field, "value": self.value,
            "rules": self.rules, "rules_values": self.rules_values, "false_value": self.false_value,
            "lookup_param_binds": [b.model_dump(mode="json", exclude_none=True) for b in self.lookup_param_binds],
            "return_binds": [{"param": b.param, "column": b.column} for b in self.return_binds],
        }


class ColumnHint(BaseModel):
    """Display + edit metadata for one column on a screen. Drives both the grid (the table view)
    and the dialog form — set it once, both surfaces use it.

    ``label`` and ``format`` fall back to the shared field dictionary when not set here. The
    dictionary entry is looked up under ``dd`` if set, else the column ``name``; set ``dd = ""``
    to opt out of dictionary lookup entirely.

    The order of the ``columns`` list is the display order in the grid. Columns the read query
    returns but that aren't hinted here keep their discovery order and follow the hinted ones.
    """

    model_config = ConfigDict(extra="forbid")

    # ── General — what this column is + where it writes ──────────────────────────────────
    @model_validator(mode="before")
    @classmethod
    def _one_filter_setting(cls, data: Any) -> Any:
        """``filter`` (yes / no) and ``filter_place`` (none / panel / top) say one thing: the place decides when it
        is given, an older ``filter = true`` alone reads as *in the filters*."""
        if isinstance(data, dict):
            data = dict(data)
            place = data.get("filter_place")
            if place in (None, ""):
                data["filter_place"] = "panel" if data.get("filter") else "none"
            data["filter"] = data["filter_place"] != "none"
        return data

    name: str = Field(
        description="Result column this entry applies to (case-insensitive match).",
        # Column names by v1 convention are UPPERCASE (USR_ID / APPS_ID style).
        # Runtime match is case-insensitive, but normalising on save keeps the
        # saved screens.toml / connectors.toml consistent.
        json_schema_extra={"x_group": "General", "x_case": "upper"},
    )
    dd: str | None = Field(
        default=None,
        description="Inherit label / format / rule from this dictionary entry. Blank uses the column ``name`` as the key; set to ``\"\"`` to opt out.",
        json_schema_extra={"x_group": "General", "x_enum_ref": "DD_ENTRIES", "x_case": "upper"},
    )
    key: bool = Field(
        default=False,
        json_schema_extra={"x_group": "General"},
        description=(
            "Mark this column as part of the row's primary key. Drives Excel-import "
            "update-vs-insert matching, record locking and the add dialog's lookup suppression; "
            "to make it read-only in the edit dialog, set ``disable_on_edit``."
        ),
    )
    # ── Display — how the column renders in the grid / header ─────────────────────────────
    label: str | None = Field(default=None, json_schema_extra={"x_group": "Display"}, description="Display title in the grid header and the dialog field.")
    help: str | None = Field(
        default=None, json_schema_extra={"x_group": "Display"},
        description="A short line said under the field in the record form (blank = the dictionary item's).",
    )
    help_l: dict[str, str] = Field(
        default_factory=dict, title="Help translations", description="The help line per language.",
        json_schema_extra={"x_group": "Display", "x_key_enum_ref": "SUPPORTED_LANGUAGES"},
    )
    hidden: bool = Field(default=False, json_schema_extra={"x_group": "Display"}, description="Hide this column by default — in the grid (the operator can un-hide it via the grid's Columns menu) and in the record form.")
    form_only: bool = Field(
        default=False, json_schema_extra={"x_group": "Display"},
        description="Shown in the record form (its tab) but not in the grid by default — the grid's Columns menu still offers it. For a detail the form edits that would crowd the list (an address line, a call's parameters).",
    )
    format: str | None = Field(
        default=None,
        description="How to render the value (date / number / boolean / currency / …). Overrides the dictionary format.",
        json_schema_extra={"x_group": "Display", "x_enum_ref": "DICTIONARY_TYPE"},
    )
    align: Literal["left", "right", "center"] | None = Field(
        default=None,
        description="Cell alignment (blank auto-picks based on type).",
        json_schema_extra={"x_group": "Display", "x_enum_ref": "COLUMN_ALIGN"},
    )
    width: int | None = Field(default=None, json_schema_extra={"x_group": "Display"}, description="Fixed column width in pixels (blank = auto-size).")
    wrap: bool = Field(default=False, json_schema_extra={"x_group": "Display"}, description="Wrap long text over several lines in the grid (default: one line, cut with an ellipsis).")
    sub: str | None = Field(
        default=None, json_schema_extra={"x_group": "Display", "x_enum_ref": "SCREEN_COLUMNS", "x_case": "upper"},
        description=(
            "Another column of the row, said under this column's value in the grid in smaller, muted text — a label "
            "with its help under it, a code with its title. Blank = nothing under the value."
        ),
    )
    tone_from: str | None = Field(
        default=None, json_schema_extra={"x_group": "Display", "x_enum_ref": "SCREEN_COLUMNS", "x_case": "upper"},
        description=(
            "A column of the row that says this value's colour (``neutral``, ``blue``, ``green``, ``red``, ``orange``, "
            "``purple``, ``yellow``): the value is shown as a tag of that colour — a state the query has already "
            "judged. Blank = plain text (or the colours of the column's list)."
        ),
    )
    tags: bool = Field(
        default=False, json_schema_extra={"x_group": "Display"},
        description=(
            "The value holds several, separated by commas (``global, db-nomaubl``): each is shown as a tag, and a "
            "filter that equals one of them finds the rows holding it."
        ),
    )
    params_of: str | None = Field(
        default=None, json_schema_extra={"x_group": "Display", "x_enum_ref": "SCREEN_COLUMNS", "x_case": "upper"},
        description=(
            "For a column whose format is ``pairs`` (``name = value``, one per line): the column of this "
            "screen that names an ENDPOINT — of the screen's connector, or of another API connector written "
            "``connector.endpoint`` (``ais_connection.jde_invoice_entry``). The record form then shows one "
            "labelled field per parameter of that endpoint (its help, a dropdown for its choices) instead "
            "of free lines — the parameters of a call someone fills in. The column may name a SERVICE instead (a shared "
            "action's id): one field per input of the Service (its label, purpose, required). Blank = free names."
        ),
    )
    card: Literal["title", "show", "hide"] | None = Field(
        default=None, json_schema_extra={"x_group": "Display"},
        description=(
            "On a phone, where the grid is a list of cards: ``title`` puts this column in the card's "
            "heading, ``show`` always gives it a line, ``hide`` never shows it there. Blank = the grid "
            "decides: the first two columns are the heading, the next four are lines, the others open "
            "with \"+N\"."
        ),
    )
    drill: str | None = Field(
        default=None,
        json_schema_extra={"x_group": "Display", "x_enum_ref": "ROW_MENU_ACTIONS"},
        description=(
            "Render the value as a link that fires this row-menu action (its id — a `navigate`) for the row: "
            "the key column becomes the drill, no menu needed. Opens like the action says (a tab, or the "
            "in-place panel)."
        ),
    )
    colspan: int | None = Field(
        default=None,
        json_schema_extra={"x_group": "Display"},
        description="Dialog layout: how many dialog-grid columns this field spans (blank = 1). Only affects the edit dialog, not the grid.",
    )
    # ── Filter — grid filter panel + conditional column visibility ────────────────────────
    filter: bool = Field(default=False, json_schema_extra={"x_group": "Filter", "x_hidden": True}, description="Show this column in the table's filter panel.")
    filter_place: Literal["none", "panel", "top"] = Field(
        default="none",
        json_schema_extra={"x_group": "Filter", "x_segments": {"none": "No filter", "panel": "In the filters", "top": "At the top"}},
        description=(
            "Whether the reader can filter on this column, and where the filter is shown: in the advanced filters, "
            "opened on demand, or at the top of the screen, always in sight — for the few choices a reader makes "
            "first (a date column there joins the screen's period picker). A configuration that only says "
            "``filter = true`` reads as *in the filters*."
        ),
    )
    filter_period: Literal["all", "today", "yesterday", "last7", "last30", "thisMonth", "lastMonth", "thisQuarter", "thisYear", "lastYear", "last12"] | None = Field(
        default=None, json_schema_extra={"x_group": "Filter"},
        description="A date filter shows a period (from / to); the preset it opens on. Blank: no period, every row.")
    filter_from: list[FilterDep] = Field(default_factory=list, json_schema_extra={"x_group": "Filter"}, description="Cascading filters — narrow this column's options based on other filters.")
    visible_when: VisibleWhen | list[VisibleWhen] | None = Field(default=None, json_schema_extra={"x_group": "Filter"}, description="Show this column only when a filter has a specific value. Multiple rules are AND-ed.")
    # ── Rules — the column's widget + conditional rules + lookup config ───────────────────
    rules: str | None = Field(
        default=None,
        json_schema_extra={"x_group": "Rules", "x_enum_ref": "DICTIONARY_RULES"},
        description=(
            "How to render and validate the column's value. BOOLEAN renders a checkbox, ENUM a "
            "dropdown, LOOKUP a searchable picker. Leave blank to inherit from the dictionary "
            "entry. Set here when one screen needs a different widget than the global default."
        ),
    )
    rules_values: str | None = Field(
        default=None,
        json_schema_extra={
            "x_group": "Rules",
            # no ``x_visible_when`` here: a column that leaves its kind blank takes the dictionary's,
            # and may still name its own list — the designer hides the field by the EFFECTIVE kind
            "x_title_when": RULE_SOURCE_TITLE_WHEN,
            "x_enum_ref_when": {
                "field": "rules",
                "map": {
                    "BOOLEAN": "BOOLEAN_TRUE_VALUES",
                    "ENUM": "ENUM_IDS",
                    "LOOKUP": "LOOKUP_IDS",
                    "POOL": "CONNECTOR_NAMES",
                    "SEQUENCE": "SEQUENCE_IDS",
                    "NN": "SEQUENCE_IDS",
                },
            },
        },
        description=(
            "The rule's value: BOOLEAN → the true marker (Y / 1 / true); ENUM → the enum id; "
            "LOOKUP → the lookup id; SEQUENCE / NN → the sequence id."
        ),
    )
    rules_when: list[RulesWhen] = Field(
        default_factory=list,
        json_schema_extra={"x_group": "Rules"},
        description=(
            "Conditional rule overrides: when a sibling column has a given value, render THIS column "
            "with a different rule (or none → plain input). Each entry is {field, value, rules, "
            "rules_values}; the first match wins, no match → the base ``rules``. Reactive per row / "
            "form (dialog + grid). Use when one physical column means different things per kind — e.g. "
            "on f00950 FSFRDV is a version LOOKUP for app security but a plain value for an alias. "
            "All referenced lookups load once; only the per-cell choice is per-row."
        ),
    )
    # ── Edit — edit constraints (required / read-only) ────────────────────────────────────
    required: bool = Field(
        default=False,
        json_schema_extra={"x_group": "Edit"},
        description="Operator must fill this column before saving.",
    )
    required_when: list[VisibleWhen] = Field(
        default_factory=list,
        json_schema_extra={"x_group": "Edit"},
        description=(
            "Conditional required — required only when every condition holds against the live form "
            "(the dialog). Each entry is {field, value}. Empty → the static ``required`` decides."
        ),
    )
    disabled: bool = Field(
        default=False,
        json_schema_extra={"x_group": "Edit"},
        description="Read-only — the operator sees the value but can't change it.",
    )
    disabled_when: list[VisibleWhen] = Field(
        default_factory=list,
        json_schema_extra={"x_group": "Edit"},
        description=(
            "Conditional read-only — locked only when every condition holds against the live form "
            "(the dialog). Each entry is {field, value}. Empty → the static ``disabled`` decides."
        ),
    )
    disable_on_add: bool = Field(
        default=False,
        json_schema_extra={"x_group": "Edit"},
        description=(
            "Read-only when ADDING a new row (still editable when editing an existing one). "
            "Use for a column whose value is system-assigned on create and must not be typed."
        ),
    )
    disable_on_edit: bool = Field(
        default=False,
        json_schema_extra={"x_group": "Edit"},
        description=(
            "Read-only when EDITING an existing row (still editable when adding a new one). "
            "Use for a key whose value must not change after creation; a key that does need "
            "editing stays editable when this is off. Honoured by both the dialog and the grid's "
            "bulk edit, since it lives on the column."
        ),
    )
    justify: Literal["right_blank", "right_zero", "left"] | None = Field(
        default=None,
        json_schema_extra={"x_group": "Edit"},
        description=(
            "Per-column override of the dictionary's write-side justification (JDE F9210.FRDRUL). "
            "``right_blank`` / ``right_zero`` force right-adjust (space / zero fill); ``left`` forces "
            "left-justified even when the dictionary marks the data item right-adjust — for a code "
            "that's right-justified in one table but trimmed in others (e.g. KY: right-adjust in "
            "F0005's UDC, plain elsewhere). Blank = inherit the dictionary entry's ``justify``."
        ),
    )
    justify_from: str | None = Field(
        default=None,
        json_schema_extra={"x_group": "Edit", "x_enum_ref": "SCREEN_COLUMNS", "x_case": "upper"},
        description=(
            "GENERIC value column: take this column's right/left justification AND width PER ROW from "
            "the data item named in another column's value. F00950's FSFRDV / FSTHDV set this to "
            "``FSDTAI`` — at write time the framework reads FSDTAI (e.g. ``MCU``), looks up that data "
            "item's dictionary ``justify`` + ``size``, and right-justifies the value to that width "
            "(then the column's CHAR padding fills the rest). Replaces a per-query CASE/LPAD."
        ),
    )
    # ── Defaults — pre-fill / conditional forced default / conditional write ──────────────
    default: str | None = Field(
        default=None,
        json_schema_extra={"x_group": "Defaults"},
        description="Pre-fill value when adding a new row.",
    )
    default_when: list[DefaultWhen] = Field(
        default_factory=list,
        json_schema_extra={"x_group": "Defaults"},
        description=(
            "Conditional forced defaults: when a sibling column has a given value, set THIS column "
            "to a value and lock it (read-only) on the dialog + grid. Each entry is "
            "{field, value, default}; the first matching rule wins. Reactive (add + edit). Use for "
            "values determined by the row's kind — e.g. FSSETY='S' forces FSDTAI=0."
        ),
    )
    write_when: VisibleWhen | list[VisibleWhen] | None = Field(
        default=None,
        json_schema_extra={"x_group": "Defaults"},
        description=(
            "Write this column only when the condition holds. Opt-in and INDEPENDENT of "
            "``visible_when`` (a hidden column can still be written — e.g. a key resolved by a "
            "lookup). When set and it does NOT hold for the row, the column is written as its "
            "type-neutral value (blank / 0) and its data-dictionary default/rule is suppressed — so "
            "a field that's irrelevant to the row's kind (e.g. a JDE security flag for a security "
            "type that doesn't use it) isn't dirtied by an inherited default. Blank → always written "
            "(unchanged behaviour). Multiple rules are AND-ed; the ``field`` must be a column carried "
            "in the write (the discriminator, e.g. the security type)."
        ),
    )
    # ── Rules (cont.) — LOOKUP-only display/behaviour (shown in the Rules tab) ────────────
    hide_label: bool = Field(
        default=False,
        json_schema_extra={"x_group": "Rules"},
        description=(
            "A LOOKUP / ENUM column normally shows TWO grid columns — the code (ID) and the "
            "resolved label. Set this to show ONLY the code column when the description isn't "
            "needed. The picker dropdown still shows code + label. Default: label shown."
        ),
    )
    multiple: bool = Field(
        default=False,
        json_schema_extra={"x_group": "Rules"},
        description=(
            "A LOOKUP / ENUM column that holds SEVERAL codes in one value (``errorTech,terminal``): the grid shows "
            "one tag per code, the record form a list to tick several. The codes are kept in the order ticked."
        ),
    )
    separator: str = Field(
        default=",",
        json_schema_extra={"x_group": "Rules", "x_visible_when": {"field": "multiple", "value": True}},
        description="What separates the codes in the value of a column holding several (``,`` by default).",
    )
    checklist: bool = Field(
        default=False,
        json_schema_extra={"x_group": "Rules", "x_visible_when": {"field": "multiple", "value": True}},
        description="A column holding several codes: in the record form, its choices as cards to tick (grouped, each with a hint), instead of a list.",
    )
    checklist_group: str | None = Field(
        default=None,
        json_schema_extra={"x_group": "Rules", "x_visible_when": {"field": "checklist", "value": True}},
        description="A column of the lookup's rows whose values head the groups of cards (a page's menu, an action's view).",
    )
    checklist_hint: str | None = Field(
        default=None,
        json_schema_extra={"x_group": "Rules", "x_visible_when": {"field": "checklist", "value": True}},
        description="A column of the lookup's rows shown under each card's label (what the choice gives).",
    )
    insert_names: str | None = Field(
        default=None,
        json_schema_extra={"x_group": "Rules", "x_enum_ref": "LOOKUP_IDS"},
        description=(
            "A text the user writes with names filled in later (a message with {doc}, {status}): a dictionary enum (its "
            "values said in words, in the user's language) or lookup whose values are offered beside the field, the one "
            "picked inserted in braces where the cursor is — in a ``pairs`` column, into the field being typed in."
        ),
    )
    show: Literal["label", "both", "code"] | None = Field(
        default=None,
        json_schema_extra={"x_group": "Rules"},
        description=(
            "A LOOKUP / ENUM column shown as ONE grid column — the Data Explorer's choice for a coded field: "
            "``both`` = the code and its label together (``RI · Invoice``), ``label`` = the label alone, ``code`` = the "
            "code alone. Blank: two columns, the code and its label (the default). Filtering, sorting and the export "
            "use the text shown; editing still picks a code."
        ),
    )
    lookup_param_binds: ParamBinds = Field(
        default_factory=list,
        json_schema_extra={"x_group": "Rules"},
        description=(
            "Narrow this column's BASE lookup query by binding extra parameters. Used when the "
            "lookup depends on another field's value — e.g. picking a role narrows by the "
            "row's current application id. When the column has ``rules_when`` entries, each "
            "conditional rule carries its OWN binds — this list applies only to the base rule."
        ),
    )
    return_binds: list[ReturnBind] = Field(
        default_factory=list,
        json_schema_extra={"x_group": "Rules"},
        description=(
            "For a LOOKUP column: when a value is picked, fill sibling columns on the same row "
            "from the picked row's returned fields. Each entry maps a lookup ``return_params`` "
            "field → a target column on this screen. Applies in the dialog, the grid bulk-edit, "
            "and on Excel import (import fills only an empty target — an explicit value wins). "
            "Example: on f00950 OBNM's lookup returns SY, bound to fill the product-code column. "
            "With ``rules_when`` entries, each conditional rule carries its own ``return_binds``; "
            "this applies to the base rule."
        ),
    )
    sensitive: bool | None = Field(
        default=None,
        json_schema_extra={"x_group": "General"},
        description=(
            "Whether this column holds sensitive data, for the AI assistant (``[ai] hide_sensitive``): "
            "hidden from what the assistant is given when true. Blank → as the column's dictionary "
            "item says; false → not sensitive here even if the item is."
        ),
    )
    group: str | None = Field(
        default=None,
        json_schema_extra={"x_group": "General", "x_enum_ref": "COLUMN_GROUPS"},
        description=(
            "When set, this column lives on a RELATED 1:1 table (it comes from the read query's "
            "JOIN) and is written back through the screen's matching ``column_groups`` entry on Save "
            "— not the main update query. Blank → the column writes to the main table."
        ),
    )

    @property
    def visible_when_rules(self) -> list[VisibleWhen]:
        """``visible_when`` normalised to a list (a single rule → ``[rule]``; unset → ``[]``)."""
        if self.visible_when is None:
            return []
        return [self.visible_when] if isinstance(self.visible_when, VisibleWhen) else list(self.visible_when)

    @property
    def write_when_rules(self) -> list[VisibleWhen]:
        """``write_when`` normalised to a list (a single rule → ``[rule]``; unset → ``[]``)."""
        if self.write_when is None:
            return []
        return [self.write_when] if isinstance(self.write_when, VisibleWhen) else list(self.write_when)

    @property
    def dictionary_key(self) -> str:
        """The dictionary entry to consult for an un-set ``label``/``format`` (``dd`` or, if
        ``dd`` is the empty string, none — set ``dd = ""`` to opt a column out of the dictionary)."""
        return self.name if self.dd is None else self.dd


# --------------------------------------------------------------------------- #
# SQL connector
# --------------------------------------------------------------------------- #


def _validate_sql_field(v: str | dict[str, str]) -> str | dict[str, str]:
    """Shared validator for the ``sql`` field on :class:`CrudSlot` and :class:`QueryDef` —
    accepts a string (single dialect-independent statement) OR a dict keyed by SQLAlchemy
    backend name. A dict must carry a non-empty ``default`` variant; that's the fallback
    when the runtime pool's dialect isn't explicitly listed."""
    if isinstance(v, dict):
        if "default" not in v:
            raise ValueError("a per-dialect sql map must include a 'default' key")
        if not v.get("default", "").strip():
            raise ValueError("the 'default' sql variant must not be empty")
    return v


class CrudSlot(BaseModel):
    """One CRUD slot inside a :class:`TableDef` — the SQL + executable bits.

    Carries **no metadata of its own**: a table's ``label`` / ``description`` / ``name``
    live on the parent :class:`TableDef`. The slot only knows how to *execute* its
    statement against the pool. Same ``sql`` shape rules as :class:`QueryDef` (single
    string OR per-dialect map with a required ``default``)."""

    model_config = ConfigDict(extra="forbid")

    sql: str | dict[str, str] = Field(
        description=(
            "The SQL statement with ``:name`` placeholders. Use a per-dialect map "
            "(``{ default = \"…\", oracle = \"…\" }``) to ship variants per database "
            "backend; ``default`` is required."
        ),
    )
    writable: bool = Field(
        default=False,
        description=(
            "Allow non-SELECT statements (INSERT / UPDATE / DELETE). Required for any "
            "mutating slot — the runtime defaults this on ``put`` / ``post`` / ``delete`` "
            "slots when the SQL says so, but the explicit flag wins."
        ),
    )
    params: list[ParamDef] = Field(
        default_factory=list,
        json_schema_extra={"x_group": "Params"},
        description="Declared parameters — give each ``:name`` placeholder a form label and a default.",
    )

    @field_validator("sql")
    @classmethod
    def _require_default(cls, v: str | dict[str, str]) -> str | dict[str, str]:
        return _validate_sql_field(v)


#: the kinds of column a declared table may have — written in each database's own type by liberty.connectors.ddl
COLUMN_TYPES = ("text", "integer", "bigint", "number", "date", "datetime", "boolean", "clob")


class ColumnDef(BaseModel):
    """One column of a table the application owns (:class:`TableStructure`)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, description="The column's name in the database.")
    type: Literal["text", "integer", "bigint", "number", "date", "datetime", "boolean", "clob"] = Field(
        default="text", description="What the column holds: text (with a size), whole number, decimal number, date, moment, yes / no, long text.")
    size: int | None = Field(default=None, ge=1, le=4000, description="text: the most characters it holds (255 when not said).")
    precision: int | None = Field(default=None, ge=1, le=38, description="number: the digits in all (none: as the database allows).")
    scale: int | None = Field(default=None, ge=0, le=38, description="number: the digits after the decimal point.")
    nullable: bool = Field(default=True, description="Whether the column may be left empty (a key never is).")
    key: bool = Field(default=False, description="Part of the table's primary key.")
    default: str | None = Field(default=None, description="A fixed value written when a row gives none (text as it is, a number as digits).")
    dd: str | None = Field(default=None, description="The dictionary item that names and formats it in the screens.")


class IndexDef(BaseModel):
    """An index of a table the application owns."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, description="The index's name in the database.")
    columns: list[str] = Field(min_length=1, description="The columns it is made of, in order.")
    unique: bool = Field(default=False, description="No two rows may have the same values.")


class TableStructure(BaseModel):
    """The structure of a table the application owns — declared here, created and kept up to date in the database by
    the framework (:mod:`liberty.connectors.ddl`: a missing table, column or index is created, a text or a number
    widened; nothing is ever dropped or narrowed by itself). A table without one (a JD Edwards table) is never touched."""

    model_config = ConfigDict(extra="forbid")

    table: str | None = Field(default=None, description="Its name in the database (empty: the table's own name).")
    schema_: str | None = Field(default=None, alias="schema", description="The database schema it is in (empty: the connection's own).")
    columns: list[ColumnDef] = Field(default_factory=list, description="Its columns, in order.")
    indexes: list[IndexDef] = Field(default_factory=list, description="Its indexes.")


class TableDef(BaseModel):
    """A first-class CRUD table — one operator-facing entity with its own metadata + up
    to four executable slots (``get`` / ``put`` / ``post`` / ``delete``).

    Replaces the v1-style flat list of CRUD-suffixed queries where ``label`` / ``description``
    were duplicated across each slot. Now there's one canonical home for the table's
    metadata; the slots only carry SQL. Every cross-file reference still uses the
    synthesised name ``<table.name>_<slot>`` (e.g. ``f0092_get``) — the connector builds
    a flat name → query index at load time so callers don't see the shape change."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        description=(
            "The table's base name — the operator-visible identifier (e.g. ``f0092``). "
            "Synthetic query names follow ``<name>_<slot>`` (``f0092_get``, ``f0092_put``, …) "
            "and that's what every screen / dictionary / action reference uses."
        ),
    )
    label: str | None = Field(
        default=None,
        json_schema_extra={"x_group": "Advanced"},
        description="Short name shown in listings.",
    )
    description: str | None = Field(
        default=None,
        json_schema_extra={"x_group": "Advanced"},
        description="Longer description of what this table represents.",
    )
    get: CrudSlot | None = Field(
        default=None,
        json_schema_extra={"x_group": "Get"},
        description="The READ slot (SELECT). Synthesised name ``<name>_get``.",
    )
    put: CrudSlot | None = Field(
        default=None,
        json_schema_extra={"x_group": "Put"},
        description="The UPDATE slot. Synthesised name ``<name>_put``.",
    )
    post: CrudSlot | None = Field(
        default=None,
        json_schema_extra={"x_group": "Post"},
        description="The INSERT slot. Synthesised name ``<name>_post``.",
    )
    delete: CrudSlot | None = Field(
        default=None,
        json_schema_extra={"x_group": "Delete"},
        description="The DELETE slot. Synthesised name ``<name>_delete``.",
    )
    structure: TableStructure | None = Field(
        default=None,
        json_schema_extra={"x_group": "Structure"},
        description="The table's columns and indexes when the application owns it: the framework creates and widens it.",
    )

    def slots(self) -> list[tuple[str, CrudSlot]]:
        """Iterate present slots in CRUD order — used by the connector loader to build
        synthetic ``<name>_<crud>`` entries in its flat query index."""
        out: list[tuple[str, CrudSlot]] = []
        for crud in ("get", "put", "post", "delete"):
            slot = getattr(self, crud)
            if slot is not None:
                out.append((crud, slot))
        return out


class QueryDef(BaseModel):
    """A standalone named SQL query — one of the three "single SQL per entity" kinds:

    * **custom** queries (``[[connectors.X.queries]]``) — anything the operator wired by
      hand that doesn't fit the CRUD-table shape;
    * **sequence** queries (``[[connectors.X.sequences]]``) — value sources for a
      dictionary SEQUENCE rule;
    * **lookup** queries (``[[connectors.X.lookups]]``) — value sources for a dictionary
      LOOKUP rule.

    The section a query sits in *is* its type (no ``type`` field on the entry — that was
    the v1-Phase-3 shape we deprecated). Same ``sql`` rules as :class:`CrudSlot`: a single
    string OR a per-dialect map with a required ``default``.

    Per-screen display + behaviour (``columns`` hints, ``auto_load``, ``audit_table`` …)
    lives on the matching :class:`liberty.screens.config.Screen` and is threaded into the
    SQL connector by the route layer at execute time — same as Phase 3."""

    # ``extra = "ignore"`` (not "forbid") so a connectors.toml written under the v1-Phase-3
    # flat-queries shape keeps loading — the migration in :func:`parse_connectors` already
    # lifted such entries into the right section, but a hand-edited file with a stray
    # ``type`` field on a custom query parses without surfacing the deprecated field as a
    # validation error.
    model_config = ConfigDict(extra="ignore")

    name: str = Field(description="Unique name within the connector. The permission string is ``sql:<connector>:<name>``.")
    sql: str | dict[str, str] = Field(description="The SQL statement with ``:name`` placeholders. Use a per-dialect map (``{ default = \"…\", oracle = \"…\" }``) to ship variants per database backend; ``default`` is required.")
    writable: bool = Field(default=False, description="Allow non-SELECT statements (INSERT / UPDATE / DELETE). Required for any mutating query.")
    params: list[ParamDef] = Field(default_factory=list, json_schema_extra={"x_group": "Params"}, description="Declared parameters — give each ``:name`` placeholder a form label and a default.")
    label: str | None = Field(default=None, json_schema_extra={"x_group": "Advanced"}, description="Short name shown in listings.")
    description: str | None = Field(default=None, json_schema_extra={"x_group": "Advanced"}, description="Longer description of what this query returns.")

    @field_validator("sql")
    @classmethod
    def _require_default(cls, v: str | dict[str, str]) -> str | dict[str, str]:
        return _validate_sql_field(v)

    def sql_for(self, dialect: str | None) -> str:
        """The SQL to run on a pool of *dialect* (falls back to ``default``)."""
        if isinstance(self.sql, str):
            return self.sql
        return self.sql.get(dialect or "", self.sql["default"])

    @property
    def default_sql(self) -> str:
        """The dialect-independent variant — used for statement-type / bind-param introspection."""
        return self.sql if isinstance(self.sql, str) else self.sql["default"]

    @property
    def dialects(self) -> list[str]:
        return ["default"] if isinstance(self.sql, str) else list(self.sql)


def _crud_slot_to_querydef(name: str, slot: CrudSlot, *, label: str | None, description: str | None, crud: str) -> QueryDef:
    """Lift a :class:`CrudSlot` into a flat :class:`QueryDef` for the connector's unified
    name → query index. ``writable`` defaults to True on the mutating slots when the slot
    doesn't say so explicitly; the runtime's statement-type guard already rejects bad
    INSERT/UPDATE/DELETE without ``writable``, so this is a no-op safety net."""
    writable = slot.writable or (crud != "get")
    return QueryDef(
        name=name,
        sql=slot.sql,
        writable=writable,
        params=list(slot.params),
        label=label,
        description=description,
    )


class SqlConnectorConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["sql"]
    pool: str = Field(
        default="default", description="Default pool this connector's queries run on.",
        json_schema_extra={"x_enum_ref": "POOL_NAMES"},  # pick from configured pools (combobox)
    )
    pools: list[str] = Field(
        default_factory=list,
        description=(
            "Additional pools this connector may run against at runtime (multi-environment: "
            "one connector, many JDE/DB instances). A request/job/UI can select any pool in "
            "``[pool] + pools`` via the ``X-Liberty-Pool`` header / a step's ``source_pool`` — "
            "the queries + screens stay shared, only the target DB changes. Empty ⇒ this "
            "connector is single-pool (``pool`` only), behaving exactly as before."
        ),
        json_schema_extra={"x_enum_ref": "POOL_NAMES"},  # each entry picks from configured pools
    )
    licensed: bool = Field(default=False, description="Require a valid [license] key. Without one this connector isn't loaded.")
    package: str | None = Field(default=None, description="The application package that delivers it (`plugins/<app>`): it travels, installs, upgrades and is removed with that application, whatever else uses it — shared pieces (a JD Edwards connection several applications read) are given one. Empty: the usual rule (a connector named after its application, or serving it alone; a pool with its connectors). Nothing else changes: the licence still follows `applications`.")
    applications: list[str] = Field(
        default_factory=list,
        description=(
            "The licensed applications this connector serves. It is loaded when the licence covers one of them: "
            "a connector that is only a part of an application (its services, its second database) follows that "
            "application; a licensed application whose data another one reads stays loaded for it — without its "
            "own menu, pages, functions and jobs being offered. Empty: the connector stands alone."
        ),
        json_schema_extra={"x_enum_ref": "CONNECTOR_NAMES"},
    )
    licensed_with: list[str] = Field(
        default_factory=list,
        description=(
            "The licensed applications this one is sold with: a licence key that covers one of them unlocks this "
            "application too (NomaExch comes with NomaJDE). Only for a licensed connector named after its "
            "application; never for nomasx1 / nomajde / nomadoc, unlocked by their own name. Empty: the key must "
            "name the application."
        ),
        json_schema_extra={"x_enum_ref": "CONNECTOR_NAMES"},
    )
    max_rows: int | None = Field(default=None, description="Default SELECT row cap. Falls back to the pool's, then 1000. A per-screen / per-request cap takes precedence.")
    schema_defaults: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "Schema names that are optional in the pool: a name the pool does not map takes the pool's mapping of "
            "another one (`UDO_SEC = \"SY\"`: `#SCHEMA.UDO_SEC#` is the pool's `UDO_SEC` when it sets one, else its "
            "`SY`). The same holds for the database links. For a table that sits in its usual library on most "
            "installations and elsewhere on a few."
        ),
    )
    dd_prefix: int = Field(
        default=0, ge=0, le=4,
        description=(
            "Length of the table prefix in physical column names (JDE: 2 — ABCO, MCCO, SDCO all carry the "
            "data item CO). Lets a role's data scope on a dictionary item (`dd = \"CO\"`) reach every "
            "table, whatever the prefix, without a screen hint per column. 0: column names are the items."
        ),
    )
    show_in_switcher: bool = Field(
        default=True,
        description="Show this connector in the top app switcher.",
    )
    home: str | None = Field(
        default=None,
        description="Landing menu item id when this app is picked.",
        json_schema_extra={"x_enum_ref": "MENU_HOME_ITEMS"},
    )
    home_by_role: dict[str, str] = Field(
        default_factory=dict,
        description="A landing menu item per role ({role: menu item id}): a user lands on the item of their first role listed here, else on `home`.",
        json_schema_extra={"x_key_enum_ref": "ROLE_NAMES", "x_value_enum_ref": "MENU_HOME_ITEMS"},
    )
    tables: list[TableDef] = Field(
        default_factory=list,
        json_schema_extra={"x_group": "Tables"},
        description=(
            "CRUD tables exposed by this connector — each entry owns one canonical "
            "``label`` / ``description`` and up to four executable slots (get / put / "
            "post / delete). Synthesised query names follow ``<table_name>_<slot>``."
        ),
    )
    queries: list[QueryDef] = Field(
        default_factory=list,
        json_schema_extra={"x_group": "Queries"},
        description="Custom standalone queries — anything that doesn't fit the CRUD-table shape.",
    )
    sequences: list[QueryDef] = Field(
        default_factory=list,
        json_schema_extra={"x_group": "Sequences"},
        description=(
            "Sequence queries — value sources for dictionary SEQUENCE rules. Each is "
            "addressed by its own ``name``."
        ),
    )
    lookups: list[QueryDef] = Field(
        default_factory=list,
        json_schema_extra={"x_group": "Lookups"},
        description=(
            "Lookup queries — value sources for dictionary LOOKUP rules. Each is "
            "addressed by its own ``name``."
        ),
    )

    def iter_named_queries(self) -> "list[tuple[str, QueryDef]]":
        """The unified name → QueryDef index used by the SQL connector at load time.

        Order: tables (each slot synthesised as ``<table.name>_<slot>``), then
        ``queries`` (custom), then ``sequences``, then ``lookups``. Duplicate names
        raise :class:`ValueError` — the caller treats it as a config error."""
        out: list[tuple[str, QueryDef]] = []
        seen: set[str] = set()
        def _push(name: str, q: QueryDef) -> None:
            if name in seen:
                raise ValueError(
                    f"duplicate query name {name!r} — a CRUD slot synthesised name "
                    f"collides with a sibling query in the same connector; rename one."
                )
            seen.add(name)
            out.append((name, q))
        for tbl in self.tables:
            for crud, slot in tbl.slots():
                qname = f"{tbl.name}_{crud}"
                _push(qname, _crud_slot_to_querydef(
                    qname, slot, label=tbl.label, description=tbl.description, crud=crud,
                ))
        for q in self.queries:
            _push(q.name, q)
        for q in self.sequences:
            _push(q.name, q)
        for q in self.lookups:
            _push(q.name, q)
        return out


# --------------------------------------------------------------------------- #
# API connector
# --------------------------------------------------------------------------- #

AuthType = Literal["none", "basic", "bearer", "api_key", "oauth2", "user_jwt"]


class EndpointSource(BaseModel):
    """Where a generated endpoint comes from — what "Create from…" was asked, kept so the endpoint
    can be built again when the object it describes changes on the server ("Refresh")."""

    model_config = ConfigDict(extra="forbid")

    generator: str = Field(description="The id of the connector's generator that built it.")
    candidate: str = Field(description="The object it was built for, as the generator names it.")
    options: dict[str, Any] = Field(default_factory=dict, description="The answers given when it was created (which columns, which options).")


class EndpointDef(BaseModel):
    """A named HTTP endpoint relative to the connector's ``base_url``."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(description="Unique name within the connector. The permission string is ``api:<connector>:<name>``.")
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"] = Field(
        default="GET",
        description="HTTP method.",
        json_schema_extra={"x_enum_ref": "HTTP_METHOD"},
    )
    source: EndpointSource | None = Field(default=None, json_schema_extra={"x_group": "Advanced"}, description="Set on an endpoint a generator built (\"Create from…\"): what it was built from, for \"Refresh\". Leave it alone.")
    writable: bool = Field(default=False, description="This endpoint changes something on the server (it submits, creates, runs…). The AI assistant then calls it only through its write tool: the user holds ``ai:write`` and accepts a card in the chat (over MCP, ``[ai] mcp_changes``). Leave off for an endpoint that only reads.")
    path: str = Field(default="", description="Path appended to the connector's base URL. Supports ``{{placeholder}}`` substitution. Use an absolute URL to bypass the base URL.")
    headers: dict[str, str] = Field(default_factory=dict, json_schema_extra={"x_group": "Headers"}, description="Per-endpoint headers (merged over the connector's defaults). Values support ``{{placeholders}}``.")
    query_params: dict[str, str] = Field(default_factory=dict, json_schema_extra={"x_group": "Headers"}, description="Query-string parameters. Values support ``{{placeholders}}``.")
    skip_blank_query: bool = Field(default=False, json_schema_extra={"x_group": "Headers"}, description="A query-string parameter whose value comes out blank is left out of the call (``?instance=`` is not sent) — for a server whose optional filters must be absent, not empty.")
    body: str | None = Field(default=None, description="Request body template with ``{{placeholders}}``. For multipart: ``name=value`` (text) or ``name=@path;filename=X;contentType=Y`` (file).")
    acting_user: bool | None = Field(default=None, json_schema_extra={"x_group": "Advanced"}, description="Name the signed-in user to the server on this call, in the connector's acting-user header (``acting_user_header``): the server then works for him (his inbox, his rights), the connector still signing in with its own account. Blank: as the connector says (``acting_user_all``); ``false``: never on this endpoint — a call that must stay the connector's own (an account kept in step by a job). Nobody signed in (a job): no header, the connector's account acts.")
    timeout: float | None = Field(default=None, json_schema_extra={"x_group": "Advanced"}, description="Seconds this endpoint's call may take, in place of the connector's timeout — for a call the server answers only when its work is done (a processing run). Empty: the connector's.")
    max_answer_mb: float | None = Field(default=None, gt=0, json_schema_extra={"x_group": "Advanced"}, description="The largest answer this endpoint takes, in MB: a larger one is refused — the call fails, saying its size — for an answer handed on whole (a file a page shows, sent to the browser inside the reply). Empty: no limit.")
    content_type: str = Field(default="application/json", description="Content-Type of the request body.")
    callable: str | None = Field(default=None, description="``module:function`` of an application's plugin that SERVES this endpoint instead of an HTTP call — for what one call cannot do (several calls in one session: find a row, check it, change it). The function receives the endpoint's parameters as keyword arguments — or, when ``body`` is set, the JSON object the body gives once its ``{{placeholders}}`` are filled — plus ``connectors`` / ``connector`` / ``settings`` when it names them, and returns the answer as an object; an exception is the endpoint's failure. Everything after the call is the endpoint's as usual (rows, error and warning fields, response map, \"changes data\"). Only a function discovered under ``plugins/`` (``j_*``) can be named. ``method`` and ``path`` are then unused.")
    action: str | None = Field(default=None, description="The id of a SHARED ACTION (actions.toml) that SERVES this endpoint instead of an HTTP call: steps composed in the action designer — queries, endpoints, plugin functions, conditions, loops — exposed as one call. The endpoint's parameters (or, when ``body`` is set, the JSON object the body gives once filled) are the action's inputs (``INPUT.<name>``; one not given takes the action's own default); what the action ``return``s is the answer, with its ``messages``; a step that fails is the endpoint's failure. The action runs with the ENDPOINT's permission: a caller needs ``api:<connector>:<endpoint>`` only — its steps are not checked again against the caller (the caller's row-level data scope still applies). ``method`` and ``path`` are then unused; not with ``callable``.")
    rows_field: str | None = Field(default=None, json_schema_extra={"x_group": "Rows"}, description="Dot-path to the LIST of records in the JSON response (``data.items``, ``fs_P01012_W01012B.data.gridData.rowset``). With it, a screen can read this endpoint as it reads a query: ``connector`` = this connector, ``read_query`` = this endpoint; the screen's filters are the endpoint's parameters and its row limit the endpoint's own.")
    row_map: dict[str, str] = Field(default_factory=dict, json_schema_extra={"x_group": "Rows"}, description="Column name → key of a record (``AN8 = \"z_AN8_19\"``; a dot-path reaches into a nested record). The columns are these, in this order — named so the dictionary recognises them. Empty = the records' own keys.")
    labels_field: str | None = Field(default=None, json_schema_extra={"x_group": "Rows"}, description="Dot-path to an object giving each record key its title (``fs_….data.gridData.columns``) — a column's label when neither the screen nor the dictionary names it.")
    more_field: str | None = Field(default=None, json_schema_extra={"x_group": "Rows"}, description="Dot-path to the server's \"there is more\" flag (``fs_….data.gridData.summary.moreRecords``): the screen then says the result is truncated.")
    empty_on: list[str] = Field(default_factory=list, json_schema_extra={"x_group": "Rows"}, description="For a server that REFUSES when there is nothing to list (an HTTP 404, an error \"no active users match\"): the texts — part of the server's error, or its HTTP status (``404``) — that mean \"no rows\". A screen then shows an empty list instead of an error. Any other refusal stays an error.")
    limit_param: str | None = Field(default=None, json_schema_extra={"x_group": "Rows"}, description="The parameter that carries the maximum number of rows (``MAX``). A screen then fills it from its own row limit — the grid's \"Max rows\", the screen's ``max_rows`` — and does not show it as an input; without a limit, the parameter's default applies.")
    total_field: str | None = Field(default=None, json_schema_extra={"x_group": "Rows"}, description="Dot-path to the number of rows the server HOLDS for the request (``total``, ``page.totalElements``), when it returns only the first ones: the screen then says \"300 of 12 480\" instead of only \"truncated\".")
    page_param: str | None = Field(default=None, json_schema_extra={"x_group": "Rows"}, description="The parameter that carries the PAGE asked for (1 = the first), for a server that returns its rows page by page — with ``limit_param`` as the page's size and ``total_field`` as the number of rows it holds. The screen's pager then asks the server for each page, so every row can be reached, not only the first ones.")
    sort_param: str | None = Field(default=None, json_schema_extra={"x_group": "Rows"}, description="The parameter that carries the column to sort on (``SORT``). The screen's sort is then done by the SERVER, on everything it holds — not on the rows returned. Leave empty for a server that cannot sort: the grid sorts what it received.")
    sort_dir_param: str | None = Field(default=None, json_schema_extra={"x_group": "Rows"}, description="The parameter that carries the sort's direction (``DIR``), filled with ``sort_asc`` or ``sort_desc``.")
    sort_asc: str = Field(default="asc", json_schema_extra={"x_group": "Rows"}, description="What the server calls ascending.")
    sort_desc: str = Field(default="desc", json_schema_extra={"x_group": "Rows"}, description="What the server calls descending.")
    sort_map: dict[str, str] = Field(default_factory=dict, json_schema_extra={"x_group": "Rows"}, description="Column name → what the server calls it when sorting, where it differs from the record's key (``row_map``) or the column's own name.")
    filter_op_suffix: str | None = Field(default=None, json_schema_extra={"x_group": "Rows"}, description="For a server that takes a filter's OPERATOR beside its value: what is added to the parameter's name to carry it (``__op`` → ``NAME__op``; the parameter must be declared). The operator the reader picks (contains, equals, starts with, empty…) is then applied by the server on everything it holds. Without it, a parameter column is sent as a plain value.")
    filter_ops: dict[str, str] = Field(default_factory=dict, json_schema_extra={"x_group": "Rows"}, description="The framework's operator → the server's word for it, where they differ (``notEquals = \"ne\"``). Operators: contains, equals, notEquals, startsWith, endsWith, empty, notEmpty.")
    error_fields: list[str] = Field(default_factory=list, json_schema_extra={"x_group": "Response"}, description="Dot-paths into the JSON response where the server puts its errors when it answers 200 all the same (``errors``, ``result.messages``, ``fs_P01012_W01012A.errors``). When one of them holds something, the call is a failure and its error is that content — an action or a job step then stops instead of going on as if it had worked.")
    message_field: str | None = Field(default=None, json_schema_extra={"x_group": "Response"}, description="Dot-path where the server says, in words, what it did (``statusMessage``): shown to the user after a screen's save through the endpoint — the form closes, the message stays on screen, with the warnings when there are some.")
    warning_fields: list[str] = Field(default_factory=list, json_schema_extra={"x_group": "Response"}, description="Dot-paths where the server puts its warnings (``fs_P01012_W01012A.warnings``, ``result.errors[errorLevel=2]``): reported with the answer (``warnings``), the call stands. Like ``error_fields``, a path may end with a filter on a list's items, ``[field=value]`` — for a server that puts errors and warnings in one list.")
    response_field: str | None = Field(default=None, json_schema_extra={"x_group": "Response"}, description="Dot-path into the JSON response to extract (e.g. ``data.0.id``). Blank returns the whole response.")
    response_map: dict[str, str] = Field(default_factory=dict, json_schema_extra={"x_group": "Response"}, description="Extract several fields from the response: ``{output_name = dot.path}``.")
    params: list[ParamDef] = Field(default_factory=list, json_schema_extra={"x_group": "Params"}, description="Declared parameters for the ``{{placeholders}}``.")
    label: str | None = Field(default=None, json_schema_extra={"x_group": "Advanced"}, description="Short name shown in listings.")
    description: str | None = Field(default=None, json_schema_extra={"x_group": "Advanced"}, description="Longer description of what this endpoint does.")
    group: str | None = Field(default=None, json_schema_extra={"x_group": "Advanced"}, description="The heading this endpoint is listed under in the connector's editor (``P01012 — Address Book``, ``Monitoring``): the endpoints of one application, one subject, kept together. Display only.")

    @model_validator(mode="after")
    def _one_server(self) -> EndpointDef:
        if self.callable and self.action:
            raise ValueError(f"endpoint '{self.name}': served by a function (callable) OR by an action — not both")
        return self

    @property
    def uses_session(self) -> bool:
        """The endpoint is made in a session of the server (``{{session}}`` or a value the session keeps,
        ``{{session.<name>}}``, in its path, body, query or headers): see
        :attr:`ApiConnectorConfig.session_start`. Not one served by a function or an action — those make their calls."""
        if self.callable or self.action:
            return False
        return any(_SESSION_PLACEHOLDER.search(t or "") for t in (self.path, self.body, *self.query_params.values(), *self.headers.values()))


_SESSION_PLACEHOLDER = re.compile(r"\{\{session(?:\.[A-Za-z_][A-Za-z0-9_]*)?\}\}")


class ApiTargetConfig(BaseModel):
    """The server an API connector calls for one SQL pool (one JDE environment): what differs
    from the connector's own server. The endpoints stay the connector's, shared."""

    model_config = ConfigDict(extra="forbid")

    server: str | None = Field(
        default=None,
        description="The HTTP server pool of this environment (Liberty → Pools): its address, its account, its password or token and its TLS check are read from it, and the fields below are not.",
        json_schema_extra={"x_enum_ref": "POOL_NAMES"},
    )
    base_url: str | None = Field(default=None, description="This environment's base URL. Blank = the connector's. Supports ${ENV} refs.")
    auth_username: str | None = Field(default=None, description="Username on this environment's server. Blank = the connector's.")
    auth_password: str | None = Field(default=None, description="Password on this environment's server. Blank = the connector's. May be an ``ENC:`` value.", json_schema_extra={"format": "password"})
    auth_token: str | None = Field(default=None, description="Bearer token / API key on this environment's server. Blank = the connector's. May be an ``ENC:`` value.", json_schema_extra={"format": "password"})
    verify_ssl: bool | None = Field(default=None, description="Verify this server's TLS certificate. Blank = the connector's setting.")
    auth_jwt_key: str | None = Field(default=None, description="The key that signs a token per user on this environment's server (``user_jwt``). Blank = the connector's. May be an ``ENC:`` value.", json_schema_extra={"format": "password"})
    acting_user_key: str | None = Field(default=None, description="What signs the acting-user token for this environment's server. Blank = the connector's. May be an ``ENC:`` value.", json_schema_extra={"format": "password"})


class EndpointGenerator(BaseModel):
    """A way to create an endpoint of this connector from what its server describes — "an endpoint
    for this report, with one variable per option". The logic is the application's: a plugin
    function called in three steps by the endpoint editor (``step`` = ``search`` → the candidates
    for a text; ``options`` → what to ask about the chosen candidate; ``build`` → the endpoint,
    added to the connector unsaved, for the operator to review)."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(description="Unique id within the connector.")
    label: str = Field(description="What it creates, as shown in the editor's \"Create from…\" list (An orchestration, A report version…).")
    callable: str = Field(description="The plugin function that does it, ``module:function`` (a ``j_`` entry point under plugins/). It receives ``connectors``, ``connector`` (this connector's name), ``step``, ``query``, ``candidate`` and ``options``.")
    description: str | None = Field(default=None, description="A sentence on what the created endpoint does and what its variables are.")


class EndpointExport(BaseModel):
    """A way to write an endpoint of this connector as files another tool imports — "this JD Edwards
    endpoint as an Orchestrator Studio orchestration". The logic is the application's: a plugin function
    called in two steps by the endpoint editor and the assistant (``step`` = ``options`` → what to ask
    about the endpoint; ``build`` → the files, downloaded by the operator). Nothing is written by Liberty."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(description="Unique id within the connector.")
    label: str = Field(description="What the endpoint is written as, as shown on the endpoint's Export button (An Orchestrator Studio orchestration…).")
    callable: str = Field(description="The plugin function that writes it, ``module:function`` (a ``j_`` entry point under plugins/). It receives ``connectors``, ``connector`` (this connector's name), ``step``, ``endpoint`` (its name), ``definition`` (the endpoint as edited, saved or not) and ``options``.")
    description: str | None = Field(default=None, description="A sentence on what the files are and how the other tool takes them.")
    deliver: bool = Field(default=False, description="EXPERIMENTAL — also import the files into the other tool from Liberty (the function's ``check`` and ``deliver`` steps), when the application offers it. Off unless you turn it on: the other tool may only offer an undocumented service for it (the Orchestrator Studio's import), which a new release may change.")


class ApiConnectorConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("date_format")
    @classmethod
    def _date_pattern(cls, v: str | None) -> str | None:
        v = (v or "").strip() or None
        if v is not None and not re.search(r"yy", v):
            raise ValueError(f"date_format {v!r}: a pattern with the year (yyyy or yy), the month (MM) and the day (dd) — e.g. MM/dd/yyyy")
        return v

    @field_validator("date_format_from")
    @classmethod
    def _date_function(cls, v: str | None) -> str | None:
        v = (v or "").strip() or None
        if v is not None and not re.fullmatch(r"[\w.]+:\w+", v):
            raise ValueError(f"date_format_from {v!r}: a plugin function, module:function — e.g. nomajde.ais_steps:j_date_format")
        return v

    type: Literal["api"]
    licensed: bool = Field(default=False, description="Gate this connector behind a valid [license] key — without one (the open framework) it isn't loaded.")
    package: str | None = Field(default=None, description="The application package that delivers it (`plugins/<app>`): it travels, installs, upgrades and is removed with that application, whatever else uses it — shared pieces (a JD Edwards connection several applications read) are given one. Empty: the usual rule (a connector named after its application, or serving it alone; a pool with its connectors). Nothing else changes: the licence still follows `applications`.")
    applications: list[str] = Field(
        default_factory=list,
        description=(
            "The licensed applications this connector serves. It is loaded when the licence covers one of them: "
            "a connector that is only a part of an application (its services, its second database) follows that "
            "application; a licensed application whose data another one reads stays loaded for it — without its "
            "own menu, pages, functions and jobs being offered. Empty: the connector stands alone."
        ),
        json_schema_extra={"x_enum_ref": "CONNECTOR_NAMES"},
    )
    licensed_with: list[str] = Field(
        default_factory=list,
        description=(
            "The licensed applications this one is sold with: a licence key that covers one of them unlocks this "
            "application too (NomaExch comes with NomaJDE). Only for a licensed connector named after its "
            "application; never for nomasx1 / nomajde / nomadoc, unlocked by their own name. Empty: the key must "
            "name the application."
        ),
        json_schema_extra={"x_enum_ref": "CONNECTOR_NAMES"},
    )
    show_in_switcher: bool = Field(
        default=True,
        description="Show this connector in the top app switcher.",
    )
    home: str | None = Field(
        default=None,
        description="Landing menu item id when this app is picked.",
        json_schema_extra={"x_enum_ref": "MENU_HOME_ITEMS"},
    )
    home_by_role: dict[str, str] = Field(
        default_factory=dict,
        description="A landing menu item per role ({role: menu item id}): a user lands on the item of their first role listed here, else on `home`.",
        json_schema_extra={"x_key_enum_ref": "ROLE_NAMES", "x_value_enum_ref": "MENU_HOME_ITEMS"},
    )
    server: str | None = Field(
        default=None,
        description=(
            "The HTTP server pool this connector calls (Liberty → Pools, kind HTTP server): its address, its account, "
            "its password or token, its signing key and certificate, its TLS check are read from it — the base URL "
            "and the credential fields here are then not read. One place for what belongs to the installation; "
            "how the connector authenticates (the scheme below) and its endpoints stay here."
        ),
        json_schema_extra={"x_enum_ref": "POOL_NAMES"},
    )
    base_url: str = Field(default="", description="Base URL endpoints are relative to, e.g. https://api.example.com. Supports ${ENV} refs. Not read when the connector names a `server`. (Leave blank only then, or if every endpoint uses an absolute path.)")
    auth_type: AuthType = Field(
        default="none",
        description="Authentication scheme. Pick the right one and only the fields it needs will appear.",
        json_schema_extra={"x_enum_ref": "AUTH_TYPE"},
    )
    # Auth fields are scoped to the matching ``auth_type`` via ``x_visible_when`` so the form
    # only shows what's actually used. Switching auth_type doesn't drop the stored values —
    # they stay in the model so flipping back to a previous mode restores them.
    auth_username: str | None = Field(
        default=None,
        description="Username for the request. Also available as the ``{{username}}`` placeholder. With ``user_jwt``: the service account used when no user can be named (see ``auth_jwt_fallback``).",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": ["basic", "oauth2", "user_jwt"]}},
    )
    auth_password: str | None = Field(
        default=None,
        description="Password for the request. Also available as ``{{password}}``. May be an ``ENC:`` value (decrypted at runtime).",
        json_schema_extra={"x_group": "Auth", "format": "password", "x_visible_when": {"field": "auth_type", "value": ["basic", "oauth2", "user_jwt"]}},
    )
    auth_token: str | None = Field(
        default=None,
        description="Static bearer token / API key. Also available as ``{{token}}``. May be an ``ENC:`` value.",
        json_schema_extra={"x_group": "Auth", "format": "password", "x_visible_when": {"field": "auth_type", "value": ["bearer", "api_key"]}},
    )
    auth_api_key_header: str = Field(
        default="X-Api-Key",
        description="Header name to carry the API key (e.g. ``X-Api-Key``, ``Authorization``).",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "api_key"}},
    )
    auth_token_endpoint: str | None = Field(
        default=None,
        description="Token-endpoint URL the connector POSTs to fetch a fresh token.",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "oauth2"}},
    )
    auth_token_field: str | None = Field(
        default=None,
        description="Dot-path to the token in the token-endpoint response (e.g. ``access_token`` or ``userInfo.token``).",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "oauth2"}},
    )
    auth_token_body: str | None = Field(
        default=None,
        description="Request body posted to the token endpoint. Supports ``{{username}}`` / ``{{password}}`` placeholders.",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "oauth2"}},
    )
    auth_token_content_type: str = Field(
        default="application/json",
        description="Content-Type of the token-request body (``application/json`` or ``application/x-www-form-urlencoded``).",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "oauth2"}},
    )
    auth_token_headers: dict[str, str] = Field(
        default_factory=dict,
        description="Extra headers sent on the token request (e.g. a client-id header).",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "oauth2"}},
    )
    auth_token_ttl: int = Field(
        default=3300,
        description="How long (seconds) to cache a fetched token before refreshing. Default 3300 = 55 min.",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "oauth2"}},
    )
    auth_token_header: str | None = Field(
        default=None,
        description=(
            "The header the token is sent in, the token alone in it — JD Edwards AIS: ``jde-AIS-Auth``. "
            "Blank: ``Authorization: Bearer <token>``."
        ),
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "oauth2"}},
    )
    auth_token_refresh_on: list[int] = Field(
        default_factory=lambda: [401],
        description=(
            "The answers that mean the token has ended: a new token is fetched and the call made once more. "
            "JD Edwards AIS answers an ended session with 444."
        ),
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "oauth2"}},
    )
    # ``user_jwt``: each call is made AS THE SIGNED-IN USER. The connector signs a short-lived JSON Web
    # Token that names the user on the server and sends it as ``Authorization: Bearer`` — the server
    # trusts the certificate of this key (JD Edwards: the HTML server's external JWT trust), so no
    # password of the user is kept anywhere. Who the user is on the server comes from a user attribute.
    auth_jwt_key: str | None = Field(
        default=None,
        description="The private key that signs the tokens: the PEM text, or the path of a PEM file on the server. May be an ``ENC:`` value. Whoever holds it can act as any user of the server: protect it like the master key.",
        json_schema_extra={"x_group": "Auth", "format": "password", "x_visible_when": {"field": "auth_type", "value": "user_jwt"}},
    )
    auth_jwt_certificate: str | None = Field(
        default=None,
        description="Optional. The certificate of the key (the PEM text or the path of the .cer / .pem file given to the server): its fingerprint is then written in the token's header (``x5t``), which some servers use to pick the certificate.",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "user_jwt"}},
    )
    auth_jwt_algorithm: Literal["RS256", "RS384", "RS512"] = Field(
        default="RS256", description="How the token is signed.",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "user_jwt"}},
    )
    auth_jwt_user_attribute: str = Field(
        default="jde_user",
        description="The attribute of the Liberty user that holds his name on the server (set by an administrator, never by the user). Blank = the Liberty user name itself.",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "user_jwt"}},
    )
    auth_jwt_uppercase: bool = Field(
        default=True, description="Write the user's name in upper case in the token (JD Edwards user IDs are).",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "user_jwt"}},
    )
    auth_jwt_claim: str = Field(
        default="sub", description="The claim of the token that carries the user's name.",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "user_jwt"}},
    )
    auth_jwt_issuer: str | None = Field(
        default=None, description="The token's issuer (``iss``), when the server checks it.",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "user_jwt"}},
    )
    auth_jwt_audience: str | None = Field(
        default=None, description="The token's audience (``aud``), when the server checks it.",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "user_jwt"}},
    )
    auth_jwt_ttl: int = Field(
        default=300, ge=30, le=3600, description="How long (seconds) a signed token is valid. Short on purpose: a new one is signed when needed.",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "user_jwt"}},
    )
    auth_jwt_fallback: Literal["refuse", "service"] = Field(
        default="refuse",
        description="When no user can be named — a job, or a user without the attribute: ``refuse`` the call, or make it with the ``service`` account (the username / password above).",
        json_schema_extra={"x_group": "Auth", "x_visible_when": {"field": "auth_type", "value": "user_jwt"}},
    )
    # The acting user: the connector signs in with its own account (any auth above) AND names the signed-in user in a
    # header, as a short-lived signed token, on the endpoints marked ``acting_user`` — the server works for that user
    # (NomaUBL: ``X-Acting-User``, HS256 with a secret both share; the account needs the server's acting-user right).
    acting_user_header: str | None = Field(
        default=None,
        description="The header that names the signed-in user to the server (NomaUBL: ``X-Acting-User``), sent on the endpoints marked \"acting user\" beside the connector's own sign-in. Blank: never.",
        json_schema_extra={"x_group": "Acting user"},
    )
    acting_user_key: str | None = Field(
        default=None,
        description="What signs that token: the secret shared with the server (HS256…) or a private key in PEM (RS256). May be an ``ENC:`` value; taken from the server pool's signing key when the connector names a server. Whoever holds it can act as any user of the server.",
        json_schema_extra={"x_group": "Acting user", "format": "password"},
    )
    acting_user_algorithm: Literal["HS256", "HS384", "HS512", "RS256", "RS384", "RS512"] = Field(
        default="HS256", description="How the token is signed.", json_schema_extra={"x_group": "Acting user"},
    )
    acting_user_attribute: str = Field(
        default="",
        description="The user attribute that holds each user's account on the server (``nomaubl_user``) — set per user in Access → Users, under the application's name. A user without it, or blank here: his Liberty user name.",
        json_schema_extra={"x_group": "Acting user"},
    )
    acting_user_claim: str = Field(default="sub", description="The claim of the token that carries the user's name.", json_schema_extra={"x_group": "Acting user"})
    acting_user_uppercase: bool = Field(default=False, description="Write the user's name in upper case.", json_schema_extra={"x_group": "Acting user"})
    acting_user_ttl: int = Field(
        default=300, ge=30, le=3600, description="How long (seconds) a token is valid (NomaUBL refuses more than 600). A new one is signed when needed.",
        json_schema_extra={"x_group": "Acting user"},
    )
    acting_user_all: bool = Field(
        default=False,
        description="Name the signed-in user on EVERY call of this connector, not only on the endpoints marked \"acting user\": the server "
                    "applies that user's rights everywhere. An endpoint set to ``acting_user = false`` stays the connector's own. A call "
                    "made for nobody — a scheduled job, a server-side check — carries no header: the connector's account acts.",
        json_schema_extra={"x_group": "Acting user"},
    )
    acting_user_skip_roles: list[str] = Field(
        default_factory=list,
        description="Liberty roles whose holders are NEVER named to the server: their calls carry no acting-user header — the "
                    "connector's own account acts —, even on an endpoint marked \"acting user\". For the people who administer "
                    "the server through Liberty when the server refuses to be acted as an administrator (NomaUBL refuses an "
                    "account whose role has Settings).",
        json_schema_extra={"x_group": "Acting user", "x_enum_ref": "ROLE_NAMES"},
    )
    acting_user_skip_superusers: bool = Field(
        default=False,
        description="Liberty superusers are never named to the server either: their calls go as the connector's own account.",
        json_schema_extra={"x_group": "Acting user"},
    )
    # A SESSION on the server: what a server keeps between calls (JD Edwards' AIS: a form stack — the form a button
    # opened, the next call acts on it) lives in a session the calls name. An endpoint whose path, body, query or
    # headers carry ``{{session}}`` is made in one: the connector starts it with ``session_start``, reads it at
    # ``session_field``, ends it with ``session_end`` (which receives ``{{session}}``). A shared action run on the server
    # (an endpoint it serves, a screen's button, the assistant) keeps ONE session per connector and server for its whole
    # run, ended when the run ends whatever happened; an endpoint called on its own gets one for that call.
    session_start: str | None = Field(
        default=None,
        description="The endpoint of this connector that starts a session (JD Edwards' AIS: the token request), called with the connector's credentials (``{{username}}`` / ``{{password}}``). Blank: no session — an endpoint that names ``{{session}}`` is refused.",
        json_schema_extra={"x_group": "Session"},
    )
    session_field: str | None = Field(
        default=None,
        description="Where the start's answer gives the session, a dot-path (AIS: ``userInfo.token``).",
        json_schema_extra={"x_group": "Session"},
    )
    session_keep: dict[str, str] = Field(
        default_factory=dict,
        description="What the session keeps from each answer to send back on the next call: ``{name: dot-path in the answer}``, read by an endpoint as ``{{session.<name>}}`` (AIS: ``stackId`` / ``stateId`` / ``rid`` — the form stack's place, which every call moves on). Blank until an answer gives it.",
        json_schema_extra={"x_group": "Session"},
    )
    session_end: str | None = Field(
        default=None,
        description="The endpoint that ends a session (AIS: the logout), its ``{{session}}`` filled; called when the run that started the session ends, whatever happened. Blank: the server ends it at its own timeout.",
        json_schema_extra={"x_group": "Session"},
    )
    default_headers: dict[str, str] = Field(default_factory=dict, json_schema_extra={"x_group": "Transport"}, description="Headers sent on every request from this connector.")
    timeout: float = Field(default=30.0, json_schema_extra={"x_group": "Transport"}, description="Per-request timeout in seconds.")
    verify_ssl: bool = Field(default=True, json_schema_extra={"x_group": "Transport"}, description="Verify the server's TLS certificate (disable only for dev / self-signed).")
    date_format: str | None = Field(
        default=None, json_schema_extra={"x_group": "Transport"},
        description=("How this server reads a date: a pattern of yyyy, yy, MM, M, dd, d and separators (MM/dd/yyyy, "
                     "dd.MM.yyyy…). An endpoint's variables of type date are written so. JD Edwards: the date format of the "
                     "account the calls are made as. Blank: the format ``date_format_from`` detects, else a date is sent as given."),
    )
    date_format_from: str | None = Field(
        default=None, json_schema_extra={"x_group": "Transport", "x_enum_ref": "PLUGIN_CALLABLES"},
        description=("When ``date_format`` is blank: the plugin function (``module:function``, a ``j_`` entry point under "
                     "plugins/) that asks the server how it reads a date — it receives ``connectors``, ``connector`` (this "
                     "connector's name) and ``pool``, and answers the pattern (``MM/dd/yyyy``) or ``{\"date_format\": …}``. "
                     "Asked once per environment (and per user when each call is made as the signed-in user), kept until the "
                     "next reload; a failure is asked again a minute later, the dates then sent as given. JD Edwards: "
                     "``nomajde.ais_steps:j_date_format`` (the account's date format and separator, from AIS)."),
    )
    generators: list[EndpointGenerator] = Field(default_factory=list, json_schema_extra={"x_group": "Endpoints"}, description="Ways to create an endpoint from what the server describes — the editor's \"Create from…\" (see EndpointGenerator).")
    exports: list[EndpointExport] = Field(default_factory=list, json_schema_extra={"x_group": "Endpoints"}, description="Ways to write an endpoint as files another tool imports — the endpoint's \"Export…\" (see EndpointExport).")
    endpoints: list[EndpointDef] = Field(default_factory=list, json_schema_extra={"x_group": "Endpoints"}, description="The named HTTP endpoints this connector exposes.")
    pool: str | None = Field(
        default=None,
        description=(
            "The SQL pool (the environment) whose server ``base_url`` is — set it when the connector has "
            "``targets``. A call follows the pool picked for the screen (``X-Liberty-Pool``) or a job step's "
            "``pool``: this pool or none → this server, a pool in ``targets`` → that server."
        ),
        json_schema_extra={"x_group": "Environments", "x_enum_ref": "POOL_NAMES"},
    )
    targets: dict[str, ApiTargetConfig] = Field(
        default_factory=dict,
        description=(
            "One server per other SQL pool (environment), keyed by the pool's name: what differs from this "
            "server (URL, credentials, TLS check); the endpoints stay shared. A call made for a pool of the "
            "same environments (``pool`` and the pools of the SQL connectors that run on it) with no target "
            "here is refused — never sent to this server by default."
        ),
        json_schema_extra={"x_group": "Environments", "x_key_enum_ref": "POOL_NAMES"},
    )

    @model_validator(mode="after")
    def _targets_need_pool(self) -> ApiConnectorConfig:
        if self.targets and not self.pool:
            raise ValueError("targets need `pool`: the pool whose server base_url is")
        if self.pool and self.pool in self.targets:
            raise ValueError(f"`pool` {self.pool!r} is the connector's own server — it can't also be a target")
        return self

    @model_validator(mode="after")
    def _session_endpoints(self) -> ApiConnectorConfig:
        names = {e.name for e in self.endpoints}
        for label, value in (("session_start", self.session_start), ("session_end", self.session_end)):
            if value and value not in names:
                raise ValueError(f"{label} {value!r} is not an endpoint of this connector")
        if self.session_start:
            if not (self.session_field or "").strip():
                raise ValueError("session_start needs session_field: where its answer gives the session (userInfo.token)")
            start = next(e for e in self.endpoints if e.name == self.session_start)
            if start.uses_session:
                raise ValueError(f"session_start {self.session_start!r} cannot itself name {{{{session}}}}")
        else:
            using = [e.name for e in self.endpoints if e.uses_session]
            if using:
                raise ValueError(f"endpoint(s) {', '.join(using)} name {{{{session}}}}: set session_start (and session_field) first")
        return self

    @model_validator(mode="after")
    def _endpoint_names_unique(self) -> ApiConnectorConfig:
        # two endpoints of one name: a call reaches only one of them, without a word — refused, as a SQL
        # connector refuses two queries of one name
        seen: set[str] = set()
        for ep in self.endpoints:
            if ep.name in seen:
                raise ValueError(f"duplicate endpoint name {ep.name!r}: rename one")
            seen.add(ep.name)
        return self


ConnectorConfig = Annotated[
    Union[SqlConnectorConfig, ApiConnectorConfig],
    Field(discriminator="type"),
]


# --------------------------------------------------------------------------- #
# Top-level file
# --------------------------------------------------------------------------- #


class ConnectorsFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pools: dict[str, PoolConfig] = Field(default_factory=dict)
    connectors: dict[str, ConnectorConfig] = Field(default_factory=dict)


_CRUD_SUFFIXES = ("_get", "_put", "_post", "_delete")


def _classify_legacy_query(q: dict[str, Any]) -> str:
    """Pick a section name (``tables`` / ``queries`` / ``sequences`` / ``lookups``) for
    one legacy flat-shape query entry. ``type`` field wins when set; otherwise we fall
    back to a name-suffix guess (``_get``/``_put``/``_post``/``_delete`` → table, else
    custom). ``custom`` maps to ``queries`` (the new section name for standalone SQL)."""
    raw_type = q.get("type")
    if isinstance(raw_type, str):
        t = raw_type.strip().lower()
        if t == "table": return "tables"
        if t == "sequence": return "sequences"
        if t == "lookup": return "lookups"
        if t == "custom": return "queries"
        # Unknown type (e.g. the historical AI-scaffold bug emitted ``select``) falls
        # through to the suffix guess — no warning at this layer; the loader caller can
        # log if they care.
    name = q.get("name") or ""
    if isinstance(name, str) and name.lower().endswith(_CRUD_SUFFIXES):
        return "tables"
    return "queries"


def _split_legacy_queries(connector_name: str, flat: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Lift a flat ``[[connectors.X.queries]]`` list (Phase-3 shape, with a per-query
    ``type`` field) into the four-section shape the new models expect. Groups CRUD-suffixed
    entries by base into :class:`TableDef`-shaped dicts; promotes the GET slot's label /
    description onto the table (falls back to the first available slot). Drops the
    ``type`` field everywhere — sections are implicit now.

    Used by :func:`parse_connectors` on legacy files; also re-used by the admin save
    endpoint as a defensive boundary against a stale client sending the old shape."""
    tables_by_base: dict[str, dict[str, Any]] = {}
    customs: list[dict[str, Any]] = []
    sequences: list[dict[str, Any]] = []
    lookups: list[dict[str, Any]] = []
    for raw in flat:
        if not isinstance(raw, dict):
            # Anything that isn't a dict is a config error; let validation surface it.
            customs.append(raw)  # type: ignore[arg-type]
            continue
        q = dict(raw)
        section = _classify_legacy_query(q)
        q.pop("type", None)  # implicit now
        if section == "tables":
            name = str(q.get("name") or "")
            # Strip the CRUD suffix to find the base. Names without one shouldn't reach
            # here (classifier would have routed them to ``queries``) but guard anyway.
            base, crud = name, "get"
            for suf in _CRUD_SUFFIXES:
                if name.lower().endswith(suf):
                    base = name[: -len(suf)]
                    crud = suf[1:]   # "_get" → "get"
                    break
            tbl = tables_by_base.setdefault(base, {"name": base})
            # Promote label / description onto the table from the GET slot first, else
            # the first available slot. Existing values win — once promoted, later slots
            # don't overwrite.
            for meta_key in ("label", "description"):
                if meta_key in q:
                    if crud == "get" or meta_key not in tbl:
                        tbl[meta_key] = q.pop(meta_key)
                    else:
                        q.pop(meta_key, None)
            # The slot body is everything else (sql / writable / params).
            slot: dict[str, Any] = {}
            for k in ("sql", "writable", "params"):
                if k in q:
                    slot[k] = q[k]
            tbl[crud] = slot
        elif section == "sequences":
            sequences.append(q)
        elif section == "lookups":
            lookups.append(q)
        else:
            customs.append(q)
    return {
        "tables": list(tables_by_base.values()),
        "queries": customs,
        "sequences": sequences,
        "lookups": lookups,
    }


def _migrate_legacy_shape(data: dict[str, Any]) -> dict[str, Any]:
    """In-memory pre-pass: detect connectors using the legacy flat-queries shape
    (no ``tables`` / ``sequences`` / ``lookups`` sections, ``queries`` carries a ``type``
    field per entry) and rewrite them to the new sectioned shape *before* validation. A
    connector that already declares any of the new section keys is treated as new-shape
    and left alone — the migration is one-way and idempotent.

    Always returns a fresh dict; never mutates the caller's input."""
    connectors = data.get("connectors") or {}
    if not isinstance(connectors, dict) or not connectors:
        return data
    new_connectors: dict[str, Any] = {}
    changed = False
    for name, conn in connectors.items():
        if not isinstance(conn, dict) or conn.get("type") != "sql":
            new_connectors[name] = conn
            continue
        already_new = any(k in conn for k in ("tables", "sequences", "lookups"))
        flat = conn.get("queries")
        # The new shape ALSO uses ``queries`` (for custom standalone queries) — only
        # call this "legacy" when the flat-list entries have a ``type`` field on them
        # OR when no other section is present and the queries look CRUD-named.
        needs_migration = False
        if isinstance(flat, list) and not already_new:
            needs_migration = any(
                isinstance(q, dict) and "type" in q for q in flat
            ) or any(
                isinstance(q, dict)
                and isinstance(q.get("name"), str)
                and q["name"].lower().endswith(_CRUD_SUFFIXES)
                for q in flat
            )
        if not needs_migration:
            new_connectors[name] = conn
            continue
        # Migrate this connector in memory. Preserve every non-``queries`` field.
        rest = {k: v for k, v in conn.items() if k != "queries"}
        split = _split_legacy_queries(name, list(flat or []))
        new_conn: dict[str, Any] = dict(rest)
        for section in ("tables", "queries", "sequences", "lookups"):
            entries = split.get(section) or []
            if entries:
                new_conn[section] = entries
        new_connectors[name] = new_conn
        changed = True
    if not changed:
        return data
    out = dict(data)
    out["connectors"] = new_connectors
    return out


def parse_connectors(data: dict[str, Any], *, env: dict[str, str] | None = None) -> ConnectorsFile:
    """Validate a raw TOML dict into a :class:`ConnectorsFile` (after env substitution).

    Auto-migrates the legacy flat ``[[connectors.X.queries]]`` shape (per-query ``type``
    field, CRUD slots as siblings) into the new sectioned shape (``tables`` / ``queries``
    / ``sequences`` / ``lookups``). The migration is in-memory only — operators still
    have to save through the admin endpoint to rewrite the file on disk in the new
    shape."""
    return ConnectorsFile.model_validate(_migrate_legacy_shape(substitute_env(data, env=env)))


def read_raw_pools(path: Path | str | None) -> dict[str, Any]:
    """The raw ``[pools.*]`` of a TOML file (``${VAR}`` references unresolved); ``{}`` when the
    file is missing or no path is given."""
    if path is None or not Path(path).exists():
        return {}
    with Path(path).open("rb") as fh:
        return dict(tomllib.load(fh).get("pools") or {})


def overlay_pools(data: dict[str, Any], pools_path: Path | str | None) -> dict[str, Any]:
    """*data* (a raw connectors.toml) with the pools of *pools_path* (``[connectors] pools_path``)
    replacing its same-named ones — the effective pools of an install that keeps its own."""
    local = read_raw_pools(pools_path)
    if not local:
        return data
    return {**data, "pools": {**(data.get("pools") or {}), **local}}


def load_connectors_file(
    path: Path | str, *, env: dict[str, str] | None = None, pools_path: Path | str | None = None,
) -> ConnectorsFile:
    """Load and validate ``connectors.toml`` (its pools overlaid by *pools_path*'s, when given).
    A missing file yields an empty config."""
    path = Path(path)
    data: dict[str, Any] = {}
    if path.exists():
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    data = overlay_pools(data, pools_path)
    if not data:
        return ConnectorsFile()
    return parse_connectors(data, env=env)
