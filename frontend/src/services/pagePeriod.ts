// The period an application's page opens on (sdk.usePeriod — pages/AppPage/usePagePeriod.ts): the pure part, tested.
// A user's last pick on the page wins; else the page's menu entry says ("Opens on", Settings → Menus); else the
// app's default period (Settings → App); else the page's own. A preset is kept as a preset (it moves with the days:
// "last 30 days" stays the last 30), a custom range as its dates.
import { isPreset, rangeForPreset, type DatePreset, type DateRange } from './period'
import type { MenuNode, MenusByApp } from '../types/menus'

/** What a page keeps of its period (the user's view of kind ``page``, name ``period``). */
export interface SavedPeriod {
  preset?: string
  dateFrom?: string
  dateTo?: string
  /** the date the period is on (update, issue…), when the page offers one */
  basis?: string
}

export interface PagePeriod {
  preset: DatePreset
  range: DateRange
  basis?: string
}

/** The "Opens on" of the page's menu entry (the first page leaf whose target is the page's route), if any. */
export function menuPeriod(menus: MenusByApp | null | undefined, app: string, page: string): string | undefined {
  const route = `/app/${app}/${page}`
  const walk = (items: MenuNode[] | undefined): string | undefined => {
    for (const it of items ?? []) {
      if (it.type === 'page' && it.target === route && it.period) return it.period
      const inner = walk(it.items)
      if (inner) return inner
    }
    return undefined
  }
  return walk(menus?.[app]?.items)
}

/** The period the page opens on: the user's last pick, the menu entry's, the app's default, the page's own
 *  (*today* injectable for tests). */
export function startPeriod(opts: { saved?: SavedPeriod | null; menu?: string; app?: string; page?: string; basis?: string },
                            today: Date = new Date()): PagePeriod {
  const s = opts.saved
  const basis = s?.basis || opts.basis
  if (s?.preset === 'custom' && s.dateFrom && s.dateTo) return { preset: 'custom', range: { dateFrom: s.dateFrom, dateTo: s.dateTo }, basis }
  const preset = [s?.preset, opts.menu, opts.app, opts.page].find(isPreset) ?? 'thisMonth'
  return { preset, range: rangeForPreset(preset, today), basis }
}

/** What is kept of a pick: the preset, the dates of a custom range, the basis. */
export function savedOf(p: PagePeriod): SavedPeriod {
  return { preset: p.preset, ...(p.preset === 'custom' ? { dateFrom: p.range.dateFrom, dateTo: p.range.dateTo } : {}), ...(p.basis ? { basis: p.basis } : {}) }
}
