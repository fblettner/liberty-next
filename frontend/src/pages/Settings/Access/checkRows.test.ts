import { describe, expect, it } from 'vitest'
import { givenBy, layOut, verdict, type CheckAnswer, type CheckEntry } from './checkRows'

const e = (id: string, parent: string | null, extra: Partial<CheckEntry> = {}): CheckEntry =>
  ({ id, parent, label: id, type: 'screen', state: 'works', ...extra })

const answer: CheckAnswer = {
  app: 'shop', superuser: false, entries: [
    e('overview', null, { type: 'dashboard', level: 'read' }),
    e('reviews', null, { type: 'folder' }),
    e('synthesis', 'reviews', { type: 'page', level: 'read' }),
    e('omw', 'reviews', { state: 'hidden' }),
    e('dev', null, { type: 'folder', state: 'hidden' }),
    e('objects', 'dev', { state: 'hidden' }),
    e('health', 'reviews', { state: 'partial', cannot_read: ['Restart'] }),
  ],
}

describe('checkRows', () => {
  it('lays the shown entries out as the sidebar, the hidden ones apart (a hidden folder once)', () => {
    const { rows, hidden } = layOut(answer)
    expect(rows.map((r) => [r.entry.id, r.depth, r.folder])).toEqual([
      ['overview', 0, false], ['reviews', 0, true], ['synthesis', 1, false], ['health', 1, false],
    ])
    expect(hidden.map((x) => x.id)).toEqual(['omw', 'dev'])
  })

  it('says whether an entry works, and at which level', () => {
    expect(verdict(e('a', null, { level: 'read' }), false)).toBe('works-read')
    expect(verdict(e('a', null, { level: 'change' }), false)).toBe('works-change')
    expect(verdict(e('a', null, { level: 'read', cannot_change: ['Save'] }), false)).toBe('read-not-change')
    expect(verdict(e('a', null, { state: 'partial' }), false)).toBe('partial')
    expect(verdict(e('f', null, { type: 'folder' }), true)).toBe('none')
  })

  it('names the roles giving "read and change" first', () => {
    expect(givenBy(e('a', null, { given_by: [{ role: 'b', level: 'read' }, { role: 'z', level: 'change' }, { role: 'a', level: 'read' }] })))
      .toEqual(['z', 'a', 'b'])
  })
})
