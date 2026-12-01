// A screen's counted groups (`Screen.facets`): the values of one filter column gathered in groups, each a chip with
// its count. The rows come from the screen's facets query — one per value: GROUP, GROUP_LABEL, TONE, VALUE, LABEL,
// COUNT. No React here.
import type { Tone } from '../common/Tag'
import { toneOf } from './tones'

export interface FacetValue { value: string; label: string; count: number; note?: string }
export interface FacetGroup { id: string; label: string; tone: Tone; count: number; values: FacetValue[] }
export type Picked = 'none' | 'some' | 'all'

const cell = (row: Record<string, unknown>, name: string): unknown => {
  if (name in row) return row[name]
  const low = name.toLowerCase()
  const key = Object.keys(row).find((k) => k.toLowerCase() === low)
  return key ? row[key] : undefined
}

/** The groups in the order their first row comes, each with its values in the rows' order and the sum of their counts. */
export function facetGroups(rows: Record<string, unknown>[]): FacetGroup[] {
  const out: FacetGroup[] = []
  const by = new Map<string, FacetGroup>()
  for (const row of rows) {
    const id = String(cell(row, 'GROUP') ?? '').trim()
    const value = cell(row, 'VALUE')
    if (!id) continue
    let g = by.get(id)
    if (!g) {
      g = { id, label: String(cell(row, 'GROUP_LABEL') ?? id), tone: toneOf(cell(row, 'TONE')) ?? 'neutral', count: 0, values: [] }
      by.set(id, g); out.push(g)
    }
    if (value === null || value === undefined || value === '') continue       // a group shown although it holds nothing
    const count = Number(cell(row, 'COUNT') ?? 0) || 0
    const note = String(cell(row, 'NOTE') ?? '').trim()     // a side list's short note beside the count (`26 gaps`)
    g.values.push({ value: String(value).trim(), label: String(cell(row, 'LABEL') ?? value), count, ...(note ? { note } : {}) })
    g.count += count
  }
  return out
}

/** The values a filter carries (`a,b,c`), trimmed. */
export function pickedValues(filter: { val?: string } | undefined): string[] {
  return (filter?.val ?? '').split(',').map((v) => v.trim()).filter(Boolean)
}

/** How much of a group is picked. */
export function pickedOf(group: FacetGroup, picked: string[]): Picked {
  const on = group.values.filter((v) => picked.includes(v.value)).length
  return on === 0 ? 'none' : on === group.values.length ? 'all' : 'some'
}

/** The pick with *values* ticked or not, in the order they were ticked. */
export function withPicked(picked: string[], values: string[], on: boolean): string[] {
  const rest = picked.filter((v) => !values.includes(v))
  return on ? [...rest, ...values] : rest
}

/** What the counts are read with: the run's own binds without the facet column's (its value, operator, bounds)
 *  and without what belongs to the grid (sort, limit, stream…). */
export function facetBinds(sent: Record<string, string>, column: string): Record<string, string> {
  const low = column.toLowerCase()
  const own = new Set([low, `${low}_op`, `${low}_from`, `${low}_to`])
  return Object.fromEntries(Object.entries(sent).filter(([k]) => !k.startsWith('_') && !own.has(k.toLowerCase())))
}
