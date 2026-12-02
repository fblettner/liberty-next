// A page an application ships (plugins/<app>/pages/<page>.js, served by liberty/web/app_pages.py):
// fetched with the session, imported as a module, and drawn with what sdk.ts hands it. The tab's
// ErrorBoundary (TabHost) catches what the page throws while it draws.
//
// A page may open another one OVER itself in the same tab (sdk.useOpen, inline — a screen's in-place drill): the
// opener stays mounted behind it, hidden, with all it holds (its view, its filters, its rows); the crumbs above the
// drilled page lead back. A page drilled from a drilled page nests the same way.
import { useWorkspace } from '../../workspace/WorkspaceContext'
import { useEffect, useMemo, useState, type ComponentType } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router-dom'
import { FileCode2 } from 'lucide-react'
import { apiFetch } from '../../api/client'
import { installedLanguagesRead } from '../../i18n'
import { Banner, Centered, PageLayout } from '../../common'
import { DrillCrumbs } from '../../common/DrillCrumbs'
import { findMenuLabel } from '../../services/menuLabels'
import type { Crumb, DrillStep } from '../../services/drill'
import { buildSdk, PageFrameContext, PageParamsContext, type PageFrame } from './sdk'

type DrillTo = { app: string; page: string; params: Record<string, string> }
/** What a page drilled over another one receives: the crumbs above it, how to close it, whether its tab is on screen. */
type Embedded = { crumbs: Crumb[]; onBack: () => void; active: boolean; step?: DrillStep }

type Loaded = { Page: ComponentType } | { problem: 'missing' | 'forbidden' | 'broken'; detail?: string }

// one load per page for the session: reopening its tab draws at once (a reload fetches it again)
const loads = new Map<string, Promise<Loaded>>()

async function load(app: string, page: string): Promise<Loaded> {
  await installedLanguagesRead()          // the page's texts (sdk.useTexts) are in the installation's languages
  const res = await apiFetch(`/api/pages/${encodeURIComponent(app)}/${encodeURIComponent(page)}`)
  if (res.status === 404) return { problem: 'missing' }
  if (res.status === 403) return { problem: 'forbidden' }
  if (!res.ok) return { problem: 'broken', detail: `HTTP ${res.status}` }
  const url = URL.createObjectURL(new Blob([await res.text()], { type: 'text/javascript' }))
  try {
    const mod = (await import(/* @vite-ignore */ url)) as { default?: unknown }
    if (typeof mod.default !== 'function') return { problem: 'broken', detail: 'the module has no default export function' }
    const Page = (mod.default as (sdk: ReturnType<typeof buildSdk>) => unknown)(buildSdk(app, page))
    if (typeof Page !== 'function') return { problem: 'broken', detail: 'the page function did not return a component' }
    return { Page: Page as ComponentType }
  } catch (e) {
    return { problem: 'broken', detail: e instanceof Error ? e.message : String(e) }
  } finally {
    URL.revokeObjectURL(url)
  }
}

export default function AppPage({ app, page, params = {}, embedded }: { app: string; page: string; params?: Record<string, string>; embedded?: Embedded }) {
  const { t } = useTranslation()
  const { currentPool, menus } = useWorkspace()
  const { pathname } = useLocation()
  const key = `${app}/${page}`
  const [drill, setDrill] = useState<DrillTo | null>(null)
  const [label, setLabel] = useState<string | null>(null)
  const paramsKey = JSON.stringify(params)
  useEffect(() => { setDrill(null) }, [key, paramsKey])
  const tabActive = embedded ? embedded.active : pathname === `/app/${app}/${page}`
  const back = embedded?.onBack ?? null
  const frame = useMemo<PageFrame>(() => ({ active: tabActive && !drill, drill: setDrill, back, setLabel }), [tabActive, drill, back])
  const search = new URLSearchParams(params).toString()
  const here = label ?? findMenuLabel(menus, { kind: 'page', connector: '', target: `/app/${app}/${page}${search ? `?${search}` : ''}` })
    ?? findMenuLabel(menus, { kind: 'page', connector: '', target: `/app/${app}/${page}` }) ?? page
  const [loaded, setLoaded] = useState<{ key: string; value: Loaded } | null>(null)
  useEffect(() => {
    let cancelled = false
    let p = loads.get(key)
    if (!p) { p = load(app, page); loads.set(key, p) }
    void p.then((value) => {
      if ('problem' in value) loads.delete(key)             // a page that failed is asked again next time
      if (!cancelled) setLoaded({ key, value })
    })
    return () => { cancelled = true }
  }, [app, page, key])
  const value = loaded?.key === key ? loaded.value : null
  // the page reads the environment (pool) picked for the application: another one picked, it starts again on it
  if (value && 'Page' in value) {
    const crumbs = embedded?.crumbs ?? []
    return (
      <>
        {drill && (
          <AppPage app={drill.app} page={drill.page} params={drill.params}
            embedded={{ crumbs: [...crumbs, { label: here, onClick: () => setDrill(null) }], onBack: () => setDrill(null), active: tabActive }} />
        )}
        {embedded && !drill && <DrillCrumbs crumbs={crumbs} here={here} onBack={embedded.onBack} step={embedded.step} active={embedded.active} />}
        <div style={{ display: drill ? 'none' : 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }} data-app-page={key}>
          <PageFrameContext.Provider value={frame}>
            <PageParamsContext.Provider value={params}><value.Page key={currentPool ?? ''} /></PageParamsContext.Provider>
          </PageFrameContext.Provider>
        </div>
      </>
    )
  }
  return (
    <PageLayout icon={<FileCode2 size={18} />} title={key}>
      {!value ? <Centered /> : (
        <Banner $tone={value.problem === 'forbidden' ? 'warning' : 'error'} data-app-page-problem={value.problem}>
          {t(`appPage.${value.problem}`, { app, page })}{value.detail ? ` — ${value.detail}` : ''}
        </Banner>
      )}
    </PageLayout>
  )
}
