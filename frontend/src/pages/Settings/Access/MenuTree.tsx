// The role editor's menu tree: one block per app, the same nodes the sidebar shows, with one
// control per node in words — Hidden / Read / Read and change, or nothing of its own (an entry
// then follows its folder, a folder leaves it to its entries). A folder's choice goes down to what
// it holds; ticking an entry is enough for it to work: the server gives what it needs (its lists,
// its record form, the functions of a page — liberty/web/menu_access.py). Each entry the role's
// holder will see says "works"; the names of what it gives are on hover. Folders start folded.
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Check, ChevronDown, ChevronRight } from 'lucide-react'
import { Segment, Segmented, Tag } from '../../../common'
import { colors, fontSize, radius } from '../../../theme'
import type { MenuForest, MenuNode, NodeEffect, NodeState } from './permissions'
import { appKey, isLeaf } from './permissions'

const AppBlock = styled.div`
  border: 1px solid ${colors.border}; border-radius: ${radius.md}; background: ${colors.bg.input}; overflow: hidden;
  & + & { margin-top: 8px; }
`
const AppHead = styled.div`
  display: flex; align-items: center; gap: 8px; padding: 7px 10px; background: ${colors.bg.card};
  border-bottom: 1px solid ${colors.border}; font-size: ${fontSize.sm}; font-weight: 700; color: ${colors.text.primary};
  & .count { font-weight: 500; color: ${colors.text.muted}; flex: 1; }
  & .chev { width: 16px; display: inline-flex; color: ${colors.text.muted}; flex-shrink: 0; border: 0; background: transparent; padding: 0; cursor: pointer; }
  &.folded { border-bottom: 0; }
`
const Row = styled.div<{ $depth: number; $eff: NodeState | null; $folder: boolean }>`
  display: flex; align-items: center; gap: 8px; min-height: 32px; padding: 2px 8px 2px ${({ $depth }) => 8 + $depth * 18}px;
  border-bottom: 1px solid ${colors.border};
  background: ${({ $eff }) => ($eff === 'deny' ? colors.red.bg : $eff === 'allow' ? colors.green.bg : $eff === 'change' ? colors.blue.bg : 'transparent')};
  &:last-child { border-bottom: 0; }
  & .chev { width: 16px; display: inline-flex; color: ${colors.text.muted}; flex-shrink: 0; border: 0; background: transparent; padding: 0; cursor: pointer; }
  & .name { flex: 1; min-width: 0; font-size: ${fontSize.base}; font-weight: ${({ $folder }) => ($folder ? 600 : 400)}; color: ${colors.text.primary};
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  & .count { font-size: ${fontSize.micro}; color: ${colors.text.muted}; white-space: nowrap; }
`
/** the per-line choice in words: a field's look, a line's height */
const Levels = styled(Segmented)`
  height: 24px; & > button { padding: 0 8px; font-size: ${fontSize.micro}; }
`

interface Props {
  forest: MenuForest
  effects: Record<string, NodeEffect>
  onSetState: (key: string, state: NodeState | null) => void
  /** The application the role is made for: its block comes first. */
  firstApp?: string | null
}

const leavesOf = (n: MenuNode): MenuNode[] => (isLeaf(n) ? [n] : n.children.flatMap(leavesOf))

export default function MenuTree({ forest, effects, onSetState, firstApp }: Props) {
  const { t } = useTranslation()
  const [open, setOpen] = useState<Set<string>>(new Set())             // nothing open by default
  const toggle = (key: string) => setOpen((s) => { const n = new Set(s); if (n.has(key)) n.delete(key); else n.add(key); return n })

  const shownOf = (nodes: MenuNode[]) => {
    const leaves = nodes.flatMap(leavesOf)
    return { shown: leaves.filter((l) => effects[l.key]?.visible).length, total: leaves.length }
  }

  const levels = (key: string, own: NodeState | null, none: string, noneTitle: string) => (
    <Levels data-levels={key}>
      <Segment on={own == null} tone="neutral" title={noneTitle} onClick={() => onSetState(key, null)}>{none}</Segment>
      <Segment on={own === 'deny'} tone="red" onClick={() => onSetState(key, 'deny')}>{t('settings.access.levelHidden')}</Segment>
      <Segment on={own === 'allow'} tone="green" onClick={() => onSetState(key, 'allow')}>{t('settings.access.levelRead')}</Segment>
      <Segment on={own === 'change'} tone="blue" onClick={() => onSetState(key, 'change')}>{t('settings.access.levelChange')}</Segment>
    </Levels>
  )

  const renderNode = (n: MenuNode, depth: number): React.ReactNode => {
    const e = effects[n.key] ?? { own: null, inherited: null, visible: null }
    const eff = e.own ?? e.inherited
    const leaf = isLeaf(n)
    const folder = !leaf && n.children.length > 0
    const isOpen = open.has(n.key)
    // what a tick on this entry gives, by name (on hover)
    const gives = leaf && n.needs
      ? [t('settings.access.givesRead'), ...n.needs.read, ...(n.needs.change.length ? ['', t('settings.access.givesChange'), ...n.needs.change] : [])].join('\n')
      : n.targetPerm ?? ''
    const count = folder ? shownOf(n.children) : null
    return (
      <div key={n.key}>
        <Row $depth={depth} $eff={eff} $folder={folder} data-node={n.key}>
          {folder
            ? <button type="button" className="chev" onClick={() => toggle(n.key)} title={isOpen ? t('settings.access.collapse') : t('settings.access.expand')}>{isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</button>
            : <span className="chev" />}
          <span className="name" title={n.id}>{n.label}</span>
          {count && <span className="count">{t('settings.access.shownCount', { shown: count.shown, total: count.total })}</span>}
          {leaf && e.visible && <Tag $tone="green" $sans data-works title={gives}><Check size={11} /> {t('settings.access.works')}</Tag>}
          {levels(n.key, e.own, folder ? t('settings.access.byEntry') : t('settings.access.asFolder'),
            folder ? t('settings.access.byEntryTitle') : t('settings.access.asFolderTitle', { level: word(e.inherited) }))}
        </Row>
        {folder && isOpen && n.children.map((c) => renderNode(c, depth + 1))}
      </div>
    )
  }
  const word = (s: NodeState | null) => (s === 'allow' ? t('settings.access.stateRead') : s === 'change' ? t('settings.access.stateChange') : s === 'deny' ? t('settings.access.stateHidden') : t('settings.access.none'))

  const apps = Object.entries(forest).sort(([a], [b]) => (a === firstApp ? -1 : b === firstApp ? 1 : 0))
  if (apps.length === 0) return <span style={{ fontSize: fontSize.sm, color: colors.text.muted }}>{t('settings.access.noMenus')}</span>
  return (
    <div data-menu-tree>
      {apps.map(([app, roots]) => {
        const { shown, total } = shownOf(roots)
        const own = effects[appKey(app)]?.own ?? null
        const isOpen = open.has(appKey(app))
        return (
          <AppBlock key={app}>
            <AppHead data-node={appKey(app)} className={isOpen ? '' : 'folded'}>
              <button type="button" className="chev" onClick={() => toggle(appKey(app))} title={isOpen ? t('settings.access.collapse') : t('settings.access.expand')}>{isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</button>
              {app} <span className="count">· {t('settings.access.wholeApp')} · {t('settings.access.shownCount', { shown, total })}</span>
              {levels(appKey(app), own, t('settings.access.byEntry'), t('settings.access.levelNone'))}
            </AppHead>
            {isOpen && roots.map((r) => renderNode(r, 0))}
          </AppBlock>
        )
      })}
    </div>
  )
}
