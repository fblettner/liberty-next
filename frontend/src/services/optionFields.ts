// What an application's plugin function asks before it works — the options of an API connector's
// generator ("Create from…", step `options`) and of its exports ("Export…"): the fields, and the answers
// they start with. Rendered by pages/Settings/OptionFields.tsx.

export interface OptionField {
  name: string
  label?: string
  kind?: 'text' | 'choice' | 'multi'
  choices?: { value: string; label?: string }[]
  default?: string | string[] | null
  help?: string | null
}

export type OptionAnswers = Record<string, string | string[]>

/** The answers the fields start with: what was answered before (*saved*: "Modify…" of a generated endpoint),
 *  as long as the field is still asked, else its default, else empty — a list for a "multi" field. */
export function optionAnswers(fields: OptionField[], saved?: Record<string, unknown>): OptionAnswers {
  const out: OptionAnswers = {}
  for (const f of fields) {
    const was = saved?.[f.name]
    const kept = f.kind === 'multi'
      ? (Array.isArray(was) ? was.map(String) : undefined)
      : (typeof was === 'string' ? was : was == null ? undefined : String(was))
    out[f.name] = kept ?? f.default ?? (f.kind === 'multi' ? [] : '')
  }
  return out
}
