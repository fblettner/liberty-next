// sdk.Chart's drawing (pages/AppPage/PageChart.tsx loads this chunk only when a page draws a chart): rows drawn as
// bars (stacked or not, upright or lying), lines, areas, a pie or a donut — with the look of every chart of Liberty
// (common/chartLook.tsx, shared with the screens' and dashboards' ChartCanvas), values written in the reader's
// language, a click handing the page the row (and the series) it was on. Pure part: services/pageChart.ts.
/* eslint-disable @typescript-eslint/no-explicit-any -- recharts hands its events and tooltip payloads loosely typed */
import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { colors, fontSize, fonts, radius, shadow } from '../../theme'
import {
  ANIMATION_MS, BAR_CATEGORY_GAP, BAR_RADIUS, BAR_RADIUS_LYING, CHART_MARGIN, GRID_PROPS, GradientDefs, LEGEND_PROPS, PIE_RADII, TICK_STYLE, gradientFill,
} from '../../common/chartLook'
import { colorOf, formatValue } from '../../services/pageChart'
import type { PageChartProps } from './PageChart'

const TooltipBox = styled.div`background: var(--bg-modal); border: 1px solid ${colors.border}; border-radius: ${radius.md}; padding: 8px 10px;
  box-shadow: ${shadow.md}; min-width: 140px; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.primary};
  & .h { color: ${colors.text.muted}; font-size: ${fontSize.micro}; margin-bottom: 4px; }
  & .r { display: flex; align-items: center; gap: 8px; margin: 2px 0; } & .s { width: 9px; height: 9px; border-radius: 2px; flex-shrink: 0; }
  & .l { color: ${colors.text.secondary}; flex: 1; } & .v { font-variant-numeric: tabular-nums; font-family: ${fonts.mono}; }`
const Empty = styled.div`color: ${colors.text.muted}; font-size: ${fontSize.sm}; font-family: ${fonts.sans}; padding: 12px 4px;`

const PALETTE: Record<string, string> = {
  blue: colors.blue.main, green: colors.green.main, red: colors.red.main, orange: colors.orange.main,
  purple: colors.purple.main, yellow: colors.yellow.main, muted: colors.text.muted,
}

export default function PageChartImpl(props: PageChartProps) {
  const { i18n } = useTranslation()
  const lang = i18n.language || 'en'
  const gradId = useId().replace(/:/g, '')
  const { kind, data, x, series, height = 260, format = 'number', currency = 'EUR', xFormat, onPick, legend = series.length > 1, empty } = props
  const fmt = (v: unknown) => (typeof format === 'function' ? format(Number(v)) : formatValue(v, format, lang, currency))
  const axisFmt = (v: unknown) => (typeof format === 'function' ? format(Number(v)) : formatValue(v, format, lang, currency, true))
  const xText = (v: unknown) => (xFormat ? xFormat(v) : String(v ?? ''))
  const colorFor = (i: number) => colorOf(series[i]?.color, i, PALETTE)
  if (!data.length) return <Empty>{empty ?? ''}</Empty>

  const tooltip = (
    <Tooltip cursor={{ fill: 'var(--hover-subtle)' }} content={({ active, payload, label }: any) => (active && payload?.length ? (
      <TooltipBox>
        {label !== undefined && <div className="h">{xText(label)}</div>}
        {payload.map((p: any) => (
          <div className="r" key={p.dataKey ?? p.name}><span className="s" style={{ background: p.payload?.__color ?? colorFor(series.findIndex((s) => s.key === p.dataKey)) }} />
            <span className="l">{p.name}</span><span className="v">{fmt(p.value)}</span></div>
        ))}
      </TooltipBox>) : null)} />
  )
  // the legend in the page's order of the series (recharts sorts it by name otherwise): the stack's order
  const legendEl = legend ? <Legend {...LEGEND_PROPS} itemSorter={null} /> : null
  const whole = format === 'integer'          // counts: no 0.5 on the value axis
  const pick = (row: any, key?: string) => { if (onPick && row) onPick(row.payload ?? row, key) }
  const animate = data.length <= 200

  if (kind === 'pie' || kind === 'donut') {
    const s = series[0]
    const sliceColor = (i: number) => colorOf((data[i] as any)?.color, i, PALETTE)
    const slices = data.map((row, i) => ({ ...row, __color: sliceColor(i) }))
    return (
      <ResponsiveContainer width="100%" height={height}>
        <PieChart>
          <GradientDefs count={data.length} gradId={gradId} colorAt={sliceColor} />
          {tooltip}
          <Legend {...LEGEND_PROPS} itemSorter={null} formatter={(value) => xText(value)} />
          <Pie data={slices} dataKey={s.key} nameKey={x} {...PIE_RADII} innerRadius={kind === 'donut' ? PIE_RADII.innerRadius : 0} stroke="none"
            animationDuration={ANIMATION_MS} isAnimationActive={animate} onClick={(row: any) => pick(row, s.key)} cursor={onPick ? 'pointer' : undefined}>
            {data.map((_, i) => <Cell key={i} fill={gradientFill(gradId, i)} />)}
          </Pie>
        </PieChart>
      </ResponsiveContainer>
    )
  }
  const lying = !!props.horizontal && (kind === 'bar' || kind === 'stacked')
  const xAxis = lying
    ? <XAxis type="number" allowDecimals={!whole} tick={TICK_STYLE} tickFormatter={axisFmt} axisLine={false} tickLine={false} />
    : <XAxis dataKey={x} tick={TICK_STYLE} tickFormatter={xText} axisLine={false} tickLine={false} />
  const yAxis = lying
    ? <YAxis type="category" dataKey={x} tick={TICK_STYLE} tickFormatter={xText} width={props.categoryWidth ?? 140} axisLine={false} tickLine={false} />
    : <YAxis allowDecimals={!whole} tick={TICK_STYLE} tickFormatter={axisFmt} width={56} axisLine={false} tickLine={false} />
  const grid = <CartesianGrid {...GRID_PROPS} vertical={lying} horizontal={!lying} />
  if (kind === 'line' || kind === 'area') {
    const Chart = kind === 'line' ? LineChart : AreaChart
    return (
      <ResponsiveContainer width="100%" height={height}>
        <Chart data={data} margin={CHART_MARGIN} onClick={(e: any) => { if (onPick && e?.activePayload?.[0]) onPick(e.activePayload[0].payload) }}>
          {kind === 'area' && <GradientDefs count={series.length} gradId={gradId} colorAt={colorFor} />}
          {grid}{xAxis}{yAxis}{tooltip}{legendEl}
          {series.map((s, i) => kind === 'line'
            ? <Line key={s.key} type="monotone" dataKey={s.key} name={s.label} stroke={colorFor(i)} strokeWidth={2}
                dot={data.length <= 50 ? { r: 3, strokeWidth: 0, fill: colorFor(i) } : false}
                activeDot={{ r: 5, strokeWidth: 2, stroke: 'var(--bg-base)', fill: colorFor(i) }} animationDuration={ANIMATION_MS} isAnimationActive={animate} />
            : <Area key={s.key} type="monotone" dataKey={s.key} name={s.label} stroke={colorFor(i)} strokeWidth={2} fill={gradientFill(gradId, i)}
                stackId={props.stackAreas ? 'a' : undefined} animationDuration={ANIMATION_MS} isAnimationActive={animate} />)}
        </Chart>
      </ResponsiveContainer>
    )
  }
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout={lying ? 'vertical' : 'horizontal'} margin={CHART_MARGIN} barCategoryGap={BAR_CATEGORY_GAP}>
        <GradientDefs count={series.length} gradId={gradId} colorAt={colorFor} lying={lying} />
        {grid}{xAxis}{yAxis}{tooltip}{legendEl}
        {series.map((s, i) => (
          <Bar key={s.key} dataKey={s.key} name={s.label} fill={gradientFill(gradId, i)} stackId={kind === 'stacked' ? 'a' : undefined}
            radius={lying ? BAR_RADIUS_LYING : BAR_RADIUS} animationDuration={ANIMATION_MS} isAnimationActive={animate}
            onClick={(row: any) => pick(row, s.key)} cursor={onPick ? 'pointer' : undefined} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  )
}
