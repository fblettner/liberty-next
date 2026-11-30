import { describe, expect, it } from 'vitest'
import { heldMore, sortBinds } from './serverSort'

describe('sortBinds', () => {
  it('sends the first sorted column and its direction', () => {
    expect(sortBinds([{ id: 'CUSTOMER', desc: true }, { id: 'NUMBER', desc: false }])).toEqual({ _sort: 'CUSTOMER', _dir: 'desc' })
    expect(sortBinds([{ id: 'NUMBER', desc: false }])).toEqual({ _sort: 'NUMBER', _dir: 'asc' })
  })
  it('sends nothing without a sort', () => {
    expect(sortBinds([])).toEqual({})
    expect(sortBinds(null)).toEqual({})
  })
})

describe('heldMore', () => {
  it('is true only when the source holds more than the rows in hand', () => {
    expect(heldMore({ rows: [1, 2], available: 12480 })).toBe(true)
    expect(heldMore({ rows: [1, 2], available: 2 })).toBe(false)
    expect(heldMore({ rows: [1, 2], available: null })).toBe(false)
    expect(heldMore({ rows: [1, 2] })).toBe(false)
  })
})
