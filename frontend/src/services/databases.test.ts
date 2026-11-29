import { describe, expect, it } from 'vitest'
import { bytes, findingsFor, findingValues, moment, warningsIn, type Finding } from './databases'

const findings: Finding[] = [
  { level: 'warn', area: 'maintenance', code: 'vacuum_behind', database: 'nomasx1' },
  { level: 'ok', area: 'databases', code: 'database_ok', database: 'liberty' },
  { level: 'warn', area: 'jobs', code: 'job_failed', job: 'Collect everything', job_fr: 'Tout collecter', n: 2 },
  { level: 'info', area: 'size', code: 'growth', database: 'nomajde', pct: 62, before: 1073741824, now: 1739461754 },
]

describe('databases', () => {
  it('shows each tab its findings', () => {
    expect(findingsFor(findings, 'overview').map((f) => f.code)).toEqual(['vacuum_behind', 'database_ok', 'growth'])
    expect(findingsFor(findings, 'tables').map((f) => f.code)).toEqual(['vacuum_behind'])        // no "nothing to flag" there
    expect(findingsFor(findings, 'jobs').map((f) => f.code)).toEqual(['job_failed'])
    expect([warningsIn(findings, 'overview'), warningsIn(findings, 'jobs')]).toEqual([1, 1])
  })

  it('writes sizes and figures in the reader\'s language', () => {
    expect(bytes(1610612736, 'en')).toBe('1.5 GB')
    expect(bytes(1610612736, 'fr')).toBe('1,5 Go')
    expect(bytes(512, 'en')).toBe('512 B')
    expect(bytes(null, 'en')).toBe('')
    const growth = findingValues(findings[3], 'fr')
    expect([growth.before, growth.now, growth.pct]).toEqual(['1,0 Go', '1,6 Go', '62'])
    expect(findingValues(findings[2], 'fr').job).toBe('Tout collecter')
    expect(findingValues(findings[2], 'en').job).toBe('Collect everything')
    expect(moment('2026-11-29T11:46:20.037+00:00')).toBe('2026-11-29 11:46')
    expect(moment(null)).toBe('—')
  })
})
