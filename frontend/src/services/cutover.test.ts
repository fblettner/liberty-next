import { describe, expect, it } from 'vitest'
import { closed, duration, fromPicker, groups, late, plus, runOf, say, toPicker, when } from './cutover'

describe('cutover: times and durations', () => {
  it('shows minutes as hours, days from two days', () => {
    expect(duration(0)).toBe('0 h 00')
    expect(duration(125)).toBe('2 h 05')
    expect(duration(2910)).toBe('2 d')
    expect(plus(330)).toBe('T+5:30')
  })
  it('takes a picked moment back to ISO and shows it again', () => {
    const iso = fromPicker('2027-03-05 20:00:00')
    expect(iso.endsWith('Z')).toBe(true)
    expect(toPicker(iso)).toBe('2027-03-05 20:00:00')
    expect(fromPicker('')).toBe('')
    expect(toPicker(null)).toBe('')
  })
})

describe('cutover: a task', () => {
  it('says the text in the session language, the other one when missing', () => {
    const t = { title: 'Stop', title_fr: 'Arrêt', section: 'Freeze', section_fr: '' }
    expect(say(true).title(t)).toBe('Arrêt')
    expect(say(false).title(t)).toBe('Stop')
    expect(say(true).section(t)).toBe('Freeze')
    expect(say(true).phase({ label: 'Prep', fr: 'Prép', when: 'before' })).toBe('Prép')
  })
  it('is late when not done and its moment passed', () => {
    const now = '2027-03-06T00:00:00.000Z'
    expect(late({ status: 'todo', due: '2027-03-05T00:00:00Z' }, now)).toBe(true)
    expect(late({ status: 'done', due: '2027-03-05T00:00:00Z' }, now)).toBe(false)
    expect(late({ status: 'in_progress', timeline: { end_at: '2027-03-07T00:00:00Z' } }, now)).toBe(false)
    expect(closed({ status: 'skipped' })).toBe(true)
    expect(when({ timeline: { start_at: 'a' }, due: 'b' })).toBe('a')
  })
  it('groups tasks by phase and section, in their order', () => {
    const g = groups([{ phase: 0, section: 'A' }, { phase: 0, section: 'A' }, { phase: 1, section: 'A' }])
    expect(g.map((x) => x.tasks.length)).toEqual([2, 1])
  })
  it('reads the run a notification opens', () => {
    expect(runOf('?run=22')).toBe(22)
    expect(runOf('?run=x')).toBeNull()
    expect(runOf('')).toBeNull()
  })
})
