import { describe, expect, it } from 'vitest'
import { connectorLink, insideRoute, jobValues } from './deepLinks'

describe('links that open a page on something', () => {
  it("reads a job's values from its own address only", () => {
    expect(jobValues('/job/xref-object', '?object_id=P01012&apps_id=1', 'xref-object')).toEqual({ object_id: 'P01012', apps_id: '1' })
    expect(jobValues('/job/another', '?object_id=P01012', 'xref-object')).toEqual({})
    expect(jobValues('/job/xref-object', '', 'xref-object')).toEqual({})
    expect(jobValues('/job/with%20space', '?a=b', 'with space')).toEqual({ a: 'b' })
  })
  it('reads what the Connectors page is asked to open', () => {
    expect(connectorLink('/liberty/connectors', '?connector=ais_connection&create=application&q=P01012')).toEqual({ connector: 'ais_connection', create: 'application', q: 'P01012' })
    expect(connectorLink('/liberty/connectors', '?connector=ais_connection')).toEqual({ connector: 'ais_connection' })
    expect(connectorLink('/liberty/connectors', '?connector=x&q=lost')).toEqual({ connector: 'x' })      // a text without a generator means nothing
    expect(connectorLink('/liberty/connectors', '')).toBeNull()
    expect(connectorLink('/liberty/screens', '?connector=x')).toBeNull()
  })
})

describe('an endpoint of an API connector', () => {
  it('is opened by a link to the Connectors page', async () => {
    const { connectorLink, endpointLink } = await import('./deepLinks')
    const link = endpointLink('nomaubl', 'statuses')
    expect(link).toBe('/liberty/connectors?connector=nomaubl&endpoint=statuses')
    const [path, search] = link.split('?')
    expect(connectorLink(path, `?${search}`)).toEqual({ connector: 'nomaubl', endpoint: 'statuses' })
  })
  it('a lookup is offered the endpoints that answer rows, by label', async () => {
    const { rowEndpoints } = await import('./deepLinks')
    expect(rowEndpoints([
      { name: 'statuses', label: 'Statuses', rows_field: 'rows' }, { name: 'build_info', label: 'Version' },
      { name: 'save', rows_field: 'rows', writable: true }, { name: 'documents', rows_field: 'documents' },
    ])).toEqual([{ value: 'documents', label: 'documents', mono: 'documents' }, { value: 'statuses', label: 'Statuses', mono: 'statuses' }])
    expect(rowEndpoints(undefined)).toEqual([])
  })
})

describe('a route a link opens inside Liberty', () => {
  it('keeps a path of the application, refuses another site', () => {
    expect(insideRoute('/app/nomafile/files?space=3&path=a/b')).toBe('/app/nomafile/files?space=3&path=a/b')
    expect(insideRoute(' /screen/app/users ')).toBe('/screen/app/users')
    for (const bad of ['app/x', '//evil.example/x', '/\\evil', 'https://x', '/javascript:alert(1)', '/a\nb', '', null, undefined]) expect(insideRoute(bad)).toBeNull()
  })
})
