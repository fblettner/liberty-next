import { describe, expect, it } from 'vitest'
import { lookupOptions, type LookupData } from './lookups'

const data: LookupData = {
  map: new Map(),
  rows: [
    { ID: '58DE-0001', NAME: 'Daily processing', MENU: 'G01' },
    { ID: '58DE-0002', NAME: 'Periodic processing', MENU: 'G02' },
  ],
  vKey: 'ID', lKey: 'NAME', byColLower: new Map([['id', 'ID'], ['name', 'NAME'], ['menu', 'MENU']]),
}

describe('lookupOptions', () => {
  it('shows the code beside the label', () => {
    expect(lookupOptions(data, undefined, ['MENU'])[0]).toEqual({ value: '58DE-0001', label: 'Daily processing', mono: '58DE-0001', cells: ['G01'] })
  })

  it('leaves the code out when the lookup hides its value, and still saves it', () => {
    const options = lookupOptions(data, undefined, ['MENU'], true)
    expect(options.map((o) => o.mono)).toEqual(['', ''])
    expect(options[1]).toMatchObject({ value: '58DE-0002', label: 'Periodic processing', cells: ['G02'] })
  })
})

describe('paramRowFilters', () => {
  it('narrows on the parameters that are columns of the result, and only those', async () => {
    const { paramRowFilters } = await import('./lookups')
    const cols = new Map([['drsy', 'DRSY'], ['drrt', 'DRRT'], ['code', 'code']])
    expect(paramRowFilters({ SY: '01', DRSY: ' 01 ', drrt: 'ST', EMPTY: '' }, cols)).toEqual([['DRSY', '01'], ['DRRT', 'ST']])
    // a value list named by a parameter the rows do not carry: nothing to narrow, every row is kept
    expect(paramRowFilters({ NAME: 'list-dct' }, new Map([['code', 'code'], ['label', 'label']]))).toEqual([])
    expect(paramRowFilters(undefined, cols)).toEqual([])
  })
})

describe('cacheKeyOf', () => {
  it('keeps a list apart per environment and per language', async () => {
    const { cacheKeyOf } = await import('./lookups')
    const spec = { connector: 'nomaubl', query: 'statuses', value: 'code', label: 'label' }
    // the statuses of one NomaUBL instance never serve another one opened in the same session
    expect(cacheKeyOf(spec, 'fr', 'nomaubl_bcs')).not.toBe(cacheKeyOf(spec, 'fr', 'nomaubl_ugi'))
    expect(cacheKeyOf(spec, 'fr', 'nomaubl_bcs')).not.toBe(cacheKeyOf(spec, 'en', 'nomaubl_bcs'))
    expect(cacheKeyOf(spec, 'fr', null)).toBe(cacheKeyOf(spec, 'fr', ''))
  })
})
