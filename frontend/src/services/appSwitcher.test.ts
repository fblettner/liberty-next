import { describe, expect, it } from 'vitest'
import { switcherOptions } from './appSwitcher'

const apps = ['nomaflow', 'nomademo', 'nomaubl', 'nomajde', 'nomahub', 'nomasx1'].map((name) => ({ name }))
const menus = {
  nomasx1: { label: 'Rights & licences', order: 10, group: 'JD Edwards' },
  nomajde: { label: 'JD Edwards admin', order: 20, group: 'JD Edwards' },
  nomaubl: { label: 'NomaUBL', order: 30, group: 'E-invoicing' },
  nomademo: { label: 'Demo', order: 40, group: 'Demo' },
  nomahub: { label: 'NomaHub', order: 50, group: 'Administration' },
  nomaflow: { label: 'nomaflow', order: 60, group: 'Administration' },
}

describe('the application switcher', () => {
  it('sorts by the menus’ order, shows their labels, groups them, and puts Liberty Next last with the administration', () => {
    const got = switcherOptions(apps, menus, { app: 'liberty', label: 'Liberty Next' }, 'Administration')
    expect(got.map((o) => [o.value, o.label, o.group])).toEqual([
      ['nomasx1', 'Rights & licences', 'JD Edwards'], ['nomajde', 'JD Edwards admin', 'JD Edwards'], ['nomaubl', 'NomaUBL', 'E-invoicing'],
      ['nomademo', 'Demo', 'Demo'], ['nomahub', 'NomaHub', 'Administration'], ['nomaflow', 'nomaflow', 'Administration'],
      ['liberty', 'Liberty Next', 'Administration'],
    ])
  })
  it('keeps a menu without order after the ordered ones, by label, and no headings when no menu has a group', () => {
    const got = switcherOptions([{ name: 'b' }, { name: 'a' }, { name: 'c' }], { c: { order: 1 }, a: { label: 'Alpha' } }, null, 'Admin')
    expect(got).toEqual([{ value: 'c', label: 'c' }, { value: 'a', label: 'Alpha' }, { value: 'b', label: 'b' }])
  })
})
