import { describe, expect, it } from 'vitest'
import {
  pendingUpgrades,
  workspaceName,
  applicationPath, availableLines, coverTone, figureLines, mainAction, partLines, pictureUrl, runState, stateTone, stepPicture,
  type AppLine, canImport, compareVersions, importKind, importLines, libraryNew, libraryText, updateOf, versionsOf,
  type Applications, type ImportPlan, type LibraryEntry, type PackageCheck,
} from './applications'

describe('applications added or removed', () => {
  it('says the parts in a fixed order, the jobs last, the empty ones left out', () => {
    expect(partLines({ files: { 'connectors.toml': 2, 'screens.toml': 7, 'menus.toml': 9, 'roles.toml': 0, 'odd.toml': 1 }, jobs: ['a', 'b'], pools: [], shared: [], dependents: [] }))
      .toEqual([{ part: 'screens', n: 7 }, { part: 'menus', n: 9 }, { part: 'connectors', n: 2 }, { part: 'odd', n: 1 }, { part: 'jobs', n: 2 }])
    expect(partLines({ files: {}, jobs: [], pools: [], shared: [], dependents: [] })).toEqual([])
  })
  it('reads a run as the follow window does', () => {
    expect(runState({ run: { state: 'RUNNING' }, logs: '2026-12-02 12:00:01,5 INFO applications run=r1 screens.toml: 7 entities of demo removed\n' }))
      .toEqual({ state: 'running', summary: 'screens.toml: 7 entities of demo removed', error: null })
    expect(runState({ run: { state: 'FAILED', error_message: 'demo cannot be removed' }, logs: '' }))
      .toEqual({ state: 'failed', summary: null, error: 'demo cannot be removed' })
    expect(runState({}).state).toBe('running')
  })
})

describe("an application's card and page", () => {
  const line = (app: string, label: string): AppLine => ({
    app, label, optional: true, removed: false, covered: true, parts: { files: {}, jobs: [], pools: [], shared: [], dependents: [] },
    state: 'ready', catalog: null, figures: {},
  })
  it('says the figures in a fixed order, the empty ones left out, as many as asked', () => {
    const f = { jobs: 3, screens: 12, roles: 0, connectors: 1, pages: 2, odd: 5 }
    expect(figureLines(f)).toEqual([{ key: 'screens', n: 12 }, { key: 'pages', n: 2 }, { key: 'jobs', n: 3 }, { key: 'connectors', n: 1 }])
    expect(figureLines(f, 2)).toEqual([{ key: 'screens', n: 12 }, { key: 'pages', n: 2 }])
    expect(figureLines(undefined)).toEqual([])
  })
  it('gives each state its tag colour and its main action', () => {
    expect([stateTone('installed'), stateTone('ready'), stateTone('unlicensed')]).toEqual(['blue', 'green', 'orange'])
    expect([mainAction('installed'), mainAction('ready'), mainAction('unlicensed')]).toEqual(['open', 'install', 'ask'])
  })
  it('draws the same cover for the same application', () => {
    expect(coverTone('nomafile')).toBe(coverTone('nomafile'))
    expect(['blue', 'purple', 'green', 'orange', 'yellow']).toContain(coverTone('x'))
    expect(new Set(['nomafile', 'nomademo', 'nomasx1', 'nomaubl', 'nomajde', 'nomahub'].map(coverTone)).size).toBeGreaterThan(1)
  })
  it('lists the available applications by name', () => {
    expect(availableLines({ installed: [line('i', 'I')], addable: [line('z', 'Zeta'), line('a', 'Alpha')], shipment: true }).map((l) => l.app)).toEqual(['a', 'z'])
    expect(availableLines(null)).toEqual([])
  })
  it('names the routes, the parts encoded', () => {
    expect(pictureUrl('nomafile', 'a b.png')).toBe('/admin/applications/nomafile/catalog/pictures/a%20b.png')
    expect(applicationPath('nomademo')).toBe('/liberty/applications/nomademo')
  })
  it('steps through the pictures round the ends', () => {
    expect(stepPicture(0, 4, -1)).toBe(3)
    expect(stepPicture(3, 4, 1)).toBe(0)
    expect(stepPicture(1, 4, 1)).toBe(2)
    expect(stepPicture(0, 0, 1)).toBe(0)
  })
})

describe('an application package, checked before its import', () => {
  const file = (over: Partial<Record<string, unknown>> = {}) => ({
    file: 'screens.toml', added: [], refreshed: [], refreshed_forced: [], removed: [], reordered: [], kept_modified: [],
    kept_withdrawn: [], kept_override: [], unchanged: 0, ...over,
  })
  const plan = (over: Partial<ImportPlan> = {}): ImportPlan => ({
    app: 'demo', version: '1.1.0', installed: true, installed_version: '1.0.0', previous: 'package', files: [], jobs: null,
    problems: [], warnings: [], code_changed: [], code_removed: [], needs_trust: false, liberty: '', changes: 0, ...over,
  }) as ImportPlan
  const check = (p: ImportPlan | null, ok = true): PackageCheck => ({
    package: 'x.zip', manifest: { id: 'demo', label: 'Demo', l: {}, version: '1.1.0', author: '', liberty: '', optional: false },
    report: { app: 'demo', version: '1.1.0', ok, problems: ok ? [] : ['no'], warnings: [], plan: p },
  })

  it('says each file in a few numbers, the files without change left out, the jobs last', () => {
    const p = plan({
      files: [file({ added: ['a', 'b'], refreshed: ['c'], reordered: ['m'] }), file({ file: 'menus.toml' }),
        file({ file: 'dashboards.toml', removed: ['d'], kept_modified: ['e'], kept_override: ['f'] })] as ImportPlan['files'],
      jobs: file({ file: 'whatever', refreshed_forced: ['j'] }) as ImportPlan['jobs'],
    })
    expect(importLines(p)).toEqual([
      { part: 'screens', added: 2, updated: 2, removed: 0, kept: 0 },
      { part: 'dashboards', added: 0, updated: 0, removed: 1, kept: 2 },
      { part: 'jobs', added: 0, updated: 1, removed: 0, kept: 0 },
    ])
    expect(importLines(null)).toEqual([])
  })

  it('tells a new application, an upgrade and the same package again', () => {
    expect(importKind(plan({ installed: false }))).toBe('new')
    expect(importKind(plan({ changes: 3 }))).toBe('upgrade')
    expect(importKind(plan({ code_changed: ['x.py'] }))).toBe('upgrade')
    expect(importKind(plan())).toBe('same')
    expect(importKind(plan({ changes: 2, older: true }))).toBe('back')
    expect(importKind(undefined)).toBe('new')
  })

  it('starts an import only without a problem, its code trusted when it brings some', () => {
    expect(canImport(check(plan()), false)).toBe(true)
    expect(canImport(check(plan({ needs_trust: true })), false)).toBe(false)
    expect(canImport(check(plan({ needs_trust: true })), true)).toBe(true)
    expect(canImport(check(plan(), false), true)).toBe(false)
    expect(canImport(check(null), true)).toBe(false)
    expect(canImport(null, true)).toBe(false)
    expect(canImport(check(plan({ older: true })), true)).toBe(false)              // going back: confirmed first
    expect(canImport(check(plan({ older: true })), false, true)).toBe(true)
  })
})

describe('the package library', () => {
  const e = (app: string, version: string, state: LibraryEntry['state'], over: Partial<LibraryEntry> = {}): LibraryEntry => ({
    file: `${app}-${version}.zip`, app, version, label: app.toUpperCase(), l: {}, author: '', liberty: '', requires: [], pitch: '',
    pitch_l: {}, figures: {}, size: 1, at: '', state, installed_version: null, ...over,
  })
  const data = (library: LibraryEntry[]): Applications => ({ installed: [], addable: [], shipment: true, library })

  it('compares versions by their numbers', () => {
    expect(compareVersions('1.10.0', '1.9.2')).toBeGreaterThan(0)
    expect(compareVersions('1.2', '1.2.0')).toBeLessThan(0)
    expect(compareVersions('2.0.0', '2.0.0')).toBe(0)
    expect(compareVersions('', '0.1')).toBeLessThan(0)
  })

  it('offers each new application once, its newest version, by name', () => {
    const d = data([e('zeta', '1.0.0', 'new'), e('alpha', '1.0.0', 'new'), e('alpha', '1.2.0', 'new'), e('beta', '2.0', 'installed')])
    expect(libraryNew(d).map((x) => x.file)).toEqual(['alpha-1.2.0.zip', 'zeta-1.0.0.zip'])
    expect(libraryNew(null)).toEqual([])
  })

  it('says the newest update of an installed application, and lists its versions', () => {
    const d = data([e('demo', '1.1.0', 'newer'), e('demo', '1.3.0', 'newer'), e('demo', '1.0.0', 'installed'), e('demo', '0.9.0', 'older')])
    expect(updateOf(d, 'demo')?.version).toBe('1.3.0')
    expect(updateOf(d, 'other')).toBeNull()
    expect(versionsOf(d, 'demo').map((x) => x.version)).toEqual(['1.3.0', '1.1.0', '1.0.0', '0.9.0'])
  })

  it("names a package in the reader's language", () => {
    const x = e('demo', '1', 'new', { label: 'Demo', l: { fr: 'Démo' }, pitch: 'Sales', pitch_l: { fr: 'Ventes' } })
    expect(libraryText(x, 'fr-FR')).toEqual({ label: 'Démo', pitch: 'Ventes' })
    expect(libraryText(x, 'en')).toEqual({ label: 'Demo', pitch: 'Sales' })
  })
})

describe('a new workspace\'s application name', () => {
  it('takes what the server takes', () => {
    expect(workspaceName(' shop ')).toEqual({ app: 'shop', ok: true })
    for (const bad of ['Shop', '1shop', 'my-shop', '', 'nomaflow']) expect(workspaceName(bad).ok).toBe(false)
  })
})

describe('the upgrades waiting in the library', () => {
  it('takes each installed application\'s newest newer package', () => {
    const e = (app: string, version: string, state: 'newer' | 'installed' | 'new' | 'older') =>
      ({ file: `${app}-${version}.zip`, app, version, state }) as unknown as LibraryEntry
    const data: Applications = { installed: [], addable: [], shipment: true,
      library: [e('nomasx1', '0.1.96', 'newer'), e('nomasx1', '0.1.97', 'newer'), e('nomasx1', '0.1.95', 'installed'),
        e('jdedwards', '0.1.96', 'newer'), e('shop', '1.0', 'new'), e('nomajde', '0.1.90', 'older')] }
    expect(pendingUpgrades(data).map((u) => u.file)).toEqual(['jdedwards-0.1.96.zip', 'nomasx1-0.1.97.zip'])
    expect(pendingUpgrades(null)).toEqual([])
  })
})
