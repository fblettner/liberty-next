// Renders every open tab's screen, stacked — only the active one is shown (the rest stay
// mounted but display:none, so each tab keeps its state when you switch away and back). The
// page chunks (TableView / HttpRunner) are lazy-loaded; a per-tab Suspense means opening a
// new tab doesn't flash the fallback over the ones already loaded. The whole host is hidden
// when the current route is the index landing or a framework page (Settings / nomaflow) — those
// render through <Outlet/> instead — but the tabs underneath stay mounted.
import { lazy, Suspense, useEffect, useState, type LazyExoticComponent, type ComponentType } from 'react'
import { appPageOf, applicationPageOf, cutoverAppOf, explorerModelOf, jobEditorOf, screensPageOf } from '../tabs/pageTabs'
import { libertyPageOf } from '../services/libertyMenu'
import i18n from 'i18next'
import { Centered, ErrorBoundary } from '../common'
import { TabIdContext } from '../tabs/dirtyGuard'
import { tabApp, useTabs } from '../tabs/TabsContext'
import { useWorkspace } from '../workspace/WorkspaceContext'

const TableView = lazy(() => import('../pages/TableView'))
const HttpRunner = lazy(() => import('../pages/HttpRunner'))
const DashboardView = lazy(() => import('../pages/DashboardView'))
const NomaflowRunDetail = lazy(() => import('../pages/Nomaflow/RunDetail'))
const JobRunner = lazy(() => import('../pages/JobRunner'))
const Monitoring = lazy(() => import('../pages/Monitoring'))
const LibertyPage = lazy(() => import('../pages/Liberty'))

// `page` tabs (menus.toml type="page") → the framework page rendered inside the tab, keyed by its
// route path (the tab's ``target``). Kept in sync with src/tabs/pageTabs.ts (the path set) + App's
// TabRoute markers. A path with no entry falls back to a spinner (shouldn't happen for known pages).
const PAGE_COMPONENTS: Record<string, LazyExoticComponent<ComponentType>> = {
  '/nomaflow': lazy(() => import('../pages/Nomaflow')),
  '/nomaflow/schedule': lazy(() => import('../pages/Nomaflow/Schedule')),
  '/nomaflow/runs': lazy(() => import('../pages/Nomaflow/RunsList')),
  '/reports': lazy(() => import('../pages/Reports')),
  '/notifications': lazy(() => import('../pages/Notifications')),
  '/explorer': lazy(() => import('../pages/Explorer')),
  '/developer': lazy(() => import('../pages/Developer')),
  '/assistant': lazy(() => import('../pages/Chat/AssistantPage')),
}
const ExplorerPage = lazy(() => import('../pages/Explorer'))
const AppPage = lazy(() => import('../pages/AppPage'))
const JobEditor = lazy(() => import('../pages/Nomaflow/JobEditor'))
const CutoverPage = lazy(() => import('../pages/Cutover'))
const ScreenTabsPage = lazy(() => import('../pages/ScreenTabs'))
const ApplicationPage = lazy(() => import('../pages/Settings/Applications/ApplicationPage'))

// A ``screen`` tab opens a designed screen by id (``/screen/<app>/<id>``). We resolve the screen
// from the workspace catalog to get its connector + read query, then drive the TableView with the
// screen-id override so the exact screen's columns / dialog apply (even when another screen shares
// the same read query). A spinner shows until the catalog resolves it (or it's been deleted).
function ScreenTab({ app, screenId }: { app: string; screenId: string }) {
  const { findScreenById } = useWorkspace()
  const scr = findScreenById(app, screenId)
  if (!scr) return <Centered />
  return <TableView connector={scr.connector} query={scr.read_query} screenApp={app} screenId={screenId} />
}

export default function TabHost({ hidden }: { hidden: boolean }) {
  const { tabs, activeId } = useTabs()
  // a tab is drawn again when its application's environment (pool) changes, so what it shows is read from the
  // environment picked — never what it loaded from the one before (the picker asks first when a tab holds edits)
  const { poolOf } = useWorkspace()
  // Language nonce — bumped on every i18next ``languageChanged`` so every tab's
  // wrapper key changes, forcing the inner TableView / HttpRunner / etc. to
  // remount. The Layout's switchLang() also calls workspace.refresh() to pull
  // a fresh menu tree under the new Accept-Language; this remount handles the
  // already-loaded query results / column labels / dictionary-resolved cells
  // that the existing tab content cached under the previous language.
  const [langNonce, setLangNonce] = useState(0)
  useEffect(() => {
    const onChanged = () => setLangNonce((n) => n + 1)
    i18n.on('languageChanged', onChanged)
    return () => { i18n.off('languageChanged', onChanged) }
  }, [])
  if (tabs.length === 0) return null
  return (
    <div style={{ display: hidden ? 'none' : 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      {tabs.map((tab) => (
        <div
          key={`${tab.id}@${langNonce}@${poolOf(tabApp(tab))}`}
          style={{ display: tab.id === activeId ? 'flex' : 'none', flexDirection: 'column', flex: 1, minHeight: 0 }}
        >
          <ErrorBoundary label={`tab ${tab.id}`}>
            <Suspense fallback={<Centered />}>
              <TabIdContext.Provider value={tab.id}>
              {tab.kind === 'http' ? (
                <HttpRunner connector={tab.connector} endpoint={tab.target} />
              ) : tab.kind === 'dashboard' ? (
                <DashboardView dashboardId={tab.target} />
              ) : tab.kind === 'nomaflow_run' ? (
                <NomaflowRunDetail runId={tab.target} />
              ) : tab.kind === 'job' ? (
                <JobRunner jobId={tab.target} />
              ) : tab.kind === 'monitoring' ? (
                <Monitoring />
              ) : tab.kind === 'page' ? (
                (() => {
                  const initial = explorerModelOf(tab.target)
                  if (initial) return <ExplorerPage initial={initial} />
                  const shipped = appPageOf(tab.target)                  // a page an application ships
                  if (shipped) return <AppPage app={shipped.app} page={shipped.page} params={shipped.params} />
                  const cutover = cutoverAppOf(tab.target)               // an application's cutover plans
                  if (cutover) return <CutoverPage app={cutover} />
                  const tabbed = screensPageOf(tab.target)               // several screens as tabs (a menu entry's)
                  if (tabbed) return <ScreenTabsPage app={tabbed.app} entry={tabbed.entry} />
                  const editedJob = jobEditorOf(tab.target)              // the job editor: '' = a new job
                  if (editedJob !== null) return <JobEditor jobId={editedJob} />
                  const application = applicationPageOf(tab.target)      // an application's page (Liberty Next → Applications)
                  if (application) return <ApplicationPage app={application} />
                  const liberty = libertyPageOf(tab.target)
                  if (liberty) return <LibertyPage page={liberty} />
                  const P = PAGE_COMPONENTS[tab.target]; return P ? <P /> : <Centered />
                })()
              ) : tab.kind === 'screen' ? (
                <ScreenTab app={tab.connector} screenId={tab.target} />
              ) : (
                <TableView connector={tab.connector} query={tab.target} />
              )}
              </TabIdContext.Provider>
            </Suspense>
          </ErrorBoundary>
        </div>
      ))}
    </div>
  )
}
