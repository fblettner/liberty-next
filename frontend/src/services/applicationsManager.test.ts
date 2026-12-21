import { describe, expect, it } from 'vitest'
import { initials, managerLines } from './applicationsManager'
import type { AppLine, Applications, LibraryEntry } from './applications'
import type { SourceListing } from './packageSources'

const lib = (app: string, version: string, state: LibraryEntry['state'], installed: string | null = null): LibraryEntry =>
  ({ file: `${app}-${version}.zip`, app, version, label: app, l: {}, author: '', liberty: '', requires: [], pitch: `${app}.`,
    pitch_l: {}, figures: {}, size: 1, at: '', state, installed_version: installed }) as LibraryEntry
const line = (app: string): AppLine => ({ app, label: app.toUpperCase(), optional: false, removed: false, covered: true,
  parts: { app, files: {}, jobs: [], pools: [], shared: [], dependents: [] } as never, state: 'installed', catalog: null, figures: {} })

describe('the applications of the page', () => {
  it('groups them: an upgrade waiting, up to date, available to install', () => {
    const data: Applications = {
      installed: [line('nomasx1'), line('nomaubl')], addable: [{ ...line('nomademo'), state: 'ready' }], shipment: true,
      library: [lib('nomasx1', '0.1.95', 'newer', '0.1.94'), lib('nomasx1', '0.1.94', 'installed', '0.1.94'),
        lib('nomaubl', '0.1.95', 'installed', '0.1.95'), lib('jdedwards', '0.1.94', 'installed', '0.1.94'),
        lib('shop', '1.0.0', 'new')],
    }
    const sources: SourceListing[] = [{ source: 'nomana', kind: 'nomalms', repositories: ['o/r'], error: null, note: null, packages: [
      { app: 'nomasx1', version: '0.1.96', kind: 'zip', path: 'apps/nomasx1-0.1.96.zip', repository: 'o/r', label: '', size: 1,
        state: 'newer', installed_version: '0.1.94', kept: false, covered: true },
      { app: 'jdedwards', version: '0.1.94', kind: 'zip', path: 'apps/jdedwards-0.1.94.zip', repository: 'o/r', label: '', size: 1,
        state: 'installed', installed_version: '0.1.94', kept: true, covered: null }]}]
    const got = managerLines(data, sources, 'en')
    expect(got.map((l) => `${l.group}:${l.app}`)).toEqual([
      'upgrade:nomasx1', 'current:jdedwards', 'current:nomaubl', 'available:nomademo', 'available:shop'])
    const sx1 = got[0]
    expect(sx1.installed).toBe('0.1.94')
    expect(sx1.offer).toMatchObject({ from: 'source', version: '0.1.96', source: 'nomana' })    // the highest on offer
    expect(got.find((l) => l.app === 'shop')?.offer).toMatchObject({ from: 'library', file: 'shop-1.0.0.zip' })
    expect(got.find((l) => l.app === 'nomademo')?.offer).toMatchObject({ from: 'delivery' })
    expect(managerLines(null, null, 'en')).toEqual([])
  })

  it('names an application by two letters', () => {
    expect(initials('NomaSX1')).toBe('SX')
    expect(initials('JD Edwards — common')).toBe('JE')
    expect(initials('Shop')).toBe('SH')
  })
})

describe('the installed version', () => {
  it('is the one the installation says when no package says it (a development checkout)', () => {
    const data: Applications = { installed: [{ ...line('nomajde'), version: '0.1.95' }], addable: [], shipment: false, library: [] }
    expect(managerLines(data, [], 'en')).toMatchObject([{ app: 'nomajde', group: 'current', installed: '0.1.95', offer: null }])
  })
})
