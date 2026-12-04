// Access → Check a user (no React): the server's answer (GET /admin/access/check) laid out as the menu
// the person sees — each entry under its folder, with its depth — and the entries they are not shown
// gathered into one line at the end, so the list reads as their sidebar.

export type CheckState = 'hidden' | 'works' | 'partial'
export interface CheckEntry {
  id: string
  parent: string | null
  label: string
  type: string
  state: CheckState
  /** read; change = read and change */
  level?: 'read' | 'change'
  cannot_read?: string[]
  cannot_change?: string[]
  can_change?: string[]
  given_by?: { role: string; level: 'read' | 'change' }[]
}
export interface CheckAnswer {
  app: string
  superuser: boolean
  entries: CheckEntry[]
  user?: { username: string; full_name: string | null; roles: string[]; superuser: boolean; active: boolean }
}

export interface CheckRow { entry: CheckEntry; depth: number; folder: boolean }
export interface CheckLayout { rows: CheckRow[]; hidden: CheckEntry[] }

/** The shown entries in menu order, each with its depth; the hidden ones (only the top-most of a hidden
 *  branch: what is under a hidden folder is not named twice) apart. */
export function layOut(answer: CheckAnswer): CheckLayout {
  const entries = answer.entries
  const ids = new Set(entries.map((e) => e.id))
  const children = new Map<string | null, CheckEntry[]>()
  for (const e of entries) {
    const p = e.parent && ids.has(e.parent) && e.parent !== e.id ? e.parent : null
    children.set(p, [...(children.get(p) ?? []), e])
  }
  const rows: CheckRow[] = []
  const hidden: CheckEntry[] = []
  const walk = (parent: string | null, depth: number, seen: Set<string>) => {
    for (const e of children.get(parent) ?? []) {
      if (seen.has(e.id)) continue
      seen.add(e.id)
      if (e.state === 'hidden') { hidden.push(e); continue }
      const kids = children.get(e.id) ?? []
      rows.push({ entry: e, depth, folder: e.type === 'folder' || kids.length > 0 })
      walk(e.id, depth + 1, seen)
    }
  }
  walk(null, 0, new Set())
  return { rows, hidden }
}

/** What to say of an entry: works (in read / read and change), works in read but not change, or
 *  part of it fails. A folder that only holds others says nothing of its own. */
export type Verdict = 'works-read' | 'works-change' | 'read-not-change' | 'partial' | 'none'
export function verdict(e: CheckEntry, folder: boolean): Verdict {
  if (e.state === 'partial') return 'partial'
  if (folder && !e.level) return 'none'
  if (e.level === 'change') return 'works-change'
  if (e.cannot_change?.length) return 'read-not-change'
  return 'works-read'
}

/** The roles that give an entry, the ones giving "read and change" first. */
export function givenBy(e: CheckEntry): string[] {
  const g = [...(e.given_by ?? [])].sort((a, b) => (a.level === b.level ? a.role.localeCompare(b.role) : a.level === 'change' ? -1 : 1))
  return g.map((x) => x.role)
}
