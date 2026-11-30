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
