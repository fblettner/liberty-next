// A list to pick from, the picked thing shown beside (the "list + panel" of the editors): grouped lines — an icon, a
// title, a short line under it saying what the thing holds — under their group's heading, and the panel that shows
// the picked one with its heading. The App settings' sections, an application page's statuses, notifications,
// topics… (sdk.ui.NavList / NavPanel): one look wherever something is picked from a list.
import { Fragment, type CSSProperties, type ReactNode } from 'react'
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
  /** the title in the code font (an object's name, a key) */
  mono?: boolean
  /** data attributes on the line (`{ 'data-xref-result': id }`) */
  data?: Record<string, string>
}
/** *after*: what follows the group's lines inside the list (a hint, "12 more", a button); *count* at the end of its
 *  heading; *fold*: the group folds — its heading stays, a click opens or closes it (*open*, *onToggle*). */
export interface NavGroup {
  id: string; title?: ReactNode; items: NavItem[]; after?: ReactNode; count?: ReactNode
  fold?: { open: boolean; onToggle: () => void }
}

const List = styled(Card)<{ $width?: string }>`
  flex: 0 0 ${(p) => p.$width ?? 'min(300px, 34%)'}; min-width: 0; padding: 0 10px 10px; display: flex; flex-direction: column; gap: 4px;
  position: sticky; top: 0; overflow: auto; max-height: 100%;
`
const GroupTitle = styled.div`
  display: flex; align-items: center; gap: 6px; padding: 12px 4px 4px; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; font-weight: 600; color: ${colors.text.muted};
  & .n { margin-left: auto; font-weight: 500; font-variant-numeric: tabular-nums; }
`
const FoldTitle = styled.button`
  display: flex; align-items: center; gap: 6px; width: 100%; padding: 12px 4px 4px; border: none; background: transparent; cursor: pointer; text-align: left;
  font-family: ${fonts.sans}; font-size: ${fontSize.sm}; font-weight: 600; color: ${colors.text.muted};
  & .chev { width: 12px; display: inline-flex; justify-content: center; } & .n { margin-left: auto; font-weight: 500; font-variant-numeric: tabular-nums; }
  &:hover { color: ${colors.text.primary}; }
`
const Line = styled.button<{ $on: boolean }>`
  display: flex; align-items: center; gap: 9px; width: 100%; padding: 8px 10px; text-align: left; cursor: pointer; font-family: ${fonts.sans}; flex-shrink: 0;
  border: 1px solid ${(p) => (p.$on ? colors.blue.main : colors.border)}; border-radius: ${radius.md};
  background: ${(p) => (p.$on ? colors.blue.bg : colors.bg.input)};
  & .icon { flex-shrink: 0; display: inline-flex; color: ${colors.blue.main}; }
  & .dot { flex-shrink: 0; width: 7px; height: 7px; border-radius: 50%; background: ${colors.blue.main}; } & .dot.off { background: transparent; }
  & .text { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 1px; }
  & .title { font-size: ${fontSize.sm}; font-weight: 600; color: ${colors.text.primary}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .title.mono { font-family: ${fonts.mono}; }
  & .badge { font-size: ${fontSize.micro}; color: ${colors.text.muted}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .aside { flex-shrink: 0; display: inline-flex; align-items: center; gap: 6px; font-size: ${fontSize.micro}; color: ${colors.text.muted}; }
  &:hover { border-color: ${(p) => (p.$on ? colors.blue.main : colors.blue.border)}; }
`
/** the list and the panel side by side */
export const NavSplit = styled.div`display: flex; gap: 14px; flex: 1; min-height: 0; align-items: flex-start;
  @media (max-width: 900px) { flex-direction: column; align-items: stretch; & > * { flex-basis: auto !important; position: static !important; } }`

const Top = styled.div`position: sticky; top: 0; z-index: 1; display: flex; flex-direction: column; gap: 8px; margin: 0 -10px; padding: 10px 10px 6px;
  /* opaque: the card's tint laid on the page's base — the lines scrolling under it must not show through */
  background: linear-gradient(${colors.bg.card}, ${colors.bg.card}), ${colors.bg.base}; border-bottom: 1px solid ${colors.border};`

/** The grouped list; *value* is the picked line's id. *width*: the list's share (default: 300 px, at most a third).
 *  *header*: what sits at the list's top and stays there (a search, filter chips); *footer*: under the lines. */
export function NavList({ groups, value, onPick, width, empty, header, footer }: {
  groups: NavGroup[]; value: string | null; onPick: (id: string) => void; width?: string; empty?: ReactNode; header?: ReactNode; footer?: ReactNode
}) {
  const any = groups.some((g) => g.items.length || g.fold)
  const dots = groups.some((g) => g.items.some((x) => x.dot))        // a dot on some lines: the others keep its place
  return (
    <List $width={width} data-nav-list>
      {header != null && <Top>{header}</Top>}
      {!any && empty ? <GroupTitle>{empty}</GroupTitle> : groups.map((g) => (
        <Fragment key={g.id}>
          {g.fold ? (
            <FoldTitle type="button" aria-expanded={g.fold.open} onClick={g.fold.onToggle} data-nav-group={g.id}>
              <span className="chev">{g.fold.open ? '▾' : '▸'}</span>{g.title}{g.count != null && <span className="n">{g.count}</span>}
            </FoldTitle>
          ) : g.title != null && g.items.length > 0 && <GroupTitle data-nav-group={g.id}>{g.title}{g.count != null && <span className="n">{g.count}</span>}</GroupTitle>}
          {(!g.fold || g.fold.open) && g.items.map((x) => (
            <Line key={x.id} type="button" $on={x.id === value} data-nav-item={x.id} title={x.hint} onClick={() => onPick(x.id)} {...x.data}>
              {dots && <span className={x.dot ? 'dot' : 'dot off'} />}
              {x.icon && <span className="icon">{x.icon}</span>}
              <span className="text"><span className={x.mono ? 'title mono' : 'title'}>{x.title}</span>{x.sub != null && x.sub !== '' && <span className="badge">{x.sub}</span>}</span>
              {x.aside != null && <span className="aside">{x.aside}</span>}
            </Line>
          ))}
          {(!g.fold || g.fold.open) && g.after}
        </Fragment>
      ))}
      {footer}
    </List>
  )
}

const Side = styled(Card)<{ $beside?: boolean; $fill?: boolean }>`min-width: 0; padding: 0; display: flex; flex-direction: column; overflow: hidden;
  ${(p) => (p.$beside ? 'flex: 1; max-height: 100%;' : p.$fill ? '' : 'flex-shrink: 0;')}  /* among others in a column: its own height, never squeezed */
  ${(p) => (p.$fill ? 'align-self: stretch; min-height: 0;' : '')}`
const SideHead = styled.div`
  display: flex; align-items: center; gap: 8px; padding: 12px 14px; border-bottom: 1px solid ${colors.border}; background: ${colors.bg.input};
  font-family: ${fonts.sans}; font-size: ${fontSize.sm}; font-weight: 600; color: ${colors.text.primary}; text-transform: uppercase; letter-spacing: 0.06em;
  & .icon { color: ${colors.blue.main}; display: inline-flex; }
  & .step { flex-shrink: 0; width: 22px; height: 22px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center;
    background: ${colors.blue.main}; color: #fff; font-size: ${fontSize.micro}; letter-spacing: 0; }
  flex-wrap: wrap; row-gap: 6px;
  & .title { flex: 1 1 auto; min-width: 0; overflow-wrap: anywhere; }
  & .badge { flex: 0 1 auto; min-width: 0; font-weight: 500; text-transform: none; letter-spacing: 0; color: ${colors.text.muted};
    display: inline-flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }
`
const PlainHead = styled.div`
  display: flex; align-items: flex-start; gap: 10px; padding: 14px 16px 0; font-family: ${fonts.sans};
  & .text { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  & .title { font-size: ${fontSize.base}; font-weight: 600; color: ${colors.text.primary}; }
  & .sub { font-size: ${fontSize.sm}; color: ${colors.text.muted}; }
  & .icon { color: ${colors.blue.main}; display: inline-flex; margin-top: 2px; }
  & .badge { flex-shrink: 0; display: inline-flex; align-items: center; gap: 8px; color: ${colors.text.muted}; font-size: ${fontSize.sm}; flex-wrap: wrap; }
`
const PanelBar = styled.div`display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 8px 14px; border-bottom: 1px solid ${colors.border};
  font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.secondary};`
const PanelFoot = styled.div`display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 8px 14px; border-top: 1px solid ${colors.border};
  background: ${colors.bg.input}; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.muted};`
const SideBody = styled.div<{ $wide?: boolean; $flush?: boolean }>`display: flex; flex-direction: column; gap: 12px; overflow: auto; min-height: 0; flex: 1;
  padding: ${(p) => (p.$flush ? '0' : '14px')}; max-width: ${(p) => (p.$wide ? 'none' : '1120px')};`

export interface PanelProps {
  /** none (nor badge, step, icon): no heading strip — a page whose bar above already names what the panel holds */
  icon?: ReactNode; title?: ReactNode
  /** what the panel holds or its actions, at the end of its heading */
  badge?: ReactNode
  /** a step's number before the title (a page that reads as steps: 1, 2, 3…) */
  step?: number
  /** the body as wide as the panel (a grid, a diagram); else it stops at a reading width */
  wide?: boolean
  /** the body without its padding (a grid or a diagram to the edges) */
  flush?: boolean
  style?: CSSProperties
  children?: ReactNode
  /** a plain heading: the title in normal case, *sub* under it, no strip (a card of a dashboard-like page) */
  plain?: boolean
  /** the line under the title (with *plain*) */
  sub?: ReactNode
  /** a bar under the heading (filters, a search, buttons acting on the body) */
  toolbar?: ReactNode
  /** a strip under the body (totals, paging, a note) */
  footer?: ReactNode
  /** as tall as the space it is in (beside a list: down to the page's bottom), its body scrolling — a log, a grid */
  fill?: boolean
  /** data attributes on the panel's card */
  [data: `data-${string}`]: string | undefined
}

/** A card with its heading: icon, title, what it holds or its actions; the content below. */
export function Panel({ icon, title, badge, step, wide, flush, plain, sub, toolbar, footer, fill, style, children, beside, ...data }: PanelProps & { beside?: boolean }) {
  return (
    <Side $beside={beside} $fill={fill} style={style} data-nav-panel={beside ? '' : undefined} data-panel {...data}>
      {title == null && badge == null && step == null && icon == null ? null : plain ? (
        <PlainHead>{icon && <span className="icon">{icon}</span>}<span className="text"><span className="title">{title}</span>{sub != null && sub !== '' && <span className="sub">{sub}</span>}</span>{badge != null && <span className="badge">{badge}</span>}</PlainHead>
      ) : (
        <SideHead>{step != null && <span className="step">{step}</span>}{icon && <span className="icon">{icon}</span>}<span className="title">{title}</span>{badge != null && <span className="badge">{badge}</span>}</SideHead>
      )}
      {toolbar != null && <PanelBar>{toolbar}</PanelBar>}
      {children != null && <SideBody $wide={wide} $flush={flush} style={plain && !flush ? { paddingTop: 10, paddingInline: 16 } : undefined}>{children}</SideBody>}
      {footer != null && <PanelFoot>{footer}</PanelFoot>}
    </Side>
  )
}

/** The panel beside the list: its heading (icon, title, what it holds or its actions) and the picked thing below. */
export function NavPanel(props: PanelProps) {
  return <Panel {...props} beside />
}
