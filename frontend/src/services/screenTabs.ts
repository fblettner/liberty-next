// A page of several screens as tabs (``/screens/<app>/<entry>``): the menu entry it opens, found in the application's
// menu (no React here; tested).
import type { MenuNode } from '../types/menus'

/** The entry *id* of a menu tree (searched in its folders), else null. */
export function findEntry(nodes: MenuNode[] | undefined, id: string): MenuNode | null {
  for (const n of nodes ?? []) {
    if (n.id === id) return n
    const below = findEntry(n.items, id)
    if (below) return below
  }
  return null
}
