import { describe, expect, it } from 'vitest'
import { cleanInterface, columnName, interfaceId, interfaceProblems, mappingFrom, newInterface, valuesFromText, valuesToText } from './interfaces'

describe('interfaces', () => {
  it('names a new interface and its columns', () => {
    expect(interfaceId('Clients → CRM', [])).toBe('clients_crm')
    expect(interfaceId('Copie', ['copie', 'copie_2'])).toBe('copie_3')
    expect(columnName('a.ALCTY1 AS CITY')).toBe('CITY')
    expect(columnName('t.ABAN8')).toBe('ABAN8')
    expect(mappingFrom(['A', 'B'])).toEqual([{ target: 'A', source: 'A', rule: 'none' }, { target: 'B', source: 'B', rule: 'none' }])
  })

  it('says what stops a save', () => {
    const x = newInterface('jdedwards')
    expect(interfaceProblems(x)).toEqual(['interfaces.problem.source', 'interfaces.problem.target'])
    const ok = { ...x, source: { ...x.source, table: 'F0101' }, target: { ...x.target, table: 'partners' } }
    expect(interfaceProblems(ok)).toEqual([])
    expect(interfaceProblems({ ...ok, target: { ...ok.target, mode: 'merge' } })).toEqual(['interfaces.problem.keys'])
    expect(interfaceProblems({ ...ok, mapping: [{ target: 'a' }, { target: 'A' }] })).toEqual(['interfaces.problem.mapTwice'])
  })

  it('reads and writes a value mapping', () => {
    expect(valuesFromText('A=customer; V = supplier\nE=employee')).toEqual({ A: 'customer', V: 'supplier', E: 'employee' })
    expect(valuesToText({ A: 'customer', V: 'supplier' })).toBe('A=customer; V=supplier')
  })

  it('saves without the empty parts and the settings a rule does not take', () => {
    const x = { ...newInterface('p'), label: ' Copy ', source: { pool: 'p', kind: 'table' as const, table: ' F0101 ', joins: [], columns: [], filter: ' ' },
      target: { pool: 'q', table: 't', mode: 'append' as const, keys: [], create: true },
      mapping: [{ target: 'a', source: 'A', rule: 'trim', args: { value: 'x' } }, { target: 'b', source: 'B', rule: 'default', args: { value: '?' } }] }
    expect(cleanInterface(x)).toEqual({
      label: 'Copy', source: { pool: 'p', kind: 'table', table: 'F0101' }, target: { pool: 'q', table: 't', mode: 'append', keys: [], create: true },
      mapping: [{ target: 'a', source: 'A', rule: 'trim' }, { target: 'b', source: 'B', rule: 'default', args: { value: '?' } }],
    })
  })
})

describe('the table picker', () => {
  it('splits and joins a table, a schema token included', async () => {
    const { joinTable, splitTable } = await import('./interfaces')
    expect(splitTable('#SCHEMA.DTA#.F0101')).toEqual({ schema: '#SCHEMA.DTA#', name: 'F0101' })
    expect(splitTable('#SCHEMA#.F0101')).toEqual({ schema: '#SCHEMA#', name: 'F0101' })
    expect(splitTable('public.partners')).toEqual({ schema: 'public', name: 'partners' })
    expect(splitTable('partners')).toEqual({ schema: '', name: 'partners' })
    expect(joinTable('#SCHEMA.DTA#', 'F0101')).toBe('#SCHEMA.DTA#.F0101')
    expect(joinTable('', 'partners')).toBe('partners')
    expect(joinTable('public', '')).toBe('')
  })

  it('says the pool\'s own schemas first and what a connector says of a table', async () => {
    const { schemaOptions, tableOptions } = await import('./interfaces')
    expect(schemaOptions([{ value: '#SCHEMA.DTA#', label: 'DTA', schema: 'PS920DTA', own: true }, { value: 'HR', label: 'HR', schema: 'HR' }], 'own', 'other'))
      .toEqual([{ value: '#SCHEMA.DTA#', label: 'DTA', cells: ['PS920DTA'], group: 'own' }, { value: 'HR', label: 'HR', cells: [''], group: 'other' }])
    expect(tableOptions([{ name: 'F0101', kind: 'table', label: 'Address Book', description: 'Who is who' }, { name: 'F0002', kind: 'table' }]))
      .toEqual([{ value: 'F0101', label: 'F0101', cells: ['Address Book — Who is who'] }, { value: 'F0002', label: 'F0002', cells: [''] }])
  })
})

describe('auto map', () => {
  it('pairs the columns of the same name, keeping the lines already made', async () => {
    const { autoMap } = await import('./interfaces')
    const had = [{ target: 'name', source: 'ABALPH', rule: 'trim' }, { target: 'extra', source: 'X', rule: 'none' }]
    expect(autoMap(had, ['id', 'name', 'city'], ['ID', 'ABALPH', 'CITY'])).toEqual([
      { target: 'id', source: 'ID', rule: 'none' }, { target: 'name', source: 'ABALPH', rule: 'trim' },
      { target: 'city', source: 'CITY', rule: 'none' }, { target: 'extra', source: 'X', rule: 'none' }])
    expect(autoMap([], ['id', 'note'], ['ID'])).toEqual([{ target: 'id', source: 'ID', rule: 'none' }, { target: 'note', source: null, rule: 'none' }])
    expect(autoMap([{ target: 'A', source: 'A', rule: 'upper' }], null, ['A', 'B'])).toEqual([{ target: 'A', source: 'A', rule: 'upper' }, { target: 'B', source: 'B', rule: 'none' }])
  })
})

describe('the keys of a merge', () => {
  it('are offered from what the run writes', async () => {
    const { keyChoices } = await import('./interfaces')
    expect(keyChoices([{ target: 'id' }, { target: 'name' }, { target: ' ' }], ['x'], ['A'])).toEqual(['id', 'name'])
    expect(keyChoices([], ['ID', 'NAME', 'EXTRA'], ['id', 'name'])).toEqual(['ID', 'NAME'])
    expect(keyChoices([], null, ['DRSY', 'DRRT'])).toEqual(['DRSY', 'DRRT'])
    expect(keyChoices([], ['ID'], [])).toEqual(['ID'])
  })
})
