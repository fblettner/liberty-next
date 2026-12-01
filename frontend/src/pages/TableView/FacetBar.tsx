// A screen's counted groups (`Screen.facets`): one chip per group with its count; a click filters the list on the
// group's values, the arrow opens them — each with its count and a box to tick. Logic in services/facets.ts.
import { Fragment, useRef, useState } from 'react'
import styled from '@emotion/styled'
import { ChevronDown } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Checkbox, PortalPanel } from '../../common'
import { pickedOf, type FacetGroup, type Picked } from '../../services/facets'
import { colors, fontSize, fonts, radius } from '../../theme'

const toneColor = (tone: FacetGroup['tone']): string => (tone === 'neutral' ? colors.text.muted : colors[tone].main)

const Bar = styled.div`display: flex; flex-wrap: wrap; align-items: center; gap: 8px;`
const Chip = styled.div<{ $c: string; $state: Picked; $empty: boolean }>`
  display: inline-flex; align-items: stretch; border-radius: ${radius.md}; overflow: hidden;
  border: 1px ${({ $state }) => ($state === 'some' ? 'dashed' : 'solid')} ${({ $state, $c }) => ($state === 'none' ? colors.border : $c)};
  background: ${({ $state, $c }) => ($state === 'all' ? `color-mix(in srgb, ${$c} 16%, transparent)` : 'transparent')};
  opacity: ${({ $empty }) => ($empty ? 0.5 : 1)};
  & > button {
    border: none; background: transparent; cursor: pointer; font-family: ${fonts.sans}; color: ${colors.text.secondary};
    display: inline-flex; align-items: center; gap: 7px; font-size: ${fontSize.sm};
  }
  & > button:hover:not(:disabled) { background: var(--hover-subtle); color: ${colors.text.primary}; }
  & > button:disabled { cursor: default; }
  & .main { padding: 5px 8px 5px 10px; }
  & .caret { padding: 5px 7px; border-left: 1px solid ${colors.border}; }
`
const Dot = styled.span<{ $c: string }>`width: 8px; height: 8px; border-radius: 50%; background: ${({ $c }) => $c}; flex: none;`
const Count = styled.span`font-weight: 600; font-variant-numeric: tabular-nums; color: ${colors.text.primary};`
const Every = styled.button`
  font-size: ${fontSize.sm}; color: ${colors.text.muted}; background: none; border: none; cursor: pointer; padding: 5px 6px; font-family: ${fonts.sans};
  &:hover { color: ${colors.text.primary}; }
`
const Panel = styled.div`padding: 6px; display: flex; flex-direction: column; min-width: 260px; max-height: 360px; overflow-y: auto;`
const Item = styled.label`
  display: flex; align-items: center; gap: 8px; padding: 6px 8px; border-radius: ${radius.sm}; font-size: ${fontSize.sm};
  color: ${colors.text.secondary}; cursor: pointer; font-family: ${fonts.sans};
  &:hover { background: var(--hover-subtle); }
  & .lbl { flex: 1; min-width: 0; display: flex; align-items: center; gap: 8px; }
  & .cnt { font-variant-numeric: tabular-nums; color: ${colors.text.muted}; }
`

function GroupChip({ group, picked, onPick }: { group: FacetGroup; picked: string[]; onPick: (values: string[], on: boolean) => void }) {
  const [open, setOpen] = useState(false)
  const trigger = useRef<HTMLDivElement>(null)
  const values = group.values.map((v) => v.value)
  const state = pickedOf(group, picked)
  const c = toneColor(group.tone)
  return (
    <Fragment>
      <Chip ref={trigger} $c={c} $state={state} $empty={group.count === 0} data-facet={group.id}>
        <button type="button" className="main" disabled={!values.length} onClick={() => onPick(values, state !== 'all')}>
          <Dot $c={c} />{group.label}<Count>{group.count.toLocaleString()}</Count>
        </button>
        <button type="button" className="caret" disabled={!values.length} onClick={() => setOpen((x) => !x)} aria-label={group.label} aria-expanded={open}>
          <ChevronDown size={13} />
        </button>
      </Chip>
      {open && (
        <PortalPanel triggerRef={trigger} onDismiss={() => setOpen(false)} minWidth={260}>
          <Panel>
            <Item>
              <span className="lbl"><Checkbox checked={state === 'all'} indeterminate={state === 'some'} onChange={(v) => onPick(values, v)} /><strong>{group.label}</strong></span>
              <span className="cnt">{group.count.toLocaleString()}</span>
            </Item>
            {group.values.map((v) => (
              <Item key={v.value}>
                <span className="lbl"><Checkbox checked={picked.includes(v.value)} onChange={(on) => onPick([v.value], on)} /><Dot $c={c} />{v.label}</span>
                <span className="cnt">{v.count.toLocaleString()}</span>
              </Item>
            ))}
          </Panel>
        </PortalPanel>
      )}
    </Fragment>
  )
}

export function FacetBar({ groups, picked, onPick, onClear }: {
  groups: FacetGroup[]
  picked: string[]
  onPick: (values: string[], on: boolean) => void
  onClear: () => void
}) {
  const { t } = useTranslation()
  if (groups.length === 0) return null
  return (
    <Bar data-screen-facets>
      {groups.map((g) => <GroupChip key={g.id} group={g} picked={picked} onPick={onPick} />)}
      {picked.length > 0 && <Every type="button" onClick={onClear}>{t('table.facetsAll')}</Every>}
    </Bar>
  )
}
