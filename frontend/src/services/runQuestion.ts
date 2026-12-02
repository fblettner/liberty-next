// The question the nomaflow run page hands the assistant about a failure ("Ask the assistant", services/askAssistant):
// which step failed, of which job, with the run's facts — its id, when it started, the environment, the error's
// telling line. The texts come from the caller's translation (`say`), so the question is in the user's language.
// No React here.
import { skippedOnPurpose } from './runSteps'

export interface RunFacts {
  id: string
  job_id: string
  state: string
  started_at: string | null
  pool?: string | null
  error_message: string | null
}

export interface StepFacts {
  step_index: number
  step_name: string
  step_type: string
  attempt: number
  state: string
  error_message: string | null
}

/** A translation: a key and its values → the text (i18next's `t`). */
export type Say = (key: string, values: Record<string, string | number>) => string

/** The longest error line handed over; the assistant reads the rest in the run's log if it needs it. */
export const ERROR_MAX = 500

/** The telling line of an error: a Python traceback's last line (the exception), else its first non-blank line;
 *  cut at *max* characters. Empty when there is no error. */
export function errorLine(message: string | null | undefined, max = ERROR_MAX): string {
  const lines = (message ?? '').split('\n').map((l) => l.trim()).filter(Boolean)
  if (lines.length === 0) return ''
  const line = lines[0].startsWith('Traceback (most recent call last)') ? lines[lines.length - 1] : lines[0]
  return line.length > max ? `${line.slice(0, max - 1)}…` : line
}

/** A step that failed — not one left out on purpose, nor one canceled after an earlier failure. */
export function stepFailed(step: StepFacts): boolean {
  return step.state === 'FAILED' && !skippedOnPurpose(step)
}

/** The step a failed run is asked about: the last failed attempt of the last failed step; null when no step failed
 *  (the run failed before or around its steps). */
export function failedStep<S extends StepFacts>(steps: S[]): S | null {
  let found: S | null = null
  for (const s of steps) {
    if (!stepFailed(s)) continue
    if (!found || s.step_index > found.step_index || (s.step_index === found.step_index && s.attempt >= found.attempt)) found = s
  }
  return found
}

/** The question about a failed *run* — or about one failed *step* of it when given: what failed, then the run's facts,
 *  the environment when the run had one, and the error's line (the step's, else the run's). */
export function runQuestion(run: RunFacts, step: StepFacts | null, say: Say): string {
  const lines = [step
    ? say('nomaflow.run.askStep', { step: step.step_name, type: step.step_type, job: run.job_id })
    : say('nomaflow.run.askRun', { job: run.job_id })]
  lines.push(say('nomaflow.run.askFacts', { run: run.id, started: run.started_at ?? '—', attempt: step?.attempt ?? 1 }))
  if (run.pool) lines.push(say('nomaflow.run.askPool', { pool: run.pool }))
  const error = errorLine(step?.error_message) || errorLine(run.error_message)
  if (error) lines.push(say('nomaflow.run.askError', { error }))
  return lines.join('\n')
}
