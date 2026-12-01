import { describe, expect, it } from 'vitest'
import { joinCodes, splitCodes } from './multiCodes'

describe('multiCodes', () => {
  it('reads the codes of a value', () => {
    expect(splitCodes('errorTech, terminal,,')).toEqual(['errorTech', 'terminal'])
    expect(splitCodes(null)).toEqual([])
    expect(splitCodes('A|B', '|')).toEqual(['A', 'B'])
  })
  it('writes the codes back once each, in their order', () => {
    expect(joinCodes(['terminal', 'errorTech', 'terminal'])).toBe('terminal,errorTech')
    expect(joinCodes([], '|')).toBe('')
    expect(joinCodes(['A', 'B'], '|')).toBe('A|B')
  })
})
