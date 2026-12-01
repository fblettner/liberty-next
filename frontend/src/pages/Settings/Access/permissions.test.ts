// The role editor's model: menu forest, the backend's glob matcher, and the round trip between
// permission strings and the tree's states (follows its folder / read / read and change / hidden).
import { describe, expect, it } from 'vitest'
import { asWritten, buildMenuForest, buildPermissions, hasPermission, isDenied, leafVisible, nodeEffects, parsePermissions, segmentMatch } from './permissions'

const menus = {
  nomasx1: { items: [
    { id: 'security', label: 'Security' },
    { id: 'users', parent: 'security', label: 'Users', type: 'screen', target: 'users' },
    { id: 'roles', parent: 'security', label: 'Roles', type: 'query', target: 'security_roles_get' },
    { id: 'board', label: 'Board', type: 'dashboard', target: 'nomasx1.employees' },
    { id: 'help', label: 'Help', type: 'page', target: '/help' },
  ] },
  nomajde: { items: [
    { id: 'ais', label: 'AIS', type: 'endpoint', connector: 'ais_connection', target: 'report' },
  ] },
}
const screens = { nomasx1: [{ id: 'users', connector: 'nomasx1', read_query: 'security_users_get' }] }
const forest = buildMenuForest(menus, screens)

describe('buildMenuForest', () => {
  it('nests children under their parent and resolves every leaf target like the backend', () => {
    expect(forest.nomasx1.map((n) => n.id)).toEqual(['security', 'board', 'help'])
    const sec = forest.nomasx1[0]
    expect(sec.children.map((n) => n.id)).toEqual(['users', 'roles'])
    expect(sec.children[0].targetPerm).toBe('sql:nomasx1:security_users_get')     // screen → its read query
    expect(sec.children[1].targetPerm).toBe('sql:nomasx1:security_roles_get')
    expect(forest.nomasx1[1].targetPerm).toBe('dashboard:nomasx1.employees')
    expect(forest.nomasx1[2].targetPerm).toBeNull()
    expect(forest.nomajde[0].targetPerm).toBe('api:ais_connection:report')
  })
})

describe('segmentMatch / hasPermission', () => {
  it('mirrors Principal.has_permission: trailing * covers the rest, deny wins', () => {
    expect(segmentMatch('sql:*', 'sql:a:b')).toBe(true)
    expect(segmentMatch('sql:*:b', 'sql:a:b')).toBe(true)
    expect(segmentMatch('sql:a', 'sql:a:b')).toBe(false)
    expect(segmentMatch('*', 'anything:at:all')).toBe(true)
    expect(hasPermission(['*', '!sql:a:*'], 'sql:a:b')).toBe(false)
    expect(hasPermission(['sql:a:*'], 'sql:a:b')).toBe(true)
    expect(isDenied(['!menu:x:y'], 'menu:x:y')).toBe(true)
  })
})

describe('parsePermissions / buildPermissions', () => {
  it('reads a chip-era role (menu + target per leaf) as explicit leaf states', () => {
    const m = parsePermissions(['menu:nomasx1:users', 'sql:nomasx1:security_users_get', 'ai:chat'], forest)
    expect(m.full).toBe(false)
    expect(m.states).toEqual({ 'menu:nomasx1:users': 'allow' })
    expect(m.other).toEqual(['ai:chat'])
    // saved again: the entry alone — the server works out what it runs
    expect(buildPermissions(m, forest)).toEqual(['menu:nomasx1:users', 'ai:chat'])
  })

  it('a folder is ONE line, whatever it holds, and is stable through a round trip', () => {
    const m = { full: false, states: { 'menu:nomasx1:security': 'allow' as const }, other: [] }
    const perms = buildPermissions(m, forest)
    expect(perms).toEqual(['menu:nomasx1:security'])
    expect(parsePermissions(perms, forest)).toEqual(m)
    // the entries under it are shown: the server gives them what they run
    const eff = nodeEffects(m, forest)
    expect(eff['menu:nomasx1:users']).toEqual({ own: null, inherited: 'allow', visible: true })
    expect(eff['menu:nomajde:ais'].visible).toBe(false)          // another application: not given
  })

  it('a role written before (the folder, then one line and one target per entry) reads as the folder', () => {
    const old = ['menu:nomasx1:security', 'menu:nomasx1:users', 'sql:nomasx1:security_users_get', 'menu:nomasx1:roles', 'sql:nomasx1:security_roles_get', 'ai:chat']
    const m = parsePermissions(old, forest)
    expect(m).toEqual({ full: false, states: { 'menu:nomasx1:security': 'allow' }, other: ['ai:chat'] })
    expect(buildPermissions(m, forest)).toEqual(['menu:nomasx1:security', 'ai:chat'])
  })

  it('read and change: the node, plus its edit line', () => {
    const m = { full: false, states: { 'menu:nomasx1:security': 'change' as const }, other: [] }
    const perms = buildPermissions(m, forest)
    expect(perms).toEqual(['menu:nomasx1:security', 'edit:nomasx1:security'])
    expect(parsePermissions(perms, forest)).toEqual(m)
  })

  it('read only on one entry of a folder given in change, and change on one entry of a folder that is read', () => {
    const m = { full: false, states: { 'menu:nomasx1:security': 'change' as const, 'menu:nomasx1:roles': 'allow' as const }, other: [] }
    const perms = buildPermissions(m, forest)
    expect(perms).toEqual(['menu:nomasx1:security', 'edit:nomasx1:security', '!edit:nomasx1:roles'])
    expect(parsePermissions(perms, forest)).toEqual(m)
    const n = { full: false, states: { 'menu:nomasx1:security': 'allow' as const, 'menu:nomasx1:users': 'change' as const }, other: [] }
    const back = buildPermissions(n, forest)
    expect(back).toEqual(['menu:nomasx1:security', 'edit:nomasx1:users'])     // the folder already gives the entry
    expect(parsePermissions(back, forest)).toEqual(n)
  })

  it('a whole application: read, with one folder in change — how the predefined roles are written', () => {
    const shipped = ['menu:nomasx1:*', 'edit:nomasx1:security', 'ai:chat']
    const m = parsePermissions(shipped, forest)
    expect(m).toEqual({ full: false, states: { 'menu:nomasx1:*': 'allow', 'menu:nomasx1:security': 'change' }, other: ['ai:chat'] })
    expect(buildPermissions(m, forest)).toEqual(shipped)                       // saved back as shipped
    const eff = nodeEffects(m, forest)
    expect(eff['menu:nomasx1:*']).toEqual({ own: 'allow', inherited: null, visible: null })
    expect(eff['menu:nomasx1:users']).toEqual({ own: null, inherited: 'change', visible: true })
    expect(eff['menu:nomasx1:help']).toEqual({ own: null, inherited: 'allow', visible: true })
    expect(eff['menu:nomajde:ais'].visible).toBe(false)                        // another application
  })

  it('a whole application in change, one folder read only, one entry hidden', () => {
    const m = { full: false, states: { 'menu:nomasx1:*': 'change' as const, 'menu:nomasx1:security': 'allow' as const, 'menu:nomasx1:board': 'deny' as const }, other: [] }
    const perms = buildPermissions(m, forest)
    expect(perms).toEqual(['menu:nomasx1:*', 'edit:nomasx1:*', '!edit:nomasx1:security', '!menu:nomasx1:board', '!dashboard:nomasx1.employees'])
    expect(parsePermissions(perms, forest)).toEqual(m)
  })

  it('a change line that names no allowed node is kept as written, never dropped', () => {
    const m = parsePermissions(['edit:nomasx1:security', '!edit:nomasx1:roles'], forest)
    expect(m.states).toEqual({})
    expect(m.other).toEqual(['edit:nomasx1:security', '!edit:nomasx1:roles'])
    expect(buildPermissions(m, forest)).toEqual(['edit:nomasx1:security', '!edit:nomasx1:roles'])
  })

  it('full access minus a folder, with one leaf allowed back', () => {
    const m = { full: true, states: { 'menu:nomasx1:security': 'deny' as const, 'menu:nomasx1:roles': 'allow' as const }, other: [] }
    const perms = buildPermissions(m, forest)
    expect(perms).toEqual(['*', '!menu:nomasx1:security', '!menu:nomasx1:users', '!sql:nomasx1:security_users_get', 'menu:nomasx1:roles'])
    expect(parsePermissions(perms, forest)).toEqual(m)
    const eff = nodeEffects(m, forest)
    expect(eff['menu:nomasx1:users']).toEqual({ own: null, inherited: 'deny', visible: false })
    expect(eff['menu:nomasx1:roles']).toEqual({ own: 'allow', inherited: 'deny', visible: true })
    expect(eff['menu:nomasx1:board']).toEqual({ own: null, inherited: 'allow', visible: true })
  })

  it('an explicit allow equal to the baseline is dropped; a hand-written target grant shows on its leaf', () => {
    expect(parsePermissions(['*', 'menu:nomasx1:users'], forest).states).toEqual({})
    const m = parsePermissions(['sql:nomasx1:security_roles_get'], forest)
    expect(m.states).toEqual({ 'menu:nomasx1:roles': 'allow' })
    expect(m.other).toEqual([])
  })

  it('globs stay in "other" and still decide what a leaf shows', () => {
    const m = parsePermissions(['sql:nomasx1:*'], forest)
    expect(m.states).toEqual({})
    expect(m.other).toEqual(['sql:nomasx1:*'])
    const eff = nodeEffects(m, forest)
    expect(eff['menu:nomasx1:users'].visible).toBe(true)     // runnable → the sidebar shows it
    expect(eff['menu:nomajde:ais'].visible).toBe(false)
    expect(leafVisible(['!dashboard:nomasx1.employees'], forest.nomasx1[1])).toBe(false)
    expect(leafVisible([], forest.nomasx1[2])).toBe(true)     // an open page is always shown
  })
  it('a url leaf is shown unless the menu denies it', () => {
    const f = buildMenuForest({ nomajde: { items: [{ id: 'jde', label: 'JDE', type: 'url', target: 'https://jde.example.com' }] } }, {})
    expect(f.nomajde[0].targetPerm).toBeNull()
    expect(leafVisible([], f.nomajde[0])).toBe(true)
    expect(leafVisible(['*', '!menu:nomajde:jde'], f.nomajde[0])).toBe(false)
  })
  it('a dashboard needs a readable widget, the Data Explorer a model of the app — the server rules', () => {
    const items = { audit: { items: [
      { id: 'board', label: 'Board', type: 'dashboard', target: 'audit.overview' },
      { id: 'welcome', label: 'Welcome', type: 'dashboard', target: 'audit.welcome' },
      { id: 'explorer', label: 'Explorer', type: 'page', target: '/explorer' },
    ] } }
    const rules = {
      dashboards: { 'audit.overview': { permissions: ['sql:audit:kpi_users', 'sql:audit:kpi_roles'], open: false }, 'audit.welcome': { permissions: [], open: true } },
      explorer: { audit: ['security'], sales: ['orders'] },
    }
    const [board, welcome, explorer] = buildMenuForest(items, {}, rules).audit
    expect(leafVisible(['sql:sales:*'], board)).toBe(false)               // would render empty: not a link
    expect(leafVisible(['sql:audit:kpi_roles'], board)).toBe(true)
    expect(leafVisible(['dashboard:audit.overview'], board)).toBe(true)
    expect(leafVisible(['menu:audit:board'], board)).toBe(true)
    expect(leafVisible(['sql:audit:*', '!dashboard:audit.overview'], board)).toBe(false)
    expect(leafVisible([], welcome)).toBe(true)                           // texts and links only
    expect(leafVisible(['explorer:sales:orders'], explorer)).toBe(false)
    expect(leafVisible(['explorer:audit:*'], explorer)).toBe(true)
    expect(leafVisible(['menu:audit:explorer'], explorer)).toBe(true)
    // without the rules (an older server): as before
    const [oldBoard, , oldExplorer] = buildMenuForest(items, {}).audit
    expect(leafVisible([], oldBoard)).toBe(true)
    expect(leafVisible([], oldExplorer)).toBe(true)
  })
  it('a nomaflow page needs nomaflow:view (edit includes it), like the backend', () => {
    const f = buildMenuForest({ nomaflow: { items: [{ id: 'jobs', label: 'Jobs', type: 'page', target: '/nomaflow/schedule' }] } }, {})
    const jobs = f.nomaflow[0]
    expect(jobs.targetPerm).toBe('nomaflow:view')
    expect(leafVisible([], jobs)).toBe(false)
    expect(leafVisible(['nomaflow:view'], jobs)).toBe(true)
    expect(leafVisible(['nomaflow:edit'], jobs)).toBe(true)
    expect(leafVisible(['menu:nomaflow:jobs'], jobs)).toBe(true)
    expect(leafVisible(['*', '!menu:nomaflow:jobs'], jobs)).toBe(false)
  })
  it('a job entry is shown to who may run it: by name, or by "read and change" — never by "read"', () => {
    const f = buildMenuForest({ shop: { items: [
      { id: 'jobs', label: 'Jobs' },
      { id: 'load', parent: 'jobs', label: 'Load', type: 'job', target: 'shop-load' },
    ] } }, {})
    const load = f.shop[0].children[0]
    expect(leafVisible(['job:shop-load'], load)).toBe(true)
    expect(leafVisible(['menu:shop:load'], load)).toBe(false)
    const eff = (state: 'allow' | 'change') => nodeEffects({ full: false, states: { 'menu:shop:jobs': state }, other: [] }, f)['menu:shop:load'].visible
    expect(eff('allow')).toBe(false)
    expect(eff('change')).toBe(true)
  })
})

describe('asWritten', () => {
  it('a role stored in an older shape is not changed by being opened: read and written again, it stays the same', () => {
    const stored = ['ai:chat', 'sql:nomasx1:security_users_get', 'menu:nomasx1:users']
    const written = asWritten(stored, forest)
    expect(written).not.toEqual(stored)                                   // what was compared before: "unsaved changes" at once
    expect(written).toEqual(buildPermissions(parsePermissions(stored, forest), forest))
    expect(asWritten(written, forest)).toEqual(written)                   // stable: only a real edit differs
  })
})
