// Cutover plans (liberty/cutover, routes liberty/web/cutover.py): the page's plain logic — moments shown and taken
// in the browser's time (the server keeps UTC), durations, a task's texts in the session's language, what is late, its
// details (application, entity… : the board's filters, its contributors, its file as a link) — and the routes. No React
// here: pages/Cutover draws it.
import { api, apiDownload, apiUpload } from '../api/client'
import { safeUrl } from './cells'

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

/** A task's details beside its team and owner (liberty/cutover/engine.py DETAILS): the system it touches, who validates
 *  it, who works on it with the owner, the company / entity concerned, the setup file or script it uses. */
export const DETAILS = ['application', 'referent', 'contributors', 'entity', 'file'] as const

/** The values a key takes across the tasks — trimmed, each once, by name: a filter's choices. */
export function distinct(tasks: Task[], key: string): string[] {
  const seen = new Set<string>()
  for (const x of tasks) {
    const v = typeof x[key] === 'string' ? x[key].trim() : ''
    if (v) seen.add(v)
  }
  return [...seen].sort((a, b) => a.localeCompare(b, undefined, { sensitivity: 'base' }))
}

/** What the boards filter on: '' = every value; ``status`` also ``open`` (not done); ``q`` searched in the texts. */
export type TaskFilter = { phase?: string; team?: string; status?: string; application?: string; entity?: string; q?: string }
const SEARCHED = ['code', 'title', 'title_fr', 'team', 'owner', 'comments', ...DETAILS]
export function filterTasks(tasks: Task[], f: TaskFilter): Task[] {
  const q = (f.q ?? '').trim().toLowerCase()
  const same = (v: unknown, want: string | undefined) => !want || String(v ?? '').trim() === want
  return tasks.filter((x) => (!f.phase || x.phase === Number(f.phase)) && same(x.team, f.team)
    && same(x.application, f.application) && same(x.entity, f.entity)
    && (!f.status || (f.status === 'open' ? !closed(x) : x.status === f.status))
    && (!q || SEARCHED.some((k) => String(x[k] ?? '').toLowerCase().includes(q))))
}

/** The names in a task's ``contributors``: separated by commas, semicolons or slashes, each once (as the server reads
 *  them to tell the Liberty users among them that the task may start). */
export const peopleOf = (text: string | null | undefined): string[] =>
  [...new Set((text ?? '').split(/[,;/]+/).map((x) => x.trim()).filter(Boolean))]

/** A plan's resource — a person of the project (liberty/cutover/resources.py): matched in the tasks by its name, whatever
 *  its case; ``username`` = the Liberty user it is. The list route adds its ``uses``, how it is ``told`` and the user it
 *  may be (``suggestion``). */
export type Told = 'liberty' | 'email' | 'none'
export type Uses = { owner: number; referent: number; contributor: number; tasks: string[] }
export type Resource = {
  id?: number; name: string; organisation?: string | null; role?: string | null; email?: string | null; phone?: string | null
  username?: string | null; notes?: string | null; uses?: Uses; told?: Told; suggestion?: string | null
}
export type Person = { username: string; name: string; email?: string | null }
export const TOLD_TONE: Record<Told, string> = { liberty: 'green', email: 'orange', none: 'red' }

/** A name as it is matched: trimmed, lower case. */
export const nameKey = (v: string | null | undefined): string => (v ?? '').trim().toLowerCase()

/** How a resource is told when a task of theirs may start (as the server tells it): through Liberty when linked to a
 *  user (one of *usernames*) or when its name is a user name, by its own e-mail, else not at all. */
export function toldOf(r: Partial<Resource>, usernames: string[]): Told {
  const known = new Set(usernames.map(nameKey))
  if ((r.username && known.has(nameKey(r.username))) || known.has(nameKey(r.name))) return 'liberty'
  return (r.email ?? '').trim() ? 'email' : 'none'
}

/** Where a name is used in the tasks: as owner, referent, among the contributors — and the tasks holding it. */
export function usesOf(tasks: Task[], name: string): { owner: number; referent: number; contributor: number; tasks: Task[] } {
  const k = nameKey(name)
  const out = { owner: 0, referent: 0, contributor: 0, tasks: [] as Task[] }
  if (!k) return out
  const holds = (v: unknown) => peopleOf(typeof v === 'string' ? v : '').some((x) => nameKey(x) === k)
  for (const x of tasks) {
    const o = holds(x.owner), r = holds(x.referent), c = holds(x.contributors)
    if (o) out.owner++
    if (r) out.referent++
    if (c) out.contributor++
    if (o || r || c) out.tasks.push(x)
  }
  return out
}

/** *text* (an owner, a referent, contributors) with the name *old* (whatever its case) written *now* — the separators and
 *  spaces kept; the text as it is when it does not hold it. */
export function renameIn(text: string | null | undefined, old: string, now: string): string {
  const v = text ?? ''
  if (!nameKey(old)) return v
  return v.split(/([,;/]+)/).map((part, i) => {
    if (i % 2 === 1 || nameKey(part) !== nameKey(old)) return part
    const lead = part.slice(0, part.length - part.trimStart().length)
    const trail = part.slice(part.trimEnd().length)
    return `${lead}${now}${trail}`
  }).join('')
}

/** Contributors with *name* added (once, whatever its case) — written ``A, B`` — or taken out. */
export const withName = (text: string | null | undefined, name: string): string => {
  const names = peopleOf(text)
  return (name.trim() && !names.some((x) => nameKey(x) === nameKey(name)) ? [...names, name.trim()] : names).join(', ')
}
export const withoutName = (text: string | null | undefined, name: string): string =>
  peopleOf(text).filter((x) => nameKey(x) !== nameKey(name)).join(', ')

/** The Liberty user an unlinked resource may be: the one with its e-mail, else the one with its name as display name
 *  (or user name). null when it is linked or none is found. */
export function suggestionFor(r: Partial<Resource>, users: Person[]): string | null {
  if (r.username) return null
  const mail = nameKey(r.email)
  const byMail = mail ? users.find((u) => nameKey(u.email) === mail) : undefined
  if (byMail) return byMail.username
  const k = nameKey(r.name)
  return (k && (users.find((u) => nameKey(u.name) === k) ?? users.find((u) => nameKey(u.username) === k))?.username) || null
}

/** The names a task holds (owner, referent, contributors) that are not resources of the plan: made resources when the
 *  task is saved. */
export function newPeople(task: Task, resources: Resource[]): string[] {
  const known = new Set(resources.map((r) => nameKey(r.name)))
  const seen = new Set<string>()
  const out: string[] = []
  for (const n of [...peopleOf(task.owner), ...peopleOf(task.referent), ...peopleOf(task.contributors)]) {
    if (known.has(nameKey(n)) || seen.has(nameKey(n))) continue
    seen.add(nameKey(n))
    out.push(n)
  }
  return out
}

/** The resources the list shows: *q* in their texts, *organisation* ('' = every one); by name. */
export function filterResources(list: Resource[], f: { q?: string; organisation?: string }): Resource[] {
  const q = (f.q ?? '').trim().toLowerCase()
  return list.filter((r) => (!f.organisation || (r.organisation ?? '').trim() === f.organisation)
    && (!q || [r.name, r.organisation, r.role, r.email, r.phone, r.username].some((v) => String(v ?? '').toLowerCase().includes(q))))
    .sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }))
}

/** A resource's organisation and role on one line. */
export const orgRole = (r: Partial<Resource>): string => [r.organisation, r.role].map((x) => (x ?? '').trim()).filter(Boolean).join(' · ')

/** A task's ``file`` shown: its name and, when it holds an http(s) address (``Setup.xlsx (https://…)`` or the address
 *  alone), the link — safe addresses only. The name is the text without the address, else the address's last part. */
export function fileLink(text: string | null | undefined): { name: string; url: string | null } {
  const v = (text ?? '').trim()
  const m = /https?:\/\/[^\s()<>"]+/i.exec(v)
  const url = m ? safeUrl(m[0]) : null
  if (!m || !url) return { name: v, url: null }
  const name = (v.slice(0, m.index) + v.slice(m.index + m[0].length)).replace(/\(\s*\)/g, '').replace(/\s+/g, ' ').trim()
  if (name) return { name, url }
  const u = new URL(url)
  const last = u.pathname.split('/').filter(Boolean).pop() ?? ''
  let shown = last
  try { shown = decodeURIComponent(last) } catch { /* shown as written */ }
  return { name: shown || u.host, url }
}

/** What a task waits for, short: its first *n* codes and how many more (a long list in a row stays on one line). */
export function shortAfter(after: string | null | undefined, n = 3): { shown: string; more: number } {
  const codes = codesOf(after)
  return { shown: codes.slice(0, n).join(', '), more: Math.max(0, codes.length - n) }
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
    /** A plan's people with their uses, how each is told, the user it may be; ``from_tasks`` = the tasks' names no person yet. */
    resources: (id: number) => api.get<{ resources: Resource[]; from_tasks: number }>(`${base}/plans/${id}/resources`),
    addResource: (id: number, r: Partial<Resource>) => api.post<{ id: number; renamed: number }>(`${base}/plans/${id}/resources`, r),
    /** A person changed; renamed, it is renamed in every task of the plan (``renamed`` = the tasks changed). */
    saveResource: (id: number, rid: number, r: Partial<Resource>) => api.put<{ id: number; renamed: number }>(`${base}/plans/${id}/resources/${rid}`, r),
    /** A person removed; *force* = although tasks name it (their texts stay). */
    deleteResource: (id: number, rid: number, force: boolean) =>
      api.del<{ deleted: number; tasks: number }>(`${base}/plans/${id}/resources/${rid}?force=${force ? 'true' : 'false'}`),
    /** A person made of every name the tasks hold that is none yet, linked to the Liberty user it is. */
    fromTasks: (id: number) => api.post<{ names: string[]; created: number; linked: number }>(`${base}/plans/${id}/resources/from-tasks`),
    /** The plan as a file another installation imports (``<name>.cutover.json``), handed to the browser. */
    exportPlan: (id: number, name: string) => apiDownload(`${base}/plans/${id}/export`, planFileName(name)),
    /** The plan as an Excel runbook (built by the server: phases and sections grouped, a status list, a summary that
     *  counts as it is filled), its texts in *lang*, its times in the reader's time zone. */
    runbook: (id: number, name: string, lang: string, tz: string) =>
      apiDownload(`${base}/plans/${id}/runbook?lang=${encodeURIComponent(lang)}&tz=${encodeURIComponent(tz)}`,
        `${planFileName(name).replace(/\.cutover\.json$/, '')}.runbook.xlsx`),
    /** A plan's file made a new plan here (in the environment picked): its name, its statuses back to do or kept. */
    importPlan: (file: unknown, name: string, reset: boolean) =>
      api.post<{ id: number; name: string; phases: number; tasks: number }>(
        `${base}/plans/import?name=${encodeURIComponent(name.trim())}&reset=${reset ? 'true' : 'false'}`, file),
    /** What a filled Excel runbook changes in the plan — nothing written (liberty/cutover/runbook_import.py). */
    runbookPreview: (id: number, file: File) => apiUpload<RunbookPreview>(`${base}/plans/${id}/runbook/preview`, file),
    /** The filled runbook written into the plan; *other* = applied although it was downloaded from another plan. */
    runbookApply: (id: number, file: File, other: boolean) =>
      apiUpload<RunbookApplied>(`${base}/plans/${id}/runbook/apply`, file, 'file', { other: other ? 'true' : 'false' }),
  }
}

/** The fields a runbook brings back (liberty/cutover/runbook_import.py FIELDS), in the order they are shown. */
export const RUNBOOK_FIELDS = ['status', 'started_at', 'finished_at', 'minutes', 'owner', 'contributors', 'referent', 'application', 'entity', 'comments'] as const
export type RunbookChange = { code: string; title?: string | null; title_fr?: string | null; row: number; field: string; before: any; after: any }
export type RunbookProblem = { kind: 'status' | 'date' | 'duration' | 'duplicate' | 'unknown_code'; row: number; code: string | null; field: string | null; value: string | null; blocking: boolean }
export type RunbookPreview = {
  meta: { app: string; plan: number | null; name: string; lang: string; tz: string; sheet: string; columns: string[] }
  other_plan: boolean; changes: RunbookChange[]; problems: RunbookProblem[]; blocking: number; ignored: number; rows: number; tasks: number; unknown: string[]
}
export type RunbookApplied = { tasks: number; changes: number; rows: number; ignored: number; unknown: string[] }

/** A preview's changes per task, in the workbook's order, each task's fields in RUNBOOK_FIELDS' order. */
export function changesByTask(changes: RunbookChange[]): { code: string; title: string | null; title_fr: string | null; changes: RunbookChange[] }[] {
  const out = new Map<string, { code: string; title: string | null; title_fr: string | null; changes: RunbookChange[] }>()
  for (const c of changes) {
    const g = out.get(c.code) ?? { code: c.code, title: c.title ?? null, title_fr: c.title_fr ?? null, changes: [] }
    g.changes.push(c)
    out.set(c.code, g)
  }
  const rank = (f: string) => { const i = (RUNBOOK_FIELDS as readonly string[]).indexOf(f); return i < 0 ? RUNBOOK_FIELDS.length : i }
  return [...out.values()].map((g) => ({ ...g, changes: [...g.changes].sort((a, b) => rank(a.field) - rank(b.field)) }))
}

/** A runbook change's value as the dialog shows it: a moment in the browser's time, minutes as a duration, a status
 *  through *statusLabel*, a text as it is — '' for none (the dialog shows a dash). */
export function runbookValue(field: string, v: unknown, fr: boolean, statusLabel: (s: string) => string): string {
  if (v == null || v === '') return ''
  if (field === 'status') return statusLabel(String(v))
  if (field === 'started_at' || field === 'finished_at') return local(String(v))
  if (field === 'minutes') return duration(Number(v), fr)
  return String(v)
}

/** The problems a preview names: those that stop the import (fix the workbook), the codes not in the plan (left out). */
export function runbookProblems(problems: RunbookProblem[]): { blocking: RunbookProblem[]; unknown: string[] } {
  return { blocking: problems.filter((p) => p.blocking), unknown: problems.filter((p) => p.kind === 'unknown_code' && p.code).map((p) => p.code as string) }
}
export type CutoverApi = ReturnType<typeof cutoverApi>

/** The run a notification opens: ``?run=<id>`` on the page's address, else null. */
export function runOf(search: string): number | null {
  const v = new URLSearchParams(search).get('run')
  const n = v ? Number(v) : NaN
  return Number.isInteger(n) && n > 0 ? n : null
}

/** The format of a plan's file (liberty/cutover/transfer.py): what the import dialog checks before sending it. */
export const PLAN_FORMAT = 'liberty-cutover-plan'
export const PLAN_VERSION = 1

/** ``<plan name>.cutover.json`` — the characters a file name cannot hold replaced (as the server names it). */
export function planFileName(name: string): string {
  // eslint-disable-next-line no-control-regex
  const safe = (name ?? '').trim().replace(/[\\/:*?"<>|\x00-\x1f]+/g, '_').replace(/^[ .]+|[ .]+$/g, '') || 'plan'
  return `${safe.slice(0, 120)}.cutover.json`
}

/** What the import dialog says of a file before it is sent: its plan's name and application, how many phases, tasks,
 *  owners and tasks not to do — or why it is not a plan's file (``json``, ``format``, ``version``: a newer Liberty).
 *  The server checks the rest (codes, waits, kinds…) and says each problem. */
export type PlanFileSummary = { name: string; app: string; phases: number; tasks: number; owners: number; started: number }
export function readPlanFile(text: string): { ok: true; data: Record<string, unknown>; summary: PlanFileSummary } | { ok: false; error: 'json' | 'format' | 'version' } {
  let data: unknown
  try { data = JSON.parse(text.replace(/^\uFEFF/, '')) } catch { return { ok: false, error: 'json' } }
  if (!data || typeof data !== 'object' || Array.isArray(data) || (data as Record<string, unknown>).format !== PLAN_FORMAT) return { ok: false, error: 'format' }
  const d = data as Record<string, any>
  if (typeof d.version !== 'number' || d.version > PLAN_VERSION) return { ok: false, error: 'version' }
  const tasks: Task[] = Array.isArray(d.tasks) ? d.tasks.filter((x: unknown) => x && typeof x === 'object') : []
  const owners = new Set(tasks.map((x) => (typeof x.owner === 'string' ? x.owner.trim() : '')).filter(Boolean))
  return { ok: true, data: d, summary: {
    name: typeof d.name === 'string' ? d.name.trim() : '', app: typeof d.app === 'string' ? d.app : '',
    phases: Array.isArray(d.phases) ? d.phases.length : 0, tasks: tasks.length, owners: owners.size,
    started: tasks.filter((x) => x.status && x.status !== 'todo').length,
  } }
}
