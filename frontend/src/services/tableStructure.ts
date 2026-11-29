// A table the application owns — its declared structure (TableDef.structure, liberty/connectors/ddl.py applies it):
// the plain logic of the table editor's Structure stage. No React here: pages/Settings/TableStructureEditor.tsx.

export const COLUMN_TYPES = ['text', 'integer', 'bigint', 'number', 'date', 'datetime', 'boolean', 'clob'] as const
export type ColumnType = typeof COLUMN_TYPES[number]

export interface ColumnDef {
  name: string
  type?: ColumnType
  size?: number | null
  precision?: number | null
  scale?: number | null
  nullable?: boolean
  key?: boolean
  default?: string | null
  dd?: string | null
}
export interface IndexDef { name: string; columns: string[]; unique?: boolean }
export interface TableStructure { table?: string | null; schema?: string | null; columns: ColumnDef[]; indexes?: IndexDef[] }

const NAME = /^[A-Za-z_][A-Za-z0-9_$]*$/

/** A structure to start from: one key column. */
export const startStructure = (): TableStructure => ({ columns: [{ name: 'id', type: 'bigint', key: true }], indexes: [] })

/** The table's name in the database: the structure's, else the table's own. */
export const physicalName = (tableName: string, st: TableStructure): string => (st.table || '').trim() || tableName

/** The table as a statement names it: ``schema.table`` when the structure has a schema. */
export const qualifiedName = (tableName: string, st: TableStructure): string =>
  (st.schema ? `${st.schema}.` : '') + physicalName(tableName, st)

/** Why the structure cannot be applied — translation keys with their values; empty when it can. */
export function structureProblems(st: TableStructure): { key: string; values?: Record<string, string> }[] {
  const out: { key: string; values?: Record<string, string> }[] = []
  if (!st.columns.length) out.push({ key: 'settings.tables.structure.problem.noColumn' })
  const seen = new Set<string>()
  for (const c of st.columns) {
    if (!NAME.test(c.name ?? '')) out.push({ key: 'settings.tables.structure.problem.badName', values: { name: c.name || '?' } })
    else if (seen.has(c.name.toLowerCase())) out.push({ key: 'settings.tables.structure.problem.twice', values: { name: c.name } })
    seen.add((c.name ?? '').toLowerCase())
  }
  for (const ix of st.indexes ?? []) {
    const missing = ix.columns.filter((c) => !seen.has(c.toLowerCase()))
    if (!ix.name || !ix.columns.length || missing.length) out.push({ key: 'settings.tables.structure.problem.index', values: { name: ix.name || '?' } })
  }
  return out
}

/** The four statements of a table from its structure — the conventions the screens use: upper-case binds, a change
 *  found by its key's ``:<COL>_ORIGINAL`` value. Without a key, only the read. */
export function crudStatements(tableName: string, st: TableStructure): { get: string; put?: string; post?: string; delete?: string } {
  const t = qualifiedName(tableName, st)
  const cols = st.columns.map((c) => c.name)
  const keys = st.columns.filter((c) => c.key).map((c) => c.name)
  const bind = (n: string) => `:${n.toUpperCase()}`
  const list = (names: string[], sep: string) => names.join(sep)
  const get = `SELECT\n    ${list(cols, ',\n    ')}\nFROM\n    ${t}${keys.length ? `\nORDER BY\n    ${list(keys, ', ')}` : ''}`
  if (!keys.length) return { get }
  const others = cols.filter((c) => !keys.includes(c))
  const where = (orig: boolean) => list(keys.map((k) => `${k} = ${bind(k)}${orig ? '_ORIGINAL' : ''}`), '\n    AND ')
  return {
    get,
    put: `UPDATE ${t}\nSET\n    ${list([...keys, ...others].map((c) => `${c} = ${bind(c)}`), ',\n    ')}\nWHERE\n    ${where(true)}`,
    post: `INSERT INTO ${t} (\n    ${list(cols, ',\n    ')}\n) VALUES (\n    ${list(cols.map(bind), ',\n    ')}\n)`,
    delete: `DELETE FROM ${t}\nWHERE\n    ${where(false)}`,
  }
}

/** A column as it is saved: what is left as the default (nullable, not a key, no size…) is not written. */
export function cleanColumn(c: ColumnDef): ColumnDef {
  const out: ColumnDef = { name: c.name.trim(), type: c.type ?? 'text' }
  if (out.type === 'text' && c.size) out.size = c.size
  if (out.type === 'number' && c.precision) out.precision = c.precision
  if (out.type === 'number' && c.scale != null && c.scale !== 0) out.scale = c.scale
  if (c.key) out.key = true
  if (c.nullable === false && !c.key) out.nullable = false
  if (c.default != null && c.default !== '') out.default = c.default
  if (c.dd) out.dd = c.dd
  return out
}
