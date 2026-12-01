// A figure card — the one look of a figure across Liberty: a dashboard's figure and stat widgets and the figure a page
// draws (sdk.Kpi). A coloured edge says what it is about, the label is small and uppercase, the value large, a change
// line (good, bad or neutral) and a hint under it; a click opens what is behind the figure when it has somewhere to go.
import type { ReactNode } from 'react'
import styled from '@emotion/styled'
import { colors, fontSize, fonts, radius, shadow } from '../theme'

const TONES: Record<string, string> = {
  blue: colors.blue.main, green: colors.green.main, red: colors.red.main, orange: colors.orange.main,
  purple: colors.purple.main, yellow: colors.yellow.main, muted: colors.text.muted,
}

/** A theme colour name (or a CSS colour) as the edge's colour. */
export function figureTone(tone: string | null | undefined): string | undefined {
  return tone ? TONES[tone] ?? tone : undefined
}

const Tile = styled.button<{ $click: boolean; $edge?: string; $small?: boolean }>`
  text-align: left; padding: 14px 16px; border-radius: ${radius.lg}; border: 1px solid ${colors.border};
  border-left: 3px solid ${(p) => p.$edge ?? colors.border}; background: var(--bg-modal); font-family: ${fonts.sans};
  color: ${colors.text.primary}; cursor: ${(p) => (p.$click ? 'pointer' : 'default')}; min-width: 0; width: 100%; height: 100%;
  display: flex; flex-direction: column; justify-content: center; gap: 2px;
  box-shadow: ${shadow.sm}; transition: border-color 0.15s ease, transform 0.15s ease, box-shadow 0.15s ease;
  &:hover { ${(p) => (p.$click ? `border-color: ${colors.blue.border}; transform: translateY(-1px); box-shadow: ${shadow.md};` : '')} }
  &:focus-visible { outline: 2px solid ${colors.blue.border}; outline-offset: 2px; }
  & .l { font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.05em; color: ${colors.text.muted}; }
  & .v { font-size: clamp(20px, 2.2vw, 26px); font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; letter-spacing: -0.01em;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  & .c { font-size: ${fontSize.sm}; margin-top: 2px; display: flex; gap: 6px; align-items: baseline; color: ${colors.text.muted}; flex-wrap: wrap; }
  & .good { color: ${colors.green.main}; font-weight: 600; } & .bad { color: ${colors.red.main}; font-weight: 600; } & .flat { color: ${colors.text.muted}; font-weight: 600; }
  & .h { font-size: ${fontSize.sm}; color: ${colors.text.muted}; margin-top: 4px; line-height: 1.4; }
  ${(p) => (p.$small ? `padding: 10px 14px; gap: 0; & .v { font-size: 17px; margin-top: 2px; } & .h { margin-top: 2px; font-size: ${fontSize.micro}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }` : '')}
`

export interface FigureTileProps {
  label?: ReactNode
  value: ReactNode
  /** the change against a previous value: its text and whether it is good, bad or neither */
  change?: { text: ReactNode; feel: 'good' | 'bad' | 'flat'; after?: ReactNode }
  /** a line under the figure */
  hint?: ReactNode
  /** the coloured edge: a theme colour name (blue, green, red, orange, purple, yellow, muted) or a CSS colour */
  tone?: string | null
  /** what a click opens (the rows behind the figure) */
  onClick?: () => void
  title?: string
  /** a small card (a row of health tiles): a smaller figure, its line kept to one */
  small?: boolean
}

export function FigureTile({ label, value, change, hint, tone, onClick, title, small }: FigureTileProps) {
  return (
    <Tile type="button" $click={!!onClick} $edge={figureTone(tone)} $small={small} onClick={onClick} title={title} tabIndex={onClick ? 0 : -1} data-figure>
      {label != null && label !== '' && <div className="l">{label}</div>}
      <div className="v">{value}</div>
      {change && <div className="c"><span className={change.feel}>{change.text}</span>{change.after != null && <span>{change.after}</span>}</div>}
      {hint != null && hint !== '' && <div className="h">{hint}</div>}
    </Tile>
  )
}
