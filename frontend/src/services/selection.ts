// A screen's actions on several rows (`Screen.selection_actions`): which rows are ticked, which of them an action
// applies to, and what the action's steps read. No React here.

type Row = Record<string, unknown>
interface Condition { field: string; value: string | string[] }

const cell = (row: Row, name: string): unknown => {
  if (name in row) return row[name]
  const low = name.toLowerCase()
  const key = Object.keys(row).find((k) => k.toLowerCase() === low)
  return key ? row[key] : undefined
}

/** The key a row is ticked under: its key columns' values (trimmed), in order. */
export function rowKey(row: Row, keyColumns: string[]): string {
  return keyColumns.map((k) => String(cell(row, k) ?? '').trim()).join('\u0001')
}

/** The ticked rows an action applies to: every condition of its ``visible_when`` holds on the row (none = all). */
export function eligible<R extends Row>(rows: R[], conditions: Condition[] | undefined): R[] {
  if (!conditions?.length) return rows
  return rows.filter((row) => conditions.every((c) => {
    const live = String(cell(row, c.field) ?? '').trim()
    return Array.isArray(c.value) ? c.value.some((v) => String(v).trim() === live) : live === String(c.value).trim()
  }))
}

/** What an action on several rows starts with: ``SELECTION.rows`` (for a loop), ``SELECTION.count`` and
 *  ``SELECTION.keys`` — the rows' key columns as JSON, for a function or an endpoint that takes them together. */
export function selectionContext(rows: Row[], keyColumns: string[]): { SELECTION: { rows: Row[]; count: number; keys: string } } {
  const keys = rows.map((row) => Object.fromEntries(keyColumns.map((k) => [k, cell(row, k) ?? null])))
  return { SELECTION: { rows, count: rows.length, keys: JSON.stringify(keys) } }
}
