// App shell — sidebar + workspace title + a floating top-right utility pill
// (EN/FR, dark/light, profile, sign-out). Page content renders through <Outlet/>
// inside a <Suspense> boundary (routes are code-split). Adapted from nomaubl.
import { Suspense, useEffect, useRef, useState } from 'react'
import { Outlet, useMatch, useNavigate, useLocation } from 'react-router-dom'
import { isPageTabPath } from '../tabs/pageTabs'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { Sun, Moon, LogOut, User, Sparkles, X, Bell, Compass, Blocks, Menu } from 'lucide-react'
import { colors, fontSize, fonts, radius, glass, media } from '../theme'
import { useTabs } from '../tabs/TabsContext'
import { api } from '../api/client'
import { LANGUAGE_KEY, LANGUAGES_EVENT, languages } from '../i18n'
import { nextLanguage } from '../services/languages'
import { useAuth } from '../auth/AuthContext'
import { installAuthBuiltins } from '../pages/TableView/actionRunner'
import { useWorkspace } from '../workspace/WorkspaceContext'
import { isLibertyApp, LIBERTY_APP } from '../services/libertyMenu'
import { Banner, Centered, ErrorBoundary, useModals, useViewport } from '../common'
import { anyDirty, dirtyTabs } from '../tabs/dirtyGuard'
import Sidebar from './Sidebar'
import ProfileModal from './ProfileModal'
import { NotificationBell } from './NotificationBell'
import TabStrip from './TabStrip'
import BackButton from './BackButton'
import TabHost from './TabHost'
import AiDrawer from './AiDrawer'
import { subscribeAsk } from '../services/askAssistant'
import { ASSISTANT_PATH, loadMode, setMode, subscribeMode, type AiMode } from '../services/aiWindow'
import { tabId, tabPath } from '../tabs/TabsContext'
import { SHELL, TAB_SWITCH } from '../services/opener'
import { FollowWindow } from '../common/FollowWindow'

const THEME_KEY = 'liberty.theme'

const Shell = styled.div`
  display: flex;
  height: 100vh;
  /* the visible height on a phone, whose address bar comes and goes (100vh above is the fallback) */
  height: 100dvh;
  overflow: hidden;
  color: ${colors.text.primary};
  font-family: ${fonts.sans};
`

const MainArea = styled.main`
  flex: 1;
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
`

const ContentArea = styled.div`
  flex: 1;
  min-height: 0;
  min-width: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
`

// Phone-width window: the row above the tab strip — the navigation's button, then the utility pill.
const TopRow = styled.div`
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 8px 0;
  flex-shrink: 0;
`

// Opens the navigation drawer on a phone-width window.
const MenuBtn = styled.button`
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  border-radius: ${radius.md};
  border: 1px solid ${colors.border};
  background: var(--ghost-bg, ${colors.bg.card});
  color: ${colors.text.primary};
  cursor: pointer;
  & svg { display: block; }
`

// The utility pill floats over the top-right of the page; on a phone-width window (`$inline`) it
// sits in the top row instead, so it covers nothing — and scrolls sideways if it ever runs short.
const UtilityBar = styled.div<{ $inline?: boolean }>`
  ${({ $inline }) => ($inline
    ? 'min-width: 0; overflow-x: auto; overflow-y: hidden; scrollbar-width: none;'
    : 'position: fixed; top: 12px; right: calc(16px + var(--ai-dock-width, 0px)); z-index: 90;')}
  display: flex;
  align-items: center;
  gap: 2px;
  background: var(--ghost-bg, ${colors.bg.card});
  border: 1px solid ${colors.border};
  border-radius: ${radius.lg};
  padding: 3px;
  ${glass.surface}
`

const UtilBtn = styled.button<{ $active?: boolean; $danger?: boolean }>`
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  height: 30px;
  min-width: 30px;
  padding: 0 9px;
  border-radius: ${radius.md};
  border: none;
  background: ${({ $active }) => ($active ? colors.blue.bg : 'transparent')};
  color: ${({ $active, $danger }) => ($danger ? colors.red.main : $active ? colors.text.primary : colors.text.muted)};
  font-size: ${fontSize.sm};
  font-family: ${fonts.sans};
  font-weight: 500;
  cursor: pointer;
  transition: background 0.15s, color 0.15s;
  & svg { display: block; }
  &:hover {
    background: ${({ $danger }) => ($danger ? colors.red.bg : 'var(--hover-subtle)')};
    color: ${({ $danger }) => ($danger ? colors.red.main : colors.text.primary)};
  }
  ${media.tablet} { flex-shrink: 0; padding: 0 6px; }
`

const Sep = styled.div`
  width: 1px;
  height: 16px;
  background: ${colors.border};
  margin: 0 2px;
  /* every button of the pill has to fit beside the navigation's button */
  ${media.tablet} { display: none; }
`

// AI Assistant — a labeled pill at the end of the bar (nomaubl style). Violet is the assistant's
// own identity (intentionally off the themeable blue accent, the way AI surfaces read across apps);
// the rgba tints sit fine over both the dark and light glass.
const AiBtn = styled.button<{ $active?: boolean }>`
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  padding: 0 12px;
  border-radius: ${radius.md};
  border: 1px solid ${colors.ai.border};
  background: ${({ $active }) => ($active ? colors.ai.bgActive : colors.ai.bg)};
  color: ${colors.ai.main};
  font-size: ${fontSize.sm};
  font-family: ${fonts.sans};
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s;
  &:hover { background: ${colors.ai.bgActive}; border-color: ${colors.ai.borderHover}; }
  ${media.tablet} { flex-shrink: 0; padding: 0 8px; }
`

function readDark(): boolean {
  try {
    return localStorage.getItem(THEME_KEY) !== 'light' // default: dark
  } catch {
    return true
  }
}

export default function Layout() {
  const { t, i18n } = useTranslation()
  const { user, logout } = useAuth()
  const { license, refresh: refreshWorkspace , explorerModels, apps, currentApp, setCurrentApp, libertyMenu, lastApp } = useWorkspace()
  // One click between the Liberty Next workspace (the framework's pages) and the last application.
  const inLiberty = isLibertyApp(currentApp)
  const backApp = lastApp && apps?.some((a) => a.name === lastApp) ? lastApp : (apps?.[0]?.name ?? null)
  const switchLiberty = () => { if (!inLiberty) setCurrentApp(LIBERTY_APP); else if (backApp) setCurrentApp(backApp) }
  const { tabs, activeId, closeAll, close: closeTab } = useTabs()
  // read by the assistant's mode switch (a subscription made once)
  const tabsRef = useRef({ tabs, activeId, close: closeTab })
  useEffect(() => { tabsRef.current = { tabs, activeId, close: closeTab } }, [tabs, activeId, closeTab])
  const modals = useModals()
  const navigate = useNavigate()
  // a configured-but-broken key (expired / bad signature) is worth flagging; "no key" isn't (the open framework)
  const licenseBanner = license.mode === 'restricted' && license.error && !/no license key/i.test(license.error)
    ? license.error : null
  const [dark, setDark] = useState(readDark)
  const [lang, setLang] = useState<string>(i18n.language || 'en')
  // the languages offered: the build's and the installation's (read after the page started)
  const [langs, setLangs] = useState(languages)
  useEffect(() => {
    const refresh = () => { setLangs(languages()); setLang(i18n.language || 'en') }
    window.addEventListener(LANGUAGES_EVENT, refresh)
    return () => window.removeEventListener(LANGUAGES_EVENT, refresh)
  }, [i18n])
  const [profileOpen, setProfileOpen] = useState(false)
  // AI assistant drawer — open/close state for the right-side slide-in (replaces the
  // removed /chat full-page route + the sidebar entry). Toggled by the Sparkles button
  // in the utility bar below.
  const [aiOpen, setAiOpen] = useState(false)
  // Where it opens (services/aiWindow): docked beside the page, a floating window (minimized to a pill), or a full
  // page — a tab of its own. The chat's header switches it; the last place is kept on this browser.
  const [aiMode, setAiMode] = useState<AiMode>(loadMode)
  const [aiMinimized, setAiMinimized] = useState(false)
  const aiModeRef = useRef(aiMode)
  useEffect(() => { aiModeRef.current = aiMode }, [aiMode])
  const openAssistant = () => {
    if (aiModeRef.current === 'page') navigate(ASSISTANT_PATH)
    else { setAiOpen(true); setAiMinimized(false) }
  }
  useEffect(() => subscribeMode((m) => {
    setAiMode(m)
    if (m === 'page') { setAiOpen(false); navigate(ASSISTANT_PATH) }
    else {
      // from the full page back beside it: the assistant's tab closes (the next one shown, as the tab strip's ×
      // does), the drawer opens
      const { tabs: open, activeId: active, close } = tabsRef.current
      const id = tabId('page', '', ASSISTANT_PATH)
      const i = open.findIndex((x) => x.id === id)
      if (i >= 0) {
        close(id)
        if (active === id) {
          const rest = open.filter((x) => x.id !== id)
          const next = rest[Math.min(i, rest.length - 1)] ?? null
          navigate(next ? tabPath(next) : '/', { state: TAB_SWITCH })
        }
      }
      setAiOpen(true); setAiMinimized(false)
    }
  }), [navigate])
  // A question handed to the assistant (a screen's `ask_assistant` action, a page's `sdk.askAssistant`): the
  // assistant opens where it is wanted, its chat takes the question (services/askAssistant).
  useEffect(() => subscribeAsk(() => {
    if (aiModeRef.current === 'page') navigate(ASSISTANT_PATH)
    else { setAiOpen(true); setAiMinimized(false) }
  }), [navigate])
  // Phone-width window: the navigation is a drawer opened from the top row, where the pill sits too.
  // compact: a phone — the pill in its own row; narrow: a tablet — the pill stays where it is, in its
  // short form (one language toggle, no label on the assistant), so the tabs keep some room
  const { compact, narrow } = useViewport()
  const [drawerOpen, setDrawerOpen] = useState(false)

  // The utility pill is position:fixed over the top-right, so it floats above the tab strip. Publish
  // its live width as --utilbar-width so the strip can reserve that space on its right edge (else its
  // right scroll-arrow + close-all button hide under the pill). Re-measures on resize / content change
  // (and when the pill moves to the top row and back: another element).
  const utilRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = utilRef.current
    if (!el) return
    const set = () => document.documentElement.style.setProperty('--utilbar-width', `${el.offsetWidth}px`)
    set()
    const ro = new ResizeObserver(set)
    ro.observe(el)
    return () => ro.disconnect()
  }, [compact, narrow])

  useEffect(() => {
    document.documentElement.classList.toggle('theme-light', !dark)
  }, [dark])

  // Install the auth + language built-ins for the action runner. ``ParamBind {source: '#LOGIN_USER#'}``
  // / ``#LOGIN_EMAIL#`` / ``#LANGUAGE#`` resolve to these values at run time; the date-bound
  // built-ins (``#SYSDATE#`` / ``#NOW#``) compute lazily from the JS clock. Re-installs whenever
  // the user logs in/out or the language changes — covers the post-login + post-switch races.
  // ``#URL.<NAME>#`` — the install's named addresses (``[app] external_urls``), fetched once signed in.
  const [externalUrls, setExternalUrls] = useState<Record<string, string>>({})
  useEffect(() => {
    if (!user) { setExternalUrls({}); return }
    api.get<{ urls: Record<string, string> }>('/api/external-urls').then((r) => setExternalUrls(r.urls ?? {})).catch(() => setExternalUrls({}))
  }, [user])
  useEffect(() => {
    installAuthBuiltins({
      username: user?.username ?? null,
      email: user?.email ?? null,
      language: i18n.language ?? null,
      urls: externalUrls,
    })
  }, [user?.username, user?.email, i18n.language, externalUrls])

  const toggleTheme = () => {
    setDark((d) => {
      const next = !d
      try {
        localStorage.setItem(THEME_KEY, next ? 'dark' : 'light')
      } catch {
        /* ignore */
      }
      return next
    })
  }

  // what would end the open pages asks first when one of them holds unsaved edits
  const leaveUnsaved = (message: string) => modals.confirm({ title: t('tabs.unsavedTitle'), message, variant: 'danger', confirmLabel: t('tabs.unsavedDiscard'), cancelLabel: t('tabs.unsavedStay') })
  const closeEvery = async () => {
    const n = dirtyTabs(tabs.map((x) => x.id)).length
    if (n > 0 && !(await leaveUnsaved(t('tabs.unsavedCloseAll', { count: n })))) return
    closeAll(); navigate('/', { state: SHELL })
  }
  const switchLang = async (l: string) => {
    // a language switch draws every open page again: unsaved edits would be gone
    if (l !== i18n.language && anyDirty() && !(await leaveUnsaved(t('tabs.unsavedLanguage')))) return
    void i18n.changeLanguage(l)
    try {
      localStorage.setItem(LANGUAGE_KEY, l)
    } catch {
      /* ignore */
    }
    setLang(l)
    // i18next's languageChanged event re-renders every useTranslation() consumer
    // for free, but server-rendered text (menu labels from /api/menus, column
    // labels + cell display rules baked into query results by the dictionary
    // layer) was fetched under the OLD Accept-Language. Without a refresh the
    // sidebar tree, tab titles, table headers, and lookup-resolved cells all
    // stay in the previous language until a full page reload — which is what
    // the operator was working around. Re-fetching the workspace state pulls
    // the menus/screens/dashboards under the new language; the TabHost listens
    // to the same i18next event + remounts its tabs so each TableView refetches
    // its query result with the new header too.
    refreshWorkspace()
  }

  // a `/sql/...`, `/http/...`, `/dashboard/...`, `/job/...`, `/nomaflow/runs/:id`, or `/monitoring` route → show
  // the tab host (and the matching tab is active); a framework route → show its page through
  // <Outlet/>, with the tab host hidden underneath. (all useMatch calls must run unconditionally —
  // Rules of Hooks). nomaflow run detail + Settings are hosted as workspace tabs so they sit in the
  // tab strip alongside the screens instead of replacing the workspace view.
  const { pathname } = useLocation()
  const sqlMatch = useMatch('/sql/:connector/:target')
  const screenMatch = useMatch('/screen/:connector/:target')
  const httpMatch = useMatch('/http/:connector/:target')
  const dashboardMatch = useMatch('/dashboard/:target')
  const jobMatch = useMatch('/job/:target')
  const nomaflowRunMatch = useMatch('/nomaflow/runs/:runId')
  const monitoringMatch = useMatch('/monitoring')
  // `page` tabs (nomaflow Jobs/Schedule/Package/Changes/Integrity, Reports) render through TabHost
  // too — so their routes count as "on a tab route" and the Outlet stays empty.
  const pageTabMatch = isPageTabPath(pathname)
  const onTabRoute = !!(sqlMatch || screenMatch || httpMatch || dashboardMatch || jobMatch || nomaflowRunMatch || monitoringMatch || pageTabMatch)

  const utility = (
    <UtilityBar ref={utilRef} $inline={compact}>
      {/* Close all tabs — lives in the pill (not floating beside it) so it's aligned and shares
          the toolbar's look & feel. Only shown when there's more than one tab to close. */}
      {tabs.length >= 2 && (
        <>
          <UtilBtn $danger onClick={() => { void closeEvery() }} title={t('tabs.closeAll')} aria-label={t('tabs.closeAll')}>
            <X size={15} />
          </UtilBtn>
          <Sep />
        </>
      )}
      {narrow ? (
        // one button for every language: it shows the current one and goes to the next
        <UtilBtn onClick={() => switchLang(nextLanguage(langs.map((l) => l.code), lang))}
          title={langs.find((l) => l.code === nextLanguage(langs.map((x) => x.code), lang))?.name}>
          {lang.toUpperCase()}
        </UtilBtn>
      ) : (
        <>
          {langs.map((l) => (
            <UtilBtn key={l.code} $active={lang === l.code} onClick={() => switchLang(l.code)} title={l.name}>
              {l.code.toUpperCase()}
            </UtilBtn>
          ))}
        </>
      )}
      <Sep />
      <UtilBtn onClick={toggleTheme} title={dark ? t('common.lightMode') : t('common.darkMode')}>
        {dark ? <Moon size={14} /> : <Sun size={14} />}
      </UtilBtn>
      {user && (
        <>
          <Sep />
          {libertyMenu && (inLiberty ? backApp : true) && (
            <>
              <UtilBtn type="button" $active={inLiberty} onClick={switchLiberty}
                title={inLiberty ? t('liberty.backTo', { app: backApp }) : t('liberty.open')}>
                <Blocks size={14} />
              </UtilBtn>
              <Sep />
            </>
          )}
          {explorerModels && explorerModels.length > 0 && (
            <>
              <UtilBtn type="button" title={t('explorer.title')} onClick={() => navigate('/explorer', { state: SHELL })} $active={pathname === '/explorer'}><Compass size={14} /></UtilBtn>
              <Sep />
            </>
          )}
          <NotificationBell>
            {(open) => <UtilBtn type="button" title={t('notifications.title')} style={open ? { color: colors.text.primary } : undefined}><Bell size={14} /></UtilBtn>}
          </NotificationBell>
          <Sep />
          {/* Identity is icon-only now (username + superuser flag moved to the hover title) —
              keeps the pill compact; the icon still opens the profile modal. */}
          <UtilBtn
            onClick={() => setProfileOpen(true)}
            title={`${user.username}${user.is_superuser ? ' · superuser' : ''} — ${t('profile.title')}`}
          >
            <User size={14} />
          </UtilBtn>
          <UtilBtn onClick={logout} title={t('common.signOut')}>
            <LogOut size={14} />
          </UtilBtn>
        </>
      )}
      <Sep />
      {/* AI assistant — labeled pill at the end of the bar; toggles the right-side drawer. */}
      <AiBtn $active={aiOpen && aiMode !== 'page'} onClick={() => (aiOpen && aiMode !== 'page' && !aiMinimized ? setAiOpen(false) : openAssistant())} title={t('nav.assistant')}>
        <Sparkles size={14} /> {!narrow && t('nav.assistant')}
      </AiBtn>
    </UtilityBar>
  )

  return (
    <Shell>
      {/* the long jobs an action follows (a bulk resend): their window, wherever they were started */}
      <FollowWindow />
      <Sidebar drawerOpen={drawerOpen} onDrawerClose={() => setDrawerOpen(false)} />
      <MainArea>
        {compact && (
          <TopRow>
            {/* no "Menu" text of its own yet: the title reuses "Expand" */}
            <MenuBtn type="button" onClick={() => setDrawerOpen(true)} title={t('nav.menu')} aria-label={t('nav.menu')}>
              <Menu size={18} />
            </MenuBtn>
            {utility}
          </TopRow>
        )}
        <TabStrip />
        {/* Back-affordance for drill-down navigation (row_click_route) — only renders when
            the operator got here via a row click that threaded ``location.state.from``.
            Clicking it closes the drill tab + navigates back to the source. */}
        <BackButton />
        <ContentArea>
          {licenseBanner && (
            <Banner $tone="error" style={{ margin: '12px 16px 0' }}>{t('license.banner', { error: licenseBanner })}</Banner>
          )}
          <Suspense fallback={<Centered />}>
            {/* Outlet renders the index home/blank landing or a framework page (Settings / nomaflow);
                on a tab route it renders the TabRoute marker (null) and TabHost below does the work. */}
            <ErrorBoundary label="page">
              <Outlet />
            </ErrorBoundary>
            <TabHost hidden={!onTabRoute} />
          </Suspense>
        </ContentArea>
      </MainArea>

      {!compact && utility}

      {profileOpen && <ProfileModal onClose={() => setProfileOpen(false)} />}
      <AiDrawer open={aiOpen} onClose={() => setAiOpen(false)} mode={aiMode} onMode={setMode} compact={compact}
        minimized={aiMinimized} onMinimized={setAiMinimized} />
    </Shell>
  )
}
