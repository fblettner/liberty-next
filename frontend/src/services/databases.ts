// Liberty Next → Operate → Databases: the page's plain logic — which findings a tab shows, and the figures written in
// the reader's language (1 234,5 Go in French). No React here: pages/Liberty/Databases.tsx draws it; the reading is
// liberty/databases.py (GET /admin/databases).

export type DbTab = 'overview' | 'tables' | 'jobs'

/** The areas of the findings each tab shows. */
export const TAB_AREAS: Record<DbTab, readonly string[]> = {
  overview: ['databases', 'maintenance', 'activity', 'size'],
  tables: ['maintenance'],
  jobs: ['jobs'],
}

export const DB_TABS = Object.keys(TAB_AREAS) as DbTab[]

export interface Finding { level: 'warn' | 'info' | 'ok'; area: string; code: string; [k: string]: unknown }

/** The findings a tab shows: its areas; the tables tab leaves the "nothing to flag" lines to the overview. */
export function findingsFor(findings: readonly Finding[], tab: DbTab): Finding[] {
  return findings.filter((f) => TAB_AREAS[tab].includes(f.area) && (tab !== 'tables' || f.level !== 'ok'))
}

/** How many warnings a tab holds (said on the tab). */
export const warningsIn = (findings: readonly Finding[], tab: DbTab): number =>
  findings.filter((f) => f.level === 'warn' && TAB_AREAS[tab].includes(f.area)).length

const fr = (lang: string): boolean => lang.toLowerCase().startsWith('fr')

/** A count in the reader's language; '' for nothing. */
export function count(n: unknown, lang: string): string {
  if (n == null || n === '') return ''
  return typeof n === 'number' ? n.toLocaleString(lang) : String(n)
}

/** A number with one decimal, in the reader's language. */
export const oneDecimal = (v: number, lang: string): string => v.toLocaleString(lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 })

/** A size in bytes as the reader writes it: 1.5 GB, 1,5 Go. */
export function bytes(n: number | null | undefined, lang: string): string {
  if (n == null) return ''
  const units = fr(lang) ? ['o', 'ko', 'Mo', 'Go', 'To'] : ['B', 'kB', 'MB', 'GB', 'TB']
  let v = n
  let i = 0
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++ }
  return `${v >= 100 || i === 0 ? count(Math.round(v), lang) : oneDecimal(v, lang)} ${units[i]}`
}

/** A finding's figures ready for its sentence: sizes as sizes, numbers in the reader's language, a failed job
 *  by its name in that language. */
export function findingValues(f: Finding, lang: string): Record<string, string> {
  const out: Record<string, string> = {}
  for (const [k, v] of Object.entries(f)) {
    out[k] = k === 'before' || k === 'now' ? bytes(v as number, lang) : typeof v === 'number' ? v.toLocaleString(lang) : String(v ?? '')
  }
  if (fr(lang) && typeof f.job_fr === 'string' && f.job_fr) out.job = f.job_fr
  return out
}

/** A moment as ``yyyy-mm-dd hh:mm``; '—' for none. */
export const moment = (s: unknown): string => (s ? String(s).slice(0, 16).replace('T', ' ') : '—')
