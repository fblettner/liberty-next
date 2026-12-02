// New application → 4 · Screens: one per table, ticked — a grid and its record form (every column, the keys first).
// A table left unticked still gets its statements and its dictionary (a list may read it).
import { useTranslation } from 'react-i18next'
import { LayoutGrid } from 'lucide-react'
import { Hint, TickCards } from '../../../common'
import type { NewAppDraft } from '../../../types/newApplication'

export default function ScreensStage({ draft, update }: { draft: NewAppDraft; update: (fn: (d: NewAppDraft) => NewAppDraft) => void }) {
  const { t } = useTranslation()
  if (!draft.tables.length) return <Hint>{t('newApp.screens.noTable')}</Hint>
  const values = draft.tables.filter((x) => draft.screens[x.id] !== false).map((x) => x.id)
  return (
    <TickCards values={values} min="240px" onChange={(ids) => update((d) => ({ ...d, screens: Object.fromEntries(d.tables.map((x) => [x.id, ids.includes(x.id)])) }))}
      items={draft.tables.map((x) => ({
        id: x.id, title: x.label || x.name, icon: <LayoutGrid size={14} />,
        sub: t(x.columns.some((c) => c.key) ? 'newApp.screens.gridForm' : 'newApp.screens.gridOnly', { table: x.name, count: x.columns.length }),
      }))} />
  )
}
