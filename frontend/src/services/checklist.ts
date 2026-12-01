// Several codes ticked as cards (a column's ``checklist``): the lookup's rows gathered under their group, each with its
// label and hint, and what ticking all or none of a group gives (no React here; tested).

export interface ChecklistChoice { value: string; label: string; hint: string }
export interface ChecklistGroup { title: string; choices: ChecklistChoice[] }

/** The lookup's rows as groups of choices, in the order the rows come (a row without a group goes under ''). */
export function checklistGroups(rows: Record<string, unknown>[], keys: { value: string; label: string; group?: string | null; hint?: string | null }): ChecklistGroup[] {
  const out: ChecklistGroup[] = []
  const at = new Map<string, ChecklistGroup>()
  const seen = new Set<string>()
  for (const r of rows) {
    const value = String(r[keys.value] ?? '').trim()
    if (!value || seen.has(value)) continue
    seen.add(value)
    const title = keys.group ? String(r[keys.group] ?? '').trim() : ''
    let g = at.get(title)
    if (!g) { g = { title, choices: [] }; at.set(title, g); out.push(g) }
    g.choices.push({ value, label: String(r[keys.label] ?? '').trim() || value, hint: keys.hint ? String(r[keys.hint] ?? '').trim() : '' })
  }
  return out
}

/** The codes after a group is ticked whole (*all*) or emptied — the other groups' codes kept, in their order. */
export function tickGroup(codes: string[], group: ChecklistGroup, all: boolean): string[] {
  const mine = new Set(group.choices.map((c) => c.value))
  const kept = codes.filter((c) => !mine.has(c))
  return all ? [...kept, ...group.choices.map((c) => c.value)] : kept
}
