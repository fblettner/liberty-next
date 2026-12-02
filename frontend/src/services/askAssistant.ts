// A question handed to the assistant from somewhere else than the chat: a screen's action
// (`ask_assistant`: "Help me understand this error: rule {RULE}…", filled from the row) or an
// application's page (`sdk.askAssistant`). The asker calls `askAssistant`; the layout, subscribed,
// opens the chat drawer; the chat takes the question (`takeAsk`) and sends it in a new conversation
// — or leaves it in its input (`send: false`). One question waits at a time: a second one before the
// chat took the first replaces it. No React here.
import { fillTextTemplate } from './urlTemplate'

export interface AskRequest {
  question: string
  /** send at once (true), or put in the chat's input for the user to complete */
  send: boolean
}

let waiting: AskRequest | null = null
const listeners = new Set<(r: AskRequest) => void>()

/** The question an action asks: its template filled from the firing context (a column of the row,
 *  `{INPUT.x}`, `{step.first_row.col}`, `#POOL#`) as a message's is, the blank lines a missing value
 *  leaves taken out. */
export function askQuestion(template: string, resolve: (name: string) => unknown): string {
  return fillTextTemplate(template, resolve)
    .split('\n').map((l) => l.trimEnd()).join('\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
}

/** Hand *question* to the assistant: the chat drawer opens on it. False (and nothing happens) when the
 *  question is blank. */
export function askAssistant(question: string, opts?: { send?: boolean }): boolean {
  const q = (question ?? '').trim()
  if (!q) return false
  waiting = { question: q, send: opts?.send !== false }
  for (const fn of [...listeners]) fn(waiting)
  return true
}

/** Called with each question asked (the layout opens the drawer; an open chat takes it). */
export function subscribeAsk(fn: (r: AskRequest) => void): () => void {
  listeners.add(fn)
  return () => { listeners.delete(fn) }
}

/** The question waiting, taken (the next call answers null until another is asked). */
export function takeAsk(): AskRequest | null {
  const r = waiting
  waiting = null
  return r
}

/** What the chat does with a question asked: a NEW conversation when one is under way (the earlier one
 *  stays in the history), sent at once when asked so and the assistant can answer — else left in the
 *  input. While an answer is still coming nothing is interrupted: the question waits in the input. */
export function askPlan(r: AskRequest, chat: { busy: boolean; available: boolean; hasConversation: boolean }): { fresh: boolean; send: boolean } {
  if (chat.busy) return { fresh: false, send: false }
  return { fresh: chat.hasConversation, send: r.send && chat.available }
}
