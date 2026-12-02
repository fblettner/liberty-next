import { describe, expect, it } from 'vitest'
import { actionsOf, badgeText, firstLine, libertyRow, markableSources, mergeRows, sourceRow, totalUnread, withRead } from './bell'
import type { Notification, NoticeSource, SourceNotice } from '../types/notifications'

const own = (id: string, at: string | null, read = false): Notification => ({
  id, username: 'ana', rule: null, subject: `Liberty ${id}`, body: '\n  Step failed\nmore', link: null, payload: {}, created_at: at, read, read_at: null,
})
const notice = (id: string, at: string, over: Partial<SourceNotice> = {}): SourceNotice => ({
  id, subject: `Invoice ${id}`, body: 'Rejected by the buyer.\nDetail', at, read: false, link: `/app/nomaubl/invoices?doc=${id}`,
  meta: ['1002 · RI · 00001'], failed: 0, ran: 0, ...over,
})
const nomaubl: NoticeSource = { app: 'nomaubl', label: 'NomaUBL', inbox: '/screen/nomaubl/notifications', read: true, read_all: true }

describe('the bell', () => {
  it('says the first line of a message', () => {
    expect(firstLine('\n  Step failed\nmore')).toBe('Step failed')
    expect(firstLine(null)).toBe('')
    expect(firstLine('one')).toBe('one')
  })

  it('says what the actions did', () => {
    expect(actionsOf(0, 0)).toBeNull()
    expect(actionsOf(0, 2)).toEqual({ tone: 'green', failed: 0, ran: 2 })
    expect(actionsOf(1, 2)).toEqual({ tone: 'red', failed: 1, ran: 2 })
    expect(actionsOf(3, 0)).toEqual({ tone: 'red', failed: 3, ran: 3 })     // never fewer ran than failed
  })

  it('tags each row with whose it is', () => {
    const a = libertyRow(own('7', '2026-12-02T08:00:00Z'), 'Liberty')
    expect(a).toMatchObject({ key: ':7', origin: '', tag: 'Liberty', line: 'Step failed', meta: '', actions: null })
    const b = sourceRow(nomaubl, notice('1002', '2026-12-02T09:00:00Z', { failed: 1, ran: 2 }))
    expect(b).toMatchObject({ key: 'nomaubl:1002', origin: 'nomaubl', tag: 'NomaUBL', line: 'Rejected by the buyer.',
      meta: '1002 · RI · 00001', link: '/app/nomaubl/invoices?doc=1002', actions: { tone: 'red', failed: 1, ran: 2 } })
    expect(sourceRow({ app: 'x', label: '' }, notice('1', '', { meta: [' ', 'a', 'b'] }))).toMatchObject({ tag: 'x', at: null, meta: 'a  ·  b' })
  })

  it('lists everything in one, newest first', () => {
    const liberty = [own('1', '2026-12-02T07:00:00Z'), own('2', null)]
    const app = [notice('a', '2026-12-02T09:00:00Z'), notice('b', '2026-12-01T09:00:00Z')].map((n) => sourceRow(nomaubl, n))
    const rows = mergeRows([liberty.map((n) => libertyRow(n, 'Liberty')), app], 10)
    expect(rows.map((r) => r.key)).toEqual(['nomaubl:a', ':1', 'nomaubl:b', ':2'])
    expect(mergeRows([app], 1).map((r) => r.key)).toEqual(['nomaubl:a'])
  })

  it('counts the unread of all', () => {
    expect(totalUnread(2, { nomaubl: { unread: 5 }, other: undefined })).toBe(7)
    expect(totalUnread(0, {})).toBe(0)
    expect([badgeText(0), badgeText(7), badgeText(120)]).toEqual(['', '7', '99+'])
  })

  it('marks a row read, and knows the sources to mark', () => {
    const rows = [sourceRow(nomaubl, notice('a', 'x')), sourceRow(nomaubl, notice('b', 'x'))]
    const next = withRead(rows, (r) => r.key === 'nomaubl:a')
    expect(next.map((r) => r.read)).toEqual([true, false])
    expect(next[1]).toBe(rows[1])
    expect(markableSources([nomaubl, { ...nomaubl, app: 'y', read_all: false }]).map((s) => s.app)).toEqual(['nomaubl'])
  })
})
