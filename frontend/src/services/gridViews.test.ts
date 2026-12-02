import { describe, expect, it } from 'vitest'
import { paramsToSet, sharedToGridView } from './gridViews'

describe('sharedToGridView', () => {
  const all = ['aban8', 'abalph', 'abat1', 'abat1__lookup', 'abmcu', 'abtaxc', 'abtaxc__enum']
  it('keeps a lookup / enum column\'s label right after its code', () => {
    const v = sharedToGridView({ name: 'Default', columns: ['ABAN8', 'ABAT1', 'ABTAXC'] }, all)
    expect(v.order).toEqual(['aban8', 'abat1', 'abat1__lookup', 'abtaxc', 'abtaxc__enum'])
    expect(v.visibility).toMatchObject({ abat1__lookup: true, abtaxc__enum: true, abalph: false, abmcu: false })
  })
  it('lets the view place (or leave out) the label itself', () => {
    const v = sharedToGridView({ name: 'Codes', columns: ['abat1__lookup', 'aban8', 'abat1'] }, all)
    expect(v.order).toEqual(['abat1__lookup', 'aban8', 'abat1'])
  })
})

describe('a view that sets the read\'s parameters', () => {
  it('hands them to the grid\'s owner, a grouping beside', () => {
    const v = sharedToGridView({ name: 'By invoice', grouping: ['INVOICE'], params: { WHOLE: 'true' } }, ['invoice', 'doc'])
    expect(v.grouping).toEqual(['invoice'])
    expect(v.extra).toEqual({ params: { WHOLE: 'true' } })
    expect(sharedToGridView({ name: 'Events' }, ['doc']).extra).toBeUndefined()
  })
  it('reads again only for a value that changes (blank = absent)', () => {
    expect(paramsToSet({}, { WHOLE: '' })).toEqual({})
    expect(paramsToSet({ WHOLE: 'true' }, { WHOLE: '' })).toEqual({ WHOLE: '' })
    expect(paramsToSet({ LOG_VIEW: 'flat' }, { LOG_VIEW: 'flat' })).toEqual({})
    expect(paramsToSet({ A: '1' }, null)).toEqual({})
  })
})
