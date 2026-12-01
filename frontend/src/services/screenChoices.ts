// What a reader chose on a screen — the period at the top, the choices beside it, the filters — as something that
// can be KEPT: with a saved grid view, and as the user's last choices on the screen. A period picked as a preset
// ("last 30 days") is kept as the preset, so it still means the last 30 days the day it is applied; only a period
// picked on the calendar keeps its dates. No React here.
import { rangeForPreset, type DatePreset } from './period'
import type { ServerFilter } from './serverFilters'

export interface KeptPeriod { basis: string; preset: DatePreset; from?: string; to?: string }
export interface ScreenChoices {
  /** the period at the top: the date it is on and what was picked ("all" = every date, said explicitly) */
  period?: KeptPeriod
  /** the other filters, by column */
  filters?: Record<string, ServerFilter>
  /** the screen's parameters, by name */
  params?: Record<string, string>
}

type Filters = Record<string, ServerFilter | undefined>

/** The choices to keep: the period (when the screen has one at the top), the filters of *columns* (every other
 *  filter when *columns* is not given) and the parameters named. */
export function choicesOf(filters: Filters, params: Record<string, string>, periodNames: string[],
  keep: { columns?: string[]; params: string[]; basis?: string }): ScreenChoices {
  const out: ScreenChoices = {}
  if (periodNames.length) {
    const on = periodNames.find((c) => { const f = filters[c]; return !!f && (f.val !== '' || !!f.to) })
    const f = on ? filters[on] : undefined
    if (!f) out.period = { basis: keep.basis && periodNames.includes(keep.basis) ? keep.basis : periodNames[0], preset: 'all' }
    else {
      const preset = f.op === 'period' ? (f.preset ?? 'custom') : 'custom'
      out.period = preset === 'custom'
        ? { basis: on!, preset, from: f.val, to: f.op === 'period' ? (f.to ?? '') : f.val }
        : { basis: on!, preset }
    }
  }
  const kept: Record<string, ServerFilter> = {}
  for (const [name, f] of Object.entries(filters)) {
    if (!f || periodNames.includes(name)) continue
    if (keep.columns && !keep.columns.includes(name)) continue
    if (f.val !== '' || !!f.to || f.op === 'empty' || f.op === 'notEmpty') kept[name] = f
  }
  if (Object.keys(kept).length) out.filters = kept
  const ps = Object.fromEntries(keep.params.filter((n) => params[n] !== undefined).map((n) => [n, params[n]]))
  if (Object.keys(ps).length) out.params = ps
  return out
}

/** The filters and the parameters with *choices* applied over them: the period put on its date (a preset worked
 *  out as of *today*), its other columns cleared; the kept filters and parameters set. With ``replace`` the filters
 *  not kept are dropped — a saved view says the whole of what is filtered. */
export function applyChoices(choices: ScreenChoices | null | undefined, filters: Filters, params: Record<string, string>, periodNames: string[],
  opts: { replace?: boolean; today?: Date } = {}): { filters: Record<string, ServerFilter>; params: Record<string, string> } {
  const next: Record<string, ServerFilter> = {}
  if (!opts.replace || !choices) for (const [k, f] of Object.entries(filters)) if (f) next[k] = f
  if (!choices) return { filters: next, params }
  if (opts.replace) for (const [k, f] of Object.entries(filters)) if (f && periodNames.includes(k) && !choices.period) next[k] = f
  const p = choices.period
  if (p && periodNames.includes(p.basis)) {
    for (const c of periodNames) delete next[c]
    if (p.preset === 'custom') { if (p.from || p.to) next[p.basis] = { op: 'period', val: p.from ?? '', to: p.to ?? '', preset: 'custom' } }
    else if (p.preset !== 'all') { const r = rangeForPreset(p.preset, opts.today); next[p.basis] = { op: 'period', val: r.dateFrom, to: r.dateTo, preset: p.preset } }
  }
  for (const [k, f] of Object.entries(choices.filters ?? {})) next[k] = f
  return { filters: next, params: { ...params, ...(choices.params ?? {}) } }
}
