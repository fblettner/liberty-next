// The roles list of Access → Roles, as the person looks for one (no React): grouped by the application
// that ships the role (a predefined role, `delivery.app`), the installation's own roles last; a search
// on the name, the label and the description; how many people hold each.

/** What the server says of a predefined role (GET /admin/access/roles `delivery`). */
export interface RoleDelivery {
  app: string | null
  label: string
  /** true: the role follows the delivery (what an upgrade adds or withdraws reaches it). */
  follows: boolean
  /** A role added before roles followed the delivery: what following it would add / take away. */
  adds?: string[]
  withdraws?: string[]
}
export interface ListedRole { name: string; description: string | null; permissions: string[]; delivery?: RoleDelivery }
export interface RoleHolder { username: string; roles: string[] }

/** The group of the roles Liberty itself ships (a predefined role of no application). */
export const LIBERTY_GROUP = ':liberty'

export interface RoleGroup<R extends ListedRole = ListedRole> {
  /** the application's id; LIBERTY_GROUP for Liberty's own predefined roles; '' for the installation's own roles */
  app: string
  roles: { role: R; title: string; people: number }[]
}

/** The name a role is shown with: the delivery's label, else its name. */
export const roleTitle = (r: ListedRole): string => r.delivery?.label || r.name

/** How many people hold each role. */
export function peopleCount(users: RoleHolder[]): Record<string, number> {
  const out: Record<string, number> = {}
  for (const u of users) for (const r of u.roles) out[r] = (out[r] ?? 0) + 1
  return out
}

const fold = (s: string): string => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()

/** Whether the role answers the search (every word in its name, label or description). */
export function roleMatches(r: ListedRole, query: string): boolean {
  const words = fold(query).split(/\s+/).filter(Boolean)
  if (!words.length) return true
  const hay = fold([r.name, r.delivery?.label ?? '', r.description ?? '', r.delivery?.app ?? ''].join(' '))
  return words.every((w) => hay.includes(w))
}

/** The roles grouped by application (by the application's id), each group sorted by title: Liberty's
 *  own predefined roles first, the installation's own roles (app '') last. A group with no role left after the search is dropped. */
export function groupRoles<R extends ListedRole>(roles: R[], users: RoleHolder[], query = ''): RoleGroup<R>[] {
  const people = peopleCount(users)
  const groups = new Map<string, RoleGroup<R>>()
  for (const r of roles) {
    if (!roleMatches(r, query)) continue
    const app = r.delivery ? (r.delivery.app || LIBERTY_GROUP) : ''
    const g = groups.get(app) ?? { app, roles: [] }
    g.roles.push({ role: r, title: roleTitle(r), people: people[r.name] ?? 0 })
    groups.set(app, g)
  }
  for (const g of groups.values()) g.roles.sort((a, b) => a.title.localeCompare(b.title))
  const rank = (app: string) => (app === LIBERTY_GROUP ? 0 : app === '' ? 2 : 1)
  return [...groups.values()].sort((a, b) => rank(a.app) - rank(b.app) || a.app.localeCompare(b.app))
}
