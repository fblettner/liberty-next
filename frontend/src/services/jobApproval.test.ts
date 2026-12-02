import { describe, expect, it } from 'vitest'
import { argLines, argText, isAwaiting, keptByApprovalFilter } from './jobApproval'

describe('jobApproval helpers', () => {
  it('knows a job awaiting approval and filters on it', () => {
    const awaiting = { status: 'awaiting' as const, steps: ['go'] }
    const approved = { status: 'approved' as const, steps: ['go'], source: 'approval' as const }
    expect(isAwaiting(awaiting) && !isAwaiting(approved) && !isAwaiting(null) && !isAwaiting(undefined)).toBe(true)
    expect(keptByApprovalFilter(awaiting, 'awaiting')).toBe(true)
    expect(keptByApprovalFilter(approved, 'awaiting')).toBe(false)
    expect(keptByApprovalFilter(null, 'awaiting')).toBe(false)
    expect(keptByApprovalFilter(null, '')).toBe(true)
    expect(keptByApprovalFilter(null, 'failed')).toBe(true)
  })
  it('says the arguments a step is called with, the step over the job', () => {
    expect(argText('x')).toBe('x')
    expect(argText(3)).toBe('3')
    expect(argText({ a: [1] })).toBe('{"a":[1]}')
    expect(argLines({ name: 'go', type: 'python', definition: {}, op_kwargs: { b: 'two', a: 1 }, job_params: { a: 0, c: true } }))
      .toEqual(['a = 1', 'b = two', 'c = true'])
    expect(argLines({ name: 'go', type: 'file_load', definition: {} })).toEqual([])
  })
})
