import { describe, expect, it } from 'vitest'
import {
  applicationPath, availableLines, coverTone, figureLines, mainAction, partLines, pictureUrl, runState, stateTone, stepPicture,
  type AppLine,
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
