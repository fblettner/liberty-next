import { describe, expect, it } from 'vitest'
import { skippedOnPurpose } from './runSteps'

describe('skippedOnPurpose', () => {
  it('reads a step left out by the user or for this install as skipped', () => {
    expect(skippedOnPurpose({ state: 'CANCELED', error_message: 'skipped: disabled' })).toBe(true)
    expect(skippedOnPurpose({ state: 'CANCELED', error_message: 'skipped: turned off for this install' })).toBe(true)
  })
  it('keeps a step canceled by a failure or by hand, and any other state, as it is', () => {
    expect(skippedOnPurpose({ state: 'CANCELED', error_message: 'skipped: earlier step failed' })).toBe(false)
    expect(skippedOnPurpose({ state: 'CANCELED', error_message: null })).toBe(false)
    expect(skippedOnPurpose({ state: 'FAILED', error_message: 'skipped: disabled' })).toBe(false)
  })
})
