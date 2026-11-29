// The charts an application's page draws (sdk.Chart, sdk.Kpi — pages/AppPage/PageChart.tsx): the pure part, tested.
// A colour is named from the theme (blue, green, red, orange, purple, yellow, muted) or given as is; a value is
// written as a number, an amount in a currency or a percentage, in the reader's language.

export type ChartFormat = 'number' | 'integer' | 'currency' | 'percent'
export type ToneName = 'blue' | 'green' | 'red' | 'orange' | 'purple' | 'yellow' | 'muted'
export const TONES: ToneName[] = ['blue', 'green', 'orange', 'purple', 'red', 'yellow']

/** A series' colour: a theme name gives the theme's colour (*palette*), anything else is taken as it is; none: the
 *  palette's colour at *index*. */
export function colorOf(color: string | undefined, index: number, palette: Record<string, string>): string {
  if (color && palette[color]) return palette[color]
  if (color && color.trim()) return color
  return palette[TONES[index % TONES.length]] ?? '#888'
}

/** *value* written for a reader of *lang*: a number (two decimals at most), an integer, an amount in *currency*, or
 *  a percentage (*value* is a share: 0.42 → 42 %). Not a number: as it is; nothing: ''. */
export function formatValue(value: unknown, format: ChartFormat = 'number', lang = 'en', currency = 'EUR', compact = false): string {
  if (value === null || value === undefined || value === '') return ''
  const n = typeof value === 'number' ? value : Number(value)
  if (!Number.isFinite(n)) return String(value)
  const opts: Intl.NumberFormatOptions = compact ? { notation: 'compact', maximumFractionDigits: 1 } : {}
  if (format === 'currency') return new Intl.NumberFormat(lang, { style: 'currency', currency, ...(compact ? opts : { maximumFractionDigits: 2 }) }).format(n)
  if (format === 'percent') return new Intl.NumberFormat(lang, { style: 'percent', maximumFractionDigits: 1 }).format(n)
  if (format === 'integer') return new Intl.NumberFormat(lang, { maximumFractionDigits: 0, ...opts }).format(n)
  return new Intl.NumberFormat(lang, { maximumFractionDigits: 2, ...opts }).format(n)
}

/** The change of a KPI against the previous period: ``{ ratio, direction, good }`` — *ratio* null when there was
 *  nothing before (no share of nothing); *good* follows *lowerIsBetter* (a queue "to correct" that grows is bad). */
export function change(current: number | null | undefined, previous: number | null | undefined, lowerIsBetter = false):
  { ratio: number | null; direction: 'up' | 'down' | 'flat'; good: boolean | null } {
  const c = Number(current ?? 0), p = Number(previous ?? 0)
  if (previous === null || previous === undefined || !Number.isFinite(p)) return { ratio: null, direction: 'flat', good: null }
  const direction = c > p ? 'up' : c < p ? 'down' : 'flat'
  const ratio = p === 0 ? null : (c - p) / Math.abs(p)
  const good = direction === 'flat' ? null : (direction === 'up') !== lowerIsBetter
  return { ratio, direction, good }
}
