// "Current app" workspace state — a soft filter over the UI.
//
// In v2 auth is centralized (you log in once, app-agnostic) and connectors are already
// permission-scoped on the server; this just remembers which *app* you're focused on so the
// Connectors page / nav don't show everything at once. "App" ≠ "connector": one v1 app can map to
// several v2 connectors (e.g. NOMAJDE → `nomajde` (its data DB) + `jdedwards` (the live JDE DB) +
// helper pools). The apps are the connectors that have a menu (`config/menus.toml` defines an app's
// screens); the rest are data sources reached *through* an app's menu, not picked directly. With no
// menus at all (a bare deployment) every connector counts as an app. Persisted to localStorage; no
// backend role — permission checks still enforce access. Owns the one `GET /api/connectors` +
// `GET /api/menus` fetch, shared by the app picker and the Sidebar.
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api, ApiError, setConnectorPools, setCurrentPool as setClientPool } from '../api/client'
import { mainPoolOf, pickablePools } from '../services/pools'
import type { ConnectorMeta } from '../types/connectors'
import type { AppMenuTree, MenusByApp } from '../types/menus'
import type { ScreenListItem, ScreensByApp, SharedAction } from '../types/screens'
import { type LicenseInfo, RESTRICTED } from '../types/license'
import { useAuth } from '../auth/AuthContext'
import { isLibertyApp, libertyMenuFor } from '../services/libertyMenu'

const APP_KEY = 'liberty.app'
const LAST_APP_KEY = 'liberty.lastApp'  // the last application picked — where the Liberty Next switch returns
const POOL_KEY = 'liberty.poolByApp'  // { [app]: pool } — the picked pool per app (multi-environment)

function readPoolByApp(): Record<string, string> {
  try {
    const v = JSON.parse(localStorage.getItem(POOL_KEY) || '{}')
    return v && typeof v === 'object' ? v : {}
  } catch {
    return {}
  }
}

function writePoolByApp(m: Record<string, string>): void {
  try {
    localStorage.setItem(POOL_KEY, JSON.stringify(m))
  } catch {
    /* ignore — non-fatal */
  }
}

interface WorkspaceState {
  connectors: ConnectorMeta[] | null // every accessible connector (null while loading / signed out)
  apps: ConnectorMeta[] | null // the subset that are "apps" (have a menu) — what the header picker offers
  menus: MenusByApp | null // app → its (permission-pruned, localized) menu tree
  screens: Record<string, ScreenListItem[]> | null // app → its accessible screens (list view; no dialog body)
  /** Every dashboard the caller may open (each carries label + widget list; widgets the caller can't
   *  read have already been filtered server-side). `null` while loading; `[]` when there are none. */
  dashboards: DashboardListItem[] | null
  /** Shared actions (actions.toml) keyed by id — the action runner resolves a screen's
   *  `call_action` against this. `null` while loading; `{}` when there are none. */
  sharedActions: Record<string, SharedAction> | null
  /** The Data Explorer models the caller may use (`GET /api/explorer`); `null` while loading, `[]` when none. */
  explorerModels: { app: string; model: string; label: string }[] | null
  license: LicenseInfo // `full` (licensed connectors loaded) or `restricted` (they weren't); defaults restricted
  error: string | null
  currentApp: string | null // the explicitly picked app; null = "(all apps)"
  currentMenu: AppMenuTree | null // the menu the Sidebar shows (the picked app's, or — with one app — that one's)
  /** Pick the app — an operator's switch jumps to its home; ``initial`` (the first pick of a fresh
   *  session) only selects it, so a link opened in a new browser stays on its page and no tab closes. */
  setCurrentApp: (name: string | null, opts?: { initial?: boolean }) => void
  /** The Liberty Next workspace's menu (the framework's pages) — a developer's (`liberty:develop`, without
   *  Administer) or a superuser's, else null. */
  libertyMenu: AppMenuTree | null
  /** The last application picked (never the Liberty Next workspace) — where its switch returns. */
  lastApp: string | null
  /** The application the editors and the assistant open on: the picked one, or — while the Liberty
   *  Next workspace is picked — the last application. */
  focusApp: string | null
  /** Bumped on every explicit app pick (the switcher) — the tabs close on it when the operator asked. */
  appSwitches: number
  /** The pools the current app can run against (union of the >1-pool connectors its screens use).
   *  Empty ⇒ no picker (single-pool). */
  currentPoolOptions: string[]
  /** The main database of those connectors (what runs when no pool is picked) when they share one; else null. */
  currentMainPool: string | null
  /** The pool picked for the current app (persisted per app); null = each connector's default.
   *  Sent as `X-Liberty-Pool` on every SQL call. */
  currentPool: string | null
  /** the environment (pool) picked for *app* — '' when its main database is (an open tab of the app is drawn again when it changes) */
  poolOf: (app: string | null) => string
  setCurrentPool: (pool: string | null) => void
  refresh: () => void
  /** Find the screen (across every app) whose effective connector + read_query match. Returns
   *  null when no screen / multiple matches found. The TableView uses this to decide whether to
   *  open a dialog on row click instead of going through the inline grid editor. */
  findScreen: (connector: string, readQuery: string) => ScreenListItem | null
  /** Look up a screen by its `(app, id)` pair — used by `NavigateAction` runtime to resolve
   *  a row-menu drill target ("open the roles screen filtered to this user") into the URL
   *  `/sql/{connector}/{read_query}` it should open. Returns null when the app or screen id is
   *  unknown to the current workspace. */
  findScreenById: (app: string, id: string) => ScreenListItem | null
}

/** Lightweight dashboard summary — id + label + description. Used by the sidebar to render a
 *  menu leaf's label without a second fetch. The widgets themselves come back on `GET
 *  /api/dashboards/{id}` (which the DashboardView page fetches on mount). */
export interface DashboardListItem {
  id: string
  label: string
  description?: string | null
}

const WorkspaceContext = createContext<WorkspaceState | null>(null)

function readApp(): string | null {
  try {
    const v = localStorage.getItem(APP_KEY)
    return v && v.trim() ? v : null
  } catch {
    return null
  }
}

function writeApp(name: string | null): void {
  try {
    if (name) localStorage.setItem(APP_KEY, name)
    else localStorage.removeItem(APP_KEY)
  } catch {
    /* ignore — non-fatal */
  }
}

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth()
  const navigate = useNavigate()
  const { t } = useTranslation()
  // the Liberty Next workspace: a developer's (without Administer) or a superuser's — services/libertyMenu
  const libertyMenu = useMemo(() => libertyMenuFor(user, t), [user, t])
  const developer = libertyMenu !== null
  const [connectors, setConnectors] = useState<ConnectorMeta[] | null>(null)
  const [menus, setMenus] = useState<MenusByApp | null>(null)
  const [screens, setScreens] = useState<Record<string, ScreenListItem[]> | null>(null)
  const [sharedActions, setSharedActions] = useState<Record<string, SharedAction> | null>(null)
  const [explorerModels, setExplorerModels] = useState<{ app: string; model: string; label: string }[] | null>(null)
  const [dashboards, setDashboards] = useState<DashboardListItem[] | null>(null)
  const [license, setLicense] = useState<LicenseInfo>(RESTRICTED)
  const [error, setError] = useState<string | null>(null)
  const [currentApp, setCurrentAppState] = useState<string | null>(readApp)
  const [poolByApp, setPoolByApp] = useState<Record<string, string>>(readPoolByApp)
  const [nonce, setNonce] = useState(0)

  useEffect(() => {
    if (!ready || !user) {
      setConnectors(null)
      setMenus(null)
      setScreens(null)
      setDashboards(null)
      setSharedActions(null)
      setLicense(RESTRICTED)
      setError(null)
      return
    }
    let cancelled = false
    setError(null)
    // the license is best-effort — a failure there shouldn't blank the workspace
    api.get<LicenseInfo>('/api/license').then((l) => { if (!cancelled) setLicense(l) }).catch(() => { if (!cancelled) setLicense(RESTRICTED) })
    Promise.all([
      api.get<{ connectors: ConnectorMeta[] }>('/api/connectors'),
      api.get<{ menus: MenusByApp }>('/api/menus'),
      // Screens / dashboards are best-effort: deployments without the matching config files
      // return empty payloads, and the UI gracefully degrades (the dialog runtime keeps its
      // inline grid editor; the sidebar's dashboard menu items collapse if their target
      // isn't in the catalog).
      api.get<ScreensByApp>('/api/screens').catch((): ScreensByApp => ({ screens: {} })),
      api.get<{ dashboards: DashboardListItem[] }>('/api/dashboards').catch(() => ({ dashboards: [] as DashboardListItem[] })),
      api.get<{ actions: SharedAction[] }>('/api/actions').catch(() => ({ actions: [] as SharedAction[] })),
      api.get<{ models: { app: string; model: string; label: string }[] }>('/api/explorer').catch(() => ({ models: [] as { app: string; model: string; label: string }[] })),
    ])
      .then(([c, m, s, d, a, x]) => {
        if (cancelled) return
        setConnectors(c.connectors)
        setMenus(m.menus)
        setScreens(s.screens)
        setDashboards(d.dashboards)
        setSharedActions(Object.fromEntries((a.actions ?? []).map((x) => [x.id, x])))
        setExplorerModels(x.models ?? [])
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof ApiError ? e.message : String(e))
      })
    return () => {
      cancelled = true
    }
  }, [ready, user, nonce])

  // "Apps" = connectors whose menu opts into the switcher (AppMenu.show_in_switcher, default true).
  // With no menus defined at all, every connector is an app (a bare deployment).
  const apps = useMemo<ConnectorMeta[] | null>(() => {
    if (!connectors) return null
    const appNames = menus ? Object.keys(menus).filter((a) => menus[a].show_in_switcher !== false) : []
    return appNames.length ? connectors.filter((c) => appNames.includes(c.name)) : (menus && Object.keys(menus).length ? [] : connectors)
  }, [connectors, menus])
  const isApp = useCallback((name: string) => (isLibertyApp(name) ? developer : !!apps?.some((a) => a.name === name)), [apps, developer])

  // If the remembered app isn't (or no longer is) a pickable app, drop it.
  useEffect(() => {
    if (apps && currentApp && !isApp(currentApp)) {
      setCurrentAppState(null)
      writeApp(null)
    }
  }, [apps, currentApp, isApp])

  // The selected app is sticky: navigating to a screen / dashboard never changes it — only the
  // explicit app switcher does. (Previously the workspace "followed" the URL's connector, which
  // meant a menu item pointing at another app — e.g. nomasx1's menu linking a nomaflow query —
  // silently switched the picker. Operators found that confusing; staying on the chosen app is
  // clearer, and a borrowed query still opens fine, it just doesn't hijack the switcher.)

  const [appSwitches, setAppSwitches] = useState(0)
  const [lastApp, setLastApp] = useState<string | null>(() => {
    try { return localStorage.getItem(LAST_APP_KEY) } catch { return null }
  })
  useEffect(() => {
    if (!currentApp || isLibertyApp(currentApp)) return
    setLastApp(currentApp)
    try { localStorage.setItem(LAST_APP_KEY, currentApp) } catch { /* ignore — non-fatal */ }
  }, [currentApp])
  const setCurrentApp = useCallback((name: string | null, opts?: { initial?: boolean }) => {
    setCurrentAppState(name)
    writeApp(name)
    if (opts?.initial) return   // a fresh session's first pick: no switch, no jump (the "/" route redirects home itself)
    if (name) setAppSwitches((n) => n + 1)
    // When the operator explicitly picks an app (the workspace picker → this callback) and
    // that app has a configured ``home_path``, navigate straight there. Cancel the redirect
    // when ``name == null`` (the "all apps" reset) — the operator stays on whatever page they
    // were on. This is now the *only* way the selected app changes (the URL no longer auto-
    // switches it), so picking an app is a deliberate jump to its home.
    if (name && menus && menus[name]?.home_path) {
      navigate(menus[name].home_path!)
    }
  }, [menus, navigate])

  // Note: the "/" index route (App's <Home>) owns the fresh-visit + return-to-home redirect now —
  // it reads ``home_path`` for the current app and redirects (or shows a blank content area). So
  // there's no initial-load redirect effect here; ``setCurrentApp`` below still jumps to the home
  // when the operator explicitly picks an app from another page.

  const refresh = useCallback(() => setNonce((n) => n + 1), [])

  // ── multi-environment pool selection ──────────────────────────────────────────
  // The pools the current app can pick from = the union of pools of the >1-pool connectors (SQL, or API with targets)
  // its screens run against (plus the app connector itself). E.g. nomajde's screens hit
  // ``jdedwards`` (pools = [jdedwards, jde_test]) → the picker offers those; single-pool
  // connectors (the app's own DB) contribute nothing.
  const currentPoolOptions = useMemo<string[]>(() => {
    if (!currentApp || !connectors) return []
    const used = new Set<string>([currentApp])
    for (const s of (screens?.[currentApp] ?? [])) used.add(s.connector)
    return pickablePools(connectors.filter((c) => used.has(c.name)))
  }, [currentApp, connectors, screens])
  // The database those connectors run on when nothing is picked — named in the picker in place of "Default"
  // when they all agree on it (connectors with different main databases keep the word).
  const currentMainPool = useMemo<string | null>(() => {
    if (!currentApp || !connectors) return null
    const used = new Set<string>([currentApp])
    for (const s of (screens?.[currentApp] ?? [])) used.add(s.connector)
    return mainPoolOf(connectors.filter((c) => used.has(c.name)))
  }, [currentApp, connectors, screens])

  // The picked pool for the current app — only honoured when it's still a valid option (a stale
  // localStorage pick for a since-removed pool falls back to the default).
  const currentPool = useMemo<string | null>(() => {
    if (!currentApp) return null
    const picked = poolByApp[currentApp]
    // the main database is "nothing picked": no header is sent for it, so what is kept or prepared without a
    // pool (a job's reading) is what the page gets
    return picked && picked !== currentMainPool && currentPoolOptions.includes(picked) ? picked : null
  }, [currentApp, poolByApp, currentPoolOptions, currentMainPool])

  const poolOf = useCallback((app: string | null) => (app ? poolByApp[app] ?? '' : ''), [poolByApp])

  const setCurrentPool = useCallback((pool: string | null) => {
    if (!currentApp) return
    setPoolByApp((prev) => {
      const next = { ...prev }
      if (pool) next[currentApp] = pool
      else delete next[currentApp]
      writePoolByApp(next)
      return next
    })
  }, [currentApp])

  // Push the resolved pool to the plain (non-React) api client so ``X-Liberty-Pool`` rides on
  // every request — DURING the render, before the children render. Not in an effect: React runs a
  // child's effects before its parent's, so a page remounted for the new environment (AppPage's
  // key) loaded with the previous one, showed its data, and a save then wrote them into the new
  // one (a whole UBL defaults file, 2026-12-12). Idempotent: the same value set again is harmless.
  setClientPool(currentPool)
  // …and every SQL connector's pools, for the environment a message names (``#POOL#``).
  useEffect(() => {
    const map: Record<string, { pool?: string | null; pools?: string[] }> = {}
    for (const c of connectors ?? []) if (c.type === 'sql') map[c.name] = { pool: c.pool, pools: c.pools }
    setConnectorPools(map)
  }, [connectors])

  const focusApp = isLibertyApp(currentApp) ? lastApp : currentApp

  // With exactly one app there's no picker, so the Sidebar follows it implicitly.
  const currentMenu = useMemo<AppMenuTree | null>(() => {
    if (isLibertyApp(currentApp)) return libertyMenu
    if (!menus) return null
    const app = currentApp ?? (apps?.length === 1 ? apps[0].name : null)
    return (app && menus[app]) || null
  }, [menus, apps, currentApp, libertyMenu])

  // A connector + read_query → ScreenListItem lookup. The map is rebuilt only when `screens` changes
  // (login, reload, refresh); same connector + same read query under several apps is ambiguous → null
  // (a screen referenced from two apps is a config bug, but pinging the user a 404 is safer than
  // silently guessing). Case-insensitive on both keys to match the runtime's resolver.
  const screenIndex = useMemo(() => {
    const idx = new Map<string, ScreenListItem | 'AMBIGUOUS'>()
    if (!screens) return idx
    for (const list of Object.values(screens)) {
      for (const s of list) {
        const k = `${s.connector.toLowerCase()}/${s.read_query.toLowerCase()}`
        idx.set(k, idx.has(k) ? 'AMBIGUOUS' : s)
      }
    }
    return idx
  }, [screens])
  const findScreen = useCallback(
    (connector: string, readQuery: string): ScreenListItem | null => {
      const hit = screenIndex.get(`${connector.toLowerCase()}/${readQuery.toLowerCase()}`)
      return hit && hit !== 'AMBIGUOUS' ? hit : null
    },
    [screenIndex],
  )
  // Forward index: app → id → ScreenListItem (case-insensitive on both keys to mirror findScreen).
  // Built lazily; cheap to walk the screens map even on the largest deployments (~hundreds of items).
  const findScreenById = useCallback(
    (app: string, id: string): ScreenListItem | null => {
      const appKey = Object.keys(screens ?? {}).find((k) => k.toLowerCase() === app.toLowerCase())
      const list = appKey ? screens?.[appKey] : null
      if (!list) return null
      return list.find((s) => s.id.toLowerCase() === id.toLowerCase()) ?? null
    },
    [screens],
  )

  const value = useMemo<WorkspaceState>(
    () => ({ connectors, apps, menus, screens, dashboards, sharedActions, explorerModels, license, error, currentMainPool, currentApp, currentMenu, setCurrentApp, libertyMenu, lastApp, focusApp, currentPoolOptions, currentPool, poolOf, setCurrentPool, refresh, findScreen, findScreenById, appSwitches }),
    [connectors, apps, menus, screens, dashboards, sharedActions, explorerModels, license, error, currentMainPool, currentApp, currentMenu, setCurrentApp, libertyMenu, lastApp, focusApp, currentPoolOptions, currentPool, poolOf, setCurrentPool, refresh, findScreen, findScreenById, appSwitches],
  )
  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>
}

export function useWorkspace(): WorkspaceState {
  const ctx = useContext(WorkspaceContext)
  if (!ctx) throw new Error('useWorkspace must be used within <WorkspaceProvider>')
  return ctx
}
