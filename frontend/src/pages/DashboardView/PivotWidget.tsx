// A dashboard's pivot widget: the query's rows as the Data Explorer's pivot (sdk.Pivot's PagePivot — the dimensions as
// a foldable hierarchy with subtotals, one spread as columns, each value with its share, a total row, Excel), the
// columns named by their labels in the reader's language.
import { useTranslation } from 'react-i18next'
import { Banner, SpinnerRing } from '../../common'
import { resolveColumnName } from '../../services/chartData'
import type { PivotWidgetWire } from '../../types/dashboards'
import { PagePivot } from '../AppPage/PagePivot'
import { Card, Empty, Sub, Title } from './cardParts'
import { useWidgetResult, type WidgetCommon } from './useWidgetResult'

export function PivotWidget({ widget, ...common }: { widget: PivotWidgetWire } & WidgetCommon) {
  const { t } = useTranslation()
  const { result, error } = useWidgetResult(widget.connector, widget.query, common)
  const dim = (name: string) => {
    if (!result) return { key: name, label: name }
    const key = resolveColumnName(result, name)
    return { key, label: result.columns.find((c) => c.name === key)?.label || name }
  }
  return (
    <Card>
      <div>
        {widget.label && <Title>{widget.label}</Title>}
        {widget.description && <Sub>{widget.description}</Sub>}
      </div>
      {error ? <Banner $tone="error">{error}</Banner>
        : !result ? <SpinnerRing size={18} thickness={2} />
        : result.rows.length === 0 ? <Empty>{t('dashboard.list.empty')}</Empty>
        : (
          <div style={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column' }}>
            <PagePivot rows={result.rows} dimensions={widget.dimensions.map(dim)} column={widget.column ? dim(widget.column) : undefined}
              measures={widget.measures.map(dim)} percent={widget.percent} exportName={widget.label ?? widget.query} />
          </div>
        )}
    </Card>
  )
}
