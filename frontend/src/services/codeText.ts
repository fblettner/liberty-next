// A record's long text shown as code (a column's format `xml` / `code`): how it is laid out for reading and
// what its file is called when downloaded. No React here.

/** The formats a field is shown as code for. */
export const CODE_FORMATS = ['xml', 'code'] as const
export type CodeFormat = (typeof CODE_FORMATS)[number]

export function codeFormat(format: string | null | undefined): CodeFormat | null {
  const f = (format ?? '').toLowerCase()
  return (CODE_FORMATS as readonly string[]).includes(f) ? (f as CodeFormat) : null
}

/** An XML text with one element per line, indented — for reading. A text already laid out is left as it is;
 *  the stored text is what is saved and downloaded. */
export function prettyXml(xml: string): string {
  if (!xml || /\n\s+</.test(xml.slice(0, 4000))) return xml
  let depth = 0
  return xml.replace(/>\s*</g, '>\n<').split('\n').map((line) => {
    const closing = /^<\//.test(line)
    const alone = /\/>$/.test(line) || /^<[?!]/.test(line)
    const whole = /^<[^/!?][^>]*>.*<\//.test(line)
    if (closing) depth = Math.max(0, depth - 1)
    const out = '  '.repeat(depth) + line
    if (!closing && !alone && !whole) depth += 1
    return out
  }).join('\n')
}

/** The downloaded file's name: the record's key values, then the field, with the format's extension —
 *  `8001_RM_00020_ubl.xml`. Anything a file name cannot hold becomes `_`. */
export function codeFileName(keys: unknown[], field: string, format: CodeFormat): string {
  const safe = (v: unknown) => String(v ?? '').trim().replace(/[^A-Za-z0-9.-]+/g, '_').replace(/^_+|_+$/g, '')
  const ext = format === 'xml' ? 'xml' : 'txt'
  const name = safe(field).toLowerCase().replace(new RegExp(`_?${ext}$`), '')
  return `${[...keys.map(safe), name].filter(Boolean).join('_') || 'file'}.${ext}`
}
