// What a file is, to show it (common/FileViewer) and to draw it in a list (its icon): a PDF, an image, a text read as
// code (its editor language), or something with no preview. No React here.

export type FileKind = 'pdf' | 'image' | 'text' | 'other'

const IMAGES = new Set(['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp', 'svg', 'ico', 'avif'])
const LANGUAGES: Record<string, string> = {
  xml: 'xml', xsl: 'xml', xslt: 'xml', xsd: 'xml', ubl: 'xml', svg: 'xml', html: 'html', htm: 'html',
  json: 'json', js: 'javascript', mjs: 'javascript', ts: 'typescript', tsx: 'typescript', py: 'python', java: 'java',
  sql: 'sql', md: 'markdown', yaml: 'yaml', yml: 'yaml', css: 'css', sh: 'shell', toml: 'ini', ini: 'ini', properties: 'ini',
  conf: 'ini', cfg: 'ini', csv: 'plaintext', tsv: 'plaintext', txt: 'plaintext', log: 'plaintext', edi: 'plaintext',
  x12: 'plaintext', edifact: 'plaintext', dat: 'plaintext', bat: 'bat', ps1: 'powershell', env: 'ini',
}
/** the most of a text shown (a bigger one is cut, said) */
export const TEXT_SHOWN_MAX = 5 * 1024 * 1024

export const extensionOf = (name: string) => (/\.([A-Za-z0-9]+)$/.exec(name)?.[1] ?? '').toLowerCase()

/** a file's kind from its name, else its media type */
export function fileKind(name: string, type?: string): FileKind {
  const ext = extensionOf(name)
  if (ext === 'pdf' || type === 'application/pdf') return 'pdf'
  if (IMAGES.has(ext) || (type ?? '').startsWith('image/')) return 'image'
  if (ext in LANGUAGES || (type ?? '').startsWith('text/') || /json|xml/.test(type ?? '')) return 'text'
  return 'other'
}

/** the editor's language for a text file */
export const languageOf = (name: string) => LANGUAGES[extensionOf(name)] ?? 'plaintext'

/** a JSON or XML text laid out (indented); as it is when it does not read */
export function layOut(text: string, language: string): string {
  if (language === 'json') {
    try { return JSON.stringify(JSON.parse(text), null, 2) } catch { return text }
  }
  if (language === 'xml') {
    // one element per line, indented by depth; a text stays on its element's line with the closing tag
    const tokens = text.replace(/>\s+</g, '><').match(/<[^>]*>|[^<]+/g) ?? []
    const out: string[] = []
    let depth = 0
    let textOpen = false            // the last line is "<tag>text": its closing tag joins it
    for (const tok of tokens) {
      if (!tok.startsWith('<')) {
        if (!tok.trim()) continue
        if (out.length) { out[out.length - 1] += tok; textOpen = true } else out.push(tok)
        continue
      }
      if (tok.startsWith('</')) {
        depth = Math.max(0, depth - 1)
        const prev = out[out.length - 1] ?? ''
        if (textOpen || (/^\s*<[^/!?][^>]*>$/.test(prev) && !prev.endsWith('/>'))) out[out.length - 1] += tok
        else out.push('  '.repeat(depth) + tok)
        textOpen = false
        continue
      }
      out.push('  '.repeat(depth) + tok)
      textOpen = false
      if (!/^<[!?]/.test(tok) && !tok.endsWith('/>')) depth += 1
    }
    return out.join('\n')
  }
  return text
}

/** a size in words: 840 KB, 2.4 MB */
export function sizeText(bytes: number | null | undefined, lang = 'en'): string {
  if (bytes == null || !Number.isFinite(bytes)) return ''
  // French counts in octets: o, Ko, Mo…
  const units = lang.startsWith('fr') ? ['o', 'Ko', 'Mo', 'Go', 'To'] : ['B', 'KB', 'MB', 'GB', 'TB']
  let v = bytes, i = 0
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i += 1 }
  return `${new Intl.NumberFormat(lang, { maximumFractionDigits: v < 10 && i > 0 ? 1 : 0 }).format(v)} ${units[i]}`
}
