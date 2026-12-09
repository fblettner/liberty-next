// A "pairs" value: `name = value`, one per line — the text a column of format `pairs` holds (the parameters of a
// call, values to check…). The first `=` separates, so a value may hold some. No React here.

export interface Pair { name: string; value: string }

/** The pairs of *text* — or null when a line is not `name = value` (the text is then edited as it is). */
export function parsePairs(text: string | null | undefined): Pair[] | null {
  const out: Pair[] = []
  for (const raw of String(text ?? '').split(/\r?\n/)) {
    const line = raw.trim()
    if (!line) continue
    const at = line.indexOf('=')
    if (at <= 0) return null
    out.push({ name: line.slice(0, at).trim(), value: line.slice(at + 1).trim() })
  }
  return out
}

/** The text of *pairs*: one line each, a pair without a name left out. */
export function formatPairs(pairs: Pair[]): string {
  return pairs.filter((p) => p.name.trim()).map((p) => `${p.name.trim()} = ${p.value.trim()}`).join('\n')
}

/** *pairs* with *name* set to *value* — removed when the value is blank, added last when new. Names match
 *  without regard to case (a parameter typed `an8` fills `AN8`). */
export function setPair(pairs: Pair[], name: string, value: string): Pair[] {
  const low = name.toLowerCase()
  const at = pairs.findIndex((p) => p.name.toLowerCase() === low)
  if (value.trim() === '') return pairs.filter((_p, i) => i !== at)
  if (at < 0) return [...pairs, { name, value }]
  return pairs.map((p, i) => (i === at ? { name: p.name, value } : p))
}

/** The value of *name* in *pairs* ('' when absent), without regard to case. */
export function pairValue(pairs: Pair[], name: string): string {
  const low = name.toLowerCase()
  return pairs.find((p) => p.name.toLowerCase() === low)?.value ?? ''
}

/** The parameters a `pairs` column holds (`params_of`): those of the endpoint the other field names — an endpoint of the
 *  screen's connector (``jde_invoice_entry``), or of another API connector written ``connector.endpoint``
 *  (``ais_connection.jde_invoice_entry``: an application's record naming the call another connector makes). Null when
 *  the endpoint is not known (the field then shows free name / value rows). */
export function endpointParams<P>(
  connectors: { name: string; endpoints?: { name: string; params?: P[] }[] }[] | null | undefined,
  screenConnector: string | undefined, named: string,
): P[] | null {
  if (!named) return null
  const find = (conn: string | undefined, endpoint: string) => {
    const c = (connectors ?? []).find((x) => x.name === conn)
    return c?.endpoints?.find((e) => e.name === endpoint)?.params ?? null
  }
  const dot = named.indexOf('.')
  if (dot > 0) {
    const other = find(named.slice(0, dot), named.slice(dot + 1))
    if (other) return other
  }
  return find(screenConnector, named)
}

/** The inputs of the Service *named* (a shared action, its id), as the parameters a `pairs` column holds: what a
 *  record naming the Service it runs (nomaubl's ERP integrations) fills — each input's label, purpose, default and
 *  whether it is required. Null when no Service has that id. */
export function serviceParams(
  services: Record<string, { params?: { name: string; label?: string | null; description?: string | null; default?: string | null; required?: boolean; fields?: string[] | null }[] | null }> | null | undefined,
  named: string,
): { name: string; label: string | null; default: string | null; help: string | null; required: boolean }[] | null {
  const s = named ? services?.[named] : undefined
  if (!s) return null
  return (s.params ?? []).filter((p) => p.name).flatMap((p) => [
    { name: p.name, label: p.label || null, default: p.default ?? null, help: p.description || null, required: p.required === true },
    // a list input: what it runs over (above), then each field of its rows, filled per row (`NAME.FIELD`, `{row.…}`)
    ...(p.fields ?? []).filter(Boolean).map((f) => ({ name: `${p.name}.${f}`, label: `${p.label || p.name} · ${f}`, default: null, help: null, required: false })),
  ])
}
