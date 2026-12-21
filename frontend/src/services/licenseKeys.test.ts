import { describe, expect, it } from 'vitest'
import { endDate, keyCovering, keysOf, keyState, statesFor, withKeys, type LicenseFields } from './licenseKeys'
import type { LicenseInfo } from '../types/license'

const base: LicenseFields = { key: '', usage_url: 'u', usage_verify_tls: true }
const sx1: LicenseInfo = { mode: 'full', valid: true, apps: ['nomasx1'], expires_at: 1_900_000_000, licence_id: 'S' }
const jde: LicenseInfo = { mode: 'full', valid: true, apps: ['nomajde'], expires_at: 1_800_000_000, licence_id: 'J' }
const old: LicenseInfo = { mode: 'restricted', valid: false, error: 'License key expired', apps: ['nomaubl'], expires_at: 1_600_000_000 }

describe('licence keys as one list', () => {
  it('reads key then keys, and writes them back', () => {
    expect(keysOf(base)).toEqual([])
    expect(keysOf({ ...base, key: 'a', keys: ['b'] })).toEqual(['a', 'b'])
    expect(keysOf({ ...base, key: '', keys: ['b'] })).toEqual(['b'])
    expect(withKeys(base, ['a', ' ', 'b '])).toMatchObject({ key: 'a', keys: ['b'] })
    expect(withKeys({ ...base, key: 'a', keys: ['b'] }, [])).toMatchObject({ key: '', keys: [] })
  })

  it('gives each row its state only when the lists match', () => {
    const info: LicenseInfo = { mode: 'full', valid: true, keys: [sx1, jde] }
    expect(statesFor(['a', '', 'b'], info)).toEqual([sx1, null, jde])
    expect(statesFor(['a'], info)).toEqual([null])                  // one row more or less: nothing said
    expect(statesFor(['a'], null)).toEqual([null])
  })

  it('says valid, expired or invalid', () => {
    expect(keyState(sx1)).toBe('valid')
    expect(keyState(old)).toBe('expired')
    expect(keyState({ mode: 'restricted', valid: false, error: 'Invalid license key signature' })).toBe('invalid')
    expect(endDate(0)).toBe('')
    expect(endDate(1_800_000_000)).toBe('2027-01-15')
  })

  it('finds the key that covers an application', () => {
    const info: LicenseInfo = { mode: 'full', valid: true, keys: [sx1, jde, old] }
    expect(keyCovering(info, 'nomajde')).toBe(jde)
    expect(keyCovering(info, 'nomaubl')).toBeNull()                 // its key expired
    const all: LicenseInfo = { mode: 'full', valid: true, expires_at: 1_700_000_000 }   // one key, naming no application
    expect(keyCovering(all, 'anything')).toBe(all)
    expect(keyCovering({ mode: 'full', valid: true, keys: [jde, { ...jde, expires_at: 1_950_000_000 }] }, 'nomajde')?.expires_at).toBe(1_950_000_000)
  })
})
