// Liberty Next → Build → Interfaces: the studio's plain logic (liberty/etl/interfaces.py runs them). No React here:
// pages/Liberty/Interfaces.tsx draws it.

import type { ApiConnectorMeta, ApiEndpointMeta, ConnectorMeta, ParamDef } from '../types/connectors'

export type Mode = 'append' | 'replace' | 'merge' | 'recreate'
export type SourceKind = 'table' | 'query' | 'api'
export interface JoinDef { table: string; alias: string; type?: 'inner' | 'left'; on: string[] }
/** An API source's "for each row of": a SELECT on a pool, one call per row, its columns binding the parameters. */
export interface EachDef { pool: string; query: string }
export interface SourceDef {
  pool: string; kind?: SourceKind; table?: string | null; joins?: JoinDef[]; columns?: string[]; filter?: string | null; query?: string | null
  /** api: the API connector, its endpoint that gives rows, the parameters' values, the rows each making one call */
  connector?: string | null; endpoint?: string | null; params?: Record<string, string>; each?: EachDef | null
}
export interface MapDef { target: string; source?: string | null; rule?: string; args?: Record<string, unknown>; type?: string | null; size?: number | null }
/** ``missing``: what a merge does with the target's rows the source no longer gives — kept (default), deleted, or flagged
 *  (``missing_column``, deleted_at when blank, set to the moment they went). Checked on the runs that read every row. */
export type Missing = 'keep' | 'delete' | 'flag'
export const MISSING: Missing[] = ['keep', 'delete', 'flag']
export interface TargetDef {
  pool: string; table: string; mode?: Mode; keys?: string[]; create?: boolean; missing?: Missing; missing_column?: string | null
  /** flag: the moment (datetime, the default) or that day as JD Edwards' Julian date */
  missing_kind?: 'datetime' | 'jdedate'
  /** delete / flag: the target's rows the check covers (a condition on its columns); blank: every row */
  missing_where?: string | null
}
/** Full: every row at each run; delta: the rows changed since the last successful run (the watermark). */
export type Load = 'full' | 'delta'
/** date: a DATE column; timestamp: a date and time; jdedate: JD Edwards' Julian date (CYYDDD as a number). */
export type DeltaKind = 'date' | 'timestamp' | 'jdedate'
export const DELTA_KINDS: DeltaKind[] = ['jdedate', 'date', 'timestamp']
/** The column that says when a row changed, its kind, its time column (HHMMSS, JD Edwards' UPMT), the minutes read again. */
export interface DeltaDef { column?: string | null; kind?: DeltaKind; time_column?: string | null; overlap_minutes?: number | null }
export interface InterfaceDef {
  label?: string | null; l?: Record<string, string>; description?: string | null; app?: string | null
  source: SourceDef; mapping?: MapDef[]; target: TargetDef; batch_size?: number
  load?: Load; delta?: DeltaDef | null
  /** the installation's own version: an upgrade of the application that ships it leaves it as it is */
  override?: boolean
}
/** A delta interface's watermark as ``GET /admin/interfaces/marks`` gives it: the start of its last successful run. */
export interface InterfaceMark { mark: string; load: Load; read?: number | null; written?: number | null; at?: string | null }

/** The rules, in the order the studio offers them, and the settings each one asks for. */
export const RULES: { id: string; args: string[] }[] = [
  { id: 'none', args: [] }, { id: 'trim', args: [] }, { id: 'upper', args: [] }, { id: 'lower', args: [] },
  { id: 'constant', args: ['value'] }, { id: 'default', args: ['value'] },
  { id: 'concat', args: ['columns', 'separator', 'skip_blank'] }, { id: 'substring', args: ['start', 'length'] },
  { id: 'replace', args: ['from', 'to'] }, { id: 'map', args: ['values', 'else'] },
  { id: 'jde_date', args: [] }, { id: 'divide', args: ['decimals', 'by'] }, { id: 'number', args: ['decimal'] }, { id: 'date', args: ['format'] },
]
export const argsOf = (rule: string | undefined): string[] => RULES.find((r) => r.id === (rule || 'none'))?.args ?? []
export const TYPES = ['text', 'integer', 'bigint', 'number', 'date', 'datetime', 'boolean'] as const

/** A new interface: a copy from one pool to another, to fill in. */
export const newInterface = (pool: string): InterfaceDef => ({
  label: '', source: { pool, kind: 'table', table: '', joins: [], columns: [] }, mapping: [], target: { pool, table: '', mode: 'append', keys: [], create: true },
})

/** An id for a new interface from its label: lower case, letters, digits and _, unique among *taken*. */
export function interfaceId(label: string, taken: readonly string[]): string {
  const base = label.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '') || 'interface'
  let id = base
  for (let n = 2; taken.includes(id); n++) id = `${base}_${n}`
  return id
}

/** A source column's name as the row carries it: ``a.COL AS NAME`` → NAME, ``t.COL`` → COL. */
export function columnName(expr: string): string {
  const m = /\s+as\s+([A-Za-z_][\w$#]*)\s*$/i.exec(expr)
  if (m) return m[1]
  return expr.trim().split('.').pop() ?? expr.trim()
}

/** A mapping that takes each column as it is: one line per name (the target's name = the source's). */
export const mappingFrom = (columns: readonly string[]): MapDef[] => columns.map((c) => ({ target: c, source: c, rule: 'none' }))

/** A SELECT (or a WITH … SELECT): what "for each row of" reads. */
export const isSelect = (sql: string | null | undefined): boolean => /^\s*(select|with)\b/i.test(sql ?? '')

const SINCE = /\{\{\s*SINCE\b/i
/** Whether the source says ``{{SINCE}}`` (the watermark) where it is read: a table's condition, a query, an API
 *  source's parameters or its "for each row of". */
export function usesSince(src: SourceDef): boolean {
  const kind = src.kind ?? 'table'
  const said = kind === 'api' ? [...Object.values(src.params ?? {}), src.each?.query] : [kind === 'table' ? src.filter : src.query]
  return said.some((v) => SINCE.test(String(v ?? '')))
}

/** Whether the rows no longer in the source may be deleted or flagged: a merge on keys (a delta checks them on its full runs). */
export const missingApplies = (x: InterfaceDef): boolean => (x.target.mode ?? 'append') === 'merge'

/** ``missing_where`` the server would refuse: a statement, a comment, ``;`` or a bind parameter (the same check as
 *  liberty.etl.interfaces.TargetDef) — blank is fine (every row). */
export function badMissingWhere(cond: string | null | undefined): boolean {
  const c = (cond ?? '').trim()
  if (!c) return false
  return c.includes(';') || c.includes('--') || c.includes('/*') || /(?<!:):\w/.test(c)
    || /\b(select|insert|update|delete|drop|alter|create|exec|execute|merge|truncate|grant)\b/i.test(c)
}

/** The write modes offered: a delta reads only the rows changed — it merges or adds, never replaces. */
export const modesFor = (load: Load | undefined): Mode[] => ((load ?? 'full') === 'delta' ? ['merge', 'append'] : ['append', 'replace', 'merge', 'recreate'])

/** *x* read in full or in delta: a delta never replaces (a replace or a recreate becomes a merge). */
export function setLoad(x: InterfaceDef, load: Load): InterfaceDef {
  if (load === 'full') return { ...x, load }
  const mode = modesFor(load).includes(x.target.mode ?? 'append') ? x.target.mode : 'merge'
  return { ...x, load, delta: x.delta ?? { kind: 'date' }, target: { ...x.target, mode } }
}

/** ``F0101#DBLINK.DTA#`` → the table and its link token (``#DBLINK.DTA#``; none: ``''``) — a table read through one of the
 *  source pool's database links. ``@LINK`` written by hand counts as a link too. */
export function splitLink(value: string | null | undefined): { table: string; link: string } {
  const v = (value ?? '').trim()
  const m = /(#DBLINK(?:\.[A-Za-z0-9_]+)?#|@[A-Za-z0-9_$#.]+)$/i.exec(v)
  return m ? { table: v.slice(0, m.index), link: m[1] } : { table: v, link: '' }
}
export const withLink = (table: string, link: string | null | undefined): string => (table ? `${table}${link ?? ''}` : '')

/** The database link picker's lines: the pool's ``#DBLINK.<KEY>#``, the link each names beside (blank: read locally). */
export const dblinkOptions = (dblinks: Record<string, string> | null | undefined) =>
  Object.entries(dblinks ?? {}).sort(([a], [b]) => a.localeCompare(b))
    .map(([k, v]) => ({ value: k ? `#DBLINK.${k}#` : '#DBLINK#', label: k || '#DBLINK#', cells: [v ?? ''] }))

/** Why the interface cannot be saved — translation keys; empty when it can. */
export function interfaceProblems(x: InterfaceDef): string[] {
  const out: string[] = []
  const kind = x.source.kind ?? 'table'
  if (kind === 'api') {
    if (!(x.source.connector ?? '').trim() || !(x.source.endpoint ?? '').trim()) out.push('interfaces.problem.api')
    if (x.source.each && (!x.source.each.pool || !isSelect(x.source.each.query))) out.push('interfaces.problem.each')
  } else {
    if (!x.source.pool) out.push('interfaces.problem.sourcePool')
    if (kind === 'table' ? !(x.source.table ?? '').trim() : !(x.source.query ?? '').trim()) out.push('interfaces.problem.source')
  }
  for (const j of kind === 'table' ? x.source.joins ?? [] : []) if (!j.table || !j.alias || !(j.on ?? []).filter(Boolean).length) out.push('interfaces.problem.join')
  if (!x.target.pool || !(x.target.table ?? '').trim()) out.push('interfaces.problem.target')
  if (x.target.mode === 'merge' && !(x.target.keys ?? []).length) out.push('interfaces.problem.keys')
  if ((x.load ?? 'full') === 'delta') {
    if (!modesFor('delta').includes(x.target.mode ?? 'append')) out.push('interfaces.problem.deltaMode')
    if (kind === 'api' ? !usesSince(x.source) : !(x.delta?.column ?? '').trim() && !usesSince(x.source)) out.push(kind === 'api' ? 'interfaces.problem.deltaSince' : 'interfaces.problem.deltaColumn')
  }
  if ((x.target.missing ?? 'keep') !== 'keep' && !missingApplies(x)) out.push('interfaces.problem.missing')
  if (x.target.missing === 'flag' && (x.target.missing_column ?? '').trim() && !/^[A-Za-z_][A-Za-z0-9_$#]*$/.test(x.target.missing_column!.trim())) out.push('interfaces.problem.missingColumn')
  if ((x.target.missing ?? 'keep') !== 'keep' && badMissingWhere(x.target.missing_where)) out.push('interfaces.problem.missingWhere')
  const seen = new Set<string>()
  for (const m of x.mapping ?? []) {
    if (!m.target.trim()) out.push('interfaces.problem.mapTarget')
    else if (seen.has(m.target.toLowerCase())) out.push('interfaces.problem.mapTwice')
    seen.add(m.target.toLowerCase())
  }
  return [...new Set(out)]
}

/** ``A=customer; V=supplier`` ⇄ ``{A: 'customer', V: 'supplier'}`` — a value mapping as the studio types it. */
export function valuesFromText(text: string): Record<string, string> {
  const out: Record<string, string> = {}
  for (const part of text.split(/[;\n]/)) {
    const i = part.indexOf('=')
    if (i > 0) out[part.slice(0, i).trim()] = part.slice(i + 1).trim()
  }
  return out
}
export const valuesToText = (v: unknown): string =>
  v && typeof v === 'object' ? Object.entries(v as Record<string, unknown>).map(([k, x]) => `${k}=${String(x)}`).join('; ') : ''

/** The interface as it is saved: empty parts left out. */
export function cleanInterface(x: InterfaceDef): InterfaceDef {
  const kind = x.source.kind ?? 'table'
  // an API source reads its connector, no pool (the one "for each row of" reads is that one's own)
  const src: SourceDef = { pool: kind === 'api' ? '' : x.source.pool, kind }
  if (kind === 'api') {
    src.connector = (x.source.connector ?? '').trim()
    src.endpoint = (x.source.endpoint ?? '').trim()
    const params = Object.fromEntries(Object.entries(x.source.params ?? {}).map(([k, v]) => [k.trim(), String(v ?? '').trim()]).filter(([k, v]) => k && v))
    if (Object.keys(params).length) src.params = params
    if (x.source.each) src.each = { pool: x.source.each.pool, query: x.source.each.query.trim() }
  } else if (kind === 'query') src.query = x.source.query ?? ''
  else {
    src.table = (x.source.table ?? '').trim()
    if (x.source.joins?.length) src.joins = x.source.joins.map((j) => ({ ...j, on: j.on.map((c) => c.trim()).filter(Boolean) }))
    if (x.source.columns?.length) src.columns = x.source.columns.map((c) => c.trim()).filter(Boolean)
    if ((x.source.filter ?? '').trim()) src.filter = x.source.filter!.trim()
  }
  // what becomes of the rows no longer in the source: said only when it is not "kept", on a merge; the flag's column when set
  const { missing, missing_column: flagCol, missing_kind: flagKind, missing_where: goneWhere, ...target } = x.target
  const gone = missing && missing !== 'keep' && missingApplies(x) ? missing : null
  const out: InterfaceDef = { source: src, target: { ...target, table: x.target.table.trim(),
    ...(gone ? { missing: gone } : {}), ...(gone === 'flag' && (flagCol ?? '').trim() ? { missing_column: flagCol!.trim() } : {}),
    ...(gone === 'flag' && flagKind === 'jdedate' ? { missing_kind: 'jdedate' as const } : {}),
    ...(gone && (goneWhere ?? '').trim() ? { missing_where: goneWhere!.trim() } : {}) } }
  if ((x.load ?? 'full') === 'delta') {
    out.load = 'delta'
    // an API source reads in delta through {{SINCE}}: no column; a table / query through its column (or its {{SINCE}})
    const d = x.delta ?? {}
    const column = kind === 'api' ? '' : (d.column ?? '').trim()
    const keep: DeltaDef = {}
    if (column) {
      keep.column = column
      keep.kind = d.kind ?? 'date'
      if ((d.time_column ?? '').trim() && keep.kind !== 'timestamp') keep.time_column = d.time_column!.trim()
    }
    if (d.overlap_minutes) keep.overlap_minutes = d.overlap_minutes
    if (Object.keys(keep).length) out.delta = keep
  }
  if (x.override) out.override = true
  if ((x.label ?? '').trim()) out.label = x.label!.trim()
  if ((x.description ?? '').trim()) out.description = x.description!.trim()
  if ((x.app ?? '').trim()) out.app = x.app!.trim()
  if (x.l && Object.keys(x.l).length) out.l = x.l
  if (x.batch_size) out.batch_size = x.batch_size
  if (x.mapping?.length) {
    out.mapping = x.mapping.map((m) => {
      const keep: MapDef = { target: m.target.trim() }
      if (m.source) keep.source = m.source
      if (m.rule && m.rule !== 'none') keep.rule = m.rule
      const args = Object.fromEntries(Object.entries(m.args ?? {}).filter(([k, v]) => argsOf(m.rule).includes(k) && v !== '' && v != null))
      if (Object.keys(args).length) keep.args = args
      if (m.type) keep.type = m.type
      if (m.size) keep.size = m.size
      return keep
    })
  }
  return out
}

/** A pool's schemas and tables as ``GET /admin/interfaces/tables`` gives them. */
export interface SchemaChoice { value: string; label: string; schema: string; own?: boolean }
export interface TableChoice { name: string; kind: 'table' | 'view'; label?: string; description?: string }

/** ``schema.table`` → its two parts (the schema may be ``#SCHEMA.<KEY>#``, which holds a dot of its own). */
export function splitTable(value: string): { schema: string; name: string } {
  const v = (value ?? '').trim()
  const token = /^(#SCHEMA(?:\.[A-Za-z0-9_]+)?#)\.(.*)$/i.exec(v)
  if (token) return { schema: token[1], name: token[2] }
  const i = v.lastIndexOf('.')
  return i > 0 ? { schema: v.slice(0, i), name: v.slice(i + 1) } : { schema: '', name: v }
}
export const joinTable = (schema: string, name: string): string => (name ? (schema ? `${schema}.${name}` : name) : '')

/** The schema picker's lines: the pool's own (its ``#SCHEMA.<KEY>#``, the schema it names beside), then the others. */
export const schemaOptions = (schemas: readonly SchemaChoice[], own: string, other: string) =>
  schemas.map((s) => ({ value: s.value, label: s.label, cells: [s.own ? s.schema : ''], group: s.own ? own : other }))

/** The table picker's lines: the name, and what a connector on the pool says of it (its label, its description). */
export const tableOptions = (tables: readonly TableChoice[]) =>
  tables.map((t) => ({ value: t.name, label: t.name, cells: [[t.label, t.description].filter(Boolean).join(' — ')] }))

/** Auto map: a line per target column (the target's own order), its source the source column of the same name (case
 *  aside) — a line already there kept as it is, its source filled when it had none; the lines naming no target column
 *  kept after. With no target yet (it is created at the first run), a line per source column. */
export function autoMap(mapping: readonly MapDef[], targetColumns: readonly string[] | null, sourceColumns: readonly string[]): MapDef[] {
  if (!targetColumns?.length) {
    const have = new Set(mapping.map((m) => m.target.toLowerCase()))
    return [...mapping, ...mappingFrom(sourceColumns.filter((c) => !have.has(c.toLowerCase())))]
  }
  const same = (c: string) => sourceColumns.find((s) => s.toLowerCase() === c.toLowerCase()) ?? null
  const byTarget = new Map(mapping.map((m) => [m.target.toLowerCase(), m]))
  const lines = targetColumns.map((c) => {
    const had = byTarget.get(c.toLowerCase())
    return had ? (had.source ? had : { ...had, source: same(c) }) : { target: c, source: same(c), rule: 'none' }
  })
  const named = new Set(targetColumns.map((c) => c.toLowerCase()))
  return [...lines, ...mapping.filter((m) => !named.has(m.target.toLowerCase()))]
}

/** The columns a merge may key on — the target's columns as the run writes them: the mapping's targets; for a plain
 *  copy, the columns the source and the target share (the source's, while the target is not there yet). */
export function keyChoices(mapping: readonly MapDef[], targetColumns: readonly string[] | null, sourceColumns: readonly string[]): string[] {
  if (mapping.length) return [...new Set(mapping.map((m) => m.target.trim()).filter(Boolean))]
  if (!targetColumns?.length) return [...sourceColumns]
  const source = new Set(sourceColumns.map((c) => c.toLowerCase()))
  const shared = targetColumns.filter((c) => source.has(c.toLowerCase()))
  return shared.length ? shared : [...targetColumns]
}

/** The API connectors an interface may read: those with an endpoint that gives rows (``rows_field``), by name. */
export const apiSources = (connectors: readonly ConnectorMeta[] | null | undefined): ApiConnectorMeta[] =>
  (connectors ?? []).filter((c): c is ApiConnectorMeta => c.type === 'api' && c.endpoints.some((e) => !!e.rows_field))
    .sort((a, b) => a.name.localeCompare(b.name))

/** The endpoint picker's lines: the endpoints that give rows, each by its label (its name beside) and its description. */
export const endpointOptions = (connector: ApiConnectorMeta | null | undefined) =>
  (connector?.endpoints ?? []).filter((e) => !!e.rows_field)
    .map((e) => ({ value: e.name, label: e.label || e.name, mono: e.name, cells: [e.description ?? ''] }))
    .sort((a, b) => a.label.localeCompare(b.label))

/** An API source's parameter fields: the endpoint's declared parameters but its page (the run asks for every page
 *  itself), then the names the interface holds a value for that the endpoint does not declare — shown, so nothing is
 *  hidden (the run does not send them). */
export function apiParamLines(endpoint: ApiEndpointMeta | null | undefined, values: Record<string, string> | null | undefined): { declared: ParamDef[]; others: string[] } {
  const page = (endpoint?.page_param ?? '').toLowerCase()
  const declared = (endpoint?.params ?? []).filter((p) => !page || p.name.toLowerCase() !== page)
  const known = new Set(declared.map((p) => p.name.toLowerCase()))
  return { declared, others: Object.keys(values ?? {}).filter((k) => !known.has(k.toLowerCase())) }
}

/** A parameter's value whatever the case its name was saved in, and one set (blank: left out) under the endpoint's own
 *  name — another spelling of it dropped. */
export function paramValue(params: Record<string, string> | null | undefined, name: string): string {
  const low = name.toLowerCase()
  return params?.[name] ?? Object.entries(params ?? {}).find(([k]) => k.toLowerCase() === low)?.[1] ?? ''
}
export function setParamValue(params: Record<string, string> | null | undefined, name: string, value: string): Record<string, string> {
  const low = name.toLowerCase()
  const next = Object.fromEntries(Object.entries(params ?? {}).filter(([k]) => k.toLowerCase() !== low))
  if (value !== '') next[name] = value
  return next
}

/** What the source reads, in the list and the flow: ``pool.table``, ``pool.query``, ``connector.endpoint``. */
export function sourceLine(src: SourceDef): string {
  const kind = src.kind ?? 'table'
  if (kind === 'api') return `${src.connector || '—'}.${src.endpoint || '—'}`
  return `${src.pool}.${kind === 'query' ? 'query' : src.table}`
}

// ── The page's list: the application first (as the Studio), then a search ────────────────────────────────────────────

/** The applications the list offers: those the interfaces name, sorted; '' (none) last when an interface has none. */
export function interfaceApps(all: Record<string, InterfaceDef>): string[] {
  const named = [...new Set(Object.values(all).map((v) => v.app ?? '').filter(Boolean))].sort((a, b) => a.localeCompare(b))
  return Object.values(all).some((v) => !v.app) ? [...named, ''] : named
}

/** The interfaces of *app* ('' = those of no application) whose name, id, source or target holds *query*, by name. */
export function interfaceList(all: Record<string, InterfaceDef>, app: string, query: string): [string, InterfaceDef][] {
  const q = query.trim().toLowerCase()
  return Object.entries(all)
    .filter(([, v]) => (v.app ?? '') === app)
    .filter(([id, v]) => !q || [id, v.label ?? '', v.description ?? '', sourceLine(v.source), `${v.target.pool}.${v.target.table}`]
      .some((s) => s.toLowerCase().includes(q)))
    .sort(([a, va], [b, vb]) => (va.label || a).localeCompare(vb.label || b))
}

// ── "Columns read": ticked in the table's list ───────────────────────────────────────────────────────────────────────
// A table source reads `t.COL` (the table), `j1.COL` (a joined table) — or an expression written by hand (`a.COL AS
// NAME`, a function…), kept as it is. Nothing at all = every column of every table (`SELECT *`).

const plain = (expr: string): { alias: string; name: string } | null => {
  const m = /^\s*(?:([A-Za-z_][\w$#]*)\.)?([A-Za-z_][\w$#]*)\s*$/.exec(expr)
  return m ? { alias: m[1] ?? 't', name: m[2] } : null
}
const same = (a: string, b: string) => a.toUpperCase() === b.toUpperCase()

/** The columns of the table *alias* ticked in *columns* (their names as written, upper-case compared). */
export function pickedOf(columns: readonly string[] | undefined, alias: string): string[] {
  return (columns ?? []).map(plain).filter((p): p is { alias: string; name: string } => !!p && same(p.alias, alias)).map((p) => p.name)
}

/** What is neither a ticked column of one of *aliases* nor a column of theirs: the expressions written by hand. */
export function expressionsOf(columns: readonly string[] | undefined, aliases: readonly string[]): string[] {
  return (columns ?? []).filter((c) => { const p = plain(c); return !p || !aliases.some((a) => same(a, p.alias)) })
}

/** *columns* with *name* of *alias* ticked (added at the end) or not (removed). */
export function tickColumn(columns: readonly string[] | undefined, alias: string, name: string, on: boolean): string[] {
  const rest = (columns ?? []).filter((c) => { const p = plain(c); return !p || !same(p.alias, alias) || !same(p.name, name) })
  return on ? [...rest, `${alias}.${name}`] : rest
}

/** Every one of *names* of *alias* ticked (those missing added, in the table's order), or none of the table's. */
export function tickAll(columns: readonly string[] | undefined, alias: string, names: readonly string[], on: boolean): string[] {
  if (!on) return (columns ?? []).filter((c) => { const p = plain(c); return !p || !same(p.alias, alias) })
  const have = pickedOf(columns, alias)
  return [...(columns ?? []), ...names.filter((n) => !have.some((h) => same(h, n))).map((n) => `${alias}.${n}`)]
}

/** The columns of a list that hold *query* in their name or label. */
export function findColumns<T extends { name: string; label?: string | null }>(cols: readonly T[], query: string): T[] {
  const q = query.trim().toLowerCase()
  return q ? cols.filter((c) => c.name.toLowerCase().includes(q) || (c.label ?? '').toLowerCase().includes(q)) : [...cols]
}
