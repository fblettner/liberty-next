// The AI assistant's page context — what the user is looking at right now, published by the
// page (a data screen, the Explorer, a page an application ships) and read by the Chat drawer, which sends its rendering as a
// second, uncached system block with each turn. A plain module store (no React): the page calls
// ``setPageContext`` from an effect, the chat subscribes. ``path`` is the route that published
// it, so the chat shows the chip only while the user is still on that page.

export interface PageContext {
  /** The route that published this context (``location.pathname``). */
  path: string
  app?: string | null
  kind: 'screen' | 'sql' | 'explorer' | 'page'
  /** The page's friendly title (the screen's label / the query's description). */
  title: string
  connector: string
  query: string
  /** The screen id when the page is a designed screen. */
  screen?: string | null
  /** The run params + server filters, as the TableView sends them (``NAME`` → value, ``NAME_op`` → operator). */
  filters?: Record<string, string>
  rowCount?: number
  truncated?: boolean
  columns?: string[]
  /** The columns the installation flags sensitive: left out of the text (their names counted, never
   *  their values) when the assistant must not be given sensitive data. */
  sensitive?: string[]
  /** The row the user last clicked (or opened the row menu on). */
  row?: Record<string, unknown> | null
  /** An Explorer page: the model and the analysis on the canvas (its entity, rows, measures, period). */
  /** A page an application ships: what it says the user is looking at, as `[label, value]` lines
   *  (the object open, the tab, a filter) — see :func:`pageFacts`. */
  facts?: [string, string][]
  explorer?: { app: string; model: string; entity?: string; rows?: string[]; measures?: string[]; period?: string | null; analysis?: string | null }
}

/** The hard cap on the rendered text — the backend caps at the same size (an uncached block is paid on every turn). */
export const CONTEXT_MAX_CHARS = 4000
const MAX_COLUMNS = 80
const MAX_CELL = 120
const MAX_FACTS = 20
const MAX_FACT = 240

let current: PageContext | null = null
const listeners = new Set<(c: PageContext | null) => void>()

export function getPageContext(): PageContext | null {
  return current
}

export function setPageContext(ctx: PageContext | null): void {
  current = ctx
  for (const fn of listeners) fn(ctx)
}

export function subscribePageContext(fn: (c: PageContext | null) => void): () => void {
  listeners.add(fn)
  return () => { listeners.delete(fn) }
}

/** The active filters as ``NAME op value`` strings (the ``_op`` companions folded in). */
export function filterLines(filters: Record<string, string> | undefined): string[] {
  if (!filters) return []
  const out: string[] = []
  for (const [k, v] of Object.entries(filters)) {
    if (k.endsWith('_op')) {
      // "is empty" / "is not empty" come with no value
      const col = k.slice(0, -3)
      if ((v === 'empty' || v === 'notEmpty') && !filters[col]) out.push(`${col} ${v}`)
      continue
    }
    if (v === '') continue
    const op = filters[`${k}_op`]
    out.push(`${k} ${op && op !== 'eq' ? op : '='} ${v}`)
  }
  return out
}

/** What a page says of itself, made safe to send: the facts that have a value, each on one line and
 *  clipped, the first MAX_FACTS of them. A page states what is on screen in a few words — never rows. */
export function pageFacts(facts: Record<string, unknown> | undefined | null): [string, string][] {
  const out: [string, string][] = []
  for (const [label, raw] of Object.entries(facts ?? {})) {
    if (raw == null || raw === '' || raw === false) continue
    const name = label.replace(/\s+/g, ' ').trim().slice(0, 60)
    const text = (typeof raw === 'string' ? raw : typeof raw === 'object' ? JSON.stringify(raw) : String(raw)).replace(/\s+/g, ' ').trim()
    if (!name || !text) continue
    out.push([name, text.length > MAX_FACT ? text.slice(0, MAX_FACT - 1) + '…' : text])
    if (out.length >= MAX_FACTS) break
  }
  return out
}

function clipCell(v: unknown): unknown {
  if (typeof v === 'string' && v.length > MAX_CELL) return v.slice(0, MAX_CELL - 1) + '…'
  return v
}

/** *c* without what its sensitive columns hold: gone from the column list and the clicked row, and a
 *  filter typed on one of them dropped too (its value is data the user gave the screen, not the
 *  assistant). */
export function withoutSensitive(c: PageContext): PageContext {
  const gone = new Set((c.sensitive ?? []).map((n) => n.toLowerCase()))
  if (gone.size === 0) return c
  const of = (k: string) => k.replace(/_(op|from|to)$/, '').toLowerCase()
  return {
    ...c,
    columns: c.columns?.filter((n) => !gone.has(n.toLowerCase())),
    row: c.row ? Object.fromEntries(Object.entries(c.row).filter(([k]) => !gone.has(k.toLowerCase()))) : c.row,
    filters: c.filters ? Object.fromEntries(Object.entries(c.filters).filter(([k]) => !gone.has(of(k)))) : c.filters,
  }
}

/** The text sent to the assistant: one line per fact, capped at CONTEXT_MAX_CHARS. With
 *  *hideSensitive* (the installation's `[ai] hide_sensitive`) the sensitive columns are left out. */
export function renderPageContext(page: PageContext, hideSensitive = false): string {
  const c = hideSensitive ? withoutSensitive(page) : page
  const hiddenCount = hideSensitive ? (page.sensitive ?? []).length : 0
  const lines: string[] = []
  lines.push(`app: ${c.app || c.connector}`)
  if (c.kind === 'explorer' && c.explorer) {
    const x = c.explorer
    lines.push(`page: Data Explorer — model ${x.app}/${x.model} (${c.title}); use explorer_fields / explorer_query on it, explorer_save_analysis to save an analysis the user asks for`)
    if (x.analysis) lines.push(`saved analysis open: ${x.analysis}`)
    if (x.entity) lines.push(`analysis on the canvas: entity ${x.entity}; rows ${x.rows?.length ? x.rows.join(', ') : 'none'}; measures ${x.measures?.length ? x.measures.join(', ') : 'none'}; period ${x.period ?? 'none'}`)
    return lines.join('\n')
  }
  if (c.kind === 'page') {
    lines.push(`page: ${c.title} — a page of the application (${c.query}), not a screen: it has no query to read; use the application's own tools for its subject`)
    for (const [label, value] of c.facts ?? []) lines.push(`${label}: ${value}`)
    const said = lines.join('\n')
    return said.length <= CONTEXT_MAX_CHARS ? said : said.slice(0, CONTEXT_MAX_CHARS - 1) + '…'
  }
  if (c.screen) lines.push(`screen: ${c.screen} — ${c.title} (connector ${c.connector}, read query ${c.query})`)
  else lines.push(`query: ${c.connector}.${c.query} — ${c.title}`)
  const f = filterLines(c.filters)
  lines.push(f.length ? `filters: ${f.join('; ')}` : 'filters: none')
  if (c.rowCount != null) lines.push(`rows loaded: ${c.rowCount}${c.truncated ? ' (cut by the row cap — more exist)' : ''}`)
  if (c.columns && c.columns.length) {
    lines.push(`columns: ${c.columns.slice(0, MAX_COLUMNS).join(', ')}${c.columns.length > MAX_COLUMNS ? `, … (${c.columns.length} in all)` : ''}`)
  }
  if (hiddenCount) lines.push(`hidden: ${hiddenCount} column(s) this installation marks as sensitive — their values are not given to you`)
  if (c.row) {
    const clipped: Record<string, unknown> = {}
    for (const [k, v] of Object.entries(c.row)) clipped[k] = clipCell(v)
    lines.push(`current row (the one the user clicked): ${JSON.stringify(clipped)}`)
  }
  const text = lines.join('\n')
  return text.length <= CONTEXT_MAX_CHARS ? text : text.slice(0, CONTEXT_MAX_CHARS - 1) + '…'
}

/** What the chip shows: the page's short name, how many filters, whether a row is in. */
export function summarizePageContext(c: PageContext): { name: string; filters: number; hasRow: boolean } {
  return { name: c.screen ?? c.query, filters: filterLines(c.filters).length, hasRow: !!c.row }
}
