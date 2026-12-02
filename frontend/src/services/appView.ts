// The default view an APPLICATION gives a screen (`Screen.view_from`, liberty/screens/app_hooks.py): the server
// answers it normalised on the screen (`app_view`) — the columns it names in its order, each with its title in the
// reader's language, width, wrap, alignment, the hidden ones; a sort; a row cap. Here, no React:
//  * `withAppView` — the screen's shared views with the application's in the place of the DEFAULT one (same name, so
//    a device that last opened the default lands on the application's); a user's own view still wins (DataTable);
//  * `withAppColumns` — the grid's columns titled and sized as the application says (everything else stays the
//    screen's: rules, lookups, filters, keys);
//  * `appRowCap` — the row cap it asks, sent when the user typed none.
import type { Column } from '../types/connectors'
import type { AppView } from '../types/screens'
import type { SharedGridView } from './gridViews'

/** The application's view as a shared grid view: the columns it shows (its hidden ones and those it does not name
 *  are hidden, still in the column chooser), its sort. */
export function appViewAsShared(view: AppView, name: string): SharedGridView {
  return {
    name,
    default: true,
    columns: view.columns.filter((c) => !c.hidden).map((c) => c.name),
    ...(view.sort ? { sort: [{ id: view.sort.column, desc: view.sort.dir !== 'asc' }] } : {}),
  }
}

/** The screen's shared views, the application's taking the place of the default: under the default's name when the
 *  screen has one (the others stay, none default any more), else under its own name (or *fallbackName*), first. */
export function withAppView(views: SharedGridView[], view: AppView | null | undefined, fallbackName: string): SharedGridView[] {
  if (!view || view.columns.length === 0) return views
  const def = views.find((v) => v.default)
  if (def) return views.map((v) => (v === def ? appViewAsShared(view, def.name) : v))
  const name = view.name || fallbackName
  return [appViewAsShared(view, name), ...views.filter((v) => v.name !== name).map((v) => ({ ...v, default: false }))]
}

/** The grid's columns with the application's titles, widths, wrap and alignment (matched by name, any case). */
export function withAppColumns(columns: Column[], view: AppView | null | undefined): Column[] {
  if (!view || view.columns.length === 0) return columns
  const byName = new Map(view.columns.map((c) => [c.name.toLowerCase(), c] as const))
  return columns.map((c) => {
    const v = byName.get(c.name.toLowerCase())
    if (!v) return c
    return {
      ...c,
      ...(v.label ? { label: v.label } : {}),
      ...(v.width ? { width: v.width } : {}),
      ...(v.wrap ? { wrap: true } : {}),
      ...(v.align ? { align: v.align } : {}),
    }
  })
}

/** The row cap the application's view asks ('' when none): what a run sends when the user typed none. */
export function appRowCap(view: AppView | null | undefined): string {
  return view?.max_rows && view.max_rows > 0 ? String(view.max_rows) : ''
}
