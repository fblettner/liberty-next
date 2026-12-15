"""``config/screens.toml`` — screen definitions per app.

A *screen* is the user-facing unit: a table list of rows + an inline dialog form for adding /
editing a row + the CRUD queries that read & write them. One ``[screens.<app>.<screen_id>]``
per screen, where ``<app>`` is the connector name (matching ``menus.toml``'s convention) and
``<screen_id>`` is a stable per-app key (e.g. ``security_users``, ``F0005``).

This collapses v1's chain (``ly_tables`` → ``ly_dialogs`` → ``ly_dlg_frm`` → ``ly_dlg_tab`` →
``ly_dlg_col`` → ``ly_dlg_filters``) into one Pydantic shape — the screen owns its dialog
directly, the dialog owns its tabs, each tab owns its fields, and each field can declare
parameter bindings (``ParamBind``) for its lookup query. Same shape for actions and the row
context menu (slices 4 and 6) — the framework has one parameter-binding mechanism.

A screen's dialog is optional: a screen with no dialog still works as a read-only / grid-edit
table (the existing TableView batch-edit flow). Dialogs land in slice 2; this module just
captures the data model and lets the migration emit it.

Example::

    [screens.nomasx1.security_users]
    label = "Users"
    description = "Security - Users"
    connector = "nomasx1"
    read_query = "security_users_get"
    update_query = "security_users_put"
    insert_query = "security_users_post"
    delete_query = "security_users_delete"
    audit = true     # v1's tbl_audit — wires AUD_<table> writes (slice 5)

    [screens.nomasx1.security_users.dialog]
    title = "User"

    [[screens.nomasx1.security_users.dialog.tabs]]
    id = "general"
    label = "General"

    [[screens.nomasx1.security_users.dialog.tabs.fields]]
    name = "USR_ID"
    dd = "USR_ID"

    [[screens.nomasx1.security_users.dialog.tabs.fields]]
    name = "USR_ROLE_ID"
    dd = "ROL_ID"

    [[screens.nomasx1.security_users.dialog.tabs.fields.lookup_param_binds]]
    param = "ROL_APPS_ID"
    source = "USR_APPS_ID"   # bind from another field on the same form at submit time
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from collections.abc import Mapping
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# ``ParamBind`` lives in connectors.config (no upstream deps) so v2 has one single mechanism for
# every parameter binding — lookups, actions, row menus, nested-tab read filters, cascading
# filters on ``ColumnHint.lookup_param_binds``. Re-exported here for back-compat: external code
# that does ``from liberty.screens import ParamBind`` keeps working.
from liberty.connectors.config import ColumnHint, ParamBinds
from liberty.connectors.config import ParamBind as ParamBind  # re-exported (see above)


class FieldCondition(BaseModel):
    """A condition based on another field's current value on the same dialog. Used by
    ``visible_when`` / ``required_when`` / ``disabled_when`` to make the dialog react as the
    operator types. Add multiple rules to AND them — all must hold for the parent to fire."""

    model_config = ConfigDict(extra="forbid")

    field: str = Field(description="The other dialog field whose live value gates this rule.")
    value: str | list[str] = Field(description="The expected value, or list of values (any one matches).")


class ScreenField(BaseModel):
    """One field on a dialog tab — a pure REFERENCE to a column from the screen's ``columns``
    list (by ``name``) plus where it sits on the tab grid (``colspan``). Nothing else.

    Every behaviour — label, format, rule, default, lookup binds, required, disabled, and the
    conditional ``visible_when`` / ``required_when`` / ``disabled_when`` — lives on the matching
    ``Screen.columns`` entry, the SINGLE source of truth edited once and shared by both the grid
    and the dialog. (Pre-unification a field could override the column per-dialog; that whole
    layer was removed — the column is now authoritative and the dialog just lays the columns out.)"""

    # ``extra = "ignore"`` so old screens.toml files keep loading: any leftover per-field override
    # keys (label, rules, visible_when, …) from before unification are silently dropped on load.
    model_config = ConfigDict(extra="ignore")

    name: str = Field(
        description="The screen column to render here (matches Screen.columns[].name).",
        # ScreenField.name references a Screen.columns[].name entry. Normalise to
        # UPPERCASE on save so the dialog field list stays consistent with the
        # column list (the column-name match is case-insensitive at runtime, but
        # mixed casing in the saved TOML is operator-confusing).
        json_schema_extra={"x_case": "upper"},
    )
    colspan: int | None = Field(default=None, description="How many tab-grid columns this field spans (layout only).")


class _ScreenTabBase(BaseModel):
    """Fields every tab kind shares — title + per-mode hide flags + translations + the per-tab
    action buttons. The discriminator ``type`` selects the variant: ``form`` (the default — a grid
    of fields), ``nested_form`` (reuse another screen's form inline, reference-only), or
    ``nested_table`` (a related-rows TableView embedded inline). v1's ``tab_disable_add`` /
    ``tab_disable_edit`` are captured as ``hide_on_add`` / ``hide_on_edit``."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(description="Stable id within the dialog (used as the tab's key in builders).")
    label: str | None = Field(default=None, description="Default-language tab title.")
    l: dict[str, str] = Field(default_factory=dict, title="Translations", description="The tab's title per language.", json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"})
    hide_on_add: bool = Field(default=False, description="Hide this tab when adding a new row.")
    hide_on_edit: bool = Field(default=False, description="Hide this tab when editing an existing row.")
    summary: str | None = Field(
        default=None,
        description="With the form drawn as stages: the line the tab's card says — a text with {FIELD} placeholders (\"{TRIGGER_STATUS}\").",
    )
    icon: str | None = Field(
        default=None,
        description="With the form drawn as stages: the tab card's icon.",
        json_schema_extra={"x_enum_ref": "ICON_NAMES"},
    )
    actions: list["Action"] = Field(
        default_factory=list,
        description=(
            "Action buttons that show on this tab — run a query, call an API endpoint, navigate "
            "to another screen, show a notification, refresh the screen, etc."
        ),
    )


class FormTab(_ScreenTabBase):
    """A grid of editable fields — the original tab kind. ``cols`` is the CSS grid column count
    (v1's tab_cols). Backward-compatible: a tab in screens.toml without an explicit ``type``
    field is treated as ``"form"`` (see :func:`parse_screens`)."""

    type: Literal["form"] = "form"
    cols: int | None = Field(default=None, description="How many columns the tab's grid spans.")
    fields: list[ScreenField] = Field(default_factory=list, description="Fields shown on this tab, in display order.")


class NestedFormTab(_ScreenTabBase):
    """A child-record FORM embedded inline in this tab, REFERENCE-ONLY — the form-shaped sibling
    of :class:`NestedTableTab`. It REUSES an existing screen's form (``form_screen``): that screen
    owns the read/update/insert queries AND the fields, so this tab carries no fields or queries of
    its own — only ``param_binds`` wiring the parent's values (typically its PK) into the reused
    form. At runtime the reused form renders inline and is saved together with the parent (its own
    update/insert queries fire on the parent's Save).

    (The old INLINE mode — authoring fields + read/update/insert queries directly on this tab —
    was removed: it created a SECOND place to configure columns, the exact dual-config this refactor
    kills. Need a one-off related form? Make it a real screen and reference it here, or model a 1:1
    related table as a column group with its own form.)"""

    type: Literal["nested_form"] = "nested_form"
    form_screen: str = Field(
        description=(
            "ID of the existing screen whose form this tab reuses (its read/update/insert "
            "queries + fields). Required — a nested_form is always a reference."
        ),
    )
    connector: str | None = Field(
        default=None,
        description="Connector that hosts the referenced screen; blank → the parent screen's effective connector.",
    )
    param_binds: ParamBinds = Field(
        default_factory=list,
        description=(
            "Bind parent values into the reused form's read/update/insert queries — typically the "
            "parent's PK column → the form's matching ``:param``. Resolved against the parent "
            "dialog's live form state (same shape as :class:`NestedTableTab.param_binds`)."
        ),
    )


class NestedTableTab(_ScreenTabBase):
    """A related-rows TableView embedded inline in this tab — v2's port of v1's "FormsTable
    inside a FormsDialog". References another v2 screen by id (``screen``) — the nested
    TableView re-uses that screen's read query + column hints + dialog + actions, so e.g.
    a parent SETTINGS_APPLICATIONS' "Activity Log" tab points at ``settings_activity_log``
    (already a standalone screen) and gets the full TableView pipeline for free.

    The parent's PK (or any other column) is bound into the nested screen's read query via
    ``param_binds`` — the activity-log rows narrow to the current application's APPS_ID."""

    type: Literal["nested_table"] = "nested_table"
    screen: str = Field(description="ID of the screen whose rows this tab shows as a grid.")
    connector: str | None = Field(
        default=None,
        description="Connector that hosts the referenced screen; blank → the parent screen's effective connector.",
    )
    param_binds: ParamBinds = Field(
        default_factory=list,
        description=(
            "Bind parent values into the nested screen's read query (e.g. parent's APPS_ID → "
            "nested ``ACL_APPS_ID``). Resolved at render time against the parent dialog's form state."
        ),
    )


# Discriminator union of tab kinds. Pydantic picks the right subclass on the ``type`` field;
# a tab dict missing ``type`` is patched to ``"form"`` by :func:`parse_screens` so existing
# screens.toml files keep validating. ``nested_form`` is reference-only (``form_screen`` + binds),
# the form-shaped sibling of ``nested_table``. Ungrouped: deliberately re-emit through the public
# alias ``ScreenTab`` so external code (the migration, tests, the OpenAPI exporter) imports one name.
ScreenTab = Annotated[Union[FormTab, NestedFormTab, NestedTableTab], Field(discriminator="type")]


class PromptField(BaseModel):
    """One input field on the *prompt dialog* shown before an action with ``prompt_fields`` fires —
    v2's port of v1's ``ly_act_params``. The action declares the inputs it needs from the user (a
    JDE "Create Role" workflow needs AUUSER / JOBN / MUSE / PID / UPMJ); the runtime opens a small
    sub-dialog, collects the values, and threads them into the chain's resolution context — every
    later ``ParamBind`` whose ``source`` matches a prompt field's ``name`` reads from the prompt
    instead of the parent form / row.

    Shape mirrors :class:`ScreenField` (so the migrator and the builder can reuse the same widgets),
    but with two practical differences:

    * **No backing column** — ``name`` is the prompt's *own* key (becomes the ParamBind source
      target); the widget comes from ``dd``/``format`` rather than a read-result column. The
      backend's screens-API resolves ``dd`` against the shared dictionary and attaches the
      resulting display rule (BOOLEAN / ENUM / LOOKUP) so the frontend renders the right combo.
    * **No grid context** — the prompt dialog is its own modal; ``colspan`` still controls the
      grid spread inside the prompt.

    Conditional rules (``visible_when`` / ``required_when`` / ``disabled_when``) evaluate against
    *the prompt's own form state*, not the parent dialog's — so a JDE param shown only when
    another JDE param is "AC" stays consistent inside the sub-dialog."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        description=(
            "The prompt field's internal key. Acts as the ParamBind ``source`` target so a sibling "
            "task in the same chain can read it (e.g. ``{param: 'muse', source: 'MUSE'}``)."
        ),
    )
    dd: str | None = Field(
        default=None,
        description="Dictionary entry override (blank → looked up under ``name``).",
    )
    label: str | None = Field(default=None, description="Display label on the prompt dialog (overrides the dictionary).")
    empty_label: str | None = Field(
        default=None,
        description="What the dropdown's empty choice says when the field is not required — what a blank means "
        "here (\"Every company\"); otherwise the list's own description, else \"none\".",
    )
    empty_label_l: dict[str, str] = Field(default_factory=dict, title="Translations", description="The empty choice per language.", json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"})
    format: str | None = Field(
        default=None,
        description=(
            "Display format override — only used when ``dd`` is unset or the entry has no "
            "``format``. Same values the dictionary uses (``text`` / ``number`` / ``date`` / "
            "``password`` / …)."
        ),
    )
    hidden: bool = Field(default=False, description="Hide this prompt field by default (paired with a ``visible_when`` rule).")
    disabled: bool = Field(default=False, description="Render the prompt field read-only (only meaningful with a ``default``).")
    required: bool = Field(default=False, description="Prompt cannot be confirmed without a value.")
    colspan: int | None = Field(default=None, description="How many columns of the prompt grid this field spans.")
    default: str | None = Field(default=None, description="Pre-fill the prompt with this value; a date field may say a day relative to today: ``today``, ``today-7``, ``today+30``.")
    lookup_param_binds: ParamBinds = Field(
        default_factory=list,
        description=(
            "Parameters bound to this field's LOOKUP query (when the field's dd resolves to "
            "LOOKUP). ``source`` reads another prompt field on the same dialog; ``value`` is "
            "a literal."
        ),
    )
    visible_when: list[FieldCondition] = Field(
        default_factory=list,
        description="Conditional visibility, evaluated against the prompt dialog's own live state.",
    )
    required_when: list[FieldCondition] = Field(
        default_factory=list,
        description="Conditional required, evaluated against the prompt dialog's own live state.",
    )
    disabled_when: list[FieldCondition] = Field(
        default_factory=list,
        description="Conditional read-only, evaluated against the prompt dialog's own live state.",
    )


class _ActionBase(BaseModel):
    """Fields shared by every action variant. The ``type`` discriminator selects the variant."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(description="Stable id within the screen.")
    label: str | None = Field(default=None, description="Display label (button caption / log line).")
    l: dict[str, str] = Field(default_factory=dict, title="Translations", description="The label per language (a row-menu entry, a button).", json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"})
    icon: str | None = Field(
        default=None,
        description="An icon: a row action that has one is drawn as an icon button on each row of the rows view (its label as the tooltip).",
        json_schema_extra={"x_enum_ref": "ICON_NAMES"},
    )
    stop_on_error: bool = Field(
        default=True,
        description="When this action raises, abort the rest of the action list. Set false to make this action best-effort.",
    )
    visible_when: list[FieldCondition] = Field(
        default_factory=list,
        description=(
            "Offer this row-menu entry only on the rows where every condition holds — a column of the row equal to a "
            "value, or to one of several (``{field = \"CAN_RESEND\", value = \"Y\"}``, ``{field = \"STATUS\", value = "
            "[\"9904\", \"9907\"]}``). Empty: offered on every row. A rule the data source knows better than a list of "
            "values is best answered by the source as a column of its own."
        ),
    )
    right: str | None = Field(
        default=None,
        description=(
            "Offer this action only to a user the application grants this right (the screen's ``rights_from`` "
            "answers the user's rights, e.g. ``invoice.resend``) — on a screen's toolbar, row menu, several rows or a "
            "form tab; not asked on a screen that names no ``rights_from``. Blank: no such right asked."
        ),
        json_schema_extra={"x_placeholder": "e.g. invoice.resend"},
    )


class _PromptableMixin(BaseModel):
    """Shared by the three ParamBind-bearing action variants (``run_query``, ``call_api``,
    ``navigate``) — declares the *prompt-before-fire* dialog. When ``prompt_fields`` is non-empty
    the runtime opens a small sub-dialog *before* this action fires, collects the operator's input,
    and merges the values into the chain's resolution context (so this action's own ``param_binds``
    *and* every later action in the same chain can refer to a prompt field via
    ``source: "<NAME>"``). Cancelling the prompt aborts the chain — the runtime treats it as a soft
    cancel, no error surfaced; same convention as :class:`ConfirmAction`."""

    prompt_fields: list[PromptField] = Field(
        default_factory=list,
        json_schema_extra={"x_group": "Prompt"},
        description=(
            "Inputs to collect from the operator before this action fires. Empty fires the "
            "action immediately."
        ),
    )
    prompt_title: str | None = Field(
        default=None,
        json_schema_extra={"x_group": "Prompt"},
        description="Title of the prompt sub-dialog (falls back to the action's ``label``).",
    )
    prompt_l: dict[str, str] = Field(
        default_factory=dict,
        json_schema_extra={"x_group": "Prompt"},
        description="Per-language overrides for ``prompt_title``: ``{language_code: translated}``.",
    )
    prompt_cols: int | None = Field(
        default=None,
        json_schema_extra={"x_group": "Prompt"},
        description="CSS grid column count for the prompt dialog's fields (default: 2).",
    )
    prompt_submit_label: str | None = Field(
        default=None,
        json_schema_extra={"x_group": "Prompt"},
        description="Caption on the prompt's primary button (default: the action's ``label`` or i18n ``common.confirm``).",
    )


class _ExpectMixin(BaseModel):
    """What must hold after a step that calls something (a query, an endpoint, a function): else the run stops with
    ``expect_message`` — whatever ``stop_on_error`` says: it IS the error. ``this.`` in the source is the step's own
    answer (``this.first_row.<col>``, ``this.rows``, ``this.warnings``, ``this.mapped.<name>`` — the names the endpoint
    gives its answer)."""

    expect: "Condition | None" = Field(
        default=None,
        description="What must hold after the call (and the call again): else the run stops with ``expect_message``. ``this.`` = this step's answer.",
    )
    expect_message: str | None = Field(
        default=None,
        description="The error when ``expect`` does not hold — ``{this.warnings}``, ``{INPUT.x}`` filled. Blank: says what did not hold.",
    )
    expect_message_l: dict[str, str] = Field(default_factory=dict, title="Translations", description="The error per language.", json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"})


class _AgainMixin(BaseModel):
    """Called again, once, when a condition holds after the call — what a user does when the server answered with a
    warning that held the form (it is still on top): the button pressed again. The answer called again is the step's."""

    again_when: "Condition | None" = Field(
        default=None,
        description="Call again when this holds after the call (a warning held the form: it is still on top). ``this.`` = this step's answer. Once.",
    )


class RunQueryAction(_ExpectMixin, _PromptableMixin, _ActionBase):
    """Execute a connector query (the most common action — v1's ``ly_act_tasks evt_type='QUERY'``).
    ``param_binds`` resolves at call time against the firing context (the dialog form's live values,
    the row for a row-menu action, or the chain context inside a :class:`ChainAction`): same
    :class:`ParamBind` shape used for lookups.

    The v2 form of v1's ``FormsDialog``: a screen whose main ``update_query`` writes one table can
    list extra ``RunQueryAction``s on its ``dialog.on_save`` to write related tables that share a
    PK (e.g. NOMASX1's ``settings_applications`` → apps + apps_jde + apps_ldap).

    When ``bind_result = true`` the action's rows land in the chain context under this step's
    ``id`` as ``{rows, first_row, success}`` so later steps in the same :class:`ChainAction` can
    bind from them via a ``ParamBind {source: '<id>.first_row.COL'}`` (v2's port of v1's
    ``TASK_<id>.RESULTS[0].COL`` references)."""

    type: Literal["run_query"] = "run_query"
    connector: str | None = Field(
        default=None,
        description="Connector hosting the query. Blank uses the screen's connector.",
    )
    query: str = Field(description="Connector query to run.")
    param_binds: ParamBinds = Field(
        default_factory=list,
        description="Bind the query's ``:placeholder`` parameters from the firing context.",
    )
    bind_result: bool = Field(
        default=False,
        description=(
            "Capture this query's rows into the chain context so later steps in the same "
            "Chain can reference them via ``source: '<step_id>.first_row.<col>'``."
        ),
    )


class CallApiAction(_AgainMixin, _ExpectMixin, _PromptableMixin, _ActionBase):
    """Call an API endpoint on a configured API connector — v1's ``evt_type='API'``. The
    endpoint's own ``{{placeholder}}`` template wins; ``param_binds`` is for the *query string /
    body* parameters the endpoint declares as bindable.

    Same ``bind_result`` semantics as :class:`RunQueryAction` — the response items land in the
    chain context under this step's ``id`` so later steps can bind from them."""

    type: Literal["call_api"] = "call_api"
    connector: str = Field(description="API connector to call (must be type = ``api``).")
    endpoint: str = Field(description="Endpoint name on that connector.")
    param_binds: ParamBinds = Field(
        default_factory=list,
        description="Bind values into the endpoint's placeholders from the firing context.",
    )
    bind_result: bool = Field(
        default=False,
        description="Capture the API response into the chain context so later steps can reference it.",
    )
    change_replay: bool = Field(
        default=False,
        json_schema_extra={"x_group": "Change tracking"},
        description=(
            "Record this call in the change package when it fires on a change-tracked screen, so a "
            "promotion bundle RE-RUNS it on the target. Off by default: replay re-fires the call's "
            "side effects (it may send mail, hit an external system, mint different numbers) and "
            "can't be drift-checked. Turn on only for an idempotent data call you want reproduced."
        ),
    )
    again_endpoint: str | None = Field(
        default=None,
        description="The endpoint of the same connector called again (``stack_press``: a button pressed, nothing typed). Blank: this step's endpoint with its values.",
    )
    again_binds: ParamBinds = Field(
        default_factory=list,
        description="The values of the endpoint called again. Its answer replaces this step's.",
    )


class CallPluginAction(_AgainMixin, _ExpectMixin, _PromptableMixin, _ActionBase):
    """Invoke a server-side plugin callable — the same ``module:function`` entry points nomaflow
    runs as ``python`` job steps, now callable inline from a screen action (the symmetric sibling
    of :class:`RunQueryAction` / :class:`CallApiAction`: SQL, HTTP, and now Python).

    The framework resolves the callable, coerces ``param_binds`` against its annotations, injects
    ``connectors`` / ``settings`` when the callable declares them, awaits it, and (when
    ``bind_result``) lands its return under this step's ``id`` so later chain steps can bind from
    it. Runs synchronously — for long batch work, point the same callable at a nomaflow job and
    fire that instead."""

    type: Literal["call_plugin"] = "call_plugin"
    callable: str = Field(
        description="Plugin entry point as ``module:function`` (e.g. ``nomajde.security:j_remerge_security``).",
        json_schema_extra={"x_enum_ref": "PLUGIN_CALLABLES"},
    )
    param_binds: ParamBinds = Field(
        default_factory=list,
        description="Bind the callable's keyword arguments from the firing context (coerced to the param's annotated type).",
    )
    bind_result: bool = Field(
        default=False,
        description=(
            "Capture the callable's return value into the chain context so later steps in the same "
            "Chain can reference it via ``source: '<step_id>.first_row.<col>'``."
        ),
    )
    change_replay: bool = Field(
        default=False,
        json_schema_extra={"x_group": "Change tracking"},
        description=(
            "Record this call in the change package when it fires on a change-tracked screen, so a "
            "promotion bundle RE-RUNS it on the target. Off by default: replay re-fires the "
            "callable's side effects and can't be drift-checked. Turn on only for an idempotent "
            "data call you want reproduced on promote."
        ),
    )


class CallActionAction(_PromptableMixin, _ActionBase):
    """Run a SHARED action by id — v1's reusable named action (``ly_actions``). The action is
    defined once in ``actions.toml`` (``[actions.<ref>]``) and referenced from any screen hook /
    button / row-menu. The referenced action's steps run against the firing context; ``param_binds``
    seed its ``INPUT.<param>`` so the shared steps can read caller-supplied values (the same
    ``INPUT.<name>`` slot a prompt fills) without re-prompting.

    This is the reuse primitive that keeps orchestration in ONE place: ``create_role`` /
    ``import_security`` / … are authored once in the Actions editor (as run_query / call_api /
    call_plugin / if / chain steps) and every screen just references them."""

    type: Literal["call_action"] = "call_action"
    ref: str = Field(
        description="Shared action id — an entry in ``actions.toml`` (``[actions.<ref>]``).",
        json_schema_extra={"x_enum_ref": "SHARED_ACTIONS"},
    )
    param_binds: ParamBinds = Field(
        default_factory=list,
        description="Seed the shared action's ``INPUT.<param>`` from the firing context before it runs.",
    )
    change_replay: bool = Field(
        default=False,
        json_schema_extra={"x_group": "Change tracking"},
        description=(
            "Record the API / plugin calls this shared action makes in the change package so a "
            "promotion bundle RE-RUNS them on the target. (The action's SQL writes are always "
            "captured + replayed + drift-checked, like any row write — this only governs its "
            "call_api / call_plugin steps, whose external side effects can't be drift-checked.) "
            "Off by default; set it on the screen's action — you don't have to edit the shared "
            "action's steps. Turn on only when the calls are idempotent data writes you want "
            "reproduced (e.g. a JD Edwards security insert via AIS), not one-off side effects."
        ),
    )


class NavigateAction(_PromptableMixin, _ActionBase):
    """Open another TableView (v1's "drill into another table" pattern) — the row-menu staple.
    ``to`` names the target query (matching a ``QueryDef.name`` on ``connector``); the URL the
    runtime opens is ``/sql/{connector}/{to}`` with ``param_binds`` resolved against the firing
    context and forwarded as ``?<param>=<value>`` query-string entries. The destination's
    TableView seeds its param form from those — so a row-menu item "View this user's roles"
    becomes ``{to: "roles_get", connector: "nomasx1", param_binds: [{param: "USR_ID", source:
    "usr_id"}]}`` and ends up opening ``/sql/nomasx1/roles_get?USR_ID=<the-clicked-user-id>``."""

    type: Literal["navigate"] = "navigate"
    to: str | None = Field(
        default=None,
        description=(
            "Target query name (opens ``/sql/<connector>/<to>``). Required UNLESS ``screen`` is set "
            "— a screen target carries its own read query, so ``to`` is unused there."
        ),
    )
    connector: str | None = Field(
        default=None,
        description="Connector hosting the target. Blank uses the firing screen's connector.",
    )
    screen: str | None = Field(
        default=None,
        description=(
            "Target screen id. When set, the drill opens that specific designed screen "
            "(``/screen/<connector>/<screen>``) so ITS columns / filters / dialog apply — pick a "
            "screen when several share the same read query. Set EITHER ``screen`` OR ``to``: a "
            "bare ``to`` opens the query, where the runtime resolves a screen by read query "
            "(ambiguous if more than one screen uses it, so none is applied)."
        ),
    )
    param_binds: ParamBinds = Field(
        default_factory=list,
        description="Forwarded as ``?<param>=<value>`` query-string entries. The target's filter panel seeds from these.",
    )
    inline: bool | None = Field(
        default=None,
        description=(
            "Open the target INSIDE the current tab, as a panel over this grid with a breadcrumb and a Back "
            "button (the Explorer's drill), instead of a new tab; the grid behind keeps its rows and filters. "
            "Blank = the application's ``[app] drill_inline`` default (Liberty Next → Administer → App)."
        ),
    )
    record: bool = Field(
        default=False,
        description=(
            "Open the target screen's RECORD FORM over this screen, on the record the values handed over find "
            "(a new record when none is found), instead of its list — to edit one related record in one step. "
            "Needs ``screen``."
        ),
    )

    @model_validator(mode="after")
    def _check_target(self) -> NavigateAction:
        if self.record and not self.screen:
            raise ValueError(f"navigate action {self.id!r}: `record` opens a screen's form — set `screen`")
        if not self.to and not self.screen:
            raise ValueError(f"navigate action {self.id!r}: needs a target — set `to` (a query) or `screen` (a screen id)")
        return self


_UNSAFE_URL = ("javascript:", "data:", "vbscript:", "file:")


class OpenUrlAction(_PromptableMixin, _ActionBase):
    """Open an external URL — "Open in JDE" from a user row, a supplier's web site, a document. The
    ``url`` is a template: ``{NAME}`` takes a value of the firing context (a column of the row or a
    field of the form, a prompt field, a chain path ``{step.first_row.X}``), URL-encoded;
    ``#LOGIN_USER#`` and the other built-ins too; ``#URL.NAME#`` is the install's address named ``NAME``
    in ``[app] external_urls`` (set in the App editor — the shipped file carries no customer address).
    A placeholder at the very start
    is the address itself and goes in as it is. Only ``http(s)`` addresses and paths of this server
    are opened (the runtime checks the filled URL)."""

    type: Literal["open_url"] = "open_url"
    url: str = Field(description="The URL template — ``https://host/app?user={AUUSER}``.")
    new_tab: bool = Field(default=True, description="Open in a new browser tab (off: replace this page).")

    @field_validator("url")
    @classmethod
    def _safe_scheme(cls, v: str) -> str:
        if v.strip().lower().startswith(_UNSAFE_URL):
            raise ValueError("open_url: only http(s) addresses and paths of this server can be opened")
        return v


class DownloadAction(_ActionBase):
    """Hand a TEXT to the user as a file — what an earlier step of the chain returned (a function that converts a
    document, an endpoint that answers an export) or a column of the row. The text is taken from ``source``; the
    file's name is a template like a message's."""

    type: Literal["download"] = "download"
    source: str = Field(description="Where the text is: a column of the row / a field of the form, or an earlier step's answer (``convert.first_row.xml``).")
    filename: str = Field(description="The file's name; ``{NAME}`` takes a value of the row, the form or an earlier step (``{DOC}_{DCT}.xml``, ``{convert.first_row.name}``).")
    content_type: str = Field(default="text/plain", description="The file's media type (``application/xml``, ``text/csv``…).")


class SetFieldAction(_ActionBase):
    """Change the value of a field on the current form (only meaningful from a dialog context).
    ``target`` is the destination field; ``value`` is a literal or ``source`` reads from another
    field's current value (the same ParamBind value-vs-source dichotomy)."""

    type: Literal["set_field"] = "set_field"
    target: str = Field(description="Field name to write into.")
    value: str | None = Field(default=None, description="Literal value to set.")
    source: str | None = Field(
        default=None,
        description="Read the value at call time from another field, the chain context, or a ``#BUILTIN#``.",
    )


class ConfirmAction(_ActionBase):
    """Prompt the user for confirmation before continuing. The action list pauses on this entry; if
    the user cancels, the rest of the list is skipped (an inline `confirm` is best-effort — see
    ``stop_on_error``)."""

    type: Literal["confirm"] = "confirm"
    message: str = Field(description="Prompt text shown to the user.")
    confirm_label: str | None = Field(default=None)
    cancel_label: str | None = Field(default=None)
    message_l: dict[str, str] = Field(default_factory=dict, title="Translations", description="The text per language.", json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"})
    confirm_l: dict[str, str] = Field(default_factory=dict, title="Button translations", description="The confirm button's caption per language.", json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"})


class NotifyAction(_ActionBase):
    """Surface a toast / banner. Cheap, side-effect-free — useful after a run_query writes to log
    "Saved related rows: 3" or to flag an unusual response."""

    type: Literal["notify"] = "notify"
    message: str = Field(description="Text shown to the user.")
    tone: Literal["info", "ok", "warn", "error"] = Field(default="info")
    panel: bool = Field(
        default=False,
        description="Show the text in a panel to read (a dialog, the text laid out as Markdown) rather than as a passing message: a long answer, what a dry run would do.",
    )
    message_l: dict[str, str] = Field(default_factory=dict, title="Translations", description="The text per language.", json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"})


class FailAction(_ActionBase):
    """Stop the chain with an error: what a check found wrong (after an ``if``) — the run ends there and fails, the
    message as its error (an endpoint the service serves answers it as its refusal). The message is a template filled
    from the firing context like a notification's (``{INPUT.x}``, ``{step.first_row.col}``)."""

    type: Literal["fail"] = "fail"
    message: str = Field(description="The error: why the run stops. ``{INPUT.x}`` / ``{step.first_row.col}`` are filled.")
    message_l: dict[str, str] = Field(default_factory=dict, title="Translations", description="The text per language.", json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"})


class AskAssistantAction(_ActionBase):
    """Ask the assistant about the row: the chat drawer opens and the question — a template filled from the firing
    context like a message's (``{RULE}``, ``{INPUT.x}``, ``{step.first_row.col}``, ``#POOL#``) — is sent in a new
    conversation, with the page's context as any question. ``send = false`` puts it in the chat's input instead, for
    the user to complete. Offered only to a user who may chat (``ai:chat``) on an installation whose assistant is on.

    Only a browser does it: it ends the chain there (the user's attention moves to the chat), and the server's run of
    the action (the assistant's ``screen_action``, MCP) skips it."""

    type: Literal["ask_assistant"] = "ask_assistant"
    question: str = Field(
        description=(
            "The question, filled from the row: ``Help me understand this error: rule {RULE}, message {MESSAGE}, "
            "document {DOC} {DCT}``. ``{NAME}`` takes a column of the row, a field of the form, a prompt's value "
            "(``{INPUT.x}``) or an earlier step's answer; ``#POOL#`` and the other built-ins too."
        ),
    )
    question_l: dict[str, str] = Field(default_factory=dict, title="Translations", description="The question per language.", json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"})
    send: bool = Field(
        default=True,
        description="Send the question at once. Off: put it in the chat's input for the user to complete and send.",
    )

    @field_validator("question")
    @classmethod
    def _some_question(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("ask_assistant: the question is empty")
        return v


class SendNotificationAction(_ActionBase):
    """Fire a notification rule from a screen (``notifications.toml``, a rule whose trigger is
    ``kind = "action"``): the rule owns the channels and the recipients, the action supplies the
    values — the form / row by default, plus ``param_binds``. Runs server-side through
    ``POST /api/notify/fire``; the result (who was reached) lands in the chain context."""

    type: Literal["send_notification"] = "send_notification"
    rule: str = Field(description="The notification rule id (trigger kind = action).")
    param_binds: ParamBinds = Field(default_factory=list, description="Extra values for the rule's placeholders.")


class FollowAction(_ActionBase):
    """Follow a long job an earlier step started (a resend of every failed invoice, an upgrade): a window shows its
    progress — a bar, what is processed, succeeded, failed, a line saying where it is — read again every few seconds
    from a plugin function, until it ends. **Cancel** (when ``cancel_callable`` is set, after a confirmation) asks the
    job to stop; **Run in background** closes the window and the job goes on — the page keeps following it (a
    dashboard card shows it, a click opens the window again).

    ``callable`` answers the job's state as a dict: ``state`` (``queued`` · ``running`` · ``succeeded`` · ``failed`` ·
    ``cancelled``), and as it can ``total``, ``processed``, ``succeeded``, ``failed``, ``summary`` (a line),
    ``error``. Its arguments come from ``param_binds`` — the job's id from the step that started it
    (``source = "start.first_row.job_id"``). The last state lands under this step's id (``<id>.first_row``)."""

    type: Literal["follow"] = "follow"
    callable: str = Field(description="The plugin function answering the job's state (``module:function``).", json_schema_extra={"x_enum_ref": "PLUGIN_CALLABLES"})
    param_binds: ParamBinds = Field(default_factory=list, description="Its arguments — the job's id from the step that started it.")
    cancel_callable: str | None = Field(default=None, description="The plugin function that asks the job to stop (same arguments); no Cancel button without it.",
                                        json_schema_extra={"x_enum_ref": "PLUGIN_CALLABLES"})
    cancel_message: str | None = Field(default=None, description="The question asked before cancelling (\"Stop this resend? What is done stays done.\").")
    cancel_message_l: dict[str, str] = Field(default_factory=dict, title="Translations", description="The question per language.", json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"})
    title: str | None = Field(default=None, description="The window's title (default: the action's label).")
    title_l: dict[str, str] = Field(default_factory=dict, title="Title translations", description="The title per language.", json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"})
    every_ms: int = Field(default=1500, ge=500, le=60000, description="How often the state is read again (milliseconds).")


class RefreshAction(_ActionBase):
    """Re-run the screen's read query so the table picks up changes. Common closer for an
    on_save chain that wrote to several tables."""

    type: Literal["refresh"] = "refresh"


# ── workflow steps (v1's named-action shape, ported as inline action variants) ──────────────
# A v1 ``ly_actions`` row is one logical button that runs N tasks with shared context
# (``allParams.current = {INPUT, TASK_<id>: {RESULTS: …}}``) and forks via IF / iterates via
# LOOP / returns values to the caller via RETURN. v2 brings the same shape inline on screens —
# one :class:`ChainAction` button whose ``steps`` list runs sequentially, with the chain
# context resolving ``ParamBind {source: '<step_id>.first_row.COL'}`` references against each
# step's recorded result. Shared / cross-screen actions are a later slice (Slice D in
# CLAUDE.md); for now every chain lives where it's used.


class Condition(BaseModel):
    """Predicate evaluated by :class:`IfAction`. v2's port of v1's ``ly_conditions`` — but
    flatter: a single ``source`` path resolved against the chain context (or form field),
    compared to ``value`` with ``operator``. The migration falls back to ``operator = 'truthy'``
    + a warning when v1's condition can't be expressed in this shape (multi-clause OR / AND
    predicates the v2 builder will grow in a later slice)."""

    model_config = ConfigDict(extra="forbid")

    source: str = Field(
        description=(
            "What to compare. Pick a form field, a chain-context path (``INPUT.<name>`` / "
            "``<step_id>.first_row.<col>``), or a ``#BUILTIN#``."
        ),
    )
    operator: Literal[
        "equals", "not_equals", "contains", "has_rows", "no_rows", "truthy", "falsy",
        "greater_than", "less_than",
    ] = Field(
        default="truthy",
        description=(
            "``equals`` / ``not_equals`` compare to ``value``; ``contains`` holds when ``value`` is part of it "
            "(letter case ignored: the form now on top, ``W03B11A`` in ``P03B11_W03B11A_ZJDE0001``). ``has_rows`` / ``no_rows`` test "
            "the array length. ``truthy`` / ``falsy`` is a boolean cast. ``greater_than`` / "
            "``less_than`` compare numerically."
        ),
    )
    value: str | None = Field(
        default=None,
        description="The value to compare against (used by equals / not_equals / contains / greater_than / less_than).",
    )


class ChainAction(_PromptableMixin, _ActionBase):
    """One button (or hook entry) that fires a *sequence of steps* sharing a single context.
    v2's form of a v1 named-action workflow (``ly_actions`` + N rows in ``ly_act_tasks``).

    The chain context accumulates as the chain runs:

    ::

        {
            INPUT:       { /* prompt_fields values + caller-passed params */ },
            <step_id>:   { rows: [...], first_row: {...}, success: bool },
            loop:        { /* current LoopAction iteration's element fields */ },
        }

    Steps reference values via ``ParamBind {source: '<dotted.path>'}`` — see :class:`Condition`
    for the path syntax. Existing form-field bindings (no dots) keep working — the runtime tries
    the chain context first, then falls back to the firing context (dialog form / clicked row).

    ``prompt_fields`` from :class:`_PromptableMixin` ride on the *chain*: the operator's inputs
    land in the chain context under ``INPUT.<name>`` once, fired before the first step. Steps
    don't carry their own prompt_fields (the runner won't show a sub-dialog mid-chain) — that
    keeps the UX predictable."""

    type: Literal["chain"] = "chain"
    steps: list["Action"] = Field(
        default_factory=list,
        description="Ordered sub-steps. May include If / Loop for nested control flow.",
    )


class IfAction(_ActionBase):
    """Conditional branching inside a :class:`ChainAction`. Evaluates :attr:`condition` against
    the chain context, then walks :attr:`then_steps` (when true) or :attr:`else_steps` (when
    false). Either branch may be empty — a one-armed IF is fine.

    v2's port of v1's ``evt_type='IF'`` tasks (+ ``evt_brc_true`` / ``evt_brc_false`` branch
    membership). The v1 model used labeled jumps (``currentBranch.current`` + ``evt_brc_id``
    filtering); v2 inlines each branch's steps for a cleaner read."""

    type: Literal["if"] = "if"
    condition: Condition = Field(description="Predicate evaluated against the chain context.")
    then_steps: list["Action"] = Field(default_factory=list)
    else_steps: list["Action"] = Field(default_factory=list)


class LoopAction(_ActionBase):
    """Iterate over an array resolved from the chain context, running :attr:`steps` once per
    element. The current element is bound under ``loop`` for the duration of the iteration — a
    step inside the loop reads it via ``ParamBind {source: 'loop.<field>'}``.

    v2's port of v1's ``evt_loop='Y'`` task modifier. v1 only allowed looping on QUERY tasks
    over a single source (``evt_loop_array``); v2 makes LOOP a block with arbitrary nested
    steps (still typed Actions)."""

    type: Literal["loop"] = "loop"
    source: str = Field(
        description=(
            "Path to an array in the chain context (e.g. ``select_workbench.rows``). The body "
            "runs once per element, with the element bound under ``loop``."
        ),
    )
    steps: list["Action"] = Field(default_factory=list, description="Body of the loop — runs once per element.")


class ReturnAction(_ActionBase):
    """Bind chain-context values back into the **caller's** form fields. v2's port of v1's
    ``evt_type='RETURN'`` task: after a workflow looked up a value (e.g. a SELECT that found
    the user's email), this step writes it into the dialog's matching field. Useful for
    "look up + populate" workflows."""

    type: Literal["return"] = "return"
    bindings: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "``{form_field: chain_context_path}`` — each entry reads the chain context and writes "
            "it into the dialog's matching field. Only meaningful when the chain fires from a dialog."
        ),
    )


# Discriminated union — every Action variant carries a ``type`` literal; Pydantic picks the right
# subclass when validating a raw dict (so screens.toml's `[[on_save]] type = "run_query"` validates).
Action = Annotated[
    Union[
        RunQueryAction, CallApiAction, CallPluginAction, CallActionAction, NavigateAction, OpenUrlAction, DownloadAction, SetFieldAction,
        ConfirmAction, NotifyAction, SendNotificationAction, RefreshAction, FollowAction, AskAssistantAction,
        ChainAction, IfAction, LoopAction, ReturnAction, FailAction,
    ],
    Field(discriminator="type"),
]

# ``_ScreenTabBase`` declares ``actions: list["Action"]`` as a forward reference (Action is
# defined here, after the tab classes). Rebuild every tab variant so Pydantic resolves the
# union before any model_validate call. ChainAction / IfAction / LoopAction also carry forward
# references to the same union — rebuild them so their nested step schemas resolve.
FormTab.model_rebuild()
NestedFormTab.model_rebuild()
NestedTableTab.model_rebuild()
ChainAction.model_rebuild()
RunQueryAction.model_rebuild()
CallApiAction.model_rebuild()
CallPluginAction.model_rebuild()
IfAction.model_rebuild()
LoopAction.model_rebuild()


class SheetSpec(BaseModel):
    """One sheet inside a workbook export — a named tab whose rows come from a connector query.

    The query runs once per workbook (per ``split_value`` produced by the parent screen's
    ``WorkbookExport.split_by``). Operator binds the split value into the sheet's
    ``:placeholder`` params via :class:`ParamBind` — typically ``source = "split_value"``,
    so a single declared param ``:DEP_GROUP`` becomes the running group key. The same
    ``param_binds`` shape used elsewhere keeps the editor + runtime consistent.

    Two layout modes, controlled by ``split_by``:

    * **Single sheet** (``split_by`` blank): the query's rows fill one worksheet, name from
      ``name`` (with ``{{split_value}}`` resolved against the workbook's group key).
    * **Fan-out** (``split_by = "<column>"``): the query's rows are partitioned in-memory by
      that column → one worksheet per distinct value. ``name`` may reference
      ``{{sheet_value}}`` for the partition value. Same single DB roundtrip — the partition
      is purely client-side. This is v2's port of v1's ``tbl_sheet`` (per-app sheets within
      a per-group xlsx)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        description=(
            "Sheet name inside the xlsx. Supports ``{{split_value}}`` (the workbook's group key) "
            "and ``{{sheet_value}}`` (the sheet partition value, only when ``split_by`` is set) "
            "substitution. Excel truncates names past 31 characters and rejects some special "
            "characters; the exporter sanitises automatically."
        ),
    )
    connector: str | None = Field(
        default=None,
        description="Connector that hosts the sheet's query. Blank uses the screen's connector.",
    )
    query: str = Field(description="Query that produces the sheet's rows.")
    split_by: str | None = Field(
        default=None,
        description=(
            "Optional: column on the sheet's query whose distinct values produce one worksheet "
            "each. Blank produces a single worksheet. The query still runs "
            "once; partitioning is done client-side in declaration / first-seen order."
        ),
    )
    param_binds: ParamBinds = Field(
        default_factory=list,
        description=(
            "Bind values into the query's ``:placeholder`` params. ``source = \"split_value\"`` "
            "is the current workbook's group key (the value of the parent's ``split_by`` column); "
            "literal ``value`` is also accepted."
        ),
    )


class WorkbookExport(BaseModel):
    """Configure multi-file / multi-sheet xlsx export for this screen — v2's port of v1's
    ``ly_tables.tbl_workbook`` / ``tbl_sheet`` (Phase 9). Triggered from the TableView's
    ``Export workbooks`` button; the backend ``POST /api/screens/{app}/{id}/export``
    streams a single ``.xlsx`` or a ``.zip`` of multiple xlsx files.

    Two flavours, controlled by ``split_by``:

    * **Single workbook** (``split_by`` blank): one xlsx file containing every sheet, each
      sheet running its own query without splitting.
    * **Per-group workbooks** (``split_by = "<column>"``): the screen's read query runs first
      to collect the distinct values of that column. One xlsx is produced per distinct
      value; inside it, each :class:`SheetSpec` query runs with ``"split_value"`` bound to
      the current group key.

    Example — the ``ldap_apps_get`` screen exports one file per ``DEP_GROUP``, each file
    holding an "Apps" sheet (rows of ``ldap_apps_get`` filtered to that group) plus an
    "LDAP Users" sheet (rows of a sibling ``ldap_users_get`` filtered the same way).
    """

    model_config = ConfigDict(extra="forbid")

    split_by: str | None = Field(
        default=None,
        description=(
            "Column on the screen's read query whose distinct values produce one xlsx file each. "
            "Blank produces a single xlsx file. Sheets bind to the current group via "
            "``source = \"split_value\"`` on their ``param_binds``."
        ),
    )
    sheets: list[SheetSpec] = Field(
        default_factory=list,
        description="One sheet per entry, in display order inside the xlsx.",
    )
    file_name_template: str | None = Field(
        default=None,
        description=(
            "How to name each xlsx file. ``{{split_value}}`` is the current group key; "
            "``{{screen}}`` is the screen id. Blank defaults to ``<screen>_<split_value>.xlsx``."
        ),
    )
    archive_name: str | None = Field(
        default=None,
        description=(
            "Name of the .zip downloaded when several workbooks are produced. Blank defaults to "
            "``<screen>.zip``."
        ),
    )


class ScreenDialog(BaseModel):
    """The form shown when the user adds / edits a row of this screen. Optional — a screen
    with no dialog renders as a read-only / grid-edit table."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, description="Dialog title (falls back to the screen's label).")
    tabs: list[ScreenTab] = Field(default_factory=list, description="Tabs, in display order. At least one.")
    stages: bool = Field(
        default=False,
        description="Draw the tabs as stages: a card each (its icon, its title, the line its summary says), in order, the picked one below.",
    )
    # ── lifecycle hooks ────────────────────────────────────────────────────────────────────
    # v1 only had on-save and on-delete events; v2 extends to a fuller dialog lifecycle so the
    # operator can wire side-effects at the right moment without faking them into on_save.
    # All four are optional + ordered lists of Action; the runner applies the same switch
    # (run_query / call_api / notify / refresh / navigate / set_field / confirm) and stops on
    # the first error unless an action sets ``stop_on_error = false``.
    on_load: list[Action] = Field(
        default_factory=list,
        description=(
            "Runs immediately after the dialog opens and the row's data has been loaded — for "
            "edit mode, after the row is fetched; for add mode, after default values are seeded. "
            "Useful for: refreshing a lookup, prefetching related rows, hitting a webhook to "
            "log the open. ParamBinds resolve against the just-loaded form state."
        ),
    )
    on_save: list[Action] = Field(
        default_factory=list,
        description=(
            "Runs after the dialog's main update / insert succeeds. Each action's ParamBinds "
            "resolve against the form's live state. Use this for multi-table writes — chain "
            "extra ``run_query`` actions to update related tables on the same PK."
        ),
    )
    on_cancel: list[Action] = Field(
        default_factory=list,
        description=(
            "Runs when the user closes the dialog *without* saving (Cancel button or click-outside). "
            "Useful for cleanup — release a lock, drop a draft row, log abandoned edits. The "
            "actions fire *before* the dialog actually closes; an error blocks the close (so the "
            "user sees the failure and can retry)."
        ),
    )


class ScreenEditorView(BaseModel):
    """The records EDITED beside their list, the way Liberty's own editors are: the rows as cards on the left (grouped,
    each with a coloured badge), the picked one's record form on the right — its tabs as stages when the form says
    so —, Save and Discard at hand, a new record from the list. Moving to another record with edits not saved asks
    first. When set, the screen opens on this view; the Table view stays one click away."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(description="What a card says first: a column, or a text with {COLUMN} placeholders.")
    subtitle: str | None = Field(default=None, description="The card's second line: a column or a text with {COLUMN} placeholders.")
    badge: str | None = Field(default=None, description="A column shown as a coloured tag on the card (a state).", json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"})
    group_by: str | None = Field(default=None, description="A column the cards are gathered under.", json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"})


class ScreenRows(BaseModel):
    """The rows as a list, the way the nomaflow jobs page draws them: gathered under one or two columns' values (each a
    heading that folds, with its count), each row its title over a mono line, a few columns as text or coloured tags,
    and the row actions that have an icon as buttons at its end (the others stay in its menu). A click on a row opens
    its record. When set, the screen opens on this view; the Table view stays one click away."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(description="What a row says first: a column, or a text with {COLUMN} placeholders.")
    subtitle: str | None = Field(default=None, description="The line under the title, in a fixed-width font (an id): a column or a text with {COLUMN} placeholders.")
    group_by: list[str] = Field(
        default_factory=list, max_length=2,
        description="One or two columns the rows are gathered under, each value a heading that folds.",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )
    columns: list[str] = Field(
        default_factory=list,
        description="The columns shown on each row after the title: a coded one as a coloured tag, a long text cut to one line.",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )


class ScreenReader(BaseModel):
    """The rows READ rather than scanned — a reference list, a catalogue, a set of rules: chips with counts and a
    search at the top, the rows as cards on the left (grouped, each with a coloured badge), the picked one on the
    right as a page: its tags, then each text under its heading. When set, the screen opens on this view; the
    Table view stays one click away (export, columns, filters).

    A text is laid out as it is written: paragraphs kept, lines starting with ``-`` or ``•`` as a list, a
    ``name = value`` list (format ``pairs``) as a tag and its text on each line."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(
        description="What a card says first: a column, or a text with {COLUMN} placeholders (``{CODE} · {NAME}``).",
    )
    subtitle: str | None = Field(default=None, description="The card's second line: a column or a text with {COLUMN} placeholders.")
    badge: str | None = Field(
        default=None,
        description="A column shown as a tag on each card (its value, coloured as its list says).",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )
    tone: str | None = Field(
        default=None,
        description="A column of the rows giving the badge's colour (blue, green, orange, red, purple, yellow, neutral), when the badge's own list gives none.",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )
    group_by: str | None = Field(
        default=None,
        description="The column the cards are gathered under, one heading per value.",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )
    chips: list[str] = Field(
        default_factory=list,
        description="Columns offered as chips with their counts above the list: a coded column gives one chip per value, a yes / no column one chip.",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )
    tags: list[str] = Field(
        default_factory=list,
        description="Columns shown as tags beside the picked record's title (a yes / no column only when yes).",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )
    facts: list[str] = Field(
        default_factory=list,
        description="Short values of the picked record shown as tiles under its title (a version, a date, a count); an empty one is left out.",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )
    sections: list[str] = Field(
        default_factory=list,
        description="The columns read on the picked record, each under its label, in this order; an empty one is left out.",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )
    on_pick: str | None = Field(
        default=None,
        description="A row-menu action run, without a word, when a record is picked (a message marked read); its conditions apply.",
        json_schema_extra={"x_enum_ref": "ROW_MENU_ACTIONS"},
    )
    note: str | None = Field(
        default=None,
        description="A column shown last as a highlighted note.",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )


class ScreenTreeview(BaseModel):
    """Parent / child hierarchy config — declares a screen's read query as a tree.
    When set, the TableView surfaces a third view toggle (Tree) alongside Table /
    Chart; rows are folded into a recursive node tree where each node's children
    are the rows whose ``parent`` column value equals this row's ``child`` column
    value. Rows with an unresolvable parent (null / empty / not present in the
    result set) become tree roots — robust for filtered / narrowed queries that
    return a partial tree.

    v1 port of ``ly_tbl_treeview`` (tbl_tree_type='hierarchy'); v1's other tree
    type — group-by — is covered by v2's :attr:`Screen.initial_group_by`, no
    separate config needed for that one.

    Example for ``security_menus`` (one node per (root, parent, child) edge):

        [screens.nomasx1.security_menus.treeview]
        parent = "menu_parent_id"
        child  = "menu_child_id"
        label  = "menu_id"
    """

    model_config = ConfigDict(extra="forbid")

    parent: str = Field(
        description=(
            "Column carrying each row's PARENT id. The tree walker links a "
            "row UP by matching this against another row's ``child`` value. "
            "An empty / null / unresolvable value makes the row a root."
        ),
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )
    child: str = Field(
        description=(
            "Column carrying each row's OWN id — what other rows' ``parent`` "
            "values match against. Must be unique enough that two rows don't "
            "collapse into the same tree node (typically the same column the "
            "table's primary key uses)."
        ),
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )
    label: str = Field(
        description=(
            "Display text for each node. **Two forms**:\n"
            "* a bare column name — ``menu_id`` renders the row's ``menu_id`` value;\n"
            "* a template with ``{column}`` placeholders — "
            "  ``{menu_label} ({menu_object})`` substitutes each column's value and "
            "  renders the surrounding literal text verbatim. Useful for menu trees "
            "  where the operator wants the human label *and* the JDE object id on "
            "  the same line. Empty placeholders render as empty strings; unknown "
            "  column names render as the literal ``{...}`` so the operator notices."
        ),
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )
    order_by: list[str] = Field(
        default_factory=list,
        description=(
            "Sibling sort order — column name(s) the tree sorts children by, "
            "in priority order. Empty (default) falls back to alphabetic on "
            "``label``. Example for ``security_menus``: ``[\"MENU_SEQ_UKID\"]`` "
            "preserves JDE's authoring sequence (menu items render in the order "
            "the JDE developer placed them, not alphabetically). Numeric values "
            "sort numerically, strings lexicographically (per-column auto-detect)."
        ),
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )


class ColumnGroup(BaseModel):
    """A 1:1 related table whose columns are edited INLINE on this screen (grid + dialog) and written
    back to the related table on Save — the lightweight alternative to a nested form when it's a
    one-to-one relationship.

    The main ``read_query`` JOINs the related table, so its columns come back in the same result and
    render like any other column (no per-row fetch — works in the grid). Each column assigned to this
    group via ``ColumnHint.group`` is split out at Save time and written through this group's queries,
    linked to the parent row by ``param_binds``. Update-vs-insert is decided per row by whether the
    group's ``key_columns`` came back non-null from the JOIN (a LEFT-JOIN miss ⇒ no related row yet ⇒
    INSERT, else UPDATE)."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(description="Stable id within the screen — referenced by ``ColumnHint.group``.")
    label: str | None = Field(default=None, description="Display label for the group (editor only).")
    connector: str | None = Field(default=None, description="Connector the write queries live on; blank → the screen's.")
    # NOTE: the Columns-tab editor renders column groups via the dedicated ``ColumnGroupsEditor``
    # (connector / query / key-column / FK-bind dropdowns), NOT the generic schema navigator — so
    # these fields carry no ``x_enum_ref``. The one picker that IS schema-driven is the per-column
    # ``ColumnHint.group`` dropdown (x_enum_ref COLUMN_GROUPS).
    update_query: str = Field(description="Writes edits to the related row.")
    insert_query: str | None = Field(default=None, description="Writes a new related row when the JOIN found none.")
    delete_query: str | None = Field(
        default=None,
        description=(
            "Removes the related row when the MAIN row is deleted (grid or dialog) — without it a "
            "delete leaves the related 1:1 row orphaned. Run before the main delete (child first). "
            "Blank → the related row is left untouched (use an ``on_delete`` action for custom cleanup)."
        ),
    )
    key_columns: list[str] = Field(
        default_factory=list,
        description="The related table's key columns AS THEY APPEAR IN THE JOINED RESULT — non-null ⇒ the row exists ⇒ UPDATE, else INSERT.",
    )
    param_binds: ParamBinds = Field(
        default_factory=list,
        description="Link the parent row into the related write: ``source`` reads a main column, ``param`` is the related query's :placeholder (the FK).",
    )
    insert_on_add: bool = Field(
        default=False,
        description=(
            "Insert this related row on EVERY Add, even when none of its fields were filled — the "
            "FK bind + server-side dictionary defaults populate it. For a mandatory 1:1 companion "
            "that must exist for each main row (e.g. F0092 → F00921). When off (default), the "
            "related row is inserted only if at least one of its fields was given a value, so an "
            "optional companion isn't created blank. Has no effect on Edit (an untouched related "
            "row is never rewritten)."
        ),
    )


class ScreenViewSort(BaseModel):
    """One sort directive within a shared grid view."""

    model_config = ConfigDict(extra="ignore")

    column: str = Field(
        description="Result column to sort by.",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )
    desc: bool = Field(default=False, description="Sort descending when true.")


class ScreenView(BaseModel):
    """A named, shared grid view (grid format) for a screen.

    Shared views are authored in the Screen editor and are available to ALL users
    (read-only). Exactly one may carry ``default=True`` — it's the layout the grid
    opens with, unless the user's device remembers a last-opened view. A user's own
    saved tweaks live separately, per-user, in the ``ly2_user_view`` table (see
    :mod:`liberty.userviews`); this is only the shared catalogue.
    """

    model_config = ConfigDict(extra="ignore")

    name: str = Field(description="View name shown in the grid's view picker (unique within the screen).")
    default: bool = Field(
        default=False,
        description="Open the grid with this view by default (only one view per screen should set it).",
    )
    columns: list[str] = Field(
        default_factory=list,
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
        description=(
            "Visible columns, in display order. Columns omitted here are hidden in this view "
            "(the dialog still shows every column). Empty = show all in the screen's column order."
        ),
    )
    sort: list[ScreenViewSort] = Field(
        default_factory=list,
        description="Default sort for this view — column(s) + direction, applied in order.",
    )
    group_by: list[str] = Field(
        default_factory=list,
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
        description="Default tanstack grouping column(s) for this view (nested in order).",
    )
    page_size: int | None = Field(
        default=None,
        description="Rows per page for this view. Blank = the screen / grid default.",
    )
    l: dict[str, str] = Field(default_factory=dict, title="Translations", description="The view's name per language (the view picker, the views switch).", json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"})
    params: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "Parameters of the read query or endpoint this view sets when it is picked — how the list is READ, not only "
            "shown: ``WHOLE_INVOICES = \"true\"`` (every event of the invoices found), ``LOG_VIEW = \"flat\"`` (one line "
            "per event). The list is read again when a value changes; a parameter a view sets is not offered as an input. "
            "A blank value clears it. Empty: the view only changes how the rows are shown."
        ),
    )


class ScreenValueDiff(BaseModel):
    """Expand a row to its field-level BEFORE / AFTER values, parsed *in flight* from a column
    that holds a DML statement (an Oracle LogMiner-style ``INSERT`` / ``UPDATE`` / ``DELETE``
    redo). When set, the grid's rows gain a chevron whose panel shows one line per changed
    column — no separate values table needed (so the source table can be purged and the values
    are still reconstructable from the stored statement).
    """

    model_config = ConfigDict(extra="ignore")

    sql_column: str = Field(
        description="Result column holding the DML statement (the redo SQL) to parse.",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )
    operation_column: str | None = Field(
        default=None,
        description="Result column holding the operation (INSERT/UPDATE/DELETE). Blank → inferred from the SQL.",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )


class ScreenFacets(BaseModel):
    """Counted groups above a screen's list — the values of ONE filter column gathered in a few groups, each drawn
    as a chip with its count (statuses as *To correct 26 · Processing 46 · Completed 96*). A click on a chip filters
    the list on the group's values; its arrow opens them, each with its own count and a box to tick.

    The groups and the counts come from a read query or an endpoint that answers one row per VALUE, with the
    columns ``GROUP`` (the group's id), ``GROUP_LABEL``, ``TONE`` (a tag colour: neutral, blue, green, red, orange,
    purple, yellow), ``VALUE``, ``LABEL`` and ``COUNT``, in the order the chips and their values are shown. It is
    read with the screen's own parameters and filters — the period, the choices at the top — except this column's,
    so a count says how many rows a tick would list."""

    model_config = ConfigDict(extra="forbid")

    column: str = Field(
        description="The filter column the ticked values go to; several are sent together, separated by commas.",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )
    query: str = Field(description="The read query — or the endpoint that answers rows — giving the groups, their values and the counts.")
    connector: str | None = Field(default=None, description="The application that holds that query; blank for the screen's own.")


class ScreenSide(ScreenFacets):
    """A list BESIDE a screen's rows — the values of ONE filter column gathered in groups, each value a line with its
    label, its count and a short note (*135 · 26 gaps*); a click lists the rows holding that value, *All* lists them
    all (a reference read by subject: a product's settings, an API's tags).

    Its query answers one row per value with the columns of ``facets`` — ``GROUP``, ``GROUP_LABEL``, ``VALUE``,
    ``LABEL``, ``COUNT`` — and ``NOTE``, said beside the count. On a column holding several values (``tags``) a row
    is listed under each of them."""


class ScreenSummaryDimension(BaseModel):
    """One grouping dimension of a screen's summary (aggregate) view."""

    model_config = ConfigDict(extra="ignore")

    column: str = Field(
        description="Result column to group by.",
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )
    bucket: Literal["day", "month", "year"] | None = Field(
        default=None,
        description=(
            "Bucket a date/timestamp column to this granularity before grouping (e.g. ``day`` "
            "rolls every change on a day into one parent row). Blank = group by the raw value."
        ),
    )


class ScreenSummary(BaseModel):
    """A server-aggregated summary view for a screen — parent rows are
    ``GROUP BY <dimensions>`` with a ``COUNT(*)``; expanding a parent lazily loads
    the underlying detail rows (the screen's normal read query, filtered to that
    group). Counts come from the database over the whole set, not the row-capped
    grid, so they're accurate. Replaces materialised rollup tables.
    """

    model_config = ConfigDict(extra="ignore")

    dimensions: list[ScreenSummaryDimension] = Field(
        default_factory=list,
        description="Columns the summary groups by, in display order (left → right).",
    )
    count_label: str = Field(
        default="Count",
        description="Header for the COUNT(*) column on the summary rows.",
        json_schema_extra={"x_placeholder": "e.g. # Changes"},
    )

    @model_validator(mode="after")
    def _check(self) -> "ScreenSummary":
        if not self.dimensions:
            raise ValueError("summary: needs at least one dimension")
        seen: set[str] = set()
        for d in self.dimensions:
            key = d.column.upper()
            if key in seen:
                raise ValueError(f"summary: duplicate dimension column {d.column!r}")
            seen.add(key)
        return self


class Screen(BaseModel):
    """A screen — list + dialog. Keyed by ``id`` within the app's screens map."""

    # ``extra = "ignore"`` (not "forbid") so a screens.toml written before Phase 3 still loads.
    # Removed legacy keys (``audit: bool``, ``max_rows`` was never on Screen, etc. — and the
    # whole legacy field shape from before Phase 2) are silently dropped on parse; operators
    # re-migrate at their pace via ``liberty-migrate screen`` to repopulate ``audit_table``,
    # ``max_rows``, ``key_columns``, and the per-screen column hints.
    model_config = ConfigDict(extra="ignore")

    id: str = Field(description="Stable screen id within the app (e.g. ``security_users``, ``F0005``).")
    label: str | None = Field(default=None, description="Short label shown in the menu / list.")
    description: str | None = Field(default=None, description="Longer description shown as the page title.")
    l: dict[str, str] = Field(default_factory=dict, title="Label translations", description="The label per language (the tab, the list of screens).", json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"})
    description_l: dict[str, str] = Field(default_factory=dict, title="Description translations", description="The description per language (the page's heading).", json_schema_extra={"x_group": "Translations", "x_key_enum_ref": "SUPPORTED_LANGUAGES"})
    connector: str | None = Field(
        default=None,
        description="Connector the read / write queries live on. Blank → the app's own connector.",
    )
    read_query: str = Field(description="The list / read query name (returns the rows shown in the table).")
    update_query: str | None = Field(default=None, description="Writable query for edits — usually ``<base>_put``.")
    insert_query: str | None = Field(default=None, description="Writable query for inserts — usually ``<base>_post``.")
    delete_query: str | None = Field(default=None, description="Writable query for deletes — usually ``<base>_delete``.")
    save_connector: str | None = Field(
        default=None,
        description=(
            "The connector the update / insert / delete names above belong to, when it is not the "
            "screen's: a screen READ by a query saves through the endpoints of an API connector "
            "(a JD Edwards form, so JDE's own rules apply) — the same idea as a column group's own "
            "connector. An endpoint's variable takes the value of the column of its name, else of the "
            "column carrying that dictionary item (``ALPH`` ← ``ABALPH``). Blank = the screen's connector."
        ),
    )
    columns: list[ColumnHint] = Field(
        default_factory=list,
        json_schema_extra={"x_group": "Columns"},
        description=(
            "The columns on this screen — display title, format, filtering, edit rules. Drives "
            "both the grid view and the dialog form. Add one entry per column the read query "
            "returns that needs explicit configuration; columns not listed here keep the query's "
            "discovered name and the dictionary's defaults."
        ),
    )
    column_groups: list[ColumnGroup] = Field(
        default_factory=list,
        json_schema_extra={"x_group": "Columns"},
        description=(
            "Related 1:1 tables whose columns are edited inline on this screen and written back on "
            "Save. The read query JOINs them; a column joins a group via ``ColumnHint.group``. Use "
            "this for one-to-one related tables (a nested form/table tab is the choice for 1:N)."
        ),
    )
    auto_load: bool = Field(default=False, description="Run the read query as soon as the screen opens, with no Run click.")
    top_bar: list[str] = Field(
        default_factory=list,
        description=(
            "What sits at the TOP of the screen, on the line of the period, in this order: parameters of the read "
            "query or endpoint (a direction, a yes / no choice) and filter columns — the few choices a reader makes "
            "first, apart from the filter panel. A parameter named like a dictionary entry takes its label, its "
            "list (ENUM, LOOKUP) or its yes / no box (BOOLEAN) from it, in the reader's language. A choice made "
            "there re-reads the list at once on a screen that loads by itself."
        ),
    )
    period_columns: list[str] = Field(
        default_factory=list,
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
        description=(
            "Date columns the screen's PERIOD applies to — shown as one period picker at the top of the screen, above "
            "the filters (presets, calendar), instead of one period per column in the filter panel. With several "
            "columns the picker offers which date the period is on (archived on / document date); the first is the "
            "default. Each must be a date column flagged ``filter``; the period it opens on is that column's "
            "``filter_period``. Empty: no period bar."
        ),
    )
    audit_table: str | None = Field(
        default=None,
        description=(
            "Mirror every successful write on this screen into this audit table — convention is "
            "``AUD_<TABLE>``. Each row gets three extra columns: AUD_ACTION (INSERT/UPDATE/DELETE), "
            "AUD_USER (the caller's username), AUD_DATE (server timestamp). Blank = no auditing. "
            "Name the table so several screens can share one (e.g. all security screens → ``AUD_SECURITY``)."
        ),
        json_schema_extra={"x_placeholder": "e.g. AUD_USERS — leave blank to disable"},
    )
    change_tracked: bool = Field(
        default=False,
        description=(
            "Capture every successful write on this screen into the application's current change "
            "package (Liberty Next → Deploy → Changes) so it can be reviewed and promoted to another "
            "environment. The natural key comes from this screen's ``key_columns``; the pre-image "
            "from the write's ``:_ORIGINAL`` binds drives drift detection on promotion. Off = not "
            "packaged. Requires ``[changesets] enabled``."
        ),
    )
    change_entity: str | None = Field(
        default=None,
        description=(
            "Logical label for what this screen edits (e.g. ``user`` / ``role`` / ``relationship`` "
            "/ ``security``), used to group changes in the package view. Blank → grouped under the "
            "screen id. Only meaningful when ``change_tracked`` is on."
        ),
        json_schema_extra={"x_placeholder": "e.g. user, role, security"},
    )
    post_apply: list[str] = Field(
        default_factory=list,
        json_schema_extra={"x_enum_ref": "POST_APPLY_STEPS"},
        description=(
            "Run-once post-apply step ids (from ``[changesets] post_apply``) this screen's changes "
            "require after promotion — e.g. a security screen selects the ``remerge`` step. On export, "
            "a package carries the UNION of the steps of the screens that contributed to it, so an "
            "unrelated change (a UDC record) doesn't trigger another screen's remerge. Only meaningful "
            "when ``change_tracked`` is on."
        ),
    )
    refresh_seconds: int | None = Field(
        default=None, ge=5, le=3600,
        description=(
            "Read the list again every so many seconds while it is shown (a scheduler, a queue, a monitor); a Live "
            "switch beside the row count stops it. Blank: read on demand only."
        ),
    )
    max_rows: int | None = Field(
        default=None,
        description="Cap how many rows this screen's read query returns. Blank = use the connector's / pool's default.",
    )
    page_size: int | None = Field(
        default=None, ge=1,
        description="Rows per page in this screen's grid. Blank = the app's default ([app] default_page_size); a saved view's own page size still wins.",
    )
    key_columns: list[str] = Field(
        default_factory=list,
        description=(
            "Result columns that uniquely identify a row — also derivable per-column by ticking "
            "``key`` on the column hint (the visual designer's Columns tab uses that). When this "
            "list is empty, the runtime falls back to the column hints whose ``key`` is true. "
            "Set this explicitly only when you want to override the column-derived list. "
            # FOOTGUN: this is the LEGACY/override field and is empty on every screen whose key is
            # set the modern per-column way (the UI no longer exposes it). Runtime code that needs
            # the row key MUST call ``effective_key_columns()`` — reading this attribute directly
            # silently sees [] and breaks (e.g. change-capture once recorded no natural key here).
        ),
    )
    editable: bool = Field(default=True, description="Allow inline grid editing on this screen.")
    editable_when: list[FieldCondition] = Field(
        default_factory=list,
        description=(
            "Row-level read-only rule: an existing row can be changed or deleted only while every "
            "rule holds on its values (AND) — e.g. ``{field = \"PERIOD_STATUS\", value = [\"open\", "
            "\"validated\"]}`` keeps closed periods' rows read-only. The grid, the dialog and the "
            "server all enforce it (a write whose original row fails the rule is refused with 409). "
            "Inserts are not concerned. Empty: every row is editable."
        ),
    )
    uploadable: bool = Field(default=False, description="Show the Excel / CSV import button on this screen.")
    read_only: bool = Field(
        default=False,
        description=(
            "Make the whole screen view-only. The runtime hides every mutating control: the "
            "dialog's Save / Delete / Duplicate buttons, the grid's Add / Delete-selected and "
            "inline editing, paste and Excel import, and the same controls in nested-table "
            "editors. Stronger than ``disable_add`` (which only blocks inserts) — nothing on the "
            "screen can write. Server-side permissions still apply independently. Use for "
            "reference / audit screens that should never be edited from the UI."
        ),
    )
    disable_add: bool = Field(
        default=False,
        description=(
            "Prevent creating NEW records on this screen, even when ``insert_query`` is set "
            "(edit / delete of existing rows stays allowed). Hides the Add button and the "
            "dialog's Add entry, and disables add-row / duplicate-row / paste / import in the "
            "grid bulk-editor — every path that would insert a record. Use for a screen that "
            "edits a fixed set of rows (e.g. a reference table seeded elsewhere)."
        ),
    )
    initial_group_by: list[str] = Field(
        default_factory=list,
        description=(
            "Default tanstack-table grouping — column name(s) the grid groups by on first "
            "open (operators can still ungroup / regroup from the Group control). One name "
            "groups by that single column; multiple names nest groups in order. Example: "
            "``[\"CLA_MODULE\"]`` on the last_refresh screen → audit rows fold under their "
            "module (DATABASE / SECURITY / LICENSE / …) so an operator sees per-module "
            "refresh status at a glance instead of a flat row dump."
        ),
        json_schema_extra={"x_enum_ref": "SCREEN_COLUMNS"},
    )
    views: list[ScreenView] = Field(
        default_factory=list,
        json_schema_extra={"x_group": "Views"},
        description=(
            "Named shared grid views (grid formats) for this screen — each a saved set of visible "
            "columns, sort, grouping and page size, available to ALL users from the grid's view "
            "picker. Mark one ``default`` to set the layout the grid opens with. Users layer their "
            "own per-user views on top (saved to the database, not here)."
        ),
    )
    views_switch: bool = Field(
        default=False,
        json_schema_extra={"x_group": "Views"},
        description=(
            "Offer the shared views as a switch above the grid, one click each (Events / By invoice, Steps / Flat), "
            "besides the Views menu — for a screen whose views are ways of reading the list."
        ),
    )
    view_from: str | None = Field(
        default=None,
        json_schema_extra={"x_enum_ref": "PLUGIN_CALLABLES"},
        description=(
            "An application's function (``module:function``) that gives the grid its default view when the screen "
            "opens — the columns shown and their order, their titles, widths, sort and row cap as the application is "
            "set up (``liberty.screens.app_hooks``). It takes the place of the default shared view; a user's own view "
            "still wins. Blank: the screen's own views."
        ),
    )
    rights_from: str | None = Field(
        default=None,
        json_schema_extra={"x_enum_ref": "PLUGIN_CALLABLES"},
        description=(
            "An application's function (``module:function``) answering the rights the signed-in user holds in that "
            "application (``{rights: [...]}``): an action with a ``right``, and adding / changing / deleting with "
            "``add_right`` / ``edit_right`` / ``delete_right``, are offered only when granted. Asked again after a minute."
        ),
    )
    add_right: str | None = Field(default=None, description="The right (from ``rights_from``) needed to add a record here. Blank: none.")
    edit_right: str | None = Field(default=None, description="The right (from ``rights_from``) needed to change a record here. Blank: none.")
    delete_right: str | None = Field(default=None, description="The right (from ``rights_from``) needed to delete a record here. Blank: none.")
    facets: ScreenFacets | None = Field(
        default=None,
        description="Counted groups above the list: the values of one filter column as chips with their counts, which filter the list.",
    )
    side: ScreenSide | None = Field(
        default=None,
        description="A list beside the rows: the values of one filter column in groups, each with its count and a note; a click lists the rows holding it.",
    )
    summary: ScreenSummary | None = Field(
        default=None,
        json_schema_extra={"x_group": "Summary"},
        description=(
            "Server-aggregated summary view — when set, the screen gains a Summary toggle that "
            "shows one parent row per ``GROUP BY <dimensions>`` with a COUNT(*), and a chevron that "
            "lazily loads the underlying rows on expand. Counts are computed in the database over "
            "the whole result, so they're accurate even when the grid caps rows. Use it instead of "
            "a materialised rollup table."
        ),
    )
    value_diff: ScreenValueDiff | None = Field(
        default=None,
        json_schema_extra={"x_group": "Summary"},
        description=(
            "Row-level value diff — when set, each row gains a chevron whose panel parses the named "
            "SQL column (a DML redo statement) in flight into field-level BEFORE / AFTER values. "
            "Lets operators inspect what a change touched without a separate values table (so that "
            "table can be purged and the detail is still reconstructable from the statement)."
        ),
    )
    rows: ScreenRows | None = Field(
        default=None,
        description="Show the rows as a grouped list with icon buttons (the nomaflow jobs page's look). The screen then opens on this view.",
    )
    reader: ScreenReader | None = Field(
        default=None,
        description="Read the rows as cards and a page rather than as a grid: chips, a grouped list, the picked record laid out. The screen then opens on this view.",
    )
    editor: ScreenEditorView | None = Field(
        default=None,
        description="Edit the records beside their list (Liberty's editors' way): cards on the left, the picked record's form on the right. The screen then opens on this view.",
    )
    single_record: bool = Field(
        default=False,
        description="The screen holds one record (a setting): it opens on that record's form, saved in place — no list, no grid toolbar.",
    )
    treeview: ScreenTreeview | None = Field(
        default=None,
        description=(
            "Parent / child hierarchy — when set, the TableView gains a Tree view toggle "
            "alongside Table / Chart. The runtime walks rows via ``parent`` → ``child`` "
            "edges to build a recursive node tree; rows with an unresolvable parent become "
            "roots. Use for screens like ``security_menus`` (menu_parent_id → menu_child_id) "
            "where the natural shape is a tree, not a flat list. See :class:`ScreenTreeview`."
        ),
    )
    chart_id: str | None = Field(
        default=None,
        description=(
            "Saved chart that pre-fills the Chart view tab when this screen opens. Operators "
            "save charts from the TableView's Chart toggle (the floppy icon writes to "
            "``charts.toml``); pointing a screen at one of those ids means the Chart toggle "
            "renders with the saved spec instead of the empty default + a localStorage seed. "
            "Blank = no default chart (the grid keeps the one the user last drew in this browser). "
            "Must name an existing chart."
        ),
        json_schema_extra={"x_enum_ref": "CHART_IDS"},
    )
    export: WorkbookExport | None = Field(
        default=None,
        description=(
            "Excel export by workbook and sheet: one file per group (a department), one sheet per "
            "sub-group (an application). When set, the grid gains an ``Export workbooks`` button "
            "that downloads one xlsx, or a .zip of several. Blank hides the button."
        ),
    )
    dialog: ScreenDialog | None = Field(default=None, description="Form for adding / editing a row — optional.")
    actions: list[Action] = Field(
        default_factory=list,
        description=(
            "Toolbar buttons on the screen (above the table) — each fires its action list when "
            "clicked, with NO row context (a toolbar button is not tied to a row; a prompt step "
            "collects its inputs). For an action on a row, use ``row_menu``. Common pattern: a "
            "``run_query`` to run a report, then ``refresh`` to reload the grid."
        ),
    )
    selection_actions: list[Action] = Field(
        default_factory=list,
        description=(
            "Actions on SEVERAL rows: with one of these the grid shows a box to tick on each row, and a button per "
            "action once rows are ticked — its count is the ticked rows it applies to (its ``visible_when``; the "
            "others are left out). The action runs ONCE: its steps read ``SELECTION.keys`` (the rows' key columns, as "
            "JSON), ``SELECTION.rows`` (the rows themselves, for a loop) and ``SELECTION.count``."
        ),
    )
    row_menu: list[Action] = Field(
        default_factory=list,
        description="Right-click menu entries on a row — the same action shape as the toolbar's.",
    )
    # ── row-level lifecycle hooks ──────────────────────────────────────────────────────────
    # Fire after a row is mutated — whether via dialog Save (insert/update mode) or via inline
    # batch edit (the grid's Save button). v2's port of v1's ``ly_evt_cpt`` FormsTable events
    # (evt 2 = row insert, evt 3 = row delete). The hooks are screen-level (not dialog-level)
    # because the same mutation can happen from either path; this single hook fires for both.
    # ParamBinds resolve against the *new row's* values for on_insert / on_update, or the
    # *deleted row's* values for on_delete.
    on_insert: list[Action] = Field(
        default_factory=list,
        description="Runs after a row is inserted — via dialog Save in add mode, or via the inline grid's Save.",
    )
    on_update: list[Action] = Field(
        default_factory=list,
        description="Runs after a row is updated — via dialog Save in edit mode, or via the inline grid's Save.",
    )
    on_delete: list[Action] = Field(
        default_factory=list,
        description="Runs after a row is deleted — via the dialog's Delete button, or via the inline grid.",
    )
    on_duplicate: list[Action] = Field(
        default_factory=list,
        description=(
            "Runs when a row is DUPLICATED (the dialog's Duplicate button → Save), instead of "
            "on_insert. The firing context exposes the SOURCE record under ``SOURCE_<col>`` keys "
            "(the new row drops the key) so actions can copy related-table rows — e.g. duplicate a "
            "user's role relationships / menu filtering from the original to the new user."
        ),
    )
    # Row-click → sibling-screen dialog. v2's port of v1's "FormsDialog inside a ly_ctxmenus"
    # pattern: a screen that itself has no ``tbl_frm_id`` but whose context menu carried a single
    # FormsDialog entry (the conventional "Display Properties" / "Edit details" action). The
    # migrator promotes that entry to a row-click target — the row's PK columns bind into the
    # named screen's read_query, the resulting row opens in that screen's dialog as a modal.
    # The redundant ctx-menu entry is dropped in the same migration step. Set together: id, the
    # optional connector override (blank → parent screen's), and the bind list (parent-row column
    # → target read-query :param).
    row_click_screen: str | None = Field(
        default=None,
        description=(
            "ID of a sibling screen to open as a row-click dialog when *this* screen has "
            "no own ``dialog``. The target screen's read_query is fetched narrowed by "
            "``row_click_binds``, then opened in its dialog as a modal."
        ),
    )
    row_click_connector: str | None = Field(
        default=None,
        description="Connector hosting the target screen; blank → this screen's effective connector.",
    )
    row_click_binds: ParamBinds = Field(
        default_factory=list,
        description=(
            "Bind the clicked row's columns into the target screen's read_query. ``source`` reads "
            "a column on this screen's row; ``value`` is a literal. Same shape as field / action / "
            "row-menu binds."
        ),
    )
    # Row-click → SPA route. The escape hatch for screens that drill into a hand-written React
    # page rather than another Screen dialog — needed when the destination shows things SQL can't
    # easily render (live-streamed logs, custom charts, multi-source merges). The template uses
    # ``{column_name}`` placeholders that resolve against the clicked row; values are URL-encoded
    # so columns with ``/`` or ``?`` don't break the route. Wins over ``row_click_screen`` when
    # both are set, since the operator opting into a route is the more specific intent.
    #
    # The first concrete use is ``screens.nomaflow.runs`` → ``/nomaflow/runs/{id}`` (React
    # ``RunDetail.tsx``), which polls live log lines from the in-memory ring buffer — something
    # a SQL-backed Logs screen can't do (``nomaflow_run_logs`` is one TEXT blob written once at
    # run finalize, so live tailing only works through the API, not via a query).
    row_click_route: str | None = Field(
        default=None,
        description=(
            "SPA route opened on row click instead of a sibling-screen dialog. Use "
            "``{column_name}`` placeholders to interpolate the clicked row's columns "
            "(URL-encoded). Example: ``/nomaflow/runs/{id}``. Wins over ``row_click_screen``."
        ),
    )
    row_click_route_when: list[FieldCondition] = Field(
        default_factory=list,
        description=(
            "The page opens only for a row where every rule holds (AND) — e.g. ``{field = \"HAS_INVOICE\", "
            "value = \"Y\"}``; any other row opens the screen's own record (its dialog) instead. Empty: every row "
            "opens the page."
        ),
    )

    # ── upgrade-safety flag ────────────────────────────────────────────────────────────────
    # When true, this screen survives an ``overwrite`` import (POST /admin/import-package
    # strategy=overwrite). Customers tick this on screens they've forked or hand-edited so
    # a vendor-shipped package can't clobber their customisation. The base version is still
    # imported under its own id; this protects the operator's local fork. See the long
    # comment in liberty/web/package_import.py for the apply semantics. Default False —
    # operators opt in.
    override: bool = Field(
        default=False,
        description=(
            "Mark this screen as a customer customisation that an upgrade-package import "
            "should NOT overwrite. Use after cloning the vendor's base screen + editing — "
            "subsequent imports of the same package leave this fork alone. Doesn't affect "
            "the runtime; only the import-package endpoint reads it."
        ),
    )

    @model_validator(mode="after")
    def _check(self) -> Screen:
        # Dialog tab ids must be unique within the dialog.
        if self.dialog:
            seen: set[str] = set()
            for tab in self.dialog.tabs:
                if tab.id in seen:
                    raise ValueError(f"screen {self.id!r}: duplicate dialog tab id {tab.id!r}")
                seen.add(tab.id)
        # row_click_route placeholders must reference real columns on this screen — catch the
        # typo at config-load time instead of at the user's first click (silent no-op route).
        if self.row_click_route:
            import re
            placeholders = set(re.findall(r"\{([^{}]+)\}", self.row_click_route))
            if placeholders:
                known = {c.name for c in self.columns}
                missing = placeholders - known
                if missing:
                    raise ValueError(
                        f"screen {self.id!r}: row_click_route references unknown column(s) "
                        f"{sorted(missing)!r} — known: {sorted(known)!r}"
                    )
        # A column's ``drill`` names one of this screen's row-menu actions (a link-style cell).
        drilled = [c for c in self.columns if getattr(c, "drill", None)]
        if drilled:
            ids = {a.id for a in self.row_menu}
            for c in drilled:
                if c.drill not in ids:
                    raise ValueError(
                        f"screen {self.id!r}: column {c.name!r} drills to unknown row-menu action {c.drill!r} — known: {sorted(ids)!r}"
                    )
        # Shared view names must be unique, and at most one may be the default.
        if self.views:
            seen_v: set[str] = set()
            defaults = 0
            for v in self.views:
                if v.name in seen_v:
                    raise ValueError(f"screen {self.id!r}: duplicate view name {v.name!r}")
                seen_v.add(v.name)
                defaults += 1 if v.default else 0
            if defaults > 1:
                raise ValueError(
                    f"screen {self.id!r}: {defaults} views set ``default`` — only one may be the default",
                )
        return self

    def is_row_editable(self, values: Mapping[str, Any]) -> bool | None:
        """Whether a row with these values may be changed under ``editable_when`` — ``True`` with no
        rules; ``None`` when a rule's field is not among *values* (the caller decides; the write
        path refuses, since it cannot verify). Keys match case-insensitively, values are compared
        trimmed (JDE pads codes)."""
        if not self.editable_when:
            return True
        lower = {str(k).lower(): v for k, v in values.items()}
        for rule in self.editable_when:
            if rule.field.lower() not in lower:
                return None
            live = lower[rule.field.lower()]
            live_s = "" if live is None else str(live).strip()
            allowed = rule.value if isinstance(rule.value, list) else [rule.value]
            if live_s not in {str(v).strip() for v in allowed}:
                return False
        return True

    def write_connector(self, app: str) -> str:
        """The connector the screen's update / insert / delete names belong to: ``save_connector``,
        else the screen's own (``connector``, else the application's)."""
        return self.save_connector or self.connector or app

    def effective_key_columns(self) -> list[str]:
        """The row-identifying columns for this screen. Returns ``key_columns`` when set,
        else the names of every column hint with ``key=True`` (in column-hint order). The
        visual designer's Columns tab is where operators flip ``key`` per column; the General
        tab's ``key_columns`` field stays as an explicit override for less-common cases."""
        if self.key_columns:
            return list(self.key_columns)
        return [c.name for c in self.columns if c.key]


class ScreensFile(BaseModel):
    """The top-level shape of ``screens.toml``. One ``[screens.<app>]`` per app, then one
    ``[screens.<app>.<screen_id>]`` per screen — flat dict-of-dict, keyed by id at both
    levels (matches how ``menus.toml`` is laid out)."""

    model_config = ConfigDict(extra="forbid")

    screens: dict[str, dict[str, Screen]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check(self) -> ScreensFile:
        for app, screens in self.screens.items():
            for sid, screen in screens.items():
                # Pydantic sets the dict key as ``id`` automatically when we ``model_validate`` —
                # but operators editing the file by hand can mis-key one. Mismatched id is
                # confusing later; force the convention now.
                if screen.id and screen.id != sid:
                    raise ValueError(
                        f"screen {app!r}/{sid!r}: ``id`` field is {screen.id!r}, must match its key",
                    )
        return self


def parse_screens(data: dict[str, Any]) -> ScreensFile:
    """Validate a raw TOML dict into a :class:`ScreensFile`. Each inner screen's ``id`` is
    auto-set from its key when missing (most TOML by-hand authors won't repeat it). Each
    dialog tab missing the ``type`` discriminator defaults to ``"form"`` so screens.toml
    files written before the nested-tab variants were added keep validating."""
    apps = data.get("screens") or {}
    for _app_name, screens in apps.items():
        if not isinstance(screens, dict):
            continue
        for sid, screen in screens.items():
            if not isinstance(screen, dict):
                continue
            # Inject `id` from the dict key when an entry omits it — the validator above then
            # enforces that an explicit `id` matches its key.
            if not screen.get("id"):
                screen["id"] = sid
            # Default tab kind = "form" for backward compat with the pre-nested-tab schema —
            # everything before this commit was a flat field grid, and TOML by-hand authors
            # routinely omit defaults. Pydantic's discriminated-union resolver needs the key
            # to be present to pick a branch. **Variant-specific keys also infer the kind**:
            # a tab carrying ``screen`` → nested_table; one carrying ``form_screen`` → nested_form
            # (both are reference-only — the two screen-reference keys stay unambiguous). This is the
            # safety net for the PUT round-trip via /admin/config/screens/parsed — the GET strips the
            # Literal discriminator (it matches its default and exclude_defaults drops it), so without
            # this inference a saved nested tab would re-validate as FormTab and reject its extra keys.
            dialog = screen.get("dialog")
            if isinstance(dialog, dict):
                tabs = dialog.get("tabs")
                if isinstance(tabs, list):
                    for tab in tabs:
                        if isinstance(tab, dict) and not tab.get("type"):
                            if isinstance(tab.get("screen"), str):
                                tab["type"] = "nested_table"
                            elif isinstance(tab.get("form_screen"), str):
                                tab["type"] = "nested_form"
                            else:
                                tab["type"] = "form"
    return ScreensFile.model_validate(data)


def load_screens(path: Path | str) -> ScreensFile:
    """Load and validate ``screens.toml``. A missing file yields an empty screens set."""
    path = Path(path)
    if not path.exists():
        return ScreensFile()
    with path.open("rb") as fh:
        return parse_screens(tomllib.load(fh))
