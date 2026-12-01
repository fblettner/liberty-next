import { describe, expect, it } from 'vitest'
import { fillText, found, inChip, pickedRow, readerChips, readerGroups, textBlocks, type Describe } from './reader'

const PHASES: Record<string, string> = { transmission: 'Transmission', processing: 'Processing' }
const describe_: Describe = (c, v) => (c === 'PHASE' ? { text: PHASES[String(v)] ?? String(v ?? ''), tone: v === 'processing' ? 'orange' : 'blue' }
  : { text: v === null || v === undefined ? '' : String(v) })
const rows = [
  { CODE: '200', NAME: 'Submitted', PHASE: 'transmission', MANDATORY: 'true', WHO: 'PA-E' },
  { CODE: '204', NAME: 'In hand', PHASE: 'processing', MANDATORY: 'false', WHO: 'BUYER' },
  { CODE: '205', NAME: 'Approved', PHASE: 'processing', MANDATORY: 'false', WHO: null },
]

describe('fillText', () => {
  it('fills a template with what each column says, or gives a column alone', () => {
    expect(fillText('{CODE} · {NAME}', rows[0], describe_)).toBe('200 · Submitted')
    expect(fillText('PHASE', rows[1], describe_)).toBe('Processing')
    expect(fillText('{WHO} · {code}', rows[2], describe_)).toBe('205')
    expect(fillText('', rows[0], describe_)).toBe('')
  })
})

describe('readerChips', () => {
  const yes = (c: string) => (c === 'MANDATORY' ? 'true' : null)
  const chips = readerChips(rows, ['PHASE', 'MANDATORY', 'WHO'], describe_, yes, (c) => c.toLowerCase())
  it('gives one chip per value of a coded column with its count, and one for a yes / no column', () => {
    expect(chips.map((c) => [c.label, c.count])).toEqual([['Transmission', 1], ['Processing', 2], ['mandatory', 1], ['PA-E', 1], ['BUYER', 1]])
    expect(chips[1].tone).toBe('orange')
  })
  it('filters the rows on a chip', () => {
    expect(rows.filter((r) => inChip(r, chips[1])).map((r) => r.CODE)).toEqual(['204', '205'])
    expect(rows.filter((r) => inChip(r, chips[2])).map((r) => r.CODE)).toEqual(['200'])
    expect(rows.filter((r) => inChip(r, null))).toHaveLength(3)
  })
  it('offers no chip for a column with one value', () => {
    expect(readerChips([rows[1], rows[2]], ['PHASE'], describe_, () => null, (c) => c)).toEqual([])
  })
})

describe('found / readerGroups / pickedRow', () => {
  it('finds a word in a value or in what a coded value says', () => {
    expect(rows.filter((r) => found(r, 'buyer', describe_)).map((r) => r.CODE)).toEqual(['204'])
    expect(rows.filter((r) => found(r, 'transmis', describe_)).map((r) => r.CODE)).toEqual(['200'])
  })
  it('gathers the rows under the values of a column, in order', () => {
    expect(readerGroups(rows, 'PHASE', describe_).map((g) => [g.title, g.rows.length])).toEqual([['Transmission', 1], ['Processing', 2]])
    expect(readerGroups(rows, null, describe_)).toHaveLength(1)
  })
  it('shows the picked record while it is listed, else the first', () => {
    const key = (r: Record<string, unknown>) => String(r.CODE)
    expect(pickedRow(rows, '204', key)?.CODE).toBe('204')
    expect(pickedRow(rows, '999', key)?.CODE).toBe('200')
  })
})

describe('textBlocks', () => {
  it('keeps paragraphs and makes a list of bullet lines', () => {
    expect(textBlocks('First line\nsame paragraph\n\n- one\n• two')).toEqual([
      { kind: 'p', text: 'First line\nsame paragraph' }, { kind: 'list', items: ['one', 'two'] }])
  })
  it('reads a pairs column as names and texts', () => {
    expect(textBlocks('PA-E = Transmit flow 1\nSELLER = Nothing to do', 'pairs')).toEqual([
      { kind: 'pairs', items: [{ name: 'PA-E', text: 'Transmit flow 1' }, { name: 'SELLER', text: 'Nothing to do' }] }])
  })
  it('gives nothing for an empty text', () => {
    expect(textBlocks('  ')).toEqual([])
  })
})
