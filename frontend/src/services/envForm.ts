// An environment's part as its form shows it — a database: its kind, host, port, database (Oracle: its service), its
// account; a server: its address and its account — read from the pool's URL and put back into one. The URL helpers
// are the Pools editor's (services/poolUrl). No React here: tested in envForm.test.ts.
import { DIALECTS, composeUrl, kindOf, optionOf, urlParts, withOption } from './poolUrl'

export interface PartFields {
  /** a database: postgresql / oracle / mssql / db2…; a server: http */
  kind: string
  host: string
  port: string
  /** a database: its name — Oracle: its service name; a server: the address after the host (jderest/v2…) */
  target: string
  /** a server: https or http */
  secure: boolean
  user: string
}

/** The fields of a part from its pool's URL ('' = a new one, of the part's first kind). */
export function fieldsOf(url: string, partKind: 'database' | 'server', dialects: string[]): PartFields {
  const fallback = partKind === 'server' ? 'http' : dialects[0] || 'postgresql'
  const p = url ? urlParts(url.replace(':***@', '@')) : null
  if (!p) return { kind: fallback, host: '', port: fallback === 'http' ? '' : DIALECTS[fallback]?.port ?? '', target: '', secure: true, user: '' }
  const kind = kindOf(p.scheme)
  const target = kind === 'oracle' ? optionOf(p.options, 'service_name') || p.database || '' : p.database ?? ''
  return { kind, host: p.host, port: p.port, target, secure: p.scheme.toLowerCase() !== 'http', user: decodeURIComponent(p.user) }
}

/** The pool's URL of a part's fields (no password in it: the pool's own field holds it). */
export function urlOf(f: PartFields): string {
  const user = encodeURIComponent(f.user.trim()).replace(/%40/g, '@')
  if (f.kind === 'http') {
    return composeUrl({ scheme: f.secure ? 'https' : 'http', user, password: null, host: f.host.trim(), port: f.port.trim(),
      database: f.target.trim() ? f.target.trim().replace(/^\/+/, '') : null, options: null })
  }
  const d = DIALECTS[f.kind] ?? DIALECTS.postgresql
  if (f.kind === 'oracle') {
    return composeUrl({ scheme: d.scheme, user, password: null, host: f.host.trim(), port: f.port.trim(), database: '',
      options: withOption(null, 'service_name', f.target.trim()) })
  }
  return composeUrl({ scheme: d.scheme, user, password: null, host: f.host.trim(), port: f.port.trim(), database: f.target.trim(), options: null })
}

/** What is missing for a part to be saved (field keys). */
export function missingOf(f: PartFields): string[] {
  return [...(f.host.trim() ? [] : ['host']), ...(f.kind !== 'http' && !f.target.trim() ? ['target'] : [])]
}
