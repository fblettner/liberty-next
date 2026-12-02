// The bell's list (components/NotificationBell): Liberty's own notifications and every application's notices
// (GET /api/notifications/sources/{app}) in ONE list, newest first, each row tagged with whose it is. Pure.
import type { Notification, NoticeSource, SourceNotice } from '../types/notifications'

/** The origin of Liberty's own notifications (an application's is its name). */
export const LIBERTY = ''

/** What a notice's actions did, as its row says it: some failed (red), or all ran (green). */
export interface ActionsSaid { tone: 'red' | 'green'; failed: number; ran: number }

/** One row of the bell. */
export interface BellRow {
  /** unique across the list: the origin and the notice's id */
  key: string
  /** '' = Liberty's inbox, else the application the notice is from */
  origin: string
  /** whose it is, as the row's tag says it */
  tag: string
  id: string
  subject: string
  /** the first line of its message */
  line: string
  /** when it came (ISO), null when unknown */
  at: string | null
  read: boolean
  /** the route a click opens */
  link: string | null
  /** its facts, in one line (an invoice's `doc · dct · kco`) */
  meta: string
  actions: ActionsSaid | null
}

/** The first line of a message that says something, trimmed. */
export function firstLine(text: string | null | undefined): string {
  for (const line of String(text ?? '').split(/\r?\n/)) {
    const s = line.trim()
    if (s) return s
  }
  return ''
}

/** What a notice's actions did — null when it ran none. */
export function actionsOf(failed: number, ran: number): ActionsSaid | null {
  const f = Math.max(0, Math.floor(failed || 0))
  const r = Math.max(f, Math.floor(ran || 0))
  if (r === 0) return null
  return { tone: f > 0 ? 'red' : 'green', failed: f, ran: r }
}

export function libertyRow(n: Notification, tag: string): BellRow {
  return {
    key: `${LIBERTY}:${n.id}`, origin: LIBERTY, tag, id: n.id, subject: n.subject, line: firstLine(n.body),
    at: n.created_at, read: n.read, link: n.link, meta: '', actions: null,
  }
}

export function sourceRow(source: Pick<NoticeSource, 'app' | 'label'>, n: SourceNotice): BellRow {
  return {
    key: `${source.app}:${n.id}`, origin: source.app, tag: source.label || source.app, id: n.id, subject: n.subject,
    line: firstLine(n.body), at: n.at || null, read: n.read, link: n.link, meta: (n.meta ?? []).filter((m) => m.trim()).join('  ·  '),
    actions: actionsOf(n.failed, n.ran),
  }
}

function timeOf(at: string | null): number {
  const ms = at ? Date.parse(at) : NaN
  return Number.isNaN(ms) ? -Infinity : ms
}

/** Every list in one, newest first (a row without a time last), at most *limit* rows. */
export function mergeRows(groups: BellRow[][], limit: number): BellRow[] {
  const all = groups.flat().map((row, i) => ({ row, i, t: timeOf(row.at) }))
  all.sort((a, b) => (b.t - a.t) || (a.i - b.i))
  return all.slice(0, Math.max(0, limit)).map((x) => x.row)
}

/** The badge's count: Liberty's unread and every application's. */
export function totalUnread(own: number, bySource: Record<string, { unread: number } | undefined>): number {
  return Object.values(bySource).reduce((sum, s) => sum + Math.max(0, s?.unread ?? 0), Math.max(0, own))
}

/** What the badge says: nothing at zero, `99+` past 99. */
export function badgeText(count: number): string {
  return count <= 0 ? '' : count > 99 ? '99+' : String(count)
}

/** *rows* with the row *key* read. */
export function withRead<T extends { read: boolean }>(rows: T[], isIt: (row: T) => boolean): T[] {
  return rows.map((r) => (isIt(r) && !r.read ? { ...r, read: true } : r))
}

/** The sources whose notices "Mark all read" marks in their application. */
export function markableSources(sources: NoticeSource[]): NoticeSource[] {
  return sources.filter((s) => s.read_all)
}
