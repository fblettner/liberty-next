// A screen's editor view (`Screen.editor`): the records EDITED beside their list, as Liberty's own editors are — the
// rows as cards on the left (grouped, each with a coloured badge), the picked one's record form on the right, drawn in
// place (its tabs as stages when the form says so), Save and Discard at hand, a new record from the list. Moving to
// another record with edits not saved asks first. Drawn by the shared grid (DataTable `renderRows`): its search,
// filters and toolbar stay above. The cards are shaped as the reader's (services/reader.ts).
import { useCallback, useMemo, useRef, useState } from 'react'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { Plus } from 'lucide-react'
import { Button, NavList, NavSplit, Tag, useModals, type NavGroup } from '../../common'
import type { Column } from '../../types/connectors'
import type { ScreenDetail } from '../../types/screens'
import { cell, fillText, pickedRow, readerGroups, type Row } from '../../services/reader'
import { useDescribe } from './useDescribe'
import { ScreenDialog } from './ScreenDialog'
import { colors, fonts } from '../../theme'

const Frame = styled.div`display: flex; flex-direction: column; gap: 10px; flex: 1; min-height: 0; font-family: ${fonts.sans};`
const Code = styled(Tag)`padding: 0 6px; min-width: 38px; justify-content: center;`
const Empty = styled.div`color: ${colors.text.muted}; padding: 24px; border: 1px dashed ${colors.border}; border-radius: 10px;`

export function EditorView({ rows, columns, screen, connector, onSaved }: {
  rows: Row[]
  columns: Column[]
  screen: ScreenDetail
  connector: string
  /** a record saved or deleted: the list is read again */
  onSaved: () => void
}) {
  const { t } = useTranslation()
  const modals = useModals()
  const cfg = screen.editor!
  const { describe } = useDescribe(columns)
  const keyCols = useMemo(() => (screen.key_columns?.length ? screen.key_columns : [columns[0]?.name ?? '']), [screen.key_columns, columns])
  const keyOf = useCallback((r: Row) => keyCols.map((k) => String(cell(r, k) ?? '')).join('\u0001'), [keyCols])
  const [picked, setPicked] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  // a form put back as it was (Discard): drawn again from the record
  const [round, setRound] = useState(0)
  const dirty = useRef(false)
  const cur = adding ? null : pickedRow(rows, picked, keyOf)
  const mayAdd = !!screen.insert_query && !screen.disable_add && !screen.read_only

  // leaving a record with edits not saved asks first
  const leave = async (go: () => void) => {
    if (dirty.current && !(await modals.confirm({ title: t('dialog.unsavedTitle'), message: t('dialog.unsavedMessage'), variant: 'danger' }))) return
    dirty.current = false
    go()
  }
  const badgeOf = (r: Row) => {
    if (!cfg.badge) return undefined
    const d = describe(cfg.badge, cell(r, cfg.badge))
    return d.text ? <Code $tone={d.tone ?? 'neutral'}>{d.text}</Code> : undefined
  }
  const groups: NavGroup[] = useMemo(() => readerGroups(rows, cfg.group_by, describe).map((g) => ({
    id: g.id || '_', title: cfg.group_by ? g.title : undefined, count: cfg.group_by ? g.rows.length : undefined,
    items: g.rows.map((r) => ({ id: keyOf(r), title: fillText(cfg.title, r, describe) || '—', sub: fillText(cfg.subtitle, r, describe), icon: badgeOf(r) })),
  })), // eslint-disable-next-line react-hooks/exhaustive-deps
  [rows, cfg, describe, keyOf])
  const onDirty = useCallback((d: boolean) => { dirty.current = d }, [])

  return (
    <Frame data-editor-view>
      <NavSplit>
        <NavList groups={groups} value={adding ? null : cur ? keyOf(cur) : null} empty={t('table.reader.none')} width="min(260px, 30%)"
          header={mayAdd ? (
            <Button $size="sm" $variant="ghost" style={{ width: '100%', marginTop: 10 }} data-editor-new
              onClick={() => void leave(() => { setAdding(true); setRound((n) => n + 1) })}>
              <Plus size={13} /> {t('table.editor.new')}
            </Button>
          ) : undefined}
          onPick={(id) => void leave(() => { setAdding(false); setPicked(id); setRound((n) => n + 1) })} />
        {adding || cur ? (
          <ScreenDialog key={`${adding ? 'new' : keyOf(cur!)}|${round}`} inline open mode={adding ? 'add' : 'edit'} screen={screen} columns={columns}
            heading={adding ? t('table.editor.new') : fillText(cfg.title, cur!, describe)}
            row={adding ? {} : cur!} connector={connector} keyColumns={screen.key_columns ?? undefined} onDirtyChange={onDirty}
            // Cancel puts the form back as it was; a new record given up goes back to the list
            onClose={() => { dirty.current = false; if (adding) setAdding(false); setRound((n) => n + 1) }}
            onSaved={() => { dirty.current = false; setAdding(false); onSaved() }} />
        ) : <Empty>{t('table.editor.pick')}</Empty>}
      </NavSplit>
    </Frame>
  )
}
