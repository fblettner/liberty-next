// Liberty Next — the page contract, as a page shipped by an application sees it.
// Page contract version: 26
//
// The object the framework hands a page (liberty-next frontend/src/pages/AppPage/sdk.ts, `buildSdk`): a page is
// one ES module whose default export takes it and returns the React component to draw —
//
//   import type { PageSdk } from './sdk'
//   export default function page(sdk: PageSdk) { const { React, ui } = sdk; const h = React.createElement; … }
//
// THIS FILE IS SHIPPED BY THE FRAMEWORK (the Python package `liberty.app_sdk`, `SDK_DTS`): never edit an
// application's copy — liberty-apps scripts/build-pages.sh copies it into every plugins/<app>/pages/sdk.d.ts.
// The framework's frontend tests (pages/AppPage/sdkTypes.test.ts) fail when a field of the contract is missing here
// or when the version above is not the contract's.
//
// Typed loosely: the framework's own types (React's, the grid's, the theme's) are not shipped to the applications.
// Every field below is there at the version above; each says since which version it is: a page that may run on an
// older framework compares `sdk.version` (or checks the field) before using a recent one.
// A field is added, never renamed or removed; `version` goes up when a page could tell the difference.
/* eslint-disable @typescript-eslint/no-explicit-any */

/** The rows of a period: a date range as the DateRangeFilter hands it. */
export interface PageDateRange { dateFrom: string; dateTo: string }

/** What `callKept` answers: the function's answer and when it was computed. Since version 7. */
export interface KeptAnswer<T = any> {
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

/** A file to send (what ui.DropZone / ui.pickFiles give): `path` = its folders when a folder was dropped. Since version 20. */
export interface UploadItem { file: File; path?: string }

/** The page's period (`usePeriod`). Since version 12. */
export interface PagePeriodState {
  /** false until the user's last pick is read: wait for it before reading figures */
  ready: boolean
  preset: string
  range: PageDateRange
  /** the date the period is on (update, issue…), when the page offers one */
  basis: string
  /** a new pick (the DateRangeFilter's onChange hands preset and range); kept for the next visit */
  set: (preset: string, range: PageDateRange) => void
  setBasis: (basis: string) => void
}

/** The framework's React, as the pages use it: the hooks typed loosely (a state's type is the one the page names,
 *  `useState<string>('')`, else any), every other member of React there as `any`. */
export interface PageReact {
  createElement: (type: any, props?: any, ...children: any[]) => any
  Fragment: any
  useState: <S = any>(initial?: any) => [S, (next: any) => void]
  useReducer: (reducer: any, initial: any, init?: any) => [any, (action: any) => void]
  useEffect: (effect: () => any, deps?: readonly unknown[]) => void
  useLayoutEffect: (effect: () => any, deps?: readonly unknown[]) => void
  useMemo: <T = any>(factory: () => T, deps?: readonly unknown[]) => T
  useCallback: <T extends (...args: any[]) => any>(fn: T, deps?: readonly unknown[]) => T
  useRef: <T = any>(initial?: any) => { current: T }
  useContext: <T = any>(context: any) => T
  createContext: <T = any>(initial: T) => any
  [member: string]: any
}

/** The framework's API client: the server's routes, the session handled. */
export interface PageApi {
  get: <T = any>(path: string, options?: any) => Promise<T>
  getText: (path: string) => Promise<string>
  post: <T = any>(path: string, body?: unknown, options?: any) => Promise<T>
  put: <T = any>(path: string, body?: unknown) => Promise<T>
  patch: <T = any>(path: string, body?: unknown) => Promise<T>
  del: <T = any>(path: string) => Promise<T>
}

/** The shared components and helpers (frontend/src/common): `sdk.ui.Button`, `sdk.ui.Card`… Since version 1; a member
 *  is here as long as the framework's common/ exports it (the frontend's tests check both lists). */
export interface PageUi {
  // page frame and layout
  /** the page's frame: title, header actions, content */
  PageLayout: any
  /** a page's Save / Discard placed in the page header */
  HeaderActions: any
  HeaderSlot: any
  HeaderSlotProvider: any
  /** layout primitives (common/layout) */
  Row: any
  Stack: any
  Centered: any
  Toolbar: any
  Overlay: any
  NestedOverlay: any
  Mono: any
  Pre: any
  Card: any
  /** a list with the picked item's panel beside it. Since version 26. */
  Beside: any
  NavList: any
  NavPanel: any
  NavSplit: any
  Panel: any
  SectionTitle: any
  Section: any
  Hint: any
  DrillCrumbs: any
  ObjectTitle: any
  StageStrip: any
  FlowCanvas: any
  FlowRows: any
  BREAKPOINTS: any
  useViewport: any
  useIsLight: any
  // buttons, fields, dropdowns
  Button: any
  LinkButton: any
  LineButton: any
  Input: any
  PasswordInput: any
  Textarea: any
  Field: any
  FieldLabel: any
  FieldGrid: any
  GridField: any
  Checkbox: any
  /** THE dropdown (never a native <select>) */
  SearchSelect: any
  SearchSelectMulti: any
  matchOption: any
  ParamInput: any
  CallableSelect: any
  TableSelect: any
  TimezoneSelect: any
  knownTimezones: any
  RecipientsField: any
  /** puts a name where a text field's cursor is (`targetRef`; with CodeEditor's `caretRef` since version 17) */
  PlaceholderPicker: any
  DateRangeFilter: any
  DatePicker: any
  DateTimePicker: any
  isIsoDate: any
  FilterOp: any
  LIST_FILTER_OPS: any
  TEXT_FILTER_OPS: any
  filterOpNeedsValue: any
  StringListEditor: any
  StringMapEditor: any
  LocalizedTexts: any
  useOtherLanguages: any
  languageName: any
  SchemaForm: any
  SchemaNavigator: any
  EnvironmentsEditor: any
  PoolEditor: any
  typingIn: any
  // files
  FileInput: any
  /** files dropped or picked, for `sdk.upload`. Since version 20. */
  DropZone: any
  /** the file chooser, for `sdk.upload`. Since version 20. */
  pickFiles: any
  droppedFiles: any
  /** a file shown (PDF, image, text) — what `sdk.fetchFile` answers. Since version 20. */
  FileViewer: any
  /** a document's sections, its preview, the picked section's settings. Since version 19. */
  DocDesigner: any
  /** an outline of nested parts. Since version 19. */
  BlockTree: any
  // figures, lists, states
  Tag: any
  Chips: any
  Chip: any
  FigureTile: any
  figureTone: any
  Facts: any
  Stats: any
  Stat: any
  Meter: any
  StackedMeter: any
  Findings: any
  /** a finding's card; `head` / `actions` (a heading line and a body) since version 26 */
  Finding: any
  SimpleTable: any
  TreeRows: any
  TreeRow: any
  EventLine: any
  ViewCards: any
  PickCards: any
  TickCards: any
  Segmented: any
  Segment: any
  Refresh: any
  Banner: any
  ErrorDetails: any
  SaveProblems: any
  ErrorBoundary: any
  SpinnerRing: any
  // dialogs and messages
  Modal: any
  ModalHeader: any
  ModalBody: any
  ModalFooter: any
  ConfirmModal: any
  EditorModalShell: any
  ModalsProvider: any
  /** the shared confirm / prompt dialogs (never window.confirm / alert) */
  useModals: any
  ToastsProvider: any
  useToasts: any
  PortalPanel: any
  // the framework's own screens' pieces (contexts and dialogs a screen uses)
  ScreenDialogModal: any
  NestedScreenDialogModal: any
  VisualBuilderModal: any
  FrameworkEnumsContext: any
  ListRowSummaryContext: any
  SqlConnectorContext: any
  SqlStatementContext: any
}

/** The theme's tokens — CSS variables: they follow dark / light by themselves. */
export interface PageTheme { colors: any; fontSize: any; fonts: any; radius: any; shadow: any }

export interface PageSdk {
  /** the contract's version (the header of this file names the one it describes). Since version 1. */
  version: number
  /** the application being drawn. Since version 1. */
  app: string
  /** the page being drawn. Since version 1. */
  page: string
  /** the framework's React: hooks, createElement, Fragment. Since version 1. */
  React: PageReact
  /** styled components (emotion), on the theme. Since version 1. */
  styled: any
  /** the theme's tokens (CSS variables). Since version 1. */
  theme: PageTheme
  /** the shared components: PageLayout, Card, Button, Input, SearchSelect, Tag, Banner, Modal… Since version 1. */
  ui: PageUi
  /** the API client (get / post / put / patch / del on the server's routes). Since version 1. */
  api: PageApi
  /** the shared grid — <Grid columns={[{ key, label, type?, mono?, muted?, value?, render? }]} rows={rows} id=… /> in a box
   *  that has a height. Since version 2; `detail={(row) => …}` (a row opens) since 3; `selection={{ key, selected,
   *  onChange, selectable? }}` since 12; `toolbarEnd` / `noExport` since 9. */
  Grid: any
  /** a diagram the server laid out (liberty.diagram.lay_out), drawn — <Diagram layout picked onPick words zoomKey? />.
   *  Since version 5; `lines: 'picked'`, a line's `weight`, a host card's `members` since 25. */
  Diagram: any
  /** a screen's own record form — <Record app screen mode="add" | "edit" values onClose onSaved />. Since version 8. */
  Record: any
  /** a framework screen inside the page, opened on values — <Screen app screen values light? />. Since version 13
   *  (`light` since 14). */
  Screen: any
  /** the shared code editor (Monaco) — <CodeEditor value onChange language height readOnly? />. Since version 15
   *  (`caretRef` since 17, `original` since 18). */
  CodeEditor: any
  /** a PDF drawn page by page, its regions laid over — <PdfView data regions picked onPick scale? loading? />. Since version 19. */
  PdfView: any
  /** a server's regions (base64 JSON, NomaUBL's X-Pdf-Regions) as PdfView takes them. Since version 19. */
  parseRegions: (text: string | null | undefined, base64?: boolean) => any[]
  /** the screens' import dialog — <Import screens={[{ app, screen, sheet? }]} onClose onSaved />. Since version 9. */
  Import: any
  /** give the user an Excel file of several sheets: workbook(name, [{ name, rows, columns? }]). Since version 9. */
  workbook: (name: string, sheets: { name: string; rows: Record<string, unknown>[]; columns?: string[] }[]) => Promise<void>
  /** a menu icon by its name ("search", "database"…), or null. Since version 1. */
  icon: (name?: string) => any
  /** run a function of the application: call('xref:j_xref_search', { q }) — needs `plugin:<ref>`. Since version 1. */
  call: <T = any>(fn: string, params?: Record<string, unknown>) => Promise<T>
  /** the same, the answer KEPT by the server and given back at once with when it was computed; `refresh` computes
   *  anew. Since version 7. */
  callKept: <T = any>(fn: string, params?: Record<string, unknown>, refresh?: boolean) => Promise<KeptAnswer<T>>
  /** files to a function of the application: upload('files:j_upload', items, params, (sent, total) => …) — the function
   *  receives `uploads` [{name, rel, path, size, content_type}]. Since version 20. */
  upload: <T = any>(fn: string, items: UploadItem[], params?: Record<string, unknown>,
    onProgress?: (sent: number, total: number) => void, signal?: AbortSignal) => Promise<T>
  /** a file a function answers ({path, filename?, media_type?, delete_after?}), to show: {blob, name, type}. Since version 20. */
  fetchFile: (fn: string, params?: Record<string, unknown>) => Promise<{ blob: Blob; name: string; type: string }>
  /** a file a function answers, saved by the browser. Since version 20. */
  downloadFile: (fn: string, params?: Record<string, unknown>, name?: string) => Promise<void>
  /** the user's rights in the application, as one of its screens' `rights_from` answers them; null when unread. Since version 21. */
  rights: (screen: string) => Promise<string[] | null>
  /** what a file is by its name / type. Since version 20. */
  fileKind: (name: string, type?: string) => 'pdf' | 'image' | 'text' | 'other'
  /** a size in words: 840 KB, 2.4 MB. Since version 20. */
  sizeText: (bytes: number | null | undefined, lang?: string) => string
  /** a sentence's values: fill('{n} rows', { n: 3 }). Since version 26. */
  fill: (text: string | null | undefined, values?: Record<string, string | number | null | undefined>) => string
  /** a moment the reader's way (today 14:22, 3 Dec 14:22, 3 Dec 2025). Since version 26. */
  when: (value: string | number | Date | null | undefined, lang?: string) => string
  /** a number the reader's way, '—' for none. Since version 26. */
  num: (value: number | string | null | undefined, lang?: string) => string
  /** the environment (pool) picked for the application, '' when none is. Since version 10. */
  pool: () => string
  /** hook: the language of the interface ('en', 'fr'…). Since version 1. */
  useLang: () => string
  /** hook: `[<section>]` of the application's locales (plugins/<app>/locales/<code>.toml), English filling the gaps. Since version 16. */
  useTexts: <T = any>(section: string) => T
  /** hook: the values the page's link carries (`/app/<app>/<page>?doc=9012` → { doc: '9012' }). Since version 11. */
  useParams: () => Record<string, string>
  /** a chart — <Chart kind data x series format? height? horizontal? onPick? />. Since version 12. */
  Chart: any
  /** a figure and its change — <Kpi label value previous? format? lowerIsBetter? tone? onClick? />. Since version 12
   *  (`small` since 22). */
  Kpi: any
  /** rows as the Explorer's pivot — <Pivot rows dimensions column? measures percent? exportName? />. Since version 12. */
  Pivot: any
  /** markdown drawn as the framework draws it — <Markdown compact?>{text}</Markdown>. Since version 12. */
  Markdown: any
  /** hook: the page's period as the user left it, else its menu entry's, the app's default, then `own`. Since version 12. */
  usePeriod: (own?: string, basis?: string) => PagePeriodState
  /** hook: the page names its tab (and its crumb when drilled). Since version 12. */
  useTitle: (title: string | null | undefined) => void
  /** hook: close this page when opened over another one; null on a tab's own page. Since version 12. */
  useBack: () => (() => void) | null
  /** hook: the page has unsaved changes — closing its tab asks first. Since version 12. */
  useDirtyGuard: (dirty: boolean) => void
  /** hook: who is signed in. Since version 1. */
  useUser: () => { username: string; is_superuser: boolean; permissions: string[] } | null
  /** give the user a file a route answers: download('/api/reports/<scope>/<id>/run', 'name.pdf', body?). Since version 6 (marked `?`, the one exception: pages check it, `sdk.download && …`). */
  download?: (path: string, name: string, body?: unknown) => Promise<void>
  /** hook: a function that opens a route; an app page over this one when `inline` (since 12); `replace`: in place of
   *  this page (since 24). Since version 1. */
  useOpen: () => (path: string, opts?: { inline?: boolean; replace?: boolean }) => void
  /** hook: whether the caller holds a permission ('job:<id>', 'plugin:…'). Since version 1. */
  useCan: () => (permission: string) => boolean
  /** hook: tell the assistant what the user is looking at — a title and a few facts (never rows). Since version 4. */
  useAssistantContext: (title: string, facts?: Record<string, string | number | boolean | null | undefined>) => void
  /** the chat drawer opened on a question (`send: false`: put in the chat's input). Since version 23. */
  askAssistant: (question: string, opts?: { send?: boolean }) => boolean
}
