import { describe, expect, it } from 'vitest'
import { laidOver, pageTexts } from './pageTexts'

describe('pageTexts', () => {
  const bundles: Record<string, unknown> = {
    en: { apps: { nomaubl: { xsl: { title: 'XSL editor', st: { required: 'required', optional: 'optional' }, only: 'English only' } } } },
    fr: { apps: { nomaubl: { xsl: { title: 'Éditeur XSL', st: { required: 'obligatoire' } } } } },
  }
  const read = (code: string, path: string) => path.split('.').reduce<unknown>((o, k) => (o == null ? undefined : (o as Record<string, unknown>)[k]), bundles[code])
  it('gives the section in the language, every text it lacks in English', () => {
    expect(pageTexts(read, 'nomaubl', 'xsl', 'fr')).toEqual({ title: 'Éditeur XSL', st: { required: 'obligatoire', optional: 'optional' }, only: 'English only' })
    expect(pageTexts(read, 'nomaubl', 'xsl', 'en').title).toBe('XSL editor')
    expect(pageTexts(read, 'nomaubl', 'xsl', 'es').title).toBe('XSL editor')            // a language without the page: English
    expect(pageTexts(read, 'nomaubl', 'none', 'fr')).toEqual({})
  })
  it('lays objects over objects, a value over anything', () => {
    expect(laidOver({ a: { b: 1, c: 2 }, d: 1 }, { a: { b: 9 }, d: { e: 1 } })).toEqual({ a: { b: 9, c: 2 }, d: { e: 1 } })
    expect(laidOver(null, { a: 1 })).toEqual({ a: 1 })
  })
})
