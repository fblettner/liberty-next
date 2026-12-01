import { describe, expect, it } from 'vitest'
import { linkedBound, monthBounds, periodColumns, periodState, withPeriod } from './screenPeriod'

const COLS = ['CREATED', 'DOCUMENT_DATE']

describe('periodColumns', () => {
  it('keeps the named columns that are filters, in the screen\'s order', () => {
    const cols = [{ name: 'DOC' }, { name: 'document_date' }, { name: 'CREATED' }]
    expect(periodColumns(['CREATED', 'DOCUMENT_DATE', 'GONE'], cols).map((c) => c.name)).toEqual(['CREATED', 'document_date'])
    expect(periodColumns(undefined, cols)).toEqual([])
  })
})

describe('periodState', () => {
  it('is every date on the first column when no period is set', () => {
    expect(periodState(COLS, {})).toEqual({ basis: 'CREATED', preset: 'all', range: { dateFrom: '', dateTo: '' } })
    expect(periodState(COLS, {}, 'DOCUMENT_DATE').basis).toBe('DOCUMENT_DATE')     // the date picked, kept while there is no period
  })
  it('reads the period from the column that carries it', () => {
    const f = { DOCUMENT_DATE: { op: 'period', val: '2026-09-01', to: '2026-09-30', preset: 'lastMonth' as const } }
    expect(periodState(COLS, f)).toEqual({ basis: 'DOCUMENT_DATE', preset: 'lastMonth', range: { dateFrom: '2026-09-01', dateTo: '2026-09-30' } })
  })
  it('shows a single date handed by a drill as that day', () => {
    expect(periodState(COLS, { CREATED: { op: 'equals', val: '2026-11-30' } })).toEqual({ basis: 'CREATED', preset: 'custom', range: { dateFrom: '2026-11-30', dateTo: '2026-11-30' } })
  })
})

describe('withPeriod', () => {
  const other = { KCO: { op: 'equals', val: '00020' } }
  it('puts the period on one column and takes it off the others', () => {
    const f = { ...other, CREATED: { op: 'period', val: '2026-11-01', to: '2026-11-30', preset: 'custom' as const } }
    expect(withPeriod(f, COLS, 'DOCUMENT_DATE', 'custom', { dateFrom: '2026-09-01', dateTo: '2026-09-30' })).toEqual({
      ...other, DOCUMENT_DATE: { op: 'period', val: '2026-09-01', to: '2026-09-30', preset: 'custom' } })
  })
  it('every date removes the period', () => {
    const f = { ...other, CREATED: { op: 'period', val: '2026-11-01', to: '2026-11-30' } }
    expect(withPeriod(f, COLS, 'CREATED', 'all', { dateFrom: '', dateTo: '' })).toEqual(other)
  })
})

describe('linkedBound', () => {
  it('reads a period bound a link gives on a date column', () => {
    expect(linkedBound('UPDATED_from', ['UPDATED', 'ISSUE_DATE'])).toEqual({ column: 'UPDATED', end: 'from' })
    expect(linkedBound('issue_date_TO', ['UPDATED', 'ISSUE_DATE'])).toEqual({ column: 'ISSUE_DATE', end: 'to' })
    expect(linkedBound('KCO_from', ['UPDATED'])).toBeNull()
    expect(linkedBound('STATUS', ['UPDATED'])).toBeNull()
  })
})

describe('monthBounds', () => {
  it('gives a month\'s first and last day', () => {
    expect(monthBounds('2026-02')).toEqual({ from: '2026-02-01', to: '2026-02-28' })
    expect(monthBounds('2024-02')).toEqual({ from: '2024-02-01', to: '2024-02-29' })
    expect(monthBounds('2026-04')?.to).toBe('2026-04-30')
    expect(monthBounds('2026-13')).toBeNull()
    expect(monthBounds('April')).toBeNull()
  })
})
