import { describe, expect, it } from 'vitest'
import { eligible, rowKey, selectionContext } from './selection'

const ROWS = [{ DOC: '8001', DCT: 'RM', KCO: '00020 ', CAN_RESEND: 'Y', STATUS: 9905 }, { DOC: '8', DCT: 'V', KCO: '00008', CAN_RESEND: '', STATUS: 9904 }]

describe('rowKey', () => {
  it('is the key columns\' values, trimmed', () => {
    expect(rowKey(ROWS[0], ['doc', 'DCT', 'KCO'])).toBe(['8001', 'RM', '00020'].join('\u0001'))
  })
})

describe('eligible', () => {
  it('keeps the rows every condition holds on', () => {
    expect(eligible(ROWS, [{ field: 'CAN_RESEND', value: 'Y' }]).map((r) => r.DOC)).toEqual(['8001'])
    expect(eligible(ROWS, [{ field: 'status', value: ['9904', '9907'] }]).map((r) => r.DOC)).toEqual(['8'])
    expect(eligible(ROWS, undefined)).toHaveLength(2)
  })
})

describe('selectionContext', () => {
  it('gives the rows, their count and their keys as JSON', () => {
    const { SELECTION } = selectionContext(ROWS, ['DOC', 'DCT'])
    expect(SELECTION.count).toBe(2)
    expect(JSON.parse(SELECTION.keys)).toEqual([{ DOC: '8001', DCT: 'RM' }, { DOC: '8', DCT: 'V' }])
    expect(SELECTION.rows).toBe(ROWS)
  })
})
