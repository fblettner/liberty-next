// What every application page needs to write its own texts (sdk.fill / sdk.when / sdk.num): the values put into a
// sentence, a moment and a number written the reader's way. Plain functions, no React.

/** *text* with each `{name}` replaced by `values[name]` ('' when missing): `fill('{n} rows', { n: 3 })` → "3 rows". */
export function fill(text: string | null | undefined, values: Record<string, string | number | null | undefined> = {}): string {
  return String(text ?? '').replace(/\{(\w+)\}/g, (_, k: string) => String(values[k] ?? ''))
}

/** a moment the reader's way: today → 14:22, this year → 3 Dec 14:22, else 3 Dec 2025 ('' when there is none; the text
 *  given back as it is when it is not a date). *now*: for the tests. */
export function when(value: string | number | Date | null | undefined, lang = 'en', now: Date = new Date()): string {
  if (value == null || value === '') return ''
  const d = value instanceof Date ? value : new Date(value)
  if (Number.isNaN(d.getTime())) return String(value)
  const time = d.toLocaleTimeString(lang, { hour: '2-digit', minute: '2-digit' })
  if (d.toDateString() === now.toDateString()) return time
  if (d.getFullYear() === now.getFullYear()) return `${d.toLocaleDateString(lang, { day: 'numeric', month: 'short' })} ${time}`
  return d.toLocaleDateString(lang, { day: 'numeric', month: 'short', year: 'numeric' })
}

/** a number the reader's way (1 234 in French, 1,234 in English); '—' when there is none. */
export function num(value: number | string | null | undefined, lang = 'en'): string {
  if (value == null || value === '') return '—'
  const n = Number(value)
  return Number.isFinite(n) ? n.toLocaleString(lang) : String(value)
}
