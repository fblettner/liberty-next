// Two to a few choices side by side, one picked (sdk.ui.Segmented / Segment): a view (analyses | dashboards), a mode
// (an existing role | a new one), a state (allow | deny). The Explorer's control, shared by the builders and the pages.
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import styled from '@emotion/styled'
import { colors, fontSize, fonts, radius } from '../theme'

export type SegmentTone = 'blue' | 'green' | 'red' | 'orange' | 'purple' | 'neutral'

/** the choices' frame — by default a field's height (32 px: an input, a dropdown, a button), so it lines up with what
 *  stands beside it; *small*: icon-sized segments (a tree's per-line state); *tall*: 34 px, the filter bars' fields */
export const Segmented = styled.div<{ small?: boolean; tall?: boolean }>`
  display: inline-flex; flex-shrink: 0; align-self: flex-start; border: 1px solid ${colors.border}; overflow: hidden;
  border-radius: ${(p) => (p.small ? radius.sm : radius.md)}; background: ${(p) => (p.small ? colors.bg.card : 'transparent')};
  ${(p) => (p.small ? '' : `height: ${p.tall ? 34 : 32}px; box-sizing: border-box;`)}
  & > button { ${(p) => (p.small ? 'width: 26px; height: 22px; padding: 0; justify-content: center;' : `height: 100%; padding: 0 ${p.tall ? 12 : 10}px;`)} }
`
const Btn = styled.button<{ $on?: boolean; $tone?: SegmentTone }>`
  display: inline-flex; align-items: center; gap: 5px; padding: 5px 10px; border: 0; cursor: pointer; white-space: nowrap;
  font-size: ${fontSize.sm}; font-family: ${fonts.sans};
  background: ${({ $on, $tone }) => (!$on ? 'transparent' : $tone === 'neutral' ? colors.bg.input : colors[$tone ?? 'blue'].bg)};
  color: ${({ $on, $tone }) => (!$on ? colors.text.muted : !$tone || $tone === 'neutral' ? colors.text.primary : colors[$tone].main)};
  font-weight: ${({ $on }) => ($on ? 600 : 400)};
  & + & { border-left: 1px solid ${colors.border}; }
  &:hover:not(:disabled) { color: ${colors.text.primary}; }
  &:disabled { opacity: 0.5; cursor: default; }
`

/** One choice: *on* when picked, in its *tone* (blue by default; green / red for allow / deny…). */
export function Segment({ on, tone, icon, children, ...rest }: {
  on?: boolean; tone?: SegmentTone; icon?: ReactNode; children?: ReactNode
} & Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'children'>) {
  return <Btn type="button" $on={on} $tone={tone} aria-pressed={on} {...rest}>{icon}{children}</Btn>
}
