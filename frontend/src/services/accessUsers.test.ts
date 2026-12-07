import { describe, expect, it } from 'vitest'
import { copiedParts, disabledCount, duplicateBody, shownUsers, userBlock, type AccessUserLike } from './accessUsers'

const u = (username: string, over: Partial<AccessUserLike> = {}): AccessUserLike =>
  ({ username, is_active: true, is_superuser: false, roles: [], attributes: {}, ...over })

describe('userBlock', () => {
  const root = u('root', { is_superuser: true })
  const alice = u('alice')
  it('never your own account', () => {
    expect(userBlock(alice, [root, alice], 'alice')).toBe('self')
  })
  it('never the only enabled superuser', () => {
    expect(userBlock(root, [root, alice], 'alice')).toBe('lastSuperuser')
    // a disabled superuser does not count
    expect(userBlock(root, [root, alice, u('old', { is_superuser: true, is_active: false })], 'alice')).toBe('lastSuperuser')
    expect(userBlock(root, [root, alice, u('root2', { is_superuser: true })], 'alice')).toBeNull()
  })
  it('a disabled superuser may be removed', () => {
    const old = u('old', { is_superuser: true, is_active: false })
    expect(userBlock(old, [root, old], 'root')).toBeNull()
  })
  it('anyone else may', () => {
    expect(userBlock(alice, [root, alice], 'root')).toBeNull()
    expect(userBlock(alice, [root, alice], null)).toBeNull()
  })
})

describe('shownUsers / disabledCount', () => {
  const users = [u('a'), u('b', { is_active: false }), u('c')]
  it('shows every user or the enabled ones', () => {
    expect(shownUsers(users, true).map((x) => x.username)).toEqual(['a', 'b', 'c'])
    expect(shownUsers(users, false).map((x) => x.username)).toEqual(['a', 'c'])
    expect(disabledCount(users)).toBe(1)
  })
})

describe('copiedParts', () => {
  it('names the roles, the attributes and the superuser flag', () => {
    expect(copiedParts(u('a', { roles: ['reader', 'dev'], attributes: { pole: 'x', company: ['1', '2'] }, is_superuser: true })))
      .toEqual({ roles: ['dev', 'reader'], attributes: ['company', 'pole'], superuser: true })
    expect(copiedParts(u('b', { attributes: null }))).toEqual({ roles: [], attributes: [], superuser: false })
  })
})

describe('duplicateBody', () => {
  const form = { username: ' bob ', fullName: ' Bob ', email: '', password: 'secret-123', mustChange: true }
  it('builds the body', () => {
    expect(duplicateBody(form)).toEqual({ body: { username: 'bob', password: 'secret-123', email: null, full_name: 'Bob', must_change_password: true } })
  })
  it('a password is optional: none for single sign-on, and nothing to change then', () => {
    expect(duplicateBody({ ...form, password: '' })).toEqual({ body: { username: 'bob', password: null, email: null, full_name: 'Bob', must_change_password: false } })
  })
  it('says what is wrong', () => {
    expect(duplicateBody({ ...form, username: '  ' })).toEqual({ error: 'username' })
    expect(duplicateBody({ ...form, password: 'short' })).toEqual({ error: 'passwordShort' })
  })
})
