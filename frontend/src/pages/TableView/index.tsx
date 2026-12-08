// Run a connector's named SQL query: a param form built from the query's
// params/bind_params, then SELECT → a sortable/paged grid (ResultTable) or a
// writable statement → confirm + affected-rows banner. Rendered inside a tab
// (see components/TabHost) — `connector`/`query` come in as props, not route params.
import { lazy, Suspense, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { useLocation, useSearchParams } from 'react-router-dom'
import { Table as TableIcon, Play, BarChart3, Network, LayoutList, Square, BookOpen, Rows3, PencilLine } from 'lucide-react'
import { api, ApiError, streamNDJSON } from '../../api/client'
import type { Column, ConnectorMeta, QueryResult, SqlQueryMeta } from '../../types/connectors'
import { DateRangeFilter, PageLayout, Input, Field, Banner, Centered, Tag, Mono, Row, Segment, Segmented, Stack, ParamInput, SpinnerRing, Checkbox, useModals } from '../../common'
import { DrillCrumbs } from '../../common/DrillCrumbs'
import { colors, radius, fontSize, fonts } from '../../theme'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import { findMenuLabel } from '../../services/menuLabels'
import { setPageContext } from '../../services/aiContext'
import { bindsToSearchParams, stepTo, type DrillTarget, type EmbeddedDrill } from '../../services/drill'
import { tabPath } from '../../tabs/TabsContext'
import type { ScreenDetail } from '../../types/screens'
import { Meta } from './styled'
import { ResultTable } from './ResultTable'
import { ScreenDialog } from './ScreenDialog'
import { QuietChromeContext } from '../../common/quietChrome'
import { FilterPanel, type ServerFilter } from './FilterPanel'
import { defaultPeriods, filterBinds, isDateColumn, seededFilter } from '../../services/serverFilters'
import { heldMore, pagedBy, screenInputs, sortBinds, sqlInputs } from '../../services/serverSort'
import { linkedBound, monthBounds, periodColumns, periodState, topPeriodNames, withPeriod } from '../../services/screenPeriod'
import { applyChoices, choicesOf, type ScreenChoices } from '../../services/screenChoices'
import { facetBinds, facetGroups, pickedValues, withPicked } from '../../services/facets'
import { FacetBar } from './FacetBar'
import { SideList } from './SideList'
import { TopParam, TopSegments, asSegments } from './TopParam'
import { appRowCap, withAppColumns } from '../../services/appView'
import { paramsToSet } from '../../services/gridViews'
// ChartView pulls in Recharts (~75 kB gz) — split into its own chunk so the table view's
// initial load stays tight. The chunk only fetches when the operator toggles to Chart mode.
// an application's page opened in place over the screen (lazy: the pages' contract only when one is opened)
const AppPage = lazy(() => import('../AppPage'))
const ChartView = lazy(() => import('./ChartView').then((m) => ({ default: m.ChartView })))
// TreeView is much smaller (no third-party tree lib — recursive React) but follows the same
// lazy pattern for consistency. Only loads when the operator toggles to Tree mode AND only
// surfaces as a toggle when the screen carries a ``treeview`` config.
const TreeView = lazy(() => import('./TreeView').then((m) => ({ default: m.TreeView })))
// Summary (server-aggregated parent rows + expandable detail) — lazy, surfaces only when the
// screen carries a ``summary`` config. Fetches its own aggregate + per-group detail.
const SummaryView = lazy(() => import('./SummaryView').then((m) => ({ default: m.SummaryView })))
// the reader view (cards + a page): its own chunk, fetched by the screens that declare it

// Run / Max-rows controls — sized to sit inline with the grid's 28px-tall toolbar buttons
// (Run goes just right of the search box, Max-rows at the far right before the Filters button).
const RunBtn = styled.button`
  display: inline-flex; align-items: center; gap: 6px; height: 28px; padding: 0 14px; flex-shrink: 0;
  border: 1px solid ${colors.blue.border}; border-radius: ${radius.md}; background: ${colors.blue.bg};
  color: ${colors.blue.main}; font-size: ${fontSize.sm}; font-family: ${fonts.sans}; font-weight: 600; cursor: pointer;
  white-space: nowrap; transition: background 0.15s, color 0.15s, border-color 0.15s;
  &:hover:not(:disabled) { background: var(--hover-subtle); color: ${colors.text.primary}; }
  &:disabled { opacity: 0.5; cursor: default; }
`
/** The results, with the screen's side list (``Screen.side``) beside them when it has one. */
function BesideList({ side, children }: { side: ReactNode; children: ReactNode }) {
  if (!side) return <>{children}</>
  return <div style={{ display: 'flex', gap: 12, flex: 1, minHeight: 0 }}>{side}{children}</div>
}
const MaxRowsBox = styled.label`
  display: inline-flex; align-items: center; gap: 6px; height: 28px; padding: 0 10px; flex-shrink: 0;
  border: 1px solid ${colors.border}; border-radius: ${radius.md}; background: ${colors.bg.input};
  color: ${colors.text.muted}; font-size: ${fontSize.sm}; font-family: ${fonts.sans}; white-space: nowrap;
  & input {
    width: 60px; border: none; background: transparent; outline: none; text-align: right;
    color: ${colors.text.primary}; font-size: ${fontSize.sm}; font-family: ${fonts.sans};
    &::placeholder { color: ${colors.text.muted}; text-align: left; }
    &::-webkit-outer-spin-button, &::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }
  }
  &:focus-within { border-color: ${colors.blue.border}; }
`
// A two-state segmented control: [Table | Chart]. Sits at the right of the Meta line above the
// data area; the active half is highlighted. Always paired with a SELECT result — meaningless
// for writes, so it's hidden in those cases by render condition (not by disabling).
export default function TableView({ connector, query, screenApp, screenId, embedded }: { connector: string; query: string; screenApp?: string; screenId?: string
  /** Set when this view is an in-place drill opened by a parent grid: its binds, the crumbs above it, Back. */
  embedded?: EmbeddedDrill }) {
  const { t, i18n } = useTranslation()
  const modals = useModals()
  const { menus, findScreen, findScreenById } = useWorkspace()
  // URL search params seed the param form / filter panel on initial load — that's how the
  // row-menu's NavigateAction drill-down works ("?USR_ID=42" → the destination's USR_ID param
  // is pre-filled, then auto_load fires the query against that value). Also makes screens
  // deep-linkable / shareable. Only consumed once per (connector, query) mount; subsequent
  // user edits to the param form are not reflected back into the URL (the form is the source
  // of truth after that point).
  const [urlParams] = useSearchParams()
  const location = useLocation()
  // The drill binds: the URL's query string for a tab; the parent's binds for an in-place drill
  // (the same shape, so the seeding below is one code path).
  const searchParams = useMemo(() => (embedded ? bindsToSearchParams(embedded.binds) : urlParams), [embedded, urlParams])
  // Drill-down binds (bugfix): a row-menu ``navigate`` pushes ``/sql/<c>/<q>?<binds>`` to filter the
  // destination by the clicked row. ``drillKey`` is the URL query string; ``lastDrillKey`` is the
  // binds we've already applied to the filter/param state. The ``applyDrill`` effect (below
  // ``autoLoad``) reconciles them reactively — so the binds land regardless of the connector-vs-
  // screen fetch order, and re-applying on a re-navigation to an already-open tab (tabs are keyed
  // by (connector, query) only and stay mounted, so they don't remount on re-navigation). Without
  // this the operator sees ALL rows instead of the selected row's.
  const drillKey = searchParams.toString()
  const drillKeyRef = useRef(drillKey)
  useEffect(() => { drillKeyRef.current = drillKey }, [drillKey])
  const lastDrillKey = useRef<string | null>(null)
  const [meta, setMeta] = useState<SqlQueryMeta | null>(null)
  const [metaErr, setMetaErr] = useState<string | null>(null)
  const [params, setParams] = useState<Record<string, string>>({})
  const [filters, setFilters] = useState<Record<string, ServerFilter>>({})  // server-filter fields (v1's col_filter columns)
  const [maxRows, setMaxRows] = useState('')  // override the configured row cap for this run (DbVisualizer-style); blank = use the default
  const [result, setResult] = useState<QueryResult | null>(null)
  const [runErr, setRunErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  // Full screen detail — fetched lazily when the workspace flags a screen for this (connector,
  // query). Carries the dialog body the ScreenDialog renders; null means no screen / no dialog,
  // and ResultTable falls back to its inline grid editor.
  const [screen, setScreen] = useState<ScreenDetail | null>(null)
  // Table / Chart / Tree toggle. Chart pulls in Recharts (~75 kB gz) and Tree is a tiny
  // recursive React component — both lazy-imported. The Tree button only surfaces when the
  // current screen carries a ``treeview`` config (gate below); on screens without one the
  // toggle reads Table / Chart as before. Resets to 'table' on remount — opening a fresh
  // tab in chart or tree mode would surprise the operator.
  // a one-record screen's form put back as it was (its Cancel): drawn again from the record
  const [recordRound, setRecordRound] = useState(0)
  // drawn quietly (sdk.Screen light): see common/quietChrome.ts
  const quiet = useContext(QuietChromeContext)
  const [view, setView] = useState<'table' | 'chart' | 'tree' | 'summary' | 'reader' | 'rows' | 'editor'>('table')

  useEffect(() => {
    setMeta(null)
    setMetaErr(null)
    setResult(null)
    setScreen(null)
    api
      .get<ConnectorMeta>(`/api/connectors/${encodeURIComponent(connector)}`)
      .then((c) => {
        // A screen reads a query of an SQL connector — or an API connector's endpoint that says where
        // its rows are (liberty/connectors/api_rows.py): the same route serves both. Such an endpoint
        // is shown as a read-only query whose parameters are the endpoint's.
        let q: SqlQueryMeta | undefined
        if (c.type === 'sql') {
          // the binds the server sets (the environment picked, the language) are not inputs
          const found = c.queries.find((x) => x.name === query)
          q = found && sqlInputs(found)
        } else {
          const e = c.endpoints.find((x) => x.name === query && x.rows_field)
          if (e) q = { name: e.name, label: e.label, description: e.description, writable: false, statement_type: 'SELECT', bind_params: [],
            // the parameter that carries the row limit is the grid's "Max rows", not an input of its own
            // nor are those that carry the grid's sort and a filter's operator
            params: screenInputs(e), endpoint: true }
        }
        if (!q) throw new Error(`query ${query} not found on ${connector}`)
        setMeta(q)
        // Seed the param form: declared `default`s first, then overlay any matching URL search
        // params (NavigateAction's drill-down vehicle). Filter-flagged columns also flow into
        // the FilterPanel below — keyed by column name on the result, set both maps so whichever
        // gate the destination uses picks the value up.
        const init: Record<string, string> = {}
        for (const p of q.params) if (p.default != null) init[p.name] = p.default
        const declared = new Set([...q.params.map((p) => p.name), ...q.bind_params])
        // Only declared params are seeded here. Filter-column seeding (the drill-down vehicle —
        // Phase 3 moved filter columns to the Screen) is owned by the ``applyDrill`` effect below:
        // it waits for the screen so it knows which columns are filter-flagged, and it's reactive
        // (keyed on the URL binds), so it survives the connector-meta-vs-screen fetch race AND a
        // re-navigation to an already-open tab — both of which the old mount-time seed missed.
        searchParams.forEach((v, k) => { if (declared.has(k)) init[k] = v })
        setParams(init)
      })
      .catch((e) => setMetaErr(e instanceof ApiError ? e.message : String(e)))
    // searchParams intentionally NOT in deps — we capture its value at load time (effect re-runs
    // only when the tab switches to a different query). A back-button navigation that changes
    // ?USR_ID without changing (connector, query) won't re-seed; the user can hit Run.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [connector, query])

  // Fetch the full screen body iff a screen for this (connector, query) is in the workspace
  // catalog *and* carries at least one of the renderable bits (dialog / row_menu / toolbar
  // actions). A 404 (e.g. the catalog raced ahead of a delete) silently degrades to "no screen"
  // → inline editor; this is best-effort UX, not a security gate.
  // ``screenReady`` flips true once the screen-body fetch *settles* (loaded, 404'd, or no stub) —
  // applyDrill waits on this rather than on ``screen`` being non-null, so a screen whose body fails
  // to load doesn't hang the drill seed (and the auto-run it gates) forever.
  const [screenReady, setScreenReady] = useState(false)
  useEffect(() => {
    // When a specific screen is requested (a ``screen`` menu leaf → ``/screen/<app>/<id>``), open
    // THAT screen by id — two screens on the same read query stay distinct. Otherwise resolve the
    // screen by (connector, query) as usual (the inline / generic path).
    const stub = screenId ? findScreenById(screenApp ?? connector, screenId) : findScreen(connector, query)
    setScreenReady(false)
    // Phase 3 — every Screen drives per-query behaviour now (columns / auto_load / audit / max_rows
    // / update_query / etc.), so always fetch the full body when a Screen exists for this
    // (connector, query). Falls back to inline editor only when no screen is configured.
    if (!stub) { setScreen(null); setScreenReady(true); return }
    let cancelled = false
    api
      .get<ScreenDetail>(`/api/screens/${encodeURIComponent(stub.app)}/${encodeURIComponent(stub.id)}`)
      .then(async (s) => {
        if (cancelled) return
        setScreen(s)
        // The periods the date filters open on (a column's ``filter_period``) — set with the screen,
        // so the first (auto-load) run already applies them; a filter already set keeps its value.
        const periods = defaultPeriods((s.columns ?? []).filter((c) => c.filter))
        // … then what THIS user last chose at the top of this screen (its period and the date it is on, the
        // choices beside it), kept on the server: it wins over the screen's own opening period. Not when the
        // screen is opened from a link that says what to show.
        const tops = topPeriodNames(s)
        let last: ScreenChoices | null = null
        if ((tops.length > 0 || (s.top_bar?.length ?? 0) > 0) && drillKeyRef.current === '') {
          last = await api.get<{ views: { name: string; payload: ScreenChoices }[] }>(`/api/views/screen?key=${encodeURIComponent(`${s.app}/${s.id}`)}`)
            .then((r) => r.views.find((v) => v.name === 'choices')?.payload ?? null).catch(() => null)
          if (cancelled) return
        }
        if (Object.keys(periods).length || last) setFilters((cur) => applyChoices(last, { ...periods, ...cur }, {}, tops).filters)
        if (last?.params) setParams((cur) => ({ ...cur, ...last!.params }))
        // Drill-down filter seeding moved to the ``applyDrill`` effect below — it reads the screen
        // + URL reactively so it doesn't depend on this fetch winning a race or being captured at
        // the right moment.
      })
      .catch(() => { if (!cancelled) setScreen(null) })
      .finally(() => { if (!cancelled) setScreenReady(true) })
    return () => { cancelled = true }
  }, [findScreen, findScreenById, connector, query, screenApp, screenId])

  // Server-filter fields: columns flagged `filter` in the *screen*'s ``columns`` if present,
  // else the query's `columns` config (v1's col_filter). The migrated SQL is wrapped in
  // `SELECT * FROM (…) _flt WHERE …` with a `:<col>` + optional `:<col>_op` bind per such
  // column, so the value here actually pre-filters server-side. (Phase 1 prefers the screen
  // when set; Phase 2 will make this the only source.)
  const filterCols = useMemo(
    () => (screen?.columns?.length ? screen.columns : (meta?.columns ?? [])).filter((c) => c.filter),
    [screen, meta],
  )
  // The screen's period at the top (``period_columns``): one picker for these date columns, which then leave the
  // filter panel. It lives in ``filters`` like a column's own period — at most one of them carries it.
  // … and a date column whose filter is placed at the top (``filter_place``) joins it
  const periodCols = useMemo(() => {
    const dates = filterCols.filter(isDateColumn)
    const named = periodColumns(screen?.period_columns, dates)
    return [...named, ...dates.filter((c) => c.filter_place === 'top' && !named.includes(c))]
  }, [screen, filterCols])
  const periodNames = useMemo(() => periodCols.map((c) => c.name), [periodCols])
  // The screen's counted groups (``facets``): chips above the list for ONE filter column, which then leaves the panel.
  const facetDef = useMemo(() => {
    const f = screen?.facets
    const col = f ? filterCols.find((c) => c.name.toLowerCase() === f.column.toLowerCase()) : undefined
    return f && col ? { column: col.name, query: f.query, connector: f.connector || connector } : null
  }, [screen, filterCols, connector])
  const [facetRows, setFacetRows] = useState<Record<string, unknown>[]>([])
  const groups = useMemo(() => facetGroups(facetRows), [facetRows])
  const facetPicked = useMemo(() => (facetDef ? pickedValues(filters[facetDef.column]) : []), [facetDef, filters])
  const loadFacets = useCallback(async (binds: Record<string, string>) => {
    if (!facetDef) return
    try {
      const qs = new URLSearchParams(binds).toString()
      const r = await api.get<QueryResult>(`/api/sql/${encodeURIComponent(facetDef.connector)}/${encodeURIComponent(facetDef.query)}${qs ? `?${qs}` : ''}`)
      setFacetRows(r.rows)
    } catch { /* the counts are a help: the list stands without them */ }
  }, [facetDef])
  // The screen's list beside its rows (``side``): the values of ONE filter column in groups, one picked at a time.
  const sideDef = useMemo(() => {
    const f = screen?.side
    const col = f ? filterCols.find((c) => c.name.toLowerCase() === f.column.toLowerCase()) : undefined
    return f && col ? { column: col.name, query: f.query, connector: f.connector || connector } : null
  }, [screen, filterCols, connector])
  const [sideRows, setSideRows] = useState<Record<string, unknown>[]>([])
  const sideGroups = useMemo(() => facetGroups(sideRows), [sideRows])
  const sidePicked = sideDef ? (pickedValues(filters[sideDef.column])[0] ?? '') : ''
  const loadSide = useCallback(async (binds: Record<string, string>) => {
    if (!sideDef) return
    try {
      const qs = new URLSearchParams(binds).toString()
      const r = await api.get<QueryResult>(`/api/sql/${encodeURIComponent(sideDef.connector)}/${encodeURIComponent(sideDef.query)}${qs ? `?${qs}` : ''}`)
      setSideRows(r.rows)
    } catch { /* the list is a help: the rows stand without it */ }
  }, [sideDef])
  const pickSide = (value: string) => {
    if (!sideDef) return
    setFilters((f) => { const { [sideDef.column]: _gone, ...rest } = f; return value ? { ...rest, [sideDef.column]: { op: 'equals', val: value } } : rest })
    setPeriodPicked((n) => n + 1)
  }
  // What the screen shows at the top, on the period's line (``top_bar``): parameters of the read and filter columns.
  // (inside an application's page, the values the page gives are its own: not offered again at the top)
  const pinned = useMemo(() => new Set(embedded?.inPage ? Object.keys(embedded.binds).map((k) => k.toLowerCase()) : []), [embedded])
  const topNames = useMemo(() => (screen?.top_bar ?? []).filter((n) => !pinned.has(n.toLowerCase())), [screen, pinned])
  // the filter columns shown there: those named in ``top_bar``, then those whose own setting places them at the top
  const topCols = useMemo(() => {
    const fits = (c: Column | undefined): c is Column => !!c && !periodNames.includes(c.name) && c.name !== facetDef?.column && c.name !== sideDef?.column
    const named = topNames.map((n) => filterCols.find((c) => c.name.toLowerCase() === n.toLowerCase())).filter(fits)
    return [...named, ...filterCols.filter((c) => c.filter_place === 'top' && fits(c) && !named.includes(c))]
  }, [topNames, filterCols, periodNames, facetDef, sideDef])
  // the top line, in order: what ``top_bar`` names (parameters and columns), then the columns placed there
  const topLine = useMemo(
    () => [...topNames, ...topCols.filter((c) => !topNames.some((n) => n.toLowerCase() === c.name.toLowerCase())).map((c) => c.name)],
    [topNames, topCols],
  )
  const panelCols = useMemo(
    () => filterCols.filter((c) => !periodNames.includes(c.name) && c.name !== facetDef?.column && c.name !== sideDef?.column && !topCols.includes(c)),
    [filterCols, periodNames, facetDef, sideDef, topCols],
  )
  const [periodBasis, setPeriodBasis] = useState<string | undefined>(undefined)
  const period = useMemo(() => periodState(periodNames, filters, periodBasis), [periodNames, filters, periodBasis])
  // What the reader chose at the top is KEPT for this user and this screen (a moment after each change), so the
  // screen opens on it the next time; and every choice — the top, the filters, the groups ticked — goes with a
  // saved grid view (services/screenChoices.ts).
  const topParamNames = useMemo(
    () => topLine.filter((n) => !topCols.some((c) => c.name.toLowerCase() === n.toLowerCase()))
      .map((n) => meta?.params.find((p) => p.name.toLowerCase() === n.toLowerCase())?.name).filter((n): n is string => !!n),
    [topLine, topCols, meta],
  )
  const keepTimer = useRef<number | undefined>(undefined)
  useEffect(() => {
    if (!screenReady || !screen || drillKey !== '' || (periodNames.length === 0 && topLine.length === 0)) return
    const payload = choicesOf(filters, params, periodNames, { columns: topCols.map((c) => c.name), params: topParamNames, basis: periodBasis })
    window.clearTimeout(keepTimer.current)
    keepTimer.current = window.setTimeout(() => {
      api.put('/api/views/screen', { key: `${screen.app}/${screen.id}`, name: 'choices', payload }).catch(() => { /* not kept: the next visit opens on the screen's own */ })
    }, 800)
    return () => window.clearTimeout(keepTimer.current)
  }, [filters, params, periodNames, topCols, topParamNames, periodBasis, screen, screenReady, drillKey, topLine.length])
  const viewExtra = useCallback(
    () => ({ choices: choicesOf(filters, params, periodNames, { params: (meta?.params ?? []).map((p) => p.name), basis: periodBasis }) }),
    [filters, params, periodNames, meta, periodBasis],
  )
  // a shared view that sets the read's parameters (``ScreenView.params``: whole invoices, one line per event): the list
  // is read again with them — only when a value changes, so the view the grid opens on does not read it twice
  const paramsRef = useRef(params)
  useEffect(() => { paramsRef.current = params }, [params])
  const onViewExtra = useCallback((extra: Record<string, unknown>) => {
    const set = paramsToSet(paramsRef.current, extra.params as Record<string, string> | undefined)
    if (Object.keys(set).length) {
      paramsRef.current = { ...paramsRef.current, ...set }
      setParams((cur) => ({ ...cur, ...set }))
      setPeriodPicked((n) => n + 1)
    }
    const kept = extra.choices as ScreenChoices | undefined
    if (!kept) return
    setFilters((f) => applyChoices(kept, f, {}, periodNames, { replace: true }).filters)
    if (kept.params) setParams((cur) => ({ ...cur, ...kept.params }))
    if (kept.period) setPeriodBasis(kept.period.basis)
    setPeriodPicked((n) => n + 1)
  }, [periodNames])
  const filterBindNames = useMemo(() => {
    const s = new Set<string>()
    for (const c of filterCols) { s.add(c.name); s.add(`${c.name}_op`); s.add(`${c.name}_from`); s.add(`${c.name}_to`) }
    return s
  }, [filterCols])

  // the set/non-empty server filters as {col: value} — drives the grid's `visible_when` columns
  const activeFilters = useMemo(
    () => Object.fromEntries(Object.entries(filters).filter(([, f]) => f.val !== '').map(([k, f]) => [k, f.val])),
    [filters],
  )

  // The run params + active server filters as a flat dict — what run() sends, also fed to the
  // SummaryView so the aggregate + its detail respect the current filters.
  const summaryParams = useMemo<Record<string, string>>(() => {
    const sent: Record<string, string> = {}
    for (const [k, v] of Object.entries(params)) if (v !== '') sent[k] = v
    Object.assign(sent, filterBinds(filters))   // a value → <col> + <col>_op, a period → <col>_from / <col>_to
    return sent
  }, [params, filters])

  // Open in Summary mode when the screen declares a summary config (the materialised-rollup
  // replacement is the natural landing view). Fires once per screen load; the operator can
  // still switch to Table/Chart afterwards.
  useEffect(() => {
    if (screen?.editor) setView('editor')
    else if (screen?.rows) setView('rows')
    else if (screen?.reader) setView('reader')
    else if (screen?.summary) setView('summary')
  }, [screen])

  // the parameters a shared view sets: the view says them, they are not offered as inputs
  const viewSet = useMemo(
    () => new Set((screen?.views ?? []).flatMap((v) => Object.keys(v.params ?? {})).map((n) => n.toLowerCase())),
    [screen],
  )
  const paramNames = useMemo(() => {
    if (!meta) return [] as string[]
    const seen = new Set<string>()
    const out: string[] = []
    for (const n of [...meta.bind_params, ...meta.params.map((p) => p.name)]) {
      // filter columns get their own panel, the top's parameters their own line, the page's own values none
      if (!seen.has(n) && !filterBindNames.has(n) && !pinned.has(n.toLowerCase()) && !viewSet.has(n.toLowerCase()) && !topNames.some((x) => x.toLowerCase() === n.toLowerCase())) {
        seen.add(n)
        out.push(n)
      }
    }
    return out
  }, [meta, filterBindNames, topNames, pinned, viewSet])

  // Live row count while the streaming SELECT is in flight — surfaced on the Run button so
  // the operator sees "Running… 1,200 rows" instead of an undifferentiated spinner. Reset to
  // null on each new run + when the result lands.
  const [streamCount, setStreamCount] = useState<number | null>(null)
  // AbortController for the in-flight stream — cancelled when the user navigates away or
  // kicks off a new run. The fetch reader's `cancel()` releases the server-side cursor too.
  const streamAbortRef = useRef<AbortController | null>(null)
  // a read the user stopped: the rows received so far stay, a line says it was stopped (the server cancels the query)
  const [stopped, setStopped] = useState<number | null>(null)

  const appCap = appRowCap(screen?.app_view)   // the row cap the application's view asks, when none is typed
  const run = useCallback(async () => {
    if (!meta) return
    if (meta.writable) {
      const ok = await modals.confirm({
        title: t('table.run'),
        message: t('table.runWritableConfirm', { q: `${connector}.${query}` }),
        confirmLabel: t('table.run'),
      })
      if (!ok) return
    }
    // Cancel any in-flight stream before starting a new one — releases the previous server-
    // side cursor + lets the next run's `meta` event swap columns cleanly.
    streamAbortRef.current?.abort()
    setBusy(true)
    setStopped(null)
    setRunErr(null)
    setStreamCount(null)
    const sent: Record<string, string> = {}
    for (const [k, v] of Object.entries(params)) if (v !== '') sent[k] = v
    Object.assign(sent, filterBinds(filters))   // a value → <col> + <col>_op, a period → <col>_from / <col>_to
    Object.assign(sent, sortBinds(gridSort.current))   // a server that sorts is asked for the grid's order (ignored by any other)
    // the page asked of a server that pages: the one the pager asked for, the first after anything else changed
    const page = keepPage.current ? pageAsked.current : 1
    keepPage.current = false; pageAsked.current = page
    if (page > 1) sent._page = String(page)
    if (facetDef) void loadFacets(facetBinds(sent, facetDef.column))   // the groups' counts, for the same period and choices
    if (sideDef) void loadSide(facetBinds(sent, sideDef.column))       // the side list's, likewise
    // `_limit=N` overrides the connector/pool/query row cap for this run — typed, else the application's view's cap
    const limit = maxRows.trim() || appCap
    try {
      if (meta.statement_type === 'SELECT') {
        // **Streaming path** — emits `meta` once (columns + cap), then N `rows` events
        // (chunks of 100 rows each by default), then `done`. We assemble a growing
        // QueryResult and re-render in batched flushes (every ~120ms) so the operator sees
        // rows appear live without React stuttering on per-chunk re-renders. On a 15K-row
        // query that took ~6s end-to-end before, the first rows land in ~100ms and the grid
        // is responsive throughout.
        // ``_screen`` / ``_app`` pin THIS screen's hints when several screens share one read_query
        // (a copied screen with different hidden columns) — else the backend applies the first
        // match's hints (the original).
        const qs = new URLSearchParams({
          ...sent, _stream: '1',
          ...(limit ? { _limit: limit } : {}),
          ...(screenId ? { _screen: screenId, _app: screenApp ?? connector } : {}),
        }).toString()
        const path = `/api/sql/${encodeURIComponent(connector)}/${encodeURIComponent(query)}?${qs}`
        const ctrl = new AbortController()
        streamAbortRef.current = ctrl
        const startedAt = performance.now()
        let cols: Column[] = []
        let allRows: Record<string, unknown>[] = []
        let lastFlush = startedAt
        let streamErr: string | null = null

        let serverSort = false
        let serverPages = false
        let pageSize = 0
        let note: string | null = null
        const flush = (finalEvent?: { truncated: boolean; duration_ms: number; available?: number | null }) => {
          const dur = finalEvent ? finalEvent.duration_ms : (performance.now() - startedAt)
          // Copy `allRows` so React sees a new array reference (and TanStack's row model
          // picks up the new rows). The Column array is replaced on every flush too — it's
          // small and the meta event sets it once at the top of the stream.
          setResult({
            connector, query,
            statement_type: 'SELECT',
            columns: cols,
            rows: [...allRows],
            rowcount: -1,
            row_count: allRows.length,
            duration_ms: dur,
            truncated: finalEvent?.truncated ?? false,
            available: finalEvent?.available ?? null,
            server_sort: serverSort,
            server_pages: serverPages, page, page_size: pageSize,
            note,
          })
        }

        await streamNDJSON(path, { method: 'GET', signal: ctrl.signal }, (data) => {
          const ev = data as
            | { kind: 'meta'; columns: Column[]; cap: number; chunk_size: number; server_sort?: boolean; server_pages?: boolean; note?: string | null }
            | { kind: 'rows'; rows: Record<string, unknown>[]; sent: number }
            | { kind: 'done'; total: number; truncated: boolean; duration_ms: number; rowcount: number; available?: number | null }
            | { kind: 'error'; detail: string }
            | { kind: 'unknown' }
          if (ev.kind === 'meta') {
            cols = ev.columns
            serverSort = !!ev.server_sort
            serverPages = !!ev.server_pages; pageSize = ev.cap
            note = ev.note ?? null
            allRows = []
            // Seed the grid with the columns immediately — empty rows yet, but the headers
            // + filter row paint right away while the first chunk is still in flight.
            flush()
          } else if (ev.kind === 'rows') {
            allRows = allRows.concat(ev.rows)
            setStreamCount(ev.sent)
            const now = performance.now()
            // Batched re-render — every ~120ms or so. Under that interval, React + TanStack
            // would do per-chunk diffs and we'd lose the speedup. The final `done` event
            // forces a flush regardless of timing.
            if (now - lastFlush > 120) {
              lastFlush = now
              flush()
            }
          } else if (ev.kind === 'done') {
            flush({ truncated: ev.truncated, duration_ms: ev.duration_ms, available: ev.available })
          } else if (ev.kind === 'error') {
            streamErr = ev.detail
          }
        })

        if (streamErr) setRunErr(streamErr)
      } else {
        const res = await api.post<QueryResult>(
          `/api/sql/${encodeURIComponent(connector)}/${encodeURIComponent(query)}`,
          { params: sent },
        )
        setResult(res)
      }
    } catch (e) {
      // An AbortError from a deliberate cancellation isn't an error to surface — the operator
      // just kicked off another run, or navigated away. Anything else is real.
      if ((e as { name?: string }).name === 'AbortError') return
      setRunErr(e instanceof ApiError ? e.message : String(e))
    } finally {
      setBusy(false)
      setStreamCount(null)
    }
  }, [meta, params, filters, maxRows, appCap, connector, query, screenApp, screenId, t, modals, facetDef, loadFacets, sideDef, loadSide])

  // The grid's sort. A server that sorts (an endpoint's `sort_param`) and returned only its first rows is asked
  // again in that order — else the sort would only reorder the rows in hand. With every row in hand, or a
  // source that does not sort, the grid's own sort is the whole answer and nothing is asked.
  const gridSort = useRef<{ id: string; desc: boolean }[]>([])
  // The page of a server that returns its rows page by page (an endpoint's `page_param`): the pager asks for it and
  // the list is read again; any other read (Run, a filter, a sort, the period) starts again at the first page.
  const pageAsked = useRef(1)
  const keepPage = useRef(false)
  const askPage = useCallback((n: number) => { pageAsked.current = Math.max(1, n); keepPage.current = true; void runRef.current() }, [])
  const [sortAsked, setSortAsked] = useState(0)
  const partial = !!result?.server_sort && !!result.truncated
  const onGridSort = useCallback((sorting: { id: string; desc: boolean }[]) => {
    gridSort.current = sorting
    if (partial) setSortAsked((n) => n + 1)
  }, [partial])
  const runRef = useRef(run)
  useEffect(() => { runRef.current = run }, [run])
  useEffect(() => { if (sortAsked) void runRef.current() }, [sortAsked])
  // A period picked in the bar at the top re-reads the list at once on a screen that loads by itself (``auto_load``):
  // the period is the first thing a reader changes, it needs no click on Run. Elsewhere Run stays the reader's.
  const [periodPicked, setPeriodPicked] = useState(0)
  const autoLoadsRef = useRef(false)
  useEffect(() => { if (periodPicked && autoLoadsRef.current) void runRef.current() }, [periodPicked])

  // Abort the in-flight stream when the screen unmounts (tab close / route change). Without
  // this the server keeps the cursor open until the client connection drops — wasteful, and
  // on Oracle can leak cursors at the pool level until they're recycled.
  useEffect(() => () => { streamAbortRef.current?.abort() }, [])

  // True when *this* tab's TableView is the active route. Every tab stays mounted (TabHost) and
  // they all share one ``useSearchParams`` / ``useLocation``, so the URL binds belong to whichever
  // tab the path points at — gate the drill logic on this so an inactive tab never reacts to
  // another tab's drill URL. A screen tab routes through ``/screen/<app>/<id>`` (not
  // ``/sql/<connector>/<query>``), so match the right path — otherwise the drill binds (filters
  // passed between screens) never seed and auto_load runs unfiltered.
  // An in-place drill lives in its parent's tab: it is "on its tab" exactly when the parent is.
  const onThisTab = embedded ? embedded.active : location.pathname === (
    screenId
      ? tabPath({ kind: 'screen', connector: screenApp ?? connector, target: screenId })
      : tabPath({ kind: 'sql', connector, target: query })
  )  // a list read again on its own (``refresh_seconds``) while it is shown, its Live switch on, nothing being read and no
  // window open over it (a record being changed is not read again under the user)
  const [live, setLive] = useState(true)
  const busyRef = useRef(busy)
  useEffect(() => { busyRef.current = busy }, [busy])
  const everySeconds = screen?.refresh_seconds ?? 0
  const hasRows = !!result
  useEffect(() => {
    if (!everySeconds || !live || !onThisTab || !hasRows) return
    const id = window.setInterval(() => {
      if (busyRef.current || document.hidden || document.querySelector('[role="dialog"]')) return
      void runRef.current()
    }, everySeconds * 1000)
    return () => window.clearInterval(id)
  }, [everySeconds, live, onThisTab, hasRows])


  // Auto-load: run a SELECT immediately when the screen opens, once, if the screen asks for it.
  // Phase 3 — ``auto_load`` is a screen-level flag now; fall back to the (deprecated) meta-level
  // bool for back-compat with connectors-only setups.
  const autoLoad = screen?.auto_load ?? meta?.auto_load ?? false
  // A link that gives values (filters, parameters) says what to show: the screen runs with them at once, even one
  // that otherwise waits for Run (``auto_load`` off) — set by applyDrill below once the link's values are applied.
  const [linkAsks, setLinkAsks] = useState(false)
  const autoRan = useRef(false)
  useEffect(() => { autoLoadsRef.current = autoLoad && meta?.statement_type === 'SELECT' }, [autoLoad, meta])
  useEffect(() => { autoRan.current = false; setLinkAsks(false) }, [connector, query])
  useEffect(() => {
    if (!(autoLoad || linkAsks) || meta?.statement_type !== 'SELECT' || autoRan.current || result || busy) return
    if (!screenReady) return   // the screen's filters (its default periods) apply to the first run
    // Hold the first auto-run until any drill-down binds in the URL have been *applied* to the
    // filter/param state (``applyDrill`` below marks them once meta + screen are ready). Without
    // this the auto-run could fire before the binds land → the row-menu "Display Roles" shows ALL
    // rows. ``lastDrillKey`` tracks the applied binds; while they differ we wait.
    if (onThisTab && drillKey && drillKey !== lastDrillKey.current) return
    autoRan.current = true
    run()
  }, [autoLoad, linkAsks, meta, result, busy, run, onThisTab, drillKey, screenReady])

  // applyDrill — seed the param form + filter panel from the URL drill binds, *reactively*. Fires
  // whenever this tab is the active route and the URL binds differ from what's been applied, so it
  // covers all the cases the old mount-time seed missed: the connector-meta-vs-screen fetch race,
  // a re-navigation to an already-open tab, and a reactivated tab. Waits for ``meta`` (declared
  // param names) and — when a screen exists — the screen body (so the filter-flagged columns are
  // known) before marking the binds applied, so it never seeds with half the picture.
  useEffect(() => {
    if (!onThisTab || drillKey === lastDrillKey.current) return
    if (drillKey === '') { lastDrillKey.current = drillKey; return }  // no binds → nothing to seed
    if (!meta || !screenReady) return                                // wait for declared params + screen filter cols
    const declared = new Set([...meta.params.map((p) => p.name), ...meta.bind_params])
    const filterCols = new Map((screen?.columns ?? []).filter((c) => c.filter).map((c) => [c.name, c]))
    const nextParams: Record<string, string> = {}
    const nextFilters: Record<string, ServerFilter> = {}
    searchParams.forEach((v, k) => {
      // a PERIOD on a date filter column: ``<COLUMN>_from`` / ``<COLUMN>_to`` (either bound alone is a period too), or a
      // month: ``<COLUMN>_month``
      const bound = linkedBound(k, [...filterCols.values()].filter(isDateColumn).map((c) => c.name))
      if (bound) {
        const cur = nextFilters[bound.column] ?? { op: 'period', val: '', to: '', preset: 'custom' as const }
        const month = bound.end === 'month' ? monthBounds(v) : null           // ``<COLUMN>_month=2026-04``: that whole month
        nextFilters[bound.column] = month ? { ...cur, val: month.from, to: month.to } : bound.end === 'from' ? { ...cur, val: v } : { ...cur, to: v }
        return
      }
      if (declared.has(k)) nextParams[k] = v
      // an exact match (the SQL wrap's ``equals``) — a date on a date column as that one day's period
      if (filterCols.has(k)) nextFilters[k] = seededFilter(filterCols.get(k), v)
    })
    lastDrillKey.current = drillKey                                  // applied (meta + screen ready)
    if (Object.keys(nextParams).length === 0 && Object.keys(nextFilters).length === 0) return
    setParams((cur) => ({ ...cur, ...nextParams }))
    // A screen with ONE period at the top shows what the link says: the link's period on its date, or — when the
    // link names none — every date, never the screen's own opening period laid over the link's values.
    const tops = screen ? topPeriodNames(screen) : []
    setFilters((cur) => ({ ...Object.fromEntries(Object.entries(cur).filter(([k]) => !tops.includes(k))), ...nextFilters }))
    // Re-arm the first run so it runs with the freshly-applied binds (covers a re-navigation where the
    // grid already shows a previous result). The link gave values: it said what to show, so a screen
    // that waits for Run (auto_load off) runs with them too.
    autoRan.current = false
    setResult(null)
    if (!autoLoad) setLinkAsks(true)
  }, [onThisTab, drillKey, meta, screen, screenReady, searchParams, autoLoad])

  // Phase 1 — overlay the screen's ``columns`` (when set) on top of the SQL result's discovered
  // columns. The screen ships the resolved label/format/hidden/filter/filter_from/visible_when/
  // rule/width/align/dd from its own ColumnHint list; the SQL result carries the discovered
  // ``type`` (best-effort, from cursor.description). The merge: each screen column wins for
  // display; ``type`` comes from the matching result column (case-insensitive); result columns
  // the screen doesn't hint at follow at the end (keep discovery order, unhinted). Empty
  // screen.columns → pass the result through untouched (back-compat).
  const effectiveResult = useMemo<QueryResult | null>(() => {
    if (!result) return null
    if (!screen?.columns?.length) return screen?.app_view ? { ...result, columns: withAppColumns(result.columns, screen.app_view) } : result
    const byLower = new Map(result.columns.map((c) => [c.name.toLowerCase(), c]))
    const used = new Set<string>()
    const merged: typeof result.columns = []
    for (const sc of screen.columns) {
      const rc = byLower.get(sc.name.toLowerCase())
      if (!rc) continue   // stale screen hint — column the query doesn't return
      used.add(rc.name)
      merged.push({ ...sc, name: rc.name, type: rc.type ?? sc.type ?? null })
    }
    for (const rc of result.columns) {
      if (!used.has(rc.name)) merged.push(rc)
    }
    // the titles, widths, wrap and alignment the application's view gives (``view_from``: services/appView.ts)
    return { ...result, columns: withAppColumns(merged, screen.app_view) }
  }, [result, screen])
  const denied = useMemo(() => new Set(screen?.rights_denied ?? []), [screen])
  // the side list's *All*: how many rows the screen lists without a value picked there (the last such run's count)
  const [sideTotal, setSideTotal] = useState<number | null>(null)
  useEffect(() => { if (sideDef && !sidePicked && effectiveResult) setSideTotal(effectiveResult.row_count) }, [sideDef, sidePicked, effectiveResult])

  // Title: a screen (on an SQL query or an endpoint) is named by its own label, in the reader's language (the
  // server says it); its description — often a sentence — is the line under it. A query opened bare (no screen)
  // is named by its description, its label, its menu entry, then its technical name. An endpoint's description is
  // a sentence about what it does ("Read. The managed instances…"), never a title before its label.
  const menuLabel = findMenuLabel(menus, { kind: 'sql', connector, target: query })
  const friendlyName = meta?.endpoint || screen
    ? (screen?.label || meta?.label || menuLabel || meta?.description || `${connector}.${query}`)
    : (meta?.description || meta?.label || menuLabel || `${connector}.${query}`)
  // the line under a screen's title: its description when it says more than the title (never the query's name)
  const screenSub = screen?.description && screen.description.trim() !== friendlyName.trim() ? screen.description : null

  // The AI assistant's page context: while this tab is the active route, publish what the user
  // sees — the screen, the active filters, the loaded rows' shape and the row they last clicked —
  // so the chat drawer can send it along (services/aiContext; the chat renders + caps the text).
  const [currentRow, setCurrentRow] = useState<Record<string, unknown> | null>(null)
  useEffect(() => { setCurrentRow(null) }, [result])
  // The in-place drill opened from this grid (a `navigate` action with `inline = true`): rendered
  // over this view inside the same tab, this view staying mounted behind it with its rows and
  // filters. A drill from the drilled view nests the same way.
  const [drill, setDrill] = useState<DrillTarget | null>(null)
  useEffect(() => { setDrill(null) }, [connector, query])
  useEffect(() => {
    if (!onThisTab || drill) return
    setPageContext({
      path: location.pathname, app: screenApp ?? connector, kind: screenId ? 'screen' : 'sql', title: friendlyName,
      connector, query, screen: screen?.id ?? screenId ?? null, filters: summaryParams,
      rowCount: result?.rows.length, truncated: result?.truncated, columns: result?.columns.map((c) => c.name), row: currentRow,
      sensitive: result?.columns.filter((c) => c.sensitive).map((c) => c.name),
    })
  }, [onThisTab, drill, location.pathname, screenApp, connector, query, screenId, screen, friendlyName, summaryParams, result, currentRow])

  if (metaErr)
    return (
      <PageLayout icon={<TableIcon size={18} />} title={friendlyName}>
        <Banner $tone="error">{metaErr}</Banner>
      </PageLayout>
    )
  if (!meta)
    return (
      <PageLayout icon={<TableIcon size={18} />} title={friendlyName}>
        <Centered />
      </PageLayout>
    )

  const hasSelectResult = result?.statement_type === 'SELECT'
  const crumbs = embedded?.crumbs ?? []
  // override this run's row cap (DbVisualizer-style) — blank = the configured connector/pool/query cap
  const maxRowsField = meta.statement_type === 'SELECT' ? (
    <MaxRowsBox title={t('table.maxRowsHint')}>
      {t('table.maxRows')}
      <input
        type="number" min={1} placeholder={t('table.maxRowsHint')}
        value={maxRows} onChange={(e) => setMaxRows(e.target.value)}
      />
    </MaxRowsBox>
  ) : null
  // Live row count surfaces inside the Run button while a stream is in flight — operator
  // sees "Running… 1,200 rows" instead of an undifferentiated spinner. The streaming SELECT
  // path keeps appending; this just reads the running cumulative count.
  const runLabel = busy
    ? (streamCount != null
        ? t('table.runningRows', { count: streamCount })
        : t('common.running'))
    : t('common.run')
  const stop = () => { setStopped(streamCount ?? 0); streamAbortRef.current?.abort() }
  const runBtn = (
    <>
      <RunBtn onClick={run} disabled={busy}>
        {busy ? <SpinnerRing size={13} thickness={2} /> : <Play size={13} />}
        {runLabel}
      </RunBtn>
      {busy && meta?.statement_type === 'SELECT' && (
        <RunBtn onClick={stop} title={t('table.stopHint')} data-run-stop><Square size={12} /> {t('table.stop')}</RunBtn>
      )}
    </>
  )
  // The standalone control bar carries the param form; it also carries Run + Max-rows until the
  // first SELECT result lands — after that those two move into the grid's own toolbar (see below),
  // so the data has the screen to itself.
  // … unless the answer has no column at all (an endpoint that had nothing to list): no grid is drawn
  // then, so Run stays here — a screen must always be able to read again.
  const gridless = hasSelectResult && (result?.columns.length ?? 0) === 0
  const showBar = paramNames.length > 0 || !hasSelectResult || gridless
  // the views of the result (editor, rows, reader, table, chart, tree, summary): in the meta line, or folded with the
  // grid's tools when the screen is drawn quietly
  const viewSwitch = effectiveResult && effectiveResult.columns.length > 0 ? (
    <Segmented role="group" aria-label={t('table.viewToggle')} style={{ alignSelf: 'center' }}>
      {screen?.editor && (
        <Segment on={view === 'editor'} onClick={() => setView('editor')} title={t('table.viewEditor')} icon={<PencilLine size={12} />}>
          {t('table.viewEditor')}
        </Segment>
      )}
      {screen?.rows && (
        <Segment on={view === 'rows'} onClick={() => setView('rows')} title={t('table.viewRows')} icon={<Rows3 size={12} />}>
          {t('table.viewRows')}
        </Segment>
      )}
      {screen?.reader && (
        <Segment on={view === 'reader'} onClick={() => setView('reader')} title={t('table.viewReader')} icon={<BookOpen size={12} />}>
          {t('table.viewReader')}
        </Segment>
      )}
      <Segment on={view === 'table'} onClick={() => setView('table')} title={t('table.viewTable')} icon={<TableIcon size={12} />}>
        {t('table.viewTable')}
      </Segment>
      <Segment on={view === 'chart'} onClick={() => setView('chart')} title={t('table.viewChart')} icon={<BarChart3 size={12} />}>
        {t('table.viewChart')}
      </Segment>
      {/* Tree button gated on the screen carrying a ``treeview`` config — surfaces
          on hierarchy-shaped screens (security_menus, sod_processes, …) and stays
          hidden on flat tables. */}
      {screen?.treeview && (
        <Segment on={view === 'tree'} onClick={() => setView('tree')} title={t('table.viewTree')} icon={<Network size={12} />}>
          {t('table.viewTree')}
        </Segment>
      )}
      {/* Summary button gated on the screen carrying a ``summary`` config — server
          aggregated parent rows + expandable detail. */}
      {screen?.summary && (
        <Segment on={view === 'summary'} onClick={() => setView('summary')} title={t('table.viewSummary')} icon={<LayoutList size={12} />}>
          {t('table.viewSummary')}
        </Segment>
      )}
    </Segmented>
  ) : null
  // one record (a setting, ``single_record``): its form alone, saved in place — no run bar, no list, no grid toolbar
  const single = !!screen?.single_record && effectiveResult?.statement_type === 'SELECT' && effectiveResult.rows.length > 0 ? effectiveResult : null

  return (
    <>
    {drill && (() => {
      // A screen target resolves like the /screen/<app>/<id> route does (ScreenTab): the screen's
      // own connector and read query, the screen pinned; a query target opens as is.
      const scr = drill.screen ? findScreenById(drill.connector, drill.screen) : null
      const crumbsBelow = [...crumbs, { label: friendlyName, onClick: () => setDrill(null) }]
      // opened from one of this grid's rows: previous / next go to the others, in the grid's order
      const seq = drill.sequence
      const step = seq ? { at: seq.at, count: seq.urls.length, go: (at: number) => { const to = stepTo(seq, at); if (to) setDrill(to) } } : undefined
      const embeddedDrill = { binds: drill.params, crumbs: crumbsBelow, onBack: () => setDrill(null), active: onThisTab, step }
      // an application's page opened in place (an `open_url` / row click to `/app/<app>/<page>`), the crumbs leading back
      if (drill.page) return <Suspense fallback={<Centered />}><AppPage app={drill.connector} page={drill.page} params={drill.params} embedded={embeddedDrill} /></Suspense>
      if (drill.screen && !scr) return <Banner $tone="error">{t('table.drillScreenMissing', { screen: drill.screen, app: drill.connector })}</Banner>
      return scr
        ? <TableView connector={scr.connector} query={scr.read_query} screenApp={drill.connector} screenId={drill.screen ?? undefined} embedded={embeddedDrill} />
        : <TableView connector={drill.connector} query={drill.query} embedded={embeddedDrill} />
    })()}
    {embedded && !embedded.inPage && !drill && (
      <DrillCrumbs crumbs={crumbs} here={friendlyName} onBack={embedded.onBack} step={embedded.step} active={embedded.active} />
    )}
    <div style={{ display: drill ? 'none' : 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
    <PageLayout
      embedded={embedded?.inPage}
      icon={<TableIcon size={18} />}
      // a screen is named by its label and says what it is for under it (its description, in the reader's language);
      // the query's technical name and kind are for a query opened bare (the connector explorer)
      title={screen ? friendlyName : (
        <>
          {friendlyName}
          <Tag $tone="blue">{meta.statement_type}</Tag>
          {meta.writable && <Tag $tone="orange">{t('table.writable')}</Tag>}
        </>
      )}
      description={screen ? (screenSub ? <span title={`${connector}.${query}`}>{screenSub}</span> : undefined) : <Mono>{connector}.{query}</Mono>}
    >
      {/* The Stack fills PageContent's height; the chrome above the grid (filter panel /
          control bar / result meta line) takes its natural height, the DataTable below has
          `flex: 1` and flexes into whatever's left. The TanStack table scrolls *inside*
          itself — the filter panel and toolbar stay fixed. */}
      <Stack gap={14} style={{ flex: 1, minHeight: 0 }}>
        {(periodNames.length > 0 || topLine.length > 0) && (
          <Row data-screen-period align="center" style={{ flexWrap: 'wrap', gap: 10 }}>
            {periodNames.length > 0 && (
            <DateRangeFilter
              preset={period.preset}
              range={period.range}
              onChange={(preset, range) => { setFilters((f) => withPeriod(f, periodNames, period.basis, preset, range)); setPeriodPicked((n) => n + 1) }}
              basis={periodNames.length > 1 ? {
                value: period.basis,
                options: periodCols.map((c) => ({ value: c.name, label: c.label ?? c.name })),
                // the same period, on the other date
                onChange: (v) => { setPeriodBasis(v); setFilters((f) => withPeriod(f, periodNames, v, period.preset, period.range)); setPeriodPicked((n) => n + 1) },
              } : undefined}
            />
            )}
            {topLine.map((name) => {
              const col = topCols.find((c) => c.name.toLowerCase() === name.toLowerCase())
              if (col && asSegments(col)) {
                return <TopSegments key={name} col={col} value={filters[col.name]} allLabel={t('table.reader.all')}
                  onChange={(next) => { setFilters((f) => ({ ...f, [col.name]: next })); setPeriodPicked((k) => k + 1) }} />
              }
              if (col) {
                return (
                  <FilterPanel key={name} bare cols={[col]} values={filters} autoLoad={autoLoad} onClearAll={() => {}}
                    onChange={(n, next) => { setFilters((f) => ({ ...f, [n]: next })); setPeriodPicked((k) => k + 1) }} />
                )
              }
              const def = meta?.params.find((p) => p.name.toLowerCase() === name.toLowerCase())
              if (!def) return null
              return (
                <TopParam key={name} name={def.name} def={def} hint={screen?.param_hints?.[name]} value={params[def.name] ?? ''}
                  names={meta!.params.map((p) => p.name)} values={params}
                  onChange={(v) => { setParams((p) => ({ ...p, [def.name]: v })); setPeriodPicked((k) => k + 1) }} />
              )
            })}
          </Row>
        )}
        {facetDef && groups.length > 0 && (
          <FacetBar
            groups={groups}
            picked={facetPicked}
            onPick={(values, on) => {
              const next = withPicked(facetPicked, values, on)
              setFilters((f) => { const { [facetDef.column]: _gone, ...rest } = f; return next.length ? { ...rest, [facetDef.column]: { op: next.length > 1 ? 'in' : 'equals', val: next.join(',') } } : rest })
              setPeriodPicked((n) => n + 1)
            }}
            onClear={() => { setFilters((f) => { const { [facetDef.column]: _gone, ...rest } = f; return rest }); setPeriodPicked((n) => n + 1) }}
          />
        )}
        {/* the reader view has its own chips and search: the filter bar is the Table view's */}
        {panelCols.length > 0 && (
          <FilterPanel
            cols={panelCols}
            values={filters}
            onChange={(name, next) => setFilters((f) => ({ ...f, [name]: next }))}
            onClearAll={() => setFilters((f) => Object.fromEntries(Object.entries(f).filter(([k]) => periodNames.includes(k))))}
            autoLoad={autoLoad}
          />
        )}

        {showBar && !single && (
          <Row align="flex-end">
            {paramNames.map((name) => {
              const def = meta.params.find((p) => p.name === name)
              return (
                <div key={name} style={{ minWidth: 160 }}>
                  <Field label={def?.label ?? name}>
                    {def && (def.lookup || def.choices?.length) ? (
                      // a list of values (a dictionary lookup, or a few fixed choices): picked, not typed
                      <ParamInput def={def} value={params[name] ?? ''} names={meta.params.map((p) => p.name)} values={params}
                        onChange={(v) => setParams((p) => ({ ...p, [name]: v }))} />
                    ) : (
                      <Input
                        type="text"
                        placeholder={def?.default != null ? t('table.defaultPrefix', { v: def.default })
                          : meta.endpoint ? (def?.example ? t('table.examplePrefix', { v: def.example }) : '') : t('table.nullIfBlank')}
                        title={def?.help ?? undefined}
                        value={params[name] ?? ''}
                        onChange={(e) => setParams((p) => ({ ...p, [name]: e.target.value }))}
                      />
                    )}
                  </Field>
                </div>
              )
            })}
            {!result && maxRowsField}
            {(!hasSelectResult || gridless) && runBtn}
          </Row>
        )}

        {runErr && <Banner $tone="error">{runErr}</Banner>}
        {stopped != null && !busy && <Banner $tone="info" data-run-stopped>{t('table.stopped', { count: stopped })}</Banner>}

        {single && screen ? (
          <ScreenDialog key={single.rows[0] ? JSON.stringify(single.rows[0]) + recordRound : recordRound} inline open mode="edit" screen={screen}
            columns={single.columns} row={single.rows[0]} connector={connector} keyColumns={screen.key_columns ?? undefined}
            heading={friendlyName}
            // Cancel puts the form back as it was read
            onClose={() => setRecordRound((n) => n + 1)} onSaved={() => void run()} />
        ) : effectiveResult && effectiveResult.statement_type === 'SELECT' && (
          // The inner Stack is the one that wraps ResultMeta + ResultTable. It must also
          // `flex: 1; minHeight: 0` so the chain reaches all the way down to DataTable —
          // without this the inner Stack grows to its content's natural height (table rows ×
          // row height), the outer Stack overflows PageContent, and the page scrolls instead
          // of the table.
          <BesideList side={sideDef && sideGroups.length > 0
            ? <SideList groups={sideGroups} total={sideTotal} picked={sidePicked} onPick={pickSide} /> : null}>
          <Stack gap={10} style={{ flex: 1, minHeight: 0, minWidth: 0 }}>
            {(!quiet || everySeconds > 0 || (effectiveResult.truncated && !pagedBy(effectiveResult))) && (
            <Row align="center" style={{ justifyContent: 'space-between' }}>
              <Meta style={{ flex: 1 }}>
                {t(effectiveResult.row_count === 1 ? 'table.rows_one' : 'table.rows_other', { count: effectiveResult.row_count })} ·{' '}
                {effectiveResult.duration_ms.toFixed(1)} {t('common.ms')}
                {/* the application's view could not be read (``view_from``): said quietly, its reason on hover */}
                {screen?.app_view_problem && <span title={screen.app_view_problem} data-app-view-problem> · {t('table.appViewProblem')}</span>}
                {everySeconds > 0 && (
                  <span style={{ display: 'inline-flex', marginLeft: 12, verticalAlign: 'middle' }} data-live>
                    <Checkbox checked={live} onChange={setLive} label={t('table.live', { n: everySeconds })} />
                  </span>
                )}
                {effectiveResult.truncated && !pagedBy(effectiveResult) && (
                  <span style={{ color: colors.red.main }}> · {heldMore(effectiveResult)
                    ? t('table.shownOf', { n: effectiveResult.rows.length.toLocaleString(i18n.language), total: (effectiveResult.available ?? 0).toLocaleString(i18n.language) })
                    : t('table.truncatedTo', { n: effectiveResult.rows.length })}</span>
                )}
              </Meta>
              {!quiet && viewSwitch}
            </Row>
            )}
            {/* what the endpoint says about its list (its message_field): a scheduler that is off, whose inbox it is */}
            {effectiveResult.note && <Banner $tone="info" data-result-note>{effectiveResult.note}</Banner>}
            {effectiveResult.columns.length === 0 ? (
              // nothing came back, not even a column (an endpoint with nothing to list): said as "no rows"
              <Meta>{effectiveResult.rows.length === 0 ? t('table.noResults') : t('table.noColumns')}</Meta>
            ) : view === 'chart' ? (
              // Suspense + lazy: the Recharts chunk only fetches when the operator first
              // toggles to Chart mode. The fallback shows the existing centred spinner.
              <Suspense fallback={<Centered />}>
                <ChartView result={effectiveResult} connector={connector} query={query} screen={screen} />
              </Suspense>
            ) : view === 'tree' && screen?.treeview ? (
              // Tree-mode falls back to Table when the screen has no treeview config
              // (defensive — the toggle button is gated above, but a stale ``view='tree'``
              // could persist across a screen swap). Same Suspense + lazy pattern as Chart.
              <Suspense fallback={<Centered />}>
                <TreeView result={effectiveResult} screen={screen} />
              </Suspense>
            ) : view === 'summary' && screen?.summary ? (
              // Summary mode — server-aggregated parent rows + lazy detail. Fetches its own
              // aggregate (respecting the current filters), independent of effectiveResult.
              <Suspense fallback={<Centered />}>
                <SummaryView
                  connector={connector} query={query} screen={screen}
                  params={summaryParams} screenApp={screenApp} screenId={screenId}
                  detailColumns={effectiveResult.columns}
                />
              </Suspense>
            ) : (
              <ResultTable
                key={effectiveResult.columns.map((c) => c.name).join('|')}
                result={effectiveResult}
                connector={connector}
                query={query}
                /* Phase 3 — CRUD companions + key_columns live on Screen now; fall back to
                 * the (deprecated) meta.* fields when no screen exists (back-compat). */
                // … none of them when the user's rights in the application take it away (``rights_denied``)
                updateQuery={denied.has('edit') ? null : screen?.update_query ?? meta.update_query ?? null}
                insertQuery={denied.has('add') ? null : screen?.insert_query ?? meta.insert_query ?? null}
                deleteQuery={denied.has('delete') ? null : screen?.delete_query ?? meta.delete_query ?? null}
                keyColumns={screen?.key_columns ?? meta.key_columns}
                onSaved={run}
                onCurrentRow={setCurrentRow}
                onDrill={setDrill}
                onSort={onGridSort}
                viewExtra={viewExtra}
                onViewExtra={onViewExtra}
                serverPaging={pagedBy(effectiveResult) ? { page: effectiveResult.page ?? 1, pageSize: effectiveResult.page_size ?? effectiveResult.rows.length, total: effectiveResult.available ?? 0, onPage: askPage } : undefined}
                runControl={runBtn}
                maxRowsControl={quiet ? <>{viewSwitch}{maxRowsField}</> : maxRowsField}
                activeFilters={activeFilters}
                saveContext={meta.endpoint ? summaryParams : undefined}
                rowsView={view === 'rows'}
                editorView={view === 'editor'}
                readerView={view === 'reader'}
                screen={screen}
              />
            )}
          </Stack>
          </BesideList>
        )}

        {result && result.statement_type !== 'SELECT' && (
          <Banner $tone="ok">
            {t('table.ok', { stmt: result.statement_type })} —{' '}
            {t(result.rowcount === 1 ? 'table.affected_one' : 'table.affected_other', { count: result.rowcount })} ·{' '}
            {result.duration_ms.toFixed(1)} {t('common.ms')}
          </Banner>
        )}
      </Stack>
    </PageLayout>
    </div>
    </>
  )
}
