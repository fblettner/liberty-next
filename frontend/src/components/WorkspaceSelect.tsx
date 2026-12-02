// The "current app" picker — lives in the sidebar (under the brand). Lists the *apps* you can
// access (connectors that have a menu — not the data-source pools they hang off); picking one
// switches the sidebar menu + workspace tabs to that app. Rendered only when there's more than
// one app — with one, there's nothing to pick. Reuses the standard `SearchSelect` so it stays
// consistent with the rest of the dropdowns (themed popover, search, keyboard-friendly).
//
// The "(all apps)" entry was dropped per operator feedback — it served nothing in practice (the
// sidebar already shows every app's tree when no app is picked, just stacked; the picker should
// be a hard switch, not a soft filter). When currentApp is null (legacy localStorage), the
// picker auto-initialises to the first app so the displayed value always matches state.
//
// `collapsed` hides the picker UI on the narrow rail (a search dropdown can't fit 56px) — but the
// component stays mounted so the auto-init effect below still runs (the current app must resolve
// even when the operator loads with the sidebar collapsed).
import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Database } from 'lucide-react'
import { SearchSelect, useModals } from '../common'
import { switcherOptions } from '../services/appSwitcher'
import { useWorkspace } from '../workspace/WorkspaceContext'
import { tabApp, useTabs } from '../tabs/TabsContext'
import { dirtyTabs } from '../tabs/dirtyGuard'
import { appOfPath } from '../services/menuPath'
import { poolChoices } from '../services/pools'
import { colors, fontSize } from '../theme'

const Wrap = styled.div`
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 0 8px;
  margin: 0 0 10px;
`
// The pool picker (multi-environment). A small "Pool" label + a searchable select of the
// current app's pools; changing it re-runs every screen against the chosen DB instance.
const PoolLabel = styled.span`
  display: inline-flex; align-items: center; gap: 5px;
  font-size: ${fontSize.sm}; color: ${colors.text.muted}; margin: 2px 0 -2px 2px;
`

export default function WorkspaceSelect({ collapsed = false }: { collapsed?: boolean }) {
  const { apps, menus, currentApp, setCurrentApp, libertyMenu, currentPoolOptions, currentMainPool, currentPool, setCurrentPool } = useWorkspace()
  const { t } = useTranslation()
  // Auto-init when apps loaded but no app picked yet — drops the "(all apps)" middle state
  // so the picker always reflects a real app (the operator picks across apps, never "none").
  // Runs even when collapsed (component stays mounted) so the current app always resolves.
  // The app the address points at wins (a shared /screen/<app>/… link opened in a fresh browser), else
  // the first; picked quietly — no jump to its home, which would leave the linked page.
  const location = useLocation()
  useEffect(() => {
    if (apps && apps.length > 0 && !currentApp) {
      const linked = appOfPath(location.pathname)
      setCurrentApp(linked && apps.some((a) => a.name === linked) ? linked : apps[0].name, { initial: true })
    } else if (apps && apps.length === 0 && libertyMenu && !currentApp) {
      // no application yet (the framework alone): a superuser (or a developer) lands in the Liberty Next workspace
      setCurrentApp(libertyMenu.app, { initial: true })
    }
  }, [apps, currentApp, setCurrentApp, libertyMenu, location.pathname])

  // another environment draws the application's open pages again (components/TabHost): their unsaved edits would be
  // lost — asked first, as the language switch asks
  const { tabs } = useTabs()
  const modals = useModals()
  const pickPool = async (pool: string | null) => {
    if ((pool ?? '') === (currentPool ?? '')) return
    const mine = tabs.filter((x) => tabApp(x) === currentApp).map((x) => x.id)
    if (dirtyTabs(mine).length > 0 && !(await modals.confirm({ title: t('tabs.unsavedTitle'), message: t('tabs.unsavedPool'), variant: 'danger',
      confirmLabel: t('tabs.unsavedDiscard'), cancelLabel: t('tabs.unsavedStay') }))) return
    setCurrentPool(pool)
  }

  if (collapsed) return null
  // the Liberty Next workspace (developers, superusers) is picked like an application, listed after them
  // each application under its menu's label, in its menu's order, under its group (services/appSwitcher)
  const options = switcherOptions(apps ?? [], menus, libertyMenu, t('workspace.administration'))
  const showApps = !!apps && options.length >= 2
  const showPools = currentPoolOptions.length > 1  // the app spans >1 pool → offer a picker
  if (!showApps && !showPools) return null

  return (
    <Wrap>
      {showApps && (
        <SearchSelect
          value={currentApp ?? ''}
          // Always switch to a real app — there's no "no selection" option anymore,
          // so v is always a valid app name (never empty string).
          onChange={(v) => { if (v) setCurrentApp(v) }}
          options={options}
          // every application at a glance, grouped by area: as tall as the window allows
          panelHeight={640}
        />
      )}
      {showPools && (
        <div>
          <PoolLabel><Database size={12} /> {t('workspace.pool')}</PoolLabel>
          <SearchSelect
            value={currentPool ?? ''}
            // '' = the main database, shown under its own name → no X-Liberty-Pool header; each connector uses its
            // own. A named pool forces that environment on the connectors that have it.
            onChange={(v) => void pickPool(v || null)}
            options={poolChoices(currentPoolOptions, currentMainPool, t('common.poolDefault'))}
          />
        </div>
      )}
    </Wrap>
  )
}
