import { describe, expect, it } from 'vitest'
import { changesByTask, closed, distinct, filterResources, nameKey, newPeople, orgRole, renameIn, suggestionFor, toldOf, usesOf, withName, withoutName, duration, fileLink, filterTasks, fromPicker, groups, late, local, peopleOf, planFileName, plus, readPlanFile, runbookProblems, runbookValue, runOf, say, shortAfter, toPicker, when } from './cutover'

describe('cutover: times and durations', () => {
  it('shows minutes as hours, days from two days', () => {
    expect(duration(0)).toBe('0 h 00')
    expect(duration(125)).toBe('2 h 05')
    expect(duration(2910)).toBe('2 d')
    expect(plus(330)).toBe('T+5:30')
  })
  it('takes a picked moment back to ISO and shows it again', () => {
    const iso = fromPicker('2027-03-05 20:00:00')
    expect(iso.endsWith('Z')).toBe(true)
    expect(toPicker(iso)).toBe('2027-03-05 20:00:00')
    expect(fromPicker('')).toBe('')
    expect(toPicker(null)).toBe('')
  })
})

describe('cutover: a task', () => {
  it('says the text in the session language, the other one when missing', () => {
    const t = { title: 'Stop', title_fr: 'Arrêt', section: 'Freeze', section_fr: '' }
    expect(say(true).title(t)).toBe('Arrêt')
    expect(say(false).title(t)).toBe('Stop')
    expect(say(true).section(t)).toBe('Freeze')
    expect(say(true).phase({ label: 'Prep', fr: 'Prép', when: 'before' })).toBe('Prép')
  })
  it('is late when not done and its moment passed', () => {
    const now = '2027-03-06T00:00:00.000Z'
    expect(late({ status: 'todo', due: '2027-03-05T00:00:00Z' }, now)).toBe(true)
    expect(late({ status: 'done', due: '2027-03-05T00:00:00Z' }, now)).toBe(false)
    expect(late({ status: 'in_progress', timeline: { end_at: '2027-03-07T00:00:00Z' } }, now)).toBe(false)
    expect(closed({ status: 'skipped' })).toBe(true)
    expect(when({ timeline: { start_at: 'a' }, due: 'b' })).toBe('a')
  })
  it('groups tasks by phase and section, in their order', () => {
    const g = groups([{ phase: 0, section: 'A' }, { phase: 0, section: 'A' }, { phase: 1, section: 'A' }])
    expect(g.map((x) => x.tasks.length)).toEqual([2, 1])
  })
  it('reads the run a notification opens', () => {
    expect(runOf('?run=22')).toBe(22)
    expect(runOf('?run=x')).toBeNull()
    expect(runOf('')).toBeNull()
  })
})

describe('cutover: a plan as a file', () => {
  const file = {
    format: 'liberty-cutover-plan', version: 1, app: 'erp', name: ' Go-live ', template: null, t0: null, end_by: null, notes: null,
    phases: [{ label: 'Prep', fr: 'Prép', when: 'before' }, { label: 'Window', fr: 'Fenêtre', when: 'window' }],
    tasks: [
      { code: '1.1.01', phase: 0, title: 'a', owner: 'alice', status: 'done' },
      { code: '2.1.01', phase: 1, title: 'b', owner: ' alice ', status: 'todo' },
      { code: '2.1.02', phase: 1, title: 'c', owner: 'bob' },
      { code: '2.1.03', phase: 1, title: 'd', owner: null, status: 'in_progress' },
    ],
  }
  it('says what a plan file holds before it is sent', () => {
    const r = readPlanFile('\uFEFF' + JSON.stringify(file))
    expect(r.ok).toBe(true)
    if (r.ok) {
      expect(r.summary).toEqual({ name: 'Go-live', app: 'erp', phases: 2, tasks: 4, owners: 2, started: 2 })
      expect(r.data.tasks).toHaveLength(4)
    }
  })
  it('says why a file is not a plan', () => {
    expect(readPlanFile('{not json')).toEqual({ ok: false, error: 'json' })
    expect(readPlanFile('[]')).toEqual({ ok: false, error: 'format' })
    expect(readPlanFile(JSON.stringify({ ...file, format: 'other' }))).toEqual({ ok: false, error: 'format' })
    expect(readPlanFile(JSON.stringify({ ...file, version: 2 }))).toEqual({ ok: false, error: 'version' })
    expect(readPlanFile(JSON.stringify({ ...file, version: undefined }))).toEqual({ ok: false, error: 'version' })
  })
  it('names the file as the server does', () => {
    expect(planFileName('Go-live 2027')).toBe('Go-live 2027.cutover.json')
    expect(planFileName('a/b:c*?"<>|')).toBe('a_b_c_.cutover.json')
    expect(planFileName('  ')).toBe('plan.cutover.json')
  })
})

describe('cutover: a task\'s details', () => {
  const tasks = [
    { code: '1.1.01', phase: 0, title: 'Stop', team: 'CNC', status: 'done', application: 'JDE', entity: 'ALL' },
    { code: '1.1.02', phase: 0, title: 'Load', team: 'Data', status: 'todo', application: ' excel ', entity: 'EU01', referent: 'Anna' },
    { code: '2.1.01', phase: 1, title: 'Check', team: 'CNC', status: 'review', application: 'JDE', file: 'setup.xlsx' },
    { code: '2.1.02', phase: 1, title: 'Watch', status: 'todo' },
  ]
  it('lists the values a filter offers, each once, by name', () => {
    expect(distinct(tasks, 'application')).toEqual(['excel', 'JDE'])
    expect(distinct(tasks, 'entity')).toEqual(['ALL', 'EU01'])
    expect(distinct([], 'entity')).toEqual([])
  })
  it('filters on phase, team, status, application, entity and the searched text', () => {
    const codes = (f: Parameters<typeof filterTasks>[1]) => filterTasks(tasks, f).map((x) => x.code)
    expect(codes({})).toEqual(['1.1.01', '1.1.02', '2.1.01', '2.1.02'])
    expect(codes({ application: 'JDE' })).toEqual(['1.1.01', '2.1.01'])
    expect(codes({ application: 'excel' })).toEqual(['1.1.02'])
    expect(codes({ application: 'JDE', entity: 'ALL' })).toEqual(['1.1.01'])
    expect(codes({ phase: '1', status: 'open' })).toEqual(['2.1.01', '2.1.02'])
    expect(codes({ team: 'CNC', status: 'done' })).toEqual(['1.1.01'])
    expect(codes({ q: 'anna' })).toEqual(['1.1.02'])
    expect(codes({ q: 'SETUP' })).toEqual(['2.1.01'])
  })
  it('splits the contributors as the server does', () => {
    expect(peopleOf('fb, bob; Jean Dupont / fb,,')).toEqual(['fb', 'bob', 'Jean Dupont'])
    expect(peopleOf(null)).toEqual([])
  })
  it('shows a file as its name, linked when it holds a safe address', () => {
    const sp = 'https://example.sharepoint.com/:x:/r/sites/Proj/Shared%20Documents/Project_Setup%20Document.xlsx?d=w1&csf=1'
    expect(fileLink(`Project_Setup Document.xlsx (${sp})`)).toEqual({ name: 'Project_Setup Document.xlsx', url: sp })
    expect(fileLink(sp)).toEqual({ name: 'Project_Setup Document.xlsx', url: sp })
    expect(fileLink('https://example.com/')).toEqual({ name: 'example.com', url: 'https://example.com/' })
    expect(fileLink('/data/setup/load_items.sql')).toEqual({ name: '/data/setup/load_items.sql', url: null })
    expect(fileLink('javascript:alert(1)')).toEqual({ name: 'javascript:alert(1)', url: null })
    expect(fileLink('')).toEqual({ name: '', url: null })
  })
  it('keeps a long wait list short', () => {
    const after = Array.from({ length: 19 }, (_, i) => `1.${13 + Math.floor(i / 10)}.${String((i % 10) + 1).padStart(2, '0')}`).join(', ')
    expect(shortAfter(after)).toEqual({ shown: '1.13.01, 1.13.02, 1.13.03', more: 16 })
    expect(shortAfter('2.1.01')).toEqual({ shown: '2.1.01', more: 0 })
    expect(shortAfter('')).toEqual({ shown: '', more: 0 })
  })
})

describe('cutover: a filled runbook brought back', () => {
  const ch = (code: string, field: string, before: unknown, after: unknown, row = 1) => ({ code, title: `T ${code}`, title_fr: `T ${code} (fr)`, row, field, before, after })
  it('groups the changes by task, in the workbook order, the fields in a fixed order', () => {
    const g = changesByTask([ch('2.1.01', 'comments', 'a', null, 9), ch('1.1.02', 'owner', 'Bob', 'Ann', 7), ch('2.1.01', 'status', 'todo', 'done', 9), ch('1.1.02', 'started_at', null, '2026-10-02T16:00:00Z', 7)])
    expect(g.map((x) => x.code)).toEqual(['2.1.01', '1.1.02'])
    expect(g[0].changes.map((c) => c.field)).toEqual(['status', 'comments'])
    expect(g[1].changes.map((c) => c.field)).toEqual(['started_at', 'owner'])
    expect(g[1].title_fr).toBe('T 1.1.02 (fr)')
    expect(changesByTask([])).toEqual([])
  })
  it('shows a value as the plan does', () => {
    const label = (s: string) => `<${s}>`
    expect(runbookValue('status', 'done', false, label)).toBe('<done>')
    expect(runbookValue('minutes', 105, false, label)).toBe('1 h 45')
    expect(runbookValue('started_at', '2026-10-02T16:00:00Z', false, label)).toBe(local('2026-10-02T16:00:00Z'))
    expect(runbookValue('comments', null, false, label)).toBe('')
    expect(runbookValue('owner', 'Ann', true, label)).toBe('Ann')
  })
  it('splits the problems: those that stop the import, the codes left out', () => {
    const p = runbookProblems([
      { kind: 'status', row: 7, code: '2.1.01', field: 'status', value: 'Finie', blocking: true },
      { kind: 'unknown_code', row: 20, code: '9.9.99', field: null, value: null, blocking: false },
    ])
    expect(p.blocking.map((x) => x.kind)).toEqual(['status'])
    expect(p.unknown).toEqual(['9.9.99'])
  })
})

describe('cutover: a plan\'s people', () => {
  const tasks = [
    { code: '1', owner: 'anna', referent: 'Bob', contributors: 'Carl, ANNA' },
    { code: '2', owner: 'Bob', contributors: 'Dan / anna' },
    { code: '3', owner: null },
  ]
  it('counts where a name is used, whatever its case', () => {
    const u = usesOf(tasks, 'Anna')
    expect([u.owner, u.referent, u.contributor, u.tasks.map((x) => x.code)]).toEqual([1, 0, 2, ['1', '2']])
    expect(usesOf(tasks, ' ').tasks).toEqual([])
    expect(nameKey('  Anna ')).toBe('anna')
  })
  it('renames a name inside a task\'s texts, the separators kept', () => {
    expect(renameIn('Anna; bob / Carl', 'BOB', 'Robert')).toBe('Anna; Robert / Carl')
    expect(renameIn('Annabel', 'Anna', 'x')).toBe('Annabel')
    expect(renameIn(null, 'Anna', 'x')).toBe('')
  })
  it('adds and takes out a contributor, once whatever its case', () => {
    expect(withName('Anna; Bob', 'carl')).toBe('Anna, Bob, carl')
    expect(withName('Anna, Bob', 'BOB')).toBe('Anna, Bob')
    expect(withoutName('Anna, Bob / Carl', 'bob')).toBe('Anna, Carl')
  })
  it('says how a person is told', () => {
    expect(toldOf({ name: 'Franck', username: 'fb' }, ['fb'])).toBe('liberty')
    expect(toldOf({ name: 'ANNA' }, ['anna'])).toBe('liberty')
    expect(toldOf({ name: 'Gone', username: 'left' }, ['fb'])).toBe('none')
    expect(toldOf({ name: 'Eve', email: 'e@x.example' }, [])).toBe('email')
    expect(toldOf({ name: 'Eve', email: ' ' }, [])).toBe('none')
  })
  it('suggests the user with the same e-mail, else the same display name', () => {
    const users = [{ username: 'fb', name: 'Franck B', email: 'fb@x.example' }, { username: 'anna', name: 'Anna Martin' }]
    expect(suggestionFor({ name: 'Someone', email: 'FB@x.example' }, users)).toBe('fb')
    expect(suggestionFor({ name: 'anna martin' }, users)).toBe('anna')
    expect(suggestionFor({ name: 'ANNA' }, users)).toBe('anna')
    expect(suggestionFor({ name: 'Zoe' }, users)).toBe(null)
    expect(suggestionFor({ name: 'Franck B', username: 'fb' }, users)).toBe(null)
  })
  it('finds the names of a task that are no person yet, and filters the list', () => {
    expect(newPeople({ owner: 'Anna', referent: 'bob', contributors: 'Carl, anna, Dan' }, [{ name: 'BOB' }, { name: 'Dan' }])).toEqual(['Anna', 'Carl'])
    const list = [{ name: 'zoe', organisation: 'ACME' }, { name: 'Anna', organisation: 'ACME', role: 'Key user' }, { name: 'Bob', organisation: 'Partner' }]
    expect(filterResources(list, {}).map((r) => r.name)).toEqual(['Anna', 'Bob', 'zoe'])
    expect(filterResources(list, { organisation: 'ACME', q: 'key' }).map((r) => r.name)).toEqual(['Anna'])
    expect(orgRole(list[1])).toBe('ACME · Key user')
    expect(orgRole({ role: 'PM' })).toBe('PM')
  })
})
