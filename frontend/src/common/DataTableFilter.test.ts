import { describe, expect, it } from 'vitest'
import { selectFilterFn } from './DataTableFilter'

// a stand-in row: only getValue is read — typed as the row the filter function takes
const row = (v: unknown) => ({ getValue: () => v }) as unknown as Parameters<typeof selectFilterFn>[0]
const match = (v: unknown, filter: unknown) => selectFilterFn(row(v), 'c', filter, () => {})

describe('selectFilterFn', () => {
  it('matches one code, trim- and case-tolerant (CHAR-padded JDE values)', () => {
    expect(match('F   ', 'f')).toBe(true)
    expect(match('G', 'F')).toBe(false)
  })
  it('matches any of a multi filter’s codes', () => {
    expect(match('B ', ['A', 'b'])).toBe(true)
    expect(match('C', ['A', 'B'])).toBe(false)
    expect(match(null, ['', 'A'])).toBe(false)
  })
  it('an empty filter matches every row and is removed', () => {
    expect(match('X', [])).toBe(true)
    expect(match('X', '')).toBe(true)
    expect(selectFilterFn.autoRemove?.([])).toBe(true)
    expect(selectFilterFn.autoRemove?.(['A'])).toBe(false)
  })
})
