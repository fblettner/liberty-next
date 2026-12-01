// A coded value shown as a coloured tag: the colour an enum value names, or the one a lookup's rows say in
// its `tone` column. No React here.
import type { Tone } from '../common/Tag'

const TONES: readonly string[] = ['neutral', 'blue', 'green', 'red', 'orange', 'purple', 'yellow']

/** The colour *value* names, when it is one — anything else (blank, a typo) is no colour: plain text. */
export function toneOf(value: unknown): Tone | undefined {
  const t = String(value ?? '').trim().toLowerCase()
  return TONES.includes(t) ? (t as Tone) : undefined
}

/** Each code's colour from a lookup's rows: `code → tone`, codes trimmed (a padded code finds its colour);
 *  empty when the lookup names no tone column or no row says a colour. */
export function lookupTones(rows: Record<string, unknown>[] | undefined, valueKey: string, toneKey: string | undefined): Map<string, Tone> {
  const out = new Map<string, Tone>()
  if (!rows || !toneKey) return out
  for (const row of rows) {
    const tone = toneOf(row[toneKey])
    const code = row[valueKey]
    if (tone && code !== null && code !== undefined) out.set(String(code).trim(), tone)
  }
  return out
}

/** Each code's colour from an enum's values. */
export function enumTones(values: { value: string; tone?: string | null }[] | undefined): Map<string, Tone> {
  const out = new Map<string, Tone>()
  for (const v of values ?? []) {
    const tone = toneOf(v.tone)
    if (tone) out.set(String(v.value).trim(), tone)
  }
  return out
}
