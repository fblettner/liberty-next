// Plain-TS helpers for rendering query-result cells (no React here).

import type { Column, DisplayRule } from '../types/connectors'

/** Format an arbitrary SQL value for a table cell — `null`/`undefined` → "" (blank,
 *  with `isNull: true` so the caller can still style the cell distinctly if it
 *  wants), objects → JSON, else String. The blank-instead-of-"null" choice matches
 *  operator expectations: a missing value reads as absence, not as the literal
 *  four-letter SQL keyword (which dominated mostly-empty columns visually). */
export function cellText(v: unknown): { text: string; isNull: boolean } {
  if (v === null || v === undefined) return { text: '', isNull: true }
  if (typeof v === 'object') return { text: JSON.stringify(v), isNull: false }
  return { text: String(v), isNull: false }
}

// A date-time that carries its zone (``2026-10-28 23:54:08.859444+00:00``, ``…Z``, ``…+02``) — what
// a PostgreSQL ``timestamptz`` comes back as. Shown in the browser's local time, like the period
// filter's days: the raw UTC value read as the previous day near midnight.
const ZONED_DATETIME = /^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}(?::\d{2})?)(\.\d+)?(Z|[+-]\d{2}(?::?\d{2})?)$/
const pad = (n: number) => String(n).padStart(2, '0')

/** A zoned date-time as local ``yyyy-mm-dd hh:mm:ss`` (no fraction); null when *raw* carries no
 *  zone (a plain date, an Oracle DATE, a JDE date — shown as they are). */
export function localDateTime(raw: string): string | null {
  const m = ZONED_DATETIME.exec(raw.trim())
  if (!m) return null
  const zone = m[4] === 'Z' ? 'Z' : m[4].length === 3 ? `${m[4]}:00` : m[4].includes(':') ? m[4] : `${m[4].slice(0, 3)}:${m[4].slice(3)}`
  const time = m[2].length === 5 ? `${m[2]}:00` : m[2]
  const d = new Date(`${m[1]}T${time}${(m[3] ?? '').slice(0, 4)}${zone}`)
  if (Number.isNaN(d.getTime())) return null
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

/** A date-time column — by its format, else its database type. */
export function isDateTimeColumn(c: Pick<Column, 'format' | 'type'>): boolean {
  const f = (c.format ?? '').toLowerCase()
  return f === 'datetime' || f === 'timestamp' || /timestamp|datetime/.test((c.type ?? '').toLowerCase())
}

/** A ``date`` column (a day without a time). */
export function isDateColumn(c: Pick<Column, 'format' | 'type'>): boolean {
  return (c.format ?? '').toLowerCase() === 'date' || (c.type ?? '').toLowerCase() === 'date'
}

const PLAIN_DAY = /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?/

/** A date, or a date and time, as a reader reads it in *lang* (the reading views — reader, rows — not the grid, which
 *  keeps the sortable form): today / yesterday by their word, else the day as the language writes it, then the time
 *  (hours and minutes) when *withTime*. A zoned value is in the browser's time zone. Null when *raw* is not a date. */
export function readableDate(raw: string, lang: string, withTime: boolean, now: Date = new Date()): string | null {
  const s = (localDateTime(raw) ?? raw).trim()
  const m = PLAIN_DAY.exec(s)
  if (!m) return null
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]), Number(m[4] ?? 0), Number(m[5] ?? 0))
  if (Number.isNaN(d.getTime())) return null
  const days = Math.round((new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
    - new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()) / 86_400_000)
  let day: string
  try {
    if (days === 0 || days === 1) {
      const w = new Intl.RelativeTimeFormat(lang, { numeric: 'auto' }).format(-days, 'day')
      day = w.charAt(0).toUpperCase() + w.slice(1)
    } else {
      day = new Intl.DateTimeFormat(lang, { day: 'numeric', month: 'short', year: 'numeric' }).format(d)
    }
  } catch { day = `${m[1]}-${m[2]}-${m[3]}` }
  if (!withTime || m[4] === undefined) return day
  return `${day}, ${m[4]}:${m[5]}`
}

// ``url`` / ``email`` / ``color`` columns: the cell shows a link, a ``mailto:`` or a swatch — only for
// a value that is one (a link is ``http(s)`` only, never ``javascript:``); anything else stays text.
// The raw value is what the grid sorts, filters and exports.

/** The address a ``url`` value opens (``www.x.fr`` → ``https://www.x.fr``); null when it is no
 *  http(s) address. */
export function safeUrl(raw: string): string | null {
  const v = raw.trim()
  if (!v || /\s/.test(v)) return null
  const withScheme = /^https?:\/\//i.test(v) ? v : /^www\./i.test(v) ? `https://${v}` : null
  if (!withScheme) return null
  try {
    const u = new URL(withScheme)
    return u.protocol === 'http:' || u.protocol === 'https:' ? u.href : null
  } catch {
    return null
  }
}

/** The ``mailto:`` an ``email`` value opens; null when it does not look like an address. */
export function mailtoOf(raw: string): string | null {
  const v = raw.trim()
  return /^[^\s@<>()"',;:]+@[^\s@<>()"',;:]+\.[^\s@<>()"',;:]+$/.test(v) ? `mailto:${v}` : null
}

/** The CSS colour a ``color`` value paints (``#1a2b3c``, ``1a2b3c``, ``#abc``, ``rgb(…)``); null
 *  otherwise — no free CSS reaches a style. */
export function cssColor(raw: string): string | null {
  const v = raw.trim()
  if (/^#?([0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})$/i.test(v)) return v.startsWith('#') ? v : `#${v}`
  if (/^rgba?\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*(,\s*(0|1|0?\.\d+)\s*)?\)$/i.test(v)) return v
  return null
}

/** The display a column's format gives a value: a link / mailto / swatch, or null (plain text). */
export function formatLink(c: Pick<Column, 'format'>, raw: string): { kind: 'url' | 'email' | 'color'; href: string } | null {
  const f = (c.format ?? '').toLowerCase()
  const href = f === 'url' ? safeUrl(raw) : f === 'email' ? mailtoOf(raw) : f === 'color' ? cssColor(raw) : null
  return href ? { kind: f as 'url' | 'email' | 'color', href } : null
}

/** Build a `{value: label}` lookup from an ENUM rule. Memoize the result per column. */
export function enumMap(rule: Extract<DisplayRule, { kind: 'enum' }>): Map<string, string> {
  return new Map(rule.values.map((v) => [v.value, v.label]))
}

/** A rendered cell value, with the display rule applied — BOOLEAN → "yes"/"no" markers, ENUM →
 *  the value's label, LOOKUP → the resolved label (or the raw value while loading). `kind` lets
 *  the table render it differently (the boolean as an icon, an unresolved lookup as muted, …).
 *  `enumMaps` and `lookupMap` are passed in so callers can compute them once per column /
 *  per batch and reuse across rows. */
// A lookup map keyed by the trimmed codes, built once per map: JDE stores UDC codes right-justified
// (``"       C"``) while a column holds them short (``"C"``) — the trim-tolerant fallback the
// dropdown applies too (``matchOption``), so the grid shows the description the dialog shows.
const trimmedMaps = new WeakMap<Map<string, string>, Map<string, string>>()
function trimmedLookup(map: Map<string, string>, raw: string): string | undefined {
  let t = trimmedMaps.get(map)
  if (!t) {
    t = new Map()
    for (const [k, v] of map) if (!t.has(k.trim())) t.set(k.trim(), v)
    trimmedMaps.set(map, t)
  }
  return t.get(raw.trim())
}

export function ruleCell(
  value: unknown,
  column: Column,
  enumMaps?: Map<string, string>,
  lookupMap?: Map<string, string>,
): { text: string; isNull: boolean; kind: 'null' | 'plain' | 'boolean-true' | 'boolean-false' | 'enum' | 'lookup' | 'lookup-pending' } {
  if (value === null || value === undefined) return { text: '', isNull: true, kind: 'null' }
  const raw = typeof value === 'object' ? JSON.stringify(value) : String(value)
  const rule = column.rule
  if (!rule) {
    const local = isDateTimeColumn(column) ? localDateTime(raw) : null
    return { text: local ?? raw, isNull: false, kind: 'plain' }
  }
  if (rule.kind === 'boolean') {
    // Filled bullet for both states — color does the work (green = true, red = false). Reads
    // as a status indicator at a glance instead of needing to parse ✓ vs ✗ glyphs. The caller
    // should pass a hover ``title`` ("yes"/"no") so the value stays accessible. (v1 parity:
    // the screenshot review prompted this — the previous ✓/✗ chars inherited the cell's plain
    // text color, since the styled.ts CSS class names didn't actually match the kind names.)
    const truthy = raw === rule.true_value
    return { text: '●', isNull: false, kind: truthy ? 'boolean-true' : 'boolean-false' }
  }
  if (rule.kind === 'enum') {
    // Prefer the precomputed map (base rule, built once per batch); fall back to the rule's own
    // values so a per-row rules_when ENUM — whose values differ from the base — still resolves its
    // label without a dedicated map.
    const hit = enumMaps?.get(raw) ?? rule.values.find((v) => v.value === raw)?.label
    return hit !== undefined && hit !== '' ? { text: hit, isNull: false, kind: 'enum' } : { text: raw, isNull: false, kind: 'plain' }
  }
  if (rule.kind === 'lookup') {
    if (lookupMap === undefined) return { text: raw, isNull: false, kind: 'lookup-pending' }
    const hit = lookupMap.get(raw) ?? trimmedLookup(lookupMap, raw)
    return hit !== undefined ? { text: hit, isNull: false, kind: 'lookup' } : { text: raw, isNull: false, kind: 'plain' }
  }
  return { text: raw, isNull: false, kind: 'plain' }
}

/** The values of a column holding several (`ColumnHint.tags`): split on *separator* (a comma by default), trimmed,
 *  the blank ones left out. */
export function tagValues(v: unknown, separator = ','): string[] {
  if (v === null || v === undefined) return []
  return String(v).split(separator || ',').map((x) => x.trim()).filter(Boolean)
}
