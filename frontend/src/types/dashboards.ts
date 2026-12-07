// Runtime wire shapes for the Phase-8 dashboards API (liberty/web/dashboards.py).
//
// The backend resolves chart-widget references server-side, so every chart widget on the wire
// carries an inline `connector` + `query` + `spec` — the frontend doesn't need a second fetch
// per chart reference. `chart_id` is echoed back for the (future) "open the saved chart" affordance.
import type { Action } from './screens'
import type { Aggregation, SavedChartSpec } from './charts'

export interface ChartWidgetWire {
  type: 'chart'
  /** A subtitle under the title. */
  description?: string | null
  /** Echoed back when the widget was a reference (`chart = "<id>"` in TOML); absent for inline widgets. */
  chart_id?: string
  /** Resolved label — inherits the saved chart's label when the widget didn't override it. */
  label?: string | null
  col_span: number
  row_span: number
  connector: string
  query: string
  spec: SavedChartSpec
  /** a route a click on a row (a chart's bar, point or slice) opens: `{COLUMN}` filled from it, the filters added */
  open?: string
}

export interface KpiWidgetWire {
  type: 'kpi'
  /** A subtitle under the title. */
  description?: string | null
  label?: string | null
  col_span: number
  row_span: number
  connector: string
  query: string
  column: string
  aggregation: Aggregation
  format?: string
  /** With a dashboard period: the query also runs on the period before; the card shows the delta and the previous value. */
  compare_previous?: boolean
  /** a coloured edge on the card (a theme colour) */
  tone?: string
  /** a route a click opens; `{COLUMN}` filled from the first row, the dashboard's filters and period added */
  open?: string
}

export interface TableWidgetWire {
  type: 'table'
  /** A subtitle under the title. */
  description?: string | null
  label?: string | null
  col_span: number
  row_span: number
  connector: string
  query: string
  /** Optional subset/order of result columns to show (by name). Empty → every non-hidden column. */
  columns: string[]
  /** Client-side row cap. Absent → show whatever the query returned. */
  max_rows?: number
}

export type ValueFormat = 'number' | 'integer' | 'currency' | 'percent'

/** A figure card from the query's first row: the value column formatted, a sub line templated
 *  over the row (`{COLUMN}` / `{COLUMN:format}`). */
export interface StatWidgetWire {
  type: 'stat'
  label?: string | null
  description?: string | null
  col_span: number
  row_span: number
  connector: string
  query: string
  value_column: string
  format?: ValueFormat
  unit?: string
  sub?: string
  /** with a period: the figure over the period before, and its change */
  compare_previous?: boolean
  lower_is_better?: boolean
  change_in_points?: boolean
  /** a column of the row giving the card's colour (red when issues are found), over `tone` */
  tone_column?: string | null
  /** a small card: consecutive compact cards make a strip at their natural height (a row of health tiles) */
  compact?: boolean
  /** a coloured edge on the card (a theme colour) */
  tone?: string
  /** a route a click opens; `{COLUMN}` filled from the first row, the dashboard's filters and period added */
  open?: string
  /** buttons under the figure acting on what it counts — the screens' actions, the card's row as their context */
  actions?: Action[]
}

/** A decision / ranked list: one row per query row with a title, a subtitle, a figure, a count,
 *  a tone dot and a tag pill. */
export interface ListWidgetWire {
  type: 'list'
  label?: string | null
  description?: string | null
  col_span: number
  row_span: number
  connector: string
  query: string
  title_column: string
  subtitle_column?: string
  value_column?: string
  format?: ValueFormat
  unit?: string
  count_column?: string
  count_label?: string
  tone_column?: string
  tag_column?: string
  max_rows: number
  /** a route a click on a row (a chart's bar, point or slice) opens: `{COLUMN}` filled from it, the filters added */
  open?: string
  /** a column of the row holding the route its click opens, over `open` (blank: the line opens nothing) */
  open_column?: string
  /** the sum of the figures (or counts) shown in the heading, coloured by `total_tone` when not zero */
  total?: boolean
  total_tone?: string
  /** buttons on each line (Stop a process) — the screens' actions, the line's row as their context */
  row_actions?: Action[]
}

/** A ranked list with a proportion bar per row. */
export interface BarsWidgetWire {
  type: 'bars'
  label?: string | null
  description?: string | null
  col_span: number
  row_span: number
  connector: string
  query: string
  label_column: string
  sub_label_column?: string
  value_column: string
  format?: ValueFormat
  unit?: string
  share: 'total' | 'max'
  note?: string
  max_rows: number
  /** a route a click on a row (a chart's bar, point or slice) opens: `{COLUMN}` filled from it, the filters added */
  open?: string
  /** a column giving each bar's colour (a theme colour name) */
  tone_column?: string
}

/** A block of Markdown — an overview's introduction. */
export interface TextWidgetWire {
  type: 'text'
  label?: string | null
  description?: string | null
  col_span: number
  row_span: number
  markdown: string
}

export interface LinkWire {
  label?: string | null; description?: string | null; icon?: string | null; menu?: string | null; url?: string | null
  /** A path inside Liberty (`/app/<app>/<page>?name=value`), opened in a tab. */
  route?: string | null
  /** The label and the description per language (the builder's draft only: the server answers with the request's language). */
  l?: Record<string, Record<string, unknown>>
}

/** A card of links: menu items of the dashboard's app (resolved in the user's menu tree) or URLs. */
export interface LinksWidgetWire {
  type: 'links'
  label?: string | null
  description?: string | null
  col_span: number
  row_span: number
  /** The dashboard's app: where `menu` links are looked up. */
  app: string
  columns: number
  links: LinkWire[]
  /** An application's function (`module:function`) whose links the server adds for the reader. */
  callable?: string | null
  /** Why the function's links could not be read (the card says it, the rest of the dashboard is there). */
  error?: string | null
}

/** nomaflow jobs with Run / Pause / Resume — superusers only (the server drops it otherwise). */
export interface JobsWidgetWire {
  type: 'jobs'
  label?: string | null
  description?: string | null
  col_span: number
  row_span: number
  jobs?: string[]
  tags?: string[]
  max_rows?: number
}

/** The rows as the Data Explorer's pivot (dimensions folded with subtotals, one spread as columns, shares, Excel). */
export interface PivotWidgetWire {
  type: 'pivot'
  label?: string | null
  description?: string | null
  col_span: number
  row_span: number
  connector: string
  query: string
  dimensions: string[]
  column?: string | null
  measures: string[]
  percent?: 'parent' | 'total' | 'none'
}

export type DashboardWidget = ChartWidgetWire | KpiWidgetWire | TableWidgetWire | StatWidgetWire | ListWidgetWire | BarsWidgetWire | PivotWidgetWire | TextWidgetWire | LinksWidgetWire | JobsWidgetWire

export interface DashboardFilterOptionsWire {
  connector: string
  query: string
  value_column: string
  label_column: string
}

/** A dashboard-level filter — appears as a dropdown above the widget grid. When the user picks a
 *  value, each widget whose query has a column with `dd === dictionary_key` refetches with that
 *  column bound to the chosen value. Widgets without a matching column ignore the filter. */
export interface DashboardFilterWire {
  id: string
  label: string
  dictionary_key: string
  default_value?: string
  /** where the choices come from: a lookup query — or `choices` */
  options?: DashboardFilterOptionsWire
  /** a few fixed choices (up to four are drawn as segments) */
  choices?: { value: string; label: string }[]
  /** false: no "All" — a choice is always picked */
  allow_all?: boolean
}

export interface PeriodBasisWire {
  value: string
  label: string
  column?: string
  dd?: string
}

/** The dashboard's period (a date range in the bar): every widget gets PERIOD_FROM / PERIOD_TO
 *  (+ PREV_FROM / PREV_TO, PERIOD_BASIS) as binds; a widget whose screen carries the named
 *  column / dd is also range-wrapped server-side on it. */
export interface DashboardPeriodWire {
  column?: string
  dd?: string
  default: string
  basis?: PeriodBasisWire[]
}

export interface Dashboard {
  id: string
  label: string
  description?: string | null
  period?: DashboardPeriodWire
  /** Empty / absent → no filter bar rendered. The backend only includes filters the caller can
   *  read (the options query gates on `sql:<conn>:<query>`). */
  filters?: DashboardFilterWire[]
  widgets: DashboardWidget[]
  /** every widget read again every N seconds while on screen (a live switch in the bar) */
  refresh_seconds?: number | null
  /** the dashboard's own buttons, in its bar ("Recompute"): run with no row, every card read again after */
  actions?: Action[]
}

export interface DashboardsResponse { dashboards: Dashboard[] }
