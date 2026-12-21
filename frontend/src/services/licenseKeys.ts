// The installation's licence keys as Settings → App edits them: ``[license] key`` and ``[license] keys`` read as ONE
// list (liberty/config.py LicenseSettings.all_keys — one key per application sold apart), and what each key says
// (GET /api/license ``keys``, liberty/licensing verify_licenses). No React here.
import type { LicenseInfo } from '../types/license'

export interface LicenseFields {
  key: string
  keys?: string[]
  usage_url: string
  usage_verify_tls: boolean
}

/** The keys as one list, ``key`` first; an empty list when there is none. */
export function keysOf(section: LicenseFields): string[] {
  return [section.key, ...(section.keys ?? [])].filter((k, i) => i === 0 ? k !== '' : true)
}

/** The list written back: the first as ``key``, the others as ``keys`` (blank rows dropped). */
export function withKeys(section: LicenseFields, list: string[]): LicenseFields {
  const kept = list.map((k) => k.trim()).filter(Boolean)
  return { ...section, key: kept[0] ?? '', keys: kept.slice(1) }
}

/** Each row's state, when the server's list matches the rows (a ``${VAR}`` key resolved to nothing would shift
 *  them: then nothing is said rather than the wrong key's state). */
export function statesFor(rows: string[], info: LicenseInfo | null): (LicenseInfo | null)[] {
  const saved = rows.filter((k) => k.trim())
  const keys = info?.keys ?? []
  if (!info || keys.length !== saved.length) return rows.map(() => null)
  let n = 0
  return rows.map((k) => (k.trim() ? keys[n++] ?? null : null))
}

export type KeyState = 'valid' | 'expired' | 'invalid'

/** What a row's tag says: valid, expired (signed by the vendor, past its date) or not valid. */
export function keyState(info: LicenseInfo): KeyState {
  if (info.valid) return 'valid'
  return /expired/i.test(info.error ?? '') ? 'expired' : 'invalid'
}

/** ``2027-03-01`` for an end date in epoch seconds; '' for none. */
export function endDate(epoch?: number): string {
  return epoch ? new Date(epoch * 1000).toISOString().slice(0, 10) : ''
}

/** The key that covers *app* (the one that ends last among those that name it, or name none); null when none. */
export function keyCovering(info: LicenseInfo | null, app: string): LicenseInfo | null {
  const keys = (info?.keys?.length ? info.keys : info ? [info] : []).filter((k) => k.valid && (!k.apps || k.apps.includes(app)))
  if (!keys.length) return null
  return keys.reduce((a, b) => ((b.expires_at ?? Infinity) > (a.expires_at ?? Infinity) ? b : a))
}
