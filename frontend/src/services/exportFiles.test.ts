import { describe, expect, it } from 'vitest'
import { fileBytes, fileName, fileType } from './exportFiles'

describe('exportFiles', () => {
  it('saves a file under the last part of its path', () => {
    expect(fileName('ServiceRequests/SREQ_order.xml')).toBe('SREQ_order.xml')
    expect(fileName('ORCH_order.zip')).toBe('ORCH_order.zip')
  })

  it('gives text as it is and decodes base64', () => {
    expect(fileBytes({ path: 'a.xml', content: '<a/>' })).toBe('<a/>')
    expect(Array.from(fileBytes({ path: 'a.zip', content: 'UEsDBA==', encoding: 'base64' }) as Uint8Array)).toEqual([0x50, 0x4b, 3, 4])
  })

  it('types a file from its extension', () => {
    expect(fileType('Orchestrations/ORCH_order.xml')).toBe('application/xml')
    expect(fileType('ORCH_order.zip')).toBe('application/zip')
    expect(fileType('noext')).toBe('application/octet-stream')
  })
})
