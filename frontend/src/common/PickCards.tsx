// Cards to pick one thing from (sdk.ui.PickCards): a template with its description and source, a source, a connector,
// a product… — its name, a tag, a line saying what it is; filtered by a few letters when there are many.
import { useState, type ReactNode } from 'react'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { colors, fontSize, fonts, radius } from '../theme'
import { Input } from './Input'
import { Tag } from './Tag'

export interface PickCard {
  id: string
  title: ReactNode
  /** the line under the title */
  sub?: ReactNode
  /** a tag after the title (a source, a kind) */
  tag?: ReactNode
  icon?: ReactNode
  /** the title in the code font (a name, an id) */
  mono?: boolean
  disabled?: boolean
  /** words the filter also looks in */
  search?: string
}

const Wrap = styled.div`display: flex; flex-direction: column; gap: 8px; min-width: 0;`
const Cards = styled.div<{ $min?: string; $max?: string }>`display: grid; grid-template-columns: repeat(auto-fill, minmax(${(p) => p.$min ?? '260px'}, 1fr)); gap: 8px;
  ${(p) => (p.$max ? `max-height: ${p.$max}; overflow: auto;` : '')}`
const Card = styled.button<{ $on: boolean }>`display: flex; flex-direction: column; gap: 3px; text-align: left; padding: 9px 11px; cursor: pointer; border-radius: ${radius.md};
  font-family: ${fonts.sans}; color: ${colors.text.primary}; min-width: 0;
  border: 1px solid ${(p) => (p.$on ? colors.blue.main : colors.border)}; background: ${(p) => (p.$on ? colors.blue.bg : 'transparent')};
  &:hover:not(:disabled) { border-color: ${(p) => (p.$on ? colors.blue.main : colors.blue.border)}; }
  &:disabled { opacity: 0.5; cursor: not-allowed; }
  & .n { display: flex; align-items: center; gap: 8px; font-size: ${fontSize.sm}; font-weight: 600; min-width: 0; } & .n.m { font-family: ${fonts.mono}; }
  & .n .icon { display: inline-flex; color: ${colors.blue.main}; flex-shrink: 0; }
  & .d { font-size: ${fontSize.micro}; color: ${colors.text.muted}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }`
const None = styled.span`font-size: ${fontSize.sm}; color: ${colors.text.muted};`

const text = (x: unknown) => (typeof x === 'string' || typeof x === 'number' ? String(x) : '')

/** *value*: the picked card's id; a filter is offered past *filterFrom* cards (default 8). *min*: a card's narrowest
 *  width; *maxHeight*: past it the cards scroll. */
export function PickCards({ items, value, onPick, filterFrom = 8, min, maxHeight = '360px', empty }: {
  items: PickCard[]; value: string | null; onPick: (id: string) => void; filterFrom?: number; min?: string; maxHeight?: string; empty?: ReactNode
}) {
  const { t } = useTranslation()
  const [find, setFind] = useState('')
  const k = find.trim().toLowerCase()
  const shown = k ? items.filter((x) => [x.id, text(x.title), text(x.sub), x.search ?? ''].some((v) => v.toLowerCase().includes(k))) : items
  return (
    <Wrap data-pick-cards>
      {items.length > filterFrom && <Input value={find} onChange={(e) => setFind(e.target.value)} placeholder={t('common.filterPlaceholder')} style={{ maxWidth: 320 }} />}
      {shown.length ? (
        <Cards $min={min} $max={maxHeight}>
          {shown.map((x) => (
            <Card key={x.id} type="button" $on={x.id === value} disabled={x.disabled} onClick={() => onPick(x.id)} data-pick={x.id} title={text(x.sub) || undefined}>
              <span className={`n${x.mono ? ' m' : ''}`}>{x.icon && <span className="icon">{x.icon}</span>}{x.title}{x.tag != null && (typeof x.tag === 'string' ? <Tag $tone="blue">{x.tag}</Tag> : x.tag)}</span>
              {x.sub != null && x.sub !== '' && <span className="d">{x.sub}</span>}
            </Card>
          ))}
        </Cards>
      ) : <None>{empty ?? t('common.noMatches')}</None>}
    </Wrap>
  )
}
