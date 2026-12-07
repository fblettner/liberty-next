// The cutover page's shared pieces: boxes, tables, figures, tags, a task's details and its file — every colour and size
// from the theme.
import type { ReactNode } from 'react'
import styled from '@emotion/styled'
import { Paperclip } from 'lucide-react'
import { Card } from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'
import { fileLink, shortAfter, TOLD_TONE, type Task, type Told } from '../../services/cutover'

type Tone = 'blue' | 'green' | 'orange' | 'red' | 'purple' | 'muted'
const main = (tone: string) => ((colors as unknown as Record<string, { main?: string }>)[tone]?.main ?? colors.text.primary)
const bg = (tone: string) => ((colors as unknown as Record<string, { bg?: string }>)[tone]?.bg ?? colors.bg.input)

export const Wrap = styled.div`display: flex; flex-direction: column; gap: 12px; min-height: 0; flex: 1; overflow: hidden;`
export const Scroll = styled.div`display: flex; flex-direction: column; gap: 12px; min-height: 0; flex: 1; overflow: auto; & > * { flex-shrink: 0; }`
// a card without a heading (a heading's card is the shared Panel)
export const Box = styled(Card)`padding: 0; overflow: hidden; display: flex; flex-direction: column; min-height: 0;`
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
export const Grid2 = styled.div`display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; align-items: start; @media (max-width: 1100px) { grid-template-columns: 1fr; }`
export const Bar = styled.div<{ $pct: number }>`height: 6px; border-radius: 3px; background: ${colors.border}; min-width: 90px; position: relative; overflow: hidden;
  &::after { content: ''; position: absolute; inset: 0 auto 0 0; width: ${(p) => Math.max(0, Math.min(100, p.$pct))}%; background: ${colors.green.main}; }`
// minmax(0, 1fr): a column never grows to its content (a long section or owner name), it is cut with an ellipsis
export const Fields = styled.div`display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 10px 12px; & .wide { grid-column: 1 / -1; } & > div { min-width: 0; }
  & label { display: block; font-size: ${fontSize.micro}; color: ${colors.text.muted}; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 3px; font-family: ${fonts.sans}; }`
// a group of a form (the task panel's Task, Planning, People…): its title with a dot of its colour, its fields below
const GroupBox = styled.section`border: 1px solid ${colors.border}; border-radius: ${radius.md}; padding: 10px 12px 12px; background: ${colors.bg.card};
  & > h4 { margin: 0 0 8px; display: flex; align-items: center; gap: 8px; font-size: ${fontSize.sm}; font-weight: 600; font-family: ${fonts.sans}; color: ${colors.text.primary}; }
  & > h4 > i { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }`
export function Group({ title, tone, children, ...data }: { title: string; tone: string; children: ReactNode } & Record<`data-${string}`, string>) {
  return <GroupBox {...data}><h4><i style={{ background: tone }} />{title}</h4>{children}</GroupBox>
}
export const Area = styled.textarea`width: 100%; min-height: 70px; resize: vertical; padding: 7px 10px; border-radius: ${radius.md}; border: 1px solid ${colors.border}; background: ${colors.bg.input}; color: ${colors.text.primary}; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; box-sizing: border-box;`
export const Line = styled.div`font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.secondary};`
export const Lab = styled.div`font-size: ${fontSize.micro}; color: ${colors.text.muted}; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 3px; font-family: ${fonts.sans};`
export const errorOf = (e: unknown): string => (e instanceof Error ? e.message : String(e))

const Link = styled.a`display: inline-flex; align-items: center; gap: 4px; max-width: 100%; min-width: 0; color: ${colors.blue.main}; text-decoration: none; font-family: ${fonts.sans};
  &:hover { text-decoration: underline; } & > span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }`
const Plain = styled.span`display: inline-flex; align-items: center; gap: 4px; max-width: 100%; min-width: 0; color: ${colors.text.secondary}; font-family: ${fonts.sans};
  & > span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }`

/** A task's file: its name, a link (a new tab) when it holds a safe http(s) address — the whole text as its tip. */
export function FileLink({ text, size = 12 }: { text: string | null | undefined; size?: number }) {
  const f = fileLink(text)
  if (!f.name) return null
  return f.url
    ? <Link href={f.url} target="_blank" rel="noopener noreferrer" title={String(text)} onClick={(e) => e.stopPropagation()} data-co-file><Paperclip size={size} /><span>{f.name}</span></Link>
    : <Plain title={String(text)} data-co-file><Paperclip size={size} /><span>{f.name}</span></Plain>
}

/** A task's application and entity as compact tags, and its file — under its title on a board's row. */
export function Details({ x }: { x: Task }) {
  if (!x.application && !x.entity && !x.file) return null
  return (
    <div style={{ display: 'flex', gap: 4, alignItems: 'center', flexWrap: 'wrap', marginTop: 2, fontSize: fontSize.micro, minWidth: 0 }}>
      {x.application && <Tag $tone="blue" data-co-app>{x.application}</Tag>}
      {x.entity && <Tag $tone="muted" data-co-entity>{x.entity}</Tag>}
      {x.file && <span style={{ minWidth: 0, maxWidth: 260, display: 'inline-flex' }}><FileLink text={x.file} size={11} /></span>}
    </div>
  )
}

/** A dot of a tone (green, orange, red… of the theme). */
export const Dot = styled.i<{ $tone: string }>`width: 8px; height: 8px; border-radius: 50%; display: inline-block; flex-shrink: 0; background: ${(p) => main(p.$tone)};`

/** How a person is told when a task of theirs may start: a dot of its tone and its words. */
export function ToldMark({ told, label }: { told: Told; label: string }) {
  return <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center', whiteSpace: 'nowrap', fontFamily: fonts.sans }} data-co-told={told}><Dot $tone={TOLD_TONE[told]} />{label}</span>
}

/** What a task waits for in a row: its first codes and "+n" — the whole list as the tip. */
export function After({ after }: { after: string | null | undefined }) {
  const a = shortAfter(after)
  return <span title={a.more ? String(after) : undefined}>{a.shown}{a.more ? ` +${a.more}` : ''}</span>
}
