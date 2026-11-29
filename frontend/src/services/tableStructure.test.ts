import { describe, expect, it } from 'vitest'
import { cleanColumn, crudStatements, physicalName, structureProblems, type TableStructure } from './tableStructure'

const st: TableStructure = {
  columns: [{ name: 'id', type: 'bigint', key: true }, { name: 'label', type: 'text', size: 40 }, { name: 'price', type: 'number', precision: 12, scale: 2 }],
  indexes: [{ name: 'items_label', columns: ['label'] }],
}

describe('tableStructure', () => {
  it('writes the four statements from the columns and the key', () => {
    const s = crudStatements('items', st)
    expect(s.get).toBe('SELECT\n    id,\n    label,\n    price\nFROM\n    items\nORDER BY\n    id')
    expect(s.put).toContain('SET\n    id = :ID,\n    label = :LABEL,\n    price = :PRICE\nWHERE\n    id = :ID_ORIGINAL')
    expect(s.post).toContain('INSERT INTO items (')
    expect(s.post).toContain(':LABEL')
    expect(s.delete).toBe('DELETE FROM items\nWHERE\n    id = :ID')
    expect(crudStatements('items', { ...st, schema: 'app', table: 'item_list' }).get).toContain('FROM\n    app.item_list')
    expect(Object.keys(crudStatements('items', { columns: [{ name: 'x' }] }))).toEqual(['get'])          // no key: read only
  })

  it('says what cannot be applied', () => {
    expect(structureProblems(st)).toEqual([])
    expect(structureProblems({ columns: [] })[0].key).toBe('settings.tables.structure.problem.noColumn')
    expect(structureProblems({ columns: [{ name: 'a' }, { name: 'A' }] })[0].key).toBe('settings.tables.structure.problem.twice')
    expect(structureProblems({ columns: [{ name: 'a b' }] })[0].key).toBe('settings.tables.structure.problem.badName')
    expect(structureProblems({ columns: [{ name: 'a' }], indexes: [{ name: 'ix', columns: ['b'] }] })[0].key).toBe('settings.tables.structure.problem.index')
  })

  it('saves a column without its defaults', () => {
    expect(cleanColumn({ name: ' label ', type: 'text', size: 40, nullable: true, key: false, default: '' })).toEqual({ name: 'label', type: 'text', size: 40 })
    expect(cleanColumn({ name: 'id', type: 'bigint', key: true, nullable: false })).toEqual({ name: 'id', type: 'bigint', key: true })
    expect(physicalName('items', { columns: [], table: '' })).toBe('items')
  })
})
