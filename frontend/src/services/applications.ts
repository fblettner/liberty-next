// Liberty Next → Applications: the applications added or removed (GET /admin/applications; the work done by the framework's
// jobs liberty-app-add / liberty-app-remove, followed in the shared window), and the page of one application (what
// its catalogue says — GET /admin/applications/{app}/catalog —, its pictures, its figures). Pure logic, no React.
import type { FollowState } from './follow'

export interface AppParts { files: Record<string, number>; jobs: string[]; pools: string[]; shared: string[]; dependents: string[] }
/** installed here · in the delivery and in the licence · in the delivery, not in the licence */
export type AppState = 'installed' | 'ready' | 'unlicensed'
/** What a card shows of an application's catalogue (null: it ships none). */
export interface CardCatalog { label: string | null; pitch: string; cover: string | null }
/** ``covered``: false for a licensed application the licence key does not cover (added, it would stay hidden). */
export interface AppLine {
  app: string; label: string; optional: boolean; removed: boolean; covered: boolean; parts: AppParts; data?: string[]
  state: AppState; catalog: CardCatalog | null; figures: Record<string, number>
  /** installed: its version here (the last package imported, its manifest's, the delivery's) */
  version?: string | null
}
/** A package kept in the library (<config>/../packages), said against what is installed. */
export interface LibraryEntry {
  file: string; app: string; version: string; label: string; l: Record<string, string>; author: string; liberty: string
  requires: string[]; pitch: string; pitch_l: Record<string, string>; figures: Record<string, number>; size: number; at: string
  state: 'new' | 'newer' | 'older' | 'installed' | 'unknown'; installed_version: string | null
  /** false: a licensed application the licence does not cover (imported, it would stay hidden) */
  covered?: boolean
}
export interface Applications { installed: AppLine[]; addable: AppLine[]; shipment: boolean; library?: LibraryEntry[] }

/** An application's page: its catalogue in the user's language, its figures, what may be done with it. */
export interface AppPageData {
  app: string; label: string; state: AppState; covered: boolean; catalog: boolean
  /** a LICENSED application (one of its connectors needs a key); false: free, no licence needed */
  licensed?: boolean
  /** a licensed application: when the key that covers it ends (epoch seconds) */
  licence_until?: number | null
  pitch: string; description: string; points: string[]; needs: string[]; installing: string
  pictures: { file: string; caption: string }[]
  figures: Record<string, number>
  removable: boolean; not_removable: 'framework' | null
  delivery: string | null; liberty: string | null; running: string; liberty_ok: boolean | null; release_notes: boolean
  /** the applications it needs installed first (its manifest's `requires`) */
  requires?: { app: string; label: string; oldest: string | null; installed: boolean; version: string | null; ok: boolean }[]
  line: AppLine
}

/** The files an application's parts live in, in the order they are said (the key of their name: apps.part.<stem>). */
const ORDER = ['screens', 'menus', 'dashboards', 'charts', 'explorer', 'connectors', 'dictionary', 'interfaces', 'roles', 'ai', 'notifications', 'actions']

/** What an application holds, line by line: ``{part, n}`` in the order above, its jobs last; empty parts left out. */
export function partLines(parts: AppParts): { part: string; n: number }[] {
  const stem = (f: string) => f.replace(/\.toml$/, '')
  const known = ORDER.filter((s) => (parts.files[`${s}.toml`] ?? 0) > 0).map((s) => ({ part: s, n: parts.files[`${s}.toml`] }))
  const others = Object.entries(parts.files).filter(([f, n]) => n > 0 && !ORDER.includes(stem(f))).map(([f, n]) => ({ part: stem(f), n }))
  return [...known, ...others, ...(parts.jobs.length ? [{ part: 'jobs', n: parts.jobs.length }] : [])]
}

/** A run of the add / remove job (GET /admin/jobs/runs/{id}) as the follow window reads it: its state, the last line
 *  of its log as the summary (the logger's stamp and run id left out), its error. */
export function runState(detail: { run?: { state?: string | null; error_message?: string | null } | null; logs?: string | null }): FollowState {
  const state = (detail.run?.state ?? 'running').toLowerCase()
  const lines = (detail.logs ?? '').split('\n').map((l) => l.trim()).filter(Boolean)
  const last = lines.length ? lines[lines.length - 1] : ''
  const summary = last.replace(/^.*?\bapplications run=\S+\s+/, '').replace(/^\d{4}-\d{2}-\d{2}[ T][\d:.,]+\s+\S+\s+/, '')
  return { state, summary: summary || null, error: state === 'failed' ? detail.run?.error_message ?? null : null }
}

/** The figures an application's page says, in this order (the key of their name: appStore.figure.<key>). */
export const FIGURE_ORDER = ['screens', 'pages', 'menu', 'dashboards', 'explorer', 'jobs', 'roles', 'playbooks', 'interfaces', 'connectors'] as const

/** The figures worth saying: in the order above, the empty ones left out; *max* of them when given. */
export function figureLines(figures: Record<string, number> | null | undefined, max?: number): { key: string; n: number }[] {
  const out = FIGURE_ORDER.filter((k) => (figures?.[k] ?? 0) > 0).map((k) => ({ key: k as string, n: figures![k] }))
  return max === undefined ? out : out.slice(0, max)
}

/** The colour of a state's tag. */
export function stateTone(state: AppState): 'blue' | 'green' | 'orange' {
  return state === 'installed' ? 'blue' : state === 'ready' ? 'green' : 'orange'
}

/** What the page's main button does: install it, open it (in the Studio), or nothing yet (not in the licence). */
export function mainAction(state: AppState): 'install' | 'open' | 'ask' {
  return state === 'installed' ? 'open' : state === 'ready' ? 'install' : 'ask'
}

const COVER_TONES = ['blue', 'purple', 'green', 'orange', 'yellow'] as const
export type CoverTone = typeof COVER_TONES[number]

/** The colour of an application's drawn cover (no picture of its own): always the same for the same application. */
export function coverTone(app: string): CoverTone {
  let h = 0
  for (const ch of app) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return COVER_TONES[h % COVER_TONES.length]
}

/** The cards of "Available applications": the delivery's applications not installed here, by name. */
export function availableLines(data: Applications | null | undefined): AppLine[] {
  return [...(data?.addable ?? [])].sort((a, b) => a.label.localeCompare(b.label))
}

/** The picture of an application's catalogue (an admin route: fetched with the session, not by an <img> alone). */
export function pictureUrl(app: string, file: string): string {
  return `/admin/applications/${encodeURIComponent(app)}/catalog/pictures/${encodeURIComponent(file)}`
}

/** The route of an application's page. */
export function applicationPath(app: string): string {
  return `/liberty/applications/${encodeURIComponent(app)}`
}

/** The picture shown after a step of *delta* from *index* among *count*: round the ends. */
export function stepPicture(index: number, count: number, delta: number): number {
  return count ? (((index + delta) % count) + count) % count : 0
}

// ── an application package: uploaded, checked, imported (POST /admin/applications/packages → job liberty-app-import) ──
/** One file's changes in an import's plan (liberty.config_merge.FileMergeReport, as the server says it). */
export interface PackageFileReport {
  file: string; added: string[]; refreshed: string[]; refreshed_forced: string[]; removed: string[]; reordered: string[]
  kept_modified: string[]; kept_withdrawn: string[]; kept_override: string[]; unchanged: number
}
/** What importing a package would do (liberty.app_package.ImportPlan). */
export interface ImportPlan {
  app: string; version: string; installed: boolean; installed_version: string; previous: 'package' | 'delivery' | 'none'
  files: PackageFileReport[]; jobs: PackageFileReport | null; problems: string[]; warnings: string[]
  code_changed: string[]; code_removed: string[]; needs_trust: boolean; older?: boolean; liberty: string; changes: number
}
/** The check of an uploaded package: ``package`` = its stored name, what the import job takes. */
export interface PackageCheck {
  package: string
  manifest: { id: string; label: string; l: Record<string, string>; version: string; author: string; liberty: string; optional: boolean }
  report: { app: string; version: string; ok: boolean; problems: string[]; warnings: string[]; plan: ImportPlan | null }
}

/** A file's changes in a few numbers: added / updated / removed / kept as changed here (the files without any left out),
 *  the jobs last. ``part`` is the file's stem (the key of its name: overview.part.<part>). */
export function importLines(plan: ImportPlan | null | undefined): { part: string; added: number; updated: number; removed: number; kept: number }[] {
  if (!plan) return []
  const reports = [...plan.files, ...(plan.jobs ? [{ ...plan.jobs, file: 'jobs.toml' }] : [])]
  return reports
    .map((r) => ({
      part: r.file.replace(/\.toml$/, ''), added: r.added.length, updated: r.refreshed.length + r.refreshed_forced.length + r.reordered.length,
      removed: r.removed.length, kept: r.kept_modified.length + r.kept_withdrawn.length + r.kept_override.length,
    }))
    .filter((l) => l.added + l.updated + l.removed + l.kept > 0)
}

/** What kind of import it is: a new application here, an upgrade, going back to an older version, or the same again. */
export function importKind(plan: ImportPlan | null | undefined): 'new' | 'upgrade' | 'back' | 'same' {
  if (!plan || !plan.installed) return 'new'
  if (plan.changes === 0 && plan.code_changed.length === 0 && plan.code_removed.length === 0) return 'same'
  return plan.older ? 'back' : 'upgrade'
}

/** Whether the import may be started: no problem, the code it brings trusted when it brings some, going back to an
 *  older version confirmed. */
export function canImport(check: PackageCheck | null | undefined, trusted: boolean, goBack = false): boolean {
  if (!check || !check.report.ok || !check.report.plan) return false
  return (!check.report.plan.needs_trust || trusted) && (!check.report.plan.older || goBack)
}

// ── the package library ───────────────────────────────────────────────────────────────────────
/** An entry's name and pitch in *lang* (its first language's when it has none in that one). */
export function libraryText(e: LibraryEntry, lang: string): { label: string; pitch: string } {
  const code = lang.split('-')[0]
  return { label: e.l?.[code] || e.label || e.app, pitch: e.pitch_l?.[code] || e.pitch }
}

/** The library's applications not installed here: one card each, its newest version; by name. */
export function libraryNew(data: Applications | null | undefined): LibraryEntry[] {
  const best = new Map<string, LibraryEntry>()
  for (const e of data?.library ?? []) {
    if (e.state !== 'new') continue
    const have = best.get(e.app)
    if (!have || compareVersions(e.version, have.version) > 0) best.set(e.app, e)
  }
  return [...best.values()].sort((a, b) => a.label.localeCompare(b.label))
}

/** The newest kept package of an installed application that is newer than the installed version, or null. */
export function updateOf(data: Applications | null | undefined, app: string): LibraryEntry | null {
  let best: LibraryEntry | null = null
  for (const e of data?.library ?? []) {
    if (e.app === app && e.state === 'newer' && (!best || compareVersions(e.version, best.version) > 0)) best = e
  }
  return best
}

/** The kept packages of one application, the newest first. */
export function versionsOf(data: Applications | null | undefined, app: string): LibraryEntry[] {
  return (data?.library ?? []).filter((e) => e.app === app).sort((a, b) => compareVersions(b.version, a.version))
}

/** ``1.10.0`` against ``1.9.2`` by their numbers (what is not a number stops the reading): negative, 0 or positive. */
export function compareVersions(a: string, b: string): number {
  const nums = (v: string) => {
    const out: number[] = []
    for (const part of (v || '').trim().split('.')) {
      const m = /^\d+/.exec(part)
      if (!m) break
      out.push(Number(m[0]))
    }
    return out
  }
  const x = nums(a), y = nums(b)
  for (let i = 0; i < Math.max(x.length, y.length); i++) {
    const d = (x[i] ?? -1) - (y[i] ?? -1)
    if (d) return d
  }
  return 0
}

/** An application's name as typed for a new workspace: trimmed; ``ok`` when the server takes it (a letter first, then
 *  lower-case letters, digits and _; not the framework's own). */
export function workspaceName(typed: string): { app: string; ok: boolean } {
  const app = typed.trim()
  return { app, ok: /^[a-z][a-z0-9_]*$/.test(app) && !['liberty', 'nomaflow', 'default', 'shared'].includes(app) }
}

/** The upgrades waiting in the library: per installed application, its newest kept package newer than the installed
 *  version (what Upgrade all does), by application name. */
export function pendingUpgrades(data: Applications | null | undefined): LibraryEntry[] {
  const apps = [...new Set((data?.library ?? []).filter((e) => e.state === 'newer').map((e) => e.app))].sort()
  return apps.map((a) => updateOf(data, a)).filter((e): e is LibraryEntry => e !== null)
}
