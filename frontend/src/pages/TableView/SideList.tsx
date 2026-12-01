// A screen's list beside its rows (`Screen.side`): the values of one filter column in groups — each a line with its
// value, its label, its count and a short note (`26 gaps`) — and *All* on top; a click lists the rows holding that
// value. The groups come from the side query, read by services/facets.ts (the facets' shape, plus NOTE).
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import type { FacetGroup } from '../../services/facets'
import { colors, fontSize, fonts, radius } from '../../theme'

const Box = styled.nav`
  width: 270px; flex: none; min-height: 0; display: flex; flex-direction: column; overflow: hidden;
  border: 1px solid ${colors.border}; border-radius: ${radius.lg}; background: ${colors.bg.card}; font-family: ${fonts.sans};
`
const Body = styled.div`flex: 1; min-height: 0; overflow-y: auto; padding-bottom: 6px;`
const Heading = styled.div`
  padding: 10px 14px 4px; font-size: ${fontSize.micro}; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: ${colors.text.muted};
`
const Line = styled.button<{ $on: boolean }>`
  display: flex; flex-direction: column; gap: 1px; width: 100%; padding: 7px 14px; text-align: left; cursor: pointer; border: none;
  border-left: 2px solid ${({ $on }) => ($on ? colors.blue.main : 'transparent')};
  background: ${({ $on }) => ($on ? 'var(--hover-subtle)' : 'transparent')}; color: ${colors.text.primary}; font-family: ${fonts.sans};
  &:hover { background: var(--hover-subtle); }
  & .top { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; }
  & .v { font-family: ${fonts.mono}; font-size: ${fontSize.sm}; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .n { font-family: ${fonts.mono}; font-size: ${fontSize.micro}; color: ${colors.text.muted}; white-space: nowrap; flex: none; }
  & .note { color: ${colors.orange.main}; }
  & .l { font-size: ${fontSize.micro}; color: ${colors.text.muted}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
`
const All = styled(Line)`
  margin: 8px 8px 4px; width: auto; border-radius: ${radius.md}; border: 1px solid ${({ $on }) => ($on ? colors.blue.border : colors.border)};
  background: ${({ $on }) => ($on ? colors.blue.bg : 'transparent')};
  & .top { font-weight: 600; font-size: ${fontSize.sm}; }
`

export function SideList({ groups, total, picked, onPick }: {
  groups: FacetGroup[]; total: number | null; picked: string; onPick: (value: string) => void
}) {
  const { t } = useTranslation()
  return (
    <Box data-side-list>
      <All type="button" $on={!picked} onClick={() => onPick('')} data-side-value="">
        <span className="top"><span>{t('table.sideAll')}</span>{total !== null && <span className="n">{total.toLocaleString()}</span>}</span>
      </All>
      <Body>
        {groups.map((g) => (
          <div key={g.id}>
            {g.label && <Heading>{g.label}</Heading>}
            {g.values.map((v) => (
              <Line key={v.value} type="button" $on={picked === v.value} onClick={() => onPick(picked === v.value ? '' : v.value)} data-side-value={v.value}>
                <span className="top"><span className="v" title={v.value}>{v.value}</span>
                  <span className="n">{v.count.toLocaleString()}{v.note && <span className="note"> · {v.note}</span>}</span></span>
                {v.label && v.label !== v.value && <span className="l" title={v.label}>{v.label}</span>}
              </Line>
            ))}
          </div>
        ))}
      </Body>
    </Box>
  )
}
