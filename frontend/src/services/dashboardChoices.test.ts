import { describe, expect, it } from 'vitest'
import { choicesText, parseChoices } from './dashboards'

describe('dashboard filter choices', () => {
  it('reads value = label lines, a bare line being its own label', () => {
    expect(parseChoices('I = Sales\n\n R =  Purchases \nA')).toEqual([
      { value: 'I', label: 'Sales' }, { value: 'R', label: 'Purchases' }, { value: 'A', label: 'A' }])
  })
  it('writes them back the same way', () => {
    expect(choicesText([{ value: 'I', label: 'Sales' }, { value: 'A', label: 'A' }])).toBe('I = Sales\nA')
    expect(choicesText(undefined)).toBe('')
  })
})
