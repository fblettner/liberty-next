import { describe, expect, it } from 'vitest'
import { actingValue, endpointActs } from './actingUser'

describe("an endpoint's calls as the signed-in user", () => {
  it('follows the connector unless the endpoint says otherwise', () => {
    expect(endpointActs(undefined, false)).toBe(false)
    expect(endpointActs(undefined, true)).toBe(true)
    expect(endpointActs(true, false)).toBe(true)
    expect(endpointActs(false, true)).toBe(false)            // an endpoint that stays the connector's own
    expect(endpointActs(true, true, false)).toBe(false)      // no header: nobody is ever named
  })
  it('keeps only what differs from the connector', () => {
    expect(actingValue(true, false)).toBe(true)
    expect(actingValue(false, false)).toBeUndefined()
    expect(actingValue(true, true)).toBeUndefined()
    expect(actingValue(false, true)).toBe(false)
  })
})
