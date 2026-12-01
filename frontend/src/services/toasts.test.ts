import { describe, expect, it } from 'vitest'
import { pushToast, savedToast, stayMs, type Toast } from './toasts'

describe('savedToast', () => {
  it('says nothing when the server said nothing', () => {
    expect(savedToast('UBL', {})).toBeNull()
    expect(savedToast('UBL', { message: ' ', warnings: null })).toBeNull()
  })
  it('a plain message goes by itself', () => {
    expect(savedToast('UBL', { message: '201 – Deposited' })).toEqual({ tone: 'ok', title: 'UBL', message: '201 – Deposited', lines: undefined, sticky: false })
  })
  it('a warning written on several lines stays one warning', () => {
    const t = savedToast('UBL', { warnings: '[fatal] BR-FR-05: a credit note needs:\n        - a reference; or\n        - a line reference; [error] BR-01: no id' })
    expect(t?.lines).toEqual(['[fatal] BR-FR-05: a credit note needs:\n- a reference; or\n- a line reference', '[error] BR-01: no id'])
  })
  it('warnings are listed and stay until closed', () => {
    const t = savedToast('UBL', { message: '9905 – Validation failed', warnings: '[error] BR-01: no id; [warning] BR-CO-25: no due date' })
    expect(t).toMatchObject({ tone: 'warning', sticky: true, lines: ['[error] BR-01: no id', '[warning] BR-CO-25: no due date'] })
  })
})

describe('pushToast', () => {
  const t = (id: number, sticky = false): Toast => ({ id, tone: 'ok', title: String(id), sticky })
  it('keeps the newest and lets the oldest passing one go first', () => {
    const list = [t(1, true), t(2), t(3), t(4)]
    expect(pushToast(list, t(5)).map((x) => x.id)).toEqual([1, 3, 4, 5])
    expect(pushToast([t(1, true), t(2, true)], t(3, true), 2).map((x) => x.id)).toEqual([2, 3])
  })
})

describe('stayMs', () => {
  it('leaves more time for more words, within bounds', () => {
    expect(stayMs({ title: 'Saved' })).toBe(4250)
    expect(stayMs({ title: 'x', message: Array(200).fill('w').join(' ') })).toBe(12000)
  })
})
