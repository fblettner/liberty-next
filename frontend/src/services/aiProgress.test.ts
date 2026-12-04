import { describe, expect, it } from 'vitest'
import en from '../locales/en'
import { elapsedText, phaseOf, STEP_TOOLS, stepKey, visibleSteps } from './aiProgress'

describe('aiProgress', () => {
  it('says each framework tool in words, any other by its name', () => {
    expect(stepKey('sql_query')).toBe('chat.step.sql_query')
    expect(stepKey('nomajde_xref')).toBe('chat.step.other')
    const said = en.chat.step as Record<string, string>
    for (const name of STEP_TOOLS) expect(said[name], name).toBeTruthy()
    expect(said.other).toContain('{{name}}')
  })

  it('counts the time as m:ss, h:mm:ss past an hour', () => {
    expect(elapsedText(0)).toBe('0:00')
    expect(elapsedText(65_400)).toBe('1:05')
    expect(elapsedText(3_725_000)).toBe('1:02:05')
    expect(elapsedText(-5)).toBe('0:00')
  })

  it('knows the phase: a tool running, writing, thinking', () => {
    expect(phaseOf([], false)).toBe('thinking')
    expect(phaseOf([{ ok: true }, { ok: null }], true)).toBe('tool')
    expect(phaseOf([{ ok: true }], true)).toBe('writing')
    expect(phaseOf([{ ok: false }], false)).toBe('thinking')
  })

  it('shows the last steps and counts the earlier ones', () => {
    expect(visibleSteps([1, 2, 3], 6)).toEqual({ hidden: 0, shown: [1, 2, 3] })
    expect(visibleSteps([1, 2, 3, 4, 5, 6, 7, 8], 6)).toEqual({ hidden: 2, shown: [3, 4, 5, 6, 7, 8] })
  })
})
