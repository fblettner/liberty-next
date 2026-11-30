// The interface's languages as a list the installation gives, not a type in the code: the ones the build ships
// (locales/<code>.ts) and the ones an installation adds (GET /api/locales, see liberty/locales.py). Plain helpers.

export interface LanguageInfo {
  code: string
  /** what the language calls itself ("Español"), for the switch's tooltip */
  name: string
}

const CODE = /^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$/

/** A language code as it may be stored or named (`es`, `pt-BR`), else null. */
export function languageCode(value: unknown): string | null {
  return typeof value === 'string' && CODE.test(value) ? value : null
}

/** What a language calls itself: the name its file gives, else the browser's own word for it, else its code. */
export function languageName(code: string, given?: string): string {
  if (given) return given
  try {
    const name = new Intl.DisplayNames([code], { type: 'language' }).of(code)
    return name && name !== code ? name.charAt(0).toUpperCase() + name.slice(1) : code.toUpperCase()
  } catch {
    return code.toUpperCase()
  }
}

/** The languages offered: the shipped ones first (English first among them), then the installation's, each once. */
export function languageList(shipped: string[], installed: { code: string; name?: string }[]): LanguageInfo[] {
  const names = new Map(installed.map((l) => [l.code, l.name ?? '']))
  const first = [...shipped].sort((a, b) => (a === 'en' ? -1 : b === 'en' ? 1 : a.localeCompare(b)))
  const more = installed.map((l) => l.code).filter((c) => languageCode(c) && !first.includes(c)).sort()
  return [...first, ...more].map((code) => ({ code, name: languageName(code, names.get(code)) }))
}

/** The language after *current* in the list (the one-button switch of a narrow screen goes round). */
export function nextLanguage(codes: string[], current: string): string {
  if (codes.length === 0) return current
  return codes[(codes.indexOf(current) + 1) % codes.length]
}
