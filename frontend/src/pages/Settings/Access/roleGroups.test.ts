import { describe, expect, it } from 'vitest'
import { LIBERTY_GROUP, groupRoles, peopleCount, roleMatches, roleTitle, type ListedRole } from './roleGroups'

const roles: ListedRole[] = [
  { name: 'admin', description: 'Full access', permissions: ['*'] },
  { name: 'nomajde_operator', description: 'Monitoring and the platform analyses', permissions: [],
    delivery: { app: 'nomajde', label: 'Platform operator', follows: true } },
  { name: 'nomajde_admin', description: null, permissions: [], delivery: { app: 'nomajde', label: 'Administrator', follows: false, adds: [], withdraws: [] } },
  { name: 'liberty_developer', description: 'Builds the applications', permissions: [], delivery: { app: null, label: 'Liberty developer', follows: true } },
  { name: 'nomasx1_auditor', description: 'Sécurité', permissions: [], delivery: { app: 'nomasx1', label: 'Auditor', follows: true } },
]
const users = [{ username: 'a', roles: ['nomajde_operator', 'admin'] }, { username: 'b', roles: ['nomajde_operator'] }]

describe('roleGroups', () => {
  it('counts who holds each role', () => {
    expect(peopleCount(users)).toEqual({ nomajde_operator: 2, admin: 1 })
  })

  it('shows a predefined role by its label', () => {
    expect(roleTitle(roles[1])).toBe('Platform operator')
    expect(roleTitle(roles[0])).toBe('admin')
  })

  it('groups by application, sorted by title: Liberty’s own first, the installation’s own roles last', () => {
    const g = groupRoles(roles, users)
    expect(g.map((x) => x.app)).toEqual([LIBERTY_GROUP, 'nomajde', 'nomasx1', ''])
    expect(g[1].roles.map((r) => r.title)).toEqual(['Administrator', 'Platform operator'])
    expect(g[1].roles[1].people).toBe(2)
    expect(g[3].roles.map((r) => r.role.name)).toEqual(['admin'])
  })

  it('searches every word in the name, the label and the description, accents ignored', () => {
    expect(roleMatches(roles[1], 'platform OPER')).toBe(true)
    expect(roleMatches(roles[4], 'securite')).toBe(true)
    expect(roleMatches(roles[1], 'platform admin')).toBe(false)
    expect(groupRoles(roles, users, 'monitoring').map((g) => g.app)).toEqual(['nomajde'])
    expect(groupRoles(roles, users, 'nothing-like-this')).toEqual([])
  })
})
