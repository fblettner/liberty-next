// The application switcher's list: each application under its menu's label, sorted by its menu's `order` (then by
// label), under its menu's `group` heading — the groups in the order of their first application; the Liberty Next
// workspace (superusers) last, under the administration heading. Pure: tested in appSwitcher.test.ts.
export interface SwitcherApp { name: string }
export interface SwitcherMenu { label?: string; order?: number | null; group?: string | null }
export interface SwitcherOption { value: string; label: string; group?: string }

export function switcherOptions(apps: SwitcherApp[], menus: Record<string, SwitcherMenu> | null | undefined,
  liberty: { app: string; label: string } | null | undefined, adminGroup: string): SwitcherOption[] {
  const rows = apps.map((a) => {
    const m = menus?.[a.name]
    return { value: a.name, label: m?.label || a.name, order: m?.order ?? Number.MAX_SAFE_INTEGER, group: m?.group || undefined }
  })
  rows.sort((x, y) => x.order - y.order || x.label.localeCompare(y.label))
  // the groups in the order of their first application; an application without one before them
  const firstOf = new Map<string, number>()
  rows.forEach((r, i) => { if (r.group && !firstOf.has(r.group)) firstOf.set(r.group, i) })
  const rank = (r: { group?: string }, i: number) => (r.group ? firstOf.get(r.group)! : -1) * 1e6 + i
  const ordered = rows.map((r, i) => ({ r, k: rank(r, i) })).sort((a, b) => a.k - b.k).map(({ r }) => r)
  const out: SwitcherOption[] = ordered.map(({ value, label, group }) => ({ value, label, ...(group ? { group } : {}) }))
  if (liberty) out.push({ value: liberty.app, label: liberty.label, ...(out.some((o) => o.group) ? { group: adminGroup } : {}) })
  return out
}
