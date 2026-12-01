// A figure card from the query's first row: the value column formatted with its unit, the sub
// line templated over the row ("{INVOICES:integer} invoices · {CREDITS:currency}").
import { useTranslation } from 'react-i18next'
import { Banner, FigureTile, SpinnerRing } from '../../common'
import { useNavigate } from 'react-router-dom'
import { resolveColumnName } from '../../services/chartData'
import { fillTemplate, formatValue, openPath } from '../../services/widgets'
import type { StatWidgetWire } from '../../types/dashboards'
import { Card, Empty, Sub, Title } from './cardParts'
import { useWidgetResult, type WidgetCommon } from './useWidgetResult'


export function StatWidget({ widget, ...common }: { widget: StatWidgetWire } & WidgetCommon) {
  const { i18n } = useTranslation()
  const navigate = useNavigate()
  const lang = i18n.language || 'en'
  const { result, error } = useWidgetResult(widget.connector, widget.query, common)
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
  return (
    <FigureTile label={widget.label} tone={widget.tone} onClick={go} title={widget.description ?? undefined}
      value={formatValue(row[resolveColumnName(result, widget.value_column)], widget.format, widget.unit, lang) || '∅'}
      hint={widget.sub ? fillTemplate(widget.sub, row, result, lang) : widget.description} />
  )
}
export { Title as StatTitle }
