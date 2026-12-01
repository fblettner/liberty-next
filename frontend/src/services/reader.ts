// A screen's reader view (`Screen.reader`): the rows as cards — chips with counts, a search, groups — and the picked
// record as a page. What a value says and its colour come from the caller (`Described`: the column's enum, lookup or
// yes / no rule); this module only shapes. No React here.
import type { Tone } from '../common/Tag'

export type Row = Record<string, unknown>

/** What one value of a column says, and its colour when its list gives one. */
export interface Described { text: string; tone?: Tone }
export type Describe = (column: string, value: unknown) => Described

/** A chip above the list: the rows whose `column` holds `value` (a yes / no column: its yes value). */
export interface ReaderChip { id: string; column: string; value: string; label: string; tone?: Tone; count: number }

/** What a column holds in a row, found whatever the case of its name. */
export function cell(row: Row, name: string): unknown {
  if (name in row) return row[name]
  const low = name.toLowerCase()
  const key = Object.keys(row).find((k) => k.toLowerCase() === low)
  return key === undefined ? undefined : row[key]
}

const blank = (v: unknown) => v === null || v === undefined || String(v).trim() === ''

/** A card's title or second line: a column's value, or a text whose `{COLUMN}` say each column's value. */
export function fillText(template: string | null | undefined, row: Row, describe: Describe): string {
  const t = (template ?? '').trim()
  if (!t) return ''
  if (!t.includes('{')) return describe(t, cell(row, t)).text
  return t.replace(/\{([^{}]+)\}/g, (_m, name: string) => describe(name.trim(), cell(row, name.trim())).text)
    // a placeholder left empty leaves no dangling separator: "200 · " → "200"
    .replace(/^[\s·•|,–-]+|[\s·•|,–-]+$/g, '')
}

/** The chips of *columns*: a yes / no column (*yes* gives its true value) one chip, any other one chip per value, in
 *  the order the values first come; each with the number of rows it holds. A column with a single value gives none. */
export function readerChips(rows: Row[], columns: string[], describe: Describe, yes: (column: string) => string | null,
  label: (column: string) => string): ReaderChip[] {
  const out: ReaderChip[] = []
  for (const column of columns) {
    const truth = yes(column)
    if (truth !== null) {
      const count = rows.filter((r) => String(cell(r, column) ?? '') === truth).length
      if (count) out.push({ id: `${column}=${truth}`, column, value: truth, label: label(column), count })
      continue
    }
    const seen = new Map<string, ReaderChip>()
    for (const r of rows) {
      const v = cell(r, column)
      if (blank(v)) continue
      const value = String(v).trim()
      let chip = seen.get(value)
      if (!chip) {
        const d = describe(column, v)
        chip = { id: `${column}=${value}`, column, value, label: d.text || value, tone: d.tone, count: 0 }
        seen.set(value, chip)
      }
      chip.count += 1
    }
    if (seen.size > 1) out.push(...seen.values())
  }
  return out
}

/** True when *row* is one the chip holds (no chip: every row). */
export function inChip(row: Row, chip: ReaderChip | null | undefined): boolean {
  return !chip || String(cell(row, chip.column) ?? '').trim() === chip.value
}

/** True when the search finds *needle* in one of the row's values or what they say. */
export function found(row: Row, needle: string, describe: Describe): boolean {
  const k = needle.trim().toLowerCase()
  if (!k) return true
  return Object.entries(row).some(([c, v]) => !blank(v) && (String(v).toLowerCase().includes(k) || describe(c, v).text.toLowerCase().includes(k)))
}

/** The rows gathered under the values of *column*, in the order the values first come; no column: one group. */
export function readerGroups(rows: Row[], column: string | null | undefined, describe: Describe): { id: string; title: string; rows: Row[] }[] {
  if (!column) return [{ id: '', title: '', rows }]
  const by = new Map<string, { id: string; title: string; rows: Row[] }>()
  for (const r of rows) {
    const v = cell(r, column)
    const id = blank(v) ? '' : String(v).trim()
    let g = by.get(id)
    if (!g) { g = { id, title: id ? describe(column, v).text || id : '—', rows: [] }; by.set(id, g) }
    g.rows.push(r)
  }
  return [...by.values()]
}

/** A long text laid out as written: paragraphs (a blank line between), lines starting with `-` or `•` as a list, and
 *  for a `pairs` column one line per `name = value` (a name and its text). */
export type Block = { kind: 'p'; text: string } | { kind: 'list'; items: string[] } | { kind: 'pairs'; items: { name: string; text: string }[] }

const BULLET = /^\s*(?:[-•*])\s+/

export function textBlocks(text: unknown, format?: string | null): Block[] {
  const raw = String(text ?? '').replace(/\r\n/g, '\n').trim()
  if (!raw) return []
  if (format === 'pairs') {
    const items = raw.split('\n').map((l) => l.trim()).filter(Boolean).map((l) => {
      const at = l.indexOf('=')
      return at > 0 ? { name: l.slice(0, at).trim(), text: l.slice(at + 1).trim() } : { name: '', text: l }
    })
    return [{ kind: 'pairs', items }]
  }
  const out: Block[] = []
  for (const chunk of raw.split(/\n\s*\n/)) {
    const lines = chunk.split('\n').map((l) => l.trimEnd()).filter((l) => l.trim())
    if (!lines.length) continue
    if (lines.every((l) => BULLET.test(l))) out.push({ kind: 'list', items: lines.map((l) => l.replace(BULLET, '').trim()) })
    else out.push({ kind: 'p', text: lines.join('\n') })
  }
  return out
}

/** The record to show: the picked one while it is listed, else the first listed. */
export function pickedRow(rows: Row[], picked: string | null, keyOf: (r: Row) => string): Row | undefined {
  return (picked !== null ? rows.find((r) => keyOf(r) === picked) : undefined) ?? rows[0]
}
