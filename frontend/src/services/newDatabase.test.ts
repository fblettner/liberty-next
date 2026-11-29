import { describe, expect, it } from 'vitest'
import { databaseNameProblem, newPassword, postgresPools } from './newDatabase'

describe('newDatabase', () => {
  it('accepts the names the server accepts', () => {
    expect(databaseNameProblem('myapp_2', [])).toBeNull()
    expect(databaseNameProblem('MyApp', [])).toBe('settings.pools.newDatabase.badName')
    expect(databaseNameProblem('my-app', [])).toBe('settings.pools.newDatabase.badName')
    expect(databaseNameProblem('2app', [])).toBe('settings.pools.newDatabase.badName')
    expect(databaseNameProblem('nomasx1', ['nomasx1'])).toBe('settings.pools.newDatabase.taken')
  })

  it('offers a password of the length asked, from its alphabet', () => {
    const pw = newPassword(20, (n) => Uint32Array.from({ length: n }, (_, i) => i))
    expect(pw).toHaveLength(20)
    expect(pw.startsWith('ABCD')).toBe(true)
    expect(newPassword()).toMatch(/^[A-Za-z2-9]{20}$/)
  })

  it('lists the PostgreSQL pools, by name', () => {
    expect(postgresPools({
      nomasx1: { url: 'postgresql+asyncpg://u@h/db' }, default: { dialect: 'postgresql', url: '' },
      jdedwards: { url: 'oracle+oracledb://u@h:1521/?service_name=X' },
    })).toEqual(['default', 'nomasx1'])
  })
})
