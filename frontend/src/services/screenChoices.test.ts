import { describe, expect, it } from 'vitest'
import { applyChoices, choicesOf } from './screenChoices'

const PERIODS = ['UPDATED', 'ISSUE_DATE']
const TODAY = new Date(2026, 11, 1)

describe('choicesOf', () => {
  it('keeps a preset as the preset, a calendar pick with its dates', () => {
    const filters = { ISSUE_DATE: { op: 'period', val: '2026-11-02', to: '2026-12-01', preset: 'last30' as const }, KCO: { op: 'equals', val: '00020' }, EMPTY: { op: 'contains', val: '' } }
    expect(choicesOf(filters, { DIRECTION: 'R', MAX: '5' }, PERIODS, { params: ['DIRECTION'] })).toEqual({
      period: { basis: 'ISSUE_DATE', preset: 'last30' }, filters: { KCO: { op: 'equals', val: '00020' } }, params: { DIRECTION: 'R' } })
    expect(choicesOf({ UPDATED: { op: 'period', val: '2026-09-01', to: '2026-09-30', preset: 'custom' } }, {}, PERIODS, { params: [] }).period)
      .toEqual({ basis: 'UPDATED', preset: 'custom', from: '2026-09-01', to: '2026-09-30' })
  })
  it('says every date explicitly, on the date picked', () => {
    expect(choicesOf({}, {}, PERIODS, { params: [], basis: 'ISSUE_DATE' }).period).toEqual({ basis: 'ISSUE_DATE', preset: 'all' })
  })
  it('keeps only the columns asked for', () => {
    const filters = { KCO: { op: 'equals', val: '00020' }, DOC: { op: 'contains', val: '80' } }
    expect(choicesOf(filters, {}, [], { columns: ['KCO'], params: [] })).toEqual({ filters: { KCO: { op: 'equals', val: '00020' } } })
  })
})

describe('applyChoices', () => {
  const base = { UPDATED: { op: 'period', val: '2026-11-02', to: '2026-12-01', preset: 'last30' as const }, DOC: { op: 'contains', val: '80' } }
  it('works a preset out as of today and moves the period to its date', () => {
    const out = applyChoices({ period: { basis: 'ISSUE_DATE', preset: 'thisMonth' }, params: { DIRECTION: 'R' } }, base, { DIRECTION: 'I', X: '1' }, PERIODS, { today: TODAY })
    expect(out.filters.UPDATED).toBeUndefined()
    expect(out.filters.ISSUE_DATE).toMatchObject({ op: 'period', val: '2026-12-01', preset: 'thisMonth' })
    expect(out.filters.DOC).toEqual({ op: 'contains', val: '80' })           // what was not kept stays
    expect(out.params).toEqual({ DIRECTION: 'R', X: '1' })
  })
  it('every date clears the period', () => {
    expect(applyChoices({ period: { basis: 'UPDATED', preset: 'all' } }, base, {}, PERIODS).filters.UPDATED).toBeUndefined()
  })
  it('a saved view replaces the filters', () => {
    const out = applyChoices({ period: { basis: 'UPDATED', preset: 'custom', from: '2026-09-01', to: '2026-09-30' }, filters: { KCO: { op: 'equals', val: '00020' } } }, base, {}, PERIODS, { replace: true })
    expect(Object.keys(out.filters).sort()).toEqual(['KCO', 'UPDATED'])
    expect(out.filters.UPDATED).toEqual({ op: 'period', val: '2026-09-01', to: '2026-09-30', preset: 'custom' })
  })
  it('nothing kept changes nothing', () => {
    expect(applyChoices(null, base, { A: '1' }, PERIODS)).toEqual({ filters: base, params: { A: '1' } })
  })
})
