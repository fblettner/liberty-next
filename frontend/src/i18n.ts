// i18next bootstrap. The languages are not a list in the code: every locale file of the build (locales/<code>.ts) is
// one, and an installation adds its own (a language the product does not ship, or a few texts said its way) through
// GET /api/locales (liberty/locales.py) — laid over the built ones once the page has started. English is what a
// text falls back to. The language picked is kept in the browser; it is switched from the Layout's utility bar.
// Imported for its side effect from main.tsx.
import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import { languageCode, languageList, type LanguageInfo } from './services/languages'

export const LANGUAGE_KEY = 'liberty.language'
/** fired on `window` when the list of languages changes (an installation's were read) */
export const LANGUAGES_EVENT = 'liberty:languages'

// every locale file of the build: its name is the language's code
const built = import.meta.glob<{ default: Record<string, unknown> }>('./locales/*.ts', { eager: true })
const shipped: Record<string, { translation: Record<string, unknown> }> = {}
for (const [path, module] of Object.entries(built)) {
  const code = path.slice(path.lastIndexOf('/') + 1, -3)
  if (languageCode(code)) shipped[code] = { translation: module.default }
}

// the build's languages, noted before i18next takes the object (it adds an installation's languages to it)
const shippedCodes = Object.keys(shipped)

const stored = (() => {
  try {
    return languageCode(localStorage.getItem(LANGUAGE_KEY))
  } catch {
    return null
  }
})()

void i18n.use(initReactI18next).init({
  resources: shipped,
  // a language of the installation is not known yet: English until its texts are read (loadInstalledLanguages)
  lng: stored && shipped[stored] ? stored : 'en',
  fallbackLng: 'en',
  interpolation: { escapeValue: false },
})

let installed: { code: string; name?: string }[] = []

/** The languages offered now: the build's, then the installation's. */
export function languages(): LanguageInfo[] {
  return languageList(shippedCodes, installed)
}

/** Read the installation's languages and texts and lay them over the build's; the language the reader had picked is
 *  taken up when it is one of them. Never throws: an installation without any, or a server that does not answer,
 *  leaves the build's languages. *url*: the route, resolved by the caller (the API client reads this module). */
export function loadInstalledLanguages(url: string): Promise<void> {
  ready = readInstalled(url)
  return ready
}
let ready: Promise<void> | null = null
/** Settled once the installation's languages are read (or could not be): what an application's page waits for, so that
 *  its texts (`sdk.useTexts`) are there when it first draws — at most *ms*, then it goes on with the build's. */
export function installedLanguagesRead(ms = 5000): Promise<void> {
  return Promise.race([ready ?? Promise.resolve(), new Promise<void>((done) => setTimeout(done, ms))])
}
async function readInstalled(url: string): Promise<void> {
  try {
    const res = await fetch(url)
    if (!res.ok) return
    const body = (await res.json()) as { languages?: { code: string; name?: string }[]; bundles?: Record<string, Record<string, unknown>> }
    for (const [code, texts] of Object.entries(body.bundles ?? {})) {
      if (languageCode(code)) i18n.addResourceBundle(code, 'translation', texts, true, true)
    }
    installed = (body.languages ?? []).filter((l) => languageCode(l.code))
    if (stored && stored !== i18n.language && languages().some((l) => l.code === stored)) await i18n.changeLanguage(stored)
    window.dispatchEvent(new Event(LANGUAGES_EVENT))
  } catch {
    /* the build's languages stand */
  }
}

export default i18n
