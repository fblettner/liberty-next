// A framework SCREEN inside a page an application ships (`sdk.Screen`, contract version 13): the page keeps its own
// frame — a catalogue, a list beside a panel — and shows a screen in it, opened on the values given (its parameters,
// its filters), with everything the screen does: its grid or reader, its record form and saves, its actions.
//
//   <sdk.Screen app="nomaubl" screen="value_lists" values={{ LIST_NAME: 'list-companies' }} />
//
// The screen has no header of its own there (the page's panel says what it is), and the values the page gives are not
// offered again at its top: they are the page's. Changed values open it again on them. `light` (version 14): drawn
// quietly — one toolbar line, the grid's tools folded behind "⋯" (common/quietChrome.ts), for a page that frames it.
import { lazy, Suspense, useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { Banner, Centered } from '../../common'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import type { EmbeddedDrill } from '../../services/drill'
import { QuietChromeContext } from '../../common/quietChrome'

const TableView = lazy(() => import('../TableView'))

export function PageScreen({ app, screen: screenId, values, light = false }: {
  app: string
  screen: string
  /** one toolbar line, the grid's tools folded behind "⋯" (since version 14) */
  light?: boolean
  /** the screen's parameters and filters, by name — as a link to it would carry them */
  values?: Record<string, string | number | null | undefined>
}) {
  const { t } = useTranslation()
  const { findScreenById } = useWorkspace()
  const scr = findScreenById(app, screenId)
  const seed = JSON.stringify(values ?? {})
  const embedded = useMemo<EmbeddedDrill>(() => {
    const binds: Record<string, string> = {}
    for (const [k, v] of Object.entries(JSON.parse(seed) as Record<string, unknown>)) if (v !== null && v !== undefined && v !== '') binds[k] = String(v)
    return { binds, crumbs: [], onBack: () => {}, active: true, inPage: true }
  }, [seed])
  if (!scr) return <Banner $tone="error">{t('table.drillScreenMissing', { screen: screenId, app })}</Banner>
  return (
    <QuietChromeContext.Provider value={light}>
      <Suspense fallback={<Centered />}>
        <TableView connector={scr.connector} query={scr.read_query} screenApp={app} screenId={screenId} embedded={embedded} />
      </Suspense>
    </QuietChromeContext.Provider>
  )
}
