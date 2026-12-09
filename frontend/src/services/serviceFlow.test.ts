import { describe, expect, it } from 'vitest'
import { answerNames, checkKinds, isGroup, shortSource, sourceName, stepChecks, stepsInside, takesValue } from './serviceFlow'

describe('serviceFlow', () => {
  it("reads an endpoint step's checks in the order they run", () => {
    const step = {
      id: 'invoice', type: 'call_api', connector: 'ais', endpoint: 'stack_add',
      expect: { source: 'this.first_row.currentApp', operator: 'contains', value: 'W03B11C' }, expect_message: 'Not accepted',
      again_when: { source: 'this.first_row.currentApp', operator: 'contains', value: 'W03B11A' }, again_endpoint: 'stack_press',
    }
    expect(stepChecks(step)).toEqual([
      { kind: 'again', source: 'this.first_row.currentApp', operator: 'contains', value: 'W03B11A', detail: 'stack_press' },
      { kind: 'expect', source: 'this.first_row.currentApp', operator: 'contains', value: 'W03B11C', detail: 'Not accepted' },
    ])
    expect(stepChecks({ id: 'q', type: 'run_query', expect: { source: 'x' } })).toEqual([])
    expect(stepChecks({ id: 'c', type: 'call_api', expect: { source: 'this.warnings' } })[0].operator).toBe('truthy')
  })
  it('shortens a source read on its own step', () => {
    expect(shortSource('this.first_row.currentApp')).toBe('currentApp')
    expect(shortSource('this.warnings')).toBe('warnings')
    expect(shortSource('invoice.first_row.DOC')).toBe('invoice.first_row.DOC')
  })
  it('counts the steps a group holds, nested ones too', () => {
    const group = { type: 'if', then_steps: [{ type: 'call_api' }, { type: 'if', else_steps: [{ type: 'fail' }] }], else_steps: [{ type: 'fail' }] }
    expect(stepsInside(group)).toBe(4)
    expect(isGroup(group)).toBe(true)
    expect(isGroup({ type: 'call_api' })).toBe(false)
  })
  it('names an answer by what the endpoint calls it', () => {
    const map = { form_on_top: 'currentApp', stack: 'stackId' }
    expect(answerNames(map)).toEqual([
      { value: 'this.mapped.form_on_top', label: 'form on top', path: 'currentApp' },
      { value: 'this.mapped.stack', label: 'stack', path: 'stackId' },
    ])
    expect(sourceName('this.mapped.form_on_top', map)).toBe('form on top')
    expect(sourceName('this.first_row.currentApp', map)).toBe('form on top')       // the path it names
    expect(sourceName('this.first_row.DOC', map)).toBe('DOC')
    expect(sourceName('this.warnings', null)).toBe('warnings')
  })
  it('says which checks a step has and which tests take a value', () => {
    expect(checkKinds('call_api')).toEqual({ again: true, expect: true })
    expect(checkKinds('run_query')).toEqual({ again: false, expect: true })
    expect(checkKinds('notify')).toEqual({ again: false, expect: false })
    expect(takesValue('contains')).toBe(true)
    expect(takesValue('has_rows')).toBe(false)
  })
})
