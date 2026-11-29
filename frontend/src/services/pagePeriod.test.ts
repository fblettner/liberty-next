import { describe, expect, it } from 'vitest'
import { menuPeriod, savedOf, startPeriod } from './pagePeriod'
import type { MenusByApp } from '../types/menus'

const today = new Date(2026, 10, 29)    // 29 Nov 2026

describe('the period an application page opens on', () => {
  it('takes the user\'s last pick first, then the menu entry, the app default, the page\'s own', () => {
    expect(startPeriod({ saved: { preset: 'lastMonth' }, menu: 'last30', app: 'thisMonth', page: 'thisYear' }, today).preset).toBe('lastMonth')
    expect(startPeriod({ saved: null, menu: 'last30', app: 'thisMonth', page: 'thisYear' }, today).preset).toBe('last30')
    expect(startPeriod({ app: 'thisQuarter', page: 'thisYear' }, today).preset).toBe('thisQuarter')
    expect(startPeriod({ page: 'thisYear' }, today).preset).toBe('thisYear')
    expect(startPeriod({}, today).preset).toBe('thisMonth')
    expect(startPeriod({ saved: { preset: 'someday' }, menu: 'nonsense', page: 'last7' }, today).preset).toBe('last7')   // unknown names skipped
  })

  it('moves a preset with the days and keeps a custom range as its dates', () => {
    expect(startPeriod({ saved: { preset: 'last30' } }, today).range).toEqual({ dateFrom: '2026-10-31', dateTo: '2026-11-29' })
    const custom = startPeriod({ saved: { preset: 'custom', dateFrom: '2026-01-01', dateTo: '2026-03-31', basis: 'issue' }, basis: 'update' }, today)
    expect(custom).toEqual({ preset: 'custom', range: { dateFrom: '2026-01-01', dateTo: '2026-03-31' }, basis: 'issue' })
    expect(startPeriod({ saved: { preset: 'custom' }, page: 'last7' }, today).preset).toBe('last7')        // a custom pick without its dates
    expect(startPeriod({ basis: 'update' }, today).basis).toBe('update')
  })

  it('keeps a preset as a preset, a custom range as its dates', () => {
    expect(savedOf({ preset: 'last30', range: { dateFrom: '2026-10-31', dateTo: '2026-11-29' } })).toEqual({ preset: 'last30' })
    expect(savedOf({ preset: 'custom', range: { dateFrom: '2026-01-01', dateTo: '2026-01-31' }, basis: 'issue' }))
      .toEqual({ preset: 'custom', dateFrom: '2026-01-01', dateTo: '2026-01-31', basis: 'issue' })
  })

  it('finds the "Opens on" of the page\'s menu entry', () => {
    const menus: MenusByApp = { nomaubl: { app: 'nomaubl', label: 'NomaUBL', items: [
      { id: 'f', label: 'Folder', items: [{ id: 'ops', label: 'Operations', type: 'page', target: '/app/nomaubl/operations', period: 'lastMonth' }] },
      { id: 'inv', label: 'Invoices', type: 'page', target: '/app/nomaubl/invoices' },
    ] } }
    expect(menuPeriod(menus, 'nomaubl', 'operations')).toBe('lastMonth')
    expect(menuPeriod(menus, 'nomaubl', 'invoices')).toBeUndefined()
    expect(menuPeriod(menus, 'other', 'operations')).toBeUndefined()
    expect(menuPeriod(null, 'nomaubl', 'operations')).toBeUndefined()
  })
})
