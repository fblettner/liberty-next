import { describe, expect, it } from 'vitest'
import { appOfPath, findMenuItem, jobTarget, leafPath, leafRoute, splitJobTarget } from './menuPath'

describe('menuPath', () => {
  it('routes every leaf kind', () => {
    expect(leafPath({ type: 'dashboard', target: 'nomajde.overview' }, 'nomajde')).toBe('/dashboard/nomajde.overview')
    expect(leafPath({ type: 'job', target: 'nomajde-dictionary-refresh' }, 'nomajde')).toBe('/job/nomajde-dictionary-refresh')
    expect(leafPath({ type: 'page', target: '/explorer' }, 'nomajde')).toBe('/explorer')
    expect(leafPath({ type: 'screen', target: 'f0092' }, 'nomajde')).toBe('/screen/nomajde/f0092')
    expect(leafPath({ type: 'query', target: 'f0092_get', connector: 'jdedwards' }, 'nomajde')).toBe('/sql/jdedwards/f0092_get')
    expect(leafPath({ type: 'endpoint', target: 'ping', connector: 'ais' }, 'nomajde')).toBe('/http/ais/ping')
    expect(leafPath({ target: undefined }, 'nomajde')).toBeNull()
  })
  it('carries a pinned preset in a job leaf', () => {
    const node = { type: 'job' as const, target: 'nomasx1-collect-all', params: { preset: 'Security' } }
    expect(jobTarget(node)).toBe('nomasx1-collect-all::Security')
    expect(leafPath(node, 'nomasx1')).toBe('/job/nomasx1-collect-all%3A%3ASecurity')
    expect(splitJobTarget('nomasx1-collect-all::Security')).toEqual({ jobId: 'nomasx1-collect-all', preset: 'Security' })
    expect(splitJobTarget('nomasx1-roles')).toEqual({ jobId: 'nomasx1-roles', preset: null })
  })
  it('finds an item at any depth, only in the asked app', () => {
    const menus = { nomajde: { app: 'nomajde', label: 'JDE', items: [{ id: 'sec', label: 'Security', items: [{ id: 'users', label: 'Users', type: 'screen' as const, target: 'f0092' }] }] } }
    expect(findMenuItem(menus, 'nomajde', 'users')?.target).toBe('f0092')
    expect(findMenuItem(menus, 'nomajde', 'ghost')).toBeUndefined()
    expect(findMenuItem(menus, 'other', 'users')).toBeUndefined()
  })
})

describe('appOfPath', () => {
  it('opens an entry with its fixed parameters', () => {
    expect(leafRoute({ type: 'screen', target: 'f0005', params: { SY: '01', RT: 'ST' } }, 'nomajde')).toBe('/screen/nomajde/f0005?SY=01&RT=ST')
    expect(leafRoute({ type: 'query', target: 'q', connector: 'c', params: { N: 5, blank: '', none: null, nested: { a: 1 } } }, 'x')).toBe('/sql/c/q?N=5')
    expect(leafRoute({ type: 'endpoint', target: 'e', connector: 'c', params: { A: 'a b' } }, 'x')).toBe('/http/c/e?A=a+b')
    expect(leafRoute({ type: 'screen', target: 'f0005', params: {} }, 'nomajde')).toBe('/screen/nomajde/f0005')
    // an application's page opened on its parts by several entries (``?view=…``); another page keeps its route
    expect(leafRoute({ type: 'page', target: '/app/nomaubl/sync', params: { view: 'jobs' } }, 'nomaubl')).toBe('/app/nomaubl/sync?view=jobs')
    expect(leafRoute({ type: 'page', target: '/nomaflow', params: { view: 'x' } }, 'nomaflow')).toBe('/nomaflow')
    // a job's params are its preset (in its route); a page and a dashboard take none; a folder leads nowhere
    expect(leafRoute({ type: 'job', target: 'collect', params: { preset: 'Security' } }, 'x')).toBe(leafPath({ type: 'job', target: 'collect', params: { preset: 'Security' } }, 'x'))
    expect(leafRoute({ type: 'page', target: '/nomaflow', params: { a: 1 } }, 'x')).toBe('/nomaflow')
    expect(leafRoute({ target: undefined }, 'x')).toBeNull()
  })
  it('reads the app of a page address', () => {
    expect(appOfPath('/screen/nomajde/jde_health')).toBe('nomajde')
    expect(appOfPath('/explorer/nomasx1/security')).toBe('nomasx1')
    expect(appOfPath('/dashboard/nomasx1.auditor')).toBe('nomasx1')
    expect(appOfPath('/sql/jdedwards/f0092_get')).toBe('jdedwards')
    expect(appOfPath('/screen/nomajde%20x/a')).toBe('nomajde x')
  })
  it('null where the address names no app', () => {
    expect(appOfPath('/')).toBeNull()
    expect(appOfPath('/settings/screens')).toBeNull()
    expect(appOfPath('/dashboard/plain')).toBeNull()
    expect(appOfPath('/screen')).toBeNull()
  })
})
