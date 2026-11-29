import { describe, expect, it } from 'vitest'
import { setTabTitle, tabTitle } from './tabTitles'

describe("a page's own name for its tab", () => {
  it('is kept per tab, and a blank one gives the usual title back', () => {
    setTabTitle('page::/app/x/y?doc=1', 'Invoice F-1')
    expect(tabTitle('page::/app/x/y?doc=1')).toBe('Invoice F-1')
    expect(tabTitle('page::/app/x/y?doc=2')).toBeUndefined()
    setTabTitle('page::/app/x/y?doc=1', '  ')
    expect(tabTitle('page::/app/x/y?doc=1')).toBeUndefined()
  })
})
