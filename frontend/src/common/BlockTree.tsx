// An outline of nested parts — a block of a document (a column holding rows holding texts and fields…), a form's
// layout: each part on its line, indented under its parent, its kind as a tag, what it says beside; one picked.
// It draws; what a part is and how the tree changes (add, move, wrap…) is the page's.
import styled from '@emotion/styled'
import type { ReactNode } from 'react'
import { colors, fonts, fontSize } from '../theme'

export interface BlockNode {
  /** where the part is (its path from the root, e.g. "0.1"): the value picked */
  key: string
  /** what kind of part (text, row, field…): a tag */
  kind: string
  /** what it says / holds */
  label?: ReactNode
  /** a quieter line beside (a condition, a count) */
  sub?: ReactNode
  children?: BlockNode[]
}

const Wrap = styled.div`display: flex; flex-direction: column; gap: 2px; font-family: ${fonts.sans}; font-size: ${fontSize.sm};`
const Line = styled.button<{ $on: boolean }>`display: flex; align-items: center; gap: 8px; padding: 5px 8px; border-radius: 8px; cursor: pointer; text-align: left;
  font: inherit; color: ${colors.text.primary}; border: 1px solid ${(p) => (p.$on ? colors.blue.main : 'transparent')}; width: 100%;
  background: ${(p) => (p.$on ? colors.blue.bg : 'transparent')}; &:hover { background: var(--hover-subtle); }
  & .k { font-size: 10.5px; padding: 1px 6px; border-radius: 5px; border: 1px solid ${colors.border}; color: ${colors.text.secondary}; flex: none; }
  & .l { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; } & .s { color: ${colors.text.muted}; font-size: 11.5px; white-space: nowrap; }`

/** the outline of *root*; *kindLabel* says a kind in the reader's words */
export function BlockTree({ root, picked, onPick, kindLabel = (k) => k }: { root: BlockNode; picked: string | null; onPick: (key: string) => void
  kindLabel?: (kind: string) => string }) {
  const draw = (n: BlockNode, depth: number): ReactNode => (
    <div key={n.key || 'root'}>
      <Line type="button" $on={picked === n.key} style={{ paddingLeft: 8 + depth * 16 }} onClick={() => onPick(n.key)} data-block-node={n.key}>
        <span className="k">{kindLabel(n.kind)}</span>{n.label != null && <span className="l">{n.label}</span>}{n.sub != null && <span className="s">{n.sub}</span>}
      </Line>
      {(n.children ?? []).map((c) => draw(c, depth + 1))}
    </div>)
  return <Wrap data-block-tree>{draw(root, 0)}</Wrap>
}
