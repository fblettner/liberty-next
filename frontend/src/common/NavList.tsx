// A list to pick from, the picked thing shown beside (the "list + panel" of the editors): grouped lines — an icon, a
// title, a short line under it saying what the thing holds — under their group's heading, and the panel that shows
// the picked one with its heading. The App settings' sections, an application page's statuses, notifications,
// topics… (sdk.ui.NavList / NavPanel): one look wherever something is picked from a list.
import { Fragment, type ReactNode } from 'react'
import styled from '@emotion/styled'
import { Card } from './Card'
import { colors, fontSize, fonts, radius } from '../theme'

export interface NavItem {
  id: string
  title: ReactNode
  /** the short line under the title (what the thing holds, its state) */
  sub?: ReactNode
  icon?: ReactNode
  /** drawn at the end of the line (a count, a tag, a time) */
  aside?: ReactNode
  /** a dot before the title (an unread message…) */
  dot?: boolean
  /** a tooltip */
  hint?: string
}
export interface NavGroup { id: string; title?: ReactNode; items: NavItem[] }

const List = styled(Card)<{ $width?: string }>`
  flex: 0 0 ${(p) => p.$width ?? 'min(300px, 34%)'}; min-width: 0; padding: 0 10px 10px; display: flex; flex-direction: column; gap: 4px;
  position: sticky; top: 0; overflow: auto; max-height: 100%;
`
const GroupTitle = styled.div`
  padding: 12px 4px 4px; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; font-weight: 600; color: ${colors.text.muted};
`
const Line = styled.button<{ $on: boolean }>`
  display: flex; align-items: center; gap: 9px; width: 100%; padding: 8px 10px; text-align: left; cursor: pointer; font-family: ${fonts.sans}; flex-shrink: 0;
  border: 1px solid ${(p) => (p.$on ? colors.blue.main : colors.border)}; border-radius: ${radius.md};
  background: ${(p) => (p.$on ? colors.blue.bg : colors.bg.input)};
  & .icon { flex-shrink: 0; display: inline-flex; color: ${colors.blue.main}; }
  & .dot { flex-shrink: 0; width: 7px; height: 7px; border-radius: 50%; background: ${colors.blue.main}; } & .dot.off { background: transparent; }
  & .text { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 1px; }
  & .title { font-size: ${fontSize.sm}; font-weight: 600; color: ${colors.text.primary}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .badge { font-size: ${fontSize.micro}; color: ${colors.text.muted}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .aside { flex-shrink: 0; display: inline-flex; align-items: center; gap: 6px; font-size: ${fontSize.micro}; color: ${colors.text.muted}; }
  &:hover { border-color: ${(p) => (p.$on ? colors.blue.main : colors.blue.border)}; }
`
/** the list and the panel side by side */
export const NavSplit = styled.div`display: flex; gap: 14px; flex: 1; min-height: 0; align-items: flex-start;
  @media (max-width: 900px) { flex-direction: column; align-items: stretch; & > * { flex-basis: auto !important; position: static !important; } }`

/** The grouped list; *value* is the picked line's id. *width*: the list's share (default: 300 px, at most a third). */
export function NavList({ groups, value, onPick, width, empty }: {
  groups: NavGroup[]; value: string | null; onPick: (id: string) => void; width?: string; empty?: ReactNode
}) {
  const any = groups.some((g) => g.items.length)
  const dots = groups.some((g) => g.items.some((x) => x.dot))        // a dot on some lines: the others keep its place
  return (
    <List $width={width} data-nav-list>
      {!any && empty ? <GroupTitle>{empty}</GroupTitle> : groups.map((g) => (
        <Fragment key={g.id}>
          {g.title != null && g.items.length > 0 && <GroupTitle>{g.title}</GroupTitle>}
          {g.items.map((x) => (
            <Line key={x.id} type="button" $on={x.id === value} data-nav-item={x.id} title={x.hint} onClick={() => onPick(x.id)}>
              {dots && <span className={x.dot ? 'dot' : 'dot off'} />}
              {x.icon && <span className="icon">{x.icon}</span>}
              <span className="text"><span className="title">{x.title}</span>{x.sub != null && x.sub !== '' && <span className="badge">{x.sub}</span>}</span>
              {x.aside != null && <span className="aside">{x.aside}</span>}
            </Line>
          ))}
        </Fragment>
      ))}
    </List>
  )
}

const Side = styled(Card)`flex: 1; min-width: 0; padding: 0; display: flex; flex-direction: column; overflow: hidden; max-height: 100%;`
const SideHead = styled.div`
  display: flex; align-items: center; gap: 8px; padding: 12px 14px; border-bottom: 1px solid ${colors.border}; background: ${colors.bg.input};
  font-family: ${fonts.sans}; font-size: ${fontSize.sm}; font-weight: 600; color: ${colors.text.primary}; text-transform: uppercase; letter-spacing: 0.06em;
  & .icon { color: ${colors.blue.main}; display: inline-flex; }
  & .title { flex: 1; min-width: 0; }
  & .badge { font-weight: 500; text-transform: none; letter-spacing: 0; color: ${colors.text.muted}; display: inline-flex; align-items: center; gap: 8px; }
`
const SideBody = styled.div<{ $wide?: boolean }>`padding: 14px; display: flex; flex-direction: column; gap: 12px; overflow: auto; min-height: 0;
  max-width: ${(p) => (p.$wide ? 'none' : '1120px')};`

/** The panel beside the list: its heading (icon, title, what it holds or its actions) and the picked thing below. */
export function NavPanel({ icon, title, badge, wide, children }: { icon?: ReactNode; title: ReactNode; badge?: ReactNode; wide?: boolean; children: ReactNode }) {
  return (
    <Side data-nav-panel>
      <SideHead>{icon && <span className="icon">{icon}</span>}<span className="title">{title}</span>{badge != null && <span className="badge">{badge}</span>}</SideHead>
      <SideBody $wide={wide}>{children}</SideBody>
    </Side>
  )
}
