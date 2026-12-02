// A decision / ranked list: one line per query row — a tone dot, the title and its subtitle, the
// figure and its count on the right, a tag pill. The query orders the rows.
import { useTranslation } from 'react-i18next'
import { Banner, SpinnerRing } from '../../common'
import { resolveColumnName, toNumber } from '../../services/chartData'
import { figureTone } from '../../common/FigureTile'
import styled from '@emotion/styled'
import { colors, fonts } from '../../theme'
import { formatValue, toneOf , openPath } from '../../services/widgets'
import { useNavigate } from 'react-router-dom'
import type { ListWidgetWire } from '../../types/dashboards'
import { Card, Dot, Empty, Line, Main, Muted, Num, Pill, Scroll, Sub, Title } from './cardParts'
import { useWidgetResult, type WidgetCommon } from './useWidgetResult'
import { CardFoot, labelOf, offered, useCardActions } from './cardActions'
import { Button } from '../../common/Button'
import { useCallback, useState } from 'react'

// the size of a work queue, in the card's heading
const Total = styled.div<{ $tone?: string }>`font-family: ${fonts.sans}; font-size: 28px; font-weight: 600; line-height: 1.1; font-variant-numeric: tabular-nums;
  color: ${(p) => p.$tone ?? colors.text.muted};`

export function ListWidget({ widget, ...common }: { widget: ListWidgetWire } & WidgetCommon) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const lang = i18n.language || 'en'
  const [bump, setBump] = useState(0)
  const reload = useCallback(() => setBump((b) => b + 1), [])
  const { result, error } = useWidgetResult(widget.connector, widget.query, { ...common, refreshKey: (common.refreshKey ?? 0) * 1000 + bump })
  const card = useCardActions(widget.connector, `list:${widget.connector}:${widget.query}`, reload)
  const rowActions = widget.row_actions ?? []
  const col = (name?: string) => (result && name ? resolveColumnName(result, name) : null)
  const titleC = col(widget.title_column), subC = col(widget.subtitle_column), valueC = col(widget.value_column)
  const countC = col(widget.count_column), toneC = col(widget.tone_column), tagC = col(widget.tag_column)
  // where a line leads: its own route (``open_column``) or the card's, filled from the line; none: not a link
  const openC = col(widget.open_column)
  const targetOf = (r: Record<string, unknown>): string | null => {
    const route = widget.open_column ? String((openC ? r[openC] : '') ?? '') : widget.open ?? ''
    return route ? openPath(route, r, common.filters, common.filterValues) : null
  }
  const rows = result ? result.rows.slice(0, widget.max_rows) : []
  return (
    <Card>
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 12 }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          {widget.label && <Title>{widget.label}</Title>}
          {widget.description && <Sub>{widget.description}</Sub>}
        </div>
        {widget.total && result && (() => {
          // a work queue's size: the sum of the figures, else of the counts
          const col = valueC ?? countC
          const sum = col ? rows.reduce((n, r) => n + (toNumber(r[col]) ?? 0), 0) : rows.length
          return <Total $tone={sum ? figureTone(widget.total_tone) : undefined} data-list-total>{formatValue(sum, valueC ? widget.format : 'integer', valueC ? widget.unit : null, lang)}</Total>
        })()}
      </div>
      {error ? <Banner $tone="error">{error}</Banner>
        : !result ? <SpinnerRing size={18} thickness={2} />
        : rows.length === 0 ? <Empty>{t('dashboard.list.empty')}</Empty>
        : (
          <Scroll>
            {rows.map((r, i) => {
              const tone = toneOf(toneC ? r[toneC] : null)
              const count = countC ? r[countC] : null
              const target = targetOf(r)
              return (
                <Line key={i} {...(target ? { role: 'link', tabIndex: 0, style: { cursor: 'pointer' },
                  onClick: () => navigate(target),
                  onKeyDown: (e: { key: string }) => { if (e.key === 'Enter') navigate(target) } } : {})}>
                  {toneC && <Dot $tone={tone} />}
                  <Main>
                    {/* the tag sits on the title line: a row stays two lines high on both sides */}
                    <div className="t">
                      {titleC ? String(r[titleC] ?? '') : ''}
                      {tagC && r[tagC] != null && String(r[tagC]) !== '' && <Pill $tone={tone} style={{ marginTop: 0, marginLeft: 8, verticalAlign: 'middle' }}>{String(r[tagC])}</Pill>}
                    </div>
                    {subC && r[subC] != null && <Muted>{String(r[subC])}</Muted>}
                  </Main>
                  {rowActions.some((a) => offered(a, r)) && (
                    // a line's own buttons (Stop a process): beside it, never opening it
                    <div style={{ display: 'flex', gap: 6, flex: 'none' }} onClick={(e) => e.stopPropagation()}>
                      {rowActions.filter((a) => offered(a, r)).map((a) => (
                        <Button key={a.id} $size="sm" $variant="ghost" disabled={!!card.busy} onClick={() => void card.run(a, r, String(i))} data-row-action={a.id}>
                          {card.busy === `${a.id}:${i}` ? t('common.working') : labelOf(a, r)}</Button>))}
                    </div>
                  )}
                  {(valueC || countC) && (
                    <Num>
                      {valueC && <div className="v">{formatValue(r[valueC], widget.format, widget.unit, lang)}</div>}
                      {count != null && <Muted>{widget.count_label ? widget.count_label.replace('{n}', formatValue(count, 'integer', null, lang)) : formatValue(count, 'integer', null, lang)}</Muted>}
                    </Num>
                  )}
                </Line>
              )
            })}
          </Scroll>
        )}
      {rowActions.length > 0 && <CardFoot actions={[]} row={{}} card={card} />}
    </Card>
  )
}
