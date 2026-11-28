// The cutover page's shared pieces: boxes, tables, figures, tags — every colour and size from the theme.
import styled from '@emotion/styled'
import { Card } from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'

type Tone = 'blue' | 'green' | 'orange' | 'red' | 'purple' | 'muted'
const main = (tone: string) => ((colors as unknown as Record<string, { main?: string }>)[tone]?.main ?? colors.text.primary)
const bg = (tone: string) => ((colors as unknown as Record<string, { bg?: string }>)[tone]?.bg ?? colors.bg.input)

export const Wrap = styled.div`display: flex; flex-direction: column; gap: 12px; min-height: 0; flex: 1; overflow: hidden;`
export const Scroll = styled.div`display: flex; flex-direction: column; gap: 12px; min-height: 0; flex: 1; overflow: auto; & > * { flex-shrink: 0; }`
export const Box = styled(Card)`padding: 0; overflow: hidden; display: flex; flex-direction: column; min-height: 0;`
export const Head = styled.div`display: flex; align-items: center; gap: 10px; padding: 8px 14px; border-bottom: 1px solid ${colors.border}; background: ${colors.bg.input}; font-family: ${fonts.sans};
  & .t { font-size: ${fontSize.sm}; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: ${colors.text.primary}; }
  & .n { flex: 1; font-size: ${fontSize.sm}; color: ${colors.text.muted}; }`
export const Table = styled.table`width: 100%; border-collapse: collapse; font-size: ${fontSize.sm}; font-family: ${fonts.sans};
  & th { text-align: left; padding: 6px 8px; font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.05em; color: ${colors.text.muted}; border-bottom: 1px solid ${colors.border}; white-space: nowrap; position: sticky; top: 0; background: ${colors.bg.dropdown}; z-index: 1; }
  & td { padding: 6px 8px; border-bottom: 1px solid ${colors.border}; color: ${colors.text.primary}; vertical-align: middle; }
  & tr.pick td { background: ${colors.blue.bg}; } & tr.row { cursor: pointer; } & tr.row:hover td { background: ${colors.bg.input}; }
  & tr.sec td { background: ${colors.bg.input}; font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.06em; color: ${colors.text.muted}; font-weight: 700; }
  & .num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; } & .mono { font-family: ${fonts.mono}; font-size: ${fontSize.micro}; color: ${colors.text.muted}; white-space: nowrap; }
  & .muted { color: ${colors.text.muted}; } & .crit { box-shadow: inset 3px 0 0 ${colors.red.main}; } & .late { color: ${colors.red.main}; font-weight: 600; }`
export const Tag = styled.span<{ $tone: Tone | string }>`display: inline-block; padding: 1px 8px; border-radius: 999px; font-size: ${fontSize.micro}; font-weight: 600; white-space: nowrap; font-family: ${fonts.sans};
  color: ${(p) => (p.$tone === 'muted' ? colors.text.secondary : main(p.$tone))}; background: ${(p) => (p.$tone === 'muted' ? colors.bg.input : bg(p.$tone))};
  border: 1px solid ${(p) => (p.$tone === 'muted' ? colors.border : 'transparent')};`
export const Stats = styled.div`display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px; flex-shrink: 0;`
export const Stat = styled.div<{ $tone: Tone | string }>`padding: 10px 12px; border-radius: ${radius.lg}; border: 1px solid ${colors.border}; background: ${colors.bg.modal}; font-family: ${fonts.sans};
  & .v { font-size: 1.4rem; font-weight: 700; color: ${(p) => main(p.$tone)}; font-variant-numeric: tabular-nums; }
  & .l { font-size: ${fontSize.micro}; color: ${colors.text.muted}; text-transform: uppercase; letter-spacing: 0.05em; }`
export const Grid2 = styled.div`display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; align-items: start; @media (max-width: 1100px) { grid-template-columns: 1fr; }`
export const Bar = styled.div<{ $pct: number }>`height: 6px; border-radius: 3px; background: ${colors.border}; min-width: 90px; position: relative; overflow: hidden;
  &::after { content: ''; position: absolute; inset: 0 auto 0 0; width: ${(p) => Math.max(0, Math.min(100, p.$pct))}%; background: ${colors.green.main}; }`
export const Fields = styled.div`display: grid; grid-template-columns: 1fr 1fr; gap: 10px 12px; & .wide { grid-column: 1 / -1; }
  & label { display: block; font-size: ${fontSize.micro}; color: ${colors.text.muted}; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 3px; font-family: ${fonts.sans}; }`
export const Area = styled.textarea`width: 100%; min-height: 70px; resize: vertical; padding: 7px 10px; border-radius: ${radius.md}; border: 1px solid ${colors.border}; background: ${colors.bg.input}; color: ${colors.text.primary}; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; box-sizing: border-box;`
export const Line = styled.div`font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.secondary};`
export const Lab = styled.div`font-size: ${fontSize.micro}; color: ${colors.text.muted}; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 3px; font-family: ${fonts.sans};`
export const errorOf = (e: unknown): string => (e instanceof Error ? e.message : String(e))
