import { afterEach, describe, expect, it, vi } from 'vitest'
import { askAssistant, askPlan, askQuestion, subscribeAsk, takeAsk } from './askAssistant'

afterEach(() => { takeAsk() })

describe('askQuestion', () => {
  const row: Record<string, unknown> = { RULE: 'R12', MESSAGE: 'Missing tax', DOC: 9012, DCT: 'RI', EMPTY: null }
  const resolve = (name: string) => (name === '#POOL#' ? 'PD920' : row[name])

  it('fills the template from the row, the built-ins and the chain', () => {
    expect(askQuestion('Help me understand this error: rule {RULE}, message {MESSAGE}, document {DOC} {DCT} on #POOL#', resolve))
      .toBe('Help me understand this error: rule R12, message Missing tax, document 9012 RI on PD920')
  })
  it('leaves a missing value empty and takes out the blank lines it leaves', () => {
    expect(askQuestion('  Why?\n{EMPTY}\n\n\n{UNKNOWN}\nRule {RULE}   \n', resolve)).toBe('Why?\n\nRule R12')
  })
})

describe('askAssistant', () => {
  it('tells the subscribers and keeps the question until it is taken', () => {
    const seen = vi.fn()
    const stop = subscribeAsk(seen)
    expect(askAssistant('  Why is it blocked?  ')).toBe(true)
    expect(seen).toHaveBeenCalledWith({ question: 'Why is it blocked?', send: true })
    expect(takeAsk()).toEqual({ question: 'Why is it blocked?', send: true })
    expect(takeAsk()).toBeNull()                                        // taken once
    stop()
    askAssistant('Again', { send: false })
    expect(seen).toHaveBeenCalledTimes(1)                               // no longer subscribed
    expect(takeAsk()).toEqual({ question: 'Again', send: false })
  })
  it('asks nothing for a blank question', () => {
    const seen = vi.fn()
    const stop = subscribeAsk(seen)
    expect(askAssistant('   ')).toBe(false)
    expect(seen).not.toHaveBeenCalled()
    expect(takeAsk()).toBeNull()
    stop()
  })
  it('keeps the last question when two are asked before the chat takes one', () => {
    askAssistant('first'); askAssistant('second')
    expect(takeAsk()?.question).toBe('second')
  })
})

describe('askPlan', () => {
  const r = { question: 'q', send: true }
  it('starts a new conversation when one is under way, and sends', () => {
    expect(askPlan(r, { busy: false, available: true, hasConversation: true })).toEqual({ fresh: true, send: true })
    expect(askPlan(r, { busy: false, available: true, hasConversation: false })).toEqual({ fresh: false, send: true })
  })
  it('leaves the question in the input when asked so, or when the assistant cannot answer', () => {
    expect(askPlan({ ...r, send: false }, { busy: false, available: true, hasConversation: true })).toEqual({ fresh: true, send: false })
    expect(askPlan(r, { busy: false, available: false, hasConversation: false })).toEqual({ fresh: false, send: false })
  })
  it('interrupts nothing while an answer is coming', () => {
    expect(askPlan(r, { busy: true, available: true, hasConversation: true })).toEqual({ fresh: false, send: false })
  })
})
