// A screen's period at the top (`Screen.period_columns`): ONE period, on one of several date columns. It lives in
// the screen's filters like a date column's own period — at most one of the period columns carries it. No React here.
import type { DatePreset, DateRange } from './period'
import { isDateColumn, type ServerFilter } from './serverFilters'

export interface PeriodState {
  /** The date column the period is on. */
  basis: string
  preset: DatePreset
  range: DateRange
}

/** The period columns that exist among the screen's filter columns, in the order the screen names them. */
export function periodColumns<C extends { name: string }>(named: string[] | undefined, filterCols: C[]): C[] {
  const by = new Map(filterCols.map((c) => [c.name.toLowerCase(), c]))
  return (named ?? []).map((n) => by.get(n.toLowerCase())).filter((c): c is C => !!c)
}

/** What the bar shows: the period column that carries a period (the first when none does), its preset and dates. */
export function periodState(columns: string[], filters: Record<string, ServerFilter | undefined>, picked?: string): PeriodState {
  const on = columns.find((c) => { const f = filters[c]; return !!f && (f.val !== '' || !!f.to) })
  const basis = on ?? (picked && columns.includes(picked) ? picked : columns[0] ?? '')
  const f = on ? filters[on] : undefined
  if (!f) return { basis, preset: 'all', range: { dateFrom: '', dateTo: '' } }
  // a drill's single date (an exact match) shows as that one day
  return { basis, preset: f.op === 'period' ? (f.preset ?? 'custom') : 'custom', range: { dateFrom: f.val, dateTo: f.op === 'period' ? (f.to ?? '') : f.val } }
}

/** The filters with the period put on *basis* — and taken off every other period column: there is one period. */
export function withPeriod<F extends Record<string, ServerFilter | undefined>>(filters: F, columns: string[], basis: string, preset: DatePreset, range: DateRange): F {
  const next: Record<string, ServerFilter | undefined> = { ...filters }
  for (const c of columns) delete next[c]
  if (basis && (range.dateFrom || range.dateTo)) next[basis] = { op: 'period', val: range.dateFrom, to: range.dateTo, preset }
  return next as F
}

/** The date columns a screen's period applies to, from the screen itself: those it names (``period_columns``),
 *  then the date filter columns placed at the top (``filter_place``). */
export function topPeriodNames(screen: { period_columns?: string[]; columns?: { name: string; filter?: boolean; filter_place?: string; format?: string | null; type?: string | null }[] }): string[] {
  const dates = (screen.columns ?? []).filter((c) => c.filter && isDateColumn(c as Parameters<typeof isDateColumn>[0]))
  const named = periodColumns(screen.period_columns, dates)
  return [...named, ...dates.filter((c) => c.filter_place === 'top' && !named.includes(c))].map((c) => c.name)
}

/** A link's ``<COLUMN>_from`` / ``<COLUMN>_to`` as the bound of a period on one of *dateColumns* (matched without
 *  regard to case), or null when the name is something else. */
export function linkedBound(name: string, dateColumns: string[]): { column: string; end: 'from' | 'to' | 'month' } | null {
  const m = /^(.+)_(from|to|month)$/i.exec(name)
  if (!m) return null
  const column = dateColumns.find((c) => c.toLowerCase() === m[1].toLowerCase())
  return column ? { column, end: m[2].toLowerCase() as 'from' | 'to' | 'month' } : null
}

/** A month a link gives (``<COLUMN>_month=2026-04``) as its first and last day; null when it is not one. */
export function monthBounds(month: string): { from: string; to: string } | null {
  const m = /^(\d{4})-(\d{2})$/.exec(month.trim())
  if (!m) return null
  const y = Number(m[1]), mo = Number(m[2])
  if (mo < 1 || mo > 12) return null
  const last = new Date(Date.UTC(y, mo, 0)).getUTCDate()
  return { from: `${m[1]}-${m[2]}-01`, to: `${m[1]}-${m[2]}-${String(last).padStart(2, '0')}` }
}
