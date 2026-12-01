// The texts an application's page reads from its application's `locales` (plugins/<app>/locales/<code>.toml, served
// under `apps.<app>` by GET /api/locales and laid into i18next): one section per page, in the language picked, every
// text it does not hold taken from English. Plain helpers (pages/AppPage/sdk.ts `useTexts`).

type Texts = Record<string, unknown>
const isObject = (v: unknown): v is Texts => !!v && typeof v === 'object' && !Array.isArray(v)

/** *over* laid over *base*, object by object: what *over* holds wins, what it lacks is *base*'s. */
export function laidOver(base: unknown, over: unknown): Texts {
  const out: Texts = isObject(base) ? { ...base } : {}
  if (!isObject(over)) return out
  for (const [k, v] of Object.entries(over)) out[k] = isObject(v) && isObject(out[k]) ? laidOver(out[k], v) : v
  return out
}

/** A page's texts: *section* of the application's texts in *language* over English (*read(code, path)* reads a
 *  bundle; `null` when it does not hold it). */
export function pageTexts(read: (code: string, path: string) => unknown, app: string, section: string, language: string): Texts {
  const path = `apps.${app}.${section}`
  const en = read('en', path)
  return language === 'en' ? laidOver(en, {}) : laidOver(en, read(language, path))
}
