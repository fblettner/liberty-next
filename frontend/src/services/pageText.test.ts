import { describe, expect, it } from 'vitest'
import { fill, num, when } from './pageText'

describe('fill', () => {
  it('puts the values into the sentence, a missing one as nothing', () => {
    expect(fill('{n} rows of {t}', { n: 3, t: 'F0101' })).toBe('3 rows of F0101')
    expect(fill('by {who}', {})).toBe('by ')
    expect(fill(null)).toBe('')
  })
})

describe('when', () => {
  const now = new Date(2026, 11, 19, 15, 0)
  it('says the time today, the day this year, the year before', () => {
    expect(when(new Date(2026, 11, 19, 9, 5), 'en', now)).toMatch(/09:05/)
    expect(when(new Date(2026, 2, 3, 9, 5), 'en', now)).toMatch(/Mar.*09:05|3.*Mar/)
    expect(when(new Date(2025, 2, 3, 9, 5), 'en', now)).toMatch(/2025/)
  })
  it('gives nothing for nothing, and a text that is not a date back', () => {
    expect(when(null)).toBe('')
    expect(when('')).toBe('')
    expect(when('soon')).toBe('soon')
  })
})

describe('num', () => {
  it('writes the number the reader\'s way, a dash for none', () => {
    expect(num(1234, 'en')).toBe('1,234')
    expect(num('12', 'en')).toBe('12')
    expect(num(null)).toBe('—')
    expect(num('n/a')).toBe('n/a')
  })
})
