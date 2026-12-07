import { describe, expect, it } from 'vitest'
import { datedParams, datesKnown, datesSentAsGiven } from './apiDates'

const params = [{ name: 'TRDJ', type: 'date' as const }, { name: 'VR01' }, { name: 'DRQJ', type: 'date' as const }, { name: '', type: 'date' as const }]

describe('apiDates', () => {
  it('lists the date variables', () => {
    expect(datedParams(params)).toEqual(['TRDJ', 'DRQJ'])
    expect(datedParams(undefined)).toEqual([])
  })

  it('knows the format when written or detected', () => {
    expect(datesKnown({ date_format: 'MM/dd/yyyy' })).toBe(true)
    expect(datesKnown({ date_format_from: 'nomajde.ais_steps:j_date_format' })).toBe(true)
    expect(datesKnown({ date_format: '  ', date_format_from: null })).toBe(false)
    expect(datesKnown(undefined)).toBe(false)
  })

  it('warns only for dates sent as given', () => {
    expect(datesSentAsGiven({}, params)).toEqual(['TRDJ', 'DRQJ'])
    expect(datesSentAsGiven({ date_format: 'dd/MM/yyyy' }, params)).toEqual([])
    expect(datesSentAsGiven({ date_format_from: 'm:f' }, params)).toEqual([])
    expect(datesSentAsGiven({}, [{ name: 'VR01' }])).toEqual([])
  })
})
