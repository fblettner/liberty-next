// Links that open a framework page ON something — from a page an application ships, a notification, a
// document: the address says what, the page reads it once. No React.
//
//   /job/<id>?<parameter>=<value>&…                       the job's page with those values filled in
//   /liberty/connectors?connector=<name>                    the Connectors page on that connector
//   /liberty/connectors?connector=<name>&endpoint=<endpoint>  … an API connector's endpoint open in its editor
//   /liberty/connectors?connector=<name>&create=<generator>&q=<text>
//                                                           … its "Create from…" open on that generator, the text searched
//   any route a dashboard's links card names (`route`)     checked by insideRoute before it is opened

/** The values a link to a job's page carries: `?name=value` pairs, when *pathname* is that job's page. */
export function jobValues(pathname: string, search: string, target: string): Record<string, string> {
  if (decodeURIComponent(pathname) !== `/job/${target}`) return {}
  return Object.fromEntries(new URLSearchParams(search))
}

export interface ConnectorLink { connector: string; create?: string; q?: string; endpoint?: string }
/** What a link to the Connectors page asks to open, or null (another page, or no connector named). */
export function connectorLink(pathname: string, search: string): ConnectorLink | null {
  if (pathname !== '/liberty/connectors') return null
  const p = new URLSearchParams(search)
  const connector = (p.get('connector') ?? '').trim()
  if (!connector) return null
  const create = (p.get('create') ?? '').trim(), q = (p.get('q') ?? '').trim(), endpoint = (p.get('endpoint') ?? '').trim()
  return { connector, ...(create ? { create } : {}), ...(create && q ? { q } : {}), ...(endpoint && !create ? { endpoint } : {}) }
}

/** The link that opens the Connectors page on an API connector's endpoint. */
export function endpointLink(connector: string, endpoint: string): string {
  return `/liberty/connectors?${new URLSearchParams({ connector, endpoint }).toString()}`
}

/** A lookup's (or a sequence's) choices of where its rows come from, on an API connector: its endpoints that
 *  answer rows — a screen, a lookup and a job read those as they read a query. */
export function rowEndpoints(endpoints: unknown): { value: string; label: string; mono: string }[] {
  if (!Array.isArray(endpoints)) return []
  return (endpoints as Record<string, unknown>[])
    .filter((e) => e && typeof e.name === 'string' && e.name && typeof e.rows_field === 'string' && e.rows_field && !e.writable)
    .map((e) => ({ value: String(e.name), label: typeof e.label === 'string' && e.label ? e.label : String(e.name), mono: String(e.name) }))
    .sort((a, b) => a.label.localeCompare(b.label) || a.value.localeCompare(b.value))
}

/** *route* when it is a path inside Liberty that a link may open in a tab (`/app/nomafile/files?space=3`), else null:
 *  it starts with `/`, not `//`; no scheme, no backslash, no control character — the server's rule
 *  (liberty/dashboards/config.py `route_problem`), asked again before a click navigates. */
export function insideRoute(route: string | null | undefined): string | null {
  const r = String(route ?? '').trim()
  if (!r.startsWith('/') || r.startsWith('//') || r.includes('\\')) return null
  if (/^[A-Za-z][A-Za-z0-9+.-]*:/.test(r.replace(/^\/+/, ''))) return null
  // eslint-disable-next-line no-control-regex -- refusing control characters is the point
  if (/[\u0000-\u001f]/.test(r)) return null
  return r
}
