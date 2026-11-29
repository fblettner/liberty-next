// Liberty Next → Build → Interfaces: the studio's plain logic (liberty/etl/interfaces.py runs them). No React here:
// pages/Liberty/Interfaces.tsx draws it.

export type Mode = 'append' | 'replace' | 'merge' | 'recreate'
export interface JoinDef { table: string; alias: string; type?: 'inner' | 'left'; on: string[] }
export interface SourceDef { pool: string; kind?: 'table' | 'query'; table?: string | null; joins?: JoinDef[]; columns?: string[]; filter?: string | null; query?: string | null }
export interface MapDef { target: string; source?: string | null; rule?: string; args?: Record<string, unknown>; type?: string | null; size?: number | null }
export interface TargetDef { pool: string; table: string; mode?: Mode; keys?: string[]; create?: boolean }
export interface InterfaceDef {
  label?: string | null; l?: Record<string, string>; description?: string | null; app?: string | null
  source: SourceDef; mapping?: MapDef[]; target: TargetDef; batch_size?: number
}

/** The rules, in the order the studio offers them, and the settings each one asks for. */
export const RULES: { id: string; args: string[] }[] = [
  { id: 'none', args: [] }, { id: 'trim', args: [] }, { id: 'upper', args: [] }, { id: 'lower', args: [] },
  { id: 'constant', args: ['value'] }, { id: 'default', args: ['value'] },
  { id: 'concat', args: ['columns', 'separator'] }, { id: 'substring', args: ['start', 'length'] },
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

/** Why the interface cannot be saved — translation keys; empty when it can. */
export function interfaceProblems(x: InterfaceDef): string[] {
  const out: string[] = []
  if (!x.source.pool) out.push('interfaces.problem.sourcePool')
  if ((x.source.kind ?? 'table') === 'table' ? !(x.source.table ?? '').trim() : !(x.source.query ?? '').trim()) out.push('interfaces.problem.source')
  for (const j of x.source.joins ?? []) if (!j.table || !j.alias || !(j.on ?? []).filter(Boolean).length) out.push('interfaces.problem.join')
  if (!x.target.pool || !(x.target.table ?? '').trim()) out.push('interfaces.problem.target')
  if (x.target.mode === 'merge' && !(x.target.keys ?? []).length) out.push('interfaces.problem.keys')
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
  const src: SourceDef = { pool: x.source.pool, kind: x.source.kind ?? 'table' }
  if (src.kind === 'query') src.query = x.source.query ?? ''
  else {
    src.table = (x.source.table ?? '').trim()
    if (x.source.joins?.length) src.joins = x.source.joins.map((j) => ({ ...j, on: j.on.map((c) => c.trim()).filter(Boolean) }))
    if (x.source.columns?.length) src.columns = x.source.columns.map((c) => c.trim()).filter(Boolean)
    if ((x.source.filter ?? '').trim()) src.filter = x.source.filter!.trim()
  }
  const out: InterfaceDef = { source: src, target: { ...x.target, table: x.target.table.trim() } }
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
