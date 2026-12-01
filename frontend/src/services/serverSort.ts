/** The grid's sort as what a run sends: `_sort` = the first sorted column, `_dir` = asc / desc. A source whose
 *  server sorts (an API endpoint's `sort_param`) applies it on everything it holds; any other ignores it. */
export function sortBinds(sorting: { id: string; desc: boolean }[] | null | undefined): Record<string, string> {
  const first = (sorting ?? []).find((s) => s.id)
  return first ? { _sort: first.id, _dir: first.desc ? 'desc' : 'asc' } : {}
}

/** True when the source said how many rows it holds and that is more than those in hand. */
export function heldMore(result: { rows: unknown[]; available?: number | null }): boolean {
  return typeof result.available === 'number' && result.available > result.rows.length
}

/** The parameter the server fills with the reader's language (liberty/connectors/api_rows.py `LANG_PARAM`). */
export const LANG_PARAM = 'LIBERTY_LANG'
/** The bind of an SQL query the server sets to the environment (pool) picked (liberty/connectors/sql.py `POOL_BIND`). */
export const POOL_PARAM = 'LIBERTY_POOL'

/** The parameters of an endpoint a screen shows as inputs: all but those it fills by itself — the row limit
 *  (`limit_param`, the grid's "Max rows"), the sort (`sort_param`, `sort_dir_param`), the page (`page_param`) and each filter's operator
 *  (a parameter named `<another parameter><filter_op_suffix>`), and the reader's language (`LIBERTY_LANG`, given by the server). */
export function screenInputs<P extends { name: string }>(e: {
  params: P[]; limit_param?: string | null; sort_param?: string | null; sort_dir_param?: string | null; page_param?: string | null; filter_op_suffix?: string | null
}): P[] {
  const own = new Set([e.limit_param, e.sort_param, e.sort_dir_param, e.page_param, LANG_PARAM].filter((n): n is string => !!n).map((n) => n.toLowerCase()))
  const names = new Set(e.params.map((p) => p.name.toLowerCase()))
  const suffix = (e.filter_op_suffix ?? '').toLowerCase()
  return e.params.filter((p) => {
    const low = p.name.toLowerCase()
    if (own.has(low)) return false
    return !(suffix && low.endsWith(suffix) && names.has(low.slice(0, -suffix.length)))
  })
}

/** An SQL query as a screen offers its inputs: without the binds the server fills by itself — the environment picked
 *  (`LIBERTY_POOL`) and the reader's language (`LIBERTY_LANG`) — neither among its parameters nor its binds. */
export function sqlInputs<Q extends { params: { name: string }[]; bind_params: string[] }>(q: Q): Q {
  const own = new Set([POOL_PARAM, LANG_PARAM].map((n) => n.toLowerCase()))
  return { ...q, params: q.params.filter((p) => !own.has(p.name.toLowerCase())), bind_params: q.bind_params.filter((n) => !own.has(n.toLowerCase())) }
}

/** True when the rows in hand are ONE PAGE of what a paging server holds: the grid's pager then asks for the others. */
export function pagedBy(result: { server_pages?: boolean; available?: number | null; page_size?: number } | null | undefined): boolean {
  return !!result?.server_pages && typeof result.available === 'number' && !!result.page_size && result.available > result.page_size
}
