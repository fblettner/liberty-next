"""The shared **field dictionary** — ``config/dictionary.toml``.

v1's ``ly_dictionary`` defined a field once (``dd_id`` → label, type, rules, default)
and reused it across every table/form within an *app* (each app had its own); ``ly_dictionary_l``
carried the per-language labels. v2 keeps that idea as a config file: a connector query's
``columns`` hints *reference* a dictionary entry (``{ name = "USR_NAME", dd = "USR_NAME" }`` —
and a bare ``{ name = "USR_NAME" }`` looks the entry up under the column name), and the SQL
connector resolves the label/format at result time (a per-column ``label``/``format`` on the hint
still overrides, like v1's ``col_label``/``col_type``). v1's per-app isolation maps to **per-connector
sections** (``[connectors.<name>.entries.*]``) — a ``[connectors.nomasx1]`` query consults
``[connectors.nomasx1.entries.*]`` first, then the top-level ``[entries.*]`` (a shared/common pool),
so two migrated apps can't clash on a ``dd_id``. The migration emits this from ``ly_dictionary``
(+ ``ly_dictionary_l``); ``liberty-migrate dictionary --connector <name>`` nests under that connector.

Example::

    default_language = "en"

    # shared — consulted by every connector as a fallback
    [entries.AUDIT_DATE]
    label = "Audit Date"

    # the nomasx1 app's dictionary
    [connectors.nomasx1.entries.USR_NAME]
    label  = "User Name"
    format = "text"
    [connectors.nomasx1.entries.USR_NAME.l]
    fr = "Nom d'utilisateur"

    [connectors.nomasx1.entries.USR_STATUS]
    label  = "Status"
    format = "boolean"
    [connectors.nomasx1.entries.USR_STATUS.l]
    fr = "Statut"
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator

from liberty.framework_enums import RULE_SOURCE_TITLE_WHEN, RULE_SOURCE_WHEN


class DictionaryEntry(BaseModel):
    """One shared field definition. ``l`` maps a language code → translated label
    (v1's ``ly_dictionary_l``); ``rules`` / ``rules_values`` / ``default`` are v1's
    ``dd_rules`` family — carried verbatim. The SQL connector *does* interpret the
    display-relevant ones (``BOOLEAN`` / ``ENUM`` / ``LOOKUP`` — see :meth:`DictionaryFile.resolve_rule`)
    and emits them as a ``Column.rule``; the form-layer ones (``SEQUENCE`` / ``SYSDATE`` / ``LOGIN`` /
    ``PASSWORD`` / ``CURRENT_DATE``) are pass-through until Phase 6."""

    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, description="Display title for this field.")
    format: str | None = Field(
        default=None,
        description="How to render the cell — pick a built-in (date / number / boolean / …) or type a custom format.",
        json_schema_extra={"x_enum_ref": "DICTIONARY_TYPE"},
    )
    decimals: int | None = Field(
        default=None, ge=0, le=9,
        description=(
            "Decimal places. For `jdenumber` (a JD Edwards amount, stored without a decimal point) the "
            "implied places: the value is divided by 10^decimals on read and multiplied back on write and "
            "in filters (F9210.FRCDEC). For the other numeric formats, the places shown."
        ),
    )
    rules: str | None = Field(
        default=None,
        description="Display rule. BOOLEAN renders ✓/✗, ENUM shows a label per code, LOOKUP resolves a code to a label via a query, SEQUENCE / NN auto-fill on insert, PASSWORD masks input, POOL offers the installation's database pools.",
        json_schema_extra={"x_group": "Rule", "x_enum_ref": "DICTIONARY_RULES"},
    )
    rules_values: str | None = Field(
        default=None,
        description="The rule's argument — true-value for BOOLEAN, enum id for ENUM, lookup id for LOOKUP, sequence id for SEQUENCE / NN, for POOL a connector (only the pools it may run on; blank = every pool). The dropdown changes based on the chosen rule.",
        json_schema_extra={
            "x_group": "Rule",
            # shown only for a kind that needs it, under the name of what it is for that kind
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
    )
    false_value: str | None = Field(
        default=None,
        description=(
            "BOOLEAN-only — value to write when the checkbox is unchecked. Blank infers it from "
            "the true value (``Y``→``N``, ``1``→``0``, ``true``→``false``); anything else sends NULL."
        ),
        json_schema_extra={"x_group": "Rule", "x_visible_when": {"field": "rules", "value": "BOOLEAN"}},
    )
    default: str | None = Field(
        default=None,
        description="Initial value when a new row is added.",
        json_schema_extra={"x_group": "Rule"},
    )
    justify: Literal["right_blank", "right_zero"] | None = Field(
        default=None,
        description=(
            "Write-side justification for fixed-width CHAR columns — JD Edwards' F9210.FRDRUL rule. "
            "``right_blank`` (*RAB / *RABN: right-adjust, space fill) or ``right_zero`` (*RAZ: "
            "right-adjust, zero fill). Empty = left-justified (the default). Applied when binding "
            "INSERT / UPDATE values and the WHERE keys, so a right-justified code (e.g. F0005's KY) "
            "matches the stored value without an LPAD in the query. Override per column on the screen."
        ),
        json_schema_extra={"x_group": "Advanced"},
    )
    size: int | None = Field(
        default=None,
        description=(
            "The data item's stored width — JD Edwards' F9210.FRDTAS (e.g. MCU = 12). Used when a "
            "GENERIC value column points at this item via the column's ``justify_from``: F00950's "
            "FSFRDV / FSTHDV right-justify to the width of the data item named in FSDTAI, not their "
            "own (wider) column. Empty = fall back to the column's physical width."
        ),
        json_schema_extra={"x_group": "Advanced"},
    )
    sensitive: bool = Field(
        default=False,
        description=(
            "The item holds sensitive data (a person's name, an e-mail, a bank identifier…). Where "
            "the installation hides sensitive data from the AI assistant (``[ai] hide_sensitive``), "
            "every column carrying this item is left out of what the assistant is given — in the "
            "chat and through MCP. It changes nothing in the screens themselves."
        ),
        json_schema_extra={"x_group": "Rule"},
    )
    lookup_params: dict[str, str] = Field(
        default_factory=dict,
        title="Lookup params",
        description=(
            "Static values bound to the LOOKUP query's parameters — needed when the query has "
            "``:param`` placeholders (a JDE UDC query usually needs SY / RT to return rows). "
            "Keys auto-suggest the params declared on the picked lookup."
        ),
        json_schema_extra={"x_group": "Rule", "x_key_enum_ref": "CURRENT_LOOKUP_PARAMS",
                           "x_visible_when": {"field": "rules", "value": "LOOKUP"}},
    )
    l: dict[str, str] = Field(
        default_factory=dict,
        title="Translations",
        description="Per-language label overrides.",
        json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"},
    )
    help: str | None = Field(
        default=None,
        description="A short line said under the field in a record form: what to type, what it changes.",
    )
    help_l: dict[str, str] = Field(
        default_factory=dict,
        title="Help translations",
        description="The help line per language.",
        json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"},
    )
    # Upgrade-safety flag — see Screen.override for the full story. Default False.
    override: bool = Field(
        default=False,
        description=(
            "Mark this dictionary entry as a customer customisation that an upgrade-package "
            "import should NOT overwrite. Default False — operators opt in after editing."
        ),
        json_schema_extra={"x_group": "Advanced"},
    )

    def label_for(self, language: str | None) -> str | None:
        """The label in *language* if a translation exists, else the default label."""
        if language and self.l:
            return self.l.get(language) or self.label
        return self.label

    def help_for(self, language: str | None) -> str | None:
        """The help line in *language* if a translation exists, else the default one."""
        return help_in(self.help, self.help_l, language)


def help_in(text: str | None, texts: dict[str, str], language: str | None) -> str | None:
    """A help line in *language* (its translation), else the default text; blank = none."""
    out = (texts.get(language) if language and texts else None) or text
    return (out or "").strip() or None


#: the colours a coded value may be shown in (the frontend's ``Tag`` tones)
Tone = Literal["neutral", "blue", "green", "red", "orange", "purple", "yellow"]


class EnumValue(BaseModel):
    """One member of an ``[enums.*]`` set — a code (``value``) and its display label
    (with optional per-language overrides). v1's ``ly_enum_val`` + ``ly_enum_val_l``."""

    model_config = ConfigDict(extra="forbid")

    value: str = Field(description="The code stored in the cell (e.g. ``JDE``).")
    label: str | None = Field(default=None, description="What to show in place of the code (e.g. ``JD Edwards``).")
    tone: Tone | None = Field(default=None, description="Show this value as a coloured tag in the grid and the form (a status: green when done, red when refused). Blank: plain text.")
    l: dict[str, str] = Field(
        default_factory=dict,
        title="Translations",
        description="Per-language label overrides.",
        json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"},
    )

    def label_for(self, language: str | None) -> str:
        if language and self.l:
            return self.l.get(language) or self.label or self.value
        return self.label or self.value


class EnumDef(BaseModel):
    """A fixed set of code → label pairs (v1's ``ly_enum`` + ``ly_enum_val``)."""

    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, description="Short name for this enum set.")
    values: list[EnumValue] = Field(
        default_factory=list,
        description="The code → label pairs.",
        json_schema_extra={"x_group": "Values"},
    )
    # Upgrade-safety flag — see Screen.override.
    override: bool = Field(
        default=False,
        description="Mark as customer override; upgrade-package imports skip this on overwrite.",
        json_schema_extra={"x_group": "Advanced"},
    )


class LookupSource(BaseModel):
    """An extra query whose rows are UNION-ALL'd into a lookup (app-level, not SQL). The whole point
    is that it can live on a DIFFERENT connector / database than the primary query — an Oracle JDE
    table and a Postgres table combine in the app layer, which SQL ``UNION`` can't do. Each source
    must SELECT the same output columns as the primary (``value`` / ``label`` / ``display_fields`` /
    ``return_params``); alias missing ones to '' / a constant, as a SQL union would."""

    # x_summary → the editor's list row reads "connector · query" (not just the first field).
    model_config = ConfigDict(extra="forbid", json_schema_extra={"x_summary": ["connector", "query"]})

    connector: str | None = Field(
        default=None,
        description="Connector hosting this source's query. Blank → the lookup's connector.",
        json_schema_extra={"x_group": "Target", "x_enum_ref": "CONNECTOR_NAMES"},
    )
    query: str = Field(
        description="A query producing the SAME columns as the primary; its rows are appended to the list.",
        json_schema_extra={"x_group": "Target", "x_enum_ref": "LOOKUP_QUERIES"},
    )


class LookupDef(BaseModel):
    """A reference to a *query* whose rows resolve a cell's value to a human label
    (v1's ``ly_lookup`` — ``lkp_query_id``/``lkp_dd_id``/``lkp_dd_label``). The frontend
    fetches the query once and uses the named columns as a ``{value: label}`` map.

    Set ``union`` to merge rows from additional queries (UNION ALL, app-level) — including ones on
    other connectors/databases."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _migrate_params_to_key_columns(cls, data: Any) -> Any:
        """Legacy ``params`` on a lookup was always the key-columns list (mis-named — it never bound
        the query; the query declares its own ``:params`` and values come from the dictionary entry's
        ``lookup_params``). Accept it as an alias for ``key_columns`` so old dictionary.toml keeps
        loading; ``extra='forbid'`` is satisfied because we pop it here. New saves write
        ``key_columns``."""
        if isinstance(data, dict) and "params" in data and "key_columns" not in data:
            data = dict(data)
            data["key_columns"] = data.pop("params")
        return data

    description: str | None = Field(default=None, description="Short description of this lookup.")
    connector: str | None = Field(
        default=None,
        description="Connector hosting the lookup query. Blank uses the connector that references this lookup.",
        json_schema_extra={"x_group": "Target", "x_enum_ref": "CONNECTOR_NAMES"},
    )
    query: str = Field(
        description="The query that produces the code → label rows.",
        json_schema_extra={"x_group": "Target", "x_enum_ref": "LOOKUP_QUERIES"},
    )
    union: list[LookupSource] = Field(
        default_factory=list,
        title="Union sources",
        description=(
            "Extra queries whose rows are UNION-ALL'd into this lookup (app-level, then sorted by "
            "``value``). Use to combine rows from DIFFERENT connectors/databases — e.g. an Oracle "
            "JDE table and a Postgres table — which SQL UNION can't. Each must SELECT the same "
            "output columns as the primary query (duplicates by value are KEPT, matching UNION ALL)."
        ),
        json_schema_extra={"x_group": "Target"},
    )
    value: str = Field(
        description="Result column matching the cell's value (the code).",
        json_schema_extra={"x_group": "Target", "x_enum_ref": "LOOKUP_DD_FIELDS"},
    )
    label: str = Field(
        description="Result column to display instead of the code.",
        json_schema_extra={"x_group": "Target", "x_enum_ref": "LOOKUP_DD_FIELDS"},
    )
    tone: str | None = Field(default=None, json_schema_extra={"x_group": "Target"}, description="The column of the list that says each value's colour (``neutral``, ``blue``, ``green``, ``red``, ``orange``, ``purple``, ``yellow``): the value is then shown as a coloured tag in the grid and the form — a status list whose query says which statuses are errors. Blank: plain text.")
    group: str | None = Field(
        default=None,
        description="Optional grouping key (not currently used).",
        json_schema_extra={"x_group": "Advanced"},
    )
    key_columns: list[str] = Field(
        default_factory=list,
        title="Key columns",
        description=(
            "Columns that disambiguate a non-unique ``value`` — when the same code maps to different "
            "labels depending on another column, list those columns so the right label resolves per "
            "row (also the cascading-filter fallback). NOT query parameters: the lookup query "
            "declares its own ``:params`` and the bind VALUES come from the dictionary entry's "
            "``lookup_params`` / a column's ``lookup_param_binds``. (Legacy config used ``params`` "
            "for this — still accepted as an alias.)"
        ),
        json_schema_extra={"x_group": "Target", "x_enum_ref": "LOOKUP_DD_FIELDS"},
    )
    return_params: list[str] = Field(
        default_factory=list,
        title="Return params",
        description=(
            "Columns this lookup can flow back when a row is picked — the menu a screen column's "
            "``return_binds`` chooses from to fill a sibling column (the picked row's column with "
            "this name). The lookup query must SELECT each one."
        ),
        json_schema_extra={"x_group": "Target", "x_enum_ref": "LOOKUP_DD_FIELDS"},
    )
    display_fields: list[str] = Field(
        default_factory=list,
        title="Display fields",
        description=(
            "Extra result columns shown beside the code + label in the dropdown — e.g. a product "
            "code or description, so the operator can tell similar rows apart. Display only; the "
            "lookup query must SELECT each one."
        ),
        json_schema_extra={"x_group": "Target", "x_enum_ref": "LOOKUP_DD_FIELDS"},
    )
    hide_value: bool = Field(
        default=False,
        title="Hide the value",
        description=(
            "The value is a technical identifier nobody reads (a generated id): the dropdown lists the "
            "label and the display fields only, in the label's order. The value is still what is saved, "
            "and typing it in the search still finds its line."
        ),
        json_schema_extra={"x_group": "Target"},
    )
    filter_fields: list[str] = Field(
        default_factory=list,
        title="Filter fields",
        description=(
            "Which display_fields get an in-dropdown facet filter: the dropdown shows a row of "
            "toggle chips for each chosen column's distinct values (e.g. FUNO → TBLE / APPL / UBE), "
            "so the operator narrows the list before searching. Must be a subset of display_fields."
        ),
        json_schema_extra={"x_group": "Target", "x_enum_ref": "LOOKUP_DD_FIELDS"},
    )
    # Upgrade-safety flag — see Screen.override.
    override: bool = Field(
        default=False,
        description="Mark as customer override; upgrade-package imports skip this on overwrite.",
        json_schema_extra={"x_group": "Advanced"},
    )


class SequenceDef(BaseModel):
    """A named "next number" source — the query that generates the next ID for a column.
    The SQL connector fires the sequence inside the INSERT transaction when:
      * a dictionary entry with ``rules = "SEQUENCE"`` / ``"NN"`` references this id, OR
      * this sequence's ``dd_id`` matches a bound column on the INSERT (independent of the
        column's own rule — so a column that's both a LOOKUP target *and* gets an auto-ID
        still picks up the next number).

    The query typically reads ``SELECT COALESCE(MAX(<col>), 0) + 1 FROM <table>`` narrowed
    by any row context (the WHERE binds against the in-flight INSERT row)."""

    model_config = ConfigDict(extra="forbid")

    description: str | None = Field(default=None, description="Short description of this sequence.")
    connector: str | None = Field(
        default=None,
        description="Connector hosting the sequence query. Blank uses the connector that fires it.",
        json_schema_extra={"x_group": "Target", "x_enum_ref": "CONNECTOR_NAMES"},
    )
    query: str = Field(
        description="The query that returns the next number (typically ``SELECT COALESCE(MAX(col),0)+1 FROM table``).",
        json_schema_extra={"x_group": "Target", "x_enum_ref": "LOOKUP_QUERIES"},
    )
    dd_id: str | None = Field(
        default=None,
        description=(
            "Auto-fire this sequence for any column whose dictionary entry has this key — even "
            "if the entry's rule isn't SEQUENCE. Blank limits firing to entries with "
            "``rules = SEQUENCE`` pointing at this id."
        ),
        json_schema_extra={"x_group": "Target", "x_enum_ref": "DD_ENTRIES"},
    )
    params: list[str] = Field(
        default_factory=list,
        title="Params",
        description=(
            "Parameter names the sequence query expects. Values come from the in-flight INSERT "
            "row automatically — listing them here is documentation."
        ),
        json_schema_extra={"x_group": "Target"},
    )
    # Upgrade-safety flag — see Screen.override.
    override: bool = Field(
        default=False,
        description="Mark as customer override; upgrade-package imports skip this on overwrite.",
        json_schema_extra={"x_group": "Advanced"},
    )


class DictionarySection(BaseModel):
    """A per-connector group of entries / enums / lookups / sequences (``[connectors.<name>.…]``)."""

    model_config = ConfigDict(extra="forbid")

    entries: dict[str, DictionaryEntry] = Field(default_factory=dict)
    enums: dict[str, EnumDef] = Field(default_factory=dict)
    lookups: dict[str, LookupDef] = Field(default_factory=dict)
    sequences: dict[str, SequenceDef] = Field(default_factory=dict)


class DictionaryFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_language: str = "en"
    entries: dict[str, DictionaryEntry] = Field(default_factory=dict)              # shared / common
    enums: dict[str, EnumDef] = Field(default_factory=dict)
    lookups: dict[str, LookupDef] = Field(default_factory=dict)
    sequences: dict[str, SequenceDef] = Field(default_factory=dict)
    connectors: dict[str, DictionarySection] = Field(default_factory=dict)          # per-connector
    # Operator overrides for the bundled `liberty/framework_enums.py` registry that powers the
    # builder UI's dropdowns (DICTIONARY_TYPE / DATASOURCE_TYPE / HTTP_METHOD / …). An entry here
    # *replaces* the bundled set for that id — let the operator add a new "Datasource Type" value
    # without a code change. The merge happens at /admin/config/schema time.
    framework_enums: dict[str, EnumDef] = Field(default_factory=dict)

    # The installation's pools, for the POOL rule (a field that names one): every pool, and per
    # SQL connector the pools it may run on. Not part of the file — the registry that loads the
    # dictionary says them (:meth:`know_pools`), so a reload brings the list up to date.
    _pools: list[str] = PrivateAttr(default_factory=list)
    _connector_pools: dict[str, list[str]] = PrivateAttr(default_factory=dict)

    def know_pools(self, pools: list[str], by_connector: dict[str, list[str]] | None = None) -> None:
        """What the POOL rule offers: *pools* (every pool defined), and *by_connector* — the
        pools each SQL connector may run on (its own first, then its ``pools``)."""
        self._pools = list(pools)
        self._connector_pools = {k: list(v) for k, v in (by_connector or {}).items()}

    def find_entry(self, key: str, *, connector: str | None = None) -> DictionaryEntry | None:
        """The :class:`DictionaryEntry` for *key* — *connector*'s section first, then the shared pool."""
        if connector and connector in self.connectors:
            e = self.connectors[connector].entries.get(key)
            if e is not None:
                return e
        return self.entries.get(key)

    def _find_enum(self, eid: str, *, connector: str | None = None) -> EnumDef | None:
        if connector and connector in self.connectors:
            e = self.connectors[connector].enums.get(eid)
            if e is not None:
                return e
        return self.enums.get(eid)

    def _find_lookup(self, lid: str, *, connector: str | None = None) -> LookupDef | None:
        if connector and connector in self.connectors:
            lk = self.connectors[connector].lookups.get(lid)
            if lk is not None:
                return lk
        return self.lookups.get(lid)

    def find_sequence(self, sid: str, *, connector: str | None = None) -> SequenceDef | None:
        """The :class:`SequenceDef` for *sid* — *connector*'s section first, then the shared pool.
        Used by the SQL connector to resolve a ``rules = "SEQUENCE"`` entry's ``rules_values``
        (the sequence id) to the actual next-number query at INSERT time."""
        if connector and connector in self.connectors:
            s = self.connectors[connector].sequences.get(sid)
            if s is not None:
                return s
        return self.sequences.get(sid)

    def find_sequence_by_dd_id(self, dd_id: str, *, connector: str | None = None) -> SequenceDef | None:
        """Find any sequence whose ``dd_id`` matches *dd_id* — used at INSERT time to auto-fire
        a sequence for a column regardless of its dictionary entry's own rule. Returns the first
        match (v1's ``ly_sequence`` has at most one row per ``seq_dd_id`` per app). Searches the
        per-connector scope first, then shared."""
        key = dd_id.upper() if dd_id else ""
        if not key:
            return None
        if connector and connector in self.connectors:
            for s in self.connectors[connector].sequences.values():
                if (s.dd_id or "").upper() == key:
                    return s
        for s in self.sequences.values():
            if (s.dd_id or "").upper() == key:
                return s
        return None

    def resolve(self, key: str, language: str | None, *, connector: str | None = None) -> tuple[str | None, str | None]:
        """``(label, format)`` for *key* in *language* — *connector*'s section first, then shared;
        ``(None, None)`` if neither has it."""
        e = self.find_entry(key, connector=connector)
        return (e.label_for(language), e.format) if e is not None else (None, None)

    def lookup_wire(self, lk: LookupDef, connector: str | None) -> dict[str, Any]:
        """A lookup as the browser reads it — the reference (connector, query, value, label) and how its list is
        shown. Shared by a column's LOOKUP rule and by a parameter that names a lookup (:meth:`param_lookup`)."""
        wire: dict[str, Any] = {
            "kind": "lookup",
            "connector": lk.connector or connector,
            "query": lk.query,
            "value": lk.value,
            "label": lk.label,
        }
        if lk.tone:
            wire["tone"] = lk.tone          # the column of the list that says each value's colour
        # The lookup's human description — used as the dropdown's empty-option label (see enum above).
        if getattr(lk, "description", None):
            wire["title"] = lk.description
        # ``return_params`` — the columns this lookup can flow back. No longer auto-mapped by
        # dd (v1's buggy behaviour); surfaced so a screen column's ``return_binds`` editor can
        # offer them as the choices for an explicit return → target-column mapping.
        if lk.return_params:
            wire["return_params"] = list(lk.return_params)
        # ``display_fields`` — extra result columns shown beside code + label in the dropdown.
        if lk.display_fields:
            wire["display_fields"] = list(lk.display_fields)
        # ``hide_value`` — the value is an identifier nobody reads: the dropdown shows the label only.
        if lk.hide_value:
            wire["hide_value"] = True
        # ``filter_fields`` — which of those get an in-dropdown facet-chip filter.
        if lk.filter_fields:
            wire["filter_fields"] = list(lk.filter_fields)
        # ``key_columns`` disambiguate a non-unique ``value``: e.g. SECURITY_USERS has the same
        # USR_ID across apps, so USR_ID is only unique per USR_APPS_ID. The grid uses these to
        # resolve the right label per row (match the row's same-named column), so the operator
        # doesn't have to add a ``filter_from`` to every lookup column.
        if lk.key_columns:
            wire["key_columns"] = list(lk.key_columns)
        # ``union`` — extra query sources merged (UNION ALL) into this lookup, possibly on other
        # connectors. Emit the full source list (primary first); the frontend fetches each on its
        # own connector and concatenates. Only when there's a union — single-source lookups keep
        # the plain ``connector`` / ``query`` path unchanged.
        if lk.union:
            primary_conn = lk.connector or connector
            sources = [{"connector": primary_conn, "query": lk.query}]
            for s in lk.union:
                sources.append({"connector": s.connector or lk.connector or connector, "query": s.query})
            wire["sources"] = sources
        return wire

    def param_lookup(self, param: Any, connector: str | None) -> dict[str, Any] | None:
        """The lookup a declared parameter names (``ParamDef.lookup``), as the browser reads it, with ``binds`` — what
        narrows it (a parameter of the lookup's query → another parameter's name, or a fixed value). ``None`` when the
        parameter names none, or one that is not in the dictionary."""
        name = str(getattr(param, "lookup", None) or "").strip()
        if not name:
            return None
        scope = str(getattr(param, "lookup_connector", None) or "").strip() or connector
        lk = self._find_lookup(name, connector=scope)
        if lk is None:
            return None
        wire = self.lookup_wire(lk, scope)
        binds = dict(getattr(param, "lookup_binds", None) or {})
        if binds:
            wire["binds"] = binds
        return wire

    def resolve_rule(
        self, entry: DictionaryEntry, *, connector: str | None = None, language: str | None = None
    ) -> dict[str, Any] | None:
        """The *entry*'s display rule resolved into a wire-ready dict, or ``None`` if the rule
        isn't display-relevant (or the referenced enum/lookup is missing). Three shapes:

        * ``{"kind": "boolean", "true_value": "Y", "false_value": "N"}`` — values equal to
          ``true_value`` display as "yes"; else "no" (nulls stay null). ``true_value`` defaults
          to ``"Y"`` when unset; ``false_value`` is explicit (``DictionaryEntry.false_value``)
          when set, else inferred via :func:`infer_false_value`, else omitted entirely (the
          frontend then sends SQL NULL on uncheck, the v1 default).
        * ``{"kind": "enum", "values": [{"value": "JDE", "label": "JD Edwards"}, …]}`` — the enum's
          members, with each label resolved in *language*; the frontend renders the matching label.
          The POOL rule answers in this shape too: its members are the installation's pools.
        * ``{"kind": "lookup", "connector": "nomasx1", "query": "security_roles_get",
          "value": "ROL_ID", "label": "ROL_NAME"}`` — a *reference* (the frontend fetches the query
          once and uses the named columns as a ``{value: label}`` map).
        """
        rule = (entry.rules or "").strip().upper()
        if rule == "BOOLEAN":
            true_value = entry.rules_values or "Y"
            wire: dict[str, Any] = {"kind": "boolean", "true_value": true_value}
            # Always surface the false value — explicit when the operator set it; inferred from
            # the true value otherwise (Y→N, 1→0, true→false, "01"→null). The frontend reads
            # this to know what to send on uncheck; the SQL connector substitutes any NULL
            # bind on a BOOLEAN-ruled column with it as a safety net (the dialog might send
            # null if it doesn't know the rule yet, e.g. a freshly-loaded screen).
            fv = entry.false_value
            if fv is None:
                fv = infer_false_value(true_value)
            if fv is not None:
                wire["false_value"] = fv
            return wire
        if rule == "ENUM":
            ed = self._find_enum(entry.rules_values or "", connector=connector)
            if ed is None:
                return None
            enum_wire: dict[str, Any] = {
                "kind": "enum",
                "values": [{"value": v.value, "label": v.label_for(language), **({"tone": v.tone} if v.tone else {})} for v in ed.values],
            }
            # The enum set's own name — the frontend shows it as the empty-option label in a
            # dropdown ("Security Type" instead of a bare "none") so an unset field still reads.
            if getattr(ed, "label", None):
                enum_wire["title"] = ed.label
            return enum_wire
        if rule == "POOL":
            # A field that names a database pool of this installation: an enum whose members are
            # the pools — those a connector may run on when the rule names one, every pool otherwise.
            # Same wire shape as ENUM, so every screen, form and filter already draws it.
            named = (entry.rules_values or "").strip()
            pools = self._connector_pools.get(named, []) if named else self._pools
            return {"kind": "enum", "values": [{"value": p, "label": p} for p in pools]}
        if rule == "LOOKUP":
            lk = self._find_lookup(entry.rules_values or "", connector=connector)
            if lk is None:
                return None
            wire = self.lookup_wire(lk, connector)
            # Pass through the entry's static parameter bindings (v1's ly_dictionary_filters).
            # Without these the lookup query may return nothing (UDC queries need SY/RT to know
            # which UDC table to read).
            if entry.lookup_params:
                wire["params"] = dict(entry.lookup_params)
            return wire
        # Form-layer auto-fill rules — v1's `dd_rules` shapes the dialog runtime can act on at
        # *open time* (add mode only). Each maps to a built-in source the frontend resolves
        # against its installed providers (auth username, JS clock). The matching source ids
        # mirror the action-runner ``#NAME#`` built-ins so a future widget-side reuse stays
        # consistent. PASSWORD is intentionally NOT here — the masking is driven by the
        # ``format = "password"`` flag, not the rule; treating it as auto_fill would seed the
        # column with the user's password, which is the bug we already fixed elsewhere.
        # SEQUENCE / NN are server-side (SQLConnector._resolve_sequences fires the sequence
        # query inside the INSERT transaction); auto-filling the form would mean firing the
        # sequence on every Open and reverting on Cancel — not worth the complexity.
        if rule == "SYSDATE":   # CURRENT_DATE (its retired alias) is normalised to SYSDATE by the migrator
            return {"kind": "auto_fill", "source": "current_date"}
        if rule == "LOGIN":
            return {"kind": "auto_fill", "source": "login_user"}
        return None


def infer_false_value(true_value: str | None) -> str | None:
    """Best-effort inference of a BOOLEAN rule's false value from its true value. Mirrors v1's
    common pairs — operator overrides via ``DictionaryEntry.false_value``. Returns ``None`` when
    no obvious counterpart exists (the field then writes SQL NULL on uncheck, the v1 default).

    Inferred pairs:

    * ``"Y"`` / ``"y"`` → ``"N"`` / ``"n"`` (case preserved)
    * ``"1"`` → ``"0"`` (numeric flag)
    * ``"true"`` / ``"True"`` / ``"TRUE"`` → ``"false"`` / ``"False"`` / ``"FALSE"`` (case preserved)
    * everything else (``"01"``, ``"A"``, ``"YES"``, …) → ``None`` (no auto-counterpart; the
      operator sets ``false_value`` explicitly if the DB needs one)
    """
    if not true_value:
        return None
    if true_value == "Y":
        return "N"
    if true_value == "y":
        return "n"
    if true_value == "1":
        return "0"
    if true_value == "true":
        return "false"
    if true_value == "True":
        return "False"
    if true_value == "TRUE":
        return "FALSE"
    return None


def parse_dictionary(data: dict[str, Any]) -> DictionaryFile:
    """Validate a raw TOML dict into a :class:`DictionaryFile`."""
    return DictionaryFile.model_validate(data)


def load_dictionary(path: Path | str) -> DictionaryFile:
    """Load and validate ``dictionary.toml``. A missing file yields an empty dictionary."""
    path = Path(path)
    if not path.exists():
        return DictionaryFile()
    with path.open("rb") as fh:
        return parse_dictionary(tomllib.load(fh))


def write_dictionary(path: Path | str, data: dict[str, Any]) -> str:
    """Validate *data* as a :class:`DictionaryFile` and rewrite *path* from scratch through
    ``tomli-w`` (the big-file rule: never ``tomlkit`` here — see ``put_dictionary_parsed``).
    Re-parsed before the write as a belt-and-braces guard. Returns the text written."""
    import tomli_w
    validated = DictionaryFile.model_validate(data)
    text = tomli_w.dumps(validated.model_dump(exclude_defaults=True))
    parse_dictionary(tomllib.loads(text))
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return text
