import { describe, expect, it } from 'vitest'
import { enumTones, lookupTones, toneOf } from './tones'

describe('toneOf', () => {
  it('knows the colours and nothing else', () => {
    expect(toneOf('RED')).toBe('red')
    expect(toneOf(' green ')).toBe('green')
    expect(toneOf('crimson')).toBeUndefined()
    expect(toneOf(null)).toBeUndefined()
  })
})

describe('lookupTones', () => {
  const rows = [{ code: '205 ', label: 'Approved', tone: 'green' }, { code: 9905, label: 'Failed', tone: 'red' }, { code: '200', label: 'Filed', tone: '' }]
  it('reads each code\'s colour from the column the lookup names', () => {
    const m = lookupTones(rows, 'code', 'tone')
    expect([...m]).toEqual([['205', 'green'], ['9905', 'red']])
  })
  it('is empty without a tone column', () => {
    expect(lookupTones(rows, 'code', undefined).size).toBe(0)
    expect(lookupTones(undefined, 'code', 'tone').size).toBe(0)
  })
})

describe('enumTones', () => {
  it('reads the colour each value names', () => {
    expect([...enumTones([{ value: 'OK', tone: 'green' }, { value: 'KO', tone: 'red' }, { value: 'NEW' }])]).toEqual([['OK', 'green'], ['KO', 'red']])
  })
})
