// A screen's rows view (`Screen.rows`): the rows as the nomaflow jobs page draws its jobs — gathered under one or two
// columns' values (headings that fold, with their counts), each row its title over a mono line, a few columns as text
// or coloured tags, and the row actions that have an icon as buttons at its end (the others in its "⋯" menu). A click
// on the title opens the record. Drawn by the shared grid (DataTable `renderRows`): its search, filters, sort and
// toolbar stay above.
import { useState, type MouseEvent } from 'react'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { MoreHorizontal, Zap } from 'lucide-react'
import { Tag } from '../../common'
import { iconFor } from '../../components/SidebarMenu'
import type { Column } from '../../types/connectors'
import type { Action, ScreenRowsCfg } from '../../types/screens'
import { cell, fillText, readerGroups, type Row } from '../../services/reader'
import { offeredOn } from './dialogHelpers'
import { useDescribe } from './useDescribe'
import { colors, fontSize, fonts, radius } from '../../theme'

const List = styled.div`display: flex; flex-direction: column; gap: 10px;`
const Group = styled.div`flex: none; border: 1px solid ${colors.border}; border-radius: ${radius.md}; background: ${colors.bg.card}; overflow: hidden;`
const GroupHead = styled.button`
  display: flex; align-items: center; gap: 8px; width: 100%; padding: 8px 12px; border: none; cursor: pointer;
  background: ${colors.bg.input}; color: ${colors.text.primary}; font-family: ${fonts.sans}; font-size: ${fontSize.base}; font-weight: 600; text-align: left;
  & .n { color: ${colors.text.muted}; font-weight: 400; font-size: ${fontSize.sm}; }
`
const SubHead = styled.button`
  display: flex; align-items: center; gap: 6px; width: 100%; padding: 5px 12px 5px 22px; border: none; border-top: 1px solid ${colors.border}; cursor: pointer;
  background: none; color: ${colors.text.secondary}; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; font-weight: 600; text-align: left;
  &:hover { color: ${colors.text.primary}; }
  & .n { color: ${colors.text.muted}; font-weight: 400; }
`
const Line = styled.div<{ $cols: string }>`
  display: grid; grid-template-columns: ${(p) => p.$cols}; align-items: center; gap: 12px;
  padding: 7px 12px; border-top: 1px solid ${colors.border}; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.secondary};
  &:hover { background: var(--hover-subtle); }
  & .named { display: flex; flex-direction: column; min-width: 0; line-height: 1.3; padding-left: 14px; cursor: pointer; }
  & .named .name { color: ${colors.text.primary}; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .named:hover .name { color: ${colors.blue.main}; }
  & .named .sub { font-family: ${fonts.mono}; font-size: ${fontSize.micro}; color: ${colors.text.muted}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .txt { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
  & .acts { display: flex; gap: 2px; justify-content: flex-end; }
  @media (max-width: 1100px) { grid-template-columns: minmax(180px, 1fr) auto; & .txt, & .tag { display: none; } }
`
const IconBtn = styled.button`
  display: inline-flex; align-items: center; justify-content: center; width: 26px; height: 26px; padding: 0; cursor: pointer;
  border: 1px solid transparent; border-radius: ${radius.sm}; background: none; color: ${colors.text.secondary};
  &:hover:not(:disabled) { border-color: ${colors.border}; background: ${colors.bg.input}; color: ${colors.blue.main}; }
  &:disabled { opacity: 0.4; cursor: default; }
`
const Empty = styled.div`color: ${colors.text.muted}; font-size: ${fontSize.sm}; padding: 28px 4px; text-align: center;`

export function RowsView({ rows, columns, cfg, rowMenu, onOpen, onAction, onMenu }: {
  rows: Row[]
  columns: Column[]
  cfg: ScreenRowsCfg
  /** the screen's row actions: those with an icon are buttons, the others stay in the menu */
  rowMenu: Action[]
  onOpen?: (row: Row) => void
  onAction: (a: Action, row: Row) => void
  onMenu?: (row: Row, e: MouseEvent<HTMLElement>) => void
}) {
  const { t } = useTranslation()
  const { describe, colOf } = useDescribe(columns)
  const [shut, setShut] = useState<Set<string>>(() => new Set())
  const flip = (key: string) => setShut((cur) => { const n = new Set(cur); if (n.has(key)) n.delete(key); else n.add(key); return n })
  const shown = (cfg.columns ?? []).filter((c) => colOf(c))
  const coded = (name: string) => { const k = colOf(name)?.rule?.kind; return k === 'enum' || k === 'lookup' || k === 'boolean' }
  // the title, then each column (a text takes the room, a tag its own), then the buttons
  const template = ['minmax(220px, 1.2fr)', ...shown.map((c) => (coded(c) ? 'minmax(90px, auto)' : 'minmax(0, 2fr)')), 'auto'].join(' ')
  const iconed = rowMenu.filter((a) => a.icon && iconFor(a.icon))
  const menuOnly = rowMenu.some((a) => !a.icon || !iconFor(a.icon))
  if (rows.length === 0) return <Empty>{t('table.noResults')}</Empty>

  const line = (r: Row, i: number) => (
    <Line key={i} $cols={template} data-rows-line="">
      <div className="named" role="button" tabIndex={0} onClick={onOpen ? () => onOpen(r) : undefined}
        onKeyDown={(e) => { if (onOpen && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); onOpen(r) } }}>
        <span className="name">{fillText(cfg.title, r, describe) || '—'}</span>
        {cfg.subtitle && <span className="sub">{fillText(cfg.subtitle, r, describe)}</span>}
      </div>
      {shown.map((c) => {
        const v = cell(r, c)
        if (coded(c)) {
          const rule = colOf(c)?.rule
          if (rule?.kind === 'boolean') return <span key={c} className="tag">{String(v ?? '') === rule.true_value ? <Tag $sans $tone="blue">{colOf(c)?.label ?? c}</Tag> : null}</span>
          const d = describe(c, v)
          return <span key={c} className="tag">{d.text ? <Tag $sans $tone={d.tone ?? 'neutral'}>{d.text}</Tag> : '—'}</span>
        }
        const d = describe(c, v)
        return <span key={c} className="txt" title={d.text}>{d.text || '—'}</span>
      })}
      <span className="acts">
        {offeredOn(iconed, r).map((a) => {
          const Icon = iconFor(a.icon ?? undefined) ?? Zap
          return <IconBtn key={a.id} type="button" title={a.label || a.id} aria-label={a.label || a.id} onClick={() => onAction(a, r)} data-row-action={a.id}><Icon size={14} /></IconBtn>
        })}
        {menuOnly && onMenu && <IconBtn type="button" title={t('table.rowMenu')} aria-label={t('table.rowMenu')} onClick={(e) => onMenu(r, e)}><MoreHorizontal size={14} /></IconBtn>}
      </span>
    </Line>
  )
  const [first, second] = cfg.group_by ?? []
  if (!first) return <List><Group>{rows.map(line)}</Group></List>
  return (
    <List>
      {readerGroups(rows, first, describe).map((g) => {
        const key = `1:${g.id}`
        return (
          <Group key={key} data-rows-group={g.id}>
            <GroupHead type="button" onClick={() => flip(key)} aria-expanded={!shut.has(key)}>
              <span>{shut.has(key) ? '▸' : '▾'}</span>{g.title}<span className="n">{g.rows.length}</span>
            </GroupHead>
            {!shut.has(key) && (second
              ? readerGroups(g.rows, second, describe).map((s) => {
                const k2 = `2:${g.id}:${s.id}`
                return (
                  <div key={k2}>
                    <SubHead type="button" onClick={() => flip(k2)} aria-expanded={!shut.has(k2)}>
                      <span>{shut.has(k2) ? '▸' : '▾'}</span>{s.title}<span className="n">{s.rows.length}</span>
                    </SubHead>
                    {!shut.has(k2) && s.rows.map(line)}
                  </div>
                )
              })
              : g.rows.map(line))}
          </Group>
        )
      })}
    </List>
  )
}
