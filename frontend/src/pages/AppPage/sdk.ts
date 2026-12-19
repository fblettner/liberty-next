// What a page shipped by an application receives — the CONTRACT between the framework and the
// applications' pages (liberty/web/app_pages.py serves them, pages/AppPage loads them).
//
// A page is one ES module whose default export is a function: it takes this object and returns
// the React component to draw. It imports nothing: everything it is made of comes from here, so
// the page and the framework share one React, one theme and the same components.
//
//   export default function page(sdk) {
//     const { React, ui } = sdk
//     const h = React.createElement
//     return function MyPage() { return h(ui.PageLayout, { title: 'My page' }, h(ui.Card, null, '…')) }
//   }
//
// Keeping it stable: a field is added, never renamed or removed, and `version` goes up when a page
// could tell the difference. A page that needs a newer contract checks `sdk.version` and says so.
import React, { createContext, useContext, useEffect, useMemo, useState } from 'react'
import styled from '@emotion/styled'
import { useLocation, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import * as ui from '../../common'
import { api, apiBlob, apiDownload, apiUploadFiles, getCurrentPool, type UploadItem } from '../../api/client'
import { fileKind, sizeText } from '../../services/fileKinds'
import { fill, num, when } from '../../services/pageText'
import { useAuth } from '../../auth/AuthContext'
import { iconFor } from '../../components/SidebarMenu'
import { colors, fontSize, fonts, radius, shadow } from '../../theme'
import { PageGrid } from './PageGrid'
import { Diagram } from '../../common/Diagram'
import { PageRecord } from './PageRecord'
import { PageScreen } from './PageScreen'
import { PageCodeEditor } from './PageCodeEditor'
import { PagePdfView } from './PagePdfView'
import { parseRegions } from '../../services/pdfRegions'
import { PageImport } from './PageImport'
import { PageChart, PageKpi } from './PageChart'
import { PagePivot } from './PagePivot'
import { PageMarkdown } from './PageMarkdown'
import { usePagePeriod, type PagePeriodState } from './usePagePeriod'
import { setTabTitle } from '../../tabs/tabTitles'
import { LANGUAGES_EVENT } from '../../i18n'
import { pageTexts } from '../../services/pageTexts'
import { TabIdContext, useDirtyGuard } from '../../tabs/dirtyGuard'
import { useTabs } from '../../tabs/TabsContext'
import { appPageOf, callableRef } from '../../tabs/pageTabs'
import { useBranding } from '../../branding/BrandingContext'
import { can } from '../../services/permissions'
import { pageFacts, setPageContext } from '../../services/aiContext'
import { askAssistant } from '../../services/askAssistant'

// 2: `Grid` (the shared grid) · 3: a row of the grid opens (`detail`) · 4: `useAssistantContext` · 5: `Diagram`
// 8: `Record` (a screen's record form, opened from the page)
// 9: `Grid` takes `toolbarEnd` / `noExport` · `Import` (the screens' import dialog) · `workbook` (an Excel file of sheets)
// 10: `pool()` (the environment picked for the application: what a page keeps in the browser is kept per environment)
// 20: `upload` (files to a function, with progress) · `fetchFile` / `downloadFile` (a file a function answers) ·
//     `ui.DropZone` / `ui.pickFiles` / `ui.FileViewer` · `fileKind` / `sizeText`
// 21: `rights(screen)` (the user's rights in the application, as one of its screens' `rights_from` answers them)
// 22: `Kpi` takes `small` (a compact figure card: a strip at its natural height, as a dashboard's `compact` stat)
// 23: `askAssistant(question, { send })` (the chat drawer opened on a question, as a screen's `ask_assistant` action)
// 24: `useOpen()(path, { replace: true })` (the route opened IN PLACE of this page: its tab closed — a form saved, the
//     record it made shown — or, for a page drilled over another, the drill closed)
// 25: `Diagram` takes `lines: 'picked'` (no line until a card is picked, then its own), draws a line as thick as its
//     `weight`, and a host's card (the server's `by_host`) carries its `members`
// 26: `fill` / `when` / `num` (a sentence's values, a moment and a number the reader's way); `ui.Beside` (a list with the
//     picked item's panel beside it); `ui.Finding` takes `head` / `actions` (a card with a heading line and a body)
export const PAGE_SDK_VERSION = 26

/** The values a page's link carries (``/app/<app>/<page>?doc=9012``), one per tab: what ``sdk.useParams`` reads. */
export const PageParamsContext = createContext<Record<string, string>>({})

/** Where a page is drawn (pages/AppPage/index.tsx): its tab's own page, or a page opened OVER another one in the same
 *  tab (the in-place drill, as a screen's — the opener stays mounted behind it, its rows and filters kept). */
export interface PageFrame {
  /** this page is the one on screen: its tab is the active route and no drill covers it */
  active: boolean
  /** open an application's page over this one, in the same tab */
  drill: (target: { app: string; page: string; params: Record<string, string> }) => void
  /** close this page and show its opener again — null on the tab's own page */
  back: (() => void) | null
  /** the page's name in the crumbs of the pages drilled from it (its `useTitle`) */
  setLabel: (label: string | null) => void
}
export const PageFrameContext = createContext<PageFrame | null>(null)

export interface PageSdk {
  /** the contract's version (this file) */
  version: number
  /** the application and the page being drawn */
  app: string
  page: string
  /** the framework's React: hooks, createElement, Fragment */
  React: typeof React
  /** styled components (emotion), on the theme below */
  styled: typeof styled
  /** the theme's tokens — CSS variables: they follow dark / light by themselves */
  theme: { colors: typeof colors; fontSize: typeof fontSize; fonts: typeof fonts; radius: typeof radius; shadow: typeof shadow }
  /** the shared components: PageLayout, Card, Button, Input, SearchSelect, Tag, Banner, Spinner, Modal… */
  ui: typeof ui
  /** The shared grid, for a list of rows: search, filters, sort, grouping, columns, export and the user's saved
   *  views — `<Grid columns={[{ key, label, type?, mono?, render? }]} rows={rows} id="app:page:list" />` in a box
   *  that has a height. Since version 2. */
  Grid: typeof PageGrid
  /** A diagram the server laid out, drawn — the tiers as columns, the hosts as boxes, a card per node (its state, a
   *  dashed outline when it is not declared), the links on their paths, a legend:
   *  `<Diagram layout={answer.diagram} picked={id} onPick={(node) => …} words={{ ok, warn, down, unknown, undeclared }} />`
   *  in a box that has a height. `layout` is what `liberty.diagram.lay_out` answers (the application's function
   *  builds the model and returns it laid out); the same data gives the PDF's picture (`render_svg`). The words
   *  are the page's, in its language. Since version 5. */
  Diagram: typeof Diagram
  /** A screen's own record form, opened from the page: add or change a record through the SCREEN — its fields, its
   *  rules, its lookups, its save — without leaving the page:
   *  `<Record app="shop" screen="orders" mode="add" values={{ CUSTOMER: 'C1' }} onClose={…} onSaved={…} />`.
   *  `mode="edit"`: `values` are the record's key values, read through the screen. Since version 8. */
  Record: typeof PageRecord
  /** A framework screen shown inside the page, opened on `values` (its parameters and filters by name): its grid or
   *  reader, record form, saves and actions — `<sdk.Screen app="nomaubl" screen="value_lists" values={{ LIST_NAME }} />`.
   *  No header of its own: the page frames it. Since version 13. `light`: one toolbar line, the grid's tools folded
   *  behind "⋯" — since version 14. */
  Screen: typeof PageScreen
  /** The shared code editor (Monaco, themed): a text shown as code — `<sdk.CodeEditor value onChange language="xml"
   *  height={560} />`; `readOnly` to show it only. Loaded the first time a page draws one. Since version 15.
   *  `caretRef={ref}` (version 17): the editor's cursor in a text field's shape, so `ui.PlaceholderPicker targetRef={ref}`
   *  puts a name where the cursor is. `original={text}` (version 18): the two texts side by side, *original* on the left
   *  and *value* on the right, the differences marked (read only). */
  CodeEditor: typeof PageCodeEditor
  /** A PDF drawn page by page, the regions a server says it drew laid over it — clicked to pick one (version 19):
   *  `<sdk.PdfView data={bytes | blob | base64} regions={…} picked={id} onPick={setId} scale={1.4} loading />`. With
   *  `ui.DocDesigner` (a document's sections, its preview, the picked section's settings) and `ui.BlockTree` (an
   *  outline of nested parts), what a document designer is built from. Loaded the first time a page draws one. */
  PdfView: typeof PagePdfView
  /** the regions a server sent as (base64) JSON — NomaUBL's X-Pdf-Regions — as PdfView takes them. Since version 19. */
  parseRegions: typeof parseRegions
  /** The screens' own import dialog, opened from the page: an Excel file loaded through the SCREENS — their rules per
   *  value, their lists, their insert and update, the same check then save:
   *  `<Import screens={[{ app: 'shop', screen: 'orders' }]} onClose={…} onSaved={(n) => …} />`. Several screens: a
   *  workbook with a sheet per screen, found by `sheet` (else the screen's id) — what `workbook` writes. Since version 9. */
  Import: typeof PageImport
  /** Give the user an Excel file of several sheets: `workbook('security-AP', [{ name: 'Orders', rows, columns? }])`.
   *  `columns` = the headings, in order (default: the rows' keys). A sheet named as an `Import` screen's `sheet`, with
   *  the screen's column names as headings, is what that import reads back. Since version 9. */
  workbook: (name: string, sheets: { name: string; rows: Record<string, unknown>[]; columns?: string[] }[]) => Promise<void>
  /** a menu icon by its name ("search", "database"…), or null */
  icon: typeof iconFor
  /** the API client (get / post / put / delete on the server's routes, the session handled) */
  api: typeof api
  /** Run a function of the application and get what it returns: `call('xref:j_xref_search', { q })`
   *  runs `<app>.xref:j_xref_search` — or name another package in full (`'pkg.mod:fn'`). The caller
   *  needs `plugin:<that reference>`. */
  call: <T = unknown>(fn: string, params?: Record<string, unknown>) => Promise<T>
  /** The same, for a page that reads a lot: the server KEEPS what the function answered and gives it back at once
   *  — with the moment it was computed, to be shown (`at`, an ISO date; `by`, who or which job; `fresh` = computed
   *  by this very call). `callKept(fn, params, true)` computes anew, however long, and replaces what is kept: the
   *  page's *Read again*. An answer is kept per function, parameters and data scope; a job prepares it with the
   *  step `liberty.kept:j_keep`. Since version 7. */
  callKept: <T = unknown>(fn: string, params?: Record<string, unknown>, refresh?: boolean) => Promise<KeptAnswer<T>>
  /** Send files to a function of the application — what `ui.DropZone` / `ui.pickFiles` give:
   *  `upload('files:j_upload', items, { folder }, (sent, total) => …)`. The function receives `uploads = [{name, rel,
   *  path, size, content_type}]` (`rel`: the file's folders when a folder was dropped; `path`: a temporary copy it
   *  moves or copies) beside its parameters, and answers as `call` does. `[app] upload_max_mb` per file. Since version 20. */
  upload: <T = unknown>(fn: string, items: UploadItem[], params?: Record<string, unknown>, onProgress?: (sent: number, total: number) => void,
    signal?: AbortSignal) => Promise<T>
  /** A file a function answers (it returns `{path, filename?, media_type?, delete_after?}`), to SHOW in the page —
   *  `ui.FileViewer blob={…}`: `{blob, name, type}`. Since version 20. */
  fetchFile: (fn: string, params?: Record<string, unknown>) => Promise<{ blob: Blob; name: string; type: string }>
  /** Give the user a file a function answers (saved by the browser, the name the function gives). Since version 20. */
  downloadFile: (fn: string, params?: Record<string, unknown>, name?: string) => Promise<void>
  /** The rights the signed-in user holds in the application, as the `rights_from` of one of its screens answers them
   *  (`rights('invoices')`; liberty/screens/app_hooks.py, kept a minute on the server): the keys granted, or `null`
   *  when they could not be read — then offer nothing that asks one. Since version 21. */
  rights: (screen: string) => Promise<string[] | null>
  /** what a file is by its name / type: 'pdf' | 'image' | 'text' | 'other' (what FileViewer shows). Since version 20. */
  fileKind: typeof fileKind
  /** a size in words: 840 KB, 2.4 MB. Since version 20. */
  sizeText: typeof sizeText
  /** a sentence's values: `fill('{n} rows', { n: 3 })` → "3 rows". Since version 26. */
  fill: typeof fill
  /** a moment the reader's way: today 14:22, this year 3 Dec 14:22, else 3 Dec 2025 — `when(iso, lang)`. Since version 26. */
  when: typeof when
  /** a number the reader's way (1 234 / 1,234), '—' for none — `num(n, lang)`. Since version 26. */
  num: typeof num
  /** hook: the page's texts — *section* of its application's `locales` (plugins/<app>/locales/<code>.toml, `[<section>]`)
   *  in the language picked, every text missing there taken from English; an installation adds a language or rewords a
   *  text in its own `locales` folder. Drawn again when the language changes or the installation's texts arrive.
   *  Since version 16. */
  useTexts: <T = Record<string, unknown>>(section: string) => T
  /** hook: the language of the interface ('en', 'fr'…) — the page ships its own texts */
  /** the environment (pool) picked for the application — '' when none is (the connectors' main database). The
   *  server follows it by itself; a page needs it only to keep apart what it holds in the browser. Since version 10. */
  pool: () => string
  useLang: () => string
  /** The values the page's link carries (`/app/<app>/<page>?doc=9012&dct=II` → `{doc: '9012', dct: 'II'}`): one tab per
   *  set of values, so a page opened on an object (a grid's row, a link) shows that object. Since version 11. */
  useParams: () => Record<string, string>
  /** A chart: rows as bars (stacked or not, upright or lying), lines, areas, a pie or a donut — theme colours by name,
   *  values in the reader's language, a click handing back the row (PageChart.tsx). Since version 12. */
  Chart: typeof PageChart
  /** A figure with its change against the previous period, good or bad as the page says (PageChart.tsx). Since version 12. */
  Kpi: typeof PageKpi
  /** Rows as the Data Explorer's pivot: the dimensions the reader picks as a foldable hierarchy, one spread as columns,
   *  each value with its share of the level above, totals, Excel; the measure switched among the page's (PagePivot.tsx).
   *  Since version 12. */
  Pivot: typeof PagePivot
  /** Markdown text drawn as the framework draws it (`<Markdown>{text}</Markdown>`, `compact` for a side panel); the
   *  markdown library is loaded with the first page that draws some (PageMarkdown.tsx). Since version 12. */
  Markdown: typeof PageMarkdown
  /** The page's period as the user left it (kept per user on the server), else its menu entry's "Opens on", else the
   *  app's default period, else *own*: ``{ ready, preset, range, basis, set(preset, range), setBasis }`` — hand
   *  ``preset`` / ``range`` / ``set`` to the DateRangeFilter and wait for ``ready`` before reading (usePagePeriod.ts).
   *  Since version 12. */
  usePeriod: (own?: string, basis?: string) => PagePeriodState
  /** The page names its tab (`useTitle('Invoice F-1')`): what it shows, rather than its menu entry or its link's values.
   *  Since version 12. */
  useTitle: (title: string | null | undefined) => void
  /** hook: close this page when it was opened over another one (an in-place drill: `useOpen` with `inline`) and show
   *  that one again, as it was left — null when the page is its tab's own. Since version 12. */
  useBack: () => (() => void) | null
  /** hook: the page has unsaved changes (`useDirtyGuard(dirty)`): closing its tab, switching the language or reloading
   *  the browser asks first, and its tab is marked. Since version 12. */
  useDirtyGuard: (dirty: boolean) => void
  /** hook: who is signed in */
  useUser: () => { username: string; is_superuser: boolean; permissions: string[] } | null
  /** hook: a function that opens a route of the application in its tab ('/screen/<app>/<id>', '/explorer'…). An
   *  application's page (`/app/<app>/<page>?…`) opens OVER this one in the same tab when `inline` says so, else when
   *  the app's drill setting does (`[app] drill_inline`, as a screen's drill): this page stays as it is behind it, the
   *  crumbs above lead back (inline since version 12). `replace`: the route opens IN PLACE of this page — its tab is
   *  closed (a page drilled over another: the drill closed) — as after a form is saved and what it made is shown
   *  (since version 24). */
  useOpen: () => (path: string, opts?: { inline?: boolean; replace?: boolean }) => void
  /** Give the user a FILE a route answers (a report as PDF, an export): `download('/api/reports/<scope>/<id>/run',
   *  'report.pdf', { format: 'pdf', params })` posts the body when there is one, else GETs; the file takes the name
   *  the server gives it, else the one passed. Rejects with the server's message. Since version 6. */
  download: (path: string, name: string, body?: unknown) => Promise<void>
  /** hook: a function that says whether the caller holds a permission ('job:<id>', 'plugin:…'; a superuser
   *  holds them all) — to show a button only to who may use it. The server decides in the end. */
  useCan: () => (permission: string) => boolean
  /** hook: tell the assistant what the user is looking at, so a question about "this" needs no name:
   *  `useAssistantContext('Cross Reference', { object: 'P4210', kind: 'application', form: 'W4210A' })`.
   *  A few facts in a few words (blank ones are left out, long ones cut, 20 at most) — never rows. Sent with
   *  each question while this page is the one on screen; the chat shows it as a chip the user can drop. The
   *  application's starters for the page are `[ai.<app>.screens.<page>]` in ai.toml. Since version 4. */
  useAssistantContext: (title: string, facts?: Record<string, string | number | boolean | null | undefined>) => void
  /** Ask the assistant: the chat drawer opens and `question` is sent in a new conversation (the one under way stays in
   *  the chat's history), with what the page told it (`useAssistantContext`) — `{ send: false }` puts it in the chat's
   *  input instead, for the user to complete. False when the question is blank. Show the button only to who may chat:
   *  `useCan()('ai:chat')`; the chat says so when the assistant is off. Since version 23. */
  askAssistant: (question: string, opts?: { send?: boolean }) => boolean
}

/** What `callKept` answers: the function's answer and when it was computed. */
export interface KeptAnswer<T = unknown> {
  data: T
  /** when it was computed (ISO date, UTC) — null when the server could not keep it */
  at: string | null
  /** who computed it: a user, or `job` */
  by: string | null
  /** how long the computing took, in milliseconds */
  ms: number | null
  /** true when this call computed it, false when it was already kept */
  fresh: boolean
}

export function buildSdk(app: string, page: string): PageSdk {
  return {
    version: PAGE_SDK_VERSION, app, page,
    React, styled, ui, api,
    Grid: PageGrid,
    Diagram,
    Record: PageRecord,
    Screen: PageScreen,
    CodeEditor: PageCodeEditor,
    PdfView: PagePdfView,
    parseRegions,
    Import: PageImport,
    workbook: async (name, sheets) => {
      const XLSX = await import('xlsx')
      const wb = XLSX.utils.book_new()
      for (const sh of sheets) {
        const heads = sh.columns ?? Array.from(new Set(sh.rows.flatMap((r) => Object.keys(r))))
        const ws = XLSX.utils.json_to_sheet(sh.rows.map((r) => Object.fromEntries(heads.map((k) => [k, r[k] ?? null]))), { header: heads })
        XLSX.utils.book_append_sheet(wb, ws, sh.name.slice(0, 31))
      }
      XLSX.writeFile(wb, name.endsWith('.xlsx') ? name : `${name}.xlsx`)
    },
    theme: { colors, fontSize, fonts, radius, shadow },
    icon: iconFor,
    call: async <T,>(fn: string, params: Record<string, unknown> = {}) => {
      const r = await api.post<{ extras?: unknown }>('/api/plugins/run', { callable: callableRef(app, fn), params })
      return (r.extras ?? r) as T
    },
    callKept: async <T,>(fn: string, params: Record<string, unknown> = {}, refresh = false) => {
      const r = await api.post<{ extras?: unknown; kept?: { at?: string; by?: string | null; ms?: number | null; fresh?: boolean } }>(
        '/api/plugins/run', { callable: callableRef(app, fn), params, kept: refresh ? 'refresh' : 'use' })
      return { data: (r.extras ?? r) as T, at: r.kept?.at ?? null, by: r.kept?.by ?? null, ms: r.kept?.ms ?? null, fresh: r.kept?.fresh ?? true }
    },
    upload: async <T,>(fn: string, items: UploadItem[], params: Record<string, unknown> = {}, onProgress?: (sent: number, total: number) => void, signal?: AbortSignal) => {
      const r = await apiUploadFiles<{ extras?: unknown }>('/api/plugins/upload', items, { callable: callableRef(app, fn), params: JSON.stringify(params) }, onProgress, signal)
      return ((r as { extras?: unknown })?.extras ?? r) as T
    },
    fetchFile: (fn: string, params: Record<string, unknown> = {}) => apiBlob('/api/plugins/file', { callable: callableRef(app, fn), params, inline: true }),
    downloadFile: (fn: string, params: Record<string, unknown> = {}, name = 'file') =>
      apiDownload('/api/plugins/file', name, { json: { callable: callableRef(app, fn), params } }),
    rights: async (screen: string) => {
      try {
        const r = await api.get<{ granted: string[] | null }>(`/api/screens/${encodeURIComponent(app)}/${encodeURIComponent(screen)}/rights`)
        return r.granted ?? null
      } catch { return null }               // a screen that names none, or the server's refusal: nothing granted to say
    },
    fileKind,
    sizeText,
    fill,
    when,
    num,
    pool: () => getCurrentPool(),
    useLang: () => useTranslation().i18n.language || 'en',
    useTexts: <T,>(section: string) => {
      const { i18n } = useTranslation()
      // the installation's texts arrive after the page started (i18n.ts loadInstalledLanguages): drawn again then
      const [arrived, setArrived] = useState(0)
      useEffect(() => {
        const on = () => setArrived((n) => n + 1)
        window.addEventListener(LANGUAGES_EVENT, on)
        return () => window.removeEventListener(LANGUAGES_EVENT, on)
      }, [])
      const language = i18n.language || 'en'
      // `arrived` is what changes when the installation's bundles are added to the same i18n store
      return useMemo(() => { void arrived; return pageTexts((code, path) => i18n.getResource(code, 'translation', path), app, section, language) as T },
        [i18n, section, language, arrived])
    },
    useParams: () => useContext(PageParamsContext),
    Chart: PageChart,
    Kpi: PageKpi,
    Pivot: PagePivot,
    Markdown: PageMarkdown,
    usePeriod: (own?: string, basis?: string) => usePagePeriod(app, page, own, basis),
    useTitle: (title) => {
      // the tab's own page names its tab; a page drilled over another one leaves the tab to it — both name
      // themselves in the crumbs of what is drilled from them
      const frame = useContext(PageFrameContext)
      const tabId = useContext(TabIdContext)
      const own = !frame?.back
      const setLabel = frame?.setLabel
      React.useEffect(() => {
        if (!own || !tabId) return
        setTabTitle(tabId, title)
        return () => setTabTitle(tabId, null)
      }, [own, tabId, title])
      React.useEffect(() => {
        if (!setLabel) return
        setLabel(title ?? null)
        return () => setLabel(null)
      }, [setLabel, title])
    },
    useBack: () => useContext(PageFrameContext)?.back ?? null,
    useDirtyGuard,
    useUser: () => {
      const { user } = useAuth()
      return user ? { username: user.username, is_superuser: !!user.is_superuser, permissions: user.permissions ?? [] } : null
    },
    download: (path: string, name: string, body?: unknown) => apiDownload(path, name, body === undefined ? {} : { json: body }),
    useOpen: () => {
      const navigate = useNavigate()
      const frame = useContext(PageFrameContext)
      const inlineDefault = useBranding().ui.drill_inline === true
      const tabId = useContext(TabIdContext)
      const { close } = useTabs()
      return (path: string, opts?: { inline?: boolean; replace?: boolean }) => {
        if (opts?.replace) {
          // as the Back button: this page's tab closed BEFORE the destination's opens, so the strip does not flicker
          if (frame?.back) frame.back()
          else if (tabId) close(tabId)
          void navigate(path, { replace: true })
          return
        }
        const target = appPageOf(path)
        if (target && frame && (opts?.inline ?? inlineDefault)) frame.drill(target)
        else void navigate(path)
      }
    },
    useCan: () => {
      const { user } = useAuth()
      return (permission: string) => can(user, permission)
    },
    useAssistantContext: (title, facts) => {
      const { pathname } = useLocation()
      // every open tab stays mounted, and a drilled page covers its opener: only the page on screen speaks, and it
      // speaks again when the user comes back
      const frame = useContext(PageFrameContext)
      const onScreen = frame ? frame.active : pathname === `/app/${app}/${page}`
      const said = JSON.stringify(pageFacts(facts))
      React.useEffect(() => {
        if (!onScreen) return
        setPageContext({ path: pathname, app, kind: 'page', title, connector: app, query: page, screen: page, facts: JSON.parse(said) as [string, string][] })
      }, [onScreen, pathname, title, said])
    },
    askAssistant: (question, opts) => askAssistant(question, opts),
  }
}
