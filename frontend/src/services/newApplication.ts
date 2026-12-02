// Liberty → New application: the plain logic of the page (pages/Settings/NewApplication). From what the stages hold
// (types/newApplication.ts): the names it checks, the problems that stop Create, the calls Create makes in order and the
// body of each — every one a route that already exists (create-database, tables/apply, assistant/scaffold) but
// the application's base (POST /admin/applications/new). A table started from a file: its columns guessed from
// the header and a few rows. No React here.
import { databaseNameProblem } from './newDatabase'
import { cleanColumn, type ColumnDef, type ColumnType, type TableStructure } from './tableStructure'
import { buildCrudSql } from '../common/sqlBuild'
import { scaffoldMenu, scaffoldScreen, scaffoldTable, type ScreenColumn } from './scaffold'
import type { Localized } from './localized'
import type {
  AppColumn, AppDatabase, AppTable, DraftProblem, KnownNames, NewAppDraft, PlanStep, StageId, TableSource,
} from '../types/newApplication'

/** An application's id: its connector, its menu, its permissions (`menu:<app>:*`) are named by it. */
export const APP_ID = /^[a-z][a-z0-9_]{0,62}$/
/** A table or a column the application creates: lower case, so that every database names it the same. */
const NEW_NAME = /^[a-z_][a-z0-9_]{0,62}$/
/** A table read from the database: as the database names it. */
const READ_NAME = /^[A-Za-z_][A-Za-z0-9_$#]*$/

/** Words the databases keep for themselves: a table or a column of that name breaks the statements written for it. */
export const RESERVED = new Set([
  'all', 'and', 'any', 'as', 'asc', 'between', 'by', 'case', 'check', 'column', 'comment', 'constraint', 'create', 'current',
  'date', 'default', 'delete', 'desc', 'distinct', 'drop', 'else', 'end', 'exists', 'file', 'for', 'from', 'grant', 'group',
  'having', 'in', 'index', 'insert', 'into', 'is', 'join', 'key', 'level', 'like', 'limit', 'mode', 'not', 'null', 'number',
  'of', 'offset', 'on', 'option', 'or', 'order', 'primary', 'references', 'row', 'rows', 'select', 'session', 'set', 'size',
  'start', 'table', 'then', 'to', 'trigger', 'union', 'unique', 'update', 'user', 'values', 'view', 'when', 'where', 'with',
])


/** A heading of a file, a label… as a name the databases take: lower case, no accent, `_` between words. */
export function slugName(text: string, fallback = 'column'): string {
  const s = text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 60)
  if (!s) return fallback
  return /^[0-9]/.test(s) ? `c_${s}` : s
}

/** A name as words: `order_date` → `Order date`. */
export function humanize(name: string): string {
  const s = name.replace(/[_\s]+/g, ' ').trim().toLowerCase()
  return s ? s[0].toUpperCase() + s.slice(1) : name
}

/** The draft a new page starts from: a new database, on `default` when it is a PostgreSQL pool. */
export function emptyDraft(known: KnownNames, password: () => string): NewAppDraft {
  return {
    app: '', label: '',
    database: {
      mode: 'new', adminPool: known.postgres.includes('default') ? 'default' : known.postgres[0] ?? '',
      database: '', owner: '', password: password(), reader: false, readerName: '', readerPassword: password(),
      pool: '', createMissing: false, poolName: '', poolConfig: { url: '' },
    },
    tables: [], screens: {}, menu: { order: [], folders: [], folderOf: {} },
  }
}

/** The draft with its id set — and the names that follow it while nobody typed another: the new database's, the new
 *  pool's. */
export function withAppId(d: NewAppDraft, id: string): NewAppDraft {
  const follows = (v: string) => !v.trim() || v.trim() === d.app.trim()
  return {
    ...d, app: id,
    database: {
      ...d.database,
      database: follows(d.database.database) ? id : d.database.database,
      poolName: follows(d.database.poolName) ? id : d.database.poolName,
    },
  }
}

/** What a step's answer says, line by line: the server's own lines (a database's), else a translation key. */
export function resultLines(step: PlanStep, r: unknown): (string | { key: string; values?: Record<string, string | number> })[] {
  const o = (r ?? {}) as Record<string, unknown>
  switch (step.kind) {
    case 'database':
    case 'poolDatabase':
      return Array.isArray(o.steps) ? o.steps.map(String) : []
    case 'table': {
      const refused = Array.isArray(o.refused) ? o.refused.map(String) : []
      return [{ key: 'newApp.done.statements', values: { n: Array.isArray(o.statements) ? o.statements.length : 0 } }, ...refused]
    }
    case 'load':
      return [{ key: 'newApp.done.rows', values: { n: Number(o.rows ?? 0) } }]
    case 'scaffold': {
      const c = (o.created ?? {}) as Record<string, unknown>
      return [{ key: 'newApp.done.scaffold', values: {
        queries: Array.isArray(c.queries) ? c.queries.length : 0, entries: Array.isArray(c.dictionary_entries) ? c.dictionary_entries.length : 0,
        screen: typeof c.screen === 'string' ? c.screen : '—',
      } }]
    }
    default:
      return []
  }
}

/** Why *id* cannot be a new application's id — a translation key —, or null. */
export function appIdProblem(id: string, known: Pick<KnownNames, 'connectors' | 'menus'>): string | null {
  const s = id.trim()
  if (!s) return 'newApp.problem.noId'
  if (!APP_ID.test(s)) return 'newApp.problem.badId'
  if (known.connectors.includes(s) || known.menus.includes(s)) return 'newApp.problem.idTaken'
  return null
}

/** The pool the application's connector runs on. */
export function poolNameOf(d: NewAppDraft): string {
  const db = d.database
  return (db.mode === 'new' ? db.database : db.mode === 'existing' ? db.pool : db.poolName).trim()
}

/** The account the new database is owned by: the one typed, else the database's name. */
export const ownerOf = (db: AppDatabase): string => db.owner.trim() || db.database.trim()
/** The read-only account: the one typed, else `<database>_read`. */
export const readerOf = (db: AppDatabase): string => db.readerName.trim() || `${db.database.trim()}_read`

/** The tables a screen is made for, in the menu's order (a table ticked since is put at the end). */
export function menuOrder(d: NewAppDraft): AppTable[] {
  const shown = d.tables.filter((t) => d.screens[t.id] !== false)
  const at = new Map(d.menu.order.map((id, i) => [id, i]))
  return [...shown].sort((a, b) => (at.get(a.id) ?? Infinity) - (at.get(b.id) ?? Infinity))
}

/** *order* with *id* moved *delta* places (kept inside the list). */
export function moved(order: readonly string[], id: string, delta: number): string[] {
  const out = [...order]
  const i = out.indexOf(id)
  const j = Math.max(0, Math.min(out.length - 1, i + delta))
  if (i < 0 || i === j) return out
  out.splice(i, 1)
  out.splice(j, 0, id)
  return out
}

/** A folder's id from its label: not one of *taken* (the screens' and the other folders' ids — they share one menu). */
export function folderId(label: string, taken: readonly string[]): string {
  const base = slugName(label, 'folder')
  let id = base
  for (let n = 2; taken.includes(id); n += 1) id = `${base}_${n}`
  return id
}

/** The screen's id (and its menu entry's): the table's name in lower case. */
export const screenIdOf = (t: AppTable): string => t.name.trim().toLowerCase()

const nameRule = (source: TableSource) => (source === 'database' ? READ_NAME : NEW_NAME)

/** What stops Create, stage by stage. *known*: what the server holds. */
export function draftProblems(d: NewAppDraft, known: KnownNames): DraftProblem[] {
  const out: DraftProblem[] = []
  const add = (stage: StageId, key: string, values?: Record<string, string | number>) => out.push({ stage, key, values })
  const idProblem = appIdProblem(d.app, known)
  if (idProblem) add('application', idProblem, { id: d.app.trim() })
  if (!d.label.trim()) add('application', 'newApp.problem.noName')

  const db = d.database
  if (db.mode === 'new') {
    if (!db.adminPool) add('database', 'newApp.problem.noAdmin')
    const name = databaseNameProblem(db.database, known.pools)
    if (name) add('database', name)
    if (db.owner.trim() && databaseNameProblem(db.owner, [])) add('database', 'newApp.problem.badAccount', { name: db.owner })
    if (!db.password) add('database', 'newApp.problem.noPassword')
    if (db.reader) {
      if (databaseNameProblem(readerOf(db), [])) add('database', 'newApp.problem.badAccount', { name: readerOf(db) })
      else if (readerOf(db) === ownerOf(db)) add('database', 'newApp.problem.readerIsOwner')
      if (!db.readerPassword) add('database', 'newApp.problem.noPassword')
    }
  } else if (db.mode === 'existing') {
    if (!db.pool) add('database', 'newApp.problem.noPool')
    else if (db.createMissing && !db.adminPool) add('database', 'newApp.problem.noAdmin')
  } else {
    const name = db.poolName.trim()
    if (!APP_ID.test(name)) add('database', 'newApp.problem.badPool')
    else if (known.pools.includes(name)) add('database', 'settings.pools.newDatabase.taken')
    if (!String(db.poolConfig.url ?? '').trim()) add('database', 'newApp.problem.noUrl')
  }

  const seen = new Set<string>()
  for (const t of d.tables) {
    const name = t.name.trim()
    const values = { table: name || '?' }
    if (!nameRule(t.source).test(name)) add('tables', 'newApp.problem.badTable', values)
    else if (t.source !== 'database' && RESERVED.has(name)) add('tables', 'newApp.problem.reserved', { name })
    if (seen.has(name.toLowerCase())) add('tables', 'newApp.problem.tableTwice', values)
    seen.add(name.toLowerCase())
    if (t.source === 'database' && db.mode !== 'existing') add('tables', 'newApp.problem.readNeedsPool', values)
    if (!t.columns.length) add('tables', 'newApp.problem.noColumn', values)
    const cols = new Set<string>()
    for (const c of t.columns) {
      const cn = c.name.trim()
      if (!nameRule(t.source).test(cn)) add('tables', 'newApp.problem.badColumn', { ...values, column: cn || '?' })
      else if (t.source !== 'database' && RESERVED.has(cn)) add('tables', 'newApp.problem.reserved', { name: `${name}.${cn}` })
      if (cols.has(cn.toLowerCase())) add('tables', 'newApp.problem.columnTwice', { ...values, column: cn })
      cols.add(cn.toLowerCase())
      if (c.lookup?.kind === 'values' && !c.lookup.values.some((v) => v.trim())) add('tables', 'newApp.problem.noValues', { ...values, column: cn })
      if (c.lookup?.kind === 'table') {
        const ref = c.lookup.table
        const target = d.tables.find((x) => x.id === ref)
        if (!target || target.columns.filter((k) => k.key).length !== 1) add('tables', 'newApp.problem.lookupTarget', { ...values, column: cn })
      }
    }
  }

  const ids = d.menu.folders.map((f) => f.id)
  const screens = menuOrder(d).map(screenIdOf)
  for (const f of d.menu.folders) {
    if (!f.label.trim()) add('menu', 'newApp.problem.folderLabel')
    if (screens.includes(f.id) || ids.indexOf(f.id) !== ids.lastIndexOf(f.id)) add('menu', 'newApp.problem.folderClash', { id: f.id })
  }

  return out
}

// ── the dictionary of the application: one entry per column name, the first table's words for it ──────────────────

/** A column's dictionary item: its name in upper case (the convention of the dictionary and of the statements' binds). */
export const itemOf = (c: Pick<AppColumn, 'name'>): string => c.name.trim().toUpperCase()

const FORMAT: Record<ColumnType, string> = {
  text: 'text', clob: 'text', integer: 'integer', bigint: 'integer', number: 'number', date: 'date', datetime: 'datetime', boolean: 'boolean',
}

const pruned = (l: Record<string, string> | undefined): Record<string, string> | undefined => {
  const kept = Object.fromEntries(Object.entries(l ?? {}).filter(([, v]) => v.trim()).map(([k, v]) => [k, v.trim()]))
  return Object.keys(kept).length ? kept : undefined
}

/** The list a column names: its id, and its definition (a list of values, or the rows of another table). */
function listOf(d: NewAppDraft, c: AppColumn): { kind: 'enums' | 'lookups'; id: string; def: Record<string, unknown> } | null {
  const app = d.app.trim()
  if (c.lookup?.kind === 'values') {
    const values = [...new Set(c.lookup.values.map((v) => v.trim()).filter(Boolean))]
    return values.length ? { kind: 'enums', id: `${app}_${c.name}`.toUpperCase(), def: { label: c.label || c.name, values: values.map((value) => ({ value })) } } : null
  }
  if (c.lookup?.kind === 'table') {
    const ref = c.lookup.table
    const target = d.tables.find((x) => x.id === ref)
    const keys = target?.columns.filter((k) => k.key) ?? []
    if (!target || keys.length !== 1) return null
    const label = target.columns.find((k) => !k.key && (k.type === 'text' || k.type === 'clob')) ?? keys[0]
    return { kind: 'lookups', id: target.name.trim().toLowerCase(), def: { description: target.label || target.name, query: `${target.name.trim()}_get`, value: itemOf(keys[0]), label: itemOf(label) } }
  }
  return null
}

export interface TableDictionary { dictionary: Record<string, unknown>[]; enums: Record<string, unknown>; lookups: Record<string, unknown> }

/** The dictionary entries of *t*'s columns (an item another table declares first keeps that table's words), with the
 *  lists they name. */
export function dictionaryOf(d: NewAppDraft, t: AppTable): TableDictionary {
  const first = new Map<string, AppColumn>()
  for (const x of d.tables) for (const c of x.columns) if (!first.has(itemOf(c))) first.set(itemOf(c), c)
  const out: TableDictionary = { dictionary: [], enums: {}, lookups: {} }
  for (const own of t.columns) {
    const id = itemOf(own)
    const c = first.get(id) ?? own
    const list = listOf(d, c)
    const l = pruned(c.l)
    out.dictionary.push({
      id, label: c.label.trim() || humanize(c.name), format: FORMAT[c.type],
      ...(c.type === 'number' && c.scale ? { decimals: Math.min(9, c.scale) } : {}),
      ...(list ? { rules: list.kind === 'enums' ? 'ENUM' : 'LOOKUP', rules_values: list.id } : {}),
      ...(l ? { l } : {}),
    })
    if (list) out[list.kind][list.id] = list.def
  }
  return out
}

/** The structure the framework creates *t* from (a table typed or from a file; none for a table read from the database). */
export function structureOf(t: AppTable): TableStructure | undefined {
  if (t.source === 'database') return undefined
  const columns: ColumnDef[] = t.columns.map((c) => cleanColumn({
    name: c.name, type: c.type, size: c.size, precision: c.precision, scale: c.scale, key: !!c.key, nullable: c.key || !c.required,
  }))
  return { columns }
}

/** The screen's columns: the keys first, then the others in their order. */
export function screenColumnsOf(t: AppTable): ScreenColumn[] {
  const ordered = [...t.columns.filter((c) => c.key), ...t.columns.filter((c) => !c.key)]
  return ordered.map((c) => ({ name: itemOf(c), ...(c.key ? { key: true } : {}), ...(c.required && !c.key ? { required: true } : {}) }))
}

// ── the bodies of the calls ──────────────────────────────────────────────────────────────────────────────────────

/** POST /admin/config/pools/create-database — a new database, its account (and a read-only one). */
export function createDatabaseBody(d: NewAppDraft): Record<string, unknown> {
  const db = d.database
  return {
    admin_pool: db.adminPool, database: db.database.trim(), owner: ownerOf(db), password: db.password,
    ...(db.reader ? { readonly: readerOf(db), readonly_password: db.readerPassword } : {}),
  }
}

/** POST /admin/config/pools/{pool}/create-database — the database of a pool that exists, when missing. */
export function poolDatabaseBody(d: NewAppDraft): Record<string, unknown> {
  const db = d.database
  return { admin_pool: db.adminPool, ...(db.reader ? { readonly: readerOf(db), readonly_password: db.readerPassword } : {}) }
}

const flatL = (l: Localized | undefined, field: string): Record<string, string> =>
  Object.fromEntries(Object.entries(l ?? {}).map(([lang, texts]) => [lang, String(texts?.[field] ?? '').trim()]).filter(([, v]) => v))

/** POST /admin/applications/new — the pool (the one *created* returns for a new database, the one typed for another
 *  database; the name of a pool that exists), the connector, the menu with its folders. */
export function baseBody(d: NewAppDraft, created?: Record<string, unknown> | null): Record<string, unknown> {
  const db = d.database
  const pool = db.mode === 'existing' ? db.pool
    : db.mode === 'new' ? { name: poolNameOf(d), config: created ?? {} }
      : { name: poolNameOf(d), config: db.poolConfig }
  const l = flatL(d.l, 'label')
  const used = new Set(menuOrder(d).map((t) => d.menu.folderOf[t.id]).filter(Boolean))
  return {
    app: d.app.trim(), label: d.label.trim(), ...(Object.keys(l).length ? { l } : {}), pool,
    folders: d.menu.folders.filter((f) => used.has(f.id)).map((f) => ({ id: f.id, label: f.label.trim(), ...(pruned(f.l) ? { l: pruned(f.l) } : {}) })),
  }
}

/** POST /admin/config/tables/apply — the table created as declared. */
export function tableApplyBody(d: NewAppDraft, t: AppTable): Record<string, unknown> {
  return { connector: d.app.trim(), table: { name: t.name.trim(), structure: structureOf(t) } }
}

/** POST /admin/assistant/scaffold — the connector table and its four statements, its dictionary, its screen and menu
 *  entry when ticked — services/scaffold.ts, as the Screen Assistant builds them. */
export function scaffoldBodyOf(d: NewAppDraft, t: AppTable): Record<string, unknown> {
  const app = d.app.trim()
  const name = t.name.trim()
  const schema = t.source === 'database' ? (t.schema || null) : null
  const columns = t.columns.map(itemOf)
  const keys = t.columns.filter((c) => c.key).map(itemOf)
  const label = t.label.trim() || humanize(name)
  const l = pruned(t.l)
  const withScreen = d.screens[t.id] !== false
  const sid = screenIdOf(t)
  const dict = dictionaryOf(d, t)
  return {
    connector: app, app,
    table: scaffoldTable({
      name, label, schema, table: name, columns, keys, structure: structureOf(t),
      readSql: buildCrudSql({ crud: 'get', schema, table: name, selectCols: columns, keyCols: keys }),
    }),
    dictionary_scope: app, ...dict,
    screen: withScreen ? scaffoldScreen({
      id: sid, label, l, connector: app, source: { table: name, insert: columns.length > 0, update: keys.length > 0 },
      columns: screenColumnsOf(t), tabs: [{ id: 'general', label, l, fields: screenColumnsOf(t).map((c) => c.name) }], dialogTitle: label,
    }) : null,
    menu: withScreen ? scaffoldMenu({ app, id: sid, label, l, parent: d.menu.folderOf[t.id], target: sid, connector: app }) : null,
  }
}

/** The calls Create makes, in order: the database, the base (pool · connector · menu), each table made (and its file
 *  loaded), each table's connector entry / dictionary / screen / menu entry (in the menu's order). Who may open it is said in
 *  Access, where a role may open several applications — not here. */
export function planSteps(d: NewAppDraft): PlanStep[] {
  const db = d.database
  const out: PlanStep[] = []
  if (db.mode === 'new') out.push({ id: 'database', kind: 'database', text: { key: 'newApp.step.database', values: { name: db.database.trim(), owner: ownerOf(db) } } })
  if (db.mode === 'existing' && db.createMissing) out.push({ id: 'database', kind: 'poolDatabase', text: { key: 'newApp.step.poolDatabase', values: { pool: db.pool } } })
  out.push({ id: 'base', kind: 'base', text: { key: 'newApp.step.base', values: { app: d.app.trim(), pool: poolNameOf(d) } } })
  for (const t of d.tables) {
    if (t.source === 'database') continue
    out.push({ id: `table:${t.id}`, kind: 'table', table: t.id, text: { key: 'newApp.step.table', values: { table: t.name.trim(), n: t.columns.length } } })
    if (t.source === 'file' && t.loadRows) out.push({ id: `load:${t.id}`, kind: 'load', table: t.id, text: { key: 'newApp.step.load', values: { table: t.name.trim(), file: t.fileName ?? '' } } })
  }
  const screened = menuOrder(d)
  for (const t of [...screened, ...d.tables.filter((x) => !screened.includes(x))]) {
    const withScreen = screened.includes(t)
    out.push({ id: `scaffold:${t.id}`, kind: 'scaffold', table: t.id,
      text: { key: withScreen ? 'newApp.step.scaffold' : 'newApp.step.scaffoldNoScreen', values: { table: t.name.trim() } } })
  }
  return out
}

export interface StepRequest { method: 'POST' | 'PUT'; path: string; body: unknown }

/** The request of a step (null for a file's load: an upload, made by the page). *created*: the pool a new database's
 *  step returned. */
export function stepRequest(step: PlanStep, d: NewAppDraft, ctx: { created?: Record<string, unknown> | null }): StepRequest | null {
  const table = d.tables.find((t) => t.id === step.table)
  switch (step.kind) {
    case 'database': return { method: 'POST', path: '/admin/config/pools/create-database', body: createDatabaseBody(d) }
    case 'poolDatabase': return { method: 'POST', path: `/admin/config/pools/${encodeURIComponent(d.database.pool)}/create-database`, body: poolDatabaseBody(d) }
    case 'base': return { method: 'POST', path: '/admin/applications/new', body: baseBody(d, ctx.created) }
    case 'table': return table ? { method: 'POST', path: '/admin/config/tables/apply', body: tableApplyBody(d, table) } : null
    case 'scaffold': return table ? { method: 'POST', path: '/admin/assistant/scaffold', body: scaffoldBodyOf(d, table) } : null
    default: return null
  }
}

// ── a table started from a file, or read from the database ─────────────────────────────────────────────────────

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/
const ISO_MOMENT = /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?$/
const NUMBER = /^-?\d+([.,]\d+)?$/

/** What a column of a file holds, from its values (blanks left out): its type, and its size / digits. */
export function guessType(values: readonly unknown[]): Pick<AppColumn, 'type' | 'size' | 'precision' | 'scale'> {
  const vs = values.filter((v) => v != null && String(v).trim() !== '')
  if (!vs.length) return { type: 'text' }
  if (vs.every((v) => typeof v === 'boolean' || /^(true|false)$/i.test(String(v)))) return { type: 'boolean' }
  if (vs.every((v) => v instanceof Date || ISO_DATE.test(String(v)) || ISO_MOMENT.test(String(v)))) {
    const timed = vs.some((v) => (v instanceof Date ? v.getHours() + v.getMinutes() + v.getSeconds() > 0 : ISO_MOMENT.test(String(v))))
    return { type: timed ? 'datetime' : 'date' }
  }
  if (vs.every((v) => typeof v === 'number' ? Number.isFinite(v) : NUMBER.test(String(v).trim()))) {
    const texts = vs.map((v) => String(v).trim().replace(',', '.'))
    const scale = Math.max(...texts.map((s) => (s.includes('.') ? s.split('.')[1].length : 0)))
    if (scale === 0) return { type: texts.some((s) => Math.abs(Number(s)) > 2147483647) ? 'bigint' : 'integer' }
    return { type: 'number', precision: 15, scale: Math.min(scale, 6) }
  }
  const longest = Math.max(...vs.map((v) => String(v).length))
  if (longest > 4000) return { type: 'clob' }
  return { type: 'text', size: Math.min(4000, Math.max(10, Math.ceil((longest * 1.5) / 10) * 10)) }
}

/** The columns of a file: its first row the headings (as names, each its label), the next *sample* rows the values a
 *  type is guessed from. The first column is the key when its values are all there and all different. */
export function columnsFromRows(rows: readonly (readonly unknown[])[], sample = 50): AppColumn[] {
  const [header = [], ...body] = rows
  const some = body.slice(0, sample)
  const names: string[] = []
  const out: AppColumn[] = []
  header.forEach((h, i) => {
    const label = String(h ?? '').trim()
    let name = slugName(label, `column_${i + 1}`)
    for (let n = 2; names.includes(name); n += 1) name = `${slugName(label, `column_${i + 1}`)}_${n}`
    names.push(name)
    out.push({ name, label: label || humanize(name), l: {}, ...guessType(some.map((r) => r[i])) })
  })
  if (out.length && some.length) {
    const firsts = some.map((r) => r[0])
    const present = firsts.every((v) => v != null && String(v).trim() !== '')
    if (present && new Set(firsts.map((v) => String(v))).size === firsts.length && ['integer', 'bigint', 'text'].includes(out[0].type)) out[0].key = true
  }
  return out
}

/** A table read from the database (POST /admin/config/tables/read) as the page's columns: its key, what is required. */
export function columnsFromRead(read: { columns?: ColumnDef[] }): AppColumn[] {
  return (read.columns ?? []).map((c) => ({
    name: c.name, label: humanize(c.name), l: {}, type: c.type ?? 'text', size: c.size ?? null, precision: c.precision ?? null, scale: c.scale ?? null,
    key: !!c.key, required: c.nullable === false && !c.key,
  }))
}

/** A new table to start from: one key column. */
export function newTable(id: string, name = ''): AppTable {
  return { id, name, label: humanize(name), l: {}, source: 'new', columns: [{ name: 'id', label: 'Id', l: {}, type: 'integer', key: true }] }
}
