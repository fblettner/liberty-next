import { describe, expect, it } from 'vitest'
import { insertName } from './insertName'

describe('insertName', () => {
  it('puts the name in braces where the cursor is, or over the selection', () => {
    expect(insertName('Facture  rejetée', 'doc', 8, 8)).toEqual({ text: 'Facture {doc} rejetée', cursor: 13 })
    expect(insertName('Status: X', 'status', 8, 9)).toEqual({ text: 'Status: {status}', cursor: 16 })
  })
  it('goes at the end without a cursor, and never doubles the braces', () => {
    expect(insertName('Hello ', '{kco}')).toEqual({ text: 'Hello {kco}', cursor: 11 })
  })
})
