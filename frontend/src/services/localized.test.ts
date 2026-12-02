import { describe, expect, it } from 'vitest'
import { fromFlat, localizedCount, localizedValue, otherLanguages, prunedLocalized, textsBack, textsOf, toFlat, translationPairs, withLocalized } from './localized'

describe('a text in several languages', () => {
  it('offers every language but the one the configuration is written in', () => {
    expect(otherLanguages(['en', 'fr', 'de'], 'en')).toEqual(['fr', 'de'])
    expect(otherLanguages(['en', 'fr'], 'fr-FR')).toEqual(['en'])
    expect(otherLanguages(['en', 'fr', 'fr'], 'de')).toEqual(['en', 'fr'])
  })

  it('reads a field in a language, blank when it is not given', () => {
    const l = { fr: { label: 'Ventes', max: 3 } }
    expect(localizedValue(l, 'fr', 'label')).toBe('Ventes')
    expect(localizedValue(l, 'fr', 'description')).toBe('')
    expect(localizedValue(l, 'fr', 'max')).toBe('')          // not a text
    expect(localizedValue(undefined, 'fr', 'label')).toBe('')
  })

  it('sets a field without touching what it was not asked about', () => {
    const l = { fr: { label: 'Ventes', title_column: 'TITLE_FR' } }
    const next = withLocalized(l, 'fr', 'description', 'Par mois')
    expect(next).toEqual({ fr: { label: 'Ventes', title_column: 'TITLE_FR', description: 'Par mois' } })
    expect(l).toEqual({ fr: { label: 'Ventes', title_column: 'TITLE_FR' } })   // the original is not changed
    expect(withLocalized(undefined, 'de', 'label', 'Umsatz')).toEqual({ de: { label: 'Umsatz' } })
  })

  it('takes a blanked field out, and a language left with nothing', () => {
    expect(withLocalized({ fr: { label: 'Ventes', description: 'x' } }, 'fr', 'description', '  ')).toEqual({ fr: { label: 'Ventes' } })
    expect(withLocalized({ fr: { label: 'Ventes' }, de: { label: 'Umsatz' } }, 'fr', 'label', '')).toEqual({ de: { label: 'Umsatz' } })
  })

  it('is left out of what is saved when it holds nothing', () => {
    expect(prunedLocalized({})).toBeUndefined()
    expect(prunedLocalized({ fr: {} })).toBeUndefined()
    expect(prunedLocalized({ fr: { label: ' ' } })).toBeUndefined()
    expect(prunedLocalized({ fr: { label: 'Ventes', description: '' } })).toEqual({ fr: { label: 'Ventes' } })
  })

  it('counts the texts given', () => {
    const l = { fr: { label: 'Ventes', description: 'x', title_column: 'T' }, de: { label: 'Umsatz' } }
    expect(localizedCount(l, ['label', 'description'])).toBe(3)
    expect(localizedCount(undefined, ['label'])).toBe(0)
  })
})

describe('texts kept flat, the screens\' way', () => {
  it('reads one table per field as the editors\' table, and back', () => {
    const l = fromFlat({ label: { fr: 'Ventes', de: 'Verkauf' }, description: { fr: 'Toutes', de: '  ' } })
    expect(l).toEqual({ fr: { label: 'Ventes', description: 'Toutes' }, de: { label: 'Verkauf' } })
    expect(toFlat(l, ['label', 'description', 'group'])).toEqual({ label: { fr: 'Ventes', de: 'Verkauf' }, description: { fr: 'Toutes' }, group: undefined })
    expect(fromFlat({ label: undefined, description: null })).toBeUndefined()
  })

  it('gives a record\'s l and description_l, nothing when nothing is said', () => {
    expect(textsOf({ l: { fr: 'Ventes' }, description_l: { fr: 'Les ventes' } })).toEqual({ fr: { label: 'Ventes', description: 'Les ventes' } })
    expect(textsOf(undefined)).toBeUndefined()
    expect(textsBack({ fr: { label: 'Ventes', description: '' } })).toEqual({ l: { fr: 'Ventes' }, description_l: undefined })
    expect(textsBack(undefined)).toEqual({ l: undefined, description_l: undefined })
  })
})

describe('a generated form\'s per-language fields, paired with their texts', () => {
  const S = { type: 'string' }
  const MAP = { type: 'object', additionalProperties: { type: 'string' } }
  it('pairs x_l with x, and l with the label (else the title)', () => {
    expect(translationPairs({ label: S, l: MAP, message: S, message_l: MAP, confirm: S, confirm_l: MAP })).toEqual([
      { key: 'l', fields: ['label'], nested: false },
      { key: 'message_l', fields: ['message'], nested: false },
      { key: 'confirm_l', fields: ['confirm'], nested: false },
    ])
    expect(translationPairs({ title: S, l: MAP })).toEqual([{ key: 'l', fields: ['title'], nested: false }])
    expect(translationPairs({ prompt_title: S, prompt_l: MAP, confirm_label: S, confirm_l: MAP })).toEqual([
      { key: 'prompt_l', fields: ['prompt_title'], nested: false },
      { key: 'confirm_l', fields: ['confirm_label'], nested: false },
    ])
  })
  it('an l holding several texts per language pairs with the texts the form has', () => {
    const NESTED = { type: 'object', additionalProperties: { type: 'object', additionalProperties: true } }
    expect(translationPairs({ label: S, description: S, l: NESTED })).toEqual([{ key: 'l', fields: ['label', 'description'], nested: true }])
  })
  it('leaves alone a map with no text to translate, or not language → text', () => {
    expect(translationPairs({ l: MAP })).toEqual([])
    expect(translationPairs({ help_l: MAP })).toEqual([])
    expect(translationPairs({ label: S, params: MAP, l: { type: 'object', additionalProperties: { type: 'integer' } } })).toEqual([])
  })
})
