import { describe, expect, it } from 'vitest'
import { bindsComplete, resolveBindList, overlayCI, routeIsFor } from './dialogHelpers'

describe('nested tab binds', () => {
  const binds = [{ param: 'EAAN8', source: 'WWAN8' }, { param: 'EAIDLN', source: 'WWIDLN' }]
  it('resolve from the parent values, case-insensitively', () => {
    expect(resolveBindList(binds, { wwan8: 1, WWIDLN: 0 })).toEqual({ EAAN8: '1', EAIDLN: '0' })
  })
  it('are complete only when every link has a value', () => {
    // the address number missing (a hidden link column not given): the line number alone would
    // show every address's line-0 email — the tab must load nothing
    const partial = resolveBindList(binds, { WWIDLN: 1 })
    expect(partial).toEqual({ EAIDLN: '1' })
    expect(bindsComplete(binds, partial)).toBe(false)
    expect(bindsComplete(binds, resolveBindList(binds, { WWAN8: 7, WWIDLN: 1 }))).toBe(true)
    // a literal value and a built-in are not the parent's to give
    expect(bindsComplete([{ param: 'X', value: 'A' }], resolveBindList([{ param: 'X', value: 'A' }], {}))).toBe(true)
    expect(bindsComplete([{ param: 'U', source: '#LOGIN_USER#' }], {})).toBe(true)
  })
})

describe('overlayCI', () => {
  it('a top key replaces the same key in any case', () => {
    expect(overlayCI({ apps_id: '', apps_name: 'X' }, { APPS_ID: 7 })).toEqual({ apps_name: 'X', APPS_ID: 7 })
    expect(resolveBindList([{ param: 'APPS_ID', source: 'APPS_ID' }], overlayCI({ apps_id: '' }, { APPS_ID: 7 }))).toEqual({ APPS_ID: '7' })
    expect(overlayCI({ a: 1 }, { b: 2 })).toEqual({ a: 1, b: 2 })
  })
})

describe('offeredOn', () => {
  it('keeps the actions whose conditions hold on the row, and those without any', async () => {
    const { offeredOn } = await import('./dialogHelpers')
    const actions = [{ id: 'open' }, { id: 'resend', visible_when: [{ field: 'CAN_RESEND', value: 'Y' }] },
      { id: 'retry', visible_when: [{ field: 'status', value: ['9904', '9907'] }, { field: 'CAN_RESEND', value: 'Y' }] }]
    expect(offeredOn(actions, { CAN_RESEND: 'Y', STATUS: 9907 }).map((a) => a.id)).toEqual(['open', 'resend', 'retry'])
    expect(offeredOn(actions, { CAN_RESEND: 'Y', STATUS: '205' }).map((a) => a.id)).toEqual(['open', 'resend'])
    expect(offeredOn(actions, { CAN_RESEND: '', STATUS: '9904' }).map((a) => a.id)).toEqual(['open'])
  })
})

describe('a row click follows the route for the rows it is for', () => {
  it('every row without rules, the rows that hold them with', () => {
    expect(routeIsFor('/app/x/inv?doc={DOC}', undefined, { DOC: '' })).toBe(true)
    const when = [{ field: 'HAS_INVOICE', value: 'Y' }]
    expect(routeIsFor('/app/x/inv?doc={DOC}', when, { has_invoice: 'Y' })).toBe(true)   // the column's case does not matter
    expect(routeIsFor('/app/x/inv?doc={DOC}', when, { HAS_INVOICE: 'N' })).toBe(false)  // → the screen's own record
    expect(routeIsFor(null, [], { HAS_INVOICE: 'Y' })).toBe(false)
  })
})
