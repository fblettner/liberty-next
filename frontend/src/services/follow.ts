// The long jobs the page follows (a `follow` step of an action: a resend of every failed invoice, an upgrade): each
// one's state read again every few seconds until it ends, whether its window is open or it runs in the background — a
// dashboard card shows it and opens its window again. No React here: common/FollowWindow draws the open job, the cards
// read the list; both subscribe.

/** what a job's state function answers (the plugin function of the `follow` step) */
export interface FollowState {
  state?: string               // queued · running · succeeded · failed · cancelled (anything else: running)
  total?: number | null
  processed?: number | null
  succeeded?: number | null
  failed?: number | null
  summary?: string | null
  error?: string | null
}

export interface FollowedJob {
  id: number
  /** who started it: a dashboard card's key, so the card shows it */
  key: string
  title: string
  state: FollowState
  /** the window is shown for it */
  open: boolean
  /** a Cancel is offered, and was asked for */
  cancellable: boolean
  cancelling: boolean
  cancelMessage?: string | null
  startedAt: number
  /** reading its state failed this many times in a row */
  misses: number
}

export interface FollowSpec {
  key: string
  title: string
  poll: () => Promise<FollowState>
  cancel?: () => Promise<void>
  cancelMessage?: string | null
  everyMs?: number
}

const ENDED = new Set(['succeeded', 'failed', 'cancelled', 'done', 'finished', 'error'])
/** the job has ended (its state says so) */
export const ended = (s: FollowState | undefined) => !!s && ENDED.has(String(s.state ?? '').toLowerCase())
/** how far it is, 0..1 (null: it does not say) */
export function progressOf(s: FollowState): number | null {
  const total = Number(s.total ?? 0), done = Number(s.processed ?? (Number(s.succeeded ?? 0) + Number(s.failed ?? 0)))
  if (ended(s)) return 1
  return total > 0 && Number.isFinite(done) ? Math.max(0, Math.min(1, done / total)) : null
}

type Entry = { job: FollowedJob; spec: FollowSpec; timer: ReturnType<typeof setTimeout> | null; done: (s: FollowState | 'background') => void; settled: boolean }
const jobs = new Map<number, Entry>()
const listeners = new Set<() => void>()
let seq = 0
let snapshot: FollowedJob[] = []
const changed = () => { snapshot = [...jobs.values()].map((e) => e.job); listeners.forEach((f) => f()) }

/** the jobs followed now (ended ones stay until closed) — a stable array between changes */
export const followedJobs = () => snapshot
export function subscribeFollow(f: () => void): () => void { listeners.add(f); return () => { listeners.delete(f) } }

const MAX_MISSES = 5
async function tick(id: number) {
  const e = jobs.get(id)
  if (!e) return
  try {
    const s = await e.spec.poll()
    e.job = { ...e.job, state: s ?? {}, misses: 0 }
  } catch (err) {
    const misses = e.job.misses + 1
    e.job = { ...e.job, misses, ...(misses >= MAX_MISSES ? { state: { ...e.job.state, state: 'failed', error: err instanceof Error ? err.message : String(err) } } : {}) }
  }
  if (!jobs.has(id)) return
  if (ended(e.job.state)) {
    e.timer = null
    // the step goes on with the final state, unless it was sent to the background (it already went on)
    if (!e.settled) { e.settled = true; e.done(e.job.state) }
  } else e.timer = setTimeout(() => void tick(id), e.spec.everyMs ?? 1500)
  changed()
}

/** follow a job: its window opens; the promise ends with its last state when it ends with its window open, or with
 *  `'background'` when the user sends it to the background (it is still followed, shown on its card) */
export function follow(spec: FollowSpec): Promise<FollowState | 'background'> {
  const id = ++seq
  return new Promise((resolve) => {
    const job: FollowedJob = { id, key: spec.key, title: spec.title, state: { state: 'running' }, open: true, cancellable: !!spec.cancel, cancelling: false,
      cancelMessage: spec.cancelMessage, startedAt: Date.now(), misses: 0 }
    jobs.set(id, { job, spec, timer: null, done: resolve, settled: false })
    changed()
    void tick(id)
  })
}

/** the window of a job: shown again (from its card), or closed — an ended job closed is forgotten; a running one goes
 *  on in the background */
export function showJob(id: number, open: boolean) {
  const e = jobs.get(id)
  if (!e) return
  if (!open && ended(e.job.state)) { forget(id); return }
  e.job = { ...e.job, open }
  if (!open && !e.settled) { e.settled = true; e.done('background') }
  changed()
}

/** ask a running job to stop (its state function says when it has) */
export async function cancelJob(id: number): Promise<void> {
  const e = jobs.get(id)
  if (!e?.spec.cancel || ended(e.job.state)) return
  e.job = { ...e.job, cancelling: true }
  changed()
  try { await e.spec.cancel() } catch (err) {
    e.job = { ...e.job, cancelling: false, state: { ...e.job.state, error: err instanceof Error ? err.message : String(err) } }
    changed()
  }
}

export function forget(id: number) {
  const e = jobs.get(id)
  if (!e) return
  if (e.timer) clearTimeout(e.timer)
  if (!e.settled) { e.settled = true; e.done(e.job.state) }
  jobs.delete(id)
  changed()
}
