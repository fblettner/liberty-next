// Liberty → Applications: every application of the installation in one list — installed (with an upgrade waiting, or
// up to date) and available to install — from what /admin/applications says (installed, the delivery's addable ones,
// the library) and what the package sources offer (/admin/applications/sources). No React here.
import { compareVersions, libraryText, type AppLine, type Applications, type LibraryEntry } from './applications'
import type { SourceListing, SourcePackage } from './packageSources'

export type ManagerGroup = 'upgrade' | 'current' | 'available'

/** Where the version offered comes from: a package kept in the library, one a package source offers, or the
 *  applications' delivery (an application it carries, added by the job liberty-app-add). */
export type Offer =
  | { from: 'library'; version: string; file: string }
  | { from: 'source'; version: string; source: string; path: string; repository: string }
  | { from: 'delivery'; version: string; line: AppLine }

export interface ManagerLine {
  app: string
  label: string
  pitch: string
  group: ManagerGroup
  /** the version installed here (null: not installed, or not known) */
  installed: string | null
  isInstalled: boolean
  /** the best version on offer: the highest, the library's when equal; null when none is newer (installed) or none at all */
  offer: Offer | null
  /** false: a licensed application the licence does not cover; null: not known */
  covered: boolean | null
}

const INSTALLED_STATES = new Set(['newer', 'installed', 'older', 'unknown'])

function better(a: Offer | null, b: Offer | null): Offer | null {
  if (!a) return b
  if (!b) return a
  const c = compareVersions(b.version, a.version)
  return c > 0 ? b : a                      // equal: the first kept (the library's is put first)
}

/** The lines of the page, by group and then by name. */
export function managerLines(data: Applications | null | undefined, sources: SourceListing[] | null | undefined,
  lang: string): ManagerLine[] {
  const lib = data?.library ?? []
  const pkgs: { source: string; p: SourcePackage }[] = (sources ?? []).flatMap((s) => s.packages.map((p) => ({ source: s.source, p })))
  const installed = new Map<string, string>()            // app → label
  for (const l of data?.installed ?? []) installed.set(l.app, l.label)
  for (const e of lib) if (INSTALLED_STATES.has(e.state) && !installed.has(e.app)) installed.set(e.app, libraryText(e, lang).label)
  for (const { p } of pkgs) if (p.state !== 'new' && !installed.has(p.app)) installed.set(p.app, p.label || p.app)

  const apps = new Set<string>([...installed.keys(), ...lib.map((e) => e.app), ...pkgs.map(({ p }) => p.app),
    ...(data?.addable ?? []).map((l) => l.app)])
  const out: ManagerLine[] = []
  for (const app of apps) {
    const mine = lib.filter((e) => e.app === app)
    const isInstalled = installed.has(app)
    const installedVersion = mine.find((e) => e.installed_version)?.installed_version
      ?? pkgs.find(({ p }) => p.app === app && p.installed_version)?.p.installed_version
      ?? (data?.installed ?? []).find((l) => l.app === app)?.version ?? null
    const wanted = (state: string) => (isInstalled ? state === 'newer' : state === 'new')
    let offer: Offer | null = null
    for (const e of mine.filter((x) => wanted(x.state))) offer = better(offer, { from: 'library', version: e.version, file: e.file })
    for (const { source, p } of pkgs.filter(({ p }) => p.app === app && wanted(p.state) && !p.kept)) {
      offer = better(offer, { from: 'source', version: p.version, source, path: p.path, repository: p.repository })
    }
    const addable = (data?.addable ?? []).find((l) => l.app === app)
    if (!isInstalled && !offer && addable) offer = { from: 'delivery', version: '', line: addable }
    const entry: LibraryEntry | undefined = mine[0]
    const label = installed.get(app) ?? (entry ? libraryText(entry, lang).label : addable?.label)
      ?? pkgs.find(({ p }) => p.app === app)?.p.label ?? app
    const covered = entry?.covered ?? (addable ? addable.covered : null) ?? pkgs.find(({ p }) => p.app === app)?.p.covered ?? null
    out.push({
      app, label: label || app, pitch: entry ? libraryText(entry, lang).pitch : addable?.catalog?.pitch ?? '',
      group: isInstalled ? (offer ? 'upgrade' : 'current') : 'available',
      installed: installedVersion, isInstalled, offer, covered,
    })
  }
  const rank: Record<ManagerGroup, number> = { upgrade: 0, current: 1, available: 2 }
  return out.filter((l) => l.isInstalled || l.offer)
    .sort((a, b) => rank[a.group] - rank[b.group] || a.label.localeCompare(b.label))
}

/** A short name's two letters, for the application's badge. */
export function initials(label: string): string {
  const words = label.replace(/[—–-]/g, ' ').split(/\s+/).filter(Boolean)
  if (words.length >= 2 && !/^noma/i.test(words[0])) return (words[0][0] + words[1][0]).toUpperCase()
  const w = words[0] ?? '?'
  return (/^noma/i.test(w) && w.length > 4 ? w.slice(4, 6) : w.slice(0, 2)).toUpperCase()
}

/** An application's steps out of a run's log (an import's, or an Upgrade all's that upgraded several): the lines the
 *  installs write (liberty.jobs.applications, liberty.app_package), each as ``<time> <message>``, the run's own prefix
 *  left out; in a run of several applications, only the section of *app* (from its ``── <app> `` line to the next) and
 *  the run's summary. Empty when the log says nothing of it (the page offers the whole log then). */
export function appSteps(logs: string, app: string): string[] {
  const LINE = /^(\d{2}:\d{2}:\d{2})\s+(?:\w+)\s+liberty\.(?:jobs\.applications|app_package)\s+[—-]\s+(?:applications run=\S+\s+|app package:\s+)?(.*)$/
  const steps = logs.split('\n').map((l) => LINE.exec(l)).filter((m): m is RegExpExecArray => !!m).map((m) => ({ at: m[1], text: m[2] }))
  const sections = steps.some((s) => s.text.startsWith('── '))
  if (!sections) return steps.map((s) => `${s.at} ${s.text}`)
  const out: string[] = []
  let mine = false
  for (const s of steps) {
    if (s.text.startsWith('── ')) mine = s.text.slice(3).split(' ')[0] === app
    else if (/^to upgrade, in this order/.test(s.text)) { out.push(`${s.at} ${s.text}`); continue }
    if (mine) out.push(`${s.at} ${s.text}`)
  }
  return out
}
