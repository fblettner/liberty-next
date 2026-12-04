import { describe, expect, it } from 'vitest'
import { afterSignIn, isAnotherPerson } from './sessionOwner'

describe('sessionOwner', () => {
  it('a first sign-in owns the workspace; the same person keeps it; another person does not', () => {
    expect(isAnotherPerson(null, 'alice')).toBe(false)
    expect(isAnotherPerson('alice', 'alice')).toBe(false)
    expect(isAnotherPerson('admin', 'alice')).toBe(true)
  })

  it('goes back where the session left off only for the same person', () => {
    expect(afterSignIn('alice', 'alice', '/liberty/access')).toBe('/liberty/access')
    expect(afterSignIn(null, 'alice', '/sql/x/y')).toBe('/sql/x/y')
    expect(afterSignIn('admin', 'alice', '/liberty/access')).toBe('/')
  })
})
