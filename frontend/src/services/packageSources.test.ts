import { describe, expect, it } from 'vitest'
import { compare, sourceOffers, type SourceListing, type SourcePackage } from './packageSources'

const pkg = (app: string, version: string, state: SourcePackage['state'], kept = false): SourcePackage => ({
  app, version, kind: 'zip', path: `apps/${app}-${version}.zip`, repository: 'o/r', label: '', size: 1, state,
  installed_version: null, kept, covered: null,
})

describe('what the package sources offer', () => {
  it('compares versions number by number', () => {
    expect(compare('1.10.0', '1.9.2')).toBeGreaterThan(0)
    expect(compare('0.1.95', '0.1.95')).toBe(0)
    expect(compare('2', '2.0.1')).toBeLessThan(0)
  })

  it('offers the highest version of what is new or newer, not what is kept already', () => {
    const sources: SourceListing[] = [{
      source: 'nomana', kind: 'nomalms', repositories: ['o/r'], error: null, note: null,
      packages: [pkg('nomaubl', '0.1.94', 'installed'), pkg('nomaubl', '0.1.96', 'newer'), pkg('nomaubl', '0.1.95', 'newer'),
        pkg('nomaexch', '0.1.96', 'newer', true), pkg('demo', '1.0.0', 'new'), pkg('old', '0.9', 'older')],
    }]
    expect(sourceOffers(sources).map((o) => `${o.pkg.app}-${o.pkg.version}`)).toEqual(['demo-1.0.0', 'nomaubl-0.1.96'])
    expect(sourceOffers([{ ...sources[0], packages: [] }])).toEqual([])
  })
})
