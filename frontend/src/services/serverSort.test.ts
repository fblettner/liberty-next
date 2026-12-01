import { describe, expect, it } from 'vitest'
import { heldMore, pagedBy, screenInputs, sortBinds, sqlInputs } from './serverSort'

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

describe('screenInputs', () => {
  it('leaves out the reader\'s language, which the server gives', () => {
    expect(screenInputs({ params: [{ name: 'SET_ID' }, { name: 'LIBERTY_LANG' }] }).map((p) => p.name)).toEqual(['SET_ID'])
  })

  const params = ['MAX', 'SORT', 'DIR', 'KCO', 'KCO__op', 'DOC', 'ALONE__op'].map((name) => ({ name }))
  it('leaves out what the screen fills by itself', () => {
    expect(screenInputs({ params, limit_param: 'max', sort_param: 'SORT', sort_dir_param: 'DIR', filter_op_suffix: '__op' }).map((p) => p.name))
      .toEqual(['KCO', 'DOC', 'ALONE__op'])   // an operator parameter without its value parameter is an input like another
  })
  it('keeps everything for an endpoint that says nothing', () => {
    expect(screenInputs({ params }).length).toBe(7)
  })
})

describe('pagedBy', () => {
  it('is true when a paging server holds more than one page', () => {
    expect(pagedBy({ server_pages: true, available: 48000, page_size: 500 })).toBe(true)
    expect(pagedBy({ server_pages: true, available: 300, page_size: 500 })).toBe(false)      // everything is in hand
    expect(pagedBy({ server_pages: false, available: 48000, page_size: 500 })).toBe(false)
    expect(pagedBy({ server_pages: true, available: null, page_size: 500 })).toBe(false)
    expect(pagedBy(null)).toBe(false)
  })
})

describe('sqlInputs', () => {
  it('leaves out the binds the server sets — the environment picked and the language — whatever their case', () => {
    const q = { name: 'health', params: [{ name: 'LIBERTY_POOL' }, { name: 'SERVER' }], bind_params: ['LIBERTY_POOL', 'SERVER', 'liberty_lang', 'ENV'] }
    const shown = sqlInputs(q)
    expect(shown.params.map((p) => p.name)).toEqual(['SERVER'])
    expect(shown.bind_params).toEqual(['SERVER', 'ENV'])
    expect(shown.name).toBe('health')
  })
  it('keeps a query without them as it is', () => {
    expect(sqlInputs({ params: [{ name: 'A' }], bind_params: ['A', 'B'] })).toEqual({ params: [{ name: 'A' }], bind_params: ['A', 'B'] })
  })
})
