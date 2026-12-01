// ChartCanvas — the rendering half of the chart pipeline (no spec editor, no Save modal).
// Shared by:
//   - ChartView (the TableView's chart toggle — wraps this with an editable spec bar)
//   - DashboardView's ChartWidget (just renders, no editing in slice 3a)
//
// Takes a built QueryResult + a finalised ChartSpec + the connector name, and renders:
//   - Display-rule-aware X-axis ticks (BOOLEAN / ENUM / LOOKUP via the dictionary)
//   - Series labels from the column dictionary (not raw names)
//   - A themed dark/light tooltip (no Recharts default white box)
//   - Snappy animation (350 ms; disabled past 200 datapoints)
//
// The renderChart function (the per-type chart picker) lives here too so it stays next to the
// helpers it depends on. ChartView's `renderChart` (used by its preview path) re-imports.
import { figureTone } from '../../common/FigureTile'
import { useCallback, useId, useMemo, type ReactNode } from 'react'
import styled from '@emotion/styled'
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend,
  Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip,
  XAxis, YAxis,
} from 'recharts'
import type { TooltipContentProps, TooltipPayloadEntry, TooltipValueType } from 'recharts'
import { buildChartData, resolveColumnName, seriesKeys } from '../../services/chartData'
import { cellText, enumMap, ruleCell } from '../../services/cells'
import { useLookupBatch, type LookupSpec } from '../../services/lookups'
import type { Column, QueryResult } from '../../types/connectors'
import type { ChartSpec } from '../../types/charts'
import { colors, fontSize, fonts, radius, shadow } from '../../theme'
import {
  ANIMATION_MS, BAR_CATEGORY_GAP, BAR_RADIUS, CHART_MARGIN, GRID_PROPS, GradientDefs, LEGEND_PROPS, PIE_RADII, SERIES_COLORS, TICK_STYLE, gradientFill,
} from '../../common/chartLook'

// Liquid-glass chart canvas — same vocabulary as the KPI card so the dashboard reads as one
// floating set of frosted panels. The backdrop blur + inset highlight + soft shadow give the
// card the macOS-style depth; the subtle radial gradient (top-left → fade) adds a hint of
// directional light without painting a full gradient layer.
const Frame = styled.div`
  flex: 1; min-height: 220px; min-width: 0; border: 1px solid ${colors.border};
  border-radius: ${radius.lg}; padding: 14px; background: ${colors.bg.card};
  box-shadow: ${shadow.sm}, inset 0 1px 0 rgba(255, 255, 255, 0.08);
  background-image: radial-gradient(120% 100% at 0% 0%, rgba(255, 255, 255, 0.04), transparent 60%);
  display: flex; flex-direction: column;
`
const EmptyHint = styled.div`color: ${colors.text.muted}; font-size: ${fontSize.sm}; padding: 8px 4px;`

// Themed tooltip — shared with the ChartView pipeline.
const TooltipBox = styled.div`
  background: var(--bg-modal); border: 1px solid ${colors.border}; border-radius: ${radius.md};
  padding: 8px 10px; box-shadow: ${shadow.md}; min-width: 120px;
  font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.primary};
`
const TooltipHead = styled.div`
  color: ${colors.text.muted}; font-size: ${fontSize.micro}; text-transform: uppercase;
  letter-spacing: 0.04em; margin-bottom: 4px; font-family: ${fonts.mono};
`
const TooltipRow = styled.div`display: flex; align-items: center; gap: 8px; margin: 2px 0;`
const TooltipSwatch = styled.span<{ $color: string }>`
  display: inline-block; width: 9px; height: 9px; border-radius: 2px; background: ${({ $color }) => $color}; flex-shrink: 0;
`
const TooltipLabel = styled.span`color: ${colors.text.secondary}; flex: 1;`
const TooltipValue = styled.span`color: ${colors.text.primary}; font-variant-numeric: tabular-nums; font-family: ${fonts.mono};`

// A series' colour: the spec's own, else the shared palette's (common/chartLook.tsx). Exported so the
// ChartView's series editor shows the same colour as the swatch placeholder + the initial value of a colour picker.
// (figureTone: the theme colours by name, common/FigureTile)
export const seriesColorAt = (index: number, spec?: { colors?: string[] }): string => {
  const override = spec?.colors?.[index]?.trim()
  // a theme colour by its name (green, orange…) as the figure cards take it, else a CSS colour as given
  return override ? figureTone(override) ?? override : SERIES_COLORS[index % SERIES_COLORS.length]
}

export interface ChartCanvasProps {
  result: QueryResult
  spec: ChartSpec
  connector: string
  /** Shown when the spec is unfit (no X, no Y) — the empty-data path uses a generic message. */
  emptyMessage?: string
  noDataMessage?: string
  /** Explicit pixel height for the chart's `<ResponsiveContainer>`. Default `"100%"` keeps the
   *  TableView behaviour (fills the parent's flex space). Dashboard widgets pass a fixed pixel
   *  value derived from `row_span` so ResponsiveContainer never measures into a transient 0
   *  (which triggers Recharts' "width(0) and height(0)" warning during loading transitions).
   *  Recharts' own type narrows percentage strings to the `${number}%` template; we mirror it. */
  height?: number | `${number}%`
  /** a click on a bar, a point or a slice hands its X value (the rows behind it are opened by the caller) */
  onPick?: (x: unknown) => void
  /** Shown at the top inside the chart's card (a dashboard widget's title + description). */
  header?: ReactNode
}

/** The rendering half of a chart — used by ChartView (with an editable spec above) and
 *  DashboardView's chart widget (no editing). */
export function ChartCanvas({ result, spec, connector, emptyMessage, noDataMessage, height = '100%', header, onPick }: ChartCanvasProps) {
  const allCols = useMemo(() => result.columns.filter((c) => !c.hidden), [result])
  const data = useMemo(() => buildChartData(result, spec), [result, spec])
  const showLegend = spec.showLegend ?? (spec.series ? true : spec.y.length > 1)

  // LOOKUP fetch for the X column (one round-trip per connector/query, shared via the session
  // cache). The spec's `x` may be authored in a different case than the result returned
  // (Postgres lowercases unquoted identifiers, Oracle uppercases), so resolve through the result's
  // own column names — without this the lookup misses and the chart shows raw IDs.
  const xCol = useMemo(() => {
    const actualName = resolveColumnName(result, spec.x)
    return allCols.find((c) => c.name === actualName)
  }, [allCols, result, spec.x])
  const lookupSpecs: LookupSpec[] = useMemo(() => {
    if (xCol?.rule?.kind !== 'lookup') return []
    const r = xCol.rule
    return [{ connector: r.connector || connector, query: r.query, value: r.value, label: r.label, params: r.params }]
  }, [xCol, connector])
  const lookups = useLookupBatch(lookupSpecs)
  const lookupMap: Map<string, string> | undefined = lookups.values().next().value
  const enums: Map<string, string> | undefined = useMemo(
    () => (xCol?.rule?.kind === 'enum' ? enumMap(xCol.rule) : undefined),
    [xCol],
  )
  const formatX = useCallback((raw: unknown): string => {
    if (!xCol) return cellText(raw).text
    return ruleCell(raw, xCol, enums, lookupMap).text
  }, [xCol, enums, lookupMap])
  const seriesName = useCallback((col: Column): string => col.label ?? col.name, [])

  // React-generated id, unique per ChartCanvas instance — used to scope the SVG `<linearGradient>`
  // defs we emit for the bar / area fills. Multiple charts on the same page would otherwise share
  // the same `#chart-gradient-0` def and the first chart's gradient would leak onto the others.
  // ``useId`` emits ``:r0:``-style ids — colons are technically valid in SVG ids but break the
  // ``url(#…)`` fragment reference in some browsers, which silently drops the fill (the bars then
  // render as transparent rectangles). Strip the colons to make the id URL-safe everywhere.
  const gradId = useId().replace(/:/g, '')

  if (!spec.x || spec.y.length === 0) return <Frame>{header}<EmptyHint>{emptyMessage ?? 'Pick X and Y columns.'}</EmptyHint></Frame>
  if (data.length === 0) return <Frame>{header}<EmptyHint>{noDataMessage ?? 'No data.'}</EmptyHint></Frame>
  return (
    <Frame>
      {header}
      <ResponsiveContainer width="100%" height={height}>
        {renderChart(spec, data, allCols, { showLegend, formatX, seriesName, gradId, onPick })}
      </ResponsiveContainer>
    </Frame>
  )
}

function ThemedTooltip(
  { active, payload, label, formatLabel }:
    TooltipContentProps & { formatLabel: (raw: unknown) => string },
) {
  if (!active || !payload || payload.length === 0) return null
  return (
    <TooltipBox>
      <TooltipHead>{formatLabel(label)}</TooltipHead>
      {(payload as TooltipPayloadEntry<TooltipValueType, string>[]).map((p, i) => (
        <TooltipRow key={i}>
          <TooltipSwatch $color={(p.color as string) ?? colors.blue.main} />
          <TooltipLabel>{p.name ?? String(p.dataKey)}</TooltipLabel>
          <TooltipValue>{formatNumber(p.value)}</TooltipValue>
        </TooltipRow>
      ))}
    </TooltipBox>
  )
}

function formatNumber(v: unknown): string {
  if (v === null || v === undefined) return '∅'
  if (typeof v !== 'number' || !Number.isFinite(v)) return String(v)
  return Number.isInteger(v) ? v.toString() : v.toLocaleString(undefined, { maximumFractionDigits: 3 })
}

interface RenderOpts {
  showLegend: boolean
  formatX: (raw: unknown) => string
  seriesName: (col: Column) => string
  /** Per-canvas id (from React's `useId`) used to namespace the SVG gradient defs we emit so
   *  multiple charts on the same page don't share / overwrite each other's `<linearGradient>`. */
  gradId: string
  /** a click on a bar, a point or a slice: the X value it stands for (a dashboard opens the rows behind it) */
  onPick?: (x: unknown) => void
}

// Shared axis / tick / grid styling — flat, minimal, modern. Same vocabulary across line / bar /
// area so a Notion/Linear-style dashboard reads as one consistent family rather than three
// different chart libraries pasted together.
const AXIS_LINE = false       // no harsh black axis line — modern dashboards lean on the grid
const TICK_LINE = false       // ditto for tick marks

// Y-axis ticks in compact form (1.2k, 27.5M, 3.1G): a tick of ten digits does not fit the axis
// gutter and used to be cut on the left ("0000" of "20,000,000"); the tooltip keeps the full value.
const compactFormat = new Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 1 })
const formatTick = (v: unknown): string => (typeof v === 'number' && Number.isFinite(v) ? compactFormat.format(v) : String(v ?? ''))
const Y_AXIS_WIDTH = 56

/** The per-type chart picker — same shape across consumers so an axis tweak only needs one edit. */
/** The X value of what a click on a chart landed on (recharts hands the active index, older versions the payload). */
function pickedX(state: unknown, data: { x?: unknown }[], onPick?: (x: unknown) => void): void {
  const st = (state ?? {}) as { activeIndex?: unknown; activeTooltipIndex?: unknown; activePayload?: { payload?: { x?: unknown } }[] }
  const index = st.activeIndex ?? st.activeTooltipIndex
  const row = st.activePayload?.[0]?.payload ?? (index !== undefined && index !== null ? data[Number(index)] : undefined)
  if (row && row.x !== undefined) onPick?.(row.x)
}

export function renderChart(
  spec: ChartSpec, data: ReturnType<typeof buildChartData>, allCols: Column[], opts: RenderOpts,
): React.ReactElement {
  const seriesColor = (i: number) => seriesColorAt(i, spec)
  // Resolve each series' axis side (parallel to spec.y, defaulting to "left"). We compute
  // ``hasRight`` upfront so the cartesian charts only emit the second YAxis (and the per-
  // series ``yAxisId`` props) when at least one series actually opts in — keeping single-
  // axis charts visually identical to their pre-dual-axis selves.
  const yAxisSide = (i: number): 'left' | 'right' => spec.yAxis?.[i] === 'right' ? 'right' : 'left'
  const hasRight = (spec.yAxis ?? []).some((s) => s === 'right')
  const grid = spec.showGrid !== false
  // the series: the y columns, or the pivot column's values (then the key IS the label)
  const keys = seriesKeys(spec, data)
  const yLabels = keys.map((y) => {
    const col = spec.series ? undefined : allCols.find((c) => c.name === y)
    return col ? opts.seriesName(col) : y
  })
  const tooltip = (
    <Tooltip
      cursor={{ fill: 'var(--hover-subtle, rgba(255,255,255,0.06))' }}
      content={(props) => <ThemedTooltip {...props} formatLabel={opts.formatX} />}
    />
  )
  // Horizontal-only dashed grid — feels lighter, lets the bars own the vertical rhythm.
  // In dual-axis mode the grid binds to the left axis; we anchor it explicitly so Recharts
  // doesn't double-draw against both YAxes.
  const cartesianGrid = grid && (
    <CartesianGrid {...GRID_PROPS} vertical={false}
      {...(hasRight ? { yAxisId: 'left' as const } : {})} />
  )
  const legend = opts.showLegend && (
    <Legend {...LEGEND_PROPS} />
  )
  // YAxis blocks — emit the right-hand axis only when at least one series opted in so the
  // single-axis charts (the vast majority) keep their existing visual rhythm. The yAxisId
  // values match Recharts' conventional "left" / "right" string ids.
  const yAxes = hasRight ? (
    <>
      <YAxis yAxisId="left"  tick={TICK_STYLE} axisLine={AXIS_LINE} tickLine={TICK_LINE} width={Y_AXIS_WIDTH} orientation="left" tickFormatter={formatTick} />
      <YAxis yAxisId="right" tick={TICK_STYLE} axisLine={AXIS_LINE} tickLine={TICK_LINE} width={Y_AXIS_WIDTH} orientation="right" tickFormatter={formatTick} />
    </>
  ) : (
    <YAxis tick={TICK_STYLE} axisLine={AXIS_LINE} tickLine={TICK_LINE} width={Y_AXIS_WIDTH} tickFormatter={formatTick} />
  )

  if (spec.type === 'pie') {
    // Use a donut (inner radius) rather than a full pie — modern, hides the noisy slice-label
    // problem when the X column has lots of categories. Recharts derives one legend entry per
    // slice (keyed by `nameKey`); the `formatter` callback resolves the raw value (e.g. "01")
    // into the BOOLEAN/ENUM/LOOKUP label ("Active") via the same display-rule pipeline the X
    // axis ticks use, so the legend reads cleanly without us having to hand-build the payload.
    //
    // Each slice gets its own linear gradient (same vocabulary as the bar / area fills) so the
    // pie reads as part of the same family — not a flat-colour outlier.
    const y = spec.y[0]
    return (
      <PieChart>
        <GradientDefs count={data.length} gradId={opts.gradId} colorAt={seriesColor} />
        {tooltip}
        <Legend {...LEGEND_PROPS}
          formatter={(value) => opts.formatX(value)} />
        <Pie data={data} dataKey={y} nameKey="x" name={yLabels[0]}
          onClick={opts.onPick ? (d: { payload?: { x?: unknown }; x?: unknown }) => opts.onPick?.(d?.payload?.x ?? d?.x) : undefined}
          {...PIE_RADII} stroke="none"
          animationDuration={ANIMATION_MS} isAnimationActive={data.length <= 200}>
          {data.map((_, i) => <Cell key={i} fill={gradientFill(opts.gradId, i)} />)}
        </Pie>
      </PieChart>
    )
  }
  // ``axisProps(i)`` produces an empty object on single-axis charts (Recharts uses its default
  // axis) and ``{ yAxisId: 'left' | 'right' }`` on dual-axis charts. Spreading is the cleanest
  // way to opt a series in conditionally without forking the JSX between the two modes.
  const axisProps = (i: number) => hasRight ? { yAxisId: yAxisSide(i) } : {}
  if (spec.type === 'line') {
    return (
      <LineChart data={data} margin={CHART_MARGIN} onClick={opts.onPick ? (st: unknown) => pickedX(st, data, opts.onPick) : undefined} style={opts.onPick ? { cursor: 'pointer' } : undefined}>
        {cartesianGrid}
        <XAxis dataKey="x" tickFormatter={opts.formatX} tick={TICK_STYLE} axisLine={AXIS_LINE} tickLine={TICK_LINE} />
        {yAxes}
        {tooltip}
        {legend}
        {keys.map((y, i) => (
          <Line key={y} dataKey={y} name={yLabels[i]} stroke={seriesColor(i)} strokeWidth={2}
            {...axisProps(i)}
            dot={data.length <= 50 ? { r: 3, strokeWidth: 0, fill: seriesColor(i) } : false}
            activeDot={{ r: 5, strokeWidth: 2, stroke: 'var(--bg-base)', fill: seriesColor(i) }}
            animationDuration={ANIMATION_MS} isAnimationActive={data.length <= 200} />
        ))}
      </LineChart>
    )
  }
  if (spec.type === 'area') {
    return (
      <AreaChart data={data} margin={CHART_MARGIN} onClick={opts.onPick ? (st: unknown) => pickedX(st, data, opts.onPick) : undefined} style={opts.onPick ? { cursor: 'pointer' } : undefined}>
        <GradientDefs count={keys.length} gradId={opts.gradId} colorAt={seriesColor} />
        {cartesianGrid}
        <XAxis dataKey="x" tickFormatter={opts.formatX} tick={TICK_STYLE} axisLine={AXIS_LINE} tickLine={TICK_LINE} />
        {yAxes}
        {tooltip}
        {legend}
        {keys.map((y, i) => (
          <Area key={y} dataKey={y} name={yLabels[i]} type="monotone"
            {...axisProps(i)}
            stroke={seriesColor(i)} strokeWidth={2}
            fill={gradientFill(opts.gradId, i)}
            stackId={spec.stacked ? 'stack' : undefined}
            animationDuration={ANIMATION_MS} isAnimationActive={data.length <= 200} />
        ))}
      </AreaChart>
    )
  }
  return (
    <BarChart data={data} margin={CHART_MARGIN} barCategoryGap={BAR_CATEGORY_GAP} onClick={opts.onPick ? (st: unknown) => pickedX(st, data, opts.onPick) : undefined} style={opts.onPick ? { cursor: 'pointer' } : undefined}>
      <GradientDefs count={keys.length} gradId={opts.gradId} colorAt={seriesColor} />
      {cartesianGrid}
      <XAxis dataKey="x" tickFormatter={opts.formatX} tick={TICK_STYLE} axisLine={AXIS_LINE} tickLine={TICK_LINE} />
      {yAxes}
      {tooltip}
      {legend}
      {keys.map((y, i) => (
        <Bar key={y} dataKey={y} name={yLabels[i]} fill={gradientFill(opts.gradId, i)}
          {...axisProps(i)}
          radius={BAR_RADIUS}
          stackId={spec.stacked ? 'stack' : undefined}
          animationDuration={ANIMATION_MS} isAnimationActive={data.length <= 200} />
      ))}
    </BarChart>
  )
}
