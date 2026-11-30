import { describe, expect, it } from 'vitest'
import { languageCode, languageList, languageName, nextLanguage } from './languages'

describe('languages', () => {
  it('takes a language code and nothing else', () => {
    expect(languageCode('es')).toBe('es')
    expect(languageCode('pt-BR')).toBe('pt-BR')
    expect(languageCode('Spanish')).toBeNull()
    expect(languageCode(null)).toBeNull()
  })
  it('names a language by what its file says, else by the browser', () => {
    expect(languageName('es', 'Español')).toBe('Español')
    expect(languageName('fr')).toBe('Français')
    expect(languageName('zz')).toBe('ZZ')
  })
  it('lists the shipped languages first, English first, then the installation’s, each once', () => {
    const list = languageList(['fr', 'en'], [{ code: 'es', name: 'Español' }, { code: 'fr', name: 'Français' }, { code: 'de' }, { code: 'not a code' }])
    expect(list.map((l) => l.code)).toEqual(['en', 'fr', 'de', 'es'])
    expect(list.find((l) => l.code === 'es')?.name).toBe('Español')
  })
  it('goes round the list', () => {
    expect(nextLanguage(['en', 'fr', 'es'], 'fr')).toBe('es')
    expect(nextLanguage(['en', 'fr', 'es'], 'es')).toBe('en')
    expect(nextLanguage(['en', 'fr'], 'xx')).toBe('en')
  })
})
