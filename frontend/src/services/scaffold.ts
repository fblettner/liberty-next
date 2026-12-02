// The payload of POST /admin/assistant/scaffold — a connector table with its four statements, a screen on it with its
// record form, its menu entry — built the same way by the Screen Assistant (pages/ScreenAssistant) and by Liberty → New
// application (services/newApplication.ts). The statements come from the CRUD generator every wizard shares
// (common/sqlBuild.ts). No React here.
import { buildCrudSql } from '../common/sqlBuild'

export interface ScaffoldTable {
  name: string
  label?: string
  get_sql: string
  put_sql?: string
  post_sql?: string
  delete_sql?: string
  /** the table's columns when the application owns it (TableDef.structure: created and widened by the framework) */
  structure?: unknown
}

/** A connector table: its read as given, its insert over *columns*, its change and delete found by *keys* (none without
 *  a key). *tokens*: columns written with a server-resolved value instead of their bind (an audit stamp). */
export function scaffoldTable(o: {
  name: string; label?: string; schema: string | null; table: string; readSql: string
  columns: string[]; keys: string[]; tokens?: Record<string, string>; structure?: unknown
}): ScaffoldTable {
  const crud = (kind: 'put' | 'post' | 'delete') =>
    buildCrudSql({ crud: kind, schema: o.schema, table: o.table, selectCols: o.columns, keyCols: o.keys, tokens: o.tokens }) || undefined
  return {
    name: o.name, label: o.label || undefined,
    get_sql: o.readSql,
    put_sql: o.keys.length ? crud('put') : undefined,
    post_sql: o.columns.length ? crud('post') : undefined,
    delete_sql: o.keys.length ? crud('delete') : undefined,
    ...(o.structure ? { structure: o.structure } : {}),
  }
}

export interface ScreenColumn { name: string; dd?: string; key?: boolean; required?: boolean }
export interface FormTab { id: string; label: string; l?: Record<string, string>; fields: string[] }
export interface GridView { name: string; default: boolean; columns: string[] }

const withL = (l: Record<string, string> | undefined) => (l && Object.keys(l).length ? { l } : {})

/** A screen: on a table scaffolded with it (`{ table, insert, update }` — its `<table>_get` read, and its writes when
 *  it has them), or on a query that exists (`{ query }`: read only). A tab without a field is left out; with none, the
 *  screen has no record form — read only. */
export function scaffoldScreen(o: {
  id: string; label: string; l?: Record<string, string>; connector: string
  source: { query: string } | { table: string; insert: boolean; update: boolean }
  columns: ScreenColumn[]; view?: GridView | null; tabs?: FormTab[]; dialogTitle?: string
}): Record<string, unknown> {
  const tabs = (o.tabs ?? []).filter((tb) => tb.fields.length)
    .map((tb) => ({ id: tb.id, label: tb.label, ...withL(tb.l), type: 'form', fields: tb.fields.map((name) => ({ name })) }))
  const dialog = tabs.length ? { dialog: { title: o.dialogTitle || o.label, tabs } } : {}
  const view = o.view ? { views: [o.view] } : {}
  if ('query' in o.source) {
    return { id: o.id, label: o.label, ...withL(o.l), connector: o.connector, read_query: o.source.query, read_only: true, auto_load: true,
      columns: o.columns, ...view, ...dialog }
  }
  const t = o.source.table
  return {
    id: o.id, label: o.label, ...withL(o.l), connector: o.connector,
    read_query: `${t}_get`, auto_load: true,
    ...(tabs.length ? {} : { read_only: true }),
    ...(o.source.insert ? { insert_query: `${t}_post` } : {}),
    ...(o.source.update ? { update_query: `${t}_put`, delete_query: `${t}_delete` } : {}),
    columns: o.columns, ...view, ...dialog,
  }
}

export interface ScaffoldMenu { app: string; id: string; label: string; l?: Record<string, string>; icon?: string; parent?: string; target: string; connector: string }

/** A menu entry opening the screen *target* (blank icon / parent left out). */
export function scaffoldMenu(o: { app: string; id: string; label: string; l?: Record<string, string>; icon?: string; parent?: string; target: string; connector: string }): ScaffoldMenu {
  return { app: o.app, id: o.id, label: o.label, ...withL(o.l), icon: o.icon || undefined, parent: o.parent || undefined, target: o.target, connector: o.connector }
}
