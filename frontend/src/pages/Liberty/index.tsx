// A page of the Liberty Next workspace, `/liberty/<page>` (a developer's — `liberty:develop` — or a superuser's; the
// Administer pages a superuser's only): one configuration editor, a
// deployment tool or a documentation page, framed with its menu label and icon. They were the tabs of
// the Settings page (and, for Package / Changes / Integrity, pages of the nomaflow application); the
// editors themselves are unchanged — the configuration ones get the "reload the configuration" button.
import { lazy, Suspense, useMemo, useState, type ComponentType, type LazyExoticComponent } from 'react'
import { useTranslation } from 'react-i18next'
import { Banner, Centered, HeaderSlot, HeaderSlotProvider, PageLayout } from '../../common'
import { useAuth } from '../../auth/AuthContext'
import { iconFor } from '../../components/SidebarMenu'
import { isAdminPage, libertyIcon, libertyLabel, libertyMenu, libertyPageAllowed, libertyPath, type LibertyPage } from '../../services/libertyMenu'
import ReloadConfigButton from './ReloadConfigButton'

type Entry = { C: LazyExoticComponent<ComponentType>; reload?: boolean; framed?: boolean }
const editor = (C: Entry['C']): Entry => ({ C, reload: true })

const PAGES: Record<LibertyPage, Entry> = {
  overview: { C: lazy(() => import('../Settings/LibertyOverview')) },
  applications: { C: lazy(() => import('../Settings/Applications/ApplicationsManager')), framed: true },
  studio: { C: lazy(() => import('../Settings/StudioHome')) },
  'new-application': { C: lazy(() => import('../Settings/NewApplication')) },
  interfaces: { C: lazy(() => import('./Interfaces')) },
  screens: editor(lazy(() => import('../Settings/ScreensBuilder'))),
  connectors: editor(lazy(() => import('../Settings/ConnectorsBuilder'))),
  dictionary: editor(lazy(() => import('../Settings/DictionaryBuilder'))),
  menus: editor(lazy(() => import('../Settings/MenusBuilder'))),
  actions: editor(lazy(() => import('../Settings/ActionsBuilder'))),
  tests: { C: lazy(() => import('../Settings/TestsBuilder')) },
  'test-results': { C: lazy(() => import('../Settings/TestResults')) },
  databases: { C: lazy(() => import('./Databases')) },
  charts: editor(lazy(() => import('../Settings/ChartsBuilder'))),
  dashboards: editor(lazy(() => import('../Settings/DashboardsBuilder'))),
  explorer: editor(lazy(() => import('../Settings/ExplorerBuilder'))),
  ai: editor(lazy(() => import('../Settings/AiBuilder'))),
  // operator-authored Jinja markdown templates; the install-wide PDF branding is under App
  'report-templates': editor(lazy(() => import('../Settings/ReportsBuilder'))),
  notifications: editor(lazy(() => import('../Settings/NotificationsBuilder'))),
  integrity: { C: lazy(() => import('../Settings/IntegrityBuilder')) },
  app: editor(lazy(() => import('../Settings/AppBuilder'))),
  pools: editor(lazy(() => import('../Settings/PoolsBuilder'))),
  access: editor(lazy(() => import('../Settings/AccessBuilder'))),
  theme: editor(lazy(() => import('../Settings/ThemeBuilder'))),
  package: { C: lazy(() => import('../Settings/PackageBuilder')) },
  changes: { C: lazy(() => import('../Settings/ChangePackagesBuilder')) },
  versions: { C: lazy(() => import('../Settings/ConfigVersions')) },
  // its own PageLayout (the report cards)
  reports: { C: lazy(() => import('../DocReports')), framed: true },
  'release-notes': { C: lazy(() => import('../Settings/ReleaseNotes')) },
}

export default function LibertyPageView({ page }: { page: LibertyPage }) {
  const { t } = useTranslation()
  const menu = useMemo(() => libertyMenu(t), [t])
  const { user } = useAuth()
  const { C, reload, framed } = PAGES[page]
  const [slot, setSlot] = useState<HTMLElement | null>(null)
  // a link to a page the person may not open says who may (an Administer page: a superuser; any other: a developer —
  // the tests and their results also whoever holds a tests right) — the server refuses it anyway
  const allowed = libertyPageAllowed(page, user)
  const refused = isAdminPage(page) ? t('settings.superuserRequired') : t('settings.developerRequired')
  const body = allowed ? <Suspense fallback={<Centered />}><C /></Suspense> : <Banner $tone="error">{refused}</Banner>
  if (framed) return body
  const path = libertyPath(page)
  const Icon = iconFor(libertyIcon(menu, path))
  // the page's own buttons (Save, Discard) come to the header, before Reload config — common/HeaderActions
  return (
    <PageLayout icon={Icon ? <Icon size={18} /> : undefined} title={libertyLabel(menu, path) ?? page}
      headerRight={<><HeaderSlot ref={setSlot} />{reload && allowed && <ReloadConfigButton />}</>}>
      <HeaderSlotProvider value={slot}>{body}</HeaderSlotProvider>
    </PageLayout>
  )
}
