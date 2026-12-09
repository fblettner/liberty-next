import { describe, expect, it } from 'vitest'
import { endpointParams, formatPairs, pairValue, parsePairs, serviceParams, setPair } from './pairs'

describe('pairs', () => {
  it('reads name = value lines; the first = separates', () => {
    expect(parsePairs('TABLE = F0004\n\n MAX=5 \nCOND = [{"a": "b=c"}]')).toEqual([
      { name: 'TABLE', value: 'F0004' }, { name: 'MAX', value: '5' }, { name: 'COND', value: '[{"a": "b=c"}]' }])
    expect(parsePairs('')).toEqual([])
    expect(parsePairs(null)).toEqual([])
    expect(parsePairs('KEPT = ')).toEqual([{ name: 'KEPT', value: '' }])
  })
  it('gives up on a line that is not a pair', () => {
    expect(parsePairs('TABLE = F0004\njust words')).toBeNull()
    expect(parsePairs('= no name')).toBeNull()
  })
  it('writes them back, a pair without a name left out', () => {
    const text = 'TABLE = F0004\nMAX = 5'
    expect(formatPairs(parsePairs(text)!)).toBe(text)
    expect(formatPairs([{ name: ' A ', value: ' 1 ' }, { name: '', value: 'x' }])).toBe('A = 1')
  })
  it('sets, adds and removes one value, whatever the case of the name', () => {
    const pairs = parsePairs('AN8 = 1\nAT1 = C')!
    expect(formatPairs(setPair(pairs, 'an8', '9999'))).toBe('AN8 = 9999\nAT1 = C')
    expect(formatPairs(setPair(pairs, 'MAX', '5'))).toBe('AN8 = 1\nAT1 = C\nMAX = 5')
    expect(formatPairs(setPair(pairs, 'AT1', ' '))).toBe('AN8 = 1')
    expect(formatPairs(setPair(pairs, 'NOPE', ''))).toBe('AN8 = 1\nAT1 = C')
    expect(pairValue(pairs, 'at1')).toBe('C')
    expect(pairValue(pairs, 'MAX')).toBe('')
  })
})

describe('endpointParams', () => {
  const connectors = [
    { name: 'nomaubl_db', endpoints: [] },
    { name: 'ais_connection', endpoints: [{ name: 'jde_invoice_entry', params: [{ name: 'AN8' }, { name: 'MCU' }] }] },
    { name: 'studio', endpoints: [{ name: 'describe', params: [{ name: 'KY' }] }] },
  ]
  it("reads the screen connector's endpoint, or another connector's written connector.endpoint", () => {
    expect(endpointParams(connectors, 'studio', 'describe')).toEqual([{ name: 'KY' }])
    expect(endpointParams(connectors, 'nomaubl_db', 'ais_connection.jde_invoice_entry')).toEqual([{ name: 'AN8' }, { name: 'MCU' }])
    expect(endpointParams(connectors, 'nomaubl_db', 'ais_connection.nope')).toBeNull()
    expect(endpointParams(connectors, 'studio', '')).toBeNull()
  })
})

describe('serviceParams', () => {
  it("gives the inputs of the Service a field names, as a pairs column's parameters", () => {
    const services = { jde_invoice_entry: { params: [{ name: 'MCU', label: 'Business unit', description: 'Where it is posted', required: true }, { name: 'RMK', default: '-' }] } }
    expect(serviceParams(services, 'jde_invoice_entry')).toEqual([
      { name: 'MCU', label: 'Business unit', default: null, help: 'Where it is posted', required: true },
      { name: 'RMK', label: null, default: '-', help: null, required: false },
    ])
    expect(serviceParams(services, 'nope')).toBeNull()
    // a list input: what it runs over, then one field per field of its rows
    const rows = { jde: { params: [{ name: 'PAY_ITEMS', label: 'Pay items', fields: ['AG', 'RMK'] }] } }
    expect(serviceParams(rows, 'jde')!.map((p) => [p.name, p.label])).toEqual([['PAY_ITEMS', 'Pay items'], ['PAY_ITEMS.AG', 'Pay items · AG'], ['PAY_ITEMS.RMK', 'Pay items · RMK']])
    expect(serviceParams(null, 'jde_invoice_entry')).toBeNull()
  })
})
