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

describe('a write forgets the lists of its connector', () => {
  it('reads a list again after a write through its connector, not after one through another', async () => {
    const { vi } = await import('vitest')
    const client = await import('../api/client')
    const answers = [['NMB'], ['NMB', 'ROOL']]
    const get = vi.spyOn(client.api, 'get').mockImplementation(async () =>
      ({ columns: [{ name: 'APP_CODE' }, { name: 'APP_NAME' }], rows: (answers.shift() ?? []).map((c) => ({ APP_CODE: c, APP_NAME: c })) }) as never)
    const { loadLookup, forgetListsOf } = await import('./lookups')
    const spec = { connector: 'nomaexch', query: 'lookup_apps', value: 'APP_CODE', label: 'APP_NAME' }
    expect([...(await loadLookup(spec)).map.keys()]).toEqual(['NMB'])
    forgetListsOf('nomajde')                       // another connector written: the list is kept
    expect([...(await loadLookup(spec)).map.keys()]).toEqual(['NMB'])
    forgetListsOf('nomaexch')                      // a record added on one of its screens: read again
    expect([...(await loadLookup(spec)).map.keys()]).toEqual(['NMB', 'ROOL'])
    expect(get).toHaveBeenCalledTimes(2)
    get.mockRestore()
  })

  it('knows which paths write through a connector', async () => {
    const { sqlWriteConnector } = await import('../api/client')
    expect(sqlWriteConnector('/api/sql/nomaexch/apps_post?_screen=apps&_app=nomaexch')).toBe('nomaexch')
    expect(sqlWriteConnector('/api/sql/my%20conn/q')).toBe('my conn')
    expect(sqlWriteConnector('/api/sql/nomaexch/_import')).toBeNull()
    expect(sqlWriteConnector('/api/http/nomaubl/invoices')).toBeNull()
  })
})
