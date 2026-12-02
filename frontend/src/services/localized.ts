// A text given in several languages, the way the dashboards keep it: beside a record's own
// texts (`label`, `description`, …) an `l` table holds, per language, the same fields said in
// that language — `l.fr = { label = "Ventes", description = "…" }`. The server shows the
// request's language when it is there, the record's own text otherwise.
//
// No React here: the editors' "in the other languages" block (common/LocalizedTexts) reads and
// writes through these.

export type Localized = Record<string, Record<string, unknown>>

/** The languages a text may be given in besides the one the configuration is written in. */
export function otherLanguages(all: readonly string[], written: string): string[] {
  const base = written.toLowerCase().split('-')[0]
  return all.filter((l, i) => l.toLowerCase() !== base && all.indexOf(l) === i)
}

/** What *field* says in *language* — '' when nothing is given. */
export function localizedValue(l: Localized | null | undefined, language: string, field: string): string {
  const v = l?.[language]?.[field]
  return typeof v === 'string' ? v : ''
}

/** *l* with *field* said *value* in *language*. A blank value takes the field out, a language
 *  left with nothing is taken out too; what the caller does not name is kept as it is. */
export function withLocalized(l: Localized | null | undefined, language: string, field: string, value: string): Localized {
  const next: Localized = {}
  for (const [lang, texts] of Object.entries(l ?? {})) next[lang] = { ...texts }
  const texts = { ...(next[language] ?? {}) }
  if (value.trim()) texts[field] = value
  else delete texts[field]
  if (Object.keys(texts).length) next[language] = texts
  else delete next[language]
  return next
}

/** *l* ready to be saved: undefined when it holds nothing (the key is then left out). */
export function prunedLocalized(l: Localized | null | undefined): Localized | undefined {
  const next: Localized = {}
  for (const [lang, texts] of Object.entries(l ?? {})) {
    const kept = Object.fromEntries(Object.entries(texts ?? {}).filter(([, v]) => !(typeof v === 'string' && !v.trim()) && v != null))
    if (Object.keys(kept).length) next[lang] = kept
  }
  return Object.keys(next).length ? next : undefined
}

/** How many of *fields* are said in another language — a block's one-line summary. */
export function localizedCount(l: Localized | null | undefined, fields: readonly string[]): number {
  let n = 0
  for (const texts of Object.values(l ?? {})) for (const f of fields) if (typeof texts?.[f] === 'string' && (texts[f] as string).trim()) n += 1
  return n
}

/** A record's texts kept FLAT, the screens' way — one table per field, `l = {fr = "…"}` for its label,
 *  `description_l = {fr = "…"}` for its description — as the table the editors' block works on
 *  ({fr: {label, description}}). *tables* names, per field, its flat table. */
export function fromFlat(tables: Record<string, Record<string, string> | null | undefined>): Localized | undefined {
  const out: Localized = {}
  for (const [field, table] of Object.entries(tables)) {
    for (const [lang, v] of Object.entries(table ?? {})) if (typeof v === 'string' && v.trim()) (out[lang] ??= {})[field] = v
  }
  return Object.keys(out).length ? out : undefined
}

/** The flat tables of *fields* from the editors' table: per field, language → text; undefined for a
 *  field said in no language (its key is then left out of the record). */
export function toFlat(l: Localized | null | undefined, fields: readonly string[]): Record<string, Record<string, string> | undefined> {
  const out: Record<string, Record<string, string> | undefined> = {}
  for (const field of fields) {
    const table: Record<string, string> = {}
    for (const [lang, texts] of Object.entries(l ?? {})) {
      const v = texts?.[field]
      if (typeof v === 'string' && v.trim()) table[lang] = v
    }
    out[field] = Object.keys(table).length ? table : undefined
  }
  return out
}

/** A label and a description given per language, as an Explorer model, entity or delivered analysis
 *  keeps them (`l`, `description_l`). */
export interface FlatTexts { l?: Record<string, string> | null; description_l?: Record<string, string> | null }

/** *rec*'s `l` / `description_l` as the editors' table. */
export const textsOf = (rec: FlatTexts | null | undefined): Localized | undefined =>
  fromFlat({ label: rec?.l, description: rec?.description_l })

/** The editors' table back as `l` / `description_l` (undefined when nothing is said). */
export function textsBack(next: Localized | null | undefined): { l: Record<string, string> | undefined; description_l: Record<string, string> | undefined } {
  const flat = toFlat(next, ['label', 'description'])
  return { l: flat.label, description_l: flat.description }
}

/** A schema property as far as the pairing below needs it (common/SchemaForm's JsonSchema, already
 *  resolved: `$ref` / optional branch taken). */
export interface TextProp { type?: string | string[]; additionalProperties?: unknown; x_key_enum_ref?: string }

/** One per-language field of a generated form and the text it translates: `message_l` → `message`
 *  (else `message_title` / `message_label`: `prompt_l` → `prompt_title`),
 *  `l` → the record's label (or title, name…). *nested* = an `l` holding several texts per language
 *  (`l.fr = { label, description }`), *fields* = the texts it holds. */
export interface TranslationPair { key: string; fields: string[]; nested: boolean }

const L_TEXT = ['label', 'title', 'name', 'text', 'message']
const NESTED_TEXTS = ['label', 'title', 'name', 'description', 'help', 'sub']
const isText = (p: TextProp | undefined) => !!p && (p.type === 'string' || p.type === undefined)
const mapOf = (p: TextProp | undefined): TextProp | null =>
  p && p.type === 'object' && p.additionalProperties && typeof p.additionalProperties === 'object' ? p.additionalProperties as TextProp : null

/** The per-language fields of a form whose text is a field of the same form, paired with it. A map
 *  that names no text of the form (or is not language → text) is left to the form as it is. */
export function translationPairs(props: Record<string, TextProp>): TranslationPair[] {
  const out: TranslationPair[] = []
  for (const [key, p] of Object.entries(props)) {
    if (key !== 'l' && !key.endsWith('_l')) continue
    const inner = mapOf(p)
    if (!inner) continue
    if (inner.type === 'string') {
      const stem = key.slice(0, -2)
      const base = (key === 'l' ? L_TEXT : [stem, `${stem}_title`, `${stem}_label`]).find((f) => isText(props[f]))
      if (base) out.push({ key, fields: [base], nested: false })
    } else if (key === 'l' && inner.type === 'object') {
      const fields = NESTED_TEXTS.filter((f) => isText(props[f]))
      if (fields.length) out.push({ key, fields, nested: true })
    }
  }
  return out
}
