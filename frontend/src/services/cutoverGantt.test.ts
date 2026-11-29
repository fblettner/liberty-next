import { describe, expect, it } from 'vitest'
import { codesOf } from './cutover'
import { dayBands, fitScale, ganttLinks, ganttRows, ganttTicks, initials, nowAt, progressOf, SCALES, shortWhen, tint } from './cutoverGantt'

const task = (code: string, section: string, start: number, end: number, extra: Record<string, unknown> = {}) =>
  ({ id: code, code, phase: 1, section, seq: 0, status: 'todo', after: '', timeline: { start, end, critical: false }, ...extra })

describe('cutover timeline: rows', () => {
  const tasks = [
    task('2.2.01', 'Ledger', 300, 360),
    task('2.1.01', 'Freeze', 0, 120, { status: 'done' }),
    task('2.1.02', 'Freeze', 120, 240, { timeline: { start: 120, end: 240, critical: true } }),
    { id: 'x', code: '1.1', phase: 0, section: 'Before', timeline: null },
  ]
  it('puts each section as a heading spanning its tasks, sections in the order they start', () => {
    const rows = ganttRows(tasks)
    expect(rows.map((r) => (r.kind === 'section' ? `[${r.first.section}]` : r.task.code))).toEqual(['[Freeze]', '2.1.01', '2.1.02', '[Ledger]', '2.2.01'])
    const freeze = rows[0]
    expect(freeze.kind === 'section' && [freeze.start, freeze.end, freeze.count, freeze.done, freeze.critical]).toEqual([0, 240, 2, 1, true])
  })
  it('keeps the critical path alone when asked', () => {
    expect(ganttRows(tasks, true).map((r) => r.key)).toEqual(['s:1|Freeze', 't:2.1.02'])
  })
})

describe('cutover timeline: axis and scale', () => {
  it('picks a step that leaves room for the labels, in T+ without a T0', () => {
    const ticks = ganttTicks(480, 22, null)
    expect(ticks[1].m).toBe(240)                       // 22 px/h → 4 h between labels
    expect(ticks[1].clock).toBe('T+4:00')
    expect(ganttTicks(480, 120, null)[1].m).toBe(60)   // wide: every hour
  })
  it('shows the clock from T0 and the day once', () => {
    const t0 = new Date(2026, 11, 12, 21, 0).toISOString()
    const ticks = ganttTicks(24 * 60, 22, t0)
    expect(ticks[0].clock).toBe('21:00')
    expect(ticks[0].day).not.toBeNull()
    expect(ticks[1].clock).toBe('01:00')
    expect(ticks[1].day).not.toBeNull()                  // the next day's first tick names it…
    expect(ticks[2].day).toBeNull()                      // …the next ones do not
    expect(ticks.filter((x) => x.day).length).toBe(2)
  })
  it('fits a window in a width with the widest level that holds', () => {
    expect(fitScale(48 * 60, 1100)).toBe(22)
    expect(fitScale(100000, 100)).toBe(SCALES[0])
  })
  it('cuts the window into its days', () => {
    const t0 = new Date(2026, 11, 12, 21, 0).toISOString()
    expect(dayBands(t0, 30 * 60)).toEqual([{ start: 0, end: 180 }, { start: 180, end: 1620 }, { start: 1620, end: 1800 }])
    expect(dayBands(null, 600)).toEqual([])
  })
  it('places now in the window only', () => {
    const t0 = '2026-12-12T20:00:00Z'
    expect(nowAt(t0, 600, new Date('2026-12-12T21:30:00Z'))).toBe(90)
    expect(nowAt(t0, 60, new Date('2026-12-12T21:30:00Z'))).toBeNull()
    expect(nowAt(null, 600)).toBeNull()
  })
})

describe('cutover timeline: links', () => {
  it('links a task to what it waits for, critical when both are', () => {
    const rows = ganttRows([
      task('A', 'S', 0, 10, { timeline: { start: 0, end: 10, critical: true } }),
      task('B', 'S', 10, 20, { after: 'A, Z', timeline: { start: 10, end: 20, critical: true } }),
      task('C', 'S', 10, 15, { after: 'A;C' }),
    ])
    expect(ganttLinks(rows)).toEqual([{ from: 'A', to: 'B', critical: true }, { from: 'A', to: 'C', critical: false }])
    expect(codesOf(' a, b;c  d ')).toEqual(['a', 'b', 'c', 'd'])
  })
})

describe('cutover timeline: a task as drawn', () => {
  it('says how much of it is done', () => {
    const tl = { start: 100, end: 200, critical: false }
    expect(progressOf({ status: 'done', timeline: tl }, null)).toBe(1)
    expect(progressOf({ status: 'todo', timeline: tl }, 150)).toBe(0)
    expect(progressOf({ status: 'in_progress', timeline: tl }, 125)).toBe(0.25)
    expect(progressOf({ status: 'in_progress', timeline: tl }, null)).toBe(0.5)
  })
  it('gives its owner two letters and always the same colour', () => {
    expect(initials('Jane Doe')).toBe('JD')
    expect(initials('dba')).toBe('DB')
    expect(initials('j.doe@x.com')).toBe('JD')
    expect(initials('')).toBe('')
    expect(tint('Jane', 7)).toBe(tint('Jane', 7))
  })
  it('says a moment short', () => {
    expect(shortWhen(new Date(2026, 11, 14, 21, 5).toISOString(), 'en')).toBe('Dec 14, 21:05')
    expect(shortWhen(null)).toBe('')
  })
})
