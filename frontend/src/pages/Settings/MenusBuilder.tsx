// Structured editor for `config/menus.toml` — v2's port of v1's ``ly_menus`` (per-app nav trees).
// Left = the apps list (one chip per `[menus.<app>]`). Right = the selected app's tree + a per-item
// inspector. The tree is built on the fly from the flat `items[]` linked by `parent`; clicking a
// row selects it for editing in the inspector, the action buttons reorder (↑↓), reparent
// (indent / outdent) or delete (recursive — drops the subtree). Add buttons create a new folder
// or leaf, indented under the current selection. The inspector is a SchemaForm over the MenuItem
// schema (so `type` becomes the MENU_ITEM_TYPE dropdown, translations land in their tab, etc.) —
// hidden parent field is what tree ops mutate, the user shouldn't normally touch it.
// Save validates the whole MenusFile + rewrites `menus.toml` via tomlkit (the `[menus]` table is
// re-rendered wholesale — flat items round-trip cleanly), then reloads. No rename of an app's key
// yet (delete + re-add) but the inspector lets you rename an item's `id` and the tree updates
// every child's `parent` reference to match.
import { useEffect, useMemo, useState, type ReactElement, useRef } from 'react'
import styled from '@emotion/styled'
import { Save, Plus, Trash2, Search, FolderOpen, Folder, FileText, ChevronRight, ChevronDown, ArrowUp, ArrowDown, ArrowLeft, ArrowRight, Copy, Undo2, GitBranch, GitMerge, Table, LayoutDashboard, Workflow, Database, Globe, AppWindow, GripVertical } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import { failureOf, targetOf, type SaveFailure, type SaveProblem } from '../../services/saveProblems'
import { checkMenus, cleanMenus } from '../../services/menuChecks'
import { targetParamNames } from '../../services/freeMap'
import { Button, Banner, Card, Centered, Field, HeaderActions, Input, LocalizedTexts, SaveProblems, Stack, SpinnerRing, SchemaForm, FrameworkEnumsContext, useModals, type FrameworkEnums, type JsonSchema } from '../../common'
import type { AppMenu, ConfigSchemas, ConnectorsDoc, DashboardsDoc, MenuItem, MenusDoc, ScreensDoc } from '../../types/config'
import { AddScopeModal } from './AddScopeModal'
import { FindUsagesModal, type FindUsagesTarget } from './FindUsagesModal'
import { validateId, suggestCloneId } from '../../services/idValidator'
import { FindDependenciesModal, type DependencySeed } from './FindDependenciesModal'
import { ScopeBar as ScopeRow } from './ScopeBar'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import { colors, fontSize, fonts, radius } from '../../theme'
import { BuilderShell as Shell } from '../../common/builderShell'
import { dropInTree, dropZone, itemKind, type DropWhere } from '../../services/menuTree'
import { Tag } from '../../common/Tag'
import { useDirtyGuard } from '../../tabs/dirtyGuard'

type AppsMap = Record<string, AppMenu>

// ── styled bits ──────────────────────────────────────────────────────────────
// (Split / NavCol / NavList / NavItem / FormCol removed — the outer two-column layout collapsed
// when app selection moved to the scope-chip strip. The TreeSplit below is now the top-level
// layout for the selected app's content: tree on the left, inspector on the right.)
const Empty = styled.div`color: ${colors.text.muted}; font-size: ${fontSize.sm}; padding: 24px 4px;`

// Layout: outer Shell flex-fills the page, top toolbar is fixed, the per-app stack fills the
// remaining vertical space, and only the inner panels scroll. Same pattern as PoolsBuilder.
// The split flex-fills the remaining vertical space — expanding/collapsing folders never
// resizes the column — TreeBox / InspectorInner scroll internally. `align-items: stretch` makes
// both columns the same height (so the empty space below a short tree stays put instead of being
// pushed up by the inspector's content).
const TreeSplit = styled.div`
  display: flex; gap: 14px; align-items: stretch; min-height: 0;
  flex: 1 1 auto;
`
const TreeCol = styled(Card)`
  flex: 0 0 min(420px, 36%); padding: 10px; display: flex; flex-direction: column; gap: 6px; min-width: 0; min-height: 0;
`
const TreeBox = styled.div`flex: 1 1 auto; min-height: 0; overflow-y: auto; padding: 2px;`
const InspectorCol = styled(Card)`flex: 1; min-width: 0; min-height: 0; padding: 0; display: flex; flex-direction: column; overflow: hidden;`
const InspectorHead = styled.div`
  display: flex; align-items: center; gap: 8px; padding: 10px 14px; border-bottom: 1px solid ${colors.border}; background: ${colors.bg.input}; flex-wrap: wrap;
  & .name { flex: 1; min-width: 120px; font-weight: 600; color: ${colors.text.primary}; font-family: ${fonts.sans}; }
  & .id { font-family: ${fonts.mono}; font-weight: 400; color: ${colors.text.muted}; font-size: ${fontSize.sm}; margin-left: 8px; }
`
const InspectorBody = styled.div`flex: 1; min-height: 0; overflow-y: auto; padding: 14px;`
// Cap the inspector form's width so on a wide screen the inputs aren't half-a-page wide. The
// container still flexes (it can be narrower); this is just the upper bound.
const InspectorInner = styled.div`max-width: 720px;`
const AppHint = styled.div`font-size: ${fontSize.micro}; color: ${colors.text.muted}; margin: 4px 0 14px; line-height: 1.4;`
// The application's own line, above its entries: picked, the application's settings show beside.
const AppLine = styled.button<{ $on?: boolean }>`
  display: flex; align-items: baseline; gap: 6px; width: 100%; padding: 6px 8px; text-align: left; cursor: pointer;
  background: ${({ $on }) => ($on ? colors.blue.bg : 'transparent')};
  border: 1px solid ${({ $on }) => ($on ? colors.blue.border : 'transparent')}; border-radius: ${radius.sm};
  font-family: ${fonts.sans}; font-size: ${fontSize.base}; color: ${colors.text.primary};
  & .name { font-weight: 600; }
  & .count { color: ${colors.text.muted}; font-size: ${fontSize.sm}; }
  &:hover { background: var(--hover-subtle); }
`
// The row shows [chev] [icon] [label] [id]  · on hover an overlay [actions] fades in. The id and
// actions are LAYOUT-stable — actions are absolutely positioned over the right edge with
// `opacity` for show/hide, the id fades the opposite way. No `display` toggles, so the row
// doesn't reflow on hover (which would cause the flicker / "elements jumping" effect).
const TreeRow = styled.button<{ $active?: boolean; $depth: number }>`
  position: relative;
  display: flex; align-items: center; gap: 4px; width: 100%; padding: 5px 8px; padding-left: calc(${({ $depth }) => $depth * 16}px + 8px);
  text-align: left; border: 1px solid ${({ $active }) => ($active ? colors.blue.border : 'transparent')};
  background: ${({ $active }) => ($active ? colors.blue.bg : 'transparent')};
  color: ${({ $active }) => ($active ? colors.blue.main : colors.text.secondary)};
  font-size: ${fontSize.sm}; font-family: ${fonts.sans}; border-radius: ${radius.sm}; cursor: pointer;
  & .chev { width: 14px; flex-shrink: 0; color: ${colors.text.muted}; display: inline-flex; align-items: center; justify-content: center; }
  & .icon { flex-shrink: 0; color: ${colors.text.muted}; }
  & .lbl { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .id  {
    font-size: ${fontSize.micro}; color: ${colors.text.muted}; font-family: ${fonts.mono}; margin-left: 6px; flex-shrink: 0;
    transition: opacity 0.12s ease;
  }
  & .actions {
    position: absolute; right: 6px; top: 50%; transform: translateY(-50%);
    display: inline-flex; align-items: center; gap: 2px; flex-shrink: 0;
    opacity: 0; pointer-events: none;
    background: var(--hover-subtle); border-radius: ${radius.sm}; padding: 2px;
    transition: opacity 0.12s ease;
  }
  & .grip { flex-shrink: 0; color: ${colors.text.muted}; cursor: grab; opacity: 0.35; }
  &:hover .grip { opacity: 1; }
  &[data-dragged='true'] { opacity: 0.4; }
  /* where a dragged row would land: a line above, a line below, or the whole row (into this folder) */
  &[data-drop='before']::before, &[data-drop='after']::after {
    content: ''; position: absolute; left: 6px; right: 6px; height: 3px; border-radius: 2px; background: ${colors.blue.main};
  }
  &[data-drop='before']::before { top: -2px; }
  &[data-drop='after']::after { bottom: -2px; }
  &[data-drop='into'] { border-color: ${colors.blue.main}; background: ${colors.blue.bg}; }
  &:hover { background: var(--hover-subtle); color: ${colors.text.primary}; }
  &:hover .id, &:focus-within .id { opacity: 0; }
  &:hover .actions, &:focus-within .actions { opacity: 1; pointer-events: auto; }
`
const IconBtn = styled.span`
  display: inline-flex; align-items: center; justify-content: center; width: 22px; height: 22px;
  border-radius: ${radius.sm}; color: ${colors.text.muted}; cursor: pointer;
  &:hover { color: ${colors.text.primary}; background: var(--hover-subtle); }
`
const NavSearch = styled.div`
  display: flex; align-items: center; gap: 6px; height: 28px; padding: 0 8px; margin-bottom: 2px;
  border: 1px solid ${colors.border}; border-radius: ${radius.sm}; background: ${colors.bg.input}; color: ${colors.text.muted};
  & input { flex: 1; min-width: 0; border: none; background: transparent; outline: none; color: ${colors.text.primary}; font-size: ${fontSize.sm}; font-family: ${fonts.sans}; &::placeholder { color: ${colors.text.muted}; } }
`

// what an item opens, as its line's icon
const KIND_ICON: Record<string, ReactElement> = {
  screen: <Table size={14} />, dashboard: <LayoutDashboard size={14} />, job: <Workflow size={14} />,
  query: <Database size={14} />, endpoint: <Globe size={14} />, page: <AppWindow size={14} />,
}

// ── helpers ──────────────────────────────────────────────────────────────────
const isFolder = (it: MenuItem) => !it.type

/** Group children by parent id (and a special `null` bucket for top-level). Preserves the order
 *  of `items[]`, which is what's rendered top-down — every move operation mutates that order. */
function groupByParent(items: MenuItem[]): Map<string | null, MenuItem[]> {
  const out = new Map<string | null, MenuItem[]>()
  for (const it of items) {
    const k = it.parent ?? null
    if (!out.has(k)) out.set(k, [])
    out.get(k)!.push(it)
  }
  return out
}

/** Find the indices of `id`'s direct neighbours among siblings — `previous` and `next` (`null`
 *  when at the start/end). Used by move ↑/↓ / indent (which reparents under the previous sibling). */
function findSiblings(items: MenuItem[], id: string): { current: number; previous: string | null; next: string | null } {
  const idx = items.findIndex((it) => it.id === id)
  if (idx < 0) return { current: -1, previous: null, next: null }
  const cur = items[idx]
  const parent = cur.parent ?? null
  let prev: string | null = null
  let nxt: string | null = null
  let found = false
  for (let i = 0; i < items.length; i++) {
    const it = items[i]
    if ((it.parent ?? null) !== parent) continue
    if (it.id === id) { found = true; continue }
    if (!found) prev = it.id
    else if (nxt === null) nxt = it.id
  }
  return { current: idx, previous: prev, next: nxt }
}

/** Move `id`'s row in `items[]` so it lands immediately after `targetId` (or before, for `dir=before`).
 *  We move the *whole subtree* together — collect descendants first, splice them as one block.
 *  Without this, moving a folder up would leave its children behind in the flat order. */
function moveBlock(items: MenuItem[], id: string, targetId: string, dir: 'before' | 'after'): MenuItem[] {
  const block = collectSubtree(items, id)
  const blockIds = new Set(block.map((b) => b.id))
  const without = items.filter((it) => !blockIds.has(it.id))
  const ti = without.findIndex((it) => it.id === targetId)
  if (ti < 0) return items
  const insertAt = dir === 'after' ? ti + 1 : ti
  return [...without.slice(0, insertAt), ...block, ...without.slice(insertAt)]
}

function collectSubtree(items: MenuItem[], rootId: string): MenuItem[] {
  const out: MenuItem[] = []
  const root = items.find((it) => it.id === rootId)
  if (!root) return out
  out.push(root)
  const queue: string[] = [rootId]
  const seen = new Set<string>([rootId])
  while (queue.length) {
    const pid = queue.shift()!
    for (const it of items) {
      if (it.parent === pid && !seen.has(it.id)) {
        out.push(it)
        seen.add(it.id)
        queue.push(it.id)
      }
    }
  }
  return out
}

function removeSubtree(items: MenuItem[], rootId: string): MenuItem[] {
  const drop = new Set(collectSubtree(items, rootId).map((b) => b.id))
  return items.filter((it) => !drop.has(it.id))
}

/** All ids that would become circular if we reparent `id` to them — `id` itself + its descendants. */
function descendantIds(items: MenuItem[], id: string): Set<string> {
  return new Set(collectSubtree(items, id).map((b) => b.id))
}

/** A fresh, unique id within `items`, derived from `seed` (a label or just "new"). */
function freshId(items: MenuItem[], seed: string): string {
  const base = seed.toLowerCase().replace(/[^a-z0-9_]/g, '_').replace(/_+/g, '_').replace(/^_|_$/g, '') || 'new'
  if (!items.some((it) => it.id === base)) return base
  for (let i = 2; i < 1000; i++) {
    const cand = `${base}_${i}`
    if (!items.some((it) => it.id === cand)) return cand
  }
  return `${base}_${Date.now()}`
}

// ── component ────────────────────────────────────────────────────────────────
// an application's name and group in the other languages: kept flat in menus.toml (l = {fr = "…"}, group_l = {fr =
// "…"}), shown by LocalizedTexts as {fr: {label, group}}
function appTexts(app: AppMenu): Record<string, Record<string, unknown>> | undefined {
  const out: Record<string, Record<string, unknown>> = {}
  for (const [lang, v] of Object.entries(app.l ?? {})) (out[lang] ??= {}).label = v
  for (const [lang, v] of Object.entries(app.group_l ?? {})) (out[lang] ??= {}).group = v
  return Object.keys(out).length ? out : undefined
}
function appTextsBack(next: Record<string, Record<string, unknown>> | undefined): Pick<AppMenu, 'l' | 'group_l'> {
  const l: Record<string, string> = {}, group: Record<string, string> = {}
  for (const [lang, v] of Object.entries(next ?? {})) {
    if (typeof v.label === 'string' && v.label) l[lang] = v.label
    if (typeof v.group === 'string' && v.group) group[lang] = v.group
  }
  return { l: Object.keys(l).length ? l : undefined, group_l: Object.keys(group).length ? group : undefined }
}

export default function MenusBuilder({ app: openOn }: { app?: string | null } = {}) {
  const { t } = useTranslation()
  const modals = useModals()
  // Aliased — this component already has a local ``currentApp`` (the selected app's menu tree).
  const { focusApp: workspaceApp } = useWorkspace()
  const [schemas, setSchemas] = useState<ConfigSchemas | null>(null)
  // Read-only — the inspector's CONNECTOR / TARGET dropdowns pull from here. Loaded alongside
  // the menus + schema so the framework-enum augmentation can offer real query / endpoint names.
  const [connectors, setConnectors] = useState<Record<string, Record<string, unknown>> | null>(null)
  // Designed screens, by app → id → screen. Feeds the target dropdown for ``screen`` menu items.
  const [screens, setScreens] = useState<ScreensDoc['screens'] | null>(null)
  const [dashboards, setDashboards] = useState<DashboardsDoc['dashboards'] | null>(null)
  const [jobs, setJobs] = useState<{ id: string; description?: string | null }[]>([])
  const [apps, setApps] = useState<AppsMap | null>(null)
  const [original, setOriginal] = useState('')
  const [selApp, setSelApp] = useState<string | null>(null)
  const [selItem, setSelItem] = useState<string | null>(null)
  // drag and drop in the tree: the row being dragged, and where it would land
  const dragId = useRef<string | null>(null)
  const [dragged, setDragged] = useState<string | null>(null)
  const [dropAt, setDropAt] = useState<{ id: string; where: DropWhere } | null>(null)
  const [usagesTarget, setUsagesTarget] = useState<FindUsagesTarget | null>(null)
  const [depsSeeds, setDepsSeeds] = useState<DependencySeed[] | null>(null)
  const [expanded, setExpanded] = useState<Set<string>>(new Set())
  const [treeQ, setTreeQ] = useState('')
  const [error, setError] = useState<string | null>(null)
  // a save the server refused: its problems one by one, each opening the entry it is in
  const [failure, setFailure] = useState<SaveFailure | null>(null)
  const pendingOpen = useRef<{ id: string; expand: string[] } | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [addScopeOpen, setAddScopeOpen] = useState(false)

  const load = () => {
    setError(null); setStatus(null)
    Promise.all([
      api.get<ConfigSchemas>('/admin/config/schema'),
      api.get<MenusDoc>('/admin/config/menus/parsed'),
      api.get<ConnectorsDoc>('/admin/config/connectors/parsed'),
      // Screens feed the ``screen`` menu-item target dropdown. Non-fatal — a failure just leaves
      // that dropdown empty (the operator can still wire ``query`` / ``endpoint`` targets).
      api.get<ScreensDoc>('/admin/config/screens/parsed').catch((): ScreensDoc => ({ path: '', screens: {} })),
      // Dashboards feed the ``dashboard`` target dropdown the same way (non-fatal too).
      api.get<DashboardsDoc>('/admin/config/dashboards/parsed').catch((): DashboardsDoc => ({ path: '', dashboards: {} })),
      // The nomaflow jobs feed the ``job`` target dropdown (non-fatal: nomaflow may be off).
      api.get<{ jobs: { id: string; description?: string | null }[] }>('/admin/jobs').catch(() => ({ jobs: [] })),
    ])
      .then(([s, d, c, sc, db, jb]) => {
        setSchemas(s); setApps(d.menus); setOriginal(JSON.stringify(d.menus))
        setConnectors(c.connectors)
        setScreens(sc.screens)
        setDashboards(db.dashboards)
        setJobs(jb.jobs)
        setSelApp((cur) => (cur && d.menus[cur] ? cur : (openOn && d.menus[openOn] ? openOn : workspaceApp && d.menus[workspaceApp] ? workspaceApp : Object.keys(d.menus)[0] ?? null)))
      })
      .catch((e) => setError(e instanceof ApiError ? (e.status === 403 ? t('settings.superuserRequired') : e.message) : String(e)))
  }
  // eslint-disable-next-line react-hooks/exhaustive-deps -- loaded on open (and a language change): the workspace's app only picks the first selection — following it would reload the editor and lose unsaved edits
  useEffect(load, [t])
  useEffect(() => {
    // another application: nothing picked — unless a problem of a refused save asked for one of its entries
    const asked = pendingOpen.current
    pendingOpen.current = null
    setSelItem(asked?.id ?? null); setTreeQ(''); setExpanded(new Set(asked?.expand ?? []))
  }, [selApp])

  const dirty = useMemo(() => apps != null && JSON.stringify(apps) !== original, [apps, original])
  useDirtyGuard(dirty)          // the shell asks before a closed tab or a reload loses these edits

  // Tree filter: matched rows + their ancestors. Hook MUST stay above the early returns below so
  // it runs on every render (otherwise React #310 — the hook count changes between the loading
  // and loaded renders). Source from raw state so it handles the null cases.
  const matchedIds = useMemo(() => {
    if (!apps || !selApp) return null
    const items: MenuItem[] = apps[selApp]?.items ?? []
    const needle = treeQ.trim().toLowerCase()
    if (!needle) return null
    const direct = new Set(
      items.filter((it) => it.id.toLowerCase().includes(needle) || it.label.toLowerCase().includes(needle)).map((it) => it.id),
    )
    let changed = true
    while (changed) {
      changed = false
      for (const it of items) {
        if (direct.has(it.id) && it.parent && !direct.has(it.parent)) {
          direct.add(it.parent); changed = true
        }
      }
    }
    return direct
  }, [apps, selApp, treeQ])

  // Augment the framework enums with the three menus-specific data-driven dropdowns the inspector
  // needs. All three are recomputed when the selected item changes (because `target` depends on
  // *that* item's `type` + `connector`, `parent` excludes the item's own descendants, etc.).
  // Kept above the early returns so the hook count stays stable across loading / loaded renders.
  const augmentedEnums: FrameworkEnums | null = useMemo(() => {
    if (!schemas) return null
    const base: FrameworkEnums = { ...(schemas.framework_enums ?? {}) }

    // CONNECTOR_NAMES — every connector defined in connectors.toml, ordered. Used by the menu
    // item's `connector` field (blank → the app's own connector, which is the convention).
    const connNames = connectors ? Object.keys(connectors).sort() : []
    base.CONNECTOR_NAMES = {
      label: 'Connectors',
      values: connNames.map((n) => ({ value: n, label: n })),
    }

    // MENU_PARENT_IDS — every item in the current app *except* the selected one's descendants
    // (which would form a cycle) and the item itself. Folders are surfaced first (they're the
    // intended parents); leaves still appear because v2 lets any item host children.
    const appItems: MenuItem[] = (apps && selApp) ? (apps[selApp]?.items ?? []) : []
    const forbidden = selItem ? descendantIds(appItems, selItem) : new Set<string>()
    const parentValues: { value: string; label: string }[] = []
    for (const it of appItems) {
      if (forbidden.has(it.id)) continue
      const isFolderRow = !it.type
      parentValues.push({ value: it.id, label: it.label || it.id, ...(isFolderRow ? {} : { /* leaf */ }) })
    }
    base.MENU_PARENT_IDS = { label: 'Available parents', values: parentValues }

    // MENU_TARGETS — *tables* (the read query for each base name, grouped by suffix) plus loose
    // non-CRUD queries, OR endpoints. type=query → group the SQL connector's queries by table
    // (the same `<base>_<get|put|post|delete>` rule the connector Tables view uses); the dropdown
    // row shows mono="F0005" + label="Address Book Master" but stores value="f0005_get" — so the
    // user picks the *screen* not a specific CRUD slot. Loose queries (no CRUD suffix — bespoke
    // SELECTs that don't fit the table convention) are listed after the tables. type=endpoint →
    // a flat list of endpoints (no table grouping there). Empty for folders.
    const selRec = appItems.find((it) => it.id === selItem)
    const connKey = (typeof selRec?.connector === 'string' && selRec.connector) ? selRec.connector : selApp
    const conn = connectors && connKey ? connectors[connKey] : undefined
    const targets: { value: string; label: string; mono?: string }[] = []
    if (selRec?.type === 'screen') {
      // Designed screens for this app — the screen is where columns / filters / the dialog live,
      // so it's the preferred menu destination. The stored ``target`` is the SCREEN ID (so two
      // screens on the same read query stay distinct); the runtime resolves it to its route.
      const appScreens = (screens && connKey ? screens[connKey] : undefined) ?? {}
      for (const [sid, scr] of Object.entries(appScreens)) {
        const lbl = typeof scr?.label === 'string' && scr.label ? scr.label : sid
        targets.push({ value: sid, label: lbl, mono: sid })
      }
      targets.sort((a, b) => (a.mono ?? a.value).localeCompare(b.mono ?? b.value))
    } else if (selRec?.type === 'query' && conn?.type === 'sql') {
      // Navigable targets only: each table's read (`<base>_get`) and the standalone custom
      // queries. Sequences / lookups are internal value-sources (never a menu destination), so
      // they're excluded. Sorted by name.
      const tables = Array.isArray(conn.tables) ? (conn.tables as Record<string, unknown>[]) : []
      for (const tb of tables) {
        if (!tb.get) continue   // a table without a read isn't a viewable target
        const name = `${tb.name}_get`
        const desc = typeof tb.description === 'string' ? tb.description : (typeof tb.label === 'string' ? tb.label : '')
        targets.push({ value: name, label: desc || String(tb.name), mono: String(tb.name) })
      }
      const customs = Array.isArray(conn.queries) ? (conn.queries as Record<string, unknown>[]) : []
      for (const q of customs) {
        const name = typeof q.name === 'string' ? q.name : ''
        if (!name) continue
        const desc = typeof q.description === 'string' ? q.description : (typeof q.label === 'string' ? q.label : '')
        targets.push({ value: name, label: desc || name, mono: name })
      }
      targets.sort((a, b) => (a.mono ?? a.value).localeCompare(b.mono ?? b.value))
    } else if (selRec?.type === 'endpoint' && conn?.type === 'api') {
      const es = Array.isArray(conn.endpoints) ? (conn.endpoints as Record<string, unknown>[]) : []
      for (const e of es) {
        const name = typeof e?.name === 'string' ? e.name : ''
        if (!name) continue
        const desc = typeof e?.description === 'string' ? e.description : (typeof e?.label === 'string' ? e.label : '')
        targets.push({ value: name, label: desc || name })
      }
    } else if (selRec?.type === 'dashboard') {
      // Every dashboard, by its qualified id ``<scope>.<id>`` (what the runtime routes on and what
      // ``target`` stores); the app's own scope first, the others after.
      for (const [scope, byId] of Object.entries(dashboards ?? {})) {
        for (const [did, dash] of Object.entries(byId ?? {})) {
          const lbl = typeof dash?.label === 'string' && dash.label ? dash.label : did
          targets.push({ value: `${scope}.${did}`, label: lbl, mono: `${scope}.${did}` })
        }
      }
      targets.sort((a, b) => {
        const own = (v: string) => (selApp && v.startsWith(`${selApp}.`) ? 0 : 1)
        return own(a.value) - own(b.value) || a.value.localeCompare(b.value)
      })
    } else if (selRec?.type === 'job') {
      // Every nomaflow job by id (the user page runs it; the first line of its description labels it).
      for (const j of jobs) targets.push({ value: j.id, label: (j.description || j.id).split('\n')[0], mono: j.id })
      targets.sort((a, b) => a.value.localeCompare(b.value))
    }
    // MENU_TARGET_PARAMS — what the entry may give a fixed value to: the filters of the screen it
    // opens, the declared parameters of the query it opens (services/freeMap.ts)
    const targetScreen = selRec?.type === 'screen' && connKey && selRec.target ? screens?.[connKey]?.[selRec.target] : undefined
    base.MENU_TARGET_PARAMS = {
      label: t('settings.menus.paramName'),
      values: targetParamNames(selRec, targetScreen as { columns?: { name?: unknown; filter?: unknown }[] } | undefined, conn)
        .map((n) => ({ value: n, label: n })),
    }
    base.MENU_TARGETS = {
      label: selRec?.type === 'endpoint'
        ? `Endpoints — ${connKey ?? ''}`
        : selRec?.type === 'screen'
          ? `Screens — ${connKey ?? ''}`
          : selRec?.type === 'dashboard'
            ? 'Dashboards'
            : selRec?.type === 'job'
              ? 'Jobs'
              : `Queries — ${connKey ?? ''}`,
      values: targets,
    }

    return base
  }, [schemas, connectors, screens, dashboards, apps, selApp, selItem, jobs, t])

  if (error && !apps) return <Banner $tone="error">{error}</Banner>
  if (!apps || !schemas) return <Centered />

  const menusSchema = schemas.menus
  const defs = (menusSchema?.$defs ?? {}) as Record<string, JsonSchema>
  const menuItemSchema: JsonSchema | null = defs.MenuItem ?? null
  // Alphabetical sort for the scope-chip strip — operators expect a stable, predictable order.
  // **Tree items WITHIN an app are NOT sorted** — operators set the menu order explicitly via
  // the up / down / indent / outdent buttons on each row (the byParent groups + renderRow walks
  // keep their authored position).
  const appNames = Object.keys(apps).sort((a, b) => a.localeCompare(b))

  const currentApp: AppMenu | null = selApp ? apps[selApp] ?? null : null
  const items: MenuItem[] = currentApp?.items ?? []
  const byParent = groupByParent(items)

  const selItemRec = items.find((it) => it.id === selItem) ?? null

  // ── mutations: every helper returns a new apps map ────────────────────────
  const updateApp = (name: string, next: AppMenu) =>
    setApps((p) => ({ ...(p ?? {}), [name]: next }))
  const updateItems = (next: MenuItem[]) =>
    selApp && currentApp && updateApp(selApp, { ...currentApp, items: next })

  // "Add scope" = give an existing connector a menu. An app *is* a connector with a
  // `[menus.<connector>]`, so we never invent a free-form name (that produced an orphan menu with
  // no backing connector). The AddScopeModal offers the connectors that don't have a menu yet;
  // picking one adds an empty `[menus.<connector>]`.
  const addScopeCandidates = Object.keys(connectors ?? {}).filter((c) => !(apps ?? {})[c]).sort()
  const onPickScope = (pick: string) => {
    setApps((p) => ({ ...(p ?? {}), [pick]: { items: [] } }))
    setSelApp(pick); setStatus(null)
  }
  // Delete app is gone — the connector cascade (Liberty Next → Build → Connectors → Delete) is the single
  // path that removes a connector and everything keyed under it (menu, screens, charts, …).
  // Revert pending tree edits to the last loaded state.
  const discard = () => {
    if (!original) return
    try { setApps(JSON.parse(original) as AppsMap); setStatus(null); setError(null) } catch { /* ignore */ }
  }
  const renameItem = async (oldId: string, newId: string) => {
    if (!newId || newId === oldId) return
    if (items.some((it) => it.id === newId)) {
      await modals.alert({
        title: t('settings.menus.app.add'),
        message: t('settings.menus.item.idExists', { id: newId }),
        variant: 'danger',
      })
      return
    }
    updateItems(items.map((it) => {
      const next: MenuItem = { ...it }
      if (next.id === oldId) next.id = newId
      if (next.parent === oldId) next.parent = newId
      return next
    }))
    setSelItem(newId)
  }
  const patchItem = (id: string, patch: Partial<MenuItem>) => {
    if ('id' in patch && patch.id !== id) { renameItem(id, patch.id!); return }
    updateItems(items.map((it) => (it.id === id ? { ...it, ...patch } : it)))
  }
  const addItem = (kind: 'folder' | 'leaf', parent: string | null = null) => {
    const seed = kind === 'folder' ? 'folder' : 'item'
    const newId = freshId(items, seed)
    const next: MenuItem = kind === 'folder'
      ? { id: newId, label: seed, parent: parent ?? undefined }
      : { id: newId, label: seed, type: 'query', target: '', parent: parent ?? undefined }
    // Insert right after the last child of `parent` so it appears in place; otherwise at the end.
    const lastChild = [...items].reverse().find((it) => (it.parent ?? null) === parent)
    if (lastChild) {
      updateItems(moveBlock([...items, next], newId, lastChild.id, 'after'))
    } else {
      updateItems([...items, next])
    }
    if (parent) setExpanded((s) => new Set([...s, parent]))
    setSelItem(newId)
  }
  // Clone the selected item — folders clone their entire subtree, leaves clone alone. Prompts
  // for the new id (with the usual validation).
  const cloneItem = async (oldId: string) => {
    const src = items.find((it) => it.id === oldId)
    if (!src) return
    const existing = items.map((it) => it.id)
    const next = (await modals.prompt({
      title: t('common.clone'),
      message: t('settings.menus.item.clonePrompt', { name: oldId }),
      defaultValue: suggestCloneId(oldId, existing),
      submitLabel: t('common.clone'),
      validate: (v) => validateId({ kind: 'menu_item', proposed: v, existing, mode: 'clone' }),
    }))?.trim()
    if (!next) return
    const subtree = collectSubtree(items, oldId)
    // Build an id-map for the subtree so internal parent refs follow the rename.
    const idMap: Record<string, string> = { [oldId]: next }
    for (const it of subtree) {
      if (it.id === oldId) continue
      idMap[it.id] = freshId([...items, ...Object.values(idMap).map((id) => ({ id }) as MenuItem)], `${it.id}_copy`)
    }
    const cloned: MenuItem[] = subtree.map((it) => ({
      ...JSON.parse(JSON.stringify(it)),
      id: idMap[it.id],
      parent: it.id === oldId ? src.parent : idMap[it.parent!],
    }))
    updateItems([...items, ...cloned])
    setSelItem(next); setStatus(null)
  }
  const removeItem = async (id: string) => {
    const rec = items.find((it) => it.id === id)
    if (!rec) return
    const hasChildren = items.some((it) => it.parent === id)
    if (hasChildren) {
      const ok = await modals.confirm({
        title: t('common.delete'),
        message: t('settings.menus.item.confirmDeleteSubtree', { name: rec.label || rec.id }),
        variant: 'danger',
        confirmLabel: t('common.delete'),
      })
      if (!ok) return
    }
    updateItems(removeSubtree(items, id))
    if (selItem === id) setSelItem(null)
  }
  // ── drag and drop: a row dragged onto another goes before it, after it, or into it ──
  const endDrag = () => { dragId.current = null; setDragged(null); setDropAt(null) }
  const zoneOf = (target: MenuItem, e: React.DragEvent<HTMLElement>): DropWhere | null => {
    const from = dragId.current
    if (!from || from === target.id) return null
    const box = e.currentTarget.getBoundingClientRect()
    const where = dropZone(e.clientY, box.top, box.height, isFolder(target))
    return dropInTree(items, from, target.id, where) === items ? null : where      // nothing to do there
  }
  const onRowDragOver = (target: MenuItem, e: React.DragEvent<HTMLElement>) => {
    if (!dragId.current) return
    const where = zoneOf(target, e)
    if (where) e.preventDefault()
    setDropAt((cur) => (!where ? null : cur && cur.id === target.id && cur.where === where ? cur : { id: target.id, where }))
  }
  const onRowDrop = (target: MenuItem, e: React.DragEvent<HTMLElement>) => {
    const from = dragId.current
    const where = zoneOf(target, e)
    if (from && where) {
      e.preventDefault()
      updateItems(dropInTree(items, from, target.id, where))
      if (where === 'into') setExpanded((x) => new Set([...x, target.id]))
    }
    endDrag()
  }
  const moveItem = (id: string, dir: 'up' | 'down') => {
    const sib = findSiblings(items, id)
    if (dir === 'up' && sib.previous) updateItems(moveBlock(items, id, sib.previous, 'before'))
    else if (dir === 'down' && sib.next) updateItems(moveBlock(items, id, sib.next, 'after'))
  }
  const indentItem = (id: string) => {
    // Reparent under the previous sibling. The previous sibling becomes a folder *de facto* —
    // we don't auto-clear its type, so an item with type "query" + children is still allowed
    // by the schema (the runtime treats it as a leaf, but the builder shows nested rows
    // anyway — leave the validation to the user).
    const sib = findSiblings(items, id)
    if (!sib.previous) return
    patchItem(id, { parent: sib.previous })
    setExpanded((s) => new Set([...s, sib.previous!]))
  }
  const outdentItem = (id: string) => {
    const rec = items.find((it) => it.id === id); if (!rec || !rec.parent) return
    const parent = items.find((it) => it.id === rec.parent); if (!parent) return
    patchItem(id, { parent: parent.parent ?? undefined })
  }

  async function save() {
    if (!apps) return
    setError(null); setStatus(null); setFailure(null)
    // The cheap checks first: what the server would refuse is said at once, on its entry.
    const issues = checkMenus(apps)
    if (issues.length) {
      const problems: SaveProblem[] = issues.map((issue) => {
        const rec = apps[issue.app]?.items?.[issue.index]
        return {
          path: ['menus', issue.app, 'items', issue.index, issue.code === 'target' ? 'target' : issue.code === 'parent' ? 'parent' : 'id'],
          where: t('settings.menus.checks.entry', { app: issue.app, label: rec?.label || rec?.id || issue.name }),
          message: t(`settings.menus.checks.${issue.code}`, { name: issue.name }), code: 'check',
        }
      })
      setFailure({ message: problems.map((p) => `${p.where} ${p.message}`).join('\n'), problems })
      return
    }
    setBusy(true)
    try {
      await api.put<{ saved: boolean }>('/admin/config/menus/parsed', { menus: cleanMenus(apps) })
      await api.post<{ menu_apps: string[] }>('/admin/reload')
      setStatus(t('settings.menus.saved'))
      load()
    } catch (e) {
      setFailure(failureOf(e))
    } finally { setBusy(false) }
  }
  // "Open" on a problem of a refused save: the entry it is in, shown in the tree and beside it.
  const problemOpener = (p: SaveProblem): (() => void) | null => {
    const target = targetOf('menus', p.path)
    const list = target?.scope ? apps?.[target.scope]?.items : undefined
    const rec = list && target?.index !== undefined ? list[target.index] : undefined
    if (!target?.scope || !list) return null
    const scope = target.scope
    if (!rec) return scope === selApp ? null : () => setSelApp(scope)
    const expand: string[] = []
    for (let up = rec.parent; up && !expand.includes(up); up = list.find((it) => it.id === up)?.parent) expand.push(up)
    return () => {
      if (scope === selApp) { setTreeQ(''); setExpanded((s) => new Set([...s, ...expand])); setSelItem(rec.id) }
      else { pendingOpen.current = { id: rec.id, expand }; setSelApp(scope) }
    }
  }

  // ── tree rendering ────────────────────────────────────────────────────────
  const renderRow = (it: MenuItem, depth: number): ReactElement | null => {
    if (matchedIds && !matchedIds.has(it.id)) return null
    const folder = isFolder(it)
    const kids = byParent.get(it.id) ?? []
    const open = expanded.has(it.id)
    const sib = findSiblings(items, it.id)
    const isSel = it.id === selItem
    const icon = folder
      ? (open ? <FolderOpen size={14} /> : <Folder size={14} />)
      : (KIND_ICON[itemKind(it)] ?? <FileText size={14} />)
    return (
      <div key={it.id}>
        <TreeRow type="button" $active={isSel} $depth={depth} data-item={it.id}
          draggable={!matchedIds} data-dragged={dragged === it.id || undefined} data-drop={dropAt?.id === it.id ? dropAt.where : undefined}
          onDragStart={(e) => { dragId.current = it.id; setDragged(it.id); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', it.id) }}
          onDragOver={(e) => onRowDragOver(it, e)} onDrop={(e) => onRowDrop(it, e)} onDragEnd={endDrag}
          onClick={() => setSelItem(it.id)}
          onDoubleClick={() => { if (folder) setExpanded((s) => { const n = new Set(s); n.has(it.id) ? n.delete(it.id) : n.add(it.id); return n }) }}
        >
          <span className="chev" onClick={(e) => { e.stopPropagation(); if (kids.length) setExpanded((s) => { const n = new Set(s); n.has(it.id) ? n.delete(it.id) : n.add(it.id); return n }) }}>
            {kids.length > 0 ? (open ? <ChevronDown size={12} /> : <ChevronRight size={12} />) : null}
          </span>
          {!matchedIds && <GripVertical size={12} className="grip" />}
          <span className="icon">{icon}</span>
          <span className="lbl">{it.label || <em style={{ color: colors.text.muted }}>(no label)</em>}</span>
          <span className="id">{it.id}</span>
          <span className="actions" onClick={(e) => e.stopPropagation()}>
            <IconBtn role="button" title={t('settings.menus.tree.up')} aria-disabled={!sib.previous} onClick={() => sib.previous && moveItem(it.id, 'up')} style={{ opacity: sib.previous ? 1 : 0.3 }}><ArrowUp size={12} /></IconBtn>
            <IconBtn role="button" title={t('settings.menus.tree.down')} aria-disabled={!sib.next} onClick={() => sib.next && moveItem(it.id, 'down')} style={{ opacity: sib.next ? 1 : 0.3 }}><ArrowDown size={12} /></IconBtn>
            <IconBtn role="button" title={t('settings.menus.tree.indent')} aria-disabled={!sib.previous} onClick={() => sib.previous && indentItem(it.id)} style={{ opacity: sib.previous ? 1 : 0.3 }}><ArrowRight size={12} /></IconBtn>
            <IconBtn role="button" title={t('settings.menus.tree.outdent')} aria-disabled={!it.parent} onClick={() => it.parent && outdentItem(it.id)} style={{ opacity: it.parent ? 1 : 0.3 }}><ArrowLeft size={12} /></IconBtn>
            <IconBtn role="button" title={t('settings.menus.tree.addChild')} onClick={() => addItem('leaf', it.id)}><Plus size={12} /></IconBtn>
            <IconBtn role="button" title={t('common.delete')} onClick={() => removeItem(it.id)}><Trash2 size={12} /></IconBtn>
          </span>
        </TreeRow>
        {kids.length > 0 && (open || !!matchedIds) && (
          <div>
            {kids.map((c) => renderRow(c, depth + 1))}
          </div>
        )}
      </div>
    )
  }

  return (
    <FrameworkEnumsContext.Provider value={augmentedEnums}>
    <Shell>
      {/* One consolidated top toolbar — config path + status on the left, scope chips (apps) and
          every action (Add app · Delete app · Save · Reload) inline on the right. Replaces the
          old "scope bar at top + bottom Save Row" split — the operator never has to scroll past a
          long tree to reach Save / Reload. The optional search box appears next to the chips when
          there are more than ~6 apps. */}
      <ScopeRow
        scopes={appNames.map((n) => ({ value: n, label: n }))}
        value={selApp ?? ''}
        onChange={(v) => { setSelApp(v); setStatus(null) }}
        onAddScope={() => setAddScopeOpen(true)}
      />
      <HeaderActions>
        {dirty && <span style={{ color: colors.text.muted, fontSize: fontSize.sm }}>{t('settings.unsaved')}</span>}
        <Button $variant="ghost" $size="sm" onClick={() => addItem('folder')} disabled={!selApp}>
          <Plus size={13} /> {t('settings.menus.tree.addFolder')}
        </Button>
        <Button $variant="ghost" $size="sm" onClick={() => addItem('leaf')} disabled={!selApp}>
          <Plus size={13} /> {t('settings.menus.tree.addLeaf')}
        </Button>
        <Button $variant="ghost" $size="sm" onClick={discard} disabled={busy || !dirty}>
          <Undo2 size={13} /> {t('common.discard')}
        </Button>
        <Button $variant="primary" $size="sm" onClick={save} disabled={busy || !dirty}>
          {busy ? <SpinnerRing size={13} thickness={2} /> : <Save size={13} />} {t('common.save')}
        </Button>
      </HeaderActions>
      {status && <Banner $tone="ok">{status}</Banner>}
      {error && <Banner $tone="error">{error}</Banner>}
      <SaveProblems failure={failure} opener={problemOpener} />
      {selApp && currentApp ? (
        <Stack gap={12} style={{ flex: 1, minHeight: 0 }}>
          <TreeSplit>
                <TreeCol>
                  {/* the application itself is picked from its line: its own settings show beside, as an entry's do */}
                  <AppLine type="button" $on={!selItemRec} data-app-line onClick={() => setSelItem(null)} title={t('settings.menus.app.open')}>
                    <span className="name">{currentApp.label || selApp}</span>
                    <span className="count">· {items.length} {t('settings.menus.item.count', { count: items.length })}</span>
                  </AppLine>
                  <NavSearch>
                    <Search size={13} />
                    <input value={treeQ} onChange={(e) => setTreeQ(e.target.value)} placeholder={t('settings.menus.tree.filterPlaceholder', { count: items.length })} />
                  </NavSearch>
                  <TreeBox>
                    {(byParent.get(null) ?? []).map((it) => renderRow(it, 0))}
                    {items.length === 0 && <Empty>{t('settings.menus.tree.empty')}</Empty>}
                  </TreeBox>
                </TreeCol>
                <InspectorCol>
                  {selItemRec && menuItemSchema ? (
                    <>
                      <InspectorHead>
                        <span className="name">{selItemRec.label || selItemRec.id}<span className="id">{selItemRec.id}</span></span>
                        <Tag $tone={isFolder(selItemRec) ? 'orange' : 'blue'}>{itemKind(selItemRec) === 'folder' || itemKind(selItemRec) in KIND_ICON ? t(`settings.menus.kind.${itemKind(selItemRec)}`) : itemKind(selItemRec)}</Tag>
                        <Button $variant="ghost" $size="sm" onClick={() => cloneItem(selItemRec.id)}>
                          <Copy size={13} /> {t('common.clone')}
                        </Button>
                        <Button $variant="ghost" $size="sm" onClick={() => selApp && setUsagesTarget({
                          kind: 'menu_item', name: selItemRec.id, scope: selApp, label: `menu item ${selApp}.${selItemRec.id}`,
                        })}>
                          <GitBranch size={13} /> {t('findUsages.button')}
                        </Button>
                        <Button $variant="ghost" $size="sm" onClick={() => selApp && setDepsSeeds([{
                          kind: 'menu_item', name: selItemRec.id, scope: selApp, label: `menu item ${selApp}.${selItemRec.id}`,
                        }])}>
                          <GitMerge size={13} /> {t('findDeps.button')}
                        </Button>
                      </InspectorHead>
                      <InspectorBody>
                        <InspectorInner>
                        <SchemaForm
                          schema={{ ...menuItemSchema, $defs: defs }}
                          defs={defs}
                          value={selItemRec as unknown as Record<string, unknown>}
                          onChange={(v) => {
                            // SchemaForm gives the whole picked value back. Detect id rename so we
                            // can also update children's `parent` refs (see renameItem).
                            const nextId = typeof v.id === 'string' ? v.id : selItemRec.id
                            if (nextId !== selItemRec.id) { renameItem(selItemRec.id, nextId); return }
                            updateItems(items.map((it) => (it.id === selItemRec.id ? (v as unknown as MenuItem) : it)))
                          }}
                        />
                        </InspectorInner>
                      </InspectorBody>
                    </>
                  ) : (
                    <>
                      <InspectorHead>
                        <span className="name">{currentApp.label || selApp}<span className="id">{selApp}</span></span>
                        <Tag $tone="purple">{t('settings.menus.app.tag')}</Tag>
                      </InspectorHead>
                      <InspectorBody>
                        <InspectorInner>
                          <Field label={t('settings.menus.app.name')}>
                            <Input data-app-name value={currentApp.label ?? ''} placeholder={selApp}
                              onChange={(e) => updateApp(selApp, { ...currentApp, label: e.target.value || undefined })} />
                          </Field>
                          <AppHint>{t('settings.menus.app.nameHint', { id: selApp })}</AppHint>
                          <div style={{ display: 'grid', gridTemplateColumns: '120px 1fr', gap: 12 }}>
                            <Field label={t('settings.menus.app.order')}>
                              <Input data-app-order type="number" value={currentApp.order ?? ''} placeholder="—"
                                onChange={(e) => updateApp(selApp, { ...currentApp, order: e.target.value === '' ? undefined : Number(e.target.value) })} />
                            </Field>
                            <Field label={t('settings.menus.app.group')}>
                              <Input data-app-group value={currentApp.group ?? ''} placeholder="JD Edwards"
                                onChange={(e) => updateApp(selApp, { ...currentApp, group: e.target.value || undefined })} />
                            </Field>
                          </div>
                          <AppHint>{t('settings.menus.app.orderHint')}</AppHint>
                          {/* the name and the group in the other languages: the menu keeps them flat ({fr: "…"}), the shared
                              component works on {fr: {label, group}} */}
                          <LocalizedTexts
                            value={appTexts(currentApp)}
                            onChange={(next) => updateApp(selApp, { ...currentApp, ...appTextsBack(next) })}
                            fields={[{ key: 'label', label: t('settings.menus.app.name'), base: currentApp.label ?? selApp },
                              ...(currentApp.group ? [{ key: 'group', label: t('settings.menus.app.group'), base: currentApp.group }] : [])]} />
                          <AppHint>{items.length ? t('settings.menus.inspector.pickOne') : t('settings.menus.inspector.empty')}</AppHint>
                        </InspectorInner>
                      </InspectorBody>
                    </>
                  )}
                </InspectorCol>
              </TreeSplit>
        </Stack>
      ) : (
        <Empty>{appNames.length ? t('settings.menus.app.pickOne') : t('settings.menus.app.empty')}</Empty>
      )}
      {addScopeOpen && (
        <AddScopeModal
          candidates={addScopeCandidates}
          title={t('settings.menus.app.add')}
          emptyHint={t('settings.menus.app.allHaveMenus')}
          onPick={onPickScope}
          onClose={() => setAddScopeOpen(false)}
        />
      )}
      {usagesTarget && <FindUsagesModal target={usagesTarget} onClose={() => setUsagesTarget(null)} />}
      {depsSeeds && <FindDependenciesModal seeds={depsSeeds} onClose={() => setDepsSeeds(null)} />}
    </Shell>
    </FrameworkEnumsContext.Provider>
  )
}
