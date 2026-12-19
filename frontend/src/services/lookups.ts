// Lookup caches for the dictionary's LOOKUP display rule (the v2 form of v1's
// `dd_rules = "LOOKUP"`). A LOOKUP rule on a column says "resolve this cell's
// value by running query X on connector Y and treating its result as a
// {<value-column>: <label-column>} map" — we fetch each (connector, query)
// once per session and memoize the result.
//
// `useLookupBatch` gives the value→label map (used by the grid to render LOOKUP
// cells). `useLookupTables` gives the richer `LookupData` (the raw rows too) —
// needed for the TableView filter panel's *cascading* dropdowns, which narrow a
// lookup's options to the rows whose `<flt_target>` column matches another
// filter's value (v1's ly_tbl_filters). Both share one network round-trip per
// (connector, query) via the module-level promise cache.
import { useEffect, useState } from 'react'
import i18n from 'i18next'
import { api, environmentOf, getCurrentPool, onSqlWrite } from '../api/client'
import type { QueryResult } from '../types/connectors'

export interface LookupSpec {
  connector: string
  query: string
  /** result column whose values match the cell value (the LOOKUP rule's `value`). */
  value: string
  /** result column whose values we display instead (the LOOKUP rule's `label`). */
  label: string
  /** Static parameter bindings for the lookup query — `:name` placeholders bound to literals.
   *  v1's ly_dictionary_filters (flt_type='VALUE'). Without these, queries that need params to
   *  even run (e.g. UDC's :SY/:RT) return nothing or the wrong rows — every entry that points
   *  at the same lookup with different SY/RT pairs (LMSG, LNGP, AT1, …) was sharing the same
   *  result page before. Different param sets are cached separately. */
  params?: Record<string, string>
  /** Multi-source union: when present (and >1), each source `{connector, query}` is fetched on its
   *  own connector with this spec's `value`/`label`/`params`, and the rows are concatenated
   *  (UNION ALL, sorted by value). Lets a lookup combine rows across databases — impossible in SQL.
   *  Absent / single → the plain single-query path. */
  sources?: { connector: string; query: string }[]
}

export interface LookupData {
  /** value → label (the raw value cast to string; falls back to the value when no label). */
  map: Map<string, string>
  /** the lookup query's rows, untouched — for cascading-filter narrowing. */
  rows: Record<string, unknown>[]
  /** the resolved (actual-case) names of the `value` / `label` columns in `rows`. */
  vKey: string
  lKey: string
  /** lowercased column name → its actual-case name in `rows` (DB folds identifiers). */
  byColLower: Map<string, string>
}

/** A lookup's options as `{value, label}` — optionally narrowed to rows whose `filter.column`
 *  equals `filter.value` (the cascading-filter case); duplicates by value are dropped, order
 *  follows the query. */
export function lookupOptions(
  data: LookupData,
  filter?: { column: string; value: string },
  displayFields?: string[],
  hideValue?: boolean,
): { value: string; label: string; mono: string; cells?: string[] }[] {
  const colKey = filter ? (data.byColLower.get(filter.column.toLowerCase()) ?? filter.column) : undefined
  // Trim-tolerant cascade match: JDE pads / right-justifies UDC codes, so the dependent column
  // reads back e.g. "98  " / "      98" while the parent's selected value is "98". Compare both
  // sides trimmed — else selecting a parent narrows the child to zero rows. Display-only (the
  // option values below stay as-is; this only decides which rows show).
  const want = filter ? String(filter.value ?? '').trim() : undefined
  // The lookup's ``display_fields`` → one extra table column per field (consistent length so the
  // dropdown's columns line up). Resolve each to its actual-case row key once.
  const extraKeys = (displayFields ?? []).map((f) => data.byColLower.get(f.toLowerCase()) ?? f)
  const out: { value: string; label: string; mono: string; cells?: string[] }[] = []
  const seen = new Set<string>()
  for (const row of data.rows) {
    const v = row[data.vKey]
    if (v === null || v === undefined) continue
    if (filter && String(row[colKey as string] ?? '').trim() !== want) continue
    const sv = String(v)
    if (seen.has(sv)) continue
    seen.add(sv)
    const l = row[data.lKey]
    const base = l === null || l === undefined ? sv : String(l)
    const cells = extraKeys.length
      ? extraKeys.map((k) => { const x = row[k]; return x === null || x === undefined ? '' : String(x).trim() })
      : undefined
    // ``mono`` = the code column, ``label`` = the description, ``cells`` = display_fields. This is
    // the ONE option shape every picker (dialog / grid / column-filter / advanced-filter) renders.
    // ``hideValue`` (the lookup's ``hide_value``): the code is an identifier nobody reads — no code
    // column, so the line starts with its label and the list is ordered on it.
    out.push({ value: sv, label: base, mono: hideValue ? '' : sv, cells })
  }
  return out
}

/** Metadata for the extra dropdown columns (a lookup's display_fields), parallel by index to each
 *  option's `cells`: the column label + whether it gets an in-dropdown facet-chip filter. Returns
 *  undefined when the lookup declares no display_fields. */
export function lookupCellColumns(
  rule: { display_fields?: string[]; filter_fields?: string[] } | null | undefined,
): { label: string; filterable: boolean }[] | undefined {
  if (!rule?.display_fields?.length) return undefined
  const filt = new Set(rule.filter_fields ?? [])
  return rule.display_fields.map((f) => ({ label: f, filterable: filt.has(f) }))
}

function specKey(s: LookupSpec): string {
  // Include the static params in the key so two entries that bind the SAME lookup query with
  // different SY/RT cache separately (otherwise one would clobber the other's rows).
  const p = s.params
    ? Object.keys(s.params).sort().map((k) => `${k}=${s.params![k]}`).join('&')
    : ''
  // A multi-source union caches under its own key (distinct from any single source) so the combined
  // result isn't confused with one part.
  const u = s.sources && s.sources.length > 1
    ? `|U:${s.sources.map((x) => `${x.connector}/${x.query}`).join(',')}`
    : ''
  return `${s.connector}/${s.query}/${s.value}/${s.label}?${p}${u}`
}

/** Where a list is kept in the session: per language (the server says a list's labels in the reader's language) and
 *  per environment (the same query read on another database or instance answers other rows — NomaUBL's statuses of
 *  one environment are not those of another), then per spec. *environment*: the pool the request goes to, '' none. */
export function cacheKeyOf(spec: LookupSpec, language: string, environment: string | null | undefined): string {
  return `${language}|${environment ?? ''}|${specKey(spec)}`
}

// Shared promise cache — survives unmounts, lasts the session. A failed fetch
// drops the entry so a re-render gets another shot.
const cache = new Map<string, Promise<LookupData>>()
// the connectors each kept list was read from (a union: each of its parts')
const readFrom = new Map<string, string[]>()

/** A write through *connector* (a record added on one screen): its lists are read again when next asked — a code just
 *  added is then known to an import's check or another form's pick, in the same session. */
export function forgetListsOf(connector: string): void {
  for (const [key, connectors] of readFrom) {
    if (connectors.includes(connector)) { cache.delete(key); readFrom.delete(key) }
  }
}
onSqlWrite(forgetListsOf)

// Multi-source UNION ALL (app-level): fetch each source on ITS OWN connector (reusing the
// single-source cache + param filtering), then concatenate. Keys are normalised to lowercase so
// rows from an Oracle source (UPPER columns) and a Postgres source (lower) share one casing — the
// whole reason this can't be a SQL UNION. Sorted by value (the operator's "order by value").
async function fetchUnion(spec: LookupSpec): Promise<LookupData> {
  const parts = await Promise.all(
    spec.sources!.map((s) =>
      fetchLookup({ connector: s.connector, query: s.query, value: spec.value, label: spec.label, params: spec.params }),
    ),
  )
  const rows: Record<string, unknown>[] = []
  const byColLower = new Map<string, string>()
  for (const part of parts) {
    for (const lc of part.byColLower.keys()) byColLower.set(lc, lc)
    for (const row of part.rows) {
      const norm: Record<string, unknown> = {}
      for (const [k, v] of Object.entries(row)) norm[k.toLowerCase()] = v
      rows.push(norm)
    }
  }
  const vKey = spec.value.toLowerCase()
  const lKey = spec.label.toLowerCase()
  rows.sort((a, b) => String(a[vKey] ?? '').localeCompare(String(b[vKey] ?? '')))
  const map = new Map<string, string>()
  for (const row of rows) {
    const v = row[vKey]
    if (v === null || v === undefined) continue
    const l = row[lKey]
    map.set(String(v), l === null || l === undefined ? String(v) : String(l))
  }
  return { map, rows, vKey, lKey, byColLower }
}

function fetchLookup(spec: LookupSpec): Promise<LookupData> {
  // per language and per environment (cacheKeyOf): a list read in English, or on another environment, must not serve
  // a reader who switched; a union's parts go to their own connectors, so its key follows the environment picked
  const multi = !!spec.sources && spec.sources.length > 1
  const key = cacheKeyOf(spec, i18n.language ?? '', multi ? getCurrentPool() : environmentOf(spec.connector))
  let p = cache.get(key)
  if (!p) {
    // Multi-source lookups union their parts (each on its own connector) — see fetchUnion.
    if (spec.sources && spec.sources.length > 1) {
      p = fetchUnion(spec).catch((e) => { cache.delete(key); throw e })
      cache.set(key, p)
      readFrom.set(key, spec.sources.map((x) => x.connector))
      return p
    }
    // Bind the lookup's static params as :placeholders on the URL (the SQL connector reads
    // them off the query string — same path the TableView's Run uses). Skip empty params so
    // they bind to NULL rather than `""` (asyncpg sometimes can't infer the type for an empty
    // string and ends up filtering nothing).
    const url = `/api/sql/${encodeURIComponent(spec.connector)}/${encodeURIComponent(spec.query)}`
    const qs = spec.params
      ? new URLSearchParams(Object.entries(spec.params).filter(([, v]) => v !== '' && v != null)).toString()
      : ''
    p = api
      .get<QueryResult>(qs ? `${url}?${qs}` : url)
      .then((r) => {
        // v1's lkp_dd_id / lkp_dd_label are uppercase, but the DB may report the lookup query's
        // columns in another case (Postgres → lowercase) — resolve them against the result's columns.
        const byColLower = new Map(r.columns.map((c) => [c.name.toLowerCase(), c.name]))
        const vKey = byColLower.get(spec.value.toLowerCase()) ?? spec.value
        const lKey = byColLower.get(spec.label.toLowerCase()) ?? spec.label
        // Params double as a *client-side* row filter: v1 (and migrated v2) UDC SQLs don't carry a
        // WHERE on :SY/:RT, they just return every UDC row and v1's runtime narrowed them. Match
        // each non-empty param against the same-named result column (case-insensitive, trimmed) —
        // this is what makes the Language column show "Français" instead of "Fahrenheit" for "F".
        // If the SQL *does* have a WHERE on the param (some future query), the URL bind already
        // narrowed server-side and the filter here is a no-op.
        // A parameter that is NOT a column of the result cannot narrow its rows: the query (or the endpoint) took
        // it — the name of a value list, say — and answered only what it asked for. Filtering on it dropped every row.
        const paramFilters = paramRowFilters(spec.params, byColLower)
        const rows: Record<string, unknown>[] = []
        for (const row of r.rows) {
          let keep = true
          for (const [col, want] of paramFilters) {
            const got = row[col]
            if (got === null || got === undefined || String(got).trim() !== want) { keep = false; break }
          }
          if (keep) rows.push(row)
        }
        const map = new Map<string, string>()
        for (const row of rows) {
          const v = row[vKey]
          if (v === null || v === undefined) continue
          const l = row[lKey]
          map.set(String(v), l === null || l === undefined ? String(v) : String(l))
        }
        return { map, rows, vKey, lKey, byColLower }
      })
      .catch((e) => {
        cache.delete(key)
        throw e
      })
    cache.set(key, p)
    readFrom.set(key, [spec.connector])
  }
  return p
}

// Subscribe to a set of lookup fetches; `select` projects each resolved `LookupData` to whatever
// the caller wants (the value→label map, or the whole thing). Re-runs when the spec list changes.
function useLookupSelector<T>(specs: LookupSpec[], select: (d: LookupData) => T): Map<string, T> {
  const [out, setOut] = useState<Map<string, T>>(() => new Map())
  const depKey = specs.map(specKey).sort().join('|')
  // the lists are read again when the reader changes language
  const [language, setLanguage] = useState(() => i18n.language)
  useEffect(() => {
    const follow = (l: string) => setLanguage(l)
    i18n.on('languageChanged', follow)
    return () => { i18n.off('languageChanged', follow) }
  }, [])

  useEffect(() => {
    if (specs.length === 0) return
    let cancelled = false
    Promise.all(specs.map(async (s) => [specKey(s), select(await fetchLookup(s))] as const))
      .then((pairs) => {
        if (cancelled) return
        setOut((prev) => {
          const next = new Map(prev)
          for (const [k, v] of pairs) next.set(k, v)
          return next
        })
      })
      .catch(() => {
        /* leave the failed spec out — the cell falls back to the raw value / the dropdown stays empty */
      })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- depKey covers specs; select is a stable module fn
  }, [depKey, language])

  return out
}

/** Fetch every LOOKUP referenced by *specs* (dedup'd via the shared cache). Returns
 *  `key → Map<value, label>`, updating as each fetch resolves. Key cells/options with :func:`lookupKey`. */
export function useLookupBatch(specs: LookupSpec[]): Map<string, Map<string, string>> {
  return useLookupSelector(specs, (d) => d.map)
}

/** Like :func:`useLookupBatch` but returns the full :type:`LookupData` (raw rows included) — for
 *  cascading-filter dropdowns. Use :func:`lookupOptions` to turn an entry into `{value,label}[]`. */
export function useLookupTables(specs: LookupSpec[]): Map<string, LookupData> {
  return useLookupSelector(specs, (d) => d)
}

export { specKey as lookupKey }

/** One lookup's rows, fetched on demand (the same session cache the hooks use) — for code outside
 *  React that needs a list the grid has not loaded (the Import check). */
export const loadLookup = fetchLookup


/** The static parameters of a lookup that also narrow its rows in the browser: those named like a column of the
 *  result (`[actual column, wanted value]`). A parameter the result has no column for was the query's (or the
 *  endpoint's) own to apply. */
export function paramRowFilters(params: Record<string, string> | undefined, byColLower: Map<string, string>): Array<[string, string]> {
  const out: Array<[string, string]> = []
  for (const [k, v] of Object.entries(params ?? {})) {
    if (v === '' || v == null) continue
    const col = byColLower.get(k.toLowerCase())
    if (col) out.push([col, String(v).trim()])
  }
  return out
}
