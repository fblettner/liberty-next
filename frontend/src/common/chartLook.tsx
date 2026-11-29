// The look every chart of Liberty shares — the screens' and the dashboards' charts (pages/TableView/ChartCanvas.tsx)
// and the charts an application's page draws (sdk.Chart: pages/AppPage/PageChartImpl.tsx): the palette, soft
// gradient fills, rounded bar tops, a light dashed grid, round legend markers. One place, so they never drift apart.
// No recharts import here: plain values and an SVG <defs>, handed to recharts by each chart.
import { colors } from '../theme'

/** The series palette, cycled when a chart has more series than colours. */
export const SERIES_COLORS = [
  colors.blue.main, colors.green.main, colors.orange.main, colors.purple.main,
  colors.red.main, colors.yellow.main,
]

export const ANIMATION_MS = 350
/** Axis ticks: small and muted; no axis line, no tick marks — the grid carries the rhythm. */
export const TICK_STYLE = { fontSize: 11, fill: colors.text.muted }
export const CHART_MARGIN = { top: 12, right: 12, left: 0, bottom: 0 }
/** The grid: dashed, light, along the value axis only (the chart says which). */
export const GRID_PROPS = { strokeDasharray: '3 6', stroke: colors.border, strokeOpacity: 0.6 }
export const LEGEND_PROPS = {
  verticalAlign: 'bottom' as const, iconType: 'circle' as const, iconSize: 8,
  wrapperStyle: { fontSize: 11, color: colors.text.muted, paddingTop: 6 },
}
/** Rounded top corners on every bar (each segment of a stack too); a lying bar rounds its end. */
export const BAR_RADIUS: [number, number, number, number] = [6, 6, 0, 0]
export const BAR_RADIUS_LYING: [number, number, number, number] = [0, 6, 6, 0]
export const BAR_CATEGORY_GAP = '22%'
export const PIE_RADII = { outerRadius: '70%', innerRadius: '42%', paddingAngle: 1.5 }

/** The fill of series *index*: its gradient of {@link GradientDefs}. */
export const gradientFill = (gradId: string, index: number) => `url(#${gradId}-${index})`

/** One `<linearGradient>` per series (or per slice), top → bottom from 90 % to 25 % of its colour: the soft-block
 *  fill of bars, areas and slices. *gradId* is unique per chart (React's useId without its colons, which break
 *  `url(#…)` in some browsers) so two charts on a page never share their gradients. *lying*: bars drawn sideways,
 *  the gradient runs from their base (25 %) to their end (90 %). */
export function GradientDefs({ count, gradId, colorAt, lying = false }: { count: number; gradId: string; colorAt: (i: number) => string; lying?: boolean }) {
  return (
    <defs>
      {Array.from({ length: count }).map((_, i) => (
        <linearGradient key={i} id={`${gradId}-${i}`} x1="0" y1="0" x2={lying ? '1' : '0'} y2={lying ? '0' : '1'}>
          <stop offset="0%" stopColor={colorAt(i)} stopOpacity={lying ? 0.25 : 0.9} />
          <stop offset="100%" stopColor={colorAt(i)} stopOpacity={lying ? 0.9 : 0.25} />
        </linearGradient>
      ))}
    </defs>
  )
}
