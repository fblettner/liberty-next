import { describe, expect, it } from 'vitest'
import { errorLine, failedStep, runQuestion, stepFailed, type RunFacts, type Say, type StepFacts } from './runQuestion'

// A translation that shows the key and its values, so the test reads what was asked for.
const say: Say = (key, values) => `${key.split('.').pop()}(${Object.entries(values).map(([k, v]) => `${k}=${v}`).join(', ')})`

const run: RunFacts = { id: 'r-42', job_id: 'jde_refresh', state: 'FAILED', started_at: '2026-12-01T06:00:00Z', pool: null, error_message: 'step load failed' }
const step = (over: Partial<StepFacts>): StepFacts => ({ step_index: 1, step_name: 'load', step_type: 'sql_copy', attempt: 1, state: 'SUCCEEDED', error_message: null, ...over })

describe('errorLine', () => {
  it('keeps the first line of an error, the exception of a traceback', () => {
    expect(errorLine('(psycopg.errors.UndefinedTable) relation "f0101" does not exist\nLINE 1: SELECT …')).toBe('(psycopg.errors.UndefinedTable) relation "f0101" does not exist')
    expect(errorLine('Traceback (most recent call last):\n  File "x.py", line 3\nValueError: bad date\n')).toBe('ValueError: bad date')
    expect(errorLine('\n\n  ORA-00942: table or view does not exist  ')).toBe('ORA-00942: table or view does not exist')
  })
  it('says nothing when there is no error, and cuts a long one', () => {
    expect(errorLine(null)).toBe('')
    expect(errorLine('  \n ')).toBe('')
    const cut = errorLine('x'.repeat(900), 100)
    expect(cut).toHaveLength(100)
    expect(cut.endsWith('…')).toBe(true)
  })
})

describe('failedStep', () => {
  it('picks the last failed attempt of the last failed step', () => {
    const steps = [step({ step_index: 1, state: 'FAILED', attempt: 1 }), step({ step_index: 1, state: 'SUCCEEDED', attempt: 2 }),
      step({ step_index: 2, step_name: 'merge', state: 'FAILED', attempt: 1 }), step({ step_index: 2, step_name: 'merge', state: 'FAILED', attempt: 2 }),
      step({ step_index: 3, step_name: 'notify', state: 'CANCELED', error_message: 'skipped: earlier step failed' })]
    expect(failedStep(steps)).toMatchObject({ step_name: 'merge', attempt: 2 })
  })
  it('finds none when no step failed', () => {
    expect(failedStep([step({}), step({ step_index: 2, state: 'CANCELED', error_message: 'skipped: disabled' })])).toBeNull()
    expect(failedStep([])).toBeNull()
  })
  it('reads a step left out on purpose as not failed', () => {
    expect(stepFailed(step({ state: 'FAILED' }))).toBe(true)
    expect(stepFailed(step({ state: 'CANCELED', error_message: 'skipped: disabled' }))).toBe(false)
  })
})

describe('runQuestion', () => {
  it('asks about the failed step with the run facts and the step error', () => {
    const q = runQuestion(run, step({ state: 'FAILED', attempt: 2, error_message: 'ORA-00942: table or view does not exist\nat line 3' }), say)
    expect(q.split('\n')).toEqual([
      'askStep(step=load, type=sql_copy, job=jde_refresh)',
      'askFacts(run=r-42, started=2026-12-01T06:00:00Z, attempt=2)',
      'askError(error=ORA-00942: table or view does not exist)',
    ])
  })
  it('asks about the run when no step is named, with its environment and its own error', () => {
    const q = runQuestion({ ...run, pool: 'JPD920', started_at: null }, null, say)
    expect(q.split('\n')).toEqual([
      'askRun(job=jde_refresh)',
      'askFacts(run=r-42, started=—, attempt=1)',
      'askPool(pool=JPD920)',
      'askError(error=step load failed)',
    ])
  })
  it('falls back on the run error when the step has none, and leaves the error out when neither has one', () => {
    expect(runQuestion(run, step({ state: 'FAILED' }), say)).toContain('askError(error=step load failed)')
    expect(runQuestion({ ...run, error_message: null }, null, say)).not.toContain('askError')
  })
})
