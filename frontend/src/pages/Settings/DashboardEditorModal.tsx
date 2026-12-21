// Visual dashboard builder — a fullscreen editor that shows the REAL widget grid (live charts /
// KPIs / tables, same renderers DashboardView uses). A card is MOVED by dragging its grip onto another
// card (a bar shows on which side it will land) and SIZED by dragging its corner (whole columns, 1–12,
// and rows); the grip also takes the keyboard (arrows move, Shift + arrows size). Edit opens the
// per-widget WidgetEditorModal — which reuses the chart builder for chart widgets — and delete removes.
// Add widgets from the toolbar. Plus the dashboard meta (label / description) and the filter bar. Save
// persists the whole dashboard. The layout arithmetic is in services/dashLayout.ts, tested.
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Plus, Pencil, Trash2, GripVertical, BarChart3, Hash, Table as TableIcon, LayoutDashboard, List as ListIcon, BarChartHorizontal, FileText, Link2, Workflow, Grid3x3 } from 'lucide-react'
import { Button, Checkbox, Input, Field, Banner, ObjectTitle, SaveProblems, SearchSelect, Segment, Segmented, Textarea, LocalizedTexts, useModals, type SearchSelectOption } from '../../common'
import { choicesText, parseChoices } from '../../services/dashboards'
import type { SaveFailure } from '../../services/saveProblems'
import { prunedLocalized, type Localized } from '../../services/localized'
import { api } from '../../api/client'
import type { QueryResult } from '../../types/connectors'
import { EditorModalShell } from '../../common/EditorModalShell'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import { ChartWidget } from '../DashboardView/ChartWidget'
import { KpiWidget } from '../DashboardView/KpiWidget'
import { TableWidget } from '../DashboardView/TableWidget'
import { TextWidget } from '../DashboardView/TextWidget'
import { LinksWidget } from '../DashboardView/LinksWidget'
import { JobsWidget } from '../DashboardView/JobsWidget'
import { StatWidget } from '../DashboardView/StatWidget'
import { ListWidget } from '../DashboardView/ListWidget'
import { BarsWidget } from '../DashboardView/BarsWidget'
import { PivotWidget } from '../DashboardView/PivotWidget'
import type { DashboardWidget, ChartWidgetWire, KpiWidgetWire, TableWidgetWire, TextWidgetWire, LinksWidgetWire, LinkWire, JobsWidgetWire } from '../../types/dashboards'
import type { SavedChartSpec } from '../../types/charts'
import { WidgetEditorModal } from './WidgetEditorModal'
import CardActions from './CardActions'
import { dropSide, dropped, resized, stepped } from '../../services/dashLayout'
import { colors, fontSize, fonts, radius } from '../../theme'
import { useDirtyGuard } from '../../tabs/dirtyGuard'

type Raw = Record<string, unknown>
const ROW_PX = 150
const GAP_PX = 14

const CloseBtn = styled.button`
  display: inline-flex; align-items: center; justify-content: center; width: 32px; height: 32px;
  border-radius: ${radius.md}; border: 1px solid ${colors.border}; background: transparent; color: ${colors.text.muted}; cursor: pointer;
  &:hover { background: var(--hover-subtle); color: ${colors.text.primary}; }
`
const MetaRow = styled.div`display: grid; grid-template-columns: 1fr 2fr; gap: 12px;`
const AddBar = styled.div`display: flex; gap: 8px; align-items: center; flex-wrap: wrap;`
const Grid = styled.div`
  display: grid; grid-template-columns: repeat(12, 1fr); gap: ${GAP_PX}px; grid-auto-rows: ${ROW_PX}px;
`
const Cell = styled.div<{ $cs: number; $rs: number }>`
  position: relative; grid-column: span ${({ $cs }) => $cs}; grid-row: span ${({ $rs }) => $rs};
  min-width: 0; min-height: 0; display: flex; flex-direction: column; gap: 6px;
  border: 1px dashed transparent; border-radius: ${radius.lg};
  &:hover, &[data-sizing='true'] { border-color: ${colors.blue.border}; }
  &:hover .chrome, &:hover .corner, &[data-sizing='true'] .corner { opacity: 1; }
  &[data-dragged='true'] { opacity: 0.45; }
  /* where a dragged card would land: a bar on that side */
  &[data-drop]::before {
    content: ''; position: absolute; top: 0; bottom: 0; width: 4px; border-radius: 2px; background: ${colors.blue.main}; z-index: 6;
  }
  &[data-drop='before']::before { left: -9px; }
  &[data-drop='after']::before { right: -9px; }
`
const Title = styled.div`font-size: ${fontSize.micro}; color: ${colors.text.muted}; font-weight: 600; letter-spacing: 0.04em; padding: 0 4px; flex-shrink: 0;`
const Host = styled.div`flex: 1; min-height: 0; min-width: 0; display: flex; flex-direction: column;`
const Chrome = styled.div`
  position: absolute; top: 4px; right: 4px; z-index: 5; display: flex; align-items: center; gap: 2px; opacity: 0; transition: opacity 0.12s;
  background: var(--bg-modal); border: 1px solid ${colors.border}; border-radius: ${radius.md}; padding: 2px;
  & button { border: 0; background: transparent; color: ${colors.text.muted}; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; width: 24px; height: 22px; border-radius: ${radius.sm}; font-size: ${fontSize.micro}; font-family: ${fonts.mono}; }
  & button:hover { background: var(--hover-subtle); color: ${colors.text.primary}; }
  & button.del:hover { background: ${colors.red.bg}; color: ${colors.red.main}; }
  & button.grip { cursor: grab; }
  & button.grip:active { cursor: grabbing; }
  & .size { padding: 0 5px; font-size: ${fontSize.micro}; font-family: ${fonts.mono}; color: ${colors.text.muted}; }
  & .sep { width: 1px; align-self: stretch; background: ${colors.border}; margin: 2px 1px; }
`
// the corner a card is sized by
const Corner = styled.div`
  position: absolute; right: -2px; bottom: -2px; width: 18px; height: 18px; z-index: 5; cursor: nwse-resize; opacity: 0; transition: opacity 0.12s; touch-action: none;
  border-right: 3px solid ${colors.blue.main}; border-bottom: 3px solid ${colors.blue.main}; border-radius: 0 0 ${radius.lg} 0;
`
const Placeholder = styled.div`
  flex: 1; display: flex; align-items: center; justify-content: center; text-align: center; padding: 12px;
  border: 1px solid ${colors.border}; border-radius: ${radius.lg}; background: ${colors.bg.card};
  color: ${colors.text.muted}; font-size: ${fontSize.sm};
`
const FiltersPanel = styled.div`border: 1px solid ${colors.border}; border-radius: ${radius.md}; padding: 12px; display: flex; flex-direction: column; gap: 10px;`
const Reach = styled.div`
  font-size: ${fontSize.micro}; color: ${colors.text.secondary}; font-family: ${fonts.sans}; margin: -4px 0 4px 2px;
  & .warn { color: ${colors.orange.main}; } & .muted { color: ${colors.text.muted}; }
`
const FilterRow = styled.div`display: grid; grid-template-columns: repeat(8, 1fr) auto; gap: 8px; align-items: end;`

const snum = (v: unknown, d: number) => (typeof v === 'number' ? v : d)
const sstr = (v: unknown) => (typeof v === 'string' ? v : '')

type ChartsCatalog = Record<string, { label?: string; connector?: string; query?: string; spec?: SavedChartSpec }>
type Kind = 'chart' | 'kpi' | 'table' | 'stat' | 'list' | 'bars' | 'pivot' | 'text' | 'links' | 'jobs'

/** Infer a widget's kind. The parsed-config endpoint drops the ``type`` discriminator when it
 *  equals the field default (``exclude_defaults``), so a loaded widget often has no ``type`` — we
 *  recover it from the distinctive fields: a chart has ``spec`` / ``chart``; a KPI has ``column``;
 *  everything else (connector + query) is a table. Normalising on load means the canvas renders a
 *  live preview AND the saved widgets carry ``type`` again (the discriminated union needs it). */
const PRESET_KEYS = ['thisMonth', 'lastMonth', 'thisQuarter', 'thisYear', 'lastYear', 'last12', 'last30', 'last7', 'today', 'yesterday', 'all']

function widgetType(w: Raw): Kind {
  const tp = sstr(w.type)
  if (tp === 'chart' || tp === 'kpi' || tp === 'table' || tp === 'stat' || tp === 'list' || tp === 'bars' || tp === 'pivot' || tp === 'text' || tp === 'links' || tp === 'jobs') return tp
  if (typeof w.markdown === 'string') return 'text'
  if (Array.isArray(w.links) || typeof w.callable === 'string') return 'links'
  if (w.spec !== undefined || w.chart !== undefined) return 'chart'
  if (Array.isArray(w.dimensions)) return 'pivot'
  if (w.column !== undefined) return 'kpi'
  return 'table'
}

/** Raw config widget → the resolved wire shape the DashboardView renderers expect. Returns null
 *  when it can't render yet (incomplete, or a saved-chart ref that doesn't resolve). Chart-ref
 *  widgets resolve within the dashboard's *scope* (the catalog is already scoped, but the body no
 *  longer carries ``connector`` — it's the path key, so we feed it in here). */
function toWire(w: Raw, charts: ChartsCatalog, scope: string): DashboardWidget | null {
  const common = { label: sstr(w.label) || null, col_span: snum(w.col_span, 6), row_span: snum(w.row_span, 2) }
  const kind = widgetType(w)
  if (kind === 'chart') {
    if (w.chart) {
      const c = charts[sstr(w.chart)]
      if (!c?.query || !c?.spec) return null
      return { type: 'chart', ...common, chart_id: sstr(w.chart), connector: c.connector ?? scope, query: c.query, spec: c.spec } as ChartWidgetWire
    }
    if (w.connector && w.query && w.spec) return { type: 'chart', ...common, connector: sstr(w.connector), query: sstr(w.query), spec: w.spec as SavedChartSpec } as ChartWidgetWire
    return null
  }
  if (kind === 'kpi') {
    if (!w.connector || !w.query || !w.column) return null
    return { type: 'kpi', ...common, connector: sstr(w.connector), query: sstr(w.query), column: sstr(w.column), aggregation: (sstr(w.aggregation) || 'count') as KpiWidgetWire['aggregation'] } as KpiWidgetWire
  }
  if (kind === 'text') return { type: 'text', ...common, description: sstr(w.description) || null, markdown: sstr(w.markdown) } as TextWidgetWire
  if (kind === 'links') {
    const links = Array.isArray(w.links) ? (w.links as LinkWire[]) : []
    // links a function gives are read when the dashboard opens, for its reader: the canvas shows the card's own
    return { type: 'links', ...common, description: sstr(w.description) || null, app: scope, columns: snum(w.columns, 1), links, callable: sstr(w.callable) || null } as LinksWidgetWire
  }
  if (kind === 'jobs') return { ...w, type: 'jobs', ...common, description: sstr(w.description) || null } as unknown as JobsWidgetWire
  // table
  if (!w.connector || !w.query) return null
  if (kind === 'pivot') {
    if (!Array.isArray(w.dimensions) || !Array.isArray(w.measures) || !(w.dimensions as unknown[]).length || !(w.measures as unknown[]).length) return null
    return { ...w, type: 'pivot', ...common, connector: sstr(w.connector), query: sstr(w.query) } as unknown as DashboardWidget
  }
  if (kind === 'stat' || kind === 'list' || kind === 'bars') {
    // the synthesis widgets travel as configured (every field is presentation)
    if (!w.connector || !w.query) return null
    return { ...w, type: kind, ...common, connector: sstr(w.connector), query: sstr(w.query), max_rows: snum(w.max_rows, 10) } as unknown as DashboardWidget
  }
  return { type: 'table', ...common, connector: sstr(w.connector), query: sstr(w.query), columns: Array.isArray(w.columns) ? (w.columns as string[]) : [], ...(w.max_rows ? { max_rows: snum(w.max_rows, 0) } : {}) } as TableWidgetWire
}

const KIND_ICON = { chart: BarChart3, kpi: Hash, table: TableIcon, stat: Hash, list: ListIcon, bars: BarChartHorizontal, pivot: Grid3x3, text: FileText, links: Link2, jobs: Workflow } as const

export function DashboardEditorModal({
  initial, scope, chartsCatalog, onSave, onClose, failure,
}: {
  initial: Raw
  /** The owning connector scope — dashboards are stored at `[dashboards.<scope>.<id>]`. Fixed by
   *  the builder (move a dashboard between apps by delete + re-add). Widgets may read any connector. */
  scope: string
  chartsCatalog: ChartsCatalog
  onSave: (id: string, record: Raw) => void
  onClose: () => void
  /** The save the server refused: the editor stays open and shows what to correct. */
  failure?: SaveFailure | null
}) {
  const { t } = useTranslation()
  const modals = useModals()
  const { connectors, findScreen } = useWorkspace()
  // Connector + query dropdown options for the filter rows (replacing the old free-text inputs).
  const sqlConnectors = (connectors ?? []).filter((c) => c.type === 'sql')
  const connectorOpts: SearchSelectOption[] = sqlConnectors.map((c) => ({ value: c.name, label: c.name, mono: c.name }))
  const queryOptsFor = (connectorName: string): SearchSelectOption[] => {
    const c = sqlConnectors.find((x) => x.name === connectorName)
    return (c?.queries ?? []).map((q) => ({ value: q.name, label: q.description || q.label || q.name, mono: q.name }))
  }
  const [id] = useState(sstr(initial.id))
  const [label, setLabel] = useState(sstr(initial.label))
  const [description, setDescription] = useState(sstr(initial.description))
  // the title and the description said in the other languages (`l.fr = { label, description }`)
  const [texts, setTexts] = useState<Localized | undefined>(prunedLocalized(initial.l as Localized | undefined))
  // "keep on upgrade" (the installation's own version of a shipped dashboard): a save used to drop it
  const [keep, setKeep] = useState(initial.override === true)
  // read every widget again every N seconds while on screen (a live switch in the bar turns it off)
  const [refreshSeconds, setRefreshSeconds] = useState<string>(initial.refresh_seconds != null ? String(initial.refresh_seconds) : '')
  // the dashboard's own buttons, in its bar ("Recompute"): the screens' actions, run with no row
  const [barActions, setBarActions] = useState<Raw[]>(Array.isArray(initial.actions) ? (initial.actions as Raw[]) : [])
  // Normalise on load: restore the `type` the parsed-config endpoint dropped (see widgetType), so
  // the canvas renders live previews and saved widgets keep their discriminator.
  const [widgets, setWidgets] = useState<Raw[]>(Array.isArray(initial.widgets) ? (initial.widgets as Raw[]).map((w) => ({ ...w, type: widgetType(w) })) : [])
  const [filters, setFilters] = useState<Raw[]>(Array.isArray(initial.filters) ? (initial.filters as Raw[]).map((f) => (Array.isArray(f.choices) && (f.choices as unknown[]).length ? { ...f, choicesText: choicesText(f.choices as { value: string; label: string }[]) } : { ...f, options: { ...(f.options as Raw) } })) : [])
  const [period, setPeriod] = useState<Raw | null>(initial.period && typeof initial.period === 'object' ? { ...(initial.period as Raw), basis: Array.isArray((initial.period as Raw).basis) ? ((initial.period as Raw).basis as Raw[]).map((b) => ({ ...b })) : [] } : null)
  const [editIdx, setEditIdx] = useState<number | null>(null)
  const [newIdx, setNewIdx] = useState<number | null>(null)  // a just-added widget; cancel removes it
  const [error, setError] = useState<string | null>(null)

  const patchWidget = (i: number, patch: Raw) => setWidgets((ws) => ws.map((w, j) => (j === i ? { ...w, ...patch } : w)))

  // Which widgets a filter reaches: a widget's screen carries the dictionary key (dd map), or the
  // query's result has a column named like it (a dictionary bind). The result columns come from
  // a one-row sample per distinct (connector, query), fetched once.
  const [columnsOf, setColumnsOf] = useState<Record<string, string[]>>({})
  const widgetQueries = widgets.map((w) => `${sstr(w.connector)}/${sstr(w.query)}`).filter((k) => k !== '/').join('|')
  useEffect(() => {
    const keys = widgetQueries ? widgetQueries.split('|') : []
    keys.forEach((key) => {
      if (key in columnsOf) return
      const [c, q] = key.split('/')
      api.get<QueryResult>(`/api/sql/${encodeURIComponent(c)}/${encodeURIComponent(q)}?_limit=1`)
        .then((r) => setColumnsOf((cur) => ({ ...cur, [key]: r.columns.map((col) => col.name.toUpperCase()) })))
        .catch(() => setColumnsOf((cur) => ({ ...cur, [key]: [] })))
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps -- columnsOf is read, not followed
  }, [widgetQueries])
  const reachOf = (dictKey: string): { reached: string[]; missed: string[] } => {
    const reached: string[] = [], missed: string[] = []
    const key = dictKey.trim().toUpperCase()
    widgets.forEach((w, i) => {
      const c = sstr(w.connector), q = sstr(w.query)
      const name = sstr(w.label) || `#${i + 1}`
      if (!key || !c || !q) { missed.push(name); return }
      const viaScreen = Object.keys(findScreen(c, q)?.dd_map ?? {}).some((k) => k.toUpperCase() === key)
      const viaColumn = (columnsOf[`${c}/${q}`] ?? []).includes(key)
      ;(viaScreen || viaColumn ? reached : missed).push(name)
    })
    return { reached, missed }
  }
  // ── moving and sizing the cards ──────────────────────────────────────────────────────────────
  const gridRef = useRef<HTMLDivElement>(null)
  const dragFrom = useRef<number | null>(null)
  const [dragged, setDragged] = useState<number | null>(null)
  const [dropAt, setDropAt] = useState<{ over: number; side: 'before' | 'after' } | null>(null)
  const [sizing, setSizing] = useState<{ i: number; col_span: number; row_span: number } | null>(null)
  const spans = (w: Raw) => ({ cs: snum(w.col_span, 6), rs: snum(w.row_span, 2) })
  const move = (i: number, dir: -1 | 1) => setWidgets((ws) => {
    const j = i + dir; if (j < 0 || j >= ws.length) return ws
    const next = [...ws]; [next[i], next[j]] = [next[j], next[i]]; return next
  })
  const endDrag = () => { dragFrom.current = null; setDragged(null); setDropAt(null) }
  const onDragOverCell = (i: number, e: React.DragEvent<HTMLDivElement>) => {
    const from = dragFrom.current
    if (from == null) return
    e.preventDefault()
    const box = e.currentTarget.getBoundingClientRect()
    const side = dropSide(from, i, e.clientX, box.left, box.width)
    setDropAt((cur) => (side == null ? null : cur && cur.over === i && cur.side === side ? cur : { over: i, side }))
  }
  const onDropCell = (i: number, e: React.DragEvent<HTMLDivElement>) => {
    const from = dragFrom.current
    if (from == null) return
    e.preventDefault()
    const box = e.currentTarget.getBoundingClientRect()
    const side = dropSide(from, i, e.clientX, box.left, box.width)
    if (side) setWidgets((ws) => dropped(ws, from, i, side === 'after'))
    endDrag()
  }
  // the corner: the card follows the pointer in whole columns and rows, its new size written on release
  const startSizing = (i: number, e: React.PointerEvent<HTMLDivElement>) => {
    const grid = gridRef.current
    if (!grid) return
    e.preventDefault(); e.stopPropagation()
    const { cs, rs } = spans(widgets[i])
    const colPx = (grid.getBoundingClientRect().width + GAP_PX) / 12, rowPx = ROW_PX + GAP_PX
    const x0 = e.clientX, y0 = e.clientY
    let last = { col_span: cs, row_span: rs }
    const onMove = (ev: PointerEvent) => { last = resized(cs, rs, ev.clientX - x0, ev.clientY - y0, colPx, rowPx); setSizing({ i, ...last }) }
    const onUp = () => {
      window.removeEventListener('pointermove', onMove); window.removeEventListener('pointerup', onUp)
      setSizing(null)
      if (last.col_span !== cs || last.row_span !== rs) patchWidget(i, last)
    }
    window.addEventListener('pointermove', onMove); window.addEventListener('pointerup', onUp)
    setSizing({ i, ...last })
  }
  // the grip takes the keyboard too: arrows move the card, Shift + arrows size it
  const onGripKey = (i: number, e: React.KeyboardEvent) => {
    const arrow = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key] as [number, number] | undefined
    if (!arrow) return
    e.preventDefault()
    if (e.shiftKey) { const { cs, rs } = spans(widgets[i]); patchWidget(i, stepped(cs, rs, arrow[0], arrow[1])) }
    else if (arrow[0]) move(i, arrow[0] as -1 | 1)
  }
  const del = (i: number) => setWidgets((ws) => ws.filter((_, j) => j !== i))

  const addWidget = (kind: Kind) => {
    const w: Raw = { type: kind, col_span: kind === 'kpi' || kind === 'stat' ? 3 : kind === 'list' || kind === 'bars' ? 4 : kind === 'text' || kind === 'pivot' ? 12 : 6, row_span: kind === 'kpi' || kind === 'stat' || kind === 'text' ? 1 : 2 }
    setWidgets((ws) => { const next = [...ws, w]; setNewIdx(next.length - 1); setEditIdx(next.length - 1); return next })
  }

  // the card editor answers with the card's texts in the other languages too: `l: undefined` when the
  // last one was cleared, so the merge takes it out instead of keeping the old table
  const onWidgetSave = (w: Raw) => { if (editIdx != null) patchWidget(editIdx, { l: undefined, ...w }); setEditIdx(null); setNewIdx(null) }
  const onWidgetCancel = () => { if (newIdx != null) del(newIdx); setEditIdx(null); setNewIdx(null) }

  const addFilter = () => setFilters((fs) => [...fs, { id: '', label: '', dictionary_key: '', options: { connector: '', query: '', value_column: '', label_column: '' } }])
  const patchFilter = (i: number, patch: Raw) => setFilters((fs) => fs.map((f, j) => (j === i ? { ...f, ...patch } : f)))
  const patchFilterOpt = (i: number, patch: Raw) => setFilters((fs) => fs.map((f, j) => (j === i ? { ...f, options: { ...(f.options as Raw), ...patch } } : f)))

  const save = () => {
    setError(null)
    if (!id) return setError(t('settings.dash.errId'))
    const rec: Raw = { id, label: label.trim() || id, widgets }
    if (description.trim()) rec.description = description.trim()
    if (texts) rec.l = texts
    if (keep) rec.override = true
    const every = parseInt(refreshSeconds, 10)
    if (Number.isFinite(every) && every >= 5) rec.refresh_seconds = Math.min(3600, every)
    if (barActions.length) rec.actions = barActions
    // a filter row left without its id or its label used to vanish at save: said instead, so it is finished or removed
    if (filters.some((f) => !(sstr(f.id) && sstr(f.label)))) return setError(t('settings.dash.errFilter'))
    // `connector` (the owning scope) is the dict path key — the builder places the record under
    // it, so we don't write it into the body.
    const cleanFilters = filters.filter((f) => sstr(f.id) && sstr(f.label)).map((f) => {
      const { l, choicesText: text, ...rest } = f
      // fixed choices (written as lines) replace the options query; "All" offered is the default, not written
      if (typeof text === 'string') { delete rest.options; rest.choices = parseChoices(text) } else delete rest.choices
      if (rest.allow_all !== false) delete rest.allow_all
      const said = prunedLocalized(l as Localized | undefined)
      return said ? { ...rest, l: said } : rest
    })
    if (cleanFilters.length) rec.filters = cleanFilters
    if (period) {
      const p: Raw = {}
      if (sstr(period.default)) p.default = sstr(period.default)     // empty: the app's default_period
      if (sstr(period.column)) p.column = sstr(period.column)
      if (sstr(period.dd)) p.dd = sstr(period.dd)
      const basis = ((period.basis as Raw[]) ?? []).filter((b) => sstr(b.value) && sstr(b.label)).map((b) => {
        const o: Raw = { value: sstr(b.value), label: sstr(b.label) }
        if (sstr(b.column)) o.column = sstr(b.column)
        if (sstr(b.dd)) o.dd = sstr(b.dd)
        // its label in the other languages (a delivered dashboard's ``l``): not edited here, never dropped by a save
        if (b.l && typeof b.l === 'object' && Object.keys(b.l as object).length) o.l = b.l
        return o
      })
      if (basis.length) p.basis = basis
      rec.period = p
    }
    onSave(id, rec)
  }

  // Unsaved-changes guard (Save / Discard / Keep editing) — snapshot the editable state on first
  // render, compare on close. Same dialog the screen visual builder uses.
  const draftKey = JSON.stringify({ label, description, texts, keep, refreshSeconds, barActions, widgets, filters, period })
  const initialKey = useRef<string | null>(null)
  if (initialKey.current === null) initialKey.current = draftKey
  const dirty = draftKey !== initialKey.current
  useDirtyGuard(dirty)          // the shell asks before a closed tab or a reload loses these edits
  const requestClose = async () => {
    if (!dirty) { onClose(); return }
    const choice = await modals.choose<'discard' | 'save' | 'keep'>({
      title: t('settings.screens.designer.unsavedTitle'),
      message: t('settings.screens.designer.unsavedMsg'),
      options: [
        { value: 'discard', label: t('settings.screens.designer.discard'), variant: 'danger' },
        { value: 'save', label: t('common.save'), variant: 'primary' },
        { value: 'keep', label: t('settings.screens.designer.keepEditing'), variant: 'ghost', autoFocus: true },
      ],
      cancelValue: 'keep',
    })
    if (choice === 'save') save()
    else if (choice === 'discard') onClose()
  }

  const editingInitial = editIdx != null ? widgets[editIdx] : null

  return (
    <>
      <EditorModalShell
        title={(
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
            <LayoutDashboard size={16} color={colors.blue.main} />
            <ObjectTitle label={label} id={id} scope={scope} />
          </span>
        )}
        onClose={() => void requestClose()}
        onSave={save}
        dirty={dirty}
        frameStyle={{ width: '98vw', height: '96vh', maxWidth: '98vw' }}
        footerLeft={<span style={{ fontSize: fontSize.sm, color: colors.text.muted }}>{t('settings.dash.widgetCount', { n: widgets.length })}</span>}
      >
          {error && <Banner $tone="error">{error}</Banner>}
          <SaveProblems failure={failure ?? null} />
          <MetaRow>
            <Field label={t('settings.dash.dLabel')}>
              <Input value={label} onChange={(e) => setLabel(e.target.value)} />
            </Field>
            <Field label={t('settings.dash.description')}>
              <Input value={description} onChange={(e) => setDescription(e.target.value)} />
            </Field>
            <Field label={t('settings.dash.dRefreshSeconds')}>
              <Input type="number" min={5} max={3600} value={refreshSeconds} onChange={(e) => setRefreshSeconds(e.target.value)}
                placeholder={t('settings.dash.dRefreshSecondsHint')} />
            </Field>
          </MetaRow>
          <LocalizedTexts value={texts} onChange={setTexts} fields={[
            { key: 'label', label: t('settings.dash.dLabel'), base: label },
            { key: 'description', label: t('settings.dash.description'), base: description },
          ]} />
          <div data-dash-keep><Checkbox checked={keep} onChange={setKeep} label={t('settings.dash.keepOnUpgrade')} /></div>
          <div data-dash-bar-actions>
            <CardActions label={t('settings.dash.barActions')} hint={t('settings.dash.barActionsHint')} actions={barActions} onChange={setBarActions}
              connector={scope} columns={[]} />
          </div>

          <AddBar>
            <span style={{ fontSize: fontSize.sm, color: colors.text.muted, fontWeight: 600 }}>{t('settings.dash.addWidget')}:</span>
            <Button $size="sm" $variant="ghost" onClick={() => addWidget('chart')}><BarChart3 size={13} /> {t('settings.dash.kindChart')}</Button>
            <Button $size="sm" $variant="ghost" onClick={() => addWidget('kpi')}><Hash size={13} /> {t('settings.dash.kindKpi')}</Button>
            <Button $size="sm" $variant="ghost" onClick={() => addWidget('table')}><TableIcon size={13} /> {t('settings.dash.kindTable')}</Button>
            <Button $size="sm" $variant="ghost" onClick={() => addWidget('stat')}><Hash size={13} /> {t('settings.dash.kindStat')}</Button>
            <Button $size="sm" $variant="ghost" onClick={() => addWidget('list')}><ListIcon size={13} /> {t('settings.dash.kindList')}</Button>
            <Button $size="sm" $variant="ghost" onClick={() => addWidget('bars')}><BarChartHorizontal size={13} /> {t('settings.dash.kindBars')}</Button>
            <Button $size="sm" $variant="ghost" onClick={() => addWidget('pivot')}><Grid3x3 size={13} /> {t('settings.dash.kindPivot')}</Button>
            <Button $size="sm" $variant="ghost" onClick={() => addWidget('text')}><FileText size={13} /> {t('settings.dash.kindText')}</Button>
            <Button $size="sm" $variant="ghost" onClick={() => addWidget('links')}><Link2 size={13} /> {t('settings.dash.kindLinks')}</Button>
            <Button $size="sm" $variant="ghost" onClick={() => addWidget('jobs')}><Workflow size={13} /> {t('settings.dash.kindJobs')}</Button>
          </AddBar>

          {widgets.length === 0 ? (
            <Placeholder style={{ minHeight: 160 }}>{t('settings.dash.noWidgets')}</Placeholder>
          ) : (
            <Grid ref={gridRef}>
              {widgets.map((w, i) => {
                const kind = widgetType(w)
                const Icon = KIND_ICON[kind] ?? BarChart3
                const wire = toWire(w, chartsCatalog, scope)
                const live = sizing?.i === i ? sizing : null     // its corner is being dragged
                const cs = live?.col_span ?? snum(w.col_span, 6), rs = live?.row_span ?? snum(w.row_span, 2)
                return (
                  <Cell key={i} $cs={cs} $rs={rs} data-widget={i} data-dragged={dragged === i || undefined} data-sizing={live ? 'true' : undefined}
                    data-drop={dropAt?.over === i ? dropAt.side : undefined}
                    onDragOver={(e) => onDragOverCell(i, e)} onDrop={(e) => onDropCell(i, e)}>
                    {sstr(w.label) && <Title>{sstr(w.label)}</Title>}
                    <Chrome className="chrome">
                      <button className="grip" draggable title={t('settings.dash.drag')} aria-label={t('settings.dash.drag')} data-grip={i}
                        onDragStart={(e) => {
                          dragFrom.current = i; setDragged(i)
                          e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', String(i))
                          const cell = e.currentTarget.closest('[data-widget]')
                          if (cell) e.dataTransfer.setDragImage(cell, 24, 16)
                        }}
                        onDragEnd={endDrag} onKeyDown={(e) => onGripKey(i, e)}>
                        <GripVertical size={13} />
                      </button>
                      <span className="size">{cs} × {rs}</span>
                      <span className="sep" />
                      <button title={t('common.edit')} onClick={() => { setEditIdx(i); setNewIdx(null) }}><Pencil size={13} /></button>
                      <button className="del" title={t('common.delete')} onClick={() => del(i)}><Trash2 size={13} /></button>
                    </Chrome>
                    <Corner className="corner" title={t('settings.dash.size')} data-corner={i} onPointerDown={(e) => startSizing(i, e)} />
                    <Host>
                      {wire ? (
                        wire.type === 'chart' ? <ChartWidget widget={wire} filters={[]} filterValues={{}} />
                          : wire.type === 'table' ? <TableWidget widget={wire} filters={[]} filterValues={{}} />
                          : wire.type === 'stat' ? <StatWidget widget={wire} filters={[]} filterValues={{}} />
                          : wire.type === 'list' ? <ListWidget widget={wire} filters={[]} filterValues={{}} />
                          : wire.type === 'bars' ? <BarsWidget widget={wire} filters={[]} filterValues={{}} />
                          : wire.type === 'pivot' ? <PivotWidget widget={wire} filters={[]} filterValues={{}} />
                          : wire.type === 'text' ? <TextWidget widget={wire} />
                          : wire.type === 'links' ? <LinksWidget widget={wire} />
                          : wire.type === 'jobs' ? <JobsWidget widget={wire} />
                          : <KpiWidget widget={wire} filters={[]} filterValues={{}} />
                      ) : (
                        <Placeholder><span><Icon size={18} /><br />{t('settings.dash.configurePrompt', { kind })}</span></Placeholder>
                      )}
                    </Host>
                  </Cell>
                )
              })}
            </Grid>
          )}

          {/* Period — the date range control in the bar; every widget gets PERIOD_FROM / PERIOD_TO
              (and PREV_*) as binds, and the named date column is range-wrapped server-side. */}
          <FiltersPanel>
            <AddBar>
              <span style={{ fontSize: fontSize.sm, color: colors.text.muted, fontWeight: 600 }}>{t('settings.dash.period')}</span>
              {period
                ? <Button $size="sm" $variant="ghost" onClick={() => setPeriod(null)}><Trash2 size={13} /> {t('settings.dash.removePeriod')}</Button>
                : <Button $size="sm" $variant="ghost" onClick={() => setPeriod({ default: '', basis: [] })}><Plus size={13} /> {t('settings.dash.addPeriod')}</Button>}
            </AddBar>
            {period && (
              <>
                <FilterRow>
                  <Field label={t('settings.dash.periodDefault')}>
                    <SearchSelect value={sstr(period.default)} onChange={(v) => setPeriod({ ...period, default: v })}
                      options={PRESET_KEYS.map((k) => ({ value: k, label: t(`period.${k}`) }))}
                      anyLabel={t('settings.dash.periodAppDefault')} />
                  </Field>
                  <Field label={t('settings.dash.periodColumn')}>
                    <Input value={sstr(period.column)} onChange={(e) => setPeriod({ ...period, column: e.target.value })} placeholder="SOLD_ON" />
                  </Field>
                  <Field label={t('settings.dash.periodDd')}>
                    <Input value={sstr(period.dd)} onChange={(e) => setPeriod({ ...period, dd: e.target.value })} placeholder="SALES_DATE" />
                  </Field>
                </FilterRow>
                <AddBar>
                  <span style={{ fontSize: fontSize.sm, color: colors.text.muted }}>{t('settings.dash.periodBasis')}</span>
                  <Button $size="sm" $variant="ghost" onClick={() => setPeriod({ ...period, basis: [...((period.basis as Raw[]) ?? []), { value: '', label: '', column: '', dd: '' }] })}><Plus size={13} /> {t('settings.dash.addBasis')}</Button>
                </AddBar>
                {((period.basis as Raw[]) ?? []).map((b, i) => {
                  const patchBasis = (patch: Raw) => setPeriod({ ...period, basis: ((period.basis as Raw[]) ?? []).map((x, j) => (j === i ? { ...x, ...patch } : x)) })
                  return (
                    <FilterRow key={i}>
                      <Field label={t('settings.dash.basisValue')}><Input value={sstr(b.value)} onChange={(e) => patchBasis({ value: e.target.value })} placeholder="document" /></Field>
                      <Field label={t('settings.dash.dLabel')}><Input value={sstr(b.label)} onChange={(e) => patchBasis({ label: e.target.value })} placeholder={t('settings.dash.basisLabelPh')} /></Field>
                      <Field label={t('settings.dash.periodColumn')}><Input value={sstr(b.column)} onChange={(e) => patchBasis({ column: e.target.value })} placeholder="DOC_DATE" /></Field>
                      <Field label={t('settings.dash.periodDd')}><Input value={sstr(b.dd)} onChange={(e) => patchBasis({ dd: e.target.value })} /></Field>
                      <CloseBtn onClick={() => setPeriod({ ...period, basis: ((period.basis as Raw[]) ?? []).filter((_, j) => j !== i) })} title={t('common.delete')}><Trash2 size={14} /></CloseBtn>
                    </FilterRow>
                  )
                })}
              </>
            )}
          </FiltersPanel>

          {/* Filters — the bar above the live dashboard. Compact form list (id / label /
              dictionary key + the options query that fills the dropdown). */}
          <FiltersPanel>
            <AddBar>
              <span style={{ fontSize: fontSize.sm, color: colors.text.muted, fontWeight: 600 }}>{t('settings.dash.filters')}</span>
              <Button $size="sm" $variant="ghost" onClick={addFilter}><Plus size={13} /> {t('settings.dash.addFilter')}</Button>
            </AddBar>
            {filters.map((f, i) => {
              const o = (f.options as Raw) ?? {}
              return (
                <div key={i}>
                <FilterRow>
                  <Field label={t('settings.dash.filter.id')}>
                    <Input value={sstr(f.id)} onChange={(e) => patchFilter(i, { id: e.target.value })} placeholder="application" />
                  </Field>
                  <Field label={t('settings.dash.filter.label')}>
                    <Input value={sstr(f.label)} onChange={(e) => patchFilter(i, { label: e.target.value })} placeholder={t('settings.dash.dLabel')} />
                  </Field>
                  <Field label={t('settings.dash.filter.dictKey')}>
                    <Input value={sstr(f.dictionary_key)} onChange={(e) => patchFilter(i, { dictionary_key: e.target.value })} placeholder="APPS_ID" />
                  </Field>
                  <Field label={t('settings.dash.filter.source')}>
                    <Segmented>
                      <Segment on={typeof f.choicesText !== 'string'} onClick={() => patchFilter(i, { choicesText: undefined, options: { connector: '', query: '', value_column: '', label_column: '', ...(f.options as Raw) } })}>{t('settings.dash.filter.sourceQuery')}</Segment>
                      <Segment on={typeof f.choicesText === 'string'} onClick={() => patchFilter(i, { choicesText: sstr(f.choicesText), options: undefined })} data-filter-choices>{t('settings.dash.filter.sourceChoices')}</Segment>
                    </Segmented>
                  </Field>
                  {typeof f.choicesText === 'string' ? (
                    <>
                      <Field label={t('settings.dash.filter.choices')}>
                        <Textarea rows={3} value={sstr(f.choicesText)} placeholder={t('settings.dash.filter.choicesHint')} title={t('settings.dash.filter.choicesHint')}
                          onChange={(e) => patchFilter(i, { choicesText: e.target.value })} style={{ fontFamily: fonts.mono }} />
                      </Field>
                      <Checkbox checked={f.allow_all !== false} label={t('settings.dash.filter.allowAll')} onChange={(v) => patchFilter(i, { allow_all: v })} />
                    </>
                  ) : (<>
                  <Field label={t('settings.dash.filter.connector')}>
                    <SearchSelect sort value={sstr(o.connector)}
                      onChange={(v) => patchFilterOpt(i, { connector: v, query: '' })}
                      options={connectorOpts} placeholder={t('common.pick')} allowCustom />
                  </Field>
                  <Field label={t('settings.dash.filter.query')}>
                    <SearchSelect sort value={sstr(o.query)}
                      onChange={(v) => patchFilterOpt(i, { query: v })}
                      options={queryOptsFor(sstr(o.connector))}
                      placeholder={sstr(o.connector) ? t('common.pick') : t('settings.charts.pickConnFirst')} allowCustom />
                  </Field>
                  <Field label={t('settings.dash.filter.valueColumn')}>
                    <Input value={sstr(o.value_column)} onChange={(e) => patchFilterOpt(i, { value_column: e.target.value })} placeholder="APPS_ID" />
                  </Field>
                  <Field label={t('settings.dash.filter.labelColumn')}>
                    <Input value={sstr(o.label_column)} onChange={(e) => patchFilterOpt(i, { label_column: e.target.value })} placeholder="APPS_NAME" />
                  </Field>
                  </>)}
                  {/* the value the dashboard opens on — blank: every value */}
                  <Field label={t('settings.dash.filter.defaultValue')}>
                    <Input data-filter-default value={sstr(f.default_value)} placeholder={t('settings.dash.filter.defaultValueNone')}
                      onChange={(e) => patchFilter(i, { default_value: e.target.value || undefined })} />
                  </Field>
                  <CloseBtn onClick={() => setFilters((fs) => fs.filter((_, j) => j !== i))} title={t('common.delete')}><Trash2 size={14} /></CloseBtn>
                </FilterRow>
                <LocalizedTexts value={f.l as Localized | undefined} onChange={(l) => patchFilter(i, { l })}
                  fields={[{ key: 'label', label: t('settings.dash.filter.label'), base: sstr(f.label) }]} />
                {(() => {
                  if (!sstr(f.dictionary_key) || widgets.length === 0) return null
                  const { reached, missed } = reachOf(sstr(f.dictionary_key))
                  return (
                    <Reach>
                      {reached.length
                        ? <span>{t('settings.dash.filter.reaches', { list: reached.join(', ') })}</span>
                        : <span className="warn">{t('settings.dash.filter.reachesNone', { key: sstr(f.dictionary_key) })}</span>}
                      {reached.length > 0 && missed.length > 0 && <span className="muted"> · {t('settings.dash.filter.notReached', { list: missed.join(', ') })}</span>}
                    </Reach>
                  )
                })()}
                </div>
              )
            })}
          </FiltersPanel>
      </EditorModalShell>

      {editingInitial && (
        <WidgetEditorModal
          initial={editingInitial}
          scope={scope}
          chartsCatalog={chartsCatalog}
          onSave={onWidgetSave}
          onClose={onWidgetCancel}
        />
      )}
    </>
  )
}

export default DashboardEditorModal
