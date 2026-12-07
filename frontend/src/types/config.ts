// Shapes of the structured-config admin endpoints (liberty/web/admin.py — the Phase-7 builders).
import type { FrameworkEnums, JsonSchema } from '../common/SchemaForm'

/** GET /admin/config/schema — JSON Schema of the config models the builder forms render from
 *  (`sql` / `api` carry their own `$defs` for QueryDef / ColumnHint / ParamDef / EndpointDef),
 *  plus `framework_enums` — v2's port of v1's `ly_enum`-for-the-framework registry, threaded into
 *  the form via FrameworkEnumsContext so fields with `x_enum_ref` render as themed dropdowns. */
export interface ConfigSchemas {
  pool: JsonSchema
  sql: JsonSchema
  api: JsonSchema
  dictionary: JsonSchema
  menus: JsonSchema
  screens: JsonSchema
  charts: JsonSchema
  dashboards: JsonSchema
  framework_enums: FrameworkEnums
}

/** GET /admin/config/pools — the current `[pools.*]` as `{name: PoolConfig dict}`. */
export interface PoolsDoc {
  path: string
  pools: Record<string, Record<string, unknown>>
}

/** GET /admin/config/connectors/parsed — the current `[connectors.*]` (default-valued keys dropped). */
export interface ConnectorsDoc {
  path: string
  connectors: Record<string, Record<string, unknown>>
  /** Connector names the framework gates regardless of their on-disk `licensed` flag —
   *  the editor uses this to lock the License checkbox so it can't be turned off. */
  always_licensed?: string[]
}

/** One section of the shared dictionary (top-level OR nested under `connectors.<name>`). */
export interface DictionarySection {
  entries?: Record<string, Record<string, unknown>>
  enums?: Record<string, Record<string, unknown>>
  lookups?: Record<string, Record<string, unknown>>
  /** v1's `ly_sequence` → first-class registry section. Each entry: ``{description?, connector?,
   *  query, params?}``. Dictionary entries with ``rules = "SEQUENCE"`` / ``"NN"`` carry the
   *  sequence id (a key into this map) in ``rules_values``; the SQL connector resolves it at
   *  INSERT time. */
  sequences?: Record<string, Record<string, unknown>>
}

/** GET /admin/config/dictionary/parsed — the current `dictionary.toml`, default keys dropped.
 *  `framework_enums` is top-level only (no per-connector overlay) — it overrides the bundled
 *  framework registry that drives the builder dropdowns. */
export interface DictionaryDoc {
  path: string
  dictionary: DictionarySection & {
    default_language?: string
    connectors?: Record<string, DictionarySection>
    framework_enums?: Record<string, Record<string, unknown>>
  }
}

/** Which kind of dictionary record the builder is editing. `framework_enums` is the operator
 *  override for the bundled `liberty/framework_enums.py` registry — shared scope only.
 *  `sequences` is v2's port of v1's `ly_sequence` (a named "next number" source). */
export type DictionaryKind = 'entries' | 'enums' | 'lookups' | 'sequences' | 'framework_enums'

/** One flat menu item — matches `liberty/menus/config.py::MenuItem` on the wire. Folders have
 *  no `type`; leaves carry `type` + `target`. The tree builder reconstructs the hierarchy from
 *  `parent`. `params` and `roles` round-trip as-is but are rarely set in the builder. */
export interface MenuItem {
  id: string
  parent?: string | null
  label: string
  l?: Record<string, string>
  icon?: string
  type?: 'screen' | 'query' | 'endpoint' | 'dashboard' | 'page' | 'job'
  connector?: string
  target?: string
  params?: Record<string, unknown>
  period?: string
  roles?: string[]
}

/** One `[menus.<app>]` block. ``show_in_switcher`` + ``home`` live on the connector
 *  (`[connectors.<app>]`), not here. */
export interface AppMenu {
  label?: string
  /** the name in the other languages ({fr: "…"}) */
  l?: Record<string, string>
  /** where the application sits in the switcher (lower first) and the heading it sits under */
  order?: number
  group?: string
  group_l?: Record<string, string>
  items: MenuItem[]
}

/** GET /admin/config/menus/parsed. */
export interface MenusDoc {
  path: string
  menus: Record<string, AppMenu>
}

/** One `ParamBind` — v2's port of v1's `ly_dlg_filters`. Exactly one of `value` (literal) /
 *  `source` (column or form-field whose live value to bind) is set per row in practice. */
export interface ParamBind {
  param: string
  value?: string | null
  source?: string | null
}

/** One per-field condition predicate (matches `liberty/screens/config.py::FieldCondition`). */
export interface FieldCondition {
  field: string
  value: string | string[]
}

/** One field on a dialog tab — **Phase 2: layout-only**. Display metadata (``dd`` / ``label``
 *  / ``format`` / ``rules`` / ``rules_values`` / ``default`` / ``lookup_param_binds``) lives
 *  on the matching ``Screen.columns`` entry (``ColumnHint``) — single source of truth for
 *  both the grid editor and the dialog form. Matches `liberty/screens/config.py::ScreenField`. */
export interface ScreenField {
  name: string
  hidden?: boolean
  disabled?: boolean
  required?: boolean
  colspan?: number | null
  visible_when?: FieldCondition[]
  required_when?: FieldCondition[]
  disabled_when?: FieldCondition[]
}

/** One tab in a dialog. */
export interface ScreenTab {
  id: string
  label?: string | null
  l?: Record<string, string>
  cols?: number | null
  hide_on_add?: boolean
  hide_on_edit?: boolean
  fields?: ScreenField[]
}

/** One action attached to a dialog / screen / row — mirrors the Pydantic discriminated union
 *  in `liberty/screens/config.py`. Used by the SchemaForm-driven builder; the runtime types in
 *  `types/screens.ts` are equivalent. */
export type Action =
  | { id: string; label?: string | null; stop_on_error?: boolean; type: 'run_query'; connector?: string | null; query: string; param_binds?: ParamBind[] }
  | { id: string; label?: string | null; stop_on_error?: boolean; type: 'call_api'; connector: string; endpoint: string; param_binds?: ParamBind[] }
  | { id: string; label?: string | null; stop_on_error?: boolean; type: 'navigate'; to: string; connector?: string | null; param_binds?: ParamBind[] }
  | { id: string; label?: string | null; stop_on_error?: boolean; type: 'set_field'; target: string; value?: string | null; source?: string | null }
  | { id: string; label?: string | null; stop_on_error?: boolean; type: 'confirm'; message: string; confirm_label?: string | null; cancel_label?: string | null }
  | { id: string; label?: string | null; stop_on_error?: boolean; type: 'notify'; message: string; tone?: 'info' | 'ok' | 'warn' | 'error' }
  | { id: string; label?: string | null; stop_on_error?: boolean; type: 'refresh' }

/** Optional dialog body — the form shown for adding / editing a row. */
export interface ScreenDialog {
  title?: string | null
  tabs?: ScreenTab[]
  on_save?: Action[]
}

/** One ColumnHint — per-screen display metadata. Phase 2: single source of truth for grid +
 *  dialog (so editing a column's label / dd / format / rules / default / lookup_param_binds
 *  affects both surfaces, no duplication). Most fields are optional — empty hints just keep
 *  the column at its discovered defaults. */
export interface ColumnHint {
  name: string
  dd?: string | null
  label?: string | null
  hidden?: boolean
  /** Mark this column as part of the row's primary key. Drives the Excel-import update-vs-
   *  insert match and locks the column in the dialog's edit mode. Operators tick this in the
   *  Visual Designer's Columns tab — the backend's ``Screen.effective_key_columns()`` derives
   *  the runtime list from these flags (the explicit ``Screen.key_columns`` is an override). */
  key?: boolean
  filter?: boolean
  filter_from?: { source: string; column: string }[]
  visible_when?: { field: string; value: string | string[] } | { field: string; value: string | string[] }[] | null
  /** Write this column only when the condition holds (opt-in, independent of `visible_when`).
   *  Backend-enforced neutralization (blank / 0) + DD-default suppression when it doesn't hold. */
  write_when?: { field: string; value: string | string[] } | { field: string; value: string | string[] }[] | null
  width?: number | null
  wrap?: boolean
  sub?: string | null
  tone_from?: string | null
  tags?: boolean
  align?: 'left' | 'right' | 'center' | null
  format?: string | null
  /** Per-column rule override (v1's col_rules). When set, replaces the dictionary entry's rule
   *  for this column on this screen. Same kinds as DictionaryEntry.rules. */
  rules?: string | null
  /** The rule's argument — enum/lookup/sequence id, BOOLEAN true value. */
  rules_values?: string | null
  /** Pre-fill value on a new row (v1's col_default), used by the dialog in add mode. */
  default?: string | null
  /** ParamBinds for the column's lookup query when its rule resolves to LOOKUP. */
  lookup_param_binds?: ParamBind[]
}

/** One screen — collapses v1's table + dialog into a single entity. */
export interface Screen {
  id?: string
  label?: string | null
  description?: string | null
  connector?: string | null
  read_query: string
  update_query?: string | null
  insert_query?: string | null
  delete_query?: string | null
  /** Phase 2 — single source of truth for per-screen display metadata (grid + dialog share). */
  columns?: ColumnHint[]
  auto_load?: boolean
  /** Phase 3 — audit table name (string) replaces the legacy ``audit`` bool. When set,
   *  every successful write through this screen's update/insert/delete query mirrors a row
   *  into ``<audit_table>``. */
  audit_table?: string | null
  /** Phase 3 — per-screen SELECT row cap (was ``QueryDef.max_rows`` pre-Phase-3). */
  max_rows?: number | null
  page_size?: number | null
  /** Phase 3 — result columns that identify a row (was ``QueryDef.key_columns`` pre-Phase-3).
   *  Used by the Excel-import update-vs-insert match. */
  key_columns?: string[]
  editable?: boolean
  uploadable?: boolean
  dialog?: ScreenDialog | null
}

/** GET /admin/config/screens/parsed. Map of `<app>.<screen_id>` → Screen. */
export interface ScreensDoc {
  path: string
  screens: Record<string, Record<string, Screen>>
}

/** GET /admin/config/charts/parsed — nested `[charts.<scope>.<id>]`: `scope → id → chart`. Charts
 *  are scoped to their connector (the `<scope>` path key); the body mirrors
 *  `liberty/charts/config.py::ChartConfig` minus the path-derived `id`/`connector`. */
export interface ChartsDoc {
  path: string
  charts: Record<string, Record<string, Record<string, unknown>>>
}

/** GET /admin/config/dashboards/parsed — nested `[dashboards.<scope>.<id>]`: `scope → id →
 *  dashboard`. The owning connector is the `<scope>` path key; the body is a
 *  `liberty/dashboards/config.py::Dashboard` minus the path-derived `id`/`connector`. The public
 *  id (menus / URL / permissions) is the qualified `<scope>.<id>`. */
export interface ExplorerEntityBody {
  label?: string
  description?: string
  /** The label and the description per language (`l = {fr = "…"}`, `description_l`). */
  l?: Record<string, string>
  description_l?: Record<string, string>
  connector?: string
  query?: string
  table?: string
  schema?: string
  screen?: string
  params?: Record<string, unknown>
  key?: string[]
  cardinality?: 'one' | 'many'
  default_date?: string
  measures?: Record<string, string>
  hidden?: string[]
  override?: boolean
}
export interface ExplorerRelationBody { from: string; to: string; on: string[][] }
/** An analysis or a dashboard a model delivers (services/explorerShipped.ts). */
export interface ExplorerShippedBody {
  label?: string | null; description?: string | null; audience?: string | null; version?: number; definition?: Record<string, unknown>
  l?: Record<string, string>; description_l?: Record<string, string>
}
export interface ExplorerModelBody {
  label?: string
  description?: string
  /** The label and the description per language (`l = {fr = "…"}`, `description_l`). */
  l?: Record<string, string>
  description_l?: Record<string, string>
  preset?: string | null
  hub: string
  entities: Record<string, ExplorerEntityBody>
  relations?: ExplorerRelationBody[]
  override?: boolean
  /** The heading the model is listed under in the Explorer's list of models. */
  group?: string | null
  /** What the model delivers with itself (services/explorerShipped.ts). */
  analyses?: Record<string, ExplorerShippedBody>
  dashboards?: Record<string, ExplorerShippedBody>
}
/** `GET /admin/config/explorer/parsed` — the models per app: `{app: {model: body}}`. */
export interface ExplorerDoc {
  path: string
  explorer: Record<string, Record<string, ExplorerModelBody>>
}

/** `GET /admin/config/ai/parsed` — the apps' assistant material (ai.toml). */
export interface ScreenAiBody { starters?: string[]; groups?: { label: string; starters?: string[] }[] }
export interface PlaybookBody { title: string; description?: string | null; body: string }
/** A tool the app ships for the assistant: a plugin function, offered to the model as `<app>_<id>`. */
export interface AiToolBody { callable: string; description: string; permission?: string | null; writes?: boolean }
/** Starter questions under a heading: the chat shows the headings, then the picked heading's questions. */
export interface StarterGroupBody { label: string; starters?: string[] }
/** The questions of one application in one language (`l.<language>`): each list given replaces its counterpart. */
export interface AiLocaleBody { starters?: string[]; groups?: StarterGroupBody[]; screens?: Record<string, ScreenAiBody> }
export interface AppAiBody {
  starters?: string[]; groups?: StarterGroupBody[]; screens?: Record<string, ScreenAiBody>
  playbooks?: Record<string, PlaybookBody>; tools?: Record<string, AiToolBody>
  l?: Record<string, AiLocaleBody>
}
export interface AiDoc { path: string; ai: Record<string, AppAiBody> }

export interface DashboardsDoc {
  path: string
  dashboards: Record<string, Record<string, Record<string, unknown>>>
}
