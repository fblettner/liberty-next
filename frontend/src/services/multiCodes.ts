// A coded column holding SEVERAL codes in one value (`ColumnHint.multiple`, e.g. a status's groups
// `errorTech,terminal`): read as a list, written back in the order ticked. No React here.

/** The codes a value holds, trimmed, blanks left out. */
export function splitCodes(value: unknown, separator = ','): string[] {
  if (value === null || value === undefined) return []
  const sep = separator || ','
  return String(value).split(sep).map((c) => c.trim()).filter(Boolean)
}

/** The value written for *codes*: joined by the separator, each once, in their order. */
export function joinCodes(codes: string[], separator = ','): string {
  return [...new Set(codes.map((c) => c.trim()).filter(Boolean))].join(separator || ',')
}
