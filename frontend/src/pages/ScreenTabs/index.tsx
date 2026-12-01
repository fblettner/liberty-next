// A page of several screens as tabs (``/screens/<app>/<entry>``): the menu entry's ``screens``, each a tab — users and
// roles under one Security page. Each screen is drawn as a page draws one (PageScreen: its grid, its views, its form,
// no header of its own); a tab once opened stays mounted, so its rows, filters and unsaved form are kept.
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { LayoutGrid } from 'lucide-react'
import { Banner, PageLayout, Segment, Segmented } from '../../common'
import { iconFor } from '../../components/SidebarMenu'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import { findEntry } from '../../services/screenTabs'
import { PageScreen } from '../AppPage/PageScreen'

export default function ScreenTabsPage({ app, entry }: { app: string; entry: string }) {
  const { t } = useTranslation()
  const { menus, findScreenById } = useWorkspace()
  const node = findEntry(menus?.[app]?.items, entry)
  const screens = node?.screens ?? []
  const [picked, setPicked] = useState<string>('')
  const [seen, setSeen] = useState<string[]>([])
  const cur = screens.includes(picked) ? picked : screens[0] ?? ''
  if (cur && !seen.includes(cur)) setSeen((s) => [...s, cur])
  const Icon = iconFor(node?.icon) ?? LayoutGrid
  if (!node) return <PageLayout title={entry}><Banner $tone="warning">{t('screenTabs.missing', { entry })}</Banner></PageLayout>
  return (
    <PageLayout icon={<Icon size={18} />} title={node.label}>
      {screens.length > 1 && (
        <Segmented role="tablist" style={{ alignSelf: 'flex-start', marginBottom: 12 }}>
          {screens.map((id) => {
            const scr = findScreenById(app, id)
            return (
              <Segment key={id} on={id === cur} onClick={() => setPicked(id)} data-screen-tab={id}>
                {scr?.label || id}
              </Segment>
            )
          })}
        </Segmented>
      )}
      {seen.filter((id) => screens.includes(id)).map((id) => (
        <div key={id} style={{ display: id === cur ? 'flex' : 'none', flexDirection: 'column', flex: 1, minHeight: 0 }}>
          <PageScreen app={app} screen={id} />
        </div>
      ))}
    </PageLayout>
  )
}
