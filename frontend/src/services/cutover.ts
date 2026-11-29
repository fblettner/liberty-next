// Cutover plans (liberty/cutover, routes liberty/web/cutover.py): the page's plain logic — moments shown and taken
// in the browser's time (the server keeps UTC), durations, a task's texts in the session's language, what is late —
// and the routes. No React here: pages/Cutover draws it.
import { api } from '../api/client'

export const STATUSES = ['todo', 'in_progress', 'done', 'review', 'failed', 'skipped'] as const
export const KINDS = ['manual', 'check', 'job', 'decision'] as const
export const STATES = ['draft', 'planned', 'running', 'done', 'cancelled'] as const
export type Status = (typeof STATUSES)[number]
export const STATUS_TONE: Record<string, string> = { todo: 'muted', in_progress: 'blue', done: 'green', review: 'orange', failed: 'red', skipped: 'muted' }
export const KIND_TONE: Record<string, string> = { manual: 'muted', check: 'blue', job: 'purple', decision: 'orange' }

/* eslint-disable @typescript-eslint/no-explicit-any */
export type Task = Record<string, any>
export type Phase = { label: string; fr?: string; when: 'before' | 'window' | 'after' }

const pad = (n: number) => String(n).padStart(2, '0')

/** A moment (ISO) in the browser's time: ``yyyy-mm-dd hh:mm`` (or the day alone); '' when there is none. */
export function local(iso: string | null | undefined, withTime = true): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const day = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
  return withTime ? `${day} ${pad(d.getHours())}:${pad(d.getMinutes())}` : day
}

/** What the DateTimePicker holds for a moment (``yyyy-mm-dd hh:mm:ss``, local) — and back to ISO for the server. */
export const toPicker = (iso: string | null | undefined): string => (iso ? `${local(iso)}:00` : '')
export function fromPicker(v: string): string {
  if (!v) return ''
  const d = new Date(v.replace(' ', 'T'))
  return Number.isNaN(d.getTime()) ? '' : d.toISOString()
}

/** Minutes as ``2 h 05`` — ``3.5 d`` from two days (``3,5 j`` in French). */
export function duration(minutes: number | null | undefined, fr = false): string {
  const m = Math.max(0, Math.round(minutes ?? 0))
  if (m >= 2880) return fr ? `${String(Math.round(m / 144) / 10).replace('.', ',')} j` : `${Math.round(m / 144) / 10} d`
  return `${Math.floor(m / 60)} h ${pad(m % 60)}`
}

/** Minutes from T0 as ``T+5:30``. */
export const plus = (m: number): string => `T+${Math.floor(m / 60)}:${pad(m % 60)}`

export const closed = (x: Task): boolean => x.status === 'done' || x.status === 'skipped'
export const alerted = (x: Task): boolean => x.status === 'review' || x.status === 'failed'

/** Not done and its moment passed: its due date, or the end its timeline planned. */
export function late(x: Task, now: string = new Date().toISOString()): boolean {
  return !closed(x) && (!!(x.due && x.due < now) || !!(x.timeline?.end_at && x.timeline.end_at < now))
}

/** When a task is to happen: its planned start in the window, else its due date. */
export const when = (x: Task): string => x.timeline?.start_at ?? x.due ?? ''

/** The codes a task waits for (its ``after``: separated by spaces, commas or semicolons — as the server reads it). */
export const codesOf = (after: string | null | undefined): string[] => (after ?? '').split(/[\s,;]+/).filter(Boolean)

/** A task's / section's / phase's text in the session's language — the other one when it has none. */
export function say(fr: boolean) {
  return {
    title: (x: Task): string => (fr ? x.title_fr || x.title : x.title || x.title_fr) ?? '',
    section: (x: Task): string => (fr ? x.section_fr || x.section : x.section || x.section_fr) ?? '',
    phase: (p: Phase | undefined): string => (p ? (fr ? p.fr || p.label : p.label || p.fr) : '') ?? '',
  }
}

/** The tasks grouped by phase and section, in their order. */
export function groups(tasks: Task[]): { key: string; first: Task; tasks: Task[] }[] {
  const out: { key: string; first: Task; tasks: Task[] }[] = []
  for (const x of tasks) {
    const key = `${x.phase}|${x.section}`
    const last = out[out.length - 1]
    if (last && last.key === key) last.tasks.push(x)
    else out.push({ key, first: x, tasks: [x] })
  }
  return out
}

/** The routes of an application's cutover plans. */
export function cutoverApi(app: string) {
  const base = `/api/cutover/${encodeURIComponent(app)}`
  return {
    templates: (lang: string) => api.get<{ templates: any[] }>(`${base}/templates?lang=${encodeURIComponent(lang)}`),
    plans: () => api.get<{ environment: string; plans: any[] }>(`${base}/plans`),
    create: (body: Record<string, unknown>) => api.post<{ id: number }>(`${base}/plans`, body),
    plan: (id: number) => api.get<any>(`${base}/plans/${id}`),
    savePlan: (id: number, body: Record<string, unknown>) => api.put<{ id: number }>(`${base}/plans/${id}`, body),
    deletePlan: (id: number) => api.del<{ deleted: number }>(`${base}/plans/${id}`),
    saveTask: (id: number, task: Task) => api.post<{ id: number }>(`${base}/plans/${id}/tasks`, task),
    deleteTask: (id: number, taskId: number) => api.del<{ deleted: number }>(`${base}/plans/${id}/tasks/${taskId}`),
    runs: (id: number) => api.get<{ runs: any[] }>(`${base}/plans/${id}/runs`),
    startRun: (id: number, body: Record<string, unknown>) => api.post<{ id: number }>(`${base}/plans/${id}/runs`, body),
    compare: (id: number) => api.get<any>(`${base}/plans/${id}/compare`),
    take: (id: number, runId: number) => api.post<{ changed: number }>(`${base}/plans/${id}/runs/${runId}/take`),
    run: (runId: number) => api.get<any>(`${base}/runs/${runId}`),
    runStatus: (runId: number, taskId: number, status: string, comments?: string) =>
      api.post<{ freed: string[]; notified: string[] }>(`${base}/runs/${runId}/tasks/${taskId}/status`, { status, comments }),
    note: (runId: number, text: string) => api.post(`${base}/runs/${runId}/notes`, { text }),
    endRun: (runId: number, state: 'done' | 'cancelled') => api.post(`${base}/runs/${runId}/end`, { state }),
    deleteRun: (runId: number) => api.del(`${base}/runs/${runId}`),
    people: () => api.get<{ people: { username: string; name: string }[] }>(`${base}/people`),
  }
}
export type CutoverApi = ReturnType<typeof cutoverApi>

/** The run a notification opens: ``?run=<id>`` on the page's address, else null. */
export function runOf(search: string): number | null {
  const v = new URLSearchParams(search).get('run')
  const n = v ? Number(v) : NaN
  return Number.isInteger(n) && n > 0 ? n : null
}
