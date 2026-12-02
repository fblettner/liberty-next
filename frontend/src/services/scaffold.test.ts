import { describe, expect, it } from 'vitest'
import { scaffoldMenu, scaffoldScreen, scaffoldTable } from './scaffold'

describe('scaffoldTable', () => {
  it('writes the three statements over the columns, found by the keys', () => {
    const t = scaffoldTable({ name: 'orders', label: 'Orders', schema: null, table: 'orders', readSql: 'SELECT 1', columns: ['id', 'status'], keys: ['id'] })
    expect(t.get_sql).toBe('SELECT 1')
    expect(t.post_sql).toContain('INSERT INTO orders')
    expect(t.put_sql).toContain('STATUS = :STATUS')
    expect(t.put_sql).toContain('ID = :ID_ORIGINAL')
    expect(t.delete_sql).toContain('DELETE FROM orders')
    expect(t.structure).toBeUndefined()
  })
  it('without a key: read and insert only; a token in place of a bind; the structure carried', () => {
    const t = scaffoldTable({ name: 'log', schema: 'app', table: 'log', readSql: 'SELECT 1', columns: ['msg', 'upmj'], keys: [], tokens: { upmj: '{{JDEDATE}}' }, structure: { columns: [] } })
    expect(t.put_sql).toBeUndefined()
    expect(t.delete_sql).toBeUndefined()
    expect(t.post_sql).toContain('INSERT INTO app.log')
    expect(t.post_sql).toContain('{{JDEDATE}}')
    expect(t.label).toBeUndefined()
    expect(t.structure).toEqual({ columns: [] })
  })
})

describe('scaffoldScreen', () => {
  const columns = [{ name: 'ID', key: true }, { name: 'STATUS' }]
  it('on a new table: its queries, the writes it has, a record form of the tabs with fields', () => {
    const s = scaffoldScreen({ id: 'orders', label: 'Orders', l: { fr: 'Commandes' }, connector: 'shop', source: { table: 'orders', insert: true, update: true },
      columns, tabs: [{ id: 'general', label: 'General', fields: ['ID', 'STATUS'] }, { id: 'empty', label: 'Empty', fields: [] }] })
    expect(s).toEqual({
      id: 'orders', label: 'Orders', l: { fr: 'Commandes' }, connector: 'shop', read_query: 'orders_get', auto_load: true,
      insert_query: 'orders_post', update_query: 'orders_put', delete_query: 'orders_delete', columns,
      dialog: { title: 'Orders', tabs: [{ id: 'general', label: 'General', type: 'form', fields: [{ name: 'ID' }, { name: 'STATUS' }] }] },
    })
  })
  it('without a tab: read only; on a query that exists: read only, its query', () => {
    expect(scaffoldScreen({ id: 'a', label: 'A', connector: 'c', source: { table: 'a', insert: false, update: false }, columns }).read_only).toBe(true)
    const q = scaffoldScreen({ id: 'q', label: 'Q', connector: 'c', source: { query: 'answer' }, columns, view: { name: 'Default', default: true, columns: ['ID'] } })
    expect(q).toMatchObject({ read_query: 'answer', read_only: true, views: [{ name: 'Default', default: true, columns: ['ID'] }] })
    expect(q).not.toHaveProperty('insert_query')
  })
})

describe('scaffoldMenu', () => {
  it('leaves out what is blank', () => {
    expect(scaffoldMenu({ app: 'shop', id: 'orders', label: 'Orders', icon: '', parent: '', target: 'orders', connector: 'shop' }))
      .toEqual({ app: 'shop', id: 'orders', label: 'Orders', icon: undefined, parent: undefined, target: 'orders', connector: 'shop' })
    expect(scaffoldMenu({ app: 'shop', id: 'o', label: 'O', l: { fr: 'C' }, parent: 'sales', target: 'o', connector: 'shop' })).toMatchObject({ l: { fr: 'C' }, parent: 'sales' })
  })
})
