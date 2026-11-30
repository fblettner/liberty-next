// What a thing is, said as label → value (sdk.ui.Facts): the Explorer builder's and the Developer pages' list shared,
// with the layouts the pages need — a list (labels in a column), a grid (each label above its value, as many columns as
// fit), tiles (the figures of a record, a value in bold in its own box), inline (a few facts on one line).
import type { ReactNode } from 'react'
import styled from '@emotion/styled'
import { colors, fontSize, fonts, radius } from '../theme'

export interface Fact {
  label: ReactNode
  value: ReactNode
  /** the value in the code font (an id, a path, a key) */
  mono?: boolean
  /** a value that asks for attention */
  tone?: 'red' | 'orange' | 'green' | 'blue'
  /** a tooltip on the value */
  hint?: string
}
export type FactsLayout = 'list' | 'grid' | 'tiles' | 'inline'

const List = styled.div<{ $label?: string }>`
  display: grid; grid-template-columns: ${(p) => p.$label ?? 'auto'} minmax(0, 1fr); gap: 6px 14px; align-items: baseline;
  font-size: ${fontSize.sm}; font-family: ${fonts.sans};
  & .k { color: ${colors.text.muted}; }
  & > .v { color: ${colors.text.primary}; overflow-wrap: anywhere; min-width: 0; } & .mono { font-family: ${fonts.mono}; }
`
const Grid = styled.div<{ $min?: string }>`
  display: grid; grid-template-columns: repeat(auto-fill, minmax(${(p) => p.$min ?? '180px'}, 1fr)); gap: 10px 16px; font-family: ${fonts.sans};
  & > div { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
  & .k { font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.05em; color: ${colors.text.muted}; }
  & .v { font-size: ${fontSize.sm}; }
`
const Tiles = styled.div<{ $min?: string }>`
  display: grid; grid-template-columns: repeat(auto-fit, minmax(${(p) => p.$min ?? '140px'}, 1fr)); gap: 8px; font-family: ${fonts.sans};
  & > div { padding: 9px 12px; border-radius: ${radius.lg}; border: 1px solid ${colors.border}; background: ${colors.bg.input}; min-width: 0; }
  & .k { display: block; font-size: ${fontSize.micro}; color: ${colors.text.muted}; text-transform: uppercase; letter-spacing: 0.05em; }
  & .v { display: block; font-size: ${fontSize.base}; font-weight: 600; margin-top: 2px; overflow: hidden; text-overflow: ellipsis; }
`
const Inline = styled.div`
  display: flex; gap: 6px 22px; flex-wrap: wrap; font-family: ${fonts.sans}; font-size: ${fontSize.sm};
  & .k { color: ${colors.text.muted}; margin-right: 6px; } & .v { font-weight: 600; }
`
const Value = styled.span<{ $tone?: 'red' | 'orange' | 'green' | 'blue' }>`
  color: ${(p) => (p.$tone ? colors[p.$tone].main : colors.text.primary)}; overflow-wrap: anywhere; min-width: 0;
  &.mono { font-family: ${fonts.mono}; }
`

/** The facts; one left out when it is null / false (a fact that does not apply). *labelWidth*: the list's label column;
 *  *min*: a grid's or the tiles' column width. A list may also be written by hand as its children: `<span className="k">`
 *  label, `<span className="v">` value (`v mono` in the code font), pair after pair. */
export function Facts({ items, children, layout = 'list', labelWidth, min }: {
  items?: (Fact | null | false | undefined)[]; children?: ReactNode; layout?: FactsLayout; labelWidth?: string; min?: string
}) {
  if (children != null) return <List $label={labelWidth} data-facts>{children}</List>
  const shown = (items ?? []).filter(Boolean) as Fact[]
  const value = (f: Fact) => <Value className={`v${f.mono ? ' mono' : ''}`} $tone={f.tone} title={f.hint}>{f.value ?? '—'}</Value>
  if (layout === 'list') {
    return <List $label={labelWidth} data-facts>{shown.map((f, i) => [<span key={`k${i}`} className="k">{f.label}</span>, <span key={`v${i}`}>{value(f)}</span>])}</List>
  }
  const Box = layout === 'grid' ? Grid : layout === 'tiles' ? Tiles : Inline
  return <Box $min={min} data-facts>{shown.map((f, i) => <div key={i}><span className="k">{f.label}</span>{value(f)}</div>)}</Box>
}
