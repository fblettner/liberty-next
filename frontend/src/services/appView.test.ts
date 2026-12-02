import { describe, expect, it } from 'vitest'
import { appRowCap, appViewAsShared, withAppColumns, withAppView } from './appView'
import type { AppView } from '../types/screens'
import type { Column } from '../types/connectors'

const view: AppView = {
  name: 'NomaUBL',
  columns: [{ name: 'DOC', label: 'N°', width: 90, align: 'right' }, { name: 'STATUS', hidden: true }, { name: 'KCO', wrap: true }],
  sort: { column: 'DOC', dir: 'desc' },
  max_rows: 300,
}

describe('appViewAsShared', () => {
  it('shows the columns it does not hide, in its order, with its sort', () => {
    expect(appViewAsShared(view, 'Invoices')).toEqual({ name: 'Invoices', default: true, columns: ['DOC', 'KCO'], sort: [{ id: 'DOC', desc: true }] })
    expect(appViewAsShared({ columns: [{ name: 'A' }], sort: { column: 'A', dir: 'asc' } }, 'x').sort).toEqual([{ id: 'A', desc: false }])
  })
})

describe('withAppView', () => {
  const shared = [{ name: 'Wide', columns: ['A'] }, { name: 'Invoices', default: true, columns: ['DOC'] }]

  it('takes the place of the default view, under its name', () => {
    const out = withAppView(shared, view, 'App')
    expect(out.map((v) => [v.name, !!v.default])).toEqual([['Wide', false], ['Invoices', true]])
    expect(out[1].columns).toEqual(['DOC', 'KCO'])
  })

  it('comes first under its own name when the screen has no default, the others no longer default', () => {
    const out = withAppView([{ name: 'Wide', columns: ['A'] }, { name: 'NomaUBL', columns: ['B'] }], view, 'App')
    expect(out.map((v) => [v.name, !!v.default])).toEqual([['NomaUBL', true], ['Wide', false]])
    expect(withAppView([], { columns: [{ name: 'A' }] }, 'App')[0].name).toBe('App')
  })

  it('leaves the views as they are without an application view', () => {
    expect(withAppView(shared, null, 'App')).toBe(shared)
    expect(withAppView(shared, { columns: [] }, 'App')).toBe(shared)
  })
})

describe('withAppColumns', () => {
  const cols: Column[] = [
    { name: 'doc', type: 'int', label: 'Document' },
    { name: 'KCO', type: 'text', align: 'left' },
    { name: 'OTHER', type: 'text', label: 'Other' },
  ]
  it('titles and sizes the columns it names, any case; the others as they were', () => {
    expect(withAppColumns(cols, view)).toEqual([
      { name: 'doc', type: 'int', label: 'N°', width: 90, align: 'right' },
      { name: 'KCO', type: 'text', align: 'left', wrap: true },
      { name: 'OTHER', type: 'text', label: 'Other' },
    ])
    expect(withAppColumns(cols, undefined)).toBe(cols)
  })
})

describe('appRowCap', () => {
  it('is the cap the view asks, else nothing', () => {
    expect(appRowCap(view)).toBe('300')
    expect(appRowCap({ columns: [] })).toBe('')
    expect(appRowCap(null)).toBe('')
  })
})
