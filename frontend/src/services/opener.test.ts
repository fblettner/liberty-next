import { describe, expect, it } from 'vitest'
import { createOpeners, openerChange, SHELL, TAB_SWITCH } from './opener'

const at = (path: string, tabId = 't1') => ({ path, tabId })

describe('where a page was opened from', () => {
  it('a page reached from another one keeps it as its opener', () => {
    const o = createOpeners()
    o.note(at('/dashboard/nomaubl.it'), { path: '/screen/nomaubl/invoices?status=9904', state: null, type: 'PUSH' })
    expect(o.of('/screen/nomaubl/invoices?status=9904')).toEqual({ from: '/dashboard/nomaubl.it', fromTabId: 't1' })
  })
  it('the menu opens a page with no opener, and clears the one it had', () => {
    const o = createOpeners()
    o.note(at('/a'), { path: '/b', state: null, type: 'PUSH' })
    o.note(at('/c'), { path: '/b', state: SHELL, type: 'PUSH' })
    expect(o.of('/b')).toBeUndefined()
  })
  it('a tab switch, the browser\'s back, a source that said it itself, the same page: nothing changes', () => {
    expect(openerChange(at('/a'), { path: '/b', state: TAB_SWITCH, type: 'PUSH' })).toEqual({ kind: 'keep' })
    expect(openerChange(at('/a'), { path: '/b', state: null, type: 'POP' })).toEqual({ kind: 'keep' })
    expect(openerChange(at('/a'), { path: '/b', state: { from: '/x' }, type: 'PUSH' })).toEqual({ kind: 'keep' })
    expect(openerChange(at('/screen/x?f=1'), { path: '/screen/x?f=2', state: null, type: 'REPLACE' })).toEqual({ kind: 'keep' })
    expect(openerChange(null, { path: '/b', state: null, type: 'PUSH' })).toEqual({ kind: 'keep' })
  })
})
