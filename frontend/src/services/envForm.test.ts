import { describe, expect, it } from 'vitest'
import { fieldsOf, missingOf, urlOf } from './envForm'

describe('an environment part as fields', () => {
  it('reads a database and writes it back, Oracle by its service', () => {
    const f = fieldsOf('oracle+oracledb://JDE@db.example.com:1521/?service_name=JDEPY', 'database', ['oracle'])
    expect(f).toEqual({ kind: 'oracle', host: 'db.example.com', port: '1521', target: 'JDEPY', secure: true, user: 'JDE' })
    expect(urlOf(f)).toBe('oracle+oracledb://JDE@db.example.com:1521/?service_name=JDEPY')
    expect(urlOf({ ...f, kind: 'mssql', port: '1433', target: 'JDE_PY' })).toBe('mssql+pymssql://JDE@db.example.com:1433/JDE_PY')
  })
  it('reads a server with its account and path, hides nothing it was not given, writes http when asked', () => {
    const f = fieldsOf('https://liberty:***@ais.example.com:7077/jderest/v2', 'server', [])
    expect(f).toEqual({ kind: 'http', host: 'ais.example.com', port: '7077', target: 'jderest/v2', secure: true, user: 'liberty' })
    expect(urlOf({ ...f, secure: false, port: '', target: '/bcs/' })).toBe('http://liberty@ais.example.com/bcs/')
    expect(urlOf({ ...f, user: '' })).toBe('https://ais.example.com:7077/jderest/v2')
  })
  it('starts a new part from its first kind, and says what is missing', () => {
    const f = fieldsOf('', 'database', ['oracle', 'mssql'])
    expect(f.kind).toBe('oracle')
    expect(f.port).toBe('1521')
    expect(missingOf(f)).toEqual(['host', 'target'])
    expect(missingOf(fieldsOf('', 'server', []))).toEqual(['host'])
  })
})
