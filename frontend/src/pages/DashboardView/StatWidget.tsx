// A figure card from the query's first row: the value column formatted with its unit, the sub
// line templated over the row ("{INVOICES:integer} invoices · {CREDITS:currency}").
import { useTranslation } from 'react-i18next'
import { Banner, FigureTile, SpinnerRing } from '../../common'
import { useNavigate } from 'react-router-dom'
import { resolveColumnName, toNumber } from '../../services/chartData'
import { change } from '../../services/pageChart'
import { previousPeriod } from '../../services/period'
import { useCallback, useMemo, useState } from 'react'
import type { QueryResult } from '../../types/connectors'
import { fillTemplate, formatValue, openPath } from '../../services/widgets'
import type { StatWidgetWire } from '../../types/dashboards'
import { Card, Empty, Sub, Title } from './cardParts'
import { useWidgetResult, type WidgetCommon } from './useWidgetResult'
import { CardFoot, useCardActions } from './cardActions'


export function StatWidget({ widget, ...common }: { widget: StatWidgetWire } & WidgetCommon) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const lang = i18n.language || 'en'
  // read again after one of its actions (and when a job it started ends): past the cache
  const [bump, setBump] = useState(0)
  const reload = useCallback(() => setBump((b) => b + 1), [])
  const { result, error } = useWidgetResult(widget.connector, widget.query, { ...common, refreshKey: (common.refreshKey ?? 0) * 1000 + bump })
  const card = useCardActions(widget.connector, `stat:${widget.connector}:${widget.query}`, reload)
  // the same figure over the period before (``compare_previous``, a dashboard period that is not "all dates")
  const prevSelection = useMemo(() => (widget.compare_previous && common.period && common.selection?.range.dateFrom
    ? { range: previousPeriod(common.selection.range), basis: common.selection.basis } : undefined), [widget.compare_previous, common.period, common.selection])
  const prev = useWidgetResult(prevSelection ? widget.connector : '', prevSelection ? widget.query : '', { ...common, selection: prevSelection })
  const row = result?.rows[0]
  const go = widget.open ? () => navigate(openPath(widget.open!, row, common.filters, common.filterValues)) : undefined
  if (error || !result || !row) {
    return (
      <Card>
        {widget.label && <Sub as="div" style={{ marginTop: 0 }}>{widget.label}</Sub>}
        {error ? <Banner $tone="error">{error}</Banner> : !result ? <SpinnerRing size={18} thickness={2} /> : <Empty>—</Empty>}
      </Card>
    )
  }
  const valueOf = (r: QueryResult, x: Record<string, unknown> | undefined) => (x ? toNumber(x[resolveColumnName(r, widget.value_column)]) : null)
  const now = valueOf(result, row)
  const before = prev.result ? valueOf(prev.result, prev.result.rows[0]) : null
  const ch = prevSelection && before !== null ? change(now, before, widget.lower_is_better) : null
  const changeText = ch ? `${ch.direction === 'up' ? '▲' : ch.direction === 'down' ? '▼' : '='} ${widget.change_in_points
    ? `${formatValue(Math.abs(Number(now ?? 0) - Number(before ?? 0)) * 100, 'number', undefined, lang)} ${t('common.points')}`
    : ch.ratio === null ? '' : formatValue(Math.abs(ch.ratio), 'percent', undefined, lang)}` : ''
  return (
    <FigureTile label={widget.label} small={widget.compact === true} tone={(widget.tone_column ? String(row[resolveColumnName(result, widget.tone_column)] ?? '') : '') || widget.tone} onClick={go} title={widget.description ?? undefined}
      change={ch ? { text: changeText, feel: ch.good === null ? 'flat' : ch.good ? 'good' : 'bad',
        after: t('dashboard.kpi.previous', { value: formatValue(before, widget.format, widget.unit, lang) }) } : undefined}
      value={formatValue(row[resolveColumnName(result, widget.value_column)], widget.format, widget.unit, lang) || '∅'}
      hint={widget.sub ? fillTemplate(widget.sub, row, result, lang) : widget.description}
      foot={widget.actions?.length ? <CardFoot actions={widget.actions} row={row} card={card} /> : undefined} />
  )
}
export { Title as StatTitle }
