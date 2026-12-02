import { describe, expect, it } from 'vitest'
import {
  appIdProblem, baseBody, columnsFromRead, columnsFromRows, createDatabaseBody, dictionaryOf, draftProblems, emptyDraft, folderId,
  guessType, humanize, menuOrder, moved, planSteps, poolDatabaseBody, poolNameOf, scaffoldBodyOf, slugName, stepRequest,
  structureOf, tableApplyBody, withAppId, resultLines,
} from './newApplication'
import type { AppTable, KnownNames, NewAppDraft } from '../types/newApplication'

const known: KnownNames = { connectors: ['nomasx1', 'db'], menus: ['nomajde'], pools: ['default', 'jde'], postgres: ['default', 'pg2'] }

const header: AppTable = {
  id: 't1', name: 'order_header', label: 'Order', l: { fr: 'Commande' }, source: 'new', columns: [
    { name: 'order_id', label: 'Order', l: { fr: 'Commande' }, type: 'integer', key: true },
    { name: 'customer_id', label: 'Customer', l: { fr: 'Client' }, type: 'integer', required: true, lookup: { kind: 'table', table: 't3' } },
    { name: 'status', label: 'Status', l: {}, type: 'text', size: 10, lookup: { kind: 'values', values: ['open', ' closed', ''] } },
    { name: 'amount', label: 'Amount', l: { fr: 'Montant' }, type: 'number', precision: 15, scale: 2 },
  ],
}
const customer: AppTable = {
  id: 't3', name: 'customer', label: 'Customer', l: {}, source: 'database', schema: 'sales', columns: [
    { name: 'customer_id', label: 'Id', l: {}, type: 'integer', key: true },
    { name: 'name', label: 'Name', l: {}, type: 'text', size: 80 },
  ],
}
const line: AppTable = { id: 't2', name: 'order_line', label: 'Line', l: {}, source: 'file', fileName: 'lines.xlsx', loadRows: true,
  columns: [{ name: 'line', label: 'Line', l: {}, type: 'integer', key: true }, { name: 'order_id', label: 'Order no', l: {}, type: 'integer' }] }

// order_header without its list from customer (a table the default draft does not hold)
const plainHeader: AppTable = { ...header, columns: header.columns.map((c) => (c.lookup?.kind === 'table' ? { ...c, lookup: null } : c)) }

const draft = (patch: Partial<NewAppDraft> = {}): NewAppDraft => {
  const d = emptyDraft(known, () => 'pw')
  return {
    ...d, app: 'orders', label: 'Orders', l: { fr: { label: 'Commandes' } },
    database: { ...d.database, database: 'orders' },
    tables: [plainHeader, line], screens: {}, menu: { order: [], folders: [], folderOf: {} }, ...patch,
  }
}

describe('names', () => {
  it('checks an application id against what exists', () => {
    expect(appIdProblem('', known)).toBe('newApp.problem.noId')
    expect(appIdProblem('Orders', known)).toBe('newApp.problem.badId')
    expect(appIdProblem('1x', known)).toBe('newApp.problem.badId')
    expect(appIdProblem('db', known)).toBe('newApp.problem.idTaken')
    expect(appIdProblem('nomajde', known)).toBe('newApp.problem.idTaken')
    expect(appIdProblem('orders', known)).toBeNull()
  })
  it('makes names from headings and headings from names', () => {
    expect(slugName('Date de livraison')).toBe('date_de_livraison')
    expect(slugName('Libellé (€)')).toBe('libelle')
    expect(slugName('2024 total')).toBe('c_2024_total')
    expect(slugName('***', 'x')).toBe('x')
    expect(humanize('order_date')).toBe('Order date')
    expect(folderId('Sales', ['sales'])).toBe('sales_2')
  })
  it('starts on a new database, through default when it is PostgreSQL', () => {
    expect(emptyDraft(known, () => 'pw').database).toMatchObject({ mode: 'new', adminPool: 'default', password: 'pw' })
    expect(emptyDraft({ ...known, postgres: ['pg2'] }, () => 'pw').database.adminPool).toBe('pg2')
  })
})

describe('draftProblems', () => {
  it('none for a complete draft', () => {
    expect(draftProblems(draft({ tables: [header, line, customer], database: { ...draft().database, mode: 'existing', pool: 'jde' } }), known)).toEqual([])
  })
  it('says what stops Create, stage by stage', () => {
    const d = draft({ app: 'db', label: ' ', tables: [{ ...header, name: 'order', columns: [] }, { ...line, name: 'Order' }, customer] })
    const keys = draftProblems(d, known).map((p) => `${p.stage}:${p.key}`)
    expect(keys).toEqual(expect.arrayContaining([
      'application:newApp.problem.idTaken', 'application:newApp.problem.noName',
      'tables:newApp.problem.reserved', 'tables:newApp.problem.noColumn', 'tables:newApp.problem.badTable',
      'tables:newApp.problem.readNeedsPool',
    ]))
  })
  it('checks the database of each kind', () => {
    const base = draft().database
    expect(draftProblems(draft({ database: { ...base, database: 'jde' } }), known).map((p) => p.key)).toContain('settings.pools.newDatabase.taken')
    expect(draftProblems(draft({ database: { ...base, reader: true, readerName: 'orders' } }), known).map((p) => p.key)).toContain('newApp.problem.readerIsOwner')
    expect(draftProblems(draft({ database: { ...base, mode: 'existing', pool: '' } }), known).map((p) => p.key)).toEqual(['newApp.problem.noPool'])
    expect(draftProblems(draft({ database: { ...base, mode: 'existing', pool: 'jde', createMissing: true, adminPool: '' } }), known).map((p) => p.key)).toEqual(['newApp.problem.noAdmin'])
    expect(draftProblems(draft({ database: { ...base, mode: 'other', poolName: 'default', poolConfig: { url: '' } } }), known).map((p) => p.key))
      .toEqual(['settings.pools.newDatabase.taken', 'newApp.problem.noUrl'])
  })
  it('a list from a table needs that table with one key; a list of values needs a value', () => {
    const lonely = { ...header, columns: [header.columns[0], { ...header.columns[1], lookup: { kind: 'table' as const, table: 'nowhere' } }, { ...header.columns[2], lookup: { kind: 'values' as const, values: [' '] } }] }
    const keys = draftProblems(draft({ app: 'shop', tables: [lonely] }), known).map((p) => p.key)
    expect(keys).toEqual(['newApp.problem.lookupTarget', 'newApp.problem.noValues'])
  })
  it('a folder must not take a screen id', () => {
    const d = draft({ menu: { order: [], folders: [{ id: 'order_line', label: 'Lines', l: {} }], folderOf: {} } })
    expect(draftProblems(d, known).map((p) => p.key)).toEqual(['newApp.problem.folderClash'])
  })
})

describe('the menu order', () => {
  it('follows the order given, a table ticked since at the end, an unticked one left out', () => {
    const d = draft({ tables: [header, line, customer], screens: { t2: false }, menu: { order: ['t3', 't1'], folders: [], folderOf: {} } })
    expect(menuOrder(d).map((t) => t.id)).toEqual(['t3', 't1'])
    expect(menuOrder({ ...d, menu: { ...d.menu, order: ['t3'] } }).map((t) => t.id)).toEqual(['t3', 't1'])
    expect(moved(['a', 'b', 'c'], 'c', -1)).toEqual(['a', 'c', 'b'])
    expect(moved(['a', 'b', 'c'], 'a', -1)).toEqual(['a', 'b', 'c'])
  })
})

interface Scaffolded {
  connector: string; dictionary_scope: string
  table: { name: string; get_sql: string; put_sql?: string; structure?: { columns: unknown[] } }
  screen: { columns: unknown[]; dialog: { tabs: { fields: { name: string }[] }[] } } | null
  menu: Record<string, unknown> | null
}
const scaffolded = (d: NewAppDraft, t: AppTable) => scaffoldBodyOf(d, t) as unknown as Scaffolded

describe('the bodies', () => {
  it('the database: a new one, or the one of a pool that exists', () => {
    const d = draft({ database: { ...draft().database, reader: true } })
    expect(createDatabaseBody(d)).toEqual({ admin_pool: 'default', database: 'orders', owner: 'orders', password: 'pw', readonly: 'orders_read', readonly_password: 'pw' })
    expect(poolDatabaseBody(draft())).toEqual({ admin_pool: 'default' })
    expect(poolNameOf(d)).toBe('orders')
  })
  it('the base: the pool the database step returned, the name in each language, the folders in use', () => {
    const d = draft({ menu: { order: [], folders: [{ id: 'sales', label: 'Sales', l: { fr: 'Ventes' } }, { id: 'empty', label: 'Empty', l: {} }], folderOf: { t1: 'sales' } } })
    expect(baseBody(d, { url: 'postgresql+asyncpg://orders@h/orders', password: 'ENC:x' })).toEqual({
      app: 'orders', label: 'Orders', l: { fr: 'Commandes' },
      pool: { name: 'orders', config: { url: 'postgresql+asyncpg://orders@h/orders', password: 'ENC:x' } },
      folders: [{ id: 'sales', label: 'Sales', l: { fr: 'Ventes' } }],
    })
    expect(baseBody(draft({ database: { ...d.database, mode: 'existing', pool: 'jde' } })).pool).toBe('jde')
    expect(baseBody(draft({ database: { ...d.database, mode: 'other', poolName: 'ora', poolConfig: { url: 'oracle+oracledb://u@h/?service_name=X' } } })).pool)
      .toEqual({ name: 'ora', config: { url: 'oracle+oracledb://u@h/?service_name=X' } })
  })
  it('a table made: its structure, keys never empty, required columns not empty', () => {
    expect(tableApplyBody(draft(), header)).toEqual({ connector: 'orders', table: { name: 'order_header', structure: { columns: [
      { name: 'order_id', type: 'integer', key: true },
      { name: 'customer_id', type: 'integer', nullable: false },
      { name: 'status', type: 'text', size: 10 },
      { name: 'amount', type: 'number', precision: 15, scale: 2 },
    ] } } })
    expect(structureOf(customer)).toBeUndefined()
  })
  it('the dictionary: labels in each language, a list of values, a list from a table, the first table\'s words', () => {
    const d = draft({ tables: [header, line, customer] })
    const dict = dictionaryOf(d, header)
    expect(dict.dictionary).toEqual([
      { id: 'ORDER_ID', label: 'Order', format: 'integer', l: { fr: 'Commande' } },
      { id: 'CUSTOMER_ID', label: 'Customer', format: 'integer', rules: 'LOOKUP', rules_values: 'customer', l: { fr: 'Client' } },
      { id: 'STATUS', label: 'Status', format: 'text', rules: 'ENUM', rules_values: 'ORDERS_STATUS' },
      { id: 'AMOUNT', label: 'Amount', format: 'number', decimals: 2, l: { fr: 'Montant' } },
    ])
    expect(dict.enums).toEqual({ ORDERS_STATUS: { label: 'Status', values: [{ value: 'open' }, { value: 'closed' }] } })
    expect(dict.lookups).toEqual({ customer: { description: 'Customer', query: 'customer_get', value: 'CUSTOMER_ID', label: 'NAME' } })
    // order_line's ORDER_ID: the item order_header declared first
    expect(dictionaryOf(d, line).dictionary[1]).toEqual({ id: 'ORDER_ID', label: 'Order', format: 'integer', l: { fr: 'Commande' } })
  })
  it('the scaffold: the table and its statements, the screen keys first, its menu entry in its folder', () => {
    const d = draft({ tables: [header, line, customer], menu: { order: [], folders: [{ id: 'sales', label: 'Sales', l: {} }], folderOf: { t1: 'sales' } } })
    const body = scaffolded(d, header)
    expect(body.connector).toBe('orders')
    expect(body.dictionary_scope).toBe('orders')
    expect(body.table.name).toBe('order_header')
    expect(body.table.get_sql).toBe('SELECT\n  ORDER_ID,\n  CUSTOMER_ID,\n  STATUS,\n  AMOUNT\nFROM order_header')
    expect(body.table.put_sql).toContain('WHERE\n  ORDER_ID = :ORDER_ID_ORIGINAL')
    expect(body.table.structure?.columns).toHaveLength(4)
    expect(body.screen).toMatchObject({ id: 'order_header', label: 'Order', l: { fr: 'Commande' }, read_query: 'order_header_get', update_query: 'order_header_put' })
    expect(body.screen?.columns).toEqual([{ name: 'ORDER_ID', key: true }, { name: 'CUSTOMER_ID', required: true }, { name: 'STATUS' }, { name: 'AMOUNT' }])
    expect(body.screen?.dialog.tabs[0].fields.map((f) => f.name)).toEqual(['ORDER_ID', 'CUSTOMER_ID', 'STATUS', 'AMOUNT'])
    expect(body.menu).toMatchObject({ app: 'orders', id: 'order_header', parent: 'sales', target: 'order_header', connector: 'orders', l: { fr: 'Commande' } })
    const read = scaffolded(d, customer)
    expect(read.table.get_sql).toContain('FROM sales.customer')
    expect(read.table.structure).toBeUndefined()
    const none = scaffolded({ ...d, screens: { t3: false } }, customer)
    expect(none.screen).toBeNull()
    expect(none.menu).toBeNull()
  })
})

describe('planSteps', () => {
  it('the database, the base, the tables made and loaded, the scaffolds in the menu order — no role: Access says who opens it', () => {
    const d = draft({ tables: [header, line, customer], database: { ...draft().database, mode: 'existing', pool: 'jde', createMissing: true },
      screens: { t2: false }, menu: { order: ['t3', 't1'], folders: [], folderOf: {} } })
    expect(planSteps(d).map((s) => s.id)).toEqual([
      'database', 'base', 'table:t1', 'table:t2', 'load:t2', 'scaffold:t3', 'scaffold:t1', 'scaffold:t2',
    ])
    expect(planSteps(d).find((s) => s.id === 'scaffold:t2')?.text.key).toBe('newApp.step.scaffoldNoScreen')
    expect(planSteps(draft({ tables: [] })).map((s) => s.kind)).toEqual(['database', 'base'])
    expect(planSteps(draft({ database: { ...draft().database, mode: 'other' }, tables: [] })).map((s) => s.kind)).toEqual(['base'])
  })
  it('each step its request; a file\'s load is the page\'s upload', () => {
    const d = draft({ database: { ...draft().database, mode: 'existing', pool: 'my pool', createMissing: true } })
    const steps = planSteps(d)
    const req = (id: string) => stepRequest(steps.find((s) => s.id === id)!, d, { created: null })
    expect(req('database')).toMatchObject({ method: 'POST', path: '/admin/config/pools/my%20pool/create-database' })
    expect(req('base')).toMatchObject({ method: 'POST', path: '/admin/applications/new' })
    expect(req('table:t1')).toMatchObject({ path: '/admin/config/tables/apply' })
    expect(req('load:t2')).toBeNull()
    expect(req('scaffold:t1')).toMatchObject({ path: '/admin/assistant/scaffold' })
  })
})

describe('a table from a file or from the database', () => {
  it('guesses what a column holds', () => {
    expect(guessType([1, 2, '', null])).toEqual({ type: 'integer' })
    expect(guessType(['3000000000'])).toEqual({ type: 'bigint' })
    expect(guessType([1.5, '2,25'])).toEqual({ type: 'number', precision: 15, scale: 2 })
    expect(guessType(['2026-12-02', new Date(2026, 0, 1)])).toEqual({ type: 'date' })
    expect(guessType(['2026-12-02T10:30:00'])).toEqual({ type: 'datetime' })
    expect(guessType([true, 'FALSE'])).toEqual({ type: 'boolean' })
    expect(guessType(['open', 'closed'])).toEqual({ type: 'text', size: 10 })
    expect(guessType(['x'.repeat(100)])).toEqual({ type: 'text', size: 150 })
    expect(guessType(['x'.repeat(5000)])).toEqual({ type: 'clob' })
    expect(guessType([])).toEqual({ type: 'text' })
  })
  it('makes the columns of a file from its header and a few rows; the first is the key when unique', () => {
    const cols = columnsFromRows([['Order no', 'Order no', 'Date', ''], [1, 'a', '2026-01-02', 'x'], [2, 'b', '2026-01-03', null]])
    expect(cols.map((c) => [c.name, c.label, c.type, !!c.key])).toEqual([
      ['order_no', 'Order no', 'integer', true], ['order_no_2', 'Order no', 'text', false], ['date', 'Date', 'date', false], ['column_4', 'Column 4', 'text', false],
    ])
    expect(columnsFromRows([['A'], [1], [1]])[0].key).toBeUndefined()
    expect(columnsFromRows([])).toEqual([])
  })
  it('reads a table of the database as columns', () => {
    expect(columnsFromRead({ columns: [{ name: 'id', type: 'integer', key: true }, { name: 'label', type: 'text', size: 40, nullable: false }] })).toEqual([
      { name: 'id', label: 'Id', l: {}, type: 'integer', size: null, precision: null, scale: null, key: true, required: false },
      { name: 'label', label: 'Label', l: {}, type: 'text', size: 40, precision: null, scale: null, key: false, required: true },
    ])
  })
})

describe('the id and the answers', () => {
  it('the database and pool names follow the id while nobody typed another', () => {
    const d = withAppId(emptyDraft(known, () => 'pw'), 'sto')
    expect(d.database).toMatchObject({ database: 'sto', poolName: 'sto' })
    expect(withAppId(d, 'stock').database).toMatchObject({ database: 'stock', poolName: 'stock' })
    const typed = withAppId({ ...d, database: { ...d.database, database: 'inventory' } }, 'stock')
    expect(typed.database).toMatchObject({ database: 'inventory', poolName: 'stock' })
  })
  it('says what each answer did', () => {
    const step = (kind: string) => ({ id: kind, kind, text: { key: '' } }) as never
    expect(resultLines(step('database'), { steps: ['account orders: created'] })).toEqual(['account orders: created'])
    expect(resultLines(step('table'), { statements: ['CREATE TABLE x', 'CREATE INDEX y'], refused: ['code: refused'] }))
      .toEqual([{ key: 'newApp.done.statements', values: { n: 2 } }, 'code: refused'])
    expect(resultLines(step('load'), { rows: 12 })).toEqual([{ key: 'newApp.done.rows', values: { n: 12 } }])
    expect(resultLines(step('scaffold'), { created: { queries: ['a_get', 'a_put'], dictionary_entries: ['A'], screen: null } }))
      .toEqual([{ key: 'newApp.done.scaffold', values: { queries: 2, entries: 1, screen: '—' } }])
  })
})
