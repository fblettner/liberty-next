// A tree drawn as rows (sdk.ui.TreeRows / TreeRow): the page flattens its tree (each row with its depth), the rows draw
// the indent, the fold mark, the name and what ends the line. A menu, an application's tasks, machines and their parts.
import type { ReactNode } from 'react'
import styled from '@emotion/styled'
import { colors, fontSize, fonts, radius } from '../theme'

/** the rows' frame, scrolling inside (*height*: its height, e.g. 'min(60vh, 560px)'; default fills) */
export const TreeRows = styled.div<{ height?: string }>`
  overflow: auto; border: 1px solid ${colors.border}; border-radius: ${radius.md}; min-height: 0; font-family: ${fonts.sans};
  ${(p) => (p.height ? `height: ${p.height};` : 'flex: 1;')}
`
const Row = styled.div<{ $on?: boolean }>`
  display: flex; gap: 6px; align-items: center; padding: 5px 10px; cursor: pointer; font-size: ${fontSize.sm}; border-bottom: 1px solid ${colors.border};
  color: ${colors.text.primary}; background: ${(p) => (p.$on ? colors.blue.bg : 'transparent')};
  &:hover { background: ${(p) => (p.$on ? colors.blue.bg : colors.bg.input)}; }
  & .tw { width: 16px; flex: none; color: ${colors.text.muted}; text-align: center; }
  & .nm { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .nm.folder { font-weight: 600; }
  & .nm .sub { color: ${colors.text.muted}; font-size: ${fontSize.micro}; font-weight: 400; }
  & .aside { flex: none; display: inline-flex; align-items: center; gap: 8px; color: ${colors.text.muted}; font-size: ${fontSize.micro}; }
`

/** One row: *depth* from 0; *folder* with *open* draws ▾ / ▸ (else ·); *label*, *sub* after it, *aside* at the end. */
export function TreeRow({ depth = 0, folder, open, on, label, sub, aside, onClick, ...rest }: {
  depth?: number; folder?: boolean; open?: boolean; on?: boolean; label: ReactNode; sub?: ReactNode; aside?: ReactNode; onClick?: () => void
} & Record<`data-${string}`, string | undefined>) {
  return (
    <Row $on={on} style={{ paddingLeft: 10 + depth * 18 }} onClick={onClick} role="treeitem" aria-expanded={folder ? !!open : undefined} aria-selected={on} {...rest}>
      <span className="tw">{folder ? (open ? '▾' : '▸') : '·'}</span>
      <span className={folder ? 'nm folder' : 'nm'}>{label}{sub != null && sub !== '' && <span className="sub"> — {sub}</span>}</span>
      {aside != null && <span className="aside">{aside}</span>}
    </Row>
  )
}
