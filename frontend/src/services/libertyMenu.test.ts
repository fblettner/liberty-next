import { describe, expect, it } from 'vitest'
import { ADMIN_PAGES, LIBERTY_APP, LIBERTY_PAGES, isAdminPage, isLibertyApp, libertyIcon, libertyLabel, libertyMenu, libertyMenuFor, libertyPageAllowed, libertyPageOf, settingsRedirect } from './libertyMenu'
import { leafPath } from './menuPath'
import type { MenuNode } from '../types/menus'

const t = (k: string) => k
const leaves = (ns: MenuNode[]): MenuNode[] => ns.flatMap((n) => (n.items ? leaves(n.items) : [n]))

describe('libertyMenu', () => {
  it('opens on the overview, then groups the framework pages under folders, each leaf a route or an action', () => {
    const m = libertyMenu(t)
    expect(m.app).toBe(LIBERTY_APP)
    expect(m.items.map((n) => n.id)).toEqual(['overview', 'applications', 'build', 'data', 'screens', 'logic', 'insight', 'administer', 'operate', 'deploy', 'document'])
    for (const l of leaves(m.items)) expect(l.action ?? (l.type === 'url' ? l.target : leafPath(l, m.app))).toBeTruthy()
    expect(leaves(m.items).filter((l) => l.type === 'url').map((l) => l.target)).toEqual(['/docs', '/redoc'])
  })
  it('lists every Liberty page exactly once, in the menu order', () => {
    const targets = leaves(libertyMenu(t).items).map((l) => l.target)
    expect(targets.filter((x) => x?.startsWith('/liberty/'))).toEqual(LIBERTY_PAGES.map((p) => `/liberty/${p}`))
    for (const p of LIBERTY_PAGES) expect(targets.filter((x) => x === `/liberty/${p}`)).toHaveLength(1)
    expect(targets).toEqual(expect.arrayContaining(['/developer', '/monitoring', '/nomaflow']))
  })
  it('is a developer\'s without Administer, a superuser\'s whole, nobody else\'s', () => {
    const ids = (m: ReturnType<typeof libertyMenuFor>) => m?.items.map((n) => n.id)
    const dev = libertyMenuFor({ is_superuser: false, permissions: ['liberty:develop', 'nomaflow:edit'] }, t)
    expect(ids(dev)).toEqual(['overview', 'applications', 'build', 'data', 'screens', 'logic', 'insight', 'operate', 'deploy', 'document'])
    const devTargets = leaves(dev!.items).map((l) => l.target)
    for (const p of ADMIN_PAGES) expect(devTargets).not.toContain(`/liberty/${p}`)
    expect(devTargets).toEqual(expect.arrayContaining(['/liberty/studio', '/liberty/connectors', '/liberty/package', '/monitoring', '/nomaflow']))
    expect(ids(libertyMenuFor({ is_superuser: true, permissions: [] }, t))).toContain('administer')
    // no Liberty Next for anybody else — a role's `*` included, a deny on it winning
    expect(libertyMenuFor({ is_superuser: false, permissions: ['nomaflow:edit', 'tests:edit', 'ai:chat'] }, t)).toBeNull()
    expect(libertyMenuFor({ is_superuser: false, permissions: ['*'] }, t)).toBeNull()
    expect(libertyMenuFor({ is_superuser: false, permissions: ['liberty:develop', '!liberty:develop'] }, t)).toBeNull()
    expect(libertyMenuFor(null, t)).toBeNull()
    expect(ADMIN_PAGES.every(isAdminPage) && !isAdminPage('screens')).toBe(true)
  })
  it('names a tab and its icon from its route', () => {
    const m = libertyMenu(t)
    expect(libertyLabel(m, '/liberty/reports')).toBe('docReports.title')
    expect(libertyIcon(m, '/liberty/integrity')).toBe('shieldcheck')
    expect(libertyLabel(m, '/nowhere')).toBeUndefined()
    expect(isLibertyApp('@liberty')).toBe(true)
    expect(isLibertyApp('nomasx1')).toBe(false)
  })
  it('reads a page from a path', () => {
    expect(libertyPageOf('/liberty/screens')).toBe('screens')
    expect(libertyPageOf('/liberty/new-application')).toBe('new-application')
    expect(libertyPageOf('/liberty/nope')).toBeNull()
    expect(libertyPageOf('/liberty/screens/x')).toBeNull()
  })
  it('redirects the former Settings tabs, keeping their parameters', () => {
    expect(settingsRedirect('?tab=screens&app=nomasx1&screen=users')).toBe('/liberty/screens?app=nomasx1&screen=users')
    expect(settingsRedirect('?tab=reports')).toBe('/liberty/report-templates')
    expect(settingsRedirect('?tab=releasenotes')).toBe('/liberty/release-notes')
    expect(settingsRedirect('')).toBe('/liberty/connectors')
    expect(settingsRedirect('?tab=bogus')).toBe('/liberty/connectors')
  })
})

describe('libertyPageAllowed', () => {
  const who = (permissions: string[], is_superuser = false) => ({ is_superuser, permissions })
  it('opens the tests and their results to whoever holds a tests right, the rest to a developer, Administer to a superuser', () => {
    const reader = who(['tests:view'])
    expect(libertyPageAllowed('test-results', reader)).toBe(true)
    expect(libertyPageAllowed('tests', reader)).toBe(true)
    expect(libertyPageAllowed('tests', who(['tests:edit']))).toBe(true)
    expect(libertyPageAllowed('screens', reader)).toBe(false)
    expect(libertyPageAllowed('test-results', who([]))).toBe(false)
    const developer = who(['liberty:develop'])
    expect(libertyPageAllowed('tests', developer) && libertyPageAllowed('screens', developer)).toBe(true)
    expect(libertyPageAllowed('access', developer)).toBe(false)
    expect(libertyPageAllowed('access', who([], true))).toBe(true)
  })
})
