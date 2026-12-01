import { describe, expect, it } from 'vitest'
import { findEntry } from './screenTabs'
import { isPageTabPath, screensPageOf } from '../tabs/pageTabs'

describe('findEntry', () => {
  it('finds an entry in the folders of a menu', () => {
    const tree = [{ id: 'setup', label: 'Setup', items: [{ id: 'security', label: 'Security', type: 'page' as const, target: '/screens/x/security', screens: ['users', 'roles'] }] }]
    expect(findEntry(tree, 'security')?.screens).toEqual(['users', 'roles'])
    expect(findEntry(tree, 'gone')).toBeNull()
  })
})

describe('the page of screens as tabs', () => {
  it('is a tab route, naming its application and its menu entry', () => {
    expect(isPageTabPath('/screens/nomaubl/security')).toBe(true)
    expect(screensPageOf('/screens/nomaubl/security')).toEqual({ app: 'nomaubl', entry: 'security' })
    expect(screensPageOf('/screen/nomaubl/security')).toBeNull()
  })
})
