import { describe, expect, it } from 'vitest'
import { bindsToSearchParams, drillOfUrl } from './drill'

describe('bindsToSearchParams', () => {
  it('keeps the non-empty binds as query-string entries', () => {
    expect(bindsToSearchParams({ USR_ID: '42', EMPTY: '', ROLE: 'ADMIN' }).toString()).toBe('USR_ID=42&ROLE=ADMIN')
    expect(bindsToSearchParams({}).toString()).toBe('')
  })
})

describe('drillOfUrl', () => {
  it('opens a page or a screen of this application in place, its query string as the binds', () => {
    expect(drillOfUrl('/app/nomaubl/invoices?doc=1028&dct=RI&kco=00030&x=')).toEqual(
      { connector: 'nomaubl', query: '', screen: null, page: 'invoices', params: { doc: '1028', dct: 'RI', kco: '00030' } })
    expect(drillOfUrl('/screen/nomaubl/job_runs?JOB_ID=import')).toEqual(
      { connector: 'nomaubl', query: '', screen: 'job_runs', params: { JOB_ID: 'import' } })
  })
  it('leaves any other address as it is', () => {
    for (const url of ['https://example.com/app/a/b', '//evil/app/a/b', '/nomaflow/runs/12', '/explorer/a/b/a/1', '/app/a', '/app/a/b/c'])
      expect(drillOfUrl(url)).toBeNull()
  })
})
