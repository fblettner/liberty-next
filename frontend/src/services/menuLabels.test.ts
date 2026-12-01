import { describe, expect, it } from 'vitest'
import { appLabelOf, findMenuLabel } from './menuLabels'
import type { MenusByApp } from '../types/menus'

describe('the menu label of a page', () => {
  it('names a page opened on its parts by the entry with those values', () => {
    const menus: MenusByApp = { nomaubl: { app: 'nomaubl', label: 'NomaUBL', items: [
      { id: 'sync', label: 'Sync', items: [
        { id: 'jobs', label: 'Scheduled jobs', type: 'page', target: '/app/nomaubl/sync', params: { view: 'jobs' } },
        { id: 'import', label: 'Platform import', type: 'page', target: '/app/nomaubl/sync', params: { view: 'import' } },
      ] },
      { id: 'overview', label: 'Billing overview', type: 'page', target: '/app/nomaubl/overview' },
    ] } }
    expect(findMenuLabel(menus, { kind: 'page', connector: '', target: '/app/nomaubl/sync?view=import' })).toBe('Platform import')
    expect(findMenuLabel(menus, { kind: 'page', connector: '', target: '/app/nomaubl/overview' })).toBe('Billing overview')
    expect(findMenuLabel(menus, { kind: 'page', connector: '', target: '/app/nomaubl/sync' })).toBeUndefined()
  })
})

describe('appLabelOf', () => {
  it("names an application as its menu does, else by its id", () => {
    const menus: MenusByApp = { nomasx1: { app: 'nomasx1', label: 'NomaSX1', items: [] }, bare: { app: 'bare', label: '', items: [] } }
    expect(appLabelOf(menus, 'nomasx1')).toBe('NomaSX1')
    expect(appLabelOf(menus, 'bare')).toBe('bare')
    expect(appLabelOf(menus, 'other')).toBe('other')
    expect(appLabelOf(null, 'nomasx1')).toBe('nomasx1')
  })
})
