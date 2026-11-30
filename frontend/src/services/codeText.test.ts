import { describe, expect, it } from 'vitest'
import { codeFileName, codeFormat, prettyXml } from './codeText'

describe('codeFormat', () => {
  it('knows the formats shown as code', () => {
    expect(codeFormat('XML')).toBe('xml')
    expect(codeFormat('code')).toBe('code')
    expect(codeFormat('textarea')).toBeNull()
    expect(codeFormat(null)).toBeNull()
  })
})

describe('prettyXml', () => {
  it('puts one element per line, indented', () => {
    expect(prettyXml('<?xml version="1.0"?><a><b>1</b><c><d/></c></a>')).toBe(
      ['<?xml version="1.0"?>', '<a>', '  <b>1</b>', '  <c>', '    <d/>', '  </c>', '</a>'].join('\n'))
  })
  it('leaves a text already laid out, and an empty one', () => {
    const laid = '<a>\n  <b>1</b>\n</a>'
    expect(prettyXml(laid)).toBe(laid)
    expect(prettyXml('')).toBe('')
  })
})

describe('codeFileName', () => {
  it('names the file after the record and the field', () => {
    expect(codeFileName(['8001', 'RM', '00020'], 'UBL_XML', 'xml')).toBe('8001_RM_00020_ubl.xml')
    expect(codeFileName([' A/B ', null], 'Run log', 'code')).toBe('A_B_run_log.txt')
    expect(codeFileName([], 'SOURCE', 'xml')).toBe('source.xml')
  })
})
