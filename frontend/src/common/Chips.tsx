// Chips to pick from: one or several of a few choices on a line — a filter with its count (All 62 · Unread 56 · 213 –
// Rejected 19), a scope, a kind. The pill of the scope bar, shared (sdk.ui.Chip / Chips): one look wherever a page
// narrows what it shows by a click.
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import styled from '@emotion/styled'
import { colors, fontSize, fonts } from '../theme'

export type ChipTone = 'blue' | 'green' | 'orange' | 'red' | 'purple' | 'neutral'

/** the chips' line (wraps) */
export const Chips = styled.div`display: flex; flex-wrap: wrap; gap: 6px; align-items: center;`

const Pill = styled.button<{ $on?: boolean; $tone?: ChipTone }>`
  display: inline-flex; align-items: center; gap: 6px; height: 28px; padding: 0 11px; border-radius: 999px; cursor: pointer; flex-shrink: 0;
  border: 1px solid ${({ $on }) => ($on ? colors.blue.border : colors.border)};
  background: ${({ $on }) => ($on ? colors.blue.bg : 'transparent')};
  color: ${({ $on }) => ($on ? colors.blue.main : colors.text.secondary)};
  font-size: ${fontSize.sm}; font-family: ${fonts.sans}; white-space: nowrap;
  & svg { color: ${({ $on }) => ($on ? colors.blue.main : colors.text.muted)}; }
  & .count { font-weight: 600; font-variant-numeric: tabular-nums;
    color: ${({ $tone }) => ($tone && $tone !== 'neutral' ? colors[$tone].main : colors.blue.main)}; }
  & .x { font-size: 14px; line-height: 1; color: ${colors.text.muted}; margin-left: 2px; }
  &:hover .x { color: ${colors.red.main}; }
  &:hover { color: ${colors.text.primary}; }
  &:disabled { opacity: 0.4; cursor: not-allowed; }
`

/** One chip: *on* when picked; *count* drawn after its text, in the chip's *tone* (red for failures…). */
/** *onRemove*: the chip is a value that may be taken out — by its ×, the chip's own click staying what *onClick* says. */
export function Chip({ on, count, tone, icon, onRemove, removeTitle, children, ...rest }: {
  on?: boolean; count?: ReactNode; tone?: ChipTone; icon?: ReactNode; onRemove?: () => void; removeTitle?: string; children?: ReactNode
} & Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'children'>) {
  return (
    <Pill type="button" $on={on} $tone={tone} aria-pressed={onRemove ? undefined : on} {...rest}>
      {icon}{children}{count != null && <span className="count">{count}</span>}
      {onRemove && <span className="x" aria-hidden title={removeTitle} data-chip-remove=""
        onClick={(e) => { e.stopPropagation(); onRemove() }}>×</span>}
    </Pill>
  )
}
