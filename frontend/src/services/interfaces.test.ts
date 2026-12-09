import { describe, expect, it } from 'vitest'
import { cleanInterface, columnName, expressionsOf, findColumns, interfaceApps, interfaceId, interfaceList, interfaceProblems, mappingFrom, newInterface, pickedOf, tickAll, tickColumn, valuesFromText, valuesToText, type InterfaceDef } from './interfaces'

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

describe('an API source', () => {
  const lines = { name: 'lines', label: 'Invoice lines', description: 'The lines of an invoice', method: 'GET', path: '/x', rows_field: 'lines', page_param: 'PAGE',
    params: [{ name: 'INVOICE_ID', label: null, default: null }, { name: 'page', label: null, default: null }, { name: 'SIZE', label: null, default: '50' }] }
  const api = { name: 'einvoice', type: 'api' as const, base_url: null, auth_type: null,
    endpoints: [lines, { name: 'status', label: null, description: null, method: 'GET', path: '/s', params: [] }] }

  it('says what it lacks', async () => {
    const { interfaceProblems, isSelect } = await import('./interfaces')
    const x = { ...newInterface(''), source: { pool: '', kind: 'api' as const, connector: 'einvoice', endpoint: '' }, target: { pool: 'p', table: 't' } }
    expect(interfaceProblems(x)).toEqual(['interfaces.problem.api'])
    const ok = { ...x, source: { ...x.source, endpoint: 'lines' } }
    expect(interfaceProblems(ok)).toEqual([])
    expect(interfaceProblems({ ...ok, source: { ...ok.source, each: { pool: 'p', query: 'DELETE FROM x' } } })).toEqual(['interfaces.problem.each'])
    expect(interfaceProblems({ ...ok, source: { ...ok.source, each: { pool: '', query: 'select 1' } } })).toEqual(['interfaces.problem.each'])
    expect(isSelect('  WITH a AS (SELECT 1) SELECT * FROM a')).toBe(true)
    expect(isSelect('update x')).toBe(false)
  })

  it('is saved without a pool, its blank parameters left out', () => {
    const x = { ...newInterface('p'), source: { pool: 'p', kind: 'api' as const, table: 'F0101', connector: ' einvoice ', endpoint: 'lines',
      params: { FROM: ' {{TODAY-7}} ', SIZE: '' }, each: { pool: 'p', query: ' SELECT id AS invoice_id FROM inv ' } }, target: { pool: 'q', table: 't' } }
    expect(cleanInterface(x).source).toEqual({ pool: '', kind: 'api', connector: 'einvoice', endpoint: 'lines', params: { FROM: '{{TODAY-7}}' },
      each: { pool: 'p', query: 'SELECT id AS invoice_id FROM inv' } })
  })

  it('offers the connectors and endpoints that give rows, and the parameters but the page', async () => {
    const { apiParamLines, apiSources, endpointOptions, sourceLine } = await import('./interfaces')
    const sql = { name: 'jde', type: 'sql' as const, queries: [] }
    expect(apiSources([sql, api, { ...api, name: 'bare', endpoints: [api.endpoints[1]] }]).map((c) => c.name)).toEqual(['einvoice'])
    expect(endpointOptions(api)).toEqual([{ value: 'lines', label: 'Invoice lines', mono: 'lines', cells: ['The lines of an invoice'] }])
    const { declared, others } = apiParamLines(lines, { INVOICE_ID: '1', OLD: 'x', PAGE: '2' })
    expect(declared.map((p) => p.name)).toEqual(['INVOICE_ID', 'SIZE'])
    expect(others).toEqual(['OLD', 'PAGE'])
    expect(sourceLine({ pool: '', kind: 'api', connector: 'einvoice', endpoint: 'lines' })).toBe('einvoice.lines')
    expect(sourceLine({ pool: 'jde', kind: 'query' })).toBe('jde.query')
    expect(sourceLine({ pool: 'jde', table: 'F0101' })).toBe('jde.F0101')
  })

  it('reads and sets a parameter whatever the case it was saved in', async () => {
    const { paramValue, setParamValue } = await import('./interfaces')
    expect(paramValue({ invoice_id: '4' }, 'INVOICE_ID')).toBe('4')
    expect(paramValue(undefined, 'X')).toBe('')
    expect(setParamValue({ invoice_id: '4', FROM: 'a' }, 'INVOICE_ID', '5')).toEqual({ FROM: 'a', INVOICE_ID: '5' })
    expect(setParamValue({ FROM: 'a' }, 'from', '')).toEqual({})
  })
})

describe('full or delta', () => {
  const base = async () => {
    const { newInterface } = await import('./interfaces')
    const x = newInterface('jde')
    return { ...x, source: { ...x.source, table: 'F03B11' }, target: { ...x.target, pool: 'lib', table: 'f03b11', mode: 'merge' as const, keys: ['RPDOC'] } }
  }

  it('turns a replace into a merge; a delta keeps what becomes of the rows gone (checked on its full runs)', async () => {
    const { setLoad, modesFor, missingApplies } = await import('./interfaces')
    const x = { ...(await base()), target: { ...(await base()).target, mode: 'replace' as const, missing: 'delete' as const } }
    const d = setLoad(x, 'delta')
    expect(d.target.mode).toBe('merge')
    expect(d.target.missing).toBe('delete')
    expect(d.delta).toEqual({ kind: 'date' })
    expect(modesFor('delta')).toEqual(['merge', 'append'])
    expect(modesFor(undefined)).toContain('recreate')
    expect(missingApplies(x)).toBe(false)
    expect(missingApplies(d)).toBe(true)
    expect(setLoad(d, 'full').load).toBe('full')
  })

  it('says what a delta or a removal lacks', async () => {
    const { interfaceProblems } = await import('./interfaces')
    const x = await base()
    expect(interfaceProblems({ ...x, load: 'delta' })).toEqual(['interfaces.problem.deltaColumn'])
    expect(interfaceProblems({ ...x, load: 'delta', delta: { column: 'RPUPMJ', kind: 'jdedate' } })).toEqual([])
    expect(interfaceProblems({ ...x, load: 'delta', source: { ...x.source, filter: 't.UPDATED >= {{SINCE}}' } })).toEqual([])
    expect(interfaceProblems({ ...x, load: 'delta', delta: { column: 'A' }, target: { ...x.target, mode: 'replace' } })).toEqual(['interfaces.problem.deltaMode'])
    const api = { ...x, load: 'delta' as const, source: { pool: '', kind: 'api' as const, connector: 'c', endpoint: 'e', params: { FROM: '{{TODAY}}' } } }
    expect(interfaceProblems(api)).toEqual(['interfaces.problem.deltaSince'])
    expect(interfaceProblems({ ...api, source: { ...api.source, params: { FROM: '{{ since }}' } } })).toEqual([])
    expect(interfaceProblems({ ...x, target: { ...x.target, mode: 'append', missing: 'delete' } })).toEqual(['interfaces.problem.missing'])
    expect(interfaceProblems({ ...x, target: { ...x.target, missing: 'delete' } })).toEqual([])
    expect(interfaceProblems({ ...x, target: { ...x.target, missing: 'flag', missing_column: 'gone; x' } })).toEqual(['interfaces.problem.missingColumn'])
    expect(interfaceProblems({ ...x, target: { ...x.target, missing: 'flag', missing_where: "origin = 'jde'" } })).toEqual([])
    for (const bad of ["origin = 'jde'; drop table t", 'origin = :X', 'a = 1 -- all', 'a IN (SELECT 1)'])
      expect(interfaceProblems({ ...x, target: { ...x.target, missing: 'delete', missing_where: bad } })).toEqual(['interfaces.problem.missingWhere'])
    expect(interfaceProblems({ ...x, load: 'delta', delta: { column: 'A' }, target: { ...x.target, missing: 'flag' } })).toEqual([])
  })

  it('saves a delta with what its kind takes, a removal only where it applies', async () => {
    const { cleanInterface } = await import('./interfaces')
    const x = await base()
    expect(cleanInterface({ ...x, load: 'delta', delta: { column: ' RPUPMJ ', kind: 'jdedate', time_column: 'RPUPMT', overlap_minutes: 120 } }))
      .toMatchObject({ load: 'delta', delta: { column: 'RPUPMJ', kind: 'jdedate', time_column: 'RPUPMT', overlap_minutes: 120 } })
    expect(cleanInterface({ ...x, load: 'delta', delta: { column: 'TS', kind: 'timestamp', time_column: 'T' } }).delta).toEqual({ column: 'TS', kind: 'timestamp' })
    const full = cleanInterface({ ...x, load: 'full', delta: { column: 'A' }, override: true, target: { ...x.target, missing: 'delete', missing_column: 'X' } })
    expect(full.load).toBeUndefined()
    expect(full.delta).toBeUndefined()
    expect(full.override).toBe(true)
    expect(full.target.missing).toBe('delete')
    expect(full.target).not.toHaveProperty('missing_column')                                   // a column only to flag
    expect(cleanInterface({ ...x, target: { ...x.target, missing: 'flag', missing_column: ' GONE_AT ' } }).target).toMatchObject({ missing: 'flag', missing_column: 'GONE_AT' })
    expect(cleanInterface({ ...x, target: { ...x.target, missing: 'keep' } }).target).not.toHaveProperty('missing')
    // the rows checked, and a Julian flag: kept with what they apply to only
    const own = cleanInterface({ ...x, target: { ...x.target, missing: 'flag', missing_column: 'ITEXDJ', missing_kind: 'jdedate', missing_where: " ITY56ORIG = 'jde' " } }).target
    expect(own).toMatchObject({ missing: 'flag', missing_column: 'ITEXDJ', missing_kind: 'jdedate', missing_where: "ITY56ORIG = 'jde'" })
    const del = cleanInterface({ ...x, target: { ...x.target, missing: 'delete', missing_kind: 'jdedate', missing_where: "origin = 'jde'" } }).target
    expect(del).toMatchObject({ missing: 'delete', missing_where: "origin = 'jde'" })
    expect(del).not.toHaveProperty('missing_kind')                                              // a flag's only
    expect(cleanInterface({ ...x, target: { ...x.target, missing: 'keep', missing_where: "origin = 'jde'" } }).target).not.toHaveProperty('missing_where')
    expect(cleanInterface({ ...x, target: { ...x.target, mode: 'append', missing: 'delete' } }).target).not.toHaveProperty('missing')
    // an API source's delta is its {{SINCE}}: no column kept
    const api = cleanInterface({ ...x, load: 'delta', delta: { column: 'A', overlap_minutes: 30 }, source: { pool: '', kind: 'api', connector: 'c', endpoint: 'e', params: { FROM: '{{SINCE}}' } } })
    expect(api.delta).toEqual({ overlap_minutes: 30 })
  })

  it('reads a table through a database link', async () => {
    const { splitLink, withLink, dblinkOptions } = await import('./interfaces')
    expect(splitLink('#SCHEMA.DTA#.F0101#DBLINK.DTA#')).toEqual({ table: '#SCHEMA.DTA#.F0101', link: '#DBLINK.DTA#' })
    expect(splitLink('PRODDTA.F0101@JDEPROD.WORLD')).toEqual({ table: 'PRODDTA.F0101', link: '@JDEPROD.WORLD' })
    expect(splitLink('F0101')).toEqual({ table: 'F0101', link: '' })
    expect(withLink('#SCHEMA.DTA#.F0101', '#DBLINK.DTA#')).toBe('#SCHEMA.DTA#.F0101#DBLINK.DTA#')
    expect(withLink('', '#DBLINK.DTA#')).toBe('')
    expect(dblinkOptions({ SY: '@ORCLPROD', DTA: '' })).toEqual([
      { value: '#DBLINK.DTA#', label: 'DTA', cells: [''] }, { value: '#DBLINK.SY#', label: 'SY', cells: ['@ORCLPROD'] }])
  })
})

describe('the interfaces list', () => {
  const mk = (label: string, app: string | null, table: string): InterfaceDef => ({ ...newInterface('p'), label, app, source: { pool: 'jde', table }, target: { pool: 'nub', table: table.toLowerCase() } })
  const all = { b: mk('Receivables', 'nomaubl', 'F03B11'), a: mk('Address book', 'nomaubl', 'F0101'), c: mk('Users', 'nomasx1', 'F0092'), d: mk('Loose', null, 'X') }
  it('offers the applications named, the interfaces of none last', () => {
    expect(interfaceApps(all)).toEqual(['nomasx1', 'nomaubl', ''])
    expect(interfaceApps({ a: all.a })).toEqual(['nomaubl'])
  })
  it('lists one application, by name, found by name, source or target', () => {
    expect(interfaceList(all, 'nomaubl', '').map(([id]) => id)).toEqual(['a', 'b'])
    expect(interfaceList(all, 'nomaubl', 'f03b').map(([id]) => id)).toEqual(['b'])
    expect(interfaceList(all, 'nomaubl', 'ADDRESS').map(([id]) => id)).toEqual(['a'])
    expect(interfaceList(all, '', '').map(([id]) => id)).toEqual(['d'])
  })
})

describe('the columns read, ticked', () => {
  const cols = ['t.ABAN8', 'ABALPH', 'j1.ALCTY1', 'a.X AS NAME', 'UPPER(t.ABTAX)']
  it('reads what is ticked per table, the rest as expressions', () => {
    expect(pickedOf(cols, 't')).toEqual(['ABAN8', 'ABALPH'])
    expect(pickedOf(cols, 'j1')).toEqual(['ALCTY1'])
    expect(expressionsOf(cols, ['t', 'j1'])).toEqual(['a.X AS NAME', 'UPPER(t.ABTAX)'])
    expect(pickedOf(undefined, 't')).toEqual([])
  })
  it('ticks and unticks one, every one, none — the expressions kept', () => {
    expect(tickColumn(cols, 't', 'abtax', true)).toEqual([...cols, 't.abtax'])
    expect(tickColumn(cols, 't', 'abalph', false)).toEqual(['t.ABAN8', 'j1.ALCTY1', 'a.X AS NAME', 'UPPER(t.ABTAX)'])
    expect(tickAll(cols, 't', ['ABAN8', 'ABALPH', 'ABAT1'], true)).toEqual([...cols, 't.ABAT1'])
    expect(tickAll(cols, 't', [], false)).toEqual(['j1.ALCTY1', 'a.X AS NAME', 'UPPER(t.ABTAX)'])
  })
  it('finds a column by its name or label', () => {
    const list = [{ name: 'ABAN8', label: 'Address Number' }, { name: 'ABALPH', label: 'Alpha Name' }, { name: 'ABUSER' }]
    expect(findColumns(list, 'alpha').map((c) => c.name)).toEqual(['ABALPH'])
    expect(findColumns(list, 'ab').length).toBe(3)
    expect(findColumns(list, ' ').length).toBe(3)
  })
})
