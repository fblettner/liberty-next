import { describe, expect, it } from 'vitest'
import { optionAnswers, type OptionField } from './optionFields'

const FIELDS: OptionField[] = [
  { name: 'name', default: 'orders' },
  { name: 'through', kind: 'choice', choices: [{ value: '' }, { value: 'P4210_W4210E:87' }], default: 'P4210_W4210E:87' },
  { name: 'columns', kind: 'multi' },
  { name: 'note' },
]

describe('optionAnswers', () => {
  it('starts each field on its default, a list for a multi field', () => {
    expect(optionAnswers(FIELDS)).toEqual({ name: 'orders', through: 'P4210_W4210E:87', columns: [], note: '' })
  })

  it('keeps what was answered before, for the fields still asked', () => {
    expect(optionAnswers(FIELDS, { name: 'create_order', through: '', columns: ['A', 2], gone: 'x', note: 5 }))
      .toEqual({ name: 'create_order', through: '', columns: ['A', '2'], note: '5' })
  })

  it('takes a single saved value for a multi field as not answered', () => {
    expect(optionAnswers(FIELDS, { columns: 'A' }).columns).toEqual([])
  })
})
