// The value of a "multiple" job parameter (several applications…): a list of picked values, or
// 'all' — every choice, including those added later (the backend expands it at run time). An
// empty list means "not set" (the job's own default). No React here.
export type MultiValue = string[] | 'all'

/** Read whatever the form holds (a list, 'all', "1,3", a single number) as a MultiValue. */
export function toMulti(v: unknown): MultiValue {
  if (v === 'all') return 'all'
  if (Array.isArray(v)) return v.includes('all') ? 'all' : v.map(String)
  if (v == null || v === '') return []
  return String(v).split(',').map((s) => s.trim()).filter(Boolean)
}

export function isPicked(value: MultiValue, choice: string): boolean {
  return value === 'all' || value.includes(choice)
}

/** Tick / untick one choice. Unticking one while "All" is on keeps every other choice. A value that is not one of
 *  the choices (a saved default no longer offered — an application id of another install) is dropped: it has no box,
 *  so it would be sent without anyone seeing it. */
export function toggleChoice(value: MultiValue, choice: string, all: string[]): MultiValue {
  const picked = value === 'all' ? [...all] : [...value]
  const next = picked.includes(choice) ? picked.filter((c) => c !== choice) : [...picked, choice]
  return all.length ? all.filter((c) => next.includes(c)) : next
}

/** The picked values that are among the choices (what the boxes show). */
export function shown(value: MultiValue, all: string[]): MultiValue {
  return value === 'all' || !all.length ? value : value.filter((c) => all.includes(c))
}
