// sdk.usePeriod (page contract version 12): the period of an application's page, as the user left it — read from
// the user's views (kind ``page``, key ``<app>/<page>``, name ``period``: on the server, so it follows the user to
// another browser and survives a closed tab or single-tab mode), else the page's menu entry ("Opens on", Settings →
// Menus), else the app's default period (Settings → App), else the page's own (services/pagePeriod.ts). Each pick
// is kept a moment after it is made.
import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../../api/client'
import { useBranding } from '../../branding/BrandingContext'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import { menuPeriod, savedOf, startPeriod, type PagePeriod, type SavedPeriod } from '../../services/pagePeriod'
import type { DatePreset, DateRange } from '../../services/period'

export interface PagePeriodState {
  /** false until the user's last pick is read: a page waits for it before reading its figures */
  ready: boolean
  preset: DatePreset
  range: DateRange
  /** the date the period is on (update, issue…), when the page offers one */
  basis: string
  /** a new pick (the DateRangeFilter's onChange hands preset and range); kept for the next visit */
  set: (preset: DatePreset | string, range: DateRange) => void
  setBasis: (basis: string) => void
}

const KEEP_AFTER_MS = 600

export function usePagePeriod(app: string, page: string, own?: string, basis?: string): PagePeriodState {
  const { menus } = useWorkspace()
  const { ui } = useBranding()
  const key = `${app}/${page}`
  const [state, setState] = useState<PagePeriod | null>(null)
  const timer = useRef<number | undefined>(undefined)
  useEffect(() => {
    let on = true
    setState(null)
    api.get<{ views: { name: string; payload: SavedPeriod }[] }>(`/api/views/page?key=${encodeURIComponent(key)}`)
      .then((r) => r.views.find((v) => v.name === 'period')?.payload ?? null)
      .catch(() => null)                                   // no store, no pick: the defaults
      .then((saved) => { if (on) setState(startPeriod({ saved, menu: menuPeriod(menus, app, page), app: ui.default_period, page: own, basis })) })
    return () => { on = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- read once per page: a pick made since is the page's own
  }, [key])
  useEffect(() => () => window.clearTimeout(timer.current), [])
  const keep = useCallback((p: PagePeriod) => {
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => {
      api.put('/api/views/page', { key, name: 'period', payload: savedOf(p) }).catch(() => { /* not kept: the next visit opens on the default */ })
    }, KEEP_AFTER_MS)
  }, [key])
  const set = useCallback((preset: DatePreset | string, range: DateRange) => {
    setState((prev) => {
      const next = { ...(prev ?? { basis }), preset: preset as DatePreset, range }
      keep(next)
      return next
    })
  }, [keep, basis])
  const setBasis = useCallback((b: string) => {
    setState((prev) => {
      if (!prev) return prev
      const next = { ...prev, basis: b }
      keep(next)
      return next
    })
  }, [keep])
  return { ready: state !== null, preset: state?.preset ?? 'thisMonth', range: state?.range ?? { dateFrom: '', dateTo: '' }, basis: state?.basis ?? basis ?? '', set, setBasis }
}
