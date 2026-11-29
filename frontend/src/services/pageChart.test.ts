import { describe, expect, it } from 'vitest'
import { change, colorOf, formatValue } from './pageChart'

describe('the charts of an application page', () => {
  const palette = { blue: '#00f', green: '#0f0', orange: '#f80', purple: '#80f', red: '#f00', yellow: '#ff0', muted: '#888' }
  it('names its colours from the theme', () => {
    expect(colorOf('red', 0, palette)).toBe('#f00')
    expect(colorOf('#123456', 0, palette)).toBe('#123456')
    expect([0, 1, 6].map((i) => colorOf(undefined, i, palette))).toEqual(['#00f', '#0f0', '#00f'])
  })
  it('writes a value in the reader’s language', () => {
    expect(formatValue(1234.5, 'currency', 'fr', 'EUR').replace(/\s/g, ' ')).toBe('1 234,50 €')
    expect(formatValue(0.425, 'percent', 'en')).toBe('42.5%')
    expect(formatValue(12.0, 'integer', 'en')).toBe('12')
    expect(formatValue('x', 'number')).toBe('x')
    expect(formatValue(null)).toBe('')
    expect(formatValue(1500000, 'number', 'en', 'EUR', true)).toBe('1.5M')
  })
  it('says how a KPI moved, and whether that is good', () => {
    expect(change(120, 100)).toEqual({ ratio: 0.2, direction: 'up', good: true })
    expect(change(120, 100, true)).toEqual({ ratio: 0.2, direction: 'up', good: false })
    expect(change(5, 0)).toEqual({ ratio: null, direction: 'up', good: true })
    expect(change(5, undefined)).toEqual({ ratio: null, direction: 'flat', good: null })
    expect(change(3, 3).good).toBeNull()
  })
})
