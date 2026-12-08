// Builds the column definitions for a SELECT result and hands them to the shared
// DataTable (sort / filter / search / group / hide-reorder / resize / export / paginate),
// plus owns the **batch edit mode** when the query has writable companions:
//   Edit → the whole grid becomes editable; "+ Add row" appends a blank row; a per-row ×
//   marks an existing row for deletion (or removes a new one); Save commits *all* changes —
//   each edited existing row via `update_query` (`_put`), each new row via `insert_query`
//   (`_post`), each deleted row via `delete_query` (`_delete`) — then refetches; Cancel discards.
//
// Per-column display rules (BOOLEAN / ENUM / LOOKUP — the v2 form of v1's dd_rules) are
// applied per cell via services/cells.ruleCell; a LOOKUP column is split into "<label> (ID)"
// (the raw code, editable) + "<label>" (the resolved label, derived & read-only); lookup
// queries are fetched once via services/lookups.useLookupBatch. Each column also declares its
// filter kind so DataTable's per-column filter row shows the right control.
import { eligible, rowKey, selectionContext } from '../../services/selection'
import { selectColumn } from '../../common/selectColumn'
import { enumTones, lookupTones, toneOf } from '../../services/tones'
import { shownText } from '../../services/explorer'
import { useCallback, useMemo, useState, useEffect } from 'react'
import { useBranding } from '../../branding/BrandingContext'
import { drillOfUrl, type DrillTarget } from '../../services/drill'
import { useTranslation } from 'react-i18next'
import { useLocation, useNavigate } from 'react-router-dom'
import type { ColumnDef, VisibilityState } from '../../types/table'
import styled from '@emotion/styled'
import { Check, X, Plus, Copy, ClipboardPaste, Upload, Edit3, Zap, FileSpreadsheet, Trash2, Lock } from 'lucide-react'
import type { Column, QueryResult } from '../../types/connectors'
import type { Action, ScreenDetail } from '../../types/screens'
import { api, apiDownload, ApiError } from '../../api/client'
import { Banner, ErrorDetails, Tag } from '../../common'
import type { Tone } from '../../common/Tag'
import { DataTable } from '../../common/DataTable'
import type { FilterMeta } from '../../common/DataTableFilter'
import type { SharedGridView } from '../../services/gridViews'
import { withAppView } from '../../services/appView'
import { ValueDiffPanel } from './ValueDiffPanel'
import { enumMap, formatLink, ruleCell, tagValues } from '../../services/cells'
import { FormatValue } from './FormatValue'
import { lookupKey, useLookupTables, lookupCellColumns, lookupOptions, type LookupData, type LookupSpec } from '../../services/lookups'
import { useTabs } from '../../tabs/TabsContext'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import { colors, fontSize, fonts, radius } from '../../theme'
import { CellSpan } from './styled'
import { ScreenDialog, type DialogMode } from './ScreenDialog'
import { ImportDialog } from './ImportDialog'
import { resolveBindList, forcedDefault, activeRulesWhen, evalConditions, offeredOn, routeIsFor } from './dialogHelpers'
import { iconFor } from '../../components/SidebarMenu'
import { runChain } from './actionRunner'

import { cellAlign, colHeader, columnVisibleNow, editCtrlOf, filterKindOf, filterPropsFor, type Align, type DataRow, type FilterOpt } from './resultColumns'
import { splitCodes } from '../../services/multiCodes'
import { RowsView } from './RowsView'
import { ReaderView } from './ReaderView'
import { EditorView } from './EditorView'
import { usePanel } from './usePanel'
import { EditCell, type LookupOpt } from './EditCell'
import { useRowMenu } from './useRowMenu'
import { useBatchEdit } from './useBatchEdit'
import { useImport } from './useImport'
import { specForRule } from './importRules'
import { useActionPrompt } from './useActionPrompt'
import { bindsToQuery } from '../../services/bindQuery'

// (``withUpper`` / ``originalKeys`` — the UPPERCASE-key duplication + the pre-edit
// ``<NAME>_ORIGINAL`` WHERE binds — now live in ``saveScreenRow`` / ``dialogHelpers``, the single
// write/delete path shared with the dialog.)

// Slice 6 — row context menu action runner: resolve a list of ParamBinds against a row's live
// values. `value` binds are literal; `source` binds read another column on the same row
// (``resolveRowBinds`` lived here in the slice-6 row-menu runner — replaced by the shared
// :func:`runChain` from ``actionRunner.ts`` in Slice B. The chain runner's ``resolveBinds`` /
// ``resolveSource`` handle the same case-insensitive form-field fallback *and* the new
// dotted-path chain-context refs (`<step_id>.first_row.<col>` / `INPUT.<X>` / `loop.<field>`).)

// ── edit-mode controls ──────────────────────────────────────────────────────
const CheckBox = styled.span<{ $on: boolean }>`
  width: 14px; height: 14px; flex-shrink: 0; border-radius: 3px;
  border: 1.5px solid ${({ $on }) => ($on ? colors.blue.main : colors.border)};
  background: ${({ $on }) => ($on ? colors.blue.main : 'transparent')};
  display: inline-flex; align-items: center; justify-content: center; cursor: pointer; color: #fff;
  transition: background 0.12s, border-color 0.12s;
`
const StatusCell = styled.div`display: inline-flex; align-items: center; gap: 5px; font-size: ${fontSize.micro};`
const StatusMark = styled.span<{ $tone: 'new' | 'dirty' | 'deleted' }>`
  font-weight: 700;
  color: ${({ $tone }) => ($tone === 'new' ? colors.green.main : $tone === 'deleted' ? colors.red.main : colors.orange.main)};
`
const RowXBtn = styled.button`
  display: inline-flex; align-items: center; justify-content: center; width: 20px; height: 20px;
  border: 1px solid ${colors.border}; border-radius: ${radius.sm}; background: transparent;
  color: ${colors.text.muted}; cursor: pointer; padding: 0;
  &:hover { color: ${colors.red.main}; border-color: ${colors.red.border}; }
`
const TbBtn = styled.button<{ $tone?: 'primary' }>`
  display: inline-flex; align-items: center; gap: 5px; height: 28px; padding: 0 10px; border-radius: ${radius.md};
  border: 1px solid ${({ $tone }) => ($tone === 'primary' ? colors.blue.border : colors.border)};
  background: ${({ $tone }) => ($tone === 'primary' ? colors.blue.bg : colors.bg.input)};
  color: ${({ $tone }) => ($tone === 'primary' ? colors.blue.main : colors.text.secondary)};
  font-size: ${fontSize.sm}; font-family: ${fonts.sans}; cursor: pointer; white-space: nowrap;
  transition: background 0.15s, color 0.15s, border-color 0.15s;
  &:hover:not(:disabled) { background: var(--hover-subtle); color: ${colors.text.primary}; }
  &:disabled { opacity: 0.4; cursor: default; }
`


/** A dropdown option: ``value`` (the code written back), ``label`` (the description), ``mono`` (the
 *  code shown beside the label) and optional ``cells`` (a LOOKUP's display_fields, one per column). */


// A column with a `visible_when` hint (v1's cdn_*) drops out of the grid when a server-filter is
// set to a value outside its allowed set. `visible_when` is a list of `{field, value}` conditions,
// ALL of which must hold; a condition holds when its `field` filter is unset OR its value is the
// (one allowed) `value` / one of the `value` list — i.e. it only ever *hides* on an explicit
// mismatch, never on "no filter". (Accepts a bare `{field, value}` too — treated as a one-item list.)

// A link-style cell (``ColumnHint.drill``): the value, blue, underlined under the pointer.
const DrillLink = styled.button`
  border: none; background: none; padding: 0; margin: 0; font: inherit; color: ${colors.blue.main}; cursor: pointer; text-align: inherit;
  &:hover { text-decoration: underline; }
`

// how many rows are ticked, and the link that unticks them
const TickedNote = styled.span`
  display: inline-flex; align-items: center; gap: 8px; font-size: ${fontSize.sm}; color: ${colors.text.secondary}; white-space: nowrap;
  & button { border: none; background: none; padding: 0; cursor: pointer; color: ${colors.text.muted}; font: inherit; text-decoration: underline; }
  & button:hover { color: ${colors.text.primary}; }
`

/** A notify step's tone as the message strip's: a warning reads as a warning, not as a success. */
const bannerTone = (tone?: 'info' | 'ok' | 'warn' | 'error'): 'ok' | 'error' | 'warning' | 'info' => (tone === 'warn' ? 'warning' : tone ?? 'ok')

export function ResultTable({
  result, connector, query, updateQuery, insertQuery, deleteQuery, keyColumns, onSaved, runControl, maxRowsControl, activeFilters, screen, addSeed, saveContext, nestedDialog, renderDetail, embedded, getSubRows, onRowExpand, subRowCount, tableId: tableIdOverride, onCurrentRow, onDrill, onSort, serverPaging, viewExtra, onViewExtra, rowsView, readerView, editorView,
}: {
  result: QueryResult
  connector: string
  query: string
  updateQuery?: string | null
  insertQuery?: string | null
  deleteQuery?: string | null
  keyColumns?: string[]  // result columns that identify a row (v1's col_key) — used by the Excel import to match
  onSaved?: () => void
  /** An inline `navigate` action (`inline = true`): the parent opens the target as a panel in this tab. */
  onDrill?: (target: DrillTarget) => void
  /** The grid's sort, said to the screen (a server that sorts is asked again in that order). */
  onSort?: (sorting: { id: string; desc: boolean }[]) => void
  /** The rows are one page of what the server holds: the pager shows the server's pages and asks for another. */
  serverPaging?: { page: number; pageSize: number; total: number; onPage: (page: number) => void }
  /** The screen's choices kept with a saved view, and handed back when one is applied. */
  viewExtra?: () => Record<string, unknown> | undefined
  onViewExtra?: (extra: Record<string, unknown>) => void
  runControl?: React.ReactNode    // the Run button — sits just right of the grid's search box
  maxRowsControl?: React.ReactNode  // the Max-rows input — sits at the far right, before the Filters button
  activeFilters?: Record<string, string>  // current server-filter values — drives `visible_when` columns
  /** Screen detail (with dialog body) for this (connector, query) — when present, the toolbar
   *  shows Add Row / Edit Row buttons that open the ScreenDialog form instead of the inline
   *  grid editor. When null/missing the existing inline batch-edit flow is the only path. */
  screen?: ScreenDetail | null
  /** Default values to pre-fill the Add dialog with — used by a nested table to seed the parent's
   *  FK (e.g. {APPS_ID: 7}) so a new child row opens already tied to its parent. */
  addSeed?: Record<string, unknown>
  /** Values every save of this screen carries under the row's own: the parameters an API screen was read with. */
  saveContext?: Record<string, unknown>
  /** Draw the rows as the screen's rows view (`Screen.rows`) instead of the grid. */
  rowsView?: boolean
  /** the rows drawn as the screen's reader (`Screen.reader`): cards beside the picked record, its actions as buttons */
  readerView?: boolean
  /** the rows drawn as the screen's editor (`Screen.editor`): cards beside the picked record's form */
  editorView?: boolean
  /** Render this grid's Add/Edit ScreenDialog as a NESTED sub-dialog (smaller, raised z-index) —
   *  set when ResultTable is embedded inside a parent dialog's nested-table tab. */
  nestedDialog?: boolean
  /** Master/detail: forwarded to DataTable — each row gets a chevron and expands to
   *  `renderDetail(row)` beneath. Used by the summary view to lazily load a group's rows. */
  renderDetail?: (row: DataRow) => React.ReactNode
  /** Embedded (e.g. a summary's expanded detail panel): hide the toolbar chrome and don't
   *  persist view state / offer shared views (it would collide with the host screen's). */
  embedded?: boolean
  /** Lazy sub-rows (summary parents → children as same-column rows) — forwarded to DataTable. */
  getSubRows?: (row: DataRow) => DataRow[] | undefined
  onRowExpand?: (row: DataRow) => void
  subRowCount?: (row: DataRow) => number | undefined
  /** Override the persistence key (else `screen:<app>:<id>` / `sql:<connector>:<query>`). The
   *  summary grid passes a `:summary` suffix so its view state can't collide with the flat table's. */
  tableId?: string
  /** The row the user last clicked or opened the row menu on — the TableView publishes it as the
   *  AI assistant's "current row" (services/aiContext). */
  onCurrentRow?: (row: DataRow) => void
}) {
  const { t } = useTranslation()
  const showPanel = usePanel()   // a notify step marked `panel`: its text read in a dialog
  // Used by the NavigateAction runtime — opens the target TableView via react-router's SPA nav,
  // which keeps the workspace's tab manager in charge (no full page reload).
  const navigate = useNavigate()
  // Drill-source bookkeeping — when the operator follows a row_click_route, we pass the
  // active tab's id + the source path through location.state so the destination's
  // BackButton can close the drill tab + return in one click ("same tab" feel, see UI 3).
  const location = useLocation()
  const { activeId } = useTabs()
  const { sharedActions } = useWorkspace()
  const canEdit = !!(updateQuery || insertQuery)
  // ``read_only`` makes the WHOLE screen view-only — the hard switch that turns off every mutating
  // affordance below (add / duplicate / paste / import / inline edit / delete-selected). Stronger
  // than ``disable_add`` (which only blocks inserts). The row dialog enforces the same flag itself.
  const readOnly = !!screen?.read_only
  // Whether NEW records may be created here: an insert query exists AND the screen doesn't opt out
  // via ``disable_add`` (or ``read_only``). Gates every creation affordance (Add button, add-row /
  // duplicate / paste / import) so an edit-only screen can keep its insert_query for the save path
  // yet hide all the "make a new record" entry points. Edit / delete of existing rows is unaffected.
  const canInsert = !!insertQuery && !screen?.disable_add && !readOnly
  // ``Screen.editable`` (default true) gates INLINE GRID editing — the bulk-edit mode (which also
  // hosts add-row / delete-selected). False — or ``read_only`` — makes the grid view-only (a dialog,
  // if any, still opens row-by-row but is itself read-only). ``Screen.uploadable`` (default false)
  // gates the Excel/CSV Import button. Undefined screen (ad-hoc SQL run) keeps the old behaviour:
  // editable, not uploadable. Honoured here so a screen migrated as view-only / no-import actually is.
  const canBulkEdit = canEdit && screen?.editable !== false && !readOnly
  // ``editable_when`` — a row that fails the screen's rule is read-only: its cells stay plain in
  // edit mode and it cannot be deleted (the server refuses such a write anyway).
  const editableWhen = screen?.editable_when
  const rowLocked = useCallback(
    (row: DataRow) => !!editableWhen?.length && !evalConditions(editableWhen, valuesOf(row)),
    // valuesOf (useBatchEdit, further down) is stable — and listing it here would read it before its declaration
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [editableWhen],
  )
  const canImport = canInsert && !!screen?.uploadable
  // A row opens the dialog on a writable screen — or on a ``read_only`` one, to browse the record and
  // its detail tabs (the dialog is then view-only: no Save / Delete, every field disabled).
  const hasDialog = !!(screen?.dialog && (screen.update_query || screen.insert_query || screen.read_only))
  // Dialog state — opens on Add / Edit-row when the screen has a `dialog`. `dlgRow` is the
  // initial values; `mode='edit'` also drives the `:<COL>_ORIGINAL` binds inside ScreenDialog.
  const [dlgOpen, setDlgOpen] = useState(false)
  const [dlgMode, setDlgMode] = useState<DialogMode>('edit')
  const [dlgRow, setDlgRow] = useState<Record<string, unknown>>({})
  const openDialogForRow = useCallback((row: Record<string, unknown>) => {
    setDlgRow(row); setDlgMode('edit'); setDlgOpen(true)
  }, [])
  const openDialogForAdd = useCallback(() => {
    // Seed the Add dialog with any defaults (a nested table passes the parent FK so the new child
    // row opens already linked to its parent); empty for a normal screen.
    setDlgRow({ ...(addSeed ?? {}) }); setDlgMode('add'); setDlgOpen(true)
  }, [addSeed])

  // Row-click → sibling-screen dialog (v1's "Display Properties" pattern, promoted at migration
  // time on screens without their own dialog). When ``screen.row_click_screen`` is set and the
  // user clicks a row, we:
  //   1. fetch the target screen's detail (so we know its dialog / read_query / CRUD names)
  //   2. fetch the target row by binding the clicked row's columns into the target read_query
  //   3. open the target's ScreenDialog (in edit mode if a row came back, add mode otherwise)
  // The target screen's own connector is used for the queries (falls back to the parent's, then
  // app name). The proxy state lives here, independent of the main ``dlgOpen`` flow above.
  const [proxyScreen, setProxyScreen] = useState<ScreenDetail | null>(null)
  const [proxyColumns, setProxyColumns] = useState<Column[]>([])
  const [proxyRow, setProxyRow] = useState<Record<string, unknown>>({})
  const [proxyMode, setProxyMode] = useState<DialogMode>('edit')
  const [proxyOpen, setProxyOpen] = useState(false)
  const [proxyLoading, setProxyLoading] = useState(false)
  const [proxyError, setProxyError] = useState<string | null>(null)

  const hasRowClickProxy = !hasDialog && !!screen?.row_click_screen
  // Row-click → SPA route. The escape hatch for screens that drill into a hand-written React
  // page rather than another Screen dialog — needed when the destination renders things SQL
  // can't (live log streaming, custom charts). The route template uses ``{column_name}``
  // placeholders that resolve against the clicked row; values are URL-encoded. Wins over
  // hasDialog / hasRowClickProxy when set — opting into a route is the more specific intent.
  //
  // Opens as a **workspace tab** (the in-app tab strip), not a browser tab — same UX as
  // clicking a query in the connector tree. The source list stays open as its own tab; the
  // destination joins the strip and stays active until closed. ``/nomaflow/runs/<id>`` maps
  // to the ``nomaflow_run`` tab kind (TabsContext.tabPath ↔ App's TabRoute marker); routes
  // outside that allow-list fall back to plain SPA navigation.
  const rowClickRoute = screen?.row_click_route ?? null
  const urlOfRow = useCallback((row: Record<string, unknown>): string => {
    if (!rowClickRoute) return ''
    // Replace every ``{name}`` with the row's column value (URL-encoded so columns containing
    // ``/`` / ``?`` / ``#`` don't break the route). An unknown column produces an empty segment
    // — the screen's validator caught that at config-load time, this is the runtime safety net.
    //
    // Case-insensitive fallback (matches ``cur`` for cell rendering): the screen's column
    // hints often declare names in operator-friendly UPPERCASE (``CLA_RUN_ID``) while the actual
    // row keys returned by the query are lowercase (Postgres folds unquoted identifiers). A
    // strict exact-key lookup would substitute empty strings here — the placeholder validator
    // accepted the route because the hint matched, but the runtime would render
    // ``/nomaflow/runs/`` with an empty id. Match the hint case first, then fall back through
    // the row's own keys looking for a case-insensitive hit.
    const url = rowClickRoute.replace(/\{([^{}]+)\}/g, (_, name: string) => {
      let v = row[name]
      if (v === undefined) {
        const lk = name.toLowerCase()
        for (const k of Object.keys(row)) {
          if (k.toLowerCase() === lk) { v = row[k]; break }
        }
      }
      return v == null ? '' : encodeURIComponent(String(v))
    })
    return url
  }, [rowClickRoute])
  const openRouteForRow = useCallback((row: Record<string, unknown>, ordered?: Record<string, unknown>[]) => {
    if (!rowClickRoute) return
    const url = urlOfRow(row)
    // Plain SPA navigation — the destination URL's TabRoute marker (App.tsx) auto-creates
    // the workspace tab if needed (no need to pre-create here). We thread the source
    // pathname + active tab id through location.state so the destination's BackButton can
    // (a) navigate back and (b) close the drill tab in one click — that's the "same tab"
    // feel the operator wants without re-architecting URL↔tab coupling.
    // a page or a screen of this application opens over the grid, the crumbs leading back
    const inPlace = onDrill ? drillOfUrl(url) : null
    if (inPlace && onDrill) {
      // the rows it is one of, in the grid's order (those the page is for): the page steps through them
      const others = (ordered ?? []).filter((r) => routeIsFor(rowClickRoute, screen?.row_click_route_when, r))
      const at = others.indexOf(row)
      onDrill(at >= 0 && others.length > 1 ? { ...inPlace, sequence: { urls: others.map(urlOfRow), at } } : inPlace)
      return
    }
    navigate(url, { state: { from: location.pathname, fromTabId: activeId } })
  }, [rowClickRoute, urlOfRow, navigate, location.pathname, activeId, onDrill, screen?.row_click_route_when])
  // an address of this application opened in the same tab: a page or a screen over the grid (crumbs lead back),
  // another path by the router; a new tab, or an outside address, by the browser
  const openUrlHere = useCallback((url: string, newTab: boolean) => {
    const inPlace = !newTab && onDrill ? drillOfUrl(url) : null
    if (inPlace && onDrill) onDrill(inPlace)
    else if (url.startsWith('/') && !newTab) navigate(url)
    else window.open(url, newTab ? '_blank' : '_self', 'noopener')
  }, [onDrill, navigate])
  // Another screen's record form opened over this one, on the record *bound* finds: a row click's proxy
  // (``row_click_screen``) and a navigate step that asks for the form (``record``).
  const openRecord = useCallback(async (app: string, target: string, fallbackConn: string, bound: Record<string, string>) => {
    setProxyOpen(true); setProxyLoading(true); setProxyError(null)
    try {
      const detail = await api.get<ScreenDetail>(
        `/api/screens/${encodeURIComponent(app)}/${encodeURIComponent(target)}`,
      )
      const targetConn = detail.connector || fallbackConn
      // A key handed to another screen: matched exactly (a text filter column defaults to
      // "contains" on the server, and the form takes the first row — the record of another key
      // that contains this one), and read with the settings of the screen that is opened.
      const qs = bindsToQuery(bound, { app, screen: target })
      const url = `/api/sql/${encodeURIComponent(targetConn)}/${encodeURIComponent(detail.read_query)}${qs}`
      const res = await api.get<QueryResult>(url)
      setProxyScreen(detail)
      setProxyColumns(res.columns)
      // 1 row → edit; 0 rows → add (seed the FK columns from the binds so insert ties to parent)
      if (res.rows.length > 0) {
        setProxyRow(res.rows[0] as Record<string, unknown>)
        setProxyMode('edit')
      } else {
        setProxyRow({ ...bound })
        setProxyMode('add')
      }
    } catch (e) {
      setProxyError(e instanceof ApiError ? e.message : String(e))
    } finally {
      setProxyLoading(false)
    }
  }, [])
  const openProxyForRow = useCallback(async (row: Record<string, unknown>) => {
    if (!screen?.row_click_screen) return
    // Effective connector + app of the target screen. ``row_click_connector`` is only set when it differs
    // from the parent — same convention the migrator uses. The binds are resolved against the clicked row:
    // the dialog needs both the row (matching its own columns) AND the binds to set up :ORIGINAL keys on save.
    await openRecord(screen.app, screen.row_click_screen, screen.row_click_connector || screen.connector || connector,
      resolveBindList(screen.row_click_binds, row) as Record<string, string>)
  }, [screen, connector, openRecord])
  // what a row click opens, in this order: the route — for the rows it is for (``row_click_route_when``) —; the
  // screen's own dialog (also for a row the route is not for); a sibling screen's dialog (``row_click_screen``)
  const routeWhen = screen?.row_click_route_when
  const openRow = (row: DataRow, ordered?: DataRow[]) => {
    if (routeIsFor(rowClickRoute, routeWhen, valuesOf(row))) openRouteForRow(row, ordered)
    else if (hasDialog) openDialogForRow(row)
    else if (hasRowClickProxy) void openProxyForRow(row)
  }
  const opensRow = !!rowClickRoute || hasDialog || hasRowClickProxy
  const openRecordOf = useCallback((app: string, target: string, params: Record<string, string>) => { void openRecord(app, target, app, params) }, [openRecord])
  // The app's default for a drill whose action does not say (`[app] drill_inline`).
  const drillInlineDefault = useBranding().ui.drill_inline === true
  // The action prompt (``prompt_fields``): ``requestPrompt`` for the action runner, the dialog it opens.
  const { requestPrompt, confirmStep, promptDialog } = useActionPrompt()

  // Screen-level actions — v1's NOMAJDE toolbar buttons ("Create Role" / "Reset Password" / etc.)
  // attach here. Fire with **no row context** (the user uses row_menu for row-bound actions);
  // ParamBinds resolve to literal `value`s only — a `source` bind against an unset form falls
  // through to "no value". For more complex flows the operator wires a `confirm` or a future
  // input-dialog action; the runner uses the same Action shape as on_save / row_menu.
  const screenActions: Action[] = useMemo(() => (screen?.actions ?? []) as Action[], [screen])
  // Actions on several rows (``selection_actions``): a box to tick per row, a button per action on the ticked rows it
  // applies to. A row is ticked under its key columns' values, so a tick survives a sort or a filter of the grid;
  // rows read again start unticked.
  const selectionActions: Action[] = useMemo(() => (screen?.selection_actions ?? []) as Action[], [screen])
  const tickKeys = useMemo(() => keyColumns ?? [], [keyColumns])
  const canTick = selectionActions.length > 0 && tickKeys.length > 0
  const [ticked, setTicked] = useState<Set<string>>(() => new Set())
  useEffect(() => { setTicked(new Set()) }, [result.rows])
  const tickedRows = useMemo(() => (ticked.size ? result.rows.filter((r) => ticked.has(rowKey(r, tickKeys))) : []), [ticked, result.rows, tickKeys])
  const [actionBusy, setActionBusy] = useState<string | null>(null)
  const [actionStatus, setActionStatus] = useState<{ message: string; tone: 'ok' | 'error' | 'warning' | 'info' } | null>(null)

  // Workbook export — fire ``POST /api/screens/{app}/{id}/export``, read the streamed bytes,
  // hand the browser an anchor with a blob URL so it downloads with the response's
  // Content-Disposition filename. Surfaced on the toolbar only when ``screen.export`` is set.
  const [exportBusy, setExportBusy] = useState(false)
  const runWorkbookExport = useCallback(async () => {
    if (!screen) return
    setExportBusy(true); setActionStatus(null)
    try {
      // The backend names the file (``screen.xlsx`` / ``screen.zip`` / a per-group
      // ``screen_<value>.xlsx``) in its Content-Disposition; this is the fallback.
      await apiDownload(`/api/screens/${encodeURIComponent(screen.app)}/${encodeURIComponent(screen.id)}/export`, `${screen.id}.xlsx`, { json: {} })
    } catch (e) {
      setActionStatus({ message: (e as Error).message, tone: 'error' })
    } finally {
      setExportBusy(false)
    }
  }, [screen])
  const runScreenAction = useCallback(async (a: Action, context?: Record<string, unknown>) => {
    setActionBusy(a.id); setActionStatus(null)
    // Toolbar actions have no row: what they bind from is the screen's run — its parameters and filters as last
    // sent (``saveContext``: a list picked at the top, a company…), so a button acts on what the screen shows.
    // Prompt-collected values land under ``INPUT.<name>`` in the chain context (the runner orchestrates the prompt-
    // before-fire). Same ``runChain`` recursion the row-menu uses → ChainAction / IfAction / LoopAction workflows
    // fire correctly from a toolbar button too (NOMAJDE's "Create Role" etc.).
    const result = await runChain([a], {}, (saveContext ?? {}) as Record<string, unknown>, {
      showPanel,
      context,
      // an address of this application opens inside it (a page, another screen) unless a new tab is asked for
      openUrl: openUrlHere,
      defaultConnector: connector,
      requestPrompt,
      confirm: confirmStep,
      sharedActions: sharedActions ?? undefined,
      navigate: (to, conn, params, screen, inline, record) => {
        if (record && screen) { openRecordOf(conn, screen, params); return }
        if ((inline ?? drillInlineDefault) && onDrill) { onDrill({ connector: conn, query: to, screen: screen ?? null, params }); return }
        const qs = new URLSearchParams()
        for (const [k, v] of Object.entries(params)) {
          if (v != null && v !== '') qs.set(k, String(v))
        }
        const base = screen
          ? `/screen/${encodeURIComponent(conn)}/${encodeURIComponent(screen)}`
          : `/sql/${encodeURIComponent(conn)}/${encodeURIComponent(to)}`
        navigate(base + (qs.toString() ? `?${qs.toString()}` : ''))
      },
    })
    setActionBusy(null)
    if (!result.ok) {
      setActionStatus({ message: result.error || (a.label || a.id), tone: 'error' })
      return
    }
    if (result.cancelled) return   // soft cancel — no banner
    // an action that only opens a page or a screen did nothing to report: no "· Done" when the user comes back
    if (!result.warnings.length && (a.type === 'open_url' || a.type === 'navigate')) return
    // Intentional notify messages → status banner. Otherwise a clean "<label> · done" — a
    // successful run reports success, NOT a per-step dump (0-row notices are console diagnostics).
    const msg = result.warnings.length > 0 ? result.warnings.join(' · ') : `${a.label || a.id} · ${t('common.done')}`
    setActionStatus({ message: msg, tone: bannerTone(result.tone) })
    if (context) setTicked(new Set())      // the rows acted on are read again: their ticks go
    onSaved?.()
  }, [connector, onSaved, navigate, requestPrompt, confirmStep, sharedActions, onDrill, drillInlineDefault, openRecordOf, saveContext, openUrlHere, showPanel, t])

  // the columns to actually show: drop any whose `visible_when` filter doesn't match right now
  // (TableView passes a memoized `activeFilters`, so this stays referentially stable across
  // re-renders). Also drop password-typed columns globally — a stored hash / ENC: blob should
  // never appear as a cleartext cell in any grid (the audit table on settings_applications
  // exposed this — v1 marked it visible because the audit log records the ENC value, but in
  // v2 we render it as "•••" everywhere it'd otherwise show). The ScreenDialog still lets the
  // user *set* a new password via its masked input — table is read-only context only.
  const shownColumns = useMemo(
    () => result.columns.filter(
      (c) => columnVisibleNow(c, activeFilters ?? {}) && (c.format ?? '').toLowerCase() !== 'password',
    ),
    [result.columns, activeFilters],
  )

  // The batch edit (Bulk edit): pending edits / new / deleted / selected rows, the clipboard and
  // the Save that writes them (+ the row hooks).
  const {
    editMode, setEditMode, dirtyRows, setDirtyRows, newRows, deleted, selected, setSelected, clipboard, saving, saveErrors, setSaveErrors, editsRef, resetEdit, dirtyCount, valuesOf, newRowsRef, editChange, prependNewRows, addRow, duplicateRow, toggleDelete, toggleSelected, deleteSelected, copySelected, pasteRows, save,
  } = useBatchEdit({
    result, screen, connector, updateQuery, insertQuery, deleteQuery, addSeed, saveContext, requestPrompt, confirmStep, sharedActions, onSaved,
  })
  const showRowMessage = useCallback((message: string, tone?: 'info' | 'ok' | 'warn' | 'error') => setActionStatus({ message, tone: bannerTone(tone) }), [])
  // The row context menu (right-click / the row's handle) — its state, runner and popup.
  const { rowMenu, openRowMenu, runRowAction, rowMenuHandle, rowMenuPopup } = useRowMenu({
    screen, connector, editMode, requestPrompt, confirmStep, sharedActions, drillInlineDefault, navigate, onCurrentRow, onSaved, onDrill,
    onMessage: showRowMessage, onRecord: openRecordOf, openUrl: openUrlHere,
  })
  // the row actions that have an icon: one click each, in the bar a hovered row shows (the menu keeps them all)
  const quickActions = useMemo(() => rowMenu.flatMap((a) => {
    const Icon = a.icon ? iconFor(a.icon) : null
    return Icon ? [{ id: a.id, icon: <Icon size={13} />, title: a.label || a.id, offered: (row: DataRow) => offeredOn([a], row).length > 0,
      onClick: (row: DataRow) => { onCurrentRow?.(row); void runRowAction(a, row) } }] : []
  }), [rowMenu, runRowAction, onCurrentRow])


  // Resolve a (rule, binds, rowValues) → the LookupSpec to fetch / look up. The rule's static
  // params + the rule's PER-RULE ``lookup_param_binds`` resolved against the row. For a NON-
  // parameterized rule (no binds) this is the single shared spec; for a parameterized one (e.g.
  // f00950 get_form_name narrowed by OBNM) the params vary per row, so the grid fetches it once per
  // distinct bind value and resolves each row against the matching spec. Returns null for non-lookups.
  const lookupSpecs = useMemo<LookupSpec[]>(() => {
    const out: LookupSpec[] = []
    const seen = new Set<string>()
    const add = (spec: LookupSpec | null) => { if (!spec) return; const k = lookupKey(spec); if (!seen.has(k)) { seen.add(k); out.push(spec) } }
    for (const c of result.columns) {
      // Every lookup a column can render — the base rule AND every rules_when alternative. A non-
      // parameterized lookup is fetched ONCE; a parameterized rules_when lookup (its own
      // lookup_param_binds) is fetched once per DISTINCT bind value across the rows, so each row's
      // cell resolves against the right narrowed result (no per-cell network fetch — all cached).
      add(specForRule(c.rule, undefined, {}))
      for (const rw of c.rules_when ?? []) {
        if (rw.rule?.kind !== 'lookup') continue
        if (!rw.lookup_param_binds || rw.lookup_param_binds.length === 0) { add(specForRule(rw.rule, undefined, {})); continue }
        for (const row of result.rows) {
          // Only fetch a parameterized lookup once its narrowing binds resolve to a value. A row whose
          // discriminator is blank would bind nothing and pull the WHOLE lookup table unfiltered — the
          // bulk-edit / add-row "loads everything" slowdown. Skip it; the cell resolves once the
          // discriminator has a value (and that row's narrowed spec gets fetched then).
          const dyn = resolveBindList(rw.lookup_param_binds, row as Record<string, unknown>)
          if (!Object.values(dyn).some((v) => v !== '' && v != null)) continue
          add(specForRule(rw.rule, rw.lookup_param_binds, row as Record<string, unknown>))
        }
      }
    }
    return out
  }, [result.columns, result.rows])
  // ``useLookupTables`` returns the full :class:`LookupData` (value→label map *plus* raw rows).
  // Same module cache as the older ``useLookupBatch`` — no extra fetches. The raw rows feed the
  // lookup-pick return-fill (``return_binds``) in the grid + on import, and the dropdown extras.
  const lookupMaps = useLookupTables(lookupSpecs)

  // The ACTIVE lookup for a cell, resolved per row: the rules_when entry whose {field,value} holds
  // (carrying its OWN rule + binds), else the base rule. Returns the active rule + its already-fetched
  // LookupData (narrowed by the row's per-rule binds). Shared by display-label resolution + the edit
  // dropdown so both pick the SAME conditional lookup for the row (f00950 FSDTAI: get_form_name for
  // FSSETY 6/8, get_data_item for 2/4 — each with the right narrowing).
  const activeLookupFor = useCallback((c: Column, row: DataRow): { rule: Column['rule']; data: LookupData | undefined; key?: string } => {
    const vals = valuesOf(row)
    const aw = activeRulesWhen(c.rules_when, vals)
    const rule = aw ? (aw.rule ?? null) : (c.rule ?? null)
    if (rule?.kind !== 'lookup') return { rule: rule ?? undefined, data: undefined }
    const spec = specForRule(rule, aw ? aw.lookup_param_binds : undefined, vals)
    const key = spec ? lookupKey(spec) : undefined
    return { rule, data: key ? lookupMaps.get(key) : undefined, key }
  }, [valuesOf, lookupMaps])

  // Filter options for a column with rules_when: the UNION across the base rule AND every conditional
  // branch (a column can mix boolean / enum / lookup per row, so filtering by only the base rule's
  // set misses values a conditional row holds). Codes match the column's raw value; ``byLabel`` is the
  // variant the split enum/lookup label column filters by. null when there's no rules_when (use base).
  const rulesWhenFilterOpts = useCallback((c: Column): { byCode: FilterOpt[]; byLabel: FilterOpt[] } | null => {
    if (!c.rules_when || c.rules_when.length === 0) return null
    const byCode = new Map<string, FilterOpt>()
    const byLabel = new Map<string, FilterOpt>()
    const add = (code: string, label: string) => {
      const lab = label || code
      if (code !== '' && !byCode.has(code.toLowerCase())) byCode.set(code.toLowerCase(), { value: code, label: lab, mono: code })
      if (lab !== '' && !byLabel.has(lab.toLowerCase())) byLabel.set(lab.toLowerCase(), { value: lab, label: lab, mono: code })
    }
    const addRule = (rule: Column['rule'] | null, binds?: { param: string; value?: string | null; source?: string | null }[]) => {
      if (!rule) return
      if (rule.kind === 'boolean') {
        add(rule.true_value, t('common.true'))
        if (rule.false_value != null) add(rule.false_value, t('common.false'))
      } else if (rule.kind === 'enum') {
        for (const v of rule.values) add(v.value, v.label || v.value)
      } else if (rule.kind === 'lookup') {
        // Each distinct fetched map for this rule — the base spec (no binds) or one per distinct
        // per-row bind value (all already prefetched into lookupMaps).
        const specs = binds && binds.length
          ? result.rows.map((row) => specForRule(rule, binds, row as Record<string, unknown>))
          : [specForRule(rule, undefined, {})]
        const seen = new Set<string>()
        for (const spec of specs) {
          if (!spec) continue
          const k = lookupKey(spec); if (seen.has(k)) continue; seen.add(k)
          const data = lookupMaps.get(k)
          if (data) for (const [code, label] of data.map) add(String(code), String(label))
        }
      }
    }
    // Two passes (dedup is first-wins by code) so a SPECIFIC enum/lookup label beats a generic
    // boolean "true"/"false" for the same code: FSRUN's "1" is "View" from an ENUM branch, not
    // "true" from a BOOLEAN branch on another discriminator. Enum/lookup first; boolean fills the
    // codes none of them labelled (e.g. the base Y/N).
    const all = [{ rule: c.rule, binds: undefined as ({ param: string; value?: string | null; source?: string | null }[] | undefined) },
      ...c.rules_when.map((rw) => ({ rule: rw.rule, binds: rw.lookup_param_binds }))]
    for (const e of all) if (e.rule?.kind === 'enum' || e.rule?.kind === 'lookup') addRule(e.rule, e.binds)
    for (const e of all) if (e.rule?.kind === 'boolean') addRule(e.rule)
    return { byCode: [...byCode.values()], byLabel: [...byLabel.values()] }
  }, [lookupMaps, result.rows, t])

  // The import (Excel / CSV file, the Import dialog, paste from Excel) — into the batch edit.
  const { fileRef, importOpen, setImportOpen, validateImportRow, parseImportFile, onPasteRows, importFile } = useImport({
    result, keyColumns, specForRule, lookupMaps,
    editMode, setEditMode, editsRef, setDirtyRows, setSaveErrors, prependNewRows,
  })


  // ── rule helpers (memoized per result) ──
  const enumMaps = useMemo(() => {
    const m = new Map<string, Map<string, string>>()
    for (const c of result.columns) if (c.rule?.kind === 'enum') m.set(c.name, enumMap(c.rule))
    return m
  }, [result.columns])

  // new rows show at the TOP of the grid (newest first — `newRows` already keeps that order)
  const data = useMemo<DataRow[]>(() => (editMode ? [...newRows, ...result.rows] : result.rows), [result.rows, editMode, newRows])

  // ── column definitions ──
  // `dataCols` is the part that must stay referentially stable across edit-state churn (typing,
  // selecting, deleting) — its `cell` functions only close over `editMode`, `editChange` (stable)
  // and the per-result maps, so the data cells (incl. the edit <input>s) keep their identity →
  // focus is preserved while typing. Per-row state (dirty/new/deleted/selected) lives entirely
  // in the `editCols` (the leftmost select + status columns), which may rebuild freely.
  const span = useMemo(
    () => (text: string, kind: ReturnType<typeof ruleCell>['kind'], align: Align, titleVal?: string) => (
      <CellSpan className={kind === 'plain' ? undefined : kind} style={align ? { textAlign: align } : undefined} title={titleVal}>{text}</CellSpan>
    ),
    [],
  )
  const grouped = useCallback(
    (info: { cell: { getIsGrouped: () => boolean }; getValue: () => unknown }, align: Align) =>
      info.cell.getIsGrouped() ? span(String(info.getValue() ?? ''), 'plain', align) : null,
    [span],
  )
  const isGroupRow = useCallback((info: { row: { getIsGrouped?: () => boolean } }) => !!info.row.getIsGrouped?.(), [])
  // Reads the cell's current value (original row overlaid with any pending edits).
  // Case-insensitive lookup of *name* on both maps — v1's column hints / filter_from /
  // ParamBinds carry uppercase column names, while a Postgres result lowercases its
  // identifiers (Oracle preserves uppercase). Without the fold, a cascading
  // ``filter_from = {source: "SEC_TYPE", column: "FS"}`` on a Postgres screen would
  // read ``ed["SEC_TYPE"]`` while the edit was stored at ``ed["sec_type"]`` → narrowing
  // stays disabled. Same lookup walks ed then row so a pending edit beats the original.
  const cur = useCallback((row: DataRow, name: string) => {
    const ed = editsRef.current.get(row)
    if (ed) {
      if (name in ed) return ed[name]
      const lk = name.toLowerCase()
      for (const k of Object.keys(ed)) if (k.toLowerCase() === lk) return ed[k]
    }
    if (name in row) return row[name]
    const lk = name.toLowerCase()
    for (const k of Object.keys(row)) if (k.toLowerCase() === lk) return row[k]
    return undefined
  }, [editsRef])

  const dataCols = useMemo<ColumnDef<DataRow, unknown>[]>(() => {
    const idSuffix = ` ${t('table.idColumnSuffix')}`
    // column-name → actual column.name map (case-insensitive). Resolves a lookup ``return_binds``
    // target (normalised uppercase) to the grid's actual column name for the return-fill write.
    const nameToColName = new Map<string, string>()
    for (const c of shownColumns) {
      const k = c.name.toLowerCase()
      if (!nameToColName.has(k)) nameToColName.set(k, c.name)
    }
    // (1) Per-lookup edit-dropdown options, built ONCE per (spec, display_fields) and shared by every
    // row's cell — keyed by the lookup's spec key. EditCell used to rebuild the whole option list
    // (O(lookup rows)) on every cell render, so bulk-edit / add-row over a big UDC cost O(grid rows ×
    // lookup rows × renders). This cache (recreated each dataCols memo run, so it refreshes when
    // lookupMaps changes) collapses that to O(lookup rows) once. Cascading cells still build per row.
    // Built with the SAME ``lookupOptions`` the dialog (FieldRow) + advanced filter (FilterPanel) use,
    // so the dropdown order matches them: the lookup query's own row order (its ORDER BY), not a re-sort.
    const editOptsCache = new Map<string, LookupOpt[]>()
    const editCellFor = (c: Column, info: { row: { original: unknown } }) => {
      const row = info.row.original as DataRow
      // Conditional forced default (default_when): when a sibling column's value triggers a rule,
      // the cell is system-determined → render its forced value READ-ONLY (no editor). Reactive:
      // editing the discriminator re-ticks dataCols, so this re-evaluates. Save writes it too.
      const forced = forcedDefault(c.default_when, valuesOf(row))
      if (forced !== undefined) return span(String(forced), 'plain', cellAlign(c))
      // Per-row effective rule (rules_when): the cell's widget/lookup can differ row to row. Resolve
      // the active rule + its already-fetched LookupData (narrowed by this row's per-rule binds) in
      // one shot — every possible lookup (incl. one fetch per distinct bind value) is pre-fetched, so
      // this only PICKS; no per-row network fetch.
      const { rule: activeRule, data: lookupData, key: lookupSpecKey } = activeLookupFor(c, row)
      // ec carries the active rule AND its per-rule return_binds (the edit pick reads
      // ``column.return_binds``), so a conditional lookup's pick fills the right siblings.
      const awEdit = c.rules_when?.length ? activeRulesWhen(c.rules_when, valuesOf(row)) : null
      const ec: Column = c.rules_when?.length
        ? { ...c, rule: activeRule ?? undefined, return_binds: awEdit ? (awEdit.return_binds ?? []) : c.return_binds }
        : c
      const v = cur(row, c.name)
      // Lookup-pick return-fill dispatcher — the picked column's ``return_binds`` already produced
      // a ``{targetColumn: value}`` map; write each to the sibling cell on the same row (resolving
      // the target to the grid's actual column name). v1's "pick OBNM, SY auto-populates", explicit.
      const handleLookupReturnValues = (returnValues: Record<string, unknown>) => {
        for (const [col, val] of Object.entries(returnValues)) {
          editChange(row, nameToColName.get(col.toLowerCase()) ?? col, val)
        }
      }
      // Cascading narrowing for LOOKUP cells (v1's ly_tbl_filters in bulk-edit). For each
      // ``filter_from`` dep (sibling column → lookup-row column), read the same row's
      // sibling cell via ``cur()`` (which already folds editsRef on top of the raw row)
      // and emit a {column, value} narrow entry when set. EditCell filters the lookup
      // rows on the fly so the dropdown shows only matching options (DRSY=01 → DRRT only
      // shows the RT codes where SY=01). Empty values mean "no narrowing for that dep".
      // Prefer the screen's explicit ``filter_from``; else fall back to the lookup's own declared
      // ``key_columns`` (same-named row column → lookup column) so the edit dropdown auto-narrows
      // to the right rows for a non-unique value, matching the grid's display disambiguation.
      const narrowBy: { column: string; value: unknown }[] | undefined =
        ec.rule?.kind !== 'lookup'
          ? undefined
          : c.filter_from && c.filter_from.length > 0
            ? c.filter_from.map((dep) => ({ column: dep.column, value: cur(row, dep.source) }))
            : (ec.rule.key_columns && ec.rule.key_columns.length > 0
                ? ec.rule.key_columns.map((kc) => ({ column: kc, value: cur(row, kc) }))
                : undefined)
      // (1) For a non-cascading lookup (no active narrowing on this row), hand EditCell the option
      // list built ONCE for this lookup instead of letting it rebuild per cell. Cascading cells
      // (narrowBy has a value) still narrow per row inside EditCell.
      const narrowActive = (narrowBy ?? []).some((n) => n.value != null && n.value !== '')
      let prebuiltOptions: LookupOpt[] | undefined
      if (ec.rule?.kind === 'lookup' && !narrowActive && lookupData && lookupSpecKey) {
        const df = ec.rule.display_fields
        const ckey = `${lookupSpecKey}|${(df ?? []).join(',')}|${ec.rule.hide_value ? 'h' : ''}`
        let o = editOptsCache.get(ckey)
        if (!o) { o = lookupOptions(lookupData, undefined, df, ec.rule.hide_value); editOptsCache.set(ckey, o) }
        prebuiltOptions = o
      }
      return (
        <EditCell
          ctrl={editCtrlOf(ec)}
          column={ec}
          defaultText={v === null || v === undefined ? '' : String(v)}
          onChange={(nv) => editChange(row, c.name, nv)}
          lookupOptions={lookupData?.map}
          lookupRows={lookupData?.rows}
          onLookupReturnValues={handleLookupReturnValues}
          narrowBy={narrowBy}
          displayFields={ec.rule?.kind === 'lookup' ? ec.rule.display_fields : undefined}
          cellColumns={ec.rule?.kind === 'lookup' ? lookupCellColumns(ec.rule) : undefined}
          prebuiltOptions={prebuiltOptions}
        />
      )
    }
    // Per-row-mode edit lock (ColumnHint.disable_on_add / disable_on_edit): a new row (in newRows)
    // checks disable_on_add, an existing row checks disable_on_edit. Locked → the cell falls through
    // to its read-only display (same as non-edit mode), so the grid bulk-edit honours the SAME
    // column setting the dialog's fieldStateOf does. Reads the live newRows via the ref — the cell
    // renderers re-run each render, so this stays current without adding newRows to the memo deps.
    const cellLocked = (c: Column, rowOriginal: DataRow) => {
      // Mirror the dialog's fieldStateOf: static ``disabled`` (or conditional ``disabled_when`` when
      // set, ANDed against the row), THEN the per-mode lock (disable_on_add for a new row,
      // disable_on_edit for an existing one). Any one locks the cell to its read-only display.
      // The screen's ``editable_when`` locks the whole existing row (a new row is not concerned).
      const isNew = newRowsRef.current.includes(rowOriginal)
      if (!isNew && rowLocked(rowOriginal)) return true
      const byRule = c.disabled_when?.length ? evalConditions(c.disabled_when, valuesOf(rowOriginal)) : !!c.disabled
      const modeLocked = isNew ? !!c.disable_on_add : !!c.disable_on_edit
      return byRule || modeLocked
    }
    // a coded column holding several codes (``multiple``): one column, a tag per code — read-only in the grid (the
    // record form ticks them); what it is filtered, sorted and exported on is the labels joined
    const multiColumn = (c: Column, label: (code: string) => string, tone: (code: string) => Tone | undefined): ColumnDef<DataRow, unknown> => {
      const sep = c.separator || ','
      const texts = (v: unknown) => splitCodes(v, sep).map(label)
      return {
        id: c.name,
        header: colHeader(c),
        accessorFn: (row) => texts(row[c.name]).join(', '),
        size: c.width ?? undefined,
        ...filterPropsFor('text', undefined, undefined, undefined, c.wrap),
        cell: (info) => {
          const g = grouped(info, undefined); if (g) return g
          const codes = splitCodes(cur(info.row.original as DataRow, c.name), sep)
          if (!codes.length) return span('', 'plain', undefined)
          return (
            <span style={{ display: 'inline-flex', gap: 4, flexWrap: c.wrap ? 'wrap' : 'nowrap' }}>
              {codes.map((code) => <Tag key={code} $sans $tone={tone(code) ?? 'neutral'} title={code} style={{ whiteSpace: 'nowrap' }}>{label(code)}</Tag>)}
            </span>
          )
        },
      }
    }
    const out: ColumnDef<DataRow, unknown>[] = []
    for (const c of shownColumns) {
      const align = cellAlign(c)
      // rules_when columns filter on the UNION of all branch options (see rulesWhenFilterOpts); a
      // simple select (selectFilterFn) over codes works across the mixed boolean/enum/lookup kinds.
      const uni = rulesWhenFilterOpts(c)

      if (c.rule?.kind === 'lookup') {
        const r = c.rule
        const data = lookupMaps.get(lookupKey({ connector: r.connector, query: r.query, value: r.value, label: r.label, params: r.params, sources: r.sources }))
        const map = data?.map
        // Per-row label disambiguation. A lookup ``value`` need not be globally unique — e.g.
        // USR_ID repeats across apps and is only unique per USR_APPS_ID — so the value→label
        // ``map`` collides (it keeps whichever row landed last). Resolve the label using the
        // row's *key columns*: explicit ``filter_from`` if the screen set it, else the lookup's
        // own declared ``key_columns`` (automatic, no per-column config). Build a composite
        // ``<key…>\0<value>`` → label map ONCE per lookup column (O(rows)), then resolve each
        // cell in O(1). Falls back to the plain ``map`` when no key columns / no composite hit.
        const keyDeps: { source: string; column: string }[] =
          c.filter_from && c.filter_from.length > 0
            ? c.filter_from.map((d) => ({ source: d.source, column: d.column }))
            : (r.key_columns ?? []).map((kc) => ({ source: kc, column: kc }))
        const norm = (x: unknown) => String(x ?? '').trim()
        const compositeMap = (() => {
          if (!keyDeps.length || !data?.rows) return undefined
          const m = new Map<string, string>()
          for (const lr of data.rows) {
            const key = [
              ...keyDeps.map((d) => norm(lr[data.byColLower.get(d.column.toLowerCase()) ?? d.column])),
              norm(lr[data.vKey]),
            ].join('\u0000')
            m.set(key, lr[data.lKey] == null ? '' : String(lr[data.lKey]))
          }
          return m
        })()
        // Trim-tolerant value->label map for display resolution only. ``data.map`` is keyed on the
        // RAW value because EditCell uses it for the edit dropdown's option values + return-param
        // row matching, which must stay exact (and write-back must keep the value's padding). So we
        // build a SEPARATE trimmed-key map here, used only to resolve the displayed label — never
        // written back. Comparison-only, like the server-side filter-bind trim.
        const trimmedMap = (() => {
          if (!data?.rows) return undefined
          const m = new Map<string, string>()
          for (const lr of data.rows) {
            const v = lr[data.vKey]
            if (v == null) continue
            m.set(norm(v), lr[data.lKey] == null ? String(v) : String(lr[data.lKey]))
          }
          return m
        })()
        // Resolve a label from a specific LookupData (composite by key columns, then exact, then
        // trim-tolerant). Used for the per-row conditional path; SEP is internal so any non-data char.
        const SEP = ''
        const labelFromData = (ad: LookupData | undefined, kd: { source: string; column: string }[], row: DataRow, value: unknown): string | undefined => {
          if (!ad) return undefined
          if (kd.length && ad.rows) {
            const rk = [...kd.map((d) => norm(cur(row, d.source))), norm(value)].join(SEP)
            for (const lr of ad.rows) {
              const lk = [...kd.map((d) => norm(lr[ad.byColLower.get(d.column.toLowerCase()) ?? d.column])), norm(lr[ad.vKey])].join(SEP)
              if (lk === rk) { const lbl = lr[ad.lKey]; if (lbl != null && lbl !== '') return String(lbl) }
            }
          }
          const exact = ad.map?.get(value == null ? '' : String(value))
          if (exact != null) return exact
          for (const lr of ad.rows ?? []) { const v = lr[ad.vKey]; if (v != null && norm(v) === norm(value)) return lr[ad.lKey] == null ? String(v) : String(lr[ad.lKey]) }
          return undefined
        }
        const resolveLabel = (row: DataRow, value: unknown): string | undefined => {
          // rules_when column: resolve against the row's ACTIVE conditional lookup (which may be
          // parameterized + fetched per distinct bind value), NOT the base rule's pre-built map.
          if (c.rules_when?.length) {
            const { rule: ec, data: ad } = activeLookupFor(c, row)
            if (ec?.kind !== 'lookup') return undefined   // active rule is a plain input → no label
            const kd = c.filter_from && c.filter_from.length > 0
              ? c.filter_from.map((d) => ({ source: d.source, column: d.column }))
              : (ec.key_columns ?? []).map((kc) => ({ source: kc, column: kc }))
            return labelFromData(ad, kd, row, value)
          }
          const raw = value == null ? '' : String(value)
          if (compositeMap) {
            const key = [...keyDeps.map((d) => norm(cur(row, d.source))), norm(value)].join('\u0000')
            const hit = compositeMap.get(key)
            if (hit != null && hit !== '') return hit
          }
          // Exact match first (fast, padding-preserving), then trim-tolerant (JDE pads / right-
          // justifies codes, so the cell's raw value and the lookup's value column can differ in
          // padding for the same logical code). Resolution-only — never written back.
          return map?.get(raw) ?? trimmedMap?.get(norm(value))
        }
        // Lookup-filter options for both the (ID) and the resolved-label columns: the ID
        // column filters by code, the label column filters by label. Each picker shows
        // "<code> — <label>" so the operator sees both. Empty until the lookup table loads.
        // Use ``data.vKey`` / ``data.lKey`` (the *actual-case* row keys — Postgres folds
        // identifiers to lowercase, so the dictionary's uppercase ``r.value`` / ``r.label``
        // don't match row keys directly).
        // The lookup's ``display_fields`` → extra table columns in the filter dropdown too (it uses
        // the same SearchSelect as the dialog/grid). Resolve the keys once; emit one cell per field.
        const dispKeys = data ? (r.display_fields ?? []).map((f) => data.byColLower.get(f.toLowerCase()) ?? f) : []
        // each code's colour, when the lookup names the column that says it (a status list): the label is a tag
        const tones = lookupTones(data?.rows, data?.vKey ?? r.value, r.tone ? (data?.byColLower.get(r.tone.toLowerCase()) ?? r.tone) : undefined)
        const cellsOf = (row: Record<string, unknown>) =>
          dispKeys.length ? dispKeys.map((k) => { const x = row[k]; return x == null ? '' : String(x).trim() }) : undefined
        // Same option shape as the dialog/grid picker — mono CODE column, the description as label,
        // then the display_fields cells — so the filter dropdown renders the identical table (was a
        // single concatenated "code — label" line before).
        const lookupOptsByCode = data && data.rows
          ? data.rows.map((row) => {
              const code = row[data.vKey] == null ? '' : String(row[data.vKey])
              const label = row[data.lKey] == null ? '' : String(row[data.lKey])
              return { value: code, label: label || code, mono: r.hide_value ? '' : code, cells: cellsOf(row) }
            })
          : undefined
        const lookupOptsByLabel = data && data.rows
          ? data.rows.map((row) => {
              const code = row[data.vKey] == null ? '' : String(row[data.vKey])
              const label = row[data.lKey] == null ? '' : String(row[data.lKey])
              return { value: label || code, label: label || code, mono: code, cells: cellsOf(row) }
            })
          : undefined
        if (c.multiple) {
          // several codes in one value: ONE column, a tag per code (its label, its colour); changed in the record form
          const label = (code: string) => data?.map.get(code) ?? code
          out.push(multiColumn(c, label, (code) => tones.get(code)))
          continue
        }
        if (c.show === 'both' || c.show === 'label') {
          // ONE column, as the Data Explorer shows a coded field: the label, or the code and its label — what is
          // filtered, sorted and exported (`code` alone is the plain code column below)
          const show = c.show
          const merged = (row: DataRow, v: unknown): string => {
            if (v === null || v === undefined || v === '') return ''
            return shownText(String(v).trim(), resolveLabel(row, v), show)
          }
          const mergedOpts = lookupOptsByCode?.map((o) => { const text = shownText(o.value.trim(), o.label, show); return { ...o, value: text, label: text, mono: '' } })
          out.push({
            id: c.name,
            header: colHeader(c),
            accessorFn: (row) => merged(row as DataRow, row[c.name]),
            size: c.width ?? undefined,
            ...filterPropsFor(uni ? 'enum' : 'lookup', uni ? uni.byLabel : mergedOpts, undefined, undefined, c.wrap),
            cell: (info) => {
              const g = grouped(info, align); if (g) return g
              if (editMode && !isGroupRow(info) && !cellLocked(c, info.row.original as DataRow)) return editCellFor(c, info)
              const raw = cur(info.row.original as DataRow, c.name)
              const text = merged(info.row.original as DataRow, raw)
              // nothing stored reads as the other cells do: "null" for a missing value, blank for an empty text
              if (!text) return raw === null || raw === undefined ? span('null', 'null', align) : span('', 'plain', align)
              const tone = tones.get(String(raw ?? '').trim())
              if (tone) return <Tag $sans $tone={tone} title={String(raw ?? '')} style={{ whiteSpace: 'nowrap' }}>{text}</Tag>
              return span(text, 'lookup', align, String(raw ?? ''))
            },
          })
          continue
        }
        out.push({
          id: c.name,
          // hide_label → this is the ONLY column for the field, so drop the "(ID)" suffix.
          header: c.hide_label || c.show === 'code' ? colHeader(c) : colHeader(c) + idSuffix,
          accessorFn: (row) => row[c.name],
          size: c.width ?? undefined,
          ...filterPropsFor(uni ? 'enum' : 'lookup', uni ? uni.byCode : lookupOptsByCode, align, uni ? undefined : lookupCellColumns(r)),
          cell: (info) => {
            const g = grouped(info, align); if (g) return g
            if (editMode && !isGroupRow(info) && !cellLocked(c, info.row.original as DataRow)) return editCellFor(c, info)
            const v = cur(info.row.original as DataRow, c.name)
            const { text, isNull } = ruleCell(v, { ...c, rule: undefined }, undefined, undefined)
            return span(isNull ? 'null' : text, isNull ? 'null' : 'plain', align)
          },
        })
        if (!c.hide_label && c.show !== 'code') out.push({
          id: `${c.name}__lookup`,
          header: colHeader(c),
          accessorFn: (row) => { const v = row[c.name]; return v === null || v === undefined ? '' : (resolveLabel(row as DataRow, v) ?? String(v)) },
          ...filterPropsFor(uni ? 'enum' : 'lookup', uni ? uni.byLabel : lookupOptsByLabel, undefined, uni ? undefined : lookupCellColumns(r), c.wrap),
          cell: (info) => {
            const g = grouped(info, align); if (g) return g
            // derived from the "(ID)" column — read-only; reflects the *current* (possibly edited) code
            const raw = cur(info.row.original as DataRow, c.name)
            const resolved = resolveLabel(info.row.original as DataRow, raw)
            const { text, kind, isNull } = ruleCell(raw, c, undefined, map)
            // ``resolved`` (composite/key-column hit) wins over the value-only ``map`` so the right
            // label shows when the same code maps to different labels across key-column values.
            const tone = isNull ? undefined : tones.get(String(raw ?? '').trim())
            if (tone) return <Tag $sans $tone={tone} title={String(raw ?? '')} style={{ whiteSpace: 'nowrap' }}>{resolved ?? text}</Tag>
            return span(resolved ?? text, isNull ? 'null' : (resolved ? 'lookup' : kind), align, isNull ? undefined : String(raw ?? ''))
          },
        })
        continue
      }

      if (c.rule?.kind === 'enum') {
        // Same shape as a LOOKUP: a "(ID)" column carrying the raw CODE (editable / exported /
        // imported) plus a derived label column (the description — read-only). The grid otherwise
        // never shows the code, so an export couldn't round-trip; this makes ENUM behave exactly
        // like LOOKUP — resolved by code, never by the (non-unique) description.
        const emap = enumMaps.get(c.name)   // code → label
        // mono CODE column + the label, matching the dialog/grid enum picker (was concatenated).
        const optsByCode = c.rule.values.map((v) => ({ value: v.value, label: v.label || v.value, mono: v.value }))
        const optsByLabel = c.rule.values.map((v) => ({ value: v.label || v.value, label: v.label || v.value, mono: v.value }))
        if (c.multiple) {
          const tonesOfCodes = enumTones(c.rule.values)
          out.push(multiColumn(c, (code) => emap?.get(code) ?? code, (code) => tonesOfCodes.get(code)))
          continue
        }
        if (c.show === 'both' || c.show === 'label') {
          const show = c.show
          const tonesOf = enumTones(c.rule.values)
          const merged = (v: unknown): string => (v === null || v === undefined || v === '' ? '' : shownText(String(v).trim(), emap?.get(String(v)), show))
          out.push({
            id: c.name,
            header: colHeader(c),
            accessorFn: (row) => merged(row[c.name]),
            size: c.width ?? undefined,
            ...filterPropsFor('enum', uni ? uni.byLabel : optsByCode.map((o) => { const text = shownText(o.value.trim(), o.label, show); return { value: text, label: text, mono: '' } }), undefined, undefined, c.wrap),
            cell: (info) => {
              const g = grouped(info, align); if (g) return g
              if (editMode && !isGroupRow(info) && !cellLocked(c, info.row.original as DataRow)) return editCellFor(c, info)
              const raw = cur(info.row.original as DataRow, c.name)
              const text = merged(raw)
              // nothing stored reads as the other cells do: "null" for a missing value, blank for an empty text
              if (!text) return raw === null || raw === undefined ? span('null', 'null', align) : span('', 'plain', align)
              const tone = tonesOf.get(String(raw ?? '').trim())
              if (tone) return <Tag $sans $tone={tone} title={String(raw ?? '')} style={{ whiteSpace: 'nowrap' }}>{text}</Tag>
              return span(text, 'enum', align, String(raw ?? ''))
            },
          })
          continue
        }
        out.push({
          id: c.name,
          header: c.hide_label || c.show === 'code' ? colHeader(c) : colHeader(c) + idSuffix,
          accessorFn: (row) => row[c.name],
          size: c.width ?? undefined,
          ...filterPropsFor('enum', uni ? uni.byCode : optsByCode, align),
          cell: (info) => {
            const g = grouped(info, align); if (g) return g
            if (editMode && !isGroupRow(info) && !cellLocked(c, info.row.original as DataRow)) return editCellFor(c, info)
            const v = cur(info.row.original as DataRow, c.name)
            const { text, isNull } = ruleCell(v, { ...c, rule: undefined }, undefined, undefined)
            return span(isNull ? 'null' : text, isNull ? 'null' : 'plain', align)
          },
        })
        if (!c.hide_label && c.show !== 'code') out.push({
          id: `${c.name}__enum`,
          header: colHeader(c),
          accessorFn: (row) => {
            const v = row[c.name]
            if (v === null || v === undefined) return ''
            // rules_when can swap the enum per row — resolve the active one's label.
            const aw = activeRulesWhen(c.rules_when, row as Record<string, unknown>)
            if (aw && aw.rule?.kind === 'enum') return aw.rule.values.find((x) => x.value === String(v))?.label || String(v)
            return emap?.get(String(v)) ?? String(v)
          },
          ...filterPropsFor('enum', uni ? uni.byLabel : optsByLabel, undefined, undefined, c.wrap),
          cell: (info) => {
            const g = grouped(info, align); if (g) return g
            // Derived from the "(ID)" column — read-only; reflects the current (possibly edited) code.
            const v = cur(info.row.original as DataRow, c.name)
            // Per-row rules_when: a conditional ENUM resolves its own label (its values differ from
            // the base enum's map), so pass the active rule + skip the base map when one matched.
            const aw = activeRulesWhen(c.rules_when, info.row.original as Record<string, unknown>)
            const cc = aw ? { ...c, rule: aw.rule ?? undefined } : c
            const { text, kind, isNull } = ruleCell(v, cc, aw ? undefined : emap, undefined)
            const tone = isNull || cc.rule?.kind !== 'enum' ? undefined : enumTones(cc.rule.values).get(String(v ?? '').trim())
            if (tone) return <Tag $sans $tone={tone} title={String(v ?? '')} style={{ whiteSpace: 'nowrap' }}>{text}</Tag>
            return span(text, isNull ? 'null' : kind, align, isNull ? undefined : String(v ?? ''))
          },
        })
        continue
      }

      const kind = filterKindOf(c)
      // A rules_when column filters on the UNION of its branch options (mixed boolean/enum/lookup) via
      // a plain select over codes; otherwise the base rule's filter kind.
      const fp = filterPropsFor(uni ? 'enum' : kind, uni ? uni.byCode : undefined, align, undefined, c.wrap)
      out.push({
        id: c.name,
        header: colHeader(c),
        accessorFn: (row) => {
          const v = row[c.name]
          // rules_when → the union filter matches RAW codes (boolean true/false codes, enum/lookup
          // codes), so return raw here. A pure BOOLEAN column keeps its true/false sort/filter token.
          if (c.rules_when?.length) return v
          if (c.rule?.kind === 'boolean') return v === null || v === undefined ? null : v === c.rule.true_value ? 'true' : 'false'
          return v
        },
        size: c.width ?? undefined,
        filterFn: fp.filterFn,
        // BOOLEAN exports its raw stored code (not the "true"/"false" sort/filter token its accessor
        // emits) so a re-import can write the value back.
        meta: c.rule?.kind === 'boolean' ? { ...fp.meta, exportValue: (o: unknown) => (o as DataRow)[c.name] } : fp.meta,
        cell: (info) => {
          const g = grouped(info, align); if (g) return g
          if (editMode && !isGroupRow(info) && !cellLocked(c, info.row.original as DataRow)) return editCellFor(c, info)
          const v = cur(info.row.original as DataRow, c.name)
          // Non-enum / non-lookup here (those are split out above), so no enum map is needed.
          // Resolve rules_when per row so a conditional BOOLEAN renders with its own true/false
          // (e.g. FSINSL's 1/0) instead of the column's base Y/N.
          const aw = activeRulesWhen(c.rules_when, info.row.original as Record<string, unknown>)
          const cc = aw ? { ...c, rule: aw.rule ?? undefined } : c
          const { text, kind: rk, isNull } = ruleCell(v, cc, undefined, undefined)
          // Hover title: BOOLEAN cells (rendered as a colored bullet) get the localized "yes"/"no"
          // so the value stays accessible to keyboard / screen-reader / colorblind users.
          const titleVal = isNull ? undefined
            : rk === 'boolean-true' ? t('common.true')
            : rk === 'boolean-false' ? t('common.false')
            : undefined
          // url / email / color: a link, a mailto, a swatch (the raw value still sorts / filters / exports)
          const fl = !isNull && rk === 'plain' ? formatLink(cc, text) : null
          if (fl) return <CellSpan style={align ? { textAlign: align } : undefined}><FormatValue text={text} kind={fl.kind} href={fl.href} /></CellSpan>
          return span(text, isNull ? 'null' : rk, align, titleVal)
        },
      })
    }
    // A column's own display (``ColumnHint.tags`` / ``tone_from`` / ``sub``): several values as tags, the value as a tag
    // of the colour another column says, another column said under it — around what the column's kind drew. Not in
    // batch-edit mode (the cell is an input there).
    if (!editMode) {
      for (const def of out) {
        const c = shownColumns.find((x) => x.name === def.id)
        if (!c || !(c.tags || c.tone_from || c.sub)) continue
        const inner = def.cell
        def.cell = (info) => {
          const drawn = typeof inner === 'function' ? inner(info) : null
          if (isGroupRow(info)) return drawn
          const row = info.row.original as DataRow
          const v = cur(row, c.name)
          const tone = c.tone_from ? toneOf(cur(row, c.tone_from)) ?? 'neutral' : 'neutral'
          const main = c.tags
            ? <span style={{ display: 'inline-flex', flexWrap: 'wrap', gap: 4 }} data-cell-tags>
                {tagValues(v, c.separator).map((x) => <Tag key={x} $sans $tone={tone} style={{ whiteSpace: 'nowrap' }}>{x}</Tag>)}</span>
            : c.tone_from && v !== null && v !== undefined && String(v).trim()
              ? <Tag $sans $tone={tone} title={String(v)} style={{ whiteSpace: 'nowrap' }} data-cell-tone={tone}>{String(v)}</Tag>
              : drawn
          const under = c.sub ? cur(row, c.sub) : null
          if (under === null || under === undefined || !String(under).trim()) return main
          return (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 2, minWidth: 0 }} data-cell-sub>
              <div style={{ minWidth: 0 }}>{main}</div>
              <div style={{ fontSize: fontSize.sm, color: colors.text.muted, whiteSpace: 'normal', lineHeight: 1.35 }}>{String(under)}</div>
            </div>
          )
        }
      }
    }
    // Link-style cells (``ColumnHint.drill``): the value fires the named row-menu action for its row
    // — the key column IS the drill. Automatic too: a screen with ONE row-menu navigate action and
    // a key column gets the link on its first key column, nothing to configure. Not in batch-edit
    // mode (the cell is an input there).
    if (!editMode) {
      const lone = rowMenu.length === 1 && rowMenu[0].type === 'navigate' ? rowMenu[0] : null
      const firstKey = shownColumns.find((x) => x.key && !x.hidden)?.name
      for (const def of out) {
        const c = shownColumns.find((x) => x.name === def.id)
        const action = c?.drill ? rowMenu.find((a) => a.id === c.drill) : (lone && c && c.name === firstKey ? lone : undefined)
        if (!c || !action) continue
        const inner = def.cell
        def.cell = (info) => {
          const content = typeof inner === 'function' ? inner(info) : null
          if (isGroupRow(info) || content === null || content === undefined || content === '') return content
          const row = info.row.original as DataRow
          return (
            <DrillLink type="button" title={action.label || action.id}
              onClick={(e) => { e.stopPropagation(); onCurrentRow?.(row); void runRowAction(action, row) }}>
              {content}
            </DrillLink>
          )
        }
      }
    }
    // A row as a CARD (phone-width window, DataTable): a column's own ``card`` hint, and ONE line for
    // a field shown as a code and its label — the label to read, the code (its picker) to edit. In
    // edit mode every column is a line: all of them must be reachable.
    const hintOf = new Map(result.columns.map((c) => [c.name, c.card]))
    const pairName = (id: string) => id.replace(/__(lookup|enum)$/, '')
    const paired = new Set(out.map((d) => String(d.id ?? '')).filter((id) => pairName(id) !== id).map(pairName))
    for (const d of out) {
      const id = String(d.id ?? '')
      const base = pairName(id)
      const isLabel = base !== id
      const half = paired.has(base) && (editMode ? isLabel : !isLabel)
      const card = half ? 'hide' : (hintOf.get(base) ?? (editMode ? 'show' : undefined))
      if (card) d.meta = { ...(d.meta as FilterMeta | undefined), card }
    }
    return out
    // ``editTick`` is deliberately NOT in the dep list — including it would rebuild the column
    // defs on every keystroke, which makes TanStack re-instantiate row cells and the uncontrolled
    // text inputs lose focus mid-typing. The cell functions read live row + edit values via
    // ``cur(row, …)`` (a stable callback over a ref), so a parent re-render (triggered by
    // ``setEditTick`` on every edit) is enough — flexRender is called fresh and the new
    // ``defaultText`` flows to the SearchSelect / Checkbox / EditInput. Uncontrolled inputs
    // ignore ``defaultValue`` changes after mount, so the DOM keeps the user's typed text.
    // the four below change with the lookups, the screen's rule or a new result — never at a keystroke
  }, [shownColumns, enumMaps, lookupMaps, t, editMode, editChange, cur, grouped, isGroupRow, span, rulesWhenFilterOpts, rowMenu, runRowAction, onCurrentRow, newRowsRef, activeLookupFor, result.columns, rowLocked, valuesOf])

  // the leftmost select + status columns — rebuild freely on edit-state changes; they hold no
  // <input>, only checkboxes/markers/buttons, so remounting them is harmless.
  const editCols = useMemo<ColumnDef<DataRow, unknown>[]>(() => {
    if (!editMode) return []
    return [
      {
        id: '__select',
        header: ({ table }) => {
          // "select all" = every row matching the current filter (across all pages), not just this page
          const rows = table.getFilteredRowModel().rows.filter((r) => !r.getIsGrouped?.()).map((r) => r.original as DataRow)
          const allOn = rows.length > 0 && rows.every((r) => selected.has(r))
          return (
            <CheckBox
              $on={allOn}
              onClick={() => setSelected(() => (allOn ? new Set() : new Set(rows)))}
              title={allOn ? t('table.selectNone') : t('table.selectAll')}
            >{allOn && <Check size={9} />}</CheckBox>
          )
        },
        size: 34, minSize: 34,
        enableSorting: false, enableHiding: false, enableColumnFilter: false, enableGrouping: false, enableResizing: false,
        meta: { internal: true, align: 'center' },
        cell: (info) => {
          if (isGroupRow(info)) return null
          const row = info.row.original as DataRow
          return <CheckBox $on={selected.has(row)} onClick={() => toggleSelected(row)} title={t('table.selectRow')}>{selected.has(row) && <Check size={9} />}</CheckBox>
        },
      },
      {
        id: '__status',
        header: () => null,
        size: 62, minSize: 62,
        enableSorting: false, enableHiding: false, enableColumnFilter: false, enableGrouping: false, enableResizing: false,
        meta: { internal: true, align: 'center' },
        cell: (info) => {
          if (isGroupRow(info)) return null
          const row = info.row.original as DataRow
          const isNew = newRows.includes(row)
          const isDel = deleted.has(row)
          const isDirty = dirtyRows.has(row)
          return (
            <StatusCell>
              {isNew ? <StatusMark $tone="new" title={t('table.rowNew')}>+</StatusMark>
                : isDel ? <StatusMark $tone="deleted" title={t('table.rowDeleted')}>−</StatusMark>
                : isDirty ? <StatusMark $tone="dirty" title={t('table.rowEdited')}>●</StatusMark>
                : <span style={{ width: 7 }} />}
              {canInsert && !isDel && (
                <RowXBtn onClick={() => duplicateRow(row)} title={t('table.duplicateRow')}><Copy size={11} /></RowXBtn>
              )}
              {isNew || !rowLocked(row) ? (
                <RowXBtn onClick={() => toggleDelete(row, isNew)} title={isNew ? t('common.cancel') : isDel ? t('common.undo') : t('table.deleteRow')}>
                  <X size={11} />
                </RowXBtn>
              ) : (
                <span title={t('table.rowReadOnly')} style={{ display: 'inline-flex' }}><Lock size={11} /></span>
              )}
            </StatusCell>
          )
        },
      },
    ]
  }, [editMode, dirtyRows, newRows, deleted, selected, toggleDelete, duplicateRow, toggleSelected, canInsert, isGroupRow, rowLocked, t, setSelected])

  const columns = useMemo<ColumnDef<DataRow, unknown>[]>(() => [
    ...(canTick && !editMode ? [selectColumn<DataRow>({
      keyOf: (row) => rowKey(row, tickKeys), selected: ticked, onChange: setTicked,
      titles: { all: t('table.selectAll'), none: t('table.selectNone'), row: t('table.selectRow') },
    })] : []),
    ...editCols, ...dataCols,
  ], [editCols, dataCols, canTick, editMode, tickKeys, ticked, t])

  const initialVisibility = useMemo<VisibilityState>(() => {
    const v: VisibilityState = {}
    for (const c of result.columns) if (c.hidden) { v[c.name] = false; if (c.rule?.kind === 'lookup') v[`${c.name}__lookup`] = false }
    // a lookup that hides its code (``hide_value``: an identifier nobody reads): the code column starts hidden — the
    // label column stays; the code is still there in the column chooser and in an export of all columns
    for (const c of result.columns) if (!c.hidden && c.rule?.kind === 'lookup' && c.rule.hide_value && !c.hide_label) v[c.name] = false
    return v
  }, [result.columns])

  // Shared (read-only) grid views from the screen config — offered in the grid's view picker
  // alongside the user's own. Maps the screen's column-name spec onto the DataTable's shape.
  // … the application's own default view (``view_from``) in the place of the default one (services/appView.ts).
  const sharedViews = useMemo<SharedGridView[]>(
    () => withAppView((screen?.views ?? []).map((v) => ({
      name: v.name,
      default: v.default,
      columns: v.columns,
      sort: v.sort?.map((s) => ({ id: s.column, desc: s.desc })),
      grouping: v.group_by,
      pageSize: v.page_size ?? undefined,
      label: v.label,
      params: v.params,
    })), screen?.app_view, t('table.appView')),
    [screen?.views, screen?.app_view, t],
  )

  // Row-level value diff (Screen.value_diff): expand a row to its field-level BEFORE/AFTER,
  // parsed in flight from the SQL column. An explicit `renderDetail` prop still wins.
  const valueDiffRender = useMemo<((row: DataRow) => React.ReactNode) | undefined>(() => {
    const cfg = screen?.value_diff
    if (!cfg?.sql_column) return undefined
    return (row: DataRow) => <ValueDiffPanel row={row as Record<string, unknown>} cfg={cfg} />
  }, [screen?.value_diff])
  const effectiveRenderDetail = renderDetail ?? valueDiffRender

  return (
    <>
      {saveErrors.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          {saveErrors.map((e, i) => <ErrorDetails key={i} message={e} />)}
        </div>
      )}
      {canImport && (
        <input
          ref={fileRef}
          type="file"
          accept=".xlsx,.xls,.csv"
          style={{ display: 'none' }}
          onChange={(e) => {
            const f = e.target.files?.[0]
            if (f) void importFile(f)
            e.target.value = '' // allow re-importing the same file
          }}
        />
      )}
      <DataTable<DataRow>
        columns={columns}
        data={data}
        onSort={onSort}
        serverPaging={serverPaging}
        viewExtra={viewExtra}
        onViewExtra={onViewExtra}
        // Persist column visibility/order PER SCREEN, not per query: several screens can share one
        // read_query (a copy with different hidden columns), so a query-only key made them collide
        // — hiding a column on one bled into the others. Fall back to the query when there's no
        // screen (an ad-hoc query run).
        tableId={embedded ? undefined : (tableIdOverride ?? (screen ? `screen:${screen.app}:${screen.id}` : `sql:${connector}:${query}`))}
        sharedViews={embedded ? undefined : sharedViews}
        viewsSwitch={!embedded && !!screen?.views_switch}
        initialPageSize={screen?.page_size ?? undefined}
        renderDetail={effectiveRenderDetail}
        renderRows={rowsView && screen?.rows ? (rows) => (
          <RowsView rows={rows as Record<string, unknown>[]} columns={result.columns} cfg={screen.rows!} rowMenu={rowMenu}
            onOpen={opensRow ? (row) => { onCurrentRow?.(row as DataRow); openRow(row as DataRow, rows as DataRow[]) } : undefined}
            onAction={(a, row) => { onCurrentRow?.(row as DataRow); void runRowAction(a, row as DataRow) }}
            onMenu={rowMenu.length > 0 ? (row, e) => openRowMenu(row as DataRow, e) : undefined} />
        ) : editorView && screen?.editor ? (rows) => (
          <EditorView rows={rows as Record<string, unknown>[]} columns={result.columns} screen={screen} connector={connector} onSaved={() => onSaved?.()} />
        ) : readerView && screen?.reader ? (rows) => (
          <ReaderView rows={rows as Record<string, unknown>[]} columns={result.columns} screen={screen} connector={connector} rowMenu={rowMenu}
            onAction={(a, row) => { onCurrentRow?.(row as DataRow); void runRowAction(a, row as DataRow) }} />
        ) : undefined}
        chromeless={embedded}
        getSubRows={getSubRows}
        onRowExpand={onRowExpand}
        subRowCount={subRowCount}
        exportFilename={query}
        toolbarAfterSearch={runControl}
        toolbarRight={maxRowsControl}
        initialColumnVisibility={initialVisibility}
        initialGrouping={screen?.initial_group_by ?? []}
        rowClassName={(row) => (deleted.has(row) ? 'dt-row-deleted' : newRows.includes(row) ? 'dt-row-new' : dirtyRows.has(row) ? 'dt-row-dirty' : undefined)}
        // Row click opens, in priority order: a SPA route (row_click_route — explicit operator
        // opt-in); the screen's own dialog (the v1 "edit a row by clicking it" affordance); a
        // sibling-screen dialog proxy (row_click_screen — the v1 ctx-menu "Display Properties"
        // promotion). Batch-edit mode disables all of them — the row controls are the actions.
        onRowClick={
          !editMode && opensRow ? (row, ordered) => { onCurrentRow?.(row); openRow(row, ordered) } : undefined
        }
        // Right-click → row context menu when the screen carries any `row_menu` actions and
        // we're not in batch-edit mode (in batch mode the row controls are the actions).
        onRowContextMenu={rowMenu.length > 0 && !editMode ? openRowMenu : undefined}
        rowMenuButton={rowMenu.length > 0 && !editMode ? rowMenuHandle : undefined}
        rowQuickActions={!editMode ? quickActions : undefined}
        onPasteRows={editMode && canInsert ? onPasteRows : undefined}
        toolbar={
          !(canBulkEdit || (canInsert && hasDialog) || canImport || screen?.export || screenActions.length > 0 || (canTick && tickedRows.length > 0)) ? undefined : !editMode ? (
            <>
              {/* the ticked rows: how many, and a button per action on those it applies to */}
              {canTick && tickedRows.length > 0 && (
                <>
                  <TickedNote data-selection-count>{t('table.selectedCount', { count: tickedRows.length })}
                    <button type="button" onClick={() => setTicked(new Set())}>{t('table.selectedClear')}</button>
                  </TickedNote>
                  {selectionActions.map((a) => {
                    const rows = eligible(tickedRows, a.visible_when)
                    return rows.length === 0 ? null : (
                      <TbBtn key={a.id} $tone="primary" disabled={actionBusy != null} title={a.id} data-selection-action={a.id}
                        onClick={() => { void runScreenAction(a, selectionContext(rows, tickKeys)) }}>
                        <Zap size={13} /> {a.label || a.id} ({rows.length}){actionBusy === a.id ? ' …' : ''}
                      </TbBtn>
                    )
                  })}
                </>
              )}
              {hasDialog && canInsert && !editorView && (
                <TbBtn $tone="primary" onClick={openDialogForAdd} title={t('dialog.addTooltip')}>
                  <Plus size={13} /> {t('table.addRow')}
                </TbBtn>
              )}
              {canBulkEdit && !editorView && (
                <TbBtn onClick={() => setEditMode(true)} title={t('table.editTip', { q: updateQuery ?? insertQuery ?? '' })}>
                  <Edit3 size={13} /> {hasDialog ? t('table.bulkEdit') : t('table.edit')}
                </TbBtn>
              )}
              {canImport && (
                <TbBtn onClick={() => setImportOpen(true)} title={t('table.import')}>
                  <Upload size={13} /> {t('table.import')}
                </TbBtn>
              )}
              {/* Workbook export — visible when ``screen.export`` is configured. Fires
                  ``POST /api/screens/{app}/{id}/export``; the backend streams a single
                  .xlsx or a .zip of several. The download uses the Content-Disposition
                  filename, so the browser writes the file the operator expects. */}
              {screen?.export && (
                <TbBtn
                  onClick={() => { void runWorkbookExport() }}
                  disabled={exportBusy}
                  title={t('table.exportTip')}
                >
                  <FileSpreadsheet size={13} /> {exportBusy ? t('table.exporting') : t('table.exportWorkbooks')}
                </TbBtn>
              )}
              {/* Screen-level action buttons (v1 NOMAJDE "Create Role" / "Reset Password" / etc.).
                  Always rendered when present — even on read-only screens — since the user may
                  want to fire side-effect workflows independent of the table edit flow. */}
              {screenActions.map((a) => (
                <TbBtn
                  key={a.id}
                  onClick={() => { void runScreenAction(a) }}
                  disabled={actionBusy != null}
                  title={a.id}
                >
                  <Zap size={13} /> {a.label || a.id}{actionBusy === a.id ? ' …' : ''}
                </TbBtn>
              ))}
            </>
          ) : (
            <>
              <TbBtn $tone="primary" onClick={save} disabled={saving || dirtyCount === 0} title={t('common.save')}>
                <Check size={13} /> {t('common.save')}{dirtyCount ? ` (${dirtyCount})` : ''}
              </TbBtn>
              <TbBtn onClick={resetEdit} disabled={saving} title={t('common.cancel')}>
                <X size={13} /> {t('common.cancel')}
              </TbBtn>
              {canInsert && (
                <TbBtn onClick={addRow} disabled={saving} title={t('table.addRow')}>
                  <Plus size={13} /> {t('table.addRow')}
                </TbBtn>
              )}
              {canImport && (
                <TbBtn onClick={() => fileRef.current?.click()} disabled={saving} title={t('table.import')}>
                  <Upload size={13} /> {t('table.import')}
                </TbBtn>
              )}
              <TbBtn onClick={copySelected} disabled={saving || selected.size === 0} title={t('table.copyRows')}>
                <Copy size={13} /> {t('table.copyRows')}{selected.size ? ` (${selected.size})` : ''}
              </TbBtn>
              {canInsert && (
                <TbBtn onClick={pasteRows} disabled={saving || clipboard.length === 0} title={t('table.pasteRows')}>
                  <ClipboardPaste size={13} /> {t('table.pasteRows')}{clipboard.length ? ` (${clipboard.length})` : ''}
                </TbBtn>
              )}
              <TbBtn onClick={deleteSelected} disabled={saving || selected.size === 0} title={t('table.deleteSelected')}>
                <Trash2 size={13} /> {t('table.deleteSelected')}{selected.size ? ` (${selected.size})` : ''}
              </TbBtn>
            </>
          )
        }
      />
      {/* Screen-action feedback — a thin dismissible banner that surfaces the latest action's
          outcome (success message for run_query / refresh; the explicit text for notify; the
          error message on failure). Sits between the grid and the dialog mount so it's visible
          without crowding the toolbar. */}
      {actionStatus && (
        <Banner $tone={actionStatus.tone}>
          <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{ flex: 1 }}>{actionStatus.message}</span>
            <button
              type="button"
              onClick={() => setActionStatus(null)}
              style={{ background: 'transparent', border: 'none', cursor: 'pointer', color: 'inherit', padding: 0, display: 'inline-flex' }}
              aria-label={t('common.cancel')}
            >
              <X size={12} />
            </button>
          </span>
        </Banner>
      )}
      {/* Mount the dialog only when needed — keeps lookups from firing on screens without a form. */}
      {hasDialog && screen && dlgOpen && (
        <ScreenDialog
          open={dlgOpen}
          nested={nestedDialog}
          mode={dlgMode}
          screen={screen}
          columns={result.columns}
          row={dlgRow}
          connector={connector}
          keyColumns={keyColumns}
          saveContext={saveContext}
          onClose={() => setDlgOpen(false)}
          // refresh only: the form closes itself on success (onClose) and stays open on a failed hook
          onSaved={() => onSaved?.()}
        />
      )}
      {/* Proxy row-click → sibling-screen dialog (v1's "Display Properties" promotion). Renders
          a ScreenDialog backed by the *target* screen's catalog + the bind-fetched row. While
          the GETs are in flight we keep the dialog mounted (it'll be empty briefly); on error,
          a small overlay banner explains the failure. ``nested`` styles the modal smaller so
          it visually sits "on top" of the parent screen's TableView. */}
      {proxyOpen && !proxyLoading && !proxyError && proxyScreen && (
        <ScreenDialog
          open
          nested
          mode={proxyMode}
          screen={proxyScreen}
          columns={proxyColumns}
          row={proxyRow}
          connector={proxyScreen.connector || connector}
          // Phase 9 record lock: the proxy dialog's lock identity comes from the
          // *target* screen's key_columns (the screen whose dialog we're actually
          // showing), not the parent screen. Without this prop the lock effect
          // builds a null payload and no lock is acquired.
          keyColumns={proxyScreen.key_columns}
          onClose={() => { setProxyOpen(false); setProxyScreen(null) }}
          onSaved={() => onSaved?.()}
        />
      )}
      {proxyOpen && proxyError && (
        <ErrorDetails message={proxyError} />
      )}
      {/* The action prompt — at the page level, above the row menu and the toolbar. */}
      {promptDialog}
      {rowMenuPopup}
      {importOpen && (
        <ImportDialog
          parseFile={parseImportFile}
          validateRow={validateImportRow}
          keyColumns={[...new Set([...result.columns.filter((c) => c.key).map((c) => c.name), ...(keyColumns ?? [])])]}
          connector={connector}
          insertQuery={insertQuery}
          updateQuery={updateQuery}
          screenApp={screen?.app}
          screenId={screen?.id}
          onClose={() => setImportOpen(false)}
          onCommitted={() => { setImportOpen(false); onSaved?.() }}
        />
      )}
    </>
  )
}

export default ResultTable
