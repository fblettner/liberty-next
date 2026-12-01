// A step of a nomaflow run as the run detail shows it. The runner records a step the user did not pick (or one
// turned off for this install) as CANCELED with a `skipped: …` reason (liberty/jobs/runner.py `_record_disabled_step`):
// left out on purpose, not a failure — shown as Skipped, with no error text. The stored state is not changed.

/** The reasons the runner gives a step it left out on purpose. */
const ON_PURPOSE = new Set(['skipped: disabled', 'skipped: turned off for this install'])

/** True for a step the run left out on purpose (not picked, turned off): neither canceled nor failed. */
export function skippedOnPurpose(step: { state: string; error_message?: string | null }): boolean {
  return step.state === 'CANCELED' && ON_PURPOSE.has((step.error_message ?? '').trim())
}
