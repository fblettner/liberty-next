import { describe, expect, it } from 'vitest'
import { checklistGroups, tickGroup } from './checklist'

const rows = [
  { code: 'billing', label: 'Billing overview', menu: 'Navigation', hint: '' },
  { code: 'settings', label: 'Settings', menu: 'Admin', hint: 'NomaUBL settings' },
  { code: 'ops', label: 'Operations', menu: 'Navigation', hint: '' },
  { code: 'ops', label: 'again', menu: 'Navigation', hint: '' },
]

describe('checklistGroups / tickGroup', () => {
  it('gathers the choices under their group, in order, each once', () => {
    const g = checklistGroups(rows, { value: 'code', label: 'label', group: 'menu', hint: 'hint' })
    expect(g.map((x) => [x.title, x.choices.map((c) => c.value)])).toEqual([['Navigation', ['billing', 'ops']], ['Admin', ['settings']]])
    expect(g[1].choices[0].hint).toBe('NomaUBL settings')
    expect(checklistGroups(rows, { value: 'code', label: 'label' })).toHaveLength(1)
  })
  it('ticks or empties a whole group, the others kept', () => {
    const [nav] = checklistGroups(rows, { value: 'code', label: 'label', group: 'menu' })
    expect(tickGroup(['settings', 'billing'], nav, true)).toEqual(['settings', 'billing', 'ops'])
    expect(tickGroup(['settings', 'billing'], nav, false)).toEqual(['settings'])
  })
})
