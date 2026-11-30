// A page's key figures as tiles (sdk.ui.Stats / Stat): the value large in its tone, what it counts under it, a note
// below; a tile may open what it counts (*onClick*, *on* when that is what the page shows).
import type { ReactNode } from 'react'
import styled from '@emotion/styled'
import { colors, fontSize, fonts, radius } from '../theme'

export type StatTone = 'blue' | 'green' | 'orange' | 'red' | 'purple' | 'neutral'

/** the tiles' row: as many columns as fit (*min*, default 150 px), or *cols* of them (two under 900 px) */
export const Stats = styled.div<{ min?: string; cols?: number }>`
  display: grid; gap: 8px; flex-shrink: 0;
  grid-template-columns: ${(p) => (p.cols ? `repeat(${p.cols}, minmax(0, 1fr))` : `repeat(auto-fit, minmax(${p.min ?? '150px'}, 1fr))`)};
  @media (max-width: 900px) { ${(p) => (p.cols ? 'grid-template-columns: repeat(2, minmax(0, 1fr));' : '')} }
`
const Tile = styled.div<{ $tone: StatTone; $on?: boolean; $click?: boolean; $size?: 'sm' | 'md' | 'lg' }>`
  display: flex; flex-direction: column; gap: 2px; min-width: 0; text-align: left; padding: 10px 12px; border-radius: ${radius.lg}; font-family: ${fonts.sans};
  border: 1px solid ${(p) => (p.$on && p.$tone !== 'neutral' ? colors[p.$tone].main : colors.border)};
  background: ${(p) => (p.$on && p.$tone !== 'neutral' ? colors[p.$tone].bg : colors.bg.modal)};
  cursor: ${(p) => (p.$click ? 'pointer' : 'default')};
  ${(p) => (p.$click ? `&:hover { border-color: ${p.$tone === 'neutral' ? colors.blue.border : colors[p.$tone].border}; }` : '')}
  & .v { font-size: ${(p) => (p.$size === 'sm' ? fontSize.base : p.$size === 'lg' ? '1.6rem' : '1.4rem')}; font-weight: ${(p) => (p.$size === 'sm' ? 600 : 700)};
    color: ${(p) => (p.$tone === 'neutral' ? colors.text.primary : colors[p.$tone].main)}; font-variant-numeric: tabular-nums; line-height: 1.2;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  & .l { font-size: ${fontSize.micro}; color: ${colors.text.muted}; text-transform: uppercase; letter-spacing: 0.05em; }
  & .n { font-size: ${fontSize.micro}; color: ${colors.text.secondary}; margin-top: 2px; }
`

const TileButton = Tile.withComponent('button')

/** One figure: *value* (a number already formatted, a word, '—' when unknown), *label*, *note*; *size* sm for a word. */
export function Stat({ value, label, note, tone = 'blue', on, onClick, size, title, ...rest }: {
  value: ReactNode; label: ReactNode; note?: ReactNode; tone?: StatTone; on?: boolean; onClick?: () => void
  size?: 'sm' | 'md' | 'lg'; title?: string
} & Record<`data-${string}`, string | undefined>) {
  const body = <><span className="v">{value ?? '—'}</span><span className="l">{label}</span>{note != null && note !== '' && <span className="n">{note}</span>}</>
  return onClick
    ? <TileButton type="button" $tone={tone} $on={on} $click $size={size} title={title} onClick={onClick} aria-pressed={on} {...rest}>{body}</TileButton>
    : <Tile $tone={tone} $size={size} title={title} {...rest}>{body}</Tile>
}
