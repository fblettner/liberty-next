// What a check found, one line each (sdk.ui.Findings / Finding): its level said by a colour — a dot, or a card with a
// coloured edge and the level's word — the area it concerns, then the sentence. A database's findings, a licence
// analysis's risks, a consistency check.
import type { ReactNode } from 'react'
import styled from '@emotion/styled'
import { colors, fontSize, fonts, radius } from '../theme'

export type FindingTone = 'green' | 'blue' | 'orange' | 'red' | 'purple' | 'neutral'

/** the findings' column */
export const Findings = styled.div`display: flex; flex-direction: column; gap: 8px; min-width: 0;`

const tone = (t: FindingTone) => (t === 'neutral' ? colors.text.muted : colors[t].main)
const Line = styled.div<{ $tone: FindingTone; $card?: boolean }>`
  display: flex; gap: 10px; align-items: baseline; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.primary}; line-height: 1.45; min-width: 0;
  ${(p) => (p.$card ? `padding: 8px 10px; border-radius: ${radius.md}; border: 1px solid ${colors.border}; border-left: 3px solid ${tone(p.$tone)};` : '')}
  & .dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; transform: translateY(-1px); background: ${(p) => tone(p.$tone)}; }
  & .lv { flex-shrink: 0; min-width: 62px; font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.05em; font-weight: 700; color: ${(p) => tone(p.$tone)}; }
  & .area { flex-shrink: 0; min-width: 130px; font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.05em; color: ${colors.text.muted}; }
  & .said { flex: 1; min-width: 0; overflow-wrap: anywhere; }
`

/** One finding: *tone* its level's colour; *label* the level's word (RISK, FINE…); *area* what it concerns; *card*: on a
 *  card with a coloured edge (else a dot before it). */
export function Finding({ tone: t, label, area, card, children, ...rest }: {
  tone: FindingTone; label?: ReactNode; area?: ReactNode; card?: boolean; children: ReactNode
} & Record<`data-${string}`, string | undefined>) {
  return (
    <Line $tone={t} $card={card} {...rest}>
      {!card && <span className="dot" />}
      {label != null && <span className="lv">{label}</span>}
      {area != null && <span className="area">{area}</span>}
      <span className="said">{children}</span>
    </Line>
  )
}
