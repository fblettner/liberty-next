// Several codes ticked as cards (a column's ``checklist``): the lookup's choices gathered under their group, each a card
// with its label and its hint, "n of m ticked" and All / None per group — the way Liberty's own access editors grant.
// The grouping is services/checklist.ts (tested).
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { Check } from 'lucide-react'
import type { ChecklistGroup } from '../../services/checklist'
import { tickGroup } from '../../services/checklist'
import { colors, fontSize, fonts, radius } from '../../theme'

const Box = styled.div`display: flex; flex-direction: column; gap: 12px; font-family: ${fonts.sans};`
const Group = styled.div`border: 1px solid ${colors.border}; border-radius: ${radius.md}; padding: 10px 12px; display: flex; flex-direction: column; gap: 8px;`
const Head = styled.div`
  display: flex; align-items: baseline; gap: 10px; font-size: ${fontSize.sm}; color: ${colors.text.muted};
  & .t { color: ${colors.blue.main}; font-size: ${fontSize.micro}; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; }
  & button { border: 0; background: none; padding: 0; cursor: pointer; color: ${colors.blue.main}; font: inherit; }
  & button:disabled { color: ${colors.text.muted}; cursor: default; }
`
const Cards = styled.div`display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 8px;`
const Card = styled.button<{ $on: boolean }>`
  display: flex; gap: 8px; align-items: flex-start; text-align: left; padding: 8px 10px; cursor: pointer; font-family: ${fonts.sans};
  /* a ticked card says it by its box: its frame only a shade apart, so a long list stays calm to read */
  border-radius: ${radius.sm}; border: 1px solid ${(p) => (p.$on ? colors.blue.border : colors.border)};
  background: ${(p) => (p.$on ? 'var(--hover-subtle)' : 'transparent')}; color: ${colors.text.primary};
  &:hover:not(:disabled) { border-color: ${colors.blue.border}; }
  &:disabled { cursor: default; opacity: 0.8; }
  & .box { flex: none; width: 16px; height: 16px; border-radius: 4px; margin-top: 1px; display: inline-flex; align-items: center; justify-content: center;
    border: 1px solid ${(p) => (p.$on ? colors.blue.main : colors.border)}; background: ${(p) => (p.$on ? colors.blue.main : 'transparent')}; color: white; }
  & .l { font-size: ${fontSize.sm}; font-weight: 600; }
  & .h { font-size: ${fontSize.micro}; color: ${colors.text.muted}; margin-top: 2px; line-height: 1.35; }
`

export function ChecklistField({ groups, codes, disabled, onChange }: {
  groups: ChecklistGroup[]
  codes: string[]
  disabled?: boolean
  onChange: (codes: string[]) => void
}) {
  const { t } = useTranslation()
  const ticked = new Set(codes)
  const flip = (value: string) => onChange(ticked.has(value) ? codes.filter((c) => c !== value) : [...codes, value])
  return (
    <Box data-checklist>
      {groups.map((g) => {
        const n = g.choices.filter((c) => ticked.has(c.value)).length
        return (
          <Group key={g.title || '_'}>
            <Head>
              {g.title && <span className="t">{g.title}</span>}
              <span>{t('dialog.checklist.ticked', { n, m: g.choices.length })}</span>
              <button type="button" disabled={disabled || n === g.choices.length} onClick={() => onChange(tickGroup(codes, g, true))}>{t('dialog.checklist.all')}</button>
              <button type="button" disabled={disabled || n === 0} onClick={() => onChange(tickGroup(codes, g, false))}>{t('dialog.checklist.none')}</button>
            </Head>
            <Cards>
              {g.choices.map((c) => (
                <Card key={c.value} type="button" $on={ticked.has(c.value)} disabled={disabled} onClick={() => flip(c.value)} title={c.value} data-check={c.value}>
                  <span className="box">{ticked.has(c.value) && <Check size={12} />}</span>
                  <span><div className="l">{c.label}</div>{c.hint && <div className="h">{c.hint}</div>}</span>
                </Card>
              ))}
            </Cards>
          </Group>
        )
      })}
    </Box>
  )
}
