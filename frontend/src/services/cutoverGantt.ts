// The cutover timeline's plain logic (pages/Cutover/Timeline draws it): the rows — each section of the window a
// heading with its span, then its tasks in the order they start —, the time axis in the browser's clock with its days,
// the links between a task and what it waits for, the scale levels. No React here.
import { codesOf } from './cutover'
import type { Task } from './cutover'

export type GanttRow =
  | { kind: 'section'; key: string; first: Task; start: number; end: number; count: number; done: number; critical: boolean }
  | { kind: 'task'; key: string; task: Task }

const isClosed = (x: Task) => x.status === 'done' || x.status === 'skipped'

/** The window's rows: each section (phase + section) a heading spanning its tasks, sections in the order they start;
 *  *criticalOnly* keeps the critical path alone (and the sections it crosses). */
export function ganttRows(tasks: Task[], criticalOnly = false): GanttRow[] {
  const placed = tasks.filter((x) => x.timeline && (!criticalOnly || x.timeline.critical))
  const bySection = new Map<string, Task[]>()
  for (const x of placed) {
    const key = `${x.phase}|${x.section ?? ''}`
    bySection.set(key, [...(bySection.get(key) ?? []), x])
  }
  const order = (a: Task, b: Task) => a.timeline.start - b.timeline.start || (a.seq ?? 0) - (b.seq ?? 0)
  const sections = [...bySection.entries()].map(([key, xs]) => {
    const sorted = [...xs].sort(order)
    return { key, tasks: sorted, start: Math.min(...xs.map((x) => x.timeline.start)), end: Math.max(...xs.map((x) => x.timeline.end)) }
  }).sort((a, b) => a.start - b.start || order(a.tasks[0], b.tasks[0]))
  const rows: GanttRow[] = []
  for (const s of sections) {
    rows.push({ kind: 'section', key: `s:${s.key}`, first: s.tasks[0], start: s.start, end: s.end, count: s.tasks.length,
      done: s.tasks.filter(isClosed).length, critical: s.tasks.some((x) => x.timeline.critical) })
    for (const x of s.tasks) rows.push({ kind: 'task', key: `t:${x.id ?? x.code}`, task: x })
  }
  return rows
}

/** Pixels for an hour, from narrow to wide; the default fits a two-day window on a laptop screen. */
export const SCALES = [8, 11, 14, 18, 22, 28, 34, 44, 52, 66, 80, 100, 120]
export const DEFAULT_SCALE = 22

/** The pixels per hour that show *minutes* in *width* pixels, as one of the scale levels (the widest that fits). */
export function fitScale(minutes: number, width: number): number {
  const fits = SCALES.filter((s) => (minutes / 60) * s <= width)
  return fits.length ? fits[fits.length - 1] : SCALES[0]
}

export type Tick = { m: number; clock: string; day: string | null }
const STEPS = [15, 30, 60, 120, 180, 240, 360, 720, 1440]
const pad = (n: number) => String(n).padStart(2, '0')

/** The axis: a tick every *step* minutes (the smallest that leaves ~70 px between labels), its clock time when the
 *  plan has a T0 (else ``T+h:mm``), and the day's name on the first tick of each day. */
export function ganttTicks(total: number, pxPerHour: number, t0: string | null | undefined, locale = 'en'): Tick[] {
  const step = STEPS.find((s) => (s / 60) * pxPerHour >= 70) ?? 1440
  const start = t0 ? new Date(t0) : null
  const ticks: Tick[] = []
  let lastDay = ''
  for (let m = 0; m <= total; m += step) {
    if (!start) { ticks.push({ m, clock: `T+${Math.floor(m / 60)}:${pad(m % 60)}`, day: null }); continue }
    const at = new Date(start.getTime() + m * 60000)
    const day = at.toLocaleDateString(locale, { weekday: 'short', day: 'numeric', month: 'short' })
    ticks.push({ m, clock: `${pad(at.getHours())}:${pad(at.getMinutes())}`, day: day !== lastDay ? day : null })
    lastDay = day
  }
  return ticks
}

/** Minutes from T0 to *now*, or null when there is no T0 or now is outside [0, *total*]. */
export function nowAt(t0: string | null | undefined, total: number, now: Date = new Date()): number | null {
  if (!t0) return null
  const m = (now.getTime() - new Date(t0).getTime()) / 60000
  return m >= 0 && m <= total ? m : null
}

export type Link = { from: string; to: string; critical: boolean }

/** The waits between the tasks shown: a link from what a task waits for to the task, critical when both are on it. */
export function ganttLinks(rows: GanttRow[]): Link[] {
  const shown = new Map(rows.flatMap((r) => (r.kind === 'task' ? [[r.task.code as string, r.task] as const] : [])))
  const out: Link[] = []
  for (const x of shown.values()) {
    for (const c of codesOf(x.after)) {
      const from = shown.get(c)
      if (from && c !== x.code) out.push({ from: c, to: x.code, critical: !!(from.timeline.critical && x.timeline.critical) })
    }
  }
  return out
}

/** The days the window crosses, in minutes from T0 (the first and last cut to the window) — drawn as alternating
 *  bands; none without a T0. */
export function dayBands(t0: string | null | undefined, total: number): { start: number; end: number }[] {
  if (!t0) return []
  const start = new Date(t0)
  const out: { start: number; end: number }[] = []
  let from = 0
  const next = new Date(start)
  for (;;) {
    next.setHours(24, 0, 0, 0)                                   // the next local midnight
    const m = Math.round((next.getTime() - start.getTime()) / 60000)
    if (m >= total) { out.push({ start: from, end: total }); return out }
    out.push({ start: from, end: m })
    from = m
  }
}

/** How much of a task is done, 0..1: a closed task all of it, one in progress up to *now* (half when now is not in
 *  it), the others none. */
export function progressOf(x: Task, now: number | null): number {
  if (x.status === 'done' || x.status === 'skipped') return 1
  if (x.status !== 'in_progress' || !x.timeline) return 0
  const { start, end } = x.timeline
  if (now == null || end <= start || now <= start || now >= end) return 0.5
  return (now - start) / (end - start)
}

/** The two letters shown for a person or a team ("Jane Doe" → JD, "dba" → DB); '' for nobody. */
export function initials(name: string | null | undefined): string {
  const words = (name ?? '').trim().split(/[\s._@-]+/).filter(Boolean)
  if (!words.length) return ''
  return (words.length > 1 ? words[0][0] + words[1][0] : words[0].slice(0, 2)).toUpperCase()
}

/** A stable pick among *n* colours for a name — the same person always gets the same one. */
export function tint(name: string, n: number): number {
  let h = 0
  for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return h % n
}

/** A moment, short: "Dec 14, 21:00" in the browser's language and clock. */
export function shortWhen(iso: string | null | undefined, locale = 'en'): string {
  if (!iso) return ''
  const d = new Date(iso)
  return `${d.toLocaleDateString(locale, { month: 'short', day: 'numeric' })}, ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}
