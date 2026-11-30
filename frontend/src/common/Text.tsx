// The small texts every page writes (sdk.ui.SectionTitle / Section / Hint): the uppercase heading over a part of a
// page or of a panel, and the muted line that explains.
import type { ReactNode } from 'react'
import styled from '@emotion/styled'
import { colors, fontSize, fonts } from '../theme'

/** an uppercase heading: *tone* blue inside a panel (what a record says), muted between a page's parts */
export const SectionTitle = styled.div<{ tone?: 'blue' | 'muted' }>`
  display: flex; align-items: center; gap: 8px; font-family: ${fonts.sans}; font-size: ${fontSize.micro}; font-weight: 700;
  letter-spacing: 0.06em; text-transform: uppercase; color: ${(p) => (p.tone === 'muted' ? colors.text.muted : colors.blue.main)};
`
/** a muted line that explains (a hint, "nothing yet", a note under a block) */
export const Hint = styled.div`font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.muted}; line-height: 1.5;`

const Wrap = styled.div`display: flex; flex-direction: column; gap: 6px; min-width: 0; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.primary};
  & ul { margin: 0; padding-left: 18px; }`

/** a titled part: its heading, then what it holds */
export function Section({ title, tone, aside, children }: { title: ReactNode; tone?: 'blue' | 'muted'; aside?: ReactNode; children?: ReactNode }) {
  return (
    <Wrap>
      <SectionTitle tone={tone}><span style={{ flex: 1 }}>{title}</span>{aside}</SectionTitle>
      {children}
    </Wrap>
  )
}
