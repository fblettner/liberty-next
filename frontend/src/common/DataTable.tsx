// Generic data grid on TanStack Table v8 — adapted from nomaubl's DataTable, trimmed to
// client-side mode (the data is already in memory). Features: a global search box (searches
// every column — see `getColumnCanGlobalFilter` below); a per-column filter row whose control
// adapts to the column's type (text/number/date with an operator, boolean/enum as a select —
// see DataTableFilter); multi-column sort; row grouping (expand/collapse); a column hide/reorder
// menu; columns sized by the browser to their content (`table-layout: auto`) until the user drags a header's
// right border — then every visible column keeps the width it has on screen (see "column resize" below);
// CSV / Excel export; page-size + page navigation; and localStorage persistence of column
// visibility + order keyed by `tableId`. Theme-driven throughout.
//
// **Row virtualization (always-on)** — via `@tanstack/react-virtual` against the scroll
// container (TableScroll). Only the visible rows + a small overscan window are mounted to the
// DOM; off-screen rows are replaced by top + bottom spacer ``<tr>``s that hold the scroll
// extent. Row heights are auto-measured (`measureElement`) so an edit-mode row that grows
// taller or a group header doesn't break the layout. Columns stay browser-sized
// (``table-layout: auto``) — there's some practical column jitter on extreme scrolls when the
// visible window's content widths shift, accepted as the price of always-on virtualization
// (the alternative is locking widths via colgroup which makes drag-reorder + content-fit
// worse). Threshold = always — there's no behavioural cliff between small and large grids;
// virtualization has no cost when there are only 25 rows on screen.
import { Fragment, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import * as XLSX from 'xlsx'
import { useTable, flexRender } from '@tanstack/react-table'
import { gridFeatures } from '../services/gridFeatures'
import type {
  ColumnDef, ColumnFiltersState, ColumnOrderState, ExpandedState, GroupingState, SortingState, VisibilityState,
} from '../types/table'
import { useVirtualizer } from '@tanstack/react-virtual'
import styled from '@emotion/styled'
import { useBranding } from '../branding/BrandingContext'
import { useTranslation } from 'react-i18next'
import {
  ArrowUp, ArrowDown, ChevronsUpDown, Search, Filter, FilterX, Columns3, Group, Download, FileText,
  Table as TableIcon, ChevronDown, ChevronRight, ChevronLeft, ChevronsLeft, ChevronsRight, Check,
  LayoutGrid, Trash2, MoreHorizontal, MoreVertical, CornerDownRight, ChevronUp,
} from 'lucide-react'
import { colors, radius, fontSize, fonts, shadow, media } from '../theme'
import { ColumnFilterControl, type FilterMeta } from './DataTableFilter'
import { SearchSelect } from './SearchSelect'
import { QuietChromeContext } from './quietChrome'
import { Segmented, Segment } from './Segmented'
import {
  listGridViews, saveGridView, deleteGridView, sharedToGridView,
  loadLastView, saveLastView,
  type GridView, type NamedGridView, type SharedGridView, type ViewRef,
} from '../services/gridViews'
import { Overlay, Modal, ModalHeader, ModalBody, ModalFooter } from './Modal'
import { Button } from './Button'
import { Input } from './Input'
import { useViewport } from './useViewport'
import { pageWindow } from '../services/pager'

// "All" (Number.MAX_SAFE_INTEGER) renders every loaded row in one virtualised page — the
// pagination chrome collapses into a single page. Useful for screens with high ``max_rows``
// where the operator wants to scroll through the whole result without paging.
const PAGE_SIZE_ALL = Number.MAX_SAFE_INTEGER
const PAGE_SIZE_OPTIONS: number[] = [25, 50, 100, 200, 500, 1000, PAGE_SIZE_ALL]
// rows paged by the server: the page received is drawn whole (one stable object: no re-render loop)
const WHOLE_PAGE = { pageIndex: 0, pageSize: PAGE_SIZE_ALL }
const keepPagination = () => { /* the server pages: the grid's own pagination never moves */ }

export interface DataTableProps<T extends object> {
  columns: ColumnDef<T, unknown>[]
  data: T[]
  /** A stable, app-scoped id (e.g. `screen:<app>:<id>`) → the persistence key for the user's
   *  saved grid views (DB) and the device's last-opened-view pointer (localStorage). */
  tableId?: string
  /** Shared, read-only grid views from the screen config, offered in the view picker alongside
   *  the user's own. One may be the default (applied on open unless the device remembers a
   *  last-opened view). */
  sharedViews?: SharedGridView[]
  /** The shared views offered as a switch at the left of the toolbar, one click each (a screen's `views_switch`):
   *  for views that are ways of reading the list (Events / By invoice). The Views menu stays. */
  viewsSwitch?: boolean
  /** Extra controls rendered at the left of the toolbar (e.g. an Edit toggle). */
  toolbar?: React.ReactNode
  /** Controls rendered immediately to the right of the search box (e.g. a Run button). */
  toolbarAfterSearch?: React.ReactNode
  /** Controls rendered at the far right, just before the Filters/Columns/Export group (e.g. a Max-rows input). */
  toolbarRight?: React.ReactNode
  /** Extra controls rendered at the very end of the toolbar, after Export (e.g. where the rows are loaded from). */
  toolbarEnd?: React.ReactNode
  /** No Export in the toolbar: the page gives its own (in `toolbarEnd`). */
  noExport?: boolean
  exportFilename?: string
  initialPageSize?: number
  /** Columns hidden by default (e.g. from a `hidden` display hint) — a saved choice still wins. */
  initialColumnVisibility?: VisibilityState
  /** Default tanstack-table grouping — column id(s) the grid groups by on first mount. The
   *  operator can still ungroup / regroup from the Group control; this only seeds initial
   *  state. Empty / undefined = no default grouping (flat rows). */
  initialGrouping?: GroupingState
  /** Per-row CSS class on the `<tr>` — e.g. `dt-row-new` / `dt-row-deleted` to tint edited rows. */
  rowClassName?: (row: T) => string | undefined
  /** When provided, clicking a (non-grouped) row's body fires this. Clicks on interactive cell
   *  children (links, buttons, inputs) still take precedence — the handler bails when the click
   *  target lives inside such a control, so the user can copy text and use cell widgets normally.
   *  The TableView wires this to "open the screen dialog on the clicked row" when a dialog exists. */
  onRowClick?: (row: T, ordered?: T[]) => void
  /** When provided, right-clicking a (non-grouped) row fires this — the consumer typically opens
   *  a positioned overlay menu at the click coords (the TableView wires this to ``Screen.row_menu``,
   *  the slice-4 ``Action`` chain bound to each row). ``event.preventDefault()`` is called for you
   *  so the browser's native context menu doesn't appear; we don't suppress it on the table chrome
   *  itself, so headers / pagination still get their native menu. */
  onRowContextMenu?: (row: T, event: React.MouseEvent<HTMLElement>) => void
  /** A visible way into the row's actions: a quiet handle in a leading cell (the first column, so
   *  it stays in view on a wide table). ``icon`` "menu" opens the row menu (the right-click's),
   *  "drill" means the handle fires one action directly; ``title`` is its tooltip. */
  rowMenuButton?: { icon: 'menu' | 'drill'; title: string; onClick: (row: T, event: React.MouseEvent<HTMLElement>) => void }
  /** the row's actions that have an icon: one click each, in the bar a hovered row shows at the visible right edge,
   *  before the menu button (``offered``: on this row or not) */
  rowQuickActions?: { id: string; icon: React.ReactNode; title: string; offered?: (row: T) => boolean; onClick: (row: T, event: React.MouseEvent<HTMLElement>) => void }[]
  /** Master/detail: when provided, every row gets a leading chevron and expanding it renders
   *  `renderDetail(row)` in a full-width row beneath. Generic — the consumer owns the detail
   *  content (e.g. a lazily-fetched nested grid). Rows are rendered non-virtualized in this mode
   *  (detail panels have variable height), so it's for bounded result sets like aggregate summaries. */
  renderDetail?: (row: T) => React.ReactNode
  /** Draw the rows yourself instead of the grid (a screen's rows view): handed the rows searched, filtered and sorted by
   *  the toolbar, every one of them (no pager); the toolbar stays. */
  renderRows?: (rows: T[]) => React.ReactNode
  /** Hide the toolbar row (search + Views/Filters/Group/Columns/Export). For an embedded grid —
   *  e.g. a summary's expanded detail panel — where that chrome is noise (search via the main
   *  table view instead). Pagination + the grid itself still render. */
  chromeless?: boolean
  /** Lazy master/detail rendered as native sub-rows (same columns, same row height — looks like
   *  TanStack grouping). Parent rows show a chevron + count badge; expanding calls `onRowExpand`
   *  to fetch children, which appear as indented rows once `getSubRows` returns them. */
  getSubRows?: (row: T) => T[] | undefined
  onRowExpand?: (row: T) => void
  /** Count badge shown on a lazy parent before its children load (e.g. a server COUNT(*)). */
  subRowCount?: (row: T) => number | undefined
  /** When provided, a paste (Ctrl+V) over the grid — while NOT focused in a cell input — parses the
   *  clipboard's TSV (an Excel copy) into rows keyed by VISIBLE column id and fires this. Mapping uses
   *  the table's own visible leaf columns (the exact set + order the export emits), by HEADER when the
   *  first pasted row matches column headers, else by POSITION — so it can't drift from what's shown.
   *  The consumer (TableView) turns the rows into new bulk-edit rows. */
  onPasteRows?: (rows: Record<string, unknown>[]) => void
  /** Rows paged by the SERVER: `data` is one page of `total` rows. The pager then shows the server's
   *  page and asks for another one; every loaded row is drawn, and the search, the filters, the sort
   *  and the grouping act on the page in view. */
  serverPaging?: { page: number; pageSize: number; total: number; onPage: (page: number) => void }
  /** Told each time the grid's sort changes (a header click, a saved view applied): for a source that sorts
   *  itself and returned only its first rows — the consumer asks it again in that order. The grid still
   *  sorts what it holds. */
  onSort?: (sorting: { id: string; desc: boolean }[]) => void
  /** What the owner keeps WITH a saved view beside the grid's layout (a screen: its period, its choices at the top,
   *  its filters): read when a view is saved, handed back when one is applied. */
  viewExtra?: () => Record<string, unknown> | undefined
  onViewExtra?: (extra: Record<string, unknown>) => void
}

// One-time cleanup of the obsolete `dt-*` localStorage layout (the pre-DB grid state). Grid
// views now live in the DB (shared in the screen config, named per-user rows) + a last-opened
// pointer; the old key is just dropped, not migrated, so it can't resurface as a phantom view.
function dropLegacyGrid(id: string): void {
  try { localStorage.removeItem(`dt-${id}`) } catch { /* storage disabled — nothing to drop */ }
}

// ── styled ──────────────────────────────────────────────────────────────────
// The DataTable fills its parent vertically — toolbar stays put at the top, the data rows scroll
// inside `TableScroll` below it. The parent (TableView's Stack) must be a flex column with
// `flex: 1; min-height: 0` for the chain to work.
const Wrap = styled.div`display: flex; flex-direction: column; min-height: 0; flex: 1;`
const ToolbarRow = styled.div`display: flex; align-items: center; gap: 8px; margin-bottom: 10px; flex-wrap: wrap;`
const Spacer = styled.div`flex: 1; min-width: 4px;`
const ActionGroup = styled.div`
  display: flex; gap: 4px; align-items: center; flex-shrink: 0;
  ${media.tablet} { flex-shrink: 1; flex-wrap: wrap; }
`
const SearchBox = styled.div`
  display: flex; align-items: center; gap: 6px; height: 28px; padding: 0 8px;
  border: 1px solid ${colors.border}; border-radius: ${radius.md}; background: ${colors.bg.input};
  color: ${colors.text.muted}; min-width: 240px; max-width: 360px;
  & input {
    border: none; background: transparent; outline: none; min-width: 0; flex: 1;
    color: ${colors.text.primary}; font-size: ${fontSize.sm}; font-family: ${fonts.sans};
    &::placeholder { color: ${colors.text.muted}; }
  }
  &:focus-within { border-color: ${colors.blue.border}; }
  /* Phone-width window: the search takes what the row leaves, down to a few characters. */
  ${media.tablet} { min-width: 0; max-width: none; flex: 1 1 140px; }
`
const CtrlBtn = styled.button<{ $active?: boolean }>`
  display: inline-flex; align-items: center; gap: 5px; height: 28px; padding: 0 10px;
  border-radius: ${radius.md};
  border: 1px solid ${({ $active }) => ($active ? colors.blue.border : colors.border)};
  background: ${({ $active }) => ($active ? colors.blue.bg : colors.bg.input)};
  color: ${({ $active }) => ($active ? colors.blue.main : colors.text.secondary)};
  font-size: ${fontSize.sm}; font-family: ${fonts.sans}; cursor: pointer; white-space: nowrap;
  transition: background 0.15s, color 0.15s, border-color 0.15s;
  &:hover { background: var(--hover-subtle); color: ${colors.text.primary}; }
  &:disabled { opacity: 0.4; cursor: default; }
`
const MenuWrap = styled.div`position: relative;`
// Portaled to ``document.body`` with ``position: fixed`` (coords from the trigger) so the menu
// escapes any ancestor ``overflow`` — without this a Columns / Group / Export menu opened from a
// table inside a *non-maximised* dialog is clipped by the dialog body (visible only when the dialog
// is full-screen). Same pattern as ``SearchSelect``'s dropdown. ``max-height`` is set inline from
// the live space below/above the trigger so the inner list scrolls instead of running off-screen.
const FloatingMenu = styled.div`
  position: fixed; z-index: 1000;
  background: ${colors.bg.dropdown}; border: 1px solid ${colors.border}; border-radius: ${radius.lg};
  padding: 6px; box-shadow: ${shadow.lg}; overflow-y: auto; scrollbar-width: thin;
`

/** A dropdown that renders into ``document.body`` anchored to ``anchorRef``'s trigger, right-aligned
 *  to it, flipping above when there isn't room below, and capping its own height to the available
 *  viewport space. Closes on outside-click (ignoring the anchor, whose own onClick toggles), Escape,
 *  and follows the trigger on scroll/resize. */
function MenuPortal({
  open, anchorRef, onClose, minWidth, children,
}: {
  open: boolean
  anchorRef: React.RefObject<HTMLElement | null>
  onClose: () => void
  minWidth: number
  children: React.ReactNode
}) {
  const panelRef = useRef<HTMLDivElement>(null)
  const [pos, setPos] = useState<{ top?: number; bottom?: number; right: number; maxHeight: number } | null>(null)
  useEffect(() => {
    if (!open) { setPos(null); return }
    const compute = () => {
      const el = anchorRef.current
      if (!el) return
      const r = el.getBoundingClientRect()
      const vw = window.innerWidth
      const vh = window.innerHeight
      const GAP = 4
      const MIN = 160
      const MAX = Math.round(vh * 0.6)
      const spaceBelow = vh - r.bottom - GAP
      const spaceAbove = r.top - GAP
      const flipUp = spaceBelow < MIN && spaceAbove > spaceBelow
      const right = Math.max(GAP, vw - r.right)
      // Anchor the edge that stays put (top for below, bottom for above) so we don't need the
      // panel's own height to position it; ``maxHeight`` caps the scroll either way.
      setPos(flipUp
        ? { bottom: vh - r.top + GAP, right, maxHeight: Math.min(MAX, Math.max(MIN, spaceAbove)) }
        : { top: r.bottom + GAP, right, maxHeight: Math.min(MAX, Math.max(MIN, spaceBelow)) })
    }
    compute()
    const onDoc = (e: MouseEvent) => {
      const inAnchor = anchorRef.current?.contains(e.target as Node)
      const inPanel = panelRef.current?.contains(e.target as Node)
      if (!inAnchor && !inPanel) onClose()
    }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('mousedown', onDoc)
    document.addEventListener('keydown', onKey)
    window.addEventListener('resize', compute)
    window.addEventListener('scroll', compute, true)
    return () => {
      document.removeEventListener('mousedown', onDoc)
      document.removeEventListener('keydown', onKey)
      window.removeEventListener('resize', compute)
      window.removeEventListener('scroll', compute, true)
    }
  }, [open, anchorRef, onClose])
  if (!open || !pos) return null
  return createPortal(
    <FloatingMenu ref={panelRef} style={{ ...pos, minWidth }}>{children}</FloatingMenu>,
    document.body,
  )
}
const DropdownItem = styled.button`
  display: flex; align-items: center; gap: 8px; width: 100%; padding: 6px 8px;
  border: none; background: transparent; border-radius: ${radius.md};
  color: ${colors.text.secondary}; font-size: ${fontSize.sm}; font-family: ${fonts.sans};
  cursor: pointer; text-align: left;
  &:hover { background: var(--hover-subtle); color: ${colors.text.primary}; }
`
const ColRow = styled.div`
  display: flex; align-items: center; gap: 6px; padding: 4px 8px; border-radius: ${radius.md};
  color: ${colors.text.secondary}; font-size: ${fontSize.sm}; font-family: ${fonts.sans}; user-select: none;
`
const ColLabel = styled.span`flex: 1; cursor: pointer; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; &:hover { color: ${colors.text.primary}; }`
const ArrowBtn = styled.button`
  display: flex; align-items: center; justify-content: center; width: 16px; height: 16px;
  border-radius: 3px; border: 1px solid ${colors.border}; background: transparent; color: ${colors.text.muted};
  cursor: pointer; padding: 0; flex-shrink: 0;
  &:hover:not(:disabled) { background: var(--hover-subtle); color: ${colors.text.primary}; }
  &:disabled { opacity: 0.25; cursor: default; }
`
const CheckBox = styled.span<{ $on: boolean }>`
  width: 14px; height: 14px; flex-shrink: 0; border-radius: 3px;
  border: 1.5px solid ${({ $on }) => ($on ? colors.blue.main : colors.border)};
  background: ${({ $on }) => ($on ? colors.blue.main : 'transparent')};
  display: flex; align-items: center; justify-content: center; cursor: pointer; color: #fff;
  transition: background 0.12s, border-color 0.12s;
`
const MenuTitle = styled.div`padding: 4px 8px 6px; font-size: ${fontSize.micro}; font-weight: 700; text-transform: uppercase; letter-spacing: 0.07em; color: ${colors.text.muted};`
// Sub-heading inside the view picker — separates the "Shared" / "My views" groups.
const MenuSub = styled.div<{ $first?: boolean }>`
  padding: 6px 8px 2px; font-size: ${fontSize.micro}; font-weight: 700; text-transform: uppercase;
  letter-spacing: 0.06em; color: ${colors.text.muted};
  ${({ $first }) => ($first ? '' : `margin-top: 2px; border-top: 1px solid ${colors.border};`)}
`
const IconBtn = styled.button`
  display: flex; align-items: center; justify-content: center; width: 20px; height: 20px; flex-shrink: 0;
  border: none; background: transparent; color: ${colors.text.muted}; cursor: pointer; border-radius: 3px; padding: 0;
  &:hover { background: var(--hover-subtle); color: ${colors.red.main}; }
`
const MenuHead = styled.div`display: flex; align-items: center; gap: 6px; padding: 0 2px 2px; border-bottom: 1px solid ${colors.border}; margin-bottom: 4px;`
const MiniLink = styled.button`
  border: none; background: transparent; color: ${colors.blue.main}; font-size: ${fontSize.micro}; font-family: ${fonts.sans};
  cursor: pointer; padding: 2px 4px; border-radius: 3px; text-transform: uppercase; letter-spacing: 0.05em;
  &:hover { background: var(--hover-subtle); }
`
// Cap at the space the table actually has below the page chrome (header + the run/toolbar rows +
// the result-meta line + the pager) — `100dvh - ~14rem` — so a result that fits doesn't get a
// (clipped) inner scrollbar, and a bigger one scrolls inside the box with its last row fully visible.
// The data rows scroll *inside* the TanStack table — `flex: 1; min-height: 0` fills the
// vertical space Wrap leaves after the ToolbarRow, and `overflow: auto` gives the rows their
// own scrollbar so the filter panel, search row, etc. above the table stay fixed regardless
// of how many rows-per-page the user picks. `<thead>` rows are `position: sticky; top: 0`
// inside this box, so the column headers stay visible while the body scrolls.
// what holds the rows a caller draws itself (renderRows): it scrolls, the toolbar stays above
const RowsArea = styled.div`flex: 1; min-height: 0; overflow: auto; display: flex; flex-direction: column; gap: 12px;`

const TableScroll = styled.div<{ $keepRoom?: boolean }>`
  flex: 1; min-height: 0; overflow: auto;
  border: 1px solid ${colors.border}; border-radius: ${radius.lg}; scrollbar-width: thin;
  /* Phone-width window: the filters, the toolbar and the pager above and below can take most of a
     short screen — the list keeps a few cards' height and the page scrolls instead. */
  ${({ $keepRoom }) => ($keepRoom ? `${media.tablet} { min-height: 260px; }` : '')}
`
// `table-layout: auto` (the default): the browser sizes columns to their content — the best fit in
// practice. Column resizing (as in nomaubl): a column is resized by dragging its header's right border; the
// FIRST resize freezes every visible column at the width it has on screen, so the content-fit layout is the
// starting point (not an equal share), and only then does the table switch to `table-layout: fixed` with a
// <colgroup> — the reason resizing was dropped in May 2026 (fixed widths from the start, a handle that started
// the header's drag-reorder) is gone. "Reset widths" (Columns menu) goes back to content-fit.
const Table = styled.table`
  border-collapse: collapse; width: 100%; font-size: ${fontSize.sm}; font-family: ${fonts.mono};
  /* Phone-width window: each row becomes a card, one "label  value" line per visible column (the
     label is the column's header, from data-label; an empty value gives no line). The header row is
     not shown: sorting and the header filters are wide-window gestures — search, views, grouping
     and columns stay in the toolbar. !important where an inline style sizes the table or a cell. */
  ${media.tablet} {
    display: block; width: 100% !important; min-width: 0 !important;
    & colgroup { display: none; }
    & thead { display: none; }
    & tbody { display: block; }
    /* a card: its heading on the first line (the row's button, then the title columns), then a line per column */
    & tbody tr { display: flex; flex-wrap: wrap; align-items: baseline; column-gap: 8px; padding: 8px 12px; }
    & tbody tr:not(:last-child) { border-bottom: 1px solid ${colors.border}; }
    /* the virtualizer's spacer rows keep the exact height it gives them */
    & tbody tr[aria-hidden='true'] { display: block; padding: 0; border: none; }
    & tbody td {
      flex: 1 0 100%;
      display: flex; align-items: baseline; justify-content: space-between; gap: 12px;
      width: auto !important; min-width: 0 !important; max-width: none !important;
      padding: 3px 0 !important; border-bottom: none !important;
      text-align: right !important; white-space: normal; overflow: visible; overflow-wrap: anywhere;
    }
    & tbody td[data-label]::before {
      content: attr(data-label); flex: 0 0 38%; text-align: left;
      font-family: ${fonts.sans}; font-size: ${fontSize.micro}; font-weight: 700;
      letter-spacing: 0.06em; text-transform: uppercase; color: ${colors.text.muted};
    }
    /* the value — or, in edit mode, its input — takes the rest of the line */
    & tbody td[data-label] > * { min-width: 0; }
    /* … as tall as the pickers next to it: a finger's target */
    & tbody td[data-label] > input:not([type='checkbox']) { flex: 1 1 0; text-align: start; min-height: 30px; }
    /* no label: a group's heading, the selection box, the row's menu — they start the heading line */
    & tbody td:not([data-label]) { flex: 0 0 auto; justify-content: flex-start; text-align: left !important; }
    /* the heading: the title columns side by side, no label, the value larger */
    & tbody td[data-card='title'] {
      flex: 0 1 auto; justify-content: flex-start; text-align: left !important;
      font-family: ${fonts.sans}; font-size: ${fontSize.md}; font-weight: 600; color: ${colors.text.primary};
    }
    & tbody td[data-card='title']::before { content: none; }
    & tbody td[data-card='title'] + td:not([data-card='title']) { margin-top: 2px; }
    /* a column kept out of the card: never shown (hide), or shown once the card is opened (more) */
    & tbody td[data-card='hide'], & tbody td[data-card='more'] { display: none; }
    /* the "+N" that opens the rest of the card */
    & tbody td[data-card='toggle'] { flex: 1 0 100%; justify-content: flex-end; padding-top: 4px !important; }
    /* the row's tools: back at the start of the card's heading, the menu always there, the quick actions left out */
    & tbody td.dt-tools { order: -1; position: static; width: auto !important; max-width: none !important; }
    & tbody td.dt-tools > div { position: static; transform: none; opacity: 1; pointer-events: auto; background: none; padding: 0; }
    & tbody td.dt-tools .dt-quick { display: none; }
    /* a cell spanning the table (no result, a row's detail panel) is a plain block */
    & tbody td[colspan] { display: block; flex: 1 0 100%; }
    & tbody td:empty { display: none; }
    /* a value-less line: the grid's cells wrap their text in a span, empty for a null or a blank */
    & tbody td[data-label]:has(> span:only-child:empty) { display: none; }
  }
`
// The height the virtualizer assumes for a row before measuring it: a table line, or — as a card
// on a phone-width window — a line per visible column plus the card's padding and border.
const ROW_H = 26
// A card shows its heading and this many lines; the other columns open with "+N" (a column says
// otherwise with its ``card`` hint).
const CARD_LINES = 4
const CARD_LINE_H = 26
const CARD_PAD_H = 17
// ``STICKY_BG`` composites the (light-theme-translucent) dropdown tint over the opaque base, so a
// sticky header / filter cell is FULLY opaque — a translucent sticky cell lets the scrolling data
// rows bleed through (most visible in light mode, where ``--bg-dropdown`` is only 95% opaque).
const STICKY_BG = `linear-gradient(${colors.bg.dropdown}, ${colors.bg.dropdown}), ${colors.bg.base}`
const Th = styled.th<{ $sortable?: boolean; $dropTarget?: boolean }>`
  text-align: left; padding: 8px 18px 8px 12px; position: sticky; top: 0; z-index: 2;
  background: ${STICKY_BG}; border-bottom: 1px solid ${colors.border};
  border-left: 2px solid ${({ $dropTarget }) => ($dropTarget ? colors.blue.main : 'transparent')};
  font-size: ${fontSize.micro}; font-weight: 700; letter-spacing: 0.07em; text-transform: uppercase;
  color: ${colors.text.muted}; white-space: nowrap; user-select: none;
  cursor: ${({ $sortable }) => ($sortable ? 'pointer' : 'default')};
  ${({ $sortable }) => $sortable && `&:hover { color: ${colors.text.secondary}; }`}
`
const ThInner = styled.div<{ $align?: FilterMeta['align']; $clip?: boolean }>`
  display: flex; align-items: center; gap: 4px;
  ${({ $clip }) => ($clip ? 'overflow: hidden;' : '')}
  justify-content: ${({ $align }) => ($align === 'right' ? 'flex-end' : $align === 'center' ? 'center' : 'flex-start')};
`
// Column resize: the handle on a header's right border, and the dashed line that shows where the border will land
// while dragging (the width applies on release).
const ResizeHandle = styled.span`
  position: absolute; top: 0; right: 0; bottom: 0; width: 8px; z-index: 3; cursor: col-resize;
  &::after { content: ''; position: absolute; top: 6px; bottom: 6px; right: 0; width: 1px; background: ${colors.border}; }
  &:hover::after { background: ${colors.blue.main}; width: 2px; }
`
const ResizeGuide = styled.div`
  position: fixed; top: 0; width: 0; border-left: 1px dashed ${colors.blue.main}; z-index: 1000; pointer-events: none; display: none;
`
// the narrowest a column can be dragged to, and the width of a column shown after the widths were frozen
const MIN_COL_W = 60
const FALLBACK_COL_W = 140
// a column's code beside its heading: as typed, not in capitals, quieter than the heading
const HeadNote = styled.span`font-family: ${fonts.mono}; font-weight: 400; text-transform: none; letter-spacing: 0; opacity: 0.8;`
const SortMark = styled.span<{ $active: boolean }>`display: inline-flex; align-items: center; opacity: ${({ $active }) => ($active ? 1 : 0.3)}; color: ${({ $active }) => ($active ? colors.blue.main : 'inherit')};`
const SortIx = styled.sup`font-size: 8px; color: ${colors.blue.main}; margin-left: 1px;`
const GroupBadge = styled.span`display: inline-flex; align-items: center; color: ${colors.blue.main};`
// Filter row sits ABOVE the header row, both ``position: sticky`` so the filters stay on screen
// while the body scrolls (before, the filter row scrolled out of view under the sticky header).
// ``z-index: 3`` keeps it above the header (z-index 2) at the corners.
// Background MUST be opaque (see ``STICKY_BG``) — a sticky row with a see-through background lets
// the scrolling data rows bleed through it.
const FilterTh = styled.th`padding: 4px 8px; background: ${STICKY_BG}; border-bottom: 1px solid ${colors.border}; position: sticky; top: 0; z-index: 3;`
const Tr = styled.tr`
  &:hover td { background: var(--hover-subtle); }
  &:not(:last-child) td { border-bottom: 1px solid ${colors.border}; }
  &.dt-row-new td { background: ${colors.green.bg}; box-shadow: inset 3px 0 0 ${colors.green.main}; }
  &.dt-row-dirty td { background: ${colors.orange.bg}; box-shadow: inset 3px 0 0 ${colors.orange.main}; }
  &.dt-row-deleted td { background: ${colors.red.bg}; box-shadow: inset 3px 0 0 ${colors.red.main}; text-decoration: line-through; }
  /* As a card (see Table): the hover and the edit-state tint are the card's, not each line's. */
  ${media.tablet} {
    &:hover { background: var(--hover-subtle); }
    &:hover td, &.dt-row-new td, &.dt-row-dirty td, &.dt-row-deleted td { background: none; box-shadow: none; }
    &.dt-row-new { background: ${colors.green.bg}; box-shadow: inset 3px 0 0 ${colors.green.main}; }
    &.dt-row-dirty { background: ${colors.orange.bg}; box-shadow: inset 3px 0 0 ${colors.orange.main}; }
    &.dt-row-deleted { background: ${colors.red.bg}; box-shadow: inset 3px 0 0 ${colors.red.main}; }
  }
`
const GroupTr = styled.tr`
  td { background: ${colors.bg.card}; font-family: ${fonts.sans}; }
  ${media.tablet} { background: ${colors.bg.card}; }
`
const Td = styled.td<{ $wrap?: boolean }>`
  padding: 5px 12px; color: ${colors.text.secondary}; overflow: hidden;
  ${({ $wrap }) => ($wrap ? 'white-space: pre-wrap; overflow-wrap: anywhere;' : 'white-space: nowrap; text-overflow: ellipsis;')}
`
// A wrapping column with no width of its own is held to this, so its text wraps instead of
// widening the column to the longest line.
const WRAP_MAX_W = 360
const GroupCellBtn = styled.button`
  display: inline-flex; align-items: center; gap: 6px; border: none; background: none; cursor: pointer;
  color: ${colors.text.primary}; font-size: ${fontSize.sm}; font-family: ${fonts.sans}; font-weight: 600;
  & svg { color: ${colors.text.muted}; }
`
// Master/detail: leaf-row expander — same inline chevron+value layout as GroupCellBtn (so a
// row's value-diff chevron matches the group chevron), but normal weight (it's a data row, not
// a group header). The full-width detail panel renders beneath in DetailTr.
const RowExpandBtn = styled.button`
  display: inline-flex; align-items: center; gap: 6px; border: none; background: none; cursor: pointer;
  color: ${colors.text.secondary}; font-size: ${fontSize.sm}; font-family: ${fonts.sans}; padding: 0; text-align: left;
  & svg { color: ${colors.text.muted}; flex-shrink: 0; }
`
// its own cell only (`> td`): a grid or a table inside the detail keeps its cells' padding
const DetailTr = styled.tr` & > td { background: ${colors.bg.card}; padding: 0; } `
// The "+N" of a row drawn as a card (phone width): opens the rest of its lines.
const CardMoreBtn = styled.button`
  display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border: 1px solid ${colors.border};
  border-radius: 999px; background: ${colors.bg.input}; color: ${colors.text.muted}; cursor: pointer;
  font-family: ${fonts.sans}; font-size: ${fontSize.micro};
  &:hover { color: ${colors.blue.main}; border-color: ${colors.blue.border}; }
`
// The row's tools: a cell of no width at the row's start, pinned to the visible left edge of the grid (a wide grid
// scrolled sideways still shows them where the eye is); its bar — the menu, then the row's quick actions — appears on
// the hovered row, over the first cells, fading out to the right. Without hover (a touch screen) only the menu, faint.
const ToolsTd = styled.td`
  position: sticky; left: 0; width: 1px; min-width: 1px; max-width: 1px; padding: 0 !important; border-bottom-color: transparent !important;
  overflow: visible; z-index: 1; background: transparent !important;
  & > div {
    position: absolute; left: 6px; top: 50%; transform: translateY(-50%); display: flex; align-items: center; gap: 4px;
    padding: 3px 26px 3px 4px; border-radius: ${radius.md};
    background: linear-gradient(270deg, transparent 0, ${colors.bg.dropdown} 24px);
    opacity: 0; pointer-events: none; transition: opacity 0.12s;
  }
  tr:hover > & > div, tr:focus-within > & > div { opacity: 1; pointer-events: auto; }
  @media (hover: none) {
    & > div { opacity: 0.7; pointer-events: auto; background: none; padding-right: 0; }
    & .dt-quick { display: none; }
  }
`
const ToolBtn = styled.button`
  display: inline-flex; align-items: center; justify-content: center; width: 26px; height: 24px; padding: 0;
  border: 1px solid ${colors.border}; border-radius: ${radius.sm}; background: ${colors.bg.input}; cursor: pointer; color: ${colors.text.secondary};
  &:hover { background: ${colors.blue.bg}; color: ${colors.blue.main}; border-color: ${colors.blue.border}; }
  ${media.tablet} { width: 30px; height: 30px; }
`
const GroupCount = styled.span`color: ${colors.text.muted}; font-weight: 400;`
const Empty = styled.div`padding: 36px; text-align: center; color: ${colors.text.muted}; font-size: ${fontSize.base}; font-family: ${fonts.sans};`
const PaginationRow = styled.div`display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 10px 2px 0; flex-wrap: wrap;`
const PagLeft = styled.div`
  display: flex; align-items: center; gap: 10px; color: ${colors.text.muted}; font-size: ${fontSize.sm}; font-family: ${fonts.sans};
  ${media.tablet} { flex-wrap: wrap; }
`
const PageSizeBox = styled.div`display: flex; width: 104px;`
const PagRight = styled.div`display: flex; align-items: center; gap: 3px;`
const PagBtn = styled.button<{ $active?: boolean }>`
  display: inline-flex; align-items: center; justify-content: center; min-width: 28px; height: 28px; padding: 0 6px;
  border-radius: ${radius.md};
  border: 1px solid ${({ $active }) => ($active ? colors.blue.border : 'transparent')};
  background: ${({ $active }) => ($active ? colors.blue.bg : 'transparent')};
  color: ${({ $active }) => ($active ? colors.blue.main : colors.text.muted)};
  font-size: ${fontSize.sm}; font-family: ${fonts.mono}; cursor: pointer;
  transition: background 0.12s, color 0.12s, border-color 0.12s;
  &:hover:not(:disabled) { border-color: ${colors.border}; color: ${colors.text.secondary}; }
  &:disabled { opacity: 0.3; cursor: default; }
`

function pageNumbers(cur: number, total: number): (number | '…')[] {
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1)
  const out: (number | '…')[] = [1]
  if (cur > 3) out.push('…')
  for (let p = Math.max(2, cur - 1); p <= Math.min(total - 1, cur + 1); p++) out.push(p)
  if (cur < total - 2) out.push('…')
  out.push(total)
  return out
}
const colHeaderText = (col: { id: string; columnDef: { header?: unknown } }): string =>
  typeof col.columnDef.header === 'string' ? col.columnDef.header : col.id

// ── component ───────────────────────────────────────────────────────────────
export function DataTable<T extends object>({
  columns, data, tableId, sharedViews, viewsSwitch, toolbar, toolbarAfterSearch, toolbarRight, toolbarEnd, noExport, exportFilename = 'export', initialPageSize: initialPageSizeProp, initialColumnVisibility, initialGrouping, rowClassName, onRowClick, onRowContextMenu, rowMenuButton, rowQuickActions, onPasteRows, renderDetail, renderRows, chromeless, getSubRows, onRowExpand, subRowCount, serverPaging, onSort, viewExtra, onViewExtra,
}: DataTableProps<T>) {
  const { t } = useTranslation()
  // Phone-width window: the rows read as cards (the Table's media rule); what follows it here is the
  // virtualizer's row height and a toolbar that keeps to its icons.
  const { compact } = useViewport()

  // Start from the column hints' hidden flags. A saved view (shared or user) is layered on top by
  // the load effect below; this is just the base the grid shows before any view applies.
  const [columnVisibility, setColumnVisibility] = useState<VisibilityState>(() => ({ ...(initialColumnVisibility ?? {}) }))
  const [columnOrder, setColumnOrder] = useState<ColumnOrderState>([])
  const [sorting, setSorting] = useState<SortingState>([])
  const sortSaid = useRef('[]')
  useEffect(() => {
    const key = JSON.stringify(sorting)
    if (key === sortSaid.current) return
    sortSaid.current = key
    onSort?.(sorting)
  }, [sorting, onSort])
  const [columnFilters, setColumnFilters] = useState<ColumnFiltersState>([])
  const [globalFilter, setGlobalFilter] = useState('')
  // Seed grouping from the screen-level default (initialGrouping). Subsequent user changes
  // (via the Group control) replace this list; we don't re-seed on prop change so an operator
  // who ungrouped a screen and reloaded isn't yanked back to the default.
  //
  // Case-insensitive resolution against the actual tanstack column IDs (which come from the
  // raw query result — lowercase under Postgres, which folds unquoted identifiers). Operators
  // routinely declare screen column hints in UPPERCASE (``CLA_MODULE``) by convention; the
  // ``cur()`` cell reader already falls back case-insensitively for that reason. Without this
  // resolution, ``initial_group_by = ["CLA_MODULE"]`` would silently no-op (tanstack would
  // look for a column literally named ``CLA_MODULE``, find none, drop the grouping). Unknown
  // names fall through unchanged — useful if the operator types a column that only appears
  // after a query change (won't crash; just won't group until the column lands).
  const resolvedInitialGrouping = useMemo<GroupingState>(() => {
    if (!initialGrouping?.length) return []
    const colIds = new Map<string, string>()
    for (const c of columns) {
      const id = String((c as { id?: string }).id ?? (c as { accessorKey?: string }).accessorKey ?? '')
      if (id) colIds.set(id.toLowerCase(), id)
    }
    return initialGrouping.map((n) => colIds.get(n.toLowerCase()) ?? n)
  }, [initialGrouping, columns])
  const [grouping, setGrouping] = useState<GroupingState>(resolvedInitialGrouping)
  // Auto-expand all groups when a default grouping is present — operators landed on this
  // screen *because* they want the grouped view; landing on N collapsed group rows with no
  // detail is a worse first impression than the rows. true = "expand every group".
  const [expanded, setExpanded] = useState<ExpandedState>(
    resolvedInitialGrouping.length > 0 ? true : {},
  )
  // The grid's initial page size: the prop when the page passes one, else the app's default
  // ([app] default_page_size, through /api/theme); a saved view's own page size still wins.
  const { ui } = useBranding()
  const initialPageSize = initialPageSizeProp ?? ui.default_page_size
  const [pagination, setPagination] = useState({ pageIndex: 0, pageSize: initialPageSize })

  const [colOpen, setColOpen] = useState(false)
  const [groupOpen, setGroupOpen] = useState(false)
  const [exportOpen, setExportOpen] = useState(false)
  // quiet (QuietChromeContext): the grid's tools folded behind one button
  const quiet = useContext(QuietChromeContext)
  const [toolsOpen, setToolsOpen] = useState(false)
  const [exportAll, setExportAll] = useState(false)   // export every column, incl. hidden-by-default
  const [showFilters, setShowFilters] = useState(false)
  const colRef = useRef<HTMLDivElement>(null)
  const groupRef = useRef<HTMLDivElement>(null)
  const exportRef = useRef<HTMLDivElement>(null)
  const dragColRef = useRef<string | null>(null) // header drag-reorder: the column id being dragged
  const [dragOverId, setDragOverId] = useState<string | null>(null)
  // Column widths set by a resize: empty = the browser sizes the columns to their content; once a column is
  // resized, every visible column has its width here (frozen) — kept in a saved view (GridView.widths).
  const [colWidths, setColWidths] = useState<Record<string, number>>({})
  const widthsFrozen = Object.keys(colWidths).length > 0
  const tableRef = useRef<HTMLTableElement>(null)
  const guideRef = useRef<HTMLDivElement>(null)
  // true from the press on a handle until just after the release: the release is not a click on the header (a sort)
  const resizingRef = useRef(false)
  // Live height of the (sticky) filter row — drives the header row's sticky ``top`` offset so the
  // header pins directly below the filter row instead of overlapping it. 0 when filters are hidden.
  const [filterRowH, setFilterRowH] = useState(0)
  const filterRowRef = useRef<HTMLTableRowElement>(null)
  useEffect(() => {
    if (!showFilters) { setFilterRowH(0); return }
    const el = filterRowRef.current
    if (!el) return
    const update = () => setFilterRowH(el.offsetHeight)
    update()
    const ro = new ResizeObserver(update)
    ro.observe(el)
    return () => ro.disconnect()
  }, [showFilters])

  // ── saved views (grid formats) ──────────────────────────────────────────────
  // Two sources: SHARED views from the screen config (read-only, everyone sees them, one may be
  // the default), and the user's OWN named views persisted per-user in the DB. localStorage keeps
  // only a pointer to the view this device last opened — the heavy content lives in those two.
  const sharedList = useMemo<SharedGridView[]>(() => sharedViews ?? [], [sharedViews])
  const [userViews, setUserViews] = useState<NamedGridView[]>([])
  const [activeView, setActiveView] = useState<ViewRef | null>(null)
  const [viewOpen, setViewOpen] = useState(false)
  const viewRef = useRef<HTMLDivElement>(null)

  // The grid's data (non-internal) column ids in screen order — used to translate a shared
  // view's column-name list into a TanStack visibility map.
  const allDataColIds = useMemo(
    () => columns
      .filter((c) => !(c.meta as { internal?: boolean } | undefined)?.internal)
      .map((c) => String((c as { id?: string }).id ?? (c as { accessorKey?: string }).accessorKey ?? ''))
      .filter(Boolean),
    [columns],
  )

  // Apply a saved view onto the grid state. A full apply (not a merge) so switching FROM a wide
  // view TO a narrow one actually hides the extra columns; the screen's ``hidden`` defaults are
  // layered under the view's visibility.
  const onViewExtraRef = useRef(onViewExtra)
  useEffect(() => { onViewExtraRef.current = onViewExtra }, [onViewExtra])
  const viewExtraRef = useRef(viewExtra)
  useEffect(() => { viewExtraRef.current = viewExtra }, [viewExtra])
  const applyView = useCallback((v: GridView) => {
    setColWidths(v.widths ?? {})
    setColumnVisibility(v.visibility ? { ...(initialColumnVisibility ?? {}), ...v.visibility } : { ...(initialColumnVisibility ?? {}) })
    setColumnOrder(v.order ?? [])
    setSorting(v.sorting ?? [])
    setColumnFilters(v.filters ?? [])
    setGrouping(v.grouping ?? [])
    setExpanded(v.grouping?.length ? true : {})
    setPagination((p) => ({ ...p, pageIndex: 0, pageSize: typeof v.pageSize === 'number' ? v.pageSize : initialPageSize }))
    if (v.extra) onViewExtraRef.current?.(v.extra)        // the owner's own part of the view
  }, [initialColumnVisibility, initialPageSize])

  // The base/default layout — the screen's configured visibility + grouping, no sort/filters.
  const applyBase = useCallback(() => {
    setColWidths({})
    setColumnVisibility({ ...(initialColumnVisibility ?? {}) })
    setColumnOrder([])
    setSorting([])
    setColumnFilters([])
    setGrouping(resolvedInitialGrouping)
    setExpanded(resolvedInitialGrouping.length ? true : {})
    setPagination((p) => ({ ...p, pageIndex: 0, pageSize: initialPageSize }))
  }, [initialColumnVisibility, resolvedInitialGrouping, initialPageSize])

  // Resolve a view reference (shared or user) to an applicable GridView.
  const resolveView = useCallback((ref: ViewRef): GridView | null => {
    if (ref.scope === 'shared') {
      const sv = sharedList.find((s) => s.name === ref.name)
      return sv ? sharedToGridView(sv, allDataColIds) : null
    }
    const uv = userViews.find((u) => u.name === ref.name)
    return uv ? uv.payload : null
  }, [sharedList, userViews, allDataColIds])

  // Select a view (or null = the base layout): apply it, mark it active, remember it on this device.
  const selectView = useCallback((ref: ViewRef | null) => {
    setActiveView(ref)
    if (tableId) saveLastView(tableId, ref)
    if (!ref) { applyBase(); return }
    const gv = resolveView(ref)
    applyView(gv ?? {})
  }, [tableId, applyBase, resolveView, applyView])

  // Load the user's views on mount, then open on the device's last-opened view (if it still
  // exists) → the shared default → the base layout. Any obsolete ``dt-*`` localStorage layout is
  // dropped (not migrated) so it can't reappear as a phantom "My view".
  useEffect(() => {
    if (!tableId) return
    let cancelled = false
    void (async () => {
      dropLegacyGrid(tableId)
      const uv = await listGridViews(tableId)
      if (cancelled) return
      setUserViews(uv)
      const last = loadLastView(tableId)
      const stillExists = (r: ViewRef) =>
        r.scope === 'user' ? uv.some((u) => u.name === r.name) : sharedList.some((s) => s.name === r.name)
      let initial: ViewRef | null = last && stillExists(last) ? last : null
      if (!initial) {
        const def = sharedList.find((s) => s.default)
        if (def) initial = { scope: 'shared', name: def.name }
      }
      if (initial) {
        setActiveView(initial)
        const gv = initial.scope === 'user'
          ? uv.find((u) => u.name === initial!.name)?.payload ?? null
          : (() => { const sv = sharedList.find((s) => s.name === initial!.name); return sv ? sharedToGridView(sv, allDataColIds) : null })()
        if (gv) applyView(gv)
      }
    })()
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- re-run only when the table identity changes
  }, [tableId])

  // The full current presentation as a GridView payload — what both Save and Save as… persist.
  const currentView = useCallback((): GridView => ({
    visibility: columnVisibility, order: columnOrder, sorting,
    filters: columnFilters, grouping, pageSize: pagination.pageSize,
    ...(widthsFrozen ? { widths: colWidths } : {}),
    ...(viewExtraRef.current?.() ? { extra: viewExtraRef.current() } : {}),
  }), [columnVisibility, columnOrder, sorting, columnFilters, grouping, pagination.pageSize, widthsFrozen, colWidths])

  // "Save as…" — persist the current presentation under a (new or existing) name. The naming
  // modal prefills with the active user view's name.
  const [saveModalOpen, setSaveModalOpen] = useState(false)
  const [saveName, setSaveName] = useState('')
  const [savingView, setSavingView] = useState(false)
  const openSaveModal = useCallback(() => {
    setSaveName(activeView?.scope === 'user' ? activeView.name : '')
    setSaveModalOpen(true)
  }, [activeView])
  const confirmSaveView = useCallback(async () => {
    const name = saveName.trim()
    if (!tableId || !name) return
    setSavingView(true)
    try {
      await saveGridView(tableId, name, currentView())
      const uv = await listGridViews(tableId)
      setUserViews(uv)
      const ref: ViewRef = { scope: 'user', name }
      setActiveView(ref); saveLastView(tableId, ref)
      setSaveModalOpen(false)
    } finally { setSavingView(false) }
  }, [tableId, saveName, currentView])

  // "Save" — overwrite the active USER view in place (no modal). Shown only when the active view
  // is one of the user's own; shared views are read-only to regular users.
  const saveCurrentView = useCallback(async () => {
    if (!tableId || activeView?.scope !== 'user') return
    setSavingView(true)
    try {
      await saveGridView(tableId, activeView.name, currentView())
      setUserViews(await listGridViews(tableId))
    } finally { setSavingView(false) }
  }, [tableId, activeView, currentView])

  // Delete one of the user's own views; if it was active, fall back to the shared default / base.
  const deleteUserView = useCallback(async (name: string) => {
    if (!tableId) return
    await deleteGridView(tableId, name)
    const uv = await listGridViews(tableId)
    setUserViews(uv)
    if (activeView?.scope === 'user' && activeView.name === name) {
      const def = sharedList.find((s) => s.default)
      selectView(def ? { scope: 'shared', name: def.name } : null)
    }
  }, [tableId, activeView, sharedList, selectView])

  // "Reset" — revert to the screen's DEFAULT shared view when one is defined, else the base
  // screen layout. Handy when a ``visible_when`` rule conflicts with a saved layout. Doesn't
  // delete any saved view.
  const resetGrid = useCallback(() => {
    const def = sharedList.find((s) => s.default)
    if (def) { selectView({ scope: 'shared', name: def.name }); return }
    setActiveView(null)
    if (tableId) saveLastView(tableId, null)
    applyBase()
  }, [tableId, applyBase, sharedList, selectView])

  // Internal columns (select / status) are always pinned to the front, regardless of the user's
  // saved (data-only) column order; `columnOrder` persists only the data columns.
  const internalIds = useMemo(
    () => columns.filter((c) => (c.meta as { internal?: boolean } | undefined)?.internal).map((c) => String((c as { id?: string }).id ?? '')),
    [columns],
  )
  const dataIds = useMemo(
    () => columns.filter((c) => !(c.meta as { internal?: boolean } | undefined)?.internal).map((c) => String((c as { id?: string }).id ?? '')),
    [columns],
  )
  const dataOrder = useMemo(
    () => (columnOrder.length ? [...columnOrder.filter((id) => dataIds.includes(id)), ...dataIds.filter((id) => !columnOrder.includes(id))] : dataIds),
    [columnOrder, dataIds],
  )
  const tableColumnOrder = useMemo(() => [...internalIds, ...dataOrder], [internalIds, dataOrder])

  // Stable per-row identity. Without it TanStack falls back to index-based row ids, which SHIFT
  // when a row is prepended/removed (bulk-edit "Add row" / paste insert at the top) — that
  // invalidates the row virtualizer's measurement cache (keyed by index via ``data-index``), so
  // the new top row renders stale/offset until a scroll forces a re-measure. A WeakMap keyed by the
  // row object hands out a stable id that follows the object across reorders (data objects keep
  // their references across renders; only the surrounding array is rebuilt). Non-object rows fall
  // back to the index.
  const rowIdMap = useRef(new WeakMap<object, string>())
  const rowIdSeq = useRef(0)
  const stableRowId = useCallback((row: T, index: number): string => {
    if (row == null || typeof row !== 'object') return String(index)
    let id = rowIdMap.current.get(row)
    if (id === undefined) { id = `row-${rowIdSeq.current++}`; rowIdMap.current.set(row, id) }
    return id
  }, [])
  const table = useTable({
    features: gridFeatures,   // every feature, the row models and the built-in fns (services/gridFeatures)
    data,
    columns,
    getRowId: stableRowId,
    state: { sorting, columnVisibility, columnOrder: tableColumnOrder, columnFilters, globalFilter, grouping, expanded, pagination: serverPaging ? WHOLE_PAGE : pagination },
    onSortingChange: setSorting,
    onColumnVisibilityChange: setColumnVisibility,
    onColumnOrderChange: (updater) => {
      const next = typeof updater === 'function' ? updater(tableColumnOrder) : updater
      setColumnOrder(next.filter((id) => !internalIds.includes(id)))
    },
    onColumnFiltersChange: setColumnFilters,
    onGlobalFilterChange: setGlobalFilter,
    onGroupingChange: setGrouping,
    onExpandedChange: setExpanded,
    onPaginationChange: serverPaging ? keepPagination : setPagination,
    getSubRows: getSubRows ? (row) => getSubRows(row) : undefined,
    enableColumnResizing: false,
    enableMultiSort: true, // shift-click a header adds it to the sort
    isMultiSortEvent: (e) => (e as MouseEvent).shiftKey,
    globalFilterFn: 'includesString',
    // search every column, even ones whose first row happens to be null (TanStack's default would
    // exclude such a column from the global filter — that's why the search "missed" some columns)
    getColumnCanGlobalFilter: (col) => !((col.columnDef.meta as { internal?: boolean } | undefined)?.internal),
    autoResetExpanded: false,
    // Master/detail expansion. A top-level row in getSubRows mode is a lazy group (expands to its
    // children, when the count is positive); any other row expands to the renderDetail panel when
    // one is provided. Both can apply at once (summary: groups → statements → value panel).
    getRowCanExpand: (renderDetail || getSubRows)
      ? (row) => (getSubRows && row.depth === 0)
        ? (subRowCount?.(row.original) ?? getSubRows(row.original)?.length ?? 0) > 0
        : !!renderDetail
      : undefined,
  })

  // the data columns in user order — used by the Columns menu (↑/↓) and the header drag-reorder
  const effectiveOrder = dataOrder
  const moveColumn = (idx: number, dir: 'up' | 'down') => {
    const next = [...effectiveOrder]
    const swap = dir === 'up' ? idx - 1 : idx + 1
    if (swap < 0 || swap >= next.length) return
    ;[next[idx], next[swap]] = [next[swap], next[idx]]
    setColumnOrder(next)
  }
  // header drag-reorder: move `draggedId` to where `targetId` sits
  const dropColumn = (draggedId: string, targetId: string) => {
    if (draggedId === targetId || internalIds.includes(draggedId) || internalIds.includes(targetId)) return
    const ids = effectiveOrder.filter((id) => id !== draggedId)
    const at = ids.indexOf(targetId)
    if (at < 0) return
    ids.splice(at, 0, draggedId)
    setColumnOrder(ids)
  }

  const isInternal = (c: { columnDef: { meta?: unknown } }) => !!(c.columnDef.meta as FilterMeta | undefined)?.internal

  // ── column resize ─────────────────────────────────────────────────────────────────
  // A column's width while frozen: the dragged one, else (a column shown since) its own size or a default.
  const frozenWidth = (id: string, size?: number) => colWidths[id] ?? size ?? FALLBACK_COL_W
  const startResize = (e: React.MouseEvent, colId: string) => {
    e.preventDefault()
    e.stopPropagation()
    const tableEl = tableRef.current
    const guide = guideRef.current
    if (!tableEl) return
    // the width on screen of every visible column, read from the header row's cells
    const onScreen: Record<string, number> = {}
    tableEl.querySelectorAll<HTMLElement>('thead th[data-col]').forEach((th) => {
      const id = th.dataset.col
      if (id) onScreen[id] = Math.round(th.getBoundingClientRect().width)
    })
    const startX = e.clientX
    const startW = colWidths[colId] ?? onScreen[colId]
    if (!startW) return
    const box = tableEl.parentElement?.getBoundingClientRect()
    const widthAt = (x: number) => Math.max(MIN_COL_W, Math.round(startW + x - startX))
    const place = (x: number) => {
      if (!guide || !box) return
      guide.style.display = 'block'                       // where the column's right border will land
      guide.style.left = `${startX + widthAt(x) - startW}px`
      guide.style.top = `${box.top}px`
      guide.style.height = `${box.height}px`
    }
    resizingRef.current = true
    place(startX)
    const prevCursor = document.body.style.cursor
    const prevSelect = document.body.style.userSelect
    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'
    const move = (ev: MouseEvent) => place(ev.clientX)
    const up = (ev: MouseEvent) => {
      document.removeEventListener('mousemove', move)
      document.removeEventListener('mouseup', up)
      document.body.style.cursor = prevCursor
      document.body.style.userSelect = prevSelect
      if (guide) guide.style.display = 'none'
      setTimeout(() => { resizingRef.current = false }, 0)
      const next = widthAt(ev.clientX)
      if (next === startW) return
      // the first resize freezes every visible column at its width on screen (widening one does not squeeze the
      // others); later ones keep the stored widths and change the dragged column only
      setColWidths((prev) => ({ ...(Object.keys(prev).length ? prev : onScreen), [colId]: next }))
    }
    document.addEventListener('mousemove', move)
    document.addEventListener('mouseup', up)
  }
  const colAlign = (c: { columnDef: { meta?: unknown } }) => (c.columnDef.meta as FilterMeta | undefined)?.align
  const colWrap = (c: { columnDef: { meta?: unknown } }) => !!(c.columnDef.meta as FilterMeta | undefined)?.wrap
  const headNote = (c: { columnDef: { meta?: unknown } }) => (c.columnDef.meta as FilterMeta | undefined)?.headerNote
  const exportRows = (allColumns = false) => {
    // ``allColumns`` exports every data column incl. the ones hidden by default — no need to unhide
    // them in the Columns picker, export, then re-hide. Internal columns (select / status) stay out.
    const cols = (allColumns ? table.getAllLeafColumns() : table.getVisibleLeafColumns()).filter((c) => !isInternal(c))
    const headers = cols.map((c) => colHeaderText(c))
    const rows = table.getFilteredRowModel().rows.map((row) =>
      cols.map((col) => {
        // A column may override its export value (e.g. BOOLEAN emits the raw "1"/"0" code, not the
        // "true"/"false" display token its accessor uses for sort/filter) so a re-import round-trips.
        const ev = (col.columnDef.meta as FilterMeta | undefined)?.exportValue
        const v = ev ? ev(row.original) : row.getAllCells().find((c) => c.column.id === col.id)?.getValue()
        return v === null || v === undefined ? '' : typeof v === 'object' ? JSON.stringify(v) : String(v)
      }),
    )
    return { headers, rows }
  }

  // Paste from Excel → new rows. Maps the clipboard's TSV using the table's OWN visible leaf columns
  // (the exact set + order the export emits — so it can't drift from what's displayed): HEADER mode
  // when the first pasted row matches ≥2 column headers (order/label/hidden-independent), else by
  // POSITION, with a LOOKUP/ENUM's derived label column as a skipped placeholder. Bails when a cell
  // input is focused so a normal single-cell paste still works.
  useEffect(() => {
    if (!onPasteRows) return
    const isLabelId = (id: string) => /(?:__lookup|__enum)$/.test(id)
    const onPaste = (e: ClipboardEvent) => {
      const ae = document.activeElement as HTMLElement | null
      const tag = ae?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || ae?.isContentEditable) return
      const text = e.clipboardData?.getData('text/plain') ?? ''
      if (!text || (!text.includes('\t') && !text.includes('\n'))) return
      const lines = text.replace(/\r\n?/g, '\n').split('\n')
      while (lines.length && lines[lines.length - 1].trim() === '') lines.pop()
      if (lines.length === 0) return
      const grid = lines.map((ln) => ln.split('\t'))
      const cols = table.getVisibleLeafColumns().filter((c) => !isInternal(c))
      const headerById = new Map<string, string>()  // header text → data column id (skip label cols)
      for (const c of cols) if (!isLabelId(c.id)) headerById.set(colHeaderText(c).trim().toLowerCase(), c.id)
      const first = grid[0]
      const matched = first.filter((h) => headerById.get(h.trim().toLowerCase())).length
      let targets: (string | null)[]
      let body: string[][]
      if (matched >= 2) {
        targets = first.map((h) => headerById.get(h.trim().toLowerCase()) ?? null)
        body = grid.slice(1)
      } else {
        targets = cols.map((c) => (isLabelId(c.id) ? null : c.id))
        body = grid
      }
      const rows = body.map((cells) => {
        const out: Record<string, unknown> = {}
        cells.forEach((v, i) => { const tgt = targets[i]; if (tgt && v !== '') out[tgt] = v })
        return out
      }).filter((r) => Object.keys(r).length > 0)
      if (rows.length === 0) return
      e.preventDefault()
      onPasteRows(rows)
    }
    document.addEventListener('paste', onPaste)
    return () => document.removeEventListener('paste', onPaste)
  }, [onPasteRows, table])

  // ── row virtualizer ───────────────────────────────────────────────────────────────────
  // Mount only the rows that fit (plus a small overscan window) into the DOM. The scroll
  // container is `TableScroll`; the virtualizer takes the **post-pagination** row list (so
  // TanStack's existing per-page slicing still scopes what's reachable). When the user picks
  // page size = "All", the row list is the full filtered/grouped set — virtualization is the
  // *only* thing keeping the DOM small at that scale.
  //
  // Row heights: we estimate ~26px from the existing typography (5px top/bottom padding +
  // 11px monospace line-height + small fudge). Each row gets a `data-index` and uses
  // `measureElement` so group rows / edit-mode rows / dialog-changed rows that grow a few
  // pixels taller get measured for real — no need to hardcode multiple sizes per kind.
  //
  // As cards (phone-width window) a row is one line per visible column: the estimate follows, so the
  // scroll extent is about right before the rows are measured (empty values give no line — the
  // measure corrects it).
  const tableScrollRef = useRef<HTMLDivElement | null>(null)
  const visibleRows = table.getRowModel().rows
  // What each visible column is in a card: the heading, a line, kept for "+N", or out. A column's own
  // ``card`` hint wins; without any title named, the first two columns are the heading.
  const cardRoles = (() => {
    const roles = new Map<string, 'title' | 'more' | 'hide'>()
    if (!compact) return roles
    const hintOf = (c: { columnDef: { meta?: unknown } }) => (c.columnDef.meta as FilterMeta | undefined)?.card
    const data = table.getVisibleLeafColumns().filter((c) => !isInternal(c))
    const shown = data.filter((c) => hintOf(c) !== 'hide')
    for (const c of data) if (hintOf(c) === 'hide') roles.set(c.id, 'hide')
    let titles = shown.filter((c) => hintOf(c) === 'title')
    if (!titles.length) titles = shown.filter((c) => !hintOf(c)).slice(0, 2)
    for (const c of titles) roles.set(c.id, 'title')
    let lines = 0
    for (const c of shown) {
      if (roles.has(c.id) || hintOf(c) === 'show') continue
      if (++lines > CARD_LINES) roles.set(c.id, 'more')
    }
    return roles
  })()
  const cardMore = [...cardRoles.values()].filter((r) => r === 'more').length
  const cardLinesShown = [...table.getVisibleLeafColumns()].filter((c) => !isInternal(c) && !cardRoles.has(c.id)).length
  // the cards opened with "+N" (by row id): theirs to close again
  const [openCards, setOpenCards] = useState<Set<string>>(new Set())
  const toggleCard = (id: string) => setOpenCards((was) => {
    const next = new Set(was)
    if (next.has(id)) next.delete(id); else next.add(id)
    return next
  })
  const cardHeight = CARD_PAD_H + CARD_LINE_H * (1 + cardLinesShown + (cardMore ? 1 : 0))
  const rowVirtualizer = useVirtualizer({
    count: visibleRows.length,
    getScrollElement: () => tableScrollRef.current,
    estimateSize: () => (compact ? cardHeight : ROW_H),
    overscan: 10,
    // Track measurements by the stable row id (not the index) so a prepend/remove shifts the cache
    // WITH the rows — fixes the "added top row renders stale until you scroll" glitch.
    getItemKey: (index) => visibleRows[index]?.id ?? String(index),
    // The default `measureElement` reads each row's true height via getBoundingClientRect +
    // correlates by `data-index`. We pass `ref={rowVirtualizer.measureElement}` on each row
    // (below) so a group row, edit-mode row, or wrapped cell that's taller than the estimate
    // gets re-measured automatically — no need to override the function here.
  })
  // Table ⇄ cards: the heights measured in the other shape no longer hold — measure again.
  const measuredCompact = useRef(compact)
  useEffect(() => {
    if (measuredCompact.current === compact) return
    measuredCompact.current = compact
    rowVirtualizer.measure()
  }, [compact, rowVirtualizer])
  const virtualItems = rowVirtualizer.getVirtualItems()
  // Spacer math: top spacer pushes content down to the first visible row's `start`; bottom
  // spacer fills the gap between the last visible row's `end` and the total height. Both
  // empty rows are styled with the right height; cell content is intentionally empty (a
  // single `<td colSpan>` keeps the `<tr>` shape valid without rendering anything).
  const totalSize = rowVirtualizer.getTotalSize()
  const paddingTop = virtualItems.length > 0 ? virtualItems[0].start : 0
  const paddingBottom = virtualItems.length > 0 ? totalSize - virtualItems[virtualItems.length - 1].end : 0
  // The thead carries 1 sticky header row + optionally 1 sticky filter row above it. The
  // virtualizer's body is everything below that. `colCount` is what each spacer row needs
  // to span — equal to the visible column count.

  const exportCsv = (allColumns = false) => {
    const { headers, rows } = exportRows(allColumns)
    const esc = (s: string) => `"${s.replace(/"/g, '""')}"`
    const blob = new Blob([[headers.map(esc).join(','), ...rows.map((r) => r.map(esc).join(','))].join('\n')], {
      type: 'text/csv;charset=utf-8;',
    })
    const url = URL.createObjectURL(blob)
    Object.assign(document.createElement('a'), { href: url, download: `${exportFilename}.csv` }).click()
    URL.revokeObjectURL(url)
    setExportOpen(false)
  }
  const exportExcel = (allColumns = false) => {
    const { headers, rows } = exportRows(allColumns)
    const ws = XLSX.utils.aoa_to_sheet([headers, ...rows])
    const wb = XLSX.utils.book_new()
    XLSX.utils.book_append_sheet(wb, ws, 'Sheet1')
    XLSX.writeFile(wb, `${exportFilename}.xlsx`)
    setExportOpen(false)
  }

  const { pageIndex, pageSize } = table.state.pagination
  // every row the pages share out (after the filters and the grouping) — not the page in view, which made
  // the line read "Showing 51–50 of 50" from the second page on
  const totalRows = table.getPrePaginatedRowModel().rows.length
  const filteredLeafCount = table.getFilteredRowModel().rows.length
  const totalPages = Math.max(1, table.getPageCount())
  // ``PAGE_SIZE_ALL`` makes `pageIndex * pageSize` overflow into Infinity; clamp to the row
  // count so the "Showing X-Y of Z" line stays sensible at the All setting.
  const showAll = pageSize === PAGE_SIZE_ALL
  const from = totalRows === 0 ? 0 : (showAll ? 1 : pageIndex * pageSize + 1)
  const to = showAll ? totalRows : Math.min((pageIndex + 1) * pageSize, totalRows)
  // one pager for both: the grid's own pages, or the server's
  const pager = serverPaging
    ? { ...pageWindow(serverPaging.page, serverPaging.pageSize, serverPaging.total), go: serverPaging.onPage }
    : { page: pageIndex + 1, pages: totalPages, from, to, total: totalRows, go: (p: number) => table.setPageIndex(p - 1) }
  const menuCol = rowMenuButton != null
  const visibleColCount = table.getVisibleLeafColumns().length + (menuCol ? 1 : 0)
  const groupableCols = table.getAllLeafColumns().filter((c) => c.getCanGroup())

  // One data/group row. ``virtualIndex`` (virtualized path only) wires the virtualizer's
  // measurement ref; the master/detail path renders rows directly (no virtualization) so a
  // variable-height detail panel doesn't drift the spacer math.
  const renderRow = (row: typeof visibleRows[number], virtualIndex?: number) => {
    // A lazy summary parent (getSubRows mode, top level) renders group-styled — like a TanStack
    // group row — with a chevron + count badge; its children are real sub-rows (same columns).
    const isLazyParent = !!getSubRows && row.depth === 0 && row.getCanExpand()
    const groupLike = row.getIsGrouped() || isLazyParent
    const RowEl = groupLike ? GroupTr : Tr
    const cls = groupLike ? undefined : rowClassName?.(row.original)
    const clickable = !groupLike && onRowClick != null
    const onClick = clickable
      ? (e: React.MouseEvent<HTMLTableRowElement>) => {
          if ((e.target as HTMLElement).closest('input,button,a,select,textarea,label')) return
          // with the rows as the grid orders them (its filters and sort, every page): what a page opened from
          // the row steps through (previous / next)
          onRowClick!(row.original, table.getPrePaginatedRowModel().flatRows.filter((r) => !r.getIsGrouped()).map((r) => r.original))
        }
      : undefined
    const contextable = !groupLike && onRowContextMenu != null
    const onContextMenu = contextable
      ? (e: React.MouseEvent<HTMLTableRowElement>) => { e.preventDefault(); onRowContextMenu!(row.original, e) }
      : undefined
    // Expand a lazy parent → fetch its children once (onRowExpand), then TanStack shows them.
    const lazyToggle = () => {
      const willExpand = !row.getIsExpanded()
      row.toggleExpanded()
      if (willExpand) onRowExpand?.(row.original)
    }
    const cells = row.getVisibleCells()
    const firstCellId = cells[0]?.id
    // A leaf (non-group, non-lazy-parent) row expands to the renderDetail panel.
    const canDetail = !!renderDetail && !isLazyParent && !row.getIsGrouped() && row.getCanExpand()
    return (
      <RowEl
        key={row.id} className={cls}
        {...(virtualIndex != null ? { 'data-index': virtualIndex, ref: rowVirtualizer.measureElement } : {})}
        onClick={onClick} onContextMenu={onContextMenu}
        style={clickable ? { cursor: 'pointer' } : undefined}
      >
        {menuCol && (
          <ToolsTd className="dt-tools">
            {!groupLike && (
              <div data-row-tools>
                <ToolBtn type="button" title={rowMenuButton!.title} aria-label={rowMenuButton!.title} data-row-menu
                  onClick={(e) => { e.stopPropagation(); rowMenuButton!.onClick(row.original, e) }}>
                  {rowMenuButton!.icon === 'drill' ? <CornerDownRight size={13} /> : <MoreVertical size={13} />}
                </ToolBtn>
                {(rowQuickActions ?? []).filter((a) => !a.offered || a.offered(row.original)).map((a) => (
                  <ToolBtn key={a.id} type="button" className="dt-quick" title={a.title} aria-label={a.title} data-row-quick={a.id}
                    onClick={(e) => { e.stopPropagation(); a.onClick(row.original, e) }}>{a.icon}</ToolBtn>
                ))}
              </div>
            )}
          </ToolsTd>
        )}
        {cells.map((cell) => (
          <Td
            key={cell.id}
            $wrap={!cell.getIsGrouped() && colWrap(cell.column)}
            // the line's label when the row reads as a card (phone-width window): a data column's
            // header — not on the selection / status columns, nor on a group's heading
            data-label={isInternal(cell.column) || cell.getIsGrouped() ? undefined : colHeaderText(cell.column)}
            // its place in the card: heading, out, or behind "+N" until the card is opened
            data-card={groupLike ? undefined
              : cardRoles.get(cell.column.id) === 'more' && openCards.has(row.id) ? undefined : cardRoles.get(cell.column.id)}
            style={{
              ...(cell.column.columnDef.size != null ? { width: cell.column.getSize(), minWidth: cell.column.columnDef.minSize }
                : !cell.getIsGrouped() && colWrap(cell.column) ? { maxWidth: WRAP_MAX_W } : null),
              paddingLeft: cell.getIsGrouped() ? `${12 + row.depth * 16}px`
                : (getSubRows && row.depth > 0 && cell.id === firstCellId) ? `${12 + row.depth * 16}px` : undefined,
              textAlign: colAlign(cell.column),
            }}
          >
            {isLazyParent && cell.id === firstCellId ? (
              <GroupCellBtn type="button" onClick={lazyToggle}>
                {row.getIsExpanded() ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                {flexRender(cell.column.columnDef.cell, cell.getContext())}
                <GroupCount>({subRowCount?.(row.original) ?? row.subRows.length})</GroupCount>
              </GroupCellBtn>
            ) : canDetail && cell.id === firstCellId ? (
              // Leaf row value-diff expander — chevron inline with the cell value (matches the
              // group chevron's layout), normal weight.
              <RowExpandBtn
                type="button"
                onClick={(e) => { e.stopPropagation(); row.toggleExpanded() }}
                title={row.getIsExpanded() ? t('table.collapse') : t('table.expand')}
              >
                {row.getIsExpanded() ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                {flexRender(cell.column.columnDef.cell, cell.getContext())}
              </RowExpandBtn>
            ) : isLazyParent ? (
              // A lazy parent's own dimension cells — always render the value. (Once expanded the
              // row has sub-rows, and with grouping enabled TanStack would mark these cells
              // placeholder/aggregated; the `? null` below then blanked them on collapse.)
              flexRender(cell.column.columnDef.cell, cell.getContext())
            ) : cell.getIsGrouped() ? (
              <GroupCellBtn onClick={row.getToggleExpandedHandler()}>
                {row.getIsExpanded() ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                {flexRender(cell.column.columnDef.cell, cell.getContext())}
                <GroupCount>({row.subRows.length})</GroupCount>
              </GroupCellBtn>
            ) : cell.getIsAggregated() || cell.getIsPlaceholder() ? null : (
              flexRender(cell.column.columnDef.cell, cell.getContext())
            )}
          </Td>
        ))}
        {compact && cardMore > 0 && !groupLike && (
          <Td data-card="toggle">
            <CardMoreBtn type="button" onClick={(e) => { e.stopPropagation(); toggleCard(row.id) }}>
              {openCards.has(row.id) ? <ChevronUp size={12} /> : `+${cardMore}`}
            </CardMoreBtn>
          </Td>
        )}
      </RowEl>
    )
  }

  return (
    <Wrap>
      {!chromeless && (
      <ToolbarRow>
        {viewsSwitch && sharedList.length > 1 && (
          <Segmented role="group" aria-label={t('table.views')} data-views-switch style={{ alignSelf: 'center' }}>
            {sharedList.map((s) => (
              <Segment key={s.name} on={activeView?.scope === 'shared' && activeView.name === s.name}
                onClick={() => selectView({ scope: 'shared', name: s.name })}>{s.label || s.name}</Segment>
            ))}
          </Segmented>
        )}
        {toolbar}
        <SearchBox>
          <Search size={13} />
          <input value={globalFilter} onChange={(e) => table.setGlobalFilter(e.target.value)} placeholder={t('table.search')} />
        </SearchBox>
        {!quiet && toolbarAfterSearch}
        <Spacer />
        {/* quiet: the tools folded behind "⋯", unfolded in place */}
        {(!quiet || toolsOpen) && (<>
        {quiet && toolbarAfterSearch}
        {toolbarRight}
        <ActionGroup>
          {(tableId || sharedList.length > 0) && (
            <MenuWrap ref={viewRef}>
              <CtrlBtn $active={!!activeView} onClick={() => setViewOpen((v) => !v)} title={t('table.views')}>
                <LayoutGrid size={13} /> {compact ? null : activeView ? ((activeView.scope === 'shared' ? sharedList.find((v) => v.name === activeView.name)?.label : undefined) || activeView.name) : t('table.views')}
              </CtrlBtn>
              <MenuPortal open={viewOpen} anchorRef={viewRef} onClose={() => setViewOpen(false)} minWidth={240}>
                <MenuHead>
                  <MenuTitle>{t('table.views')}</MenuTitle>
                  <Spacer />
                  {tableId && activeView?.scope === 'user' && (
                    <MiniLink type="button" disabled={savingView} onClick={() => { setViewOpen(false); void saveCurrentView() }}>
                      {t('table.saveView')}
                    </MiniLink>
                  )}
                  {tableId && (
                    <MiniLink type="button" onClick={() => { setViewOpen(false); openSaveModal() }}>
                      {t('table.saveAs')}
                    </MiniLink>
                  )}
                  <MiniLink type="button" title={t('table.resetToShippedHint')} onClick={() => {
                    setViewOpen(false)
                    const def = sharedList.find((sv) => sv.default)
                    selectView(def ? { scope: 'shared', name: def.name } : null)
                  }}>
                    {t('table.resetToShipped')}
                  </MiniLink>
                </MenuHead>
                {/* The base screen layout isn't offered as a pickable view — it's just the implicit
                    fallback when no shared default / saved view applies (the Columns-menu "Reset"
                    returns to it). The picker lists only real views. */}
                {sharedList.length === 0 && userViews.length === 0 && (
                  <ColRow style={{ color: colors.text.muted }}>
                    <ColLabel>{t('table.viewsEmpty')}</ColLabel>
                  </ColRow>
                )}
                {sharedList.length > 0 && <MenuSub $first>{t('table.viewsShared')}</MenuSub>}
                {sharedList.map((s) => {
                  const on = activeView?.scope === 'shared' && activeView.name === s.name
                  return (
                    <ColRow key={`s:${s.name}`} onClick={() => { selectView({ scope: 'shared', name: s.name }); setViewOpen(false) }} style={{ cursor: 'pointer' }}>
                      <CheckBox $on={on}>{on && <Check size={9} />}</CheckBox>
                      <ColLabel>{s.label || s.name}{s.default ? ` · ${t('table.viewDefaultTag')}` : ''}</ColLabel>
                    </ColRow>
                  )
                })}
                {userViews.length > 0 && <MenuSub $first={sharedList.length === 0}>{t('table.viewsMine')}</MenuSub>}
                {userViews.map((u) => {
                  const on = activeView?.scope === 'user' && activeView.name === u.name
                  return (
                    <ColRow key={`u:${u.name}`} style={{ cursor: 'pointer' }}>
                      <CheckBox $on={on} onClick={() => { selectView({ scope: 'user', name: u.name }); setViewOpen(false) }}>{on && <Check size={9} />}</CheckBox>
                      <ColLabel onClick={() => { selectView({ scope: 'user', name: u.name }); setViewOpen(false) }}>{u.name}</ColLabel>
                      <IconBtn onClick={(e) => { e.stopPropagation(); void deleteUserView(u.name) }} title={t('table.deleteView')}>
                        <Trash2 size={12} />
                      </IconBtn>
                    </ColRow>
                  )
                })}
              </MenuPortal>
            </MenuWrap>
          )}
          {/* the filter row lives in the header, which the card list does not show; filters set
              on a wide window still apply and can still be cleared */}
          {!compact && (
            <CtrlBtn $active={showFilters} onClick={() => setShowFilters((v) => !v)} title={t('table.filters')}>
              <Filter size={13} /> {t('table.filters')}
            </CtrlBtn>
          )}
          {columnFilters.length > 0 && (
            <CtrlBtn onClick={() => setColumnFilters([])} title={t('table.clearFilters')}>
              <FilterX size={13} /> {!compact && t('table.clearFilters')}
            </CtrlBtn>
          )}
          {groupableCols.length > 0 && (
            <MenuWrap ref={groupRef}>
              <CtrlBtn $active={grouping.length > 0} onClick={() => setGroupOpen((v) => !v)} title={t('table.group')}>
                <Group size={13} /> {!compact && t('table.group')}{grouping.length ? ` (${grouping.length})` : ''}
              </CtrlBtn>
              <MenuPortal open={groupOpen} anchorRef={groupRef} onClose={() => setGroupOpen(false)} minWidth={230}>
                  <MenuTitle>{t('table.groupBy')}</MenuTitle>
                  {/* "None" — clears every grouping in one click. Renders only when at least
                      one grouping is active; collapsing each grouped column individually was
                      the only way to ungroup before this entry landed. */}
                  {grouping.length > 0 && (
                    <ColRow onClick={() => setGrouping([])} style={{ cursor: 'pointer' }}>
                      <CheckBox $on={false} />
                      <ColLabel>{t('table.groupNone')}</ColLabel>
                    </ColRow>
                  )}
                  {effectiveOrder.map((colId) => {
                    const col = table.getColumn(colId)
                    if (!col || !col.getCanGroup()) return null
                    const on = col.getIsGrouped()
                    return (
                      <ColRow key={colId} onClick={() => col.toggleGrouping()} style={{ cursor: 'pointer' }}>
                        <CheckBox $on={on}>{on && <Check size={9} />}</CheckBox>
                        <ColLabel>{colHeaderText(col)}</ColLabel>
                      </ColRow>
                    )
                  })}
              </MenuPortal>
            </MenuWrap>
          )}
          <MenuWrap ref={colRef}>
            <CtrlBtn onClick={() => setColOpen((v) => !v)} title={t('table.columns')}>
              <Columns3 size={13} /> {!compact && t('table.columns')}
            </CtrlBtn>
            <MenuPortal open={colOpen} anchorRef={colRef} onClose={() => setColOpen(false)} minWidth={230}>
                <MenuHead>
                  <MenuTitle>{t('table.columns')}</MenuTitle>
                  <Spacer />
                  <MiniLink type="button" onClick={() => table.toggleAllColumnsVisible(true)}>{t('table.selectAll')}</MiniLink>
                  <MiniLink type="button" onClick={() => effectiveOrder.forEach((id) => { const c = table.getColumn(id); if (c && !isInternal(c)) c.toggleVisibility(false) })}>{t('table.selectNone')}</MiniLink>
                  {/* "Reset" drops the active view selection and re-applies
                      the screen's defaults (the ``hidden`` hints on each column). Needed when a
                      ``visible_when`` rule drops a column based on a server filter but an older
                      saved entry still hides it — the operator would otherwise have to hunt
                      through the column list to un-stick it. */}
                  <MiniLink type="button" onClick={resetGrid} title={t('table.resetColumnsHint')}>
                    {t('table.resetColumns')}
                  </MiniLink>
                  {widthsFrozen && (
                    <MiniLink type="button" onClick={() => setColWidths({})} title={t('table.resetWidthsHint')}>{t('table.resetWidths')}</MiniLink>
                  )}
                </MenuHead>
                {effectiveOrder.map((colId, idx) => {
                  const col = table.getColumn(colId)
                  if (!col || isInternal(col)) return null
                  return (
                    <ColRow key={colId}>
                      <ArrowBtn onClick={() => moveColumn(idx, 'up')} disabled={idx === 0} title={t('common.up')}><ArrowUp size={10} /></ArrowBtn>
                      <ArrowBtn onClick={() => moveColumn(idx, 'down')} disabled={idx === effectiveOrder.length - 1} title={t('common.down')}><ArrowDown size={10} /></ArrowBtn>
                      <CheckBox $on={col.getIsVisible()} onClick={() => col.toggleVisibility()}>{col.getIsVisible() && <Check size={9} />}</CheckBox>
                      <ColLabel onClick={() => col.toggleVisibility()}>{colHeaderText(col)}</ColLabel>
                    </ColRow>
                  )
                })}
              </MenuPortal>
          </MenuWrap>
          {!noExport && <MenuWrap ref={exportRef}>
            <CtrlBtn onClick={() => setExportOpen((v) => !v)} title={t('table.export')}>
              <Download size={13} /> {!compact && t('table.export')} <ChevronDown size={11} />
            </CtrlBtn>
            <MenuPortal open={exportOpen} anchorRef={exportRef} onClose={() => setExportOpen(false)} minWidth={150}>
                <DropdownItem onClick={(e) => { e.stopPropagation(); setExportAll((v) => !v) }}>
                  <CheckBox $on={exportAll}>{exportAll && <Check size={9} />}</CheckBox> {t('table.exportAllColumns')}
                </DropdownItem>
                <DropdownItem onClick={() => exportCsv(exportAll)}><FileText size={13} /> CSV (.csv)</DropdownItem>
                <DropdownItem onClick={() => exportExcel(exportAll)}><TableIcon size={13} /> Excel (.xlsx)</DropdownItem>
              </MenuPortal>
          </MenuWrap>}
          {toolbarEnd}
        </ActionGroup>
        </>)}
        {quiet && (
          <CtrlBtn $active={toolsOpen} onClick={() => setToolsOpen((v) => !v)} title={t('table.moreTools')} data-grid-tools>
            <MoreHorizontal size={13} />
          </CtrlBtn>
        )}
      </ToolbarRow>
      )}

      {renderRows ? (
        // the rows drawn by the caller (a screen's rows view): searched, filtered and sorted here, not paged
        <RowsArea data-rows-view>{renderRows(table.getPrePaginatedRowModel().rows.map((r) => r.original))}</RowsArea>
      ) : (<>
      <TableScroll ref={tableScrollRef} $keepRoom={!chromeless}>
        {/* Stretch-when-narrow, scroll-when-wide. ``minWidth`` = sum of natural column widths
            keeps each column at least content-fit, but the styled ``width: 100%`` lets the
            table fill the scroll container when the total is *less* than the viewport — no
            empty space on the right of narrow results. Wider-than-viewport tables overflow
            past 100% (minWidth wins) and the surrounding TableScroll handles the horizontal
            scrollbar. */}
        {!compact && <ResizeGuide ref={guideRef} />}
        <Table ref={tableRef} style={widthsFrozen
          // frozen widths: exactly as wide as its columns (the scroller scrolls sideways), each from the <colgroup>
          ? { width: table.getVisibleLeafColumns().reduce((sum, c) => sum + frozenWidth(c.id, c.columnDef.size), menuCol ? 1 : 0), tableLayout: 'fixed' }
          : { minWidth: table.getTotalSize() }}>
          {widthsFrozen && (
            <colgroup>
              {menuCol && <col style={{ width: 1 }} />}
              {table.getVisibleLeafColumns().map((c) => <col key={c.id} style={{ width: frozenWidth(c.id, c.columnDef.size) }} />)}
            </colgroup>
          )}
          <thead>
            {showFilters && (
              <tr ref={filterRowRef}>
                {/* the row's tools column: one pixel, the bar floats over the first cells */}
                {menuCol && <FilterTh style={{ width: 1, minWidth: 1, maxWidth: 1, padding: 0 }} />}
                {table.getHeaderGroups()[0]?.headers.map((h) => (
                  <FilterTh key={h.id}>
                    <ColumnFilterControl column={h.column} />
                  </FilterTh>
                ))}
              </tr>
            )}
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {menuCol && <Th style={{ width: 1, minWidth: 1, maxWidth: 1, padding: 0 }} aria-label={rowMenuButton!.title} />}
                {hg.headers.map((h) => {
                  const canSort = h.column.getCanSort()
                  const sorted = h.column.getIsSorted()
                  const sortIx = h.column.getSortIndex()
                  const internal = isInternal(h.column)
                  const reorderable = !internal && h.column.getCanHide() !== false // a real column
                  const align = colAlign(h.column)
                  return (
                    <Th
                      key={h.id}
                      data-col={h.column.id}
                      $sortable={canSort}
                      $dropTarget={reorderable && dragOverId === h.column.id}
                      // only constrain a column that asked for a width (a `width` display hint, or the
                      // narrow internal select/status columns); the rest auto-size to content
                      style={{
                        ...(h.column.columnDef.size != null ? { width: h.getSize(), minWidth: h.column.columnDef.minSize } : null),
                        textAlign: align,
                        // Pin the header directly below the sticky filter row (0 when hidden).
                        // Overlap by 1px: ``offsetHeight`` is integer-rounded, so without it a
                        // sub-pixel seam between the two sticky rows lets scrolling data peek
                        // through. The filter row's higher z-index hides the overlap.
                        top: filterRowH ? filterRowH - 1 : undefined,
                      }}
                      // the release of a resize is not a click on the header (it would sort)
                      onClick={canSort ? (e) => { if (!resizingRef.current) h.column.getToggleSortingHandler()?.(e) } : undefined}
                      draggable={reorderable}
                      onDragStart={(e) => {
                        dragColRef.current = h.column.id
                        e.dataTransfer.effectAllowed = 'move'
                      }}
                      onDragOver={(e) => {
                        if (!reorderable || !dragColRef.current || dragColRef.current === h.column.id) return
                        e.preventDefault()
                        e.dataTransfer.dropEffect = 'move'
                        if (dragOverId !== h.column.id) setDragOverId(h.column.id)
                      }}
                      onDragLeave={() => { if (dragOverId === h.column.id) setDragOverId(null) }}
                      onDrop={(e) => {
                        e.preventDefault()
                        if (reorderable && dragColRef.current) dropColumn(dragColRef.current, h.column.id)
                        dragColRef.current = null
                        setDragOverId(null)
                      }}
                      onDragEnd={() => { dragColRef.current = null; setDragOverId(null) }}
                    >
                      <ThInner $align={align} $clip={widthsFrozen}>
                        {h.column.getIsGrouped() && <GroupBadge title={t('table.grouped')}><Group size={11} /></GroupBadge>}
                        {flexRender(h.column.columnDef.header, h.getContext())}
                        {headNote(h.column) && <HeadNote>{headNote(h.column)}</HeadNote>}
                        {canSort && (
                          <SortMark $active={!!sorted}>
                            {sorted === 'asc' ? <ArrowUp size={11} /> : sorted === 'desc' ? <ArrowDown size={11} /> : <ChevronsUpDown size={11} />}
                            {sorted && sorting.length > 1 && <SortIx>{sortIx + 1}</SortIx>}
                          </SortMark>
                        )}
                      </ThInner>
                      {!internal && !compact && (
                        // its own drag (not the header's reorder): a press starts the resize, the release ends it
                        <ResizeHandle onMouseDown={(e) => startResize(e, h.column.id)} onClick={(e) => e.stopPropagation()}
                          draggable onDragStart={(e) => { e.preventDefault(); e.stopPropagation() }}
                          title={t('table.resizeColumn')} aria-hidden />
                      )}
                    </Th>
                  )
                })}
              </tr>
            ))}
          </thead>
          <tbody>
            {visibleRows.length === 0 ? (
              <tr><td colSpan={visibleColCount}><Empty>{t('table.noResults')}</Empty></td></tr>
            ) : (renderDetail || getSubRows) ? (
              /* Master/detail: non-virtualized. renderDetail → a panel under each expanded row;
                 getSubRows → children are already in `visibleRows` (sub-rows). Non-virtualized
                 because expand/collapse changes the row count + heights and the virtualizer
                 mis-measures (rows render blank). For bounded sets (aggregate summaries). */
              <>
                {visibleRows.map((row) => {
                  // Panel only for leaf rows — a lazy group parent shows its sub-rows, not a panel.
                  const lazyParent = !!getSubRows && row.depth === 0 && row.getCanExpand()
                  return (
                    <Fragment key={row.id}>
                      {renderRow(row)}
                      {renderDetail && row.getIsExpanded() && !row.getIsGrouped() && !lazyParent && (
                        <DetailTr>
                          <td colSpan={visibleColCount}>{renderDetail(row.original)}</td>
                        </DetailTr>
                      )}
                    </Fragment>
                  )
                })}
              </>
            ) : (
              <>
                {/* Top spacer — pushes the first visible row down to its virtual `start`
                    offset. Empty `<td colSpan>` keeps the row a valid `<tr>` without
                    contributing to column auto-sizing (no inline content to measure). */}
                {paddingTop > 0 && (
                  <tr aria-hidden="true" style={{ height: paddingTop }}>
                    <td colSpan={visibleColCount} />
                  </tr>
                )}
                {virtualItems.map((virtualItem) => renderRow(visibleRows[virtualItem.index], virtualItem.index))}
                {/* Bottom spacer — fills the gap between the last visible row's `end` and the
                    virtualizer's total scrollable height. Same shape as the top spacer. */}
                {paddingBottom > 0 && (
                  <tr aria-hidden="true" style={{ height: paddingBottom }}>
                    <td colSpan={visibleColCount} />
                  </tr>
                )}
              </>
            )}
          </tbody>
        </Table>
      </TableScroll>

      {/* a grid without its chrome (a short list under a record) that fits one page has no pager to show */}
      {(!chromeless || serverPaging || table.getPageCount() > 1) && (
      <PaginationRow>
        <PagLeft>
          {!serverPaging && <span>{t('table.rowsPerPage')}</span>}
          {!serverPaging && <PageSizeBox>
            <SearchSelect size="sm" value={String(pageSize)}
              onChange={(v) => { if (v) { table.setPageSize(+v); table.setPageIndex(0) } }}
              // ``PAGE_SIZE_ALL`` is the sentinel for "no pagination — show every loaded row".
              // The virtualizer keeps the DOM small even at this size; the operator gets a
              // single scrollable list instead of paging through 50-row chunks. A screen's own
              // page size (``page_size``) joins the list when it isn't one of the steps.
              options={(PAGE_SIZE_OPTIONS.includes(pageSize) ? PAGE_SIZE_OPTIONS : [...PAGE_SIZE_OPTIONS, pageSize].sort((a, b) => a - b))
                .map((n) => ({ value: String(n), label: n === PAGE_SIZE_ALL ? t('table.showAll') : String(n) }))}
            />
          </PageSizeBox>}
          <span>
            {t('table.showing', { from: pager.from, to: pager.to, total: pager.total })}
            {grouping.length > 0 ? ` · ${t('table.rowsTotal', { count: filteredLeafCount })}` : ''}
          </span>
        </PagLeft>
        <PagRight>
          <PagBtn onClick={() => pager.go(1)} disabled={pager.page <= 1} title={t('common.first')}><ChevronsLeft size={13} /></PagBtn>
          <PagBtn onClick={() => pager.go(pager.page - 1)} disabled={pager.page <= 1} title={t('common.prev')}><ChevronLeft size={13} /></PagBtn>
          {pageNumbers(pager.page, pager.pages).map((p, i) =>
            p === '…'
              ? <span key={`e${i}`} style={{ color: colors.text.muted, padding: '0 2px', fontSize: fontSize.sm }}>…</span>
              : <PagBtn key={p} $active={p === pager.page} onClick={() => pager.go(p as number)}>{p}</PagBtn>,
          )}
          <PagBtn onClick={() => pager.go(pager.page + 1)} disabled={pager.page >= pager.pages} title={t('common.next')}><ChevronRight size={13} /></PagBtn>
          <PagBtn onClick={() => pager.go(pager.pages)} disabled={pager.page >= pager.pages} title={t('common.last')}><ChevronsRight size={13} /></PagBtn>
        </PagRight>
      </PaginationRow>
      )}
      </>)}
      {saveModalOpen && (
        <Overlay onClick={() => setSaveModalOpen(false)} style={{ zIndex: 2000 }}>
          <Modal style={{ width: 420 }} onClick={(e) => e.stopPropagation()}>
            <ModalHeader>{t('table.saveViewTitle')}</ModalHeader>
            <ModalBody>
              <div style={{ fontSize: fontSize.sm, color: colors.text.muted, marginBottom: 8 }}>
                {t('table.saveViewHint')}
              </div>
              <Input
                autoFocus
                value={saveName}
                onChange={(e) => setSaveName(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter') void confirmSaveView() }}
                placeholder={t('table.viewNamePlaceholder')}
              />
            </ModalBody>
            <ModalFooter>
              <Button $size="sm" $variant="ghost" onClick={() => setSaveModalOpen(false)}>{t('common.cancel')}</Button>
              <Button $size="sm" $variant="primary" onClick={() => void confirmSaveView()} disabled={!saveName.trim() || savingView}>
                {savingView ? t('table.savingView') : t('common.save')}
              </Button>
            </ModalFooter>
          </Modal>
        </Overlay>
      )}
    </Wrap>
  )
}

export default DataTable
