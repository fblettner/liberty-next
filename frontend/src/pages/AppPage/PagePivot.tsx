// sdk.Pivot (page contract version 12): an application's page shows its rows as the Data Explorer's pivot — the
// row dimensions as a foldable hierarchy with subtotals, one dimension spread as columns, each value with its share
// of the level above (or of the total), a total row, Excel — the Explorer's own PivotView (pages/Explorer), fed with
// the page's rows. Above it, the reader picks which dimensions group the rows (in the page's order) and the measure.
// The values are shown as the page gives them (a code with its label: "200 – Deposited"). Loaded lazily (xlsx).
import { lazy, Suspense } from 'react'

export interface PagePivotDimension {
  /** the row's key holding the dimension's value (shown as it is) */
  key: string
  label: string
}

export interface PagePivotProps {
  /** the rows: one per combination, each with its dimensions' values and its measures */
  rows: Record<string, unknown>[]
  /** the dimensions that may group the rows, in their order (all picked at first) */
  dimensions: PagePivotDimension[]
  /** the dimension spread as columns (one column per value), if any */
  column?: PagePivotDimension
  /** the measures the reader chooses among (summed); the first shown at first */
  measures: { key: string; label: string }[]
  /** each value's share: of the level above (default), of the total, or none */
  percent?: 'parent' | 'total' | 'none'
  /** the Excel file's name, without extension */
  exportName?: string
}

const Impl = lazy(() => import('./PagePivotImpl'))

export function PagePivot(props: PagePivotProps) {
  return (
    <Suspense fallback={<div style={{ height: 200 }} />}>
      <Impl {...props} />
    </Suspense>
  )
}
