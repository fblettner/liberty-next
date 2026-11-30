import { describe, expect, it } from 'vitest'
import { findMenuLabel } from './menuLabels'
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
