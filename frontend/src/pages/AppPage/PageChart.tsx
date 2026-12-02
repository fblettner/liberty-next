// What a page an application ships draws its figures with (page contract version 12):
//   sdk.Chart — rows as bars (stacked or not, upright or lying), lines, areas, a pie or a donut; the chart library is
//               loaded only when a page draws one (PageChartImpl.tsx, the `recharts` chunk);
//   sdk.Kpi   — a figure with its change against the previous period, good or bad as the page says.
// Colours are named from the theme; values are written in the reader's language (services/pageChart.ts, tested).
import { lazy, Suspense, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { change, formatValue, type ChartFormat } from '../../services/pageChart'
import { FigureTile } from '../../common/FigureTile'

export interface PageChartSeries {
  /** the row's key holding the series' value */
  key: string
  /** its name in the legend and the tooltip */
  label: string
  /** a theme colour (blue, green, red, orange, purple, yellow, muted) or any CSS colour; none: the palette's next */
  color?: string
}

export interface PageChartProps {
  kind: 'bar' | 'stacked' | 'line' | 'area' | 'pie' | 'donut'
  /** the rows: one per category (a month, a company, a status…) */
  data: Record<string, unknown>[]
  /** the row's key naming its category (the axis, a slice) */
  x: string
  /** the values drawn: a pie or a donut draws the first (a row's `color` colours its slice) */
  series: PageChartSeries[]
  /** the chart's height in pixels (default 260) */
  height?: number
  /** how values are written: number, integer, currency, percent (a share: 0.42 → 42 %), or a function */
  format?: ChartFormat | ((value: number) => string)
  /** the currency of `format: 'currency'` (default EUR) */
  currency?: string
  /** how a category is written on its axis and in the tooltip (a month as "Nov 26"…) */
  xFormat?: (value: unknown) => string
  /** bars lying (categories down the side): long names read better */
  horizontal?: boolean
  /** lying bars: the width given to the names */
  categoryWidth?: number
  /** areas stacked on one another */
  stackAreas?: boolean
  /** show the legend (default: when there are several series) */
  legend?: boolean
  /** a click on a bar, a point or a slice: the row it was on, and the series of a bar */
  onPick?: (row: Record<string, unknown>, series?: string) => void
  /** said in place of the chart when there are no rows */
  empty?: string
}

const Impl = lazy(() => import('./PageChartImpl'))

export function PageChart(props: PageChartProps) {
  return (
    <Suspense fallback={<div style={{ height: props.height ?? 260 }} />}>
      <Impl {...props} />
    </Suspense>
  )
}

export interface PageKpiProps {
  label: string
  value: number | null | undefined
  /** the same figure over the previous period: the change is shown when given */
  previous?: number | null
  /** words after the change ("vs the previous period") */
  previousLabel?: string
  /** how the figure is written: number, integer, currency, percent, or a function (as sdk.Chart's) */
  format?: ChartFormat | ((value: number) => string)
  currency?: string
  /** a rise is bad (a queue to correct, rejections) */
  lowerIsBetter?: boolean
  /** the change is neither good nor bad (VAT collected, a volume): shown in the muted colour */
  neutral?: boolean
  /** how the change is written: ``'points'`` for a rate (80 % → 90 % is "+10 pts", not "+12.5 %") */
  changeIn?: 'points'
  /** a compact card (a strip of them): a smaller figure, at its natural height — as a dashboard's `compact` stat card */
  small?: boolean
  /** what is written in place of the formatted value (a net shown without its sign: the change still follows *value*) */
  shown?: ReactNode
  /** a line under the figure */
  hint?: ReactNode
  /** a coloured edge (a theme colour name) */
  tone?: string
  onClick?: () => void
}

export function PageKpi(props: PageKpiProps) {
  const { t, i18n } = useTranslation()
  const lang = i18n.language || 'en'
  const ch = props.previous !== undefined ? change(props.value ?? 0, props.previous, props.lowerIsBetter) : null
  const arrow = ch ? (ch.direction === 'up' ? '▲' : ch.direction === 'down' ? '▼' : '=') : ''
  const cls = !ch || ch.good === null || props.neutral ? 'flat' : ch.good ? 'good' : 'bad'
  const written = (v: number) => (typeof props.format === 'function' ? props.format(Number(v)) : formatValue(v, props.format ?? 'number', lang, props.currency ?? 'EUR'))
  return (
    <FigureTile label={props.label} value={props.shown ?? written(props.value ?? 0)} tone={props.tone} onClick={props.onClick} hint={props.hint} small={props.small}
      change={ch ? {
        feel: cls,
        text: `${arrow} ${props.changeIn === 'points'
          ? `${formatValue(Math.abs(Number(props.value ?? 0) - Number(props.previous ?? 0)) * 100, 'number', lang)} ${t('common.points')}`
          : ch.ratio === null ? '' : formatValue(Math.abs(ch.ratio), 'percent', lang)}`,
        after: props.previousLabel ? `${props.previousLabel} ${written(props.previous ?? 0)}` : undefined,
      } : undefined} />
  )
}
