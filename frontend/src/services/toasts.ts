// What the application tells the user once something is done and its window is closed (a save's answer, an
// action's message): the list of notices and how long each stays. No React here.

export type ToastTone = 'ok' | 'info' | 'warning' | 'error'

export interface Toast {
  id: number
  tone: ToastTone
  /** What was done, on what: "UBL · 8001 RM 00020". */
  title: string
  /** What the server said it did. */
  message?: string
  /** What it warned about, one line each. */
  lines?: string[]
  /** Stays until closed. Otherwise it goes by itself. */
  sticky: boolean
}

/** How long a notice that goes by itself stays, in ms: longer when there is more to read. */
export function stayMs(t: Pick<Toast, 'message' | 'title'>): number {
  const words = `${t.title} ${t.message ?? ''}`.trim().split(/\s+/).length
  return Math.min(12000, 4000 + words * 250)
}

/** A save's answer as a notice — null when the server said nothing (the form simply closes). A warning stays
 *  until closed: it is what the user has to act on. */
export function savedToast(title: string, said: { message?: string | null; warnings?: string | null }): Omit<Toast, 'id'> | null {
  const message = (said.message ?? '').trim()
  // one warning per item; a warning written on several lines keeps them (the server joins its items with "; ")
  const lines = (said.warnings ?? '').split(/;\s+(?=\[|[A-Z0-9])/).map((l) => l.trim().replace(/\n\s+/g, '\n')).filter(Boolean)
  if (!message && lines.length === 0) return null
  return { tone: lines.length ? 'warning' : 'ok', title, message: message || undefined, lines: lines.length ? lines : undefined, sticky: lines.length > 0 }
}

/** The list with one more notice — the newest last, at most *max* kept (the oldest that goes by itself leaves first). */
export function pushToast(list: Toast[], toast: Toast, max = 4): Toast[] {
  const next = [...list, toast]
  while (next.length > max) {
    const i = next.findIndex((t) => !t.sticky)
    next.splice(i >= 0 ? i : 0, 1)
  }
  return next
}
