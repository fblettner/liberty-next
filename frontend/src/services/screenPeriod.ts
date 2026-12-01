// A screen's period at the top (`Screen.period_columns`): ONE period, on one of several date columns. It lives in
// the screen's filters like a date column's own period — at most one of the period columns carries it. No React here.
import type { DatePreset, DateRange } from './period'
import type { ServerFilter } from './serverFilters'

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
