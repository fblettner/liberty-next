import type { UserParamConfig } from '../../services/jobParams'
import type { JobApprovalState } from '../../services/jobApproval'
// nomaflow API shapes — see liberty/web/jobs.py (GET /admin/jobs) and
// liberty/web/admin.py (GET/PUT /admin/config/jobs/parsed). The UI design is
// docs/NOMAFLOW-UI.md.

export type RunState = 'QUEUED' | 'RUNNING' | 'SUCCEEDED' | 'FAILED' | 'CANCELED' | 'MISSED'

/** The latest run of a job — the `last_run` badge on the Jobs list. */
export interface JobLastRun {
  run_id: string
  state: RunState
  started_at: string | null
  finished_at: string | null
  rows_affected: number | null
  error_message: string | null
}

/** One job's operational view — `GET /admin/jobs`. Catalogue fields + scheduler
 *  flags + the last-run badge + the next scheduled fire. */
export interface JobSummary {
  id: string
  /** The job's short name in the reader's language (its id when it has none). */
  label?: string | null
  /** The category it is listed under (services/jobGroups.ts). */
  category?: string | null
  description: string | null
  timezone: string | null
  /** Whether at least one of its schedules fires (none: run by hand only). */
  scheduled: boolean
  /** Its schedules, each with its next fire. */
  schedules: ScheduleSummary[]
  tags: string[]
  /** The applications it belongs to (`applications`): the Jobs page lists it under the first. */
  applications?: string[]
  step_count: number
  registered_with_scheduler: boolean
  in_flight: boolean
  last_run: JobLastRun | null
  /** Soonest fire across its schedules. */
  next_run: string | null
  /** The parameters the job declares a choice list for (`user_params`, resolved): the
   *  Run-with-parameters modal shows them as dropdowns. `step` null = a job-level parameter. */
  user_params?: { name: string; label: string; step: string | null; multiple?: boolean; choices: { value: string; label: string }[] }[]
  /** Its steps that reach the server: approved, or awaiting a superuser's approval (null: it has none). */
  approval?: JobApprovalState | null
}

/** One schedule of a job as the list shows it. */
export interface ScheduleSummary {
  name: string
  schedule: string
  timezone: string | null
  enabled: boolean
  preset: string | null
  pool: string | null
  next_run: string | null
}

/** One schedule of a job as the file holds it: when it runs, under a name, with a preset (or the job as it is),
 *  its own values of the shared parameters and its environment. */
export interface JobScheduleConfig {
  name: string
  schedule: string
  timezone?: string | null
  enabled?: boolean
  preset?: string | null
  pool?: string | null
  params?: Record<string, unknown>
}

export interface JobsListResponse {
  jobs: JobSummary[]
  active_run_ids: string[]
}

// ── full job config (the editor — increment 3+) ──────────────────────────────────

/** A job's retry policy. The file may say only some of it: what it leaves out, the server applies by default
 *  (`liberty/jobs/schema.py` JobRetry: 1 attempt, fixed, 60 s) — RETRY_DEFAULTS. */
export interface JobRetry {
  attempts?: number
  backoff?: 'fixed' | 'exponential'
  base_seconds?: number
}

/** What the server applies for what a job's retry leaves out. */
export const RETRY_DEFAULTS = { attempts: 1, backoff: 'fixed', base_seconds: 60 } as const

export interface JobAlerts {
  on_failure: boolean
  on_long_run_minutes: number | null
  /** HH:MM (the job's timezone): a scheduled day's run must have succeeded by then, else the `late` event. */
  finish_by?: string | null
  recipients: string[]
}

export type StepType = 'sql_copy' | 'sql_query' | 'python' | 'ldap_sync' | 'http' | 'call_job' | 'file_load' | 'report' | 'notify' | 'file_export' | 'interface'

/** One step. Typed loosely — the per-type forms (increment 4–5) narrow it; the
 *  list view only needs `type` + `name`. */
export interface StepConfig {
  type: StepType
  name: string
  /** Step-level enable switch. Defaults to true. When false the runner skips
   *  the step (CANCELED with "skipped: disabled") and continues with the next
   *  one — doesn't fail the run. Operators set this in jobs.toml for
   *  conditionally-relevant steps, OR per-fire via the Run-with-parameters
   *  modal's toggle. */
  enabled?: boolean
  /** A failure of this step (after its retries) doesn't stop the job: the next steps run, the run
   *  ends FAILED naming it. For jobs chaining independent work. Default false. */
  continue_on_failure?: boolean
  [field: string]: unknown
}

/** The full job config — `GET/PUT /admin/config/jobs/parsed`. */
export interface JobConfig {
  id: string
  /** The short name the lists show in place of the id, and its translations. */
  label?: string | null
  l?: Record<string, string>
  /** The category the job is listed under: one of the framework's, or a name of the installation's own. */
  category?: string | null
  description?: string | null
  /** When it runs: its schedules (none: run by hand only). */
  schedules?: JobScheduleConfig[]
  timezone?: string | null
  tags?: string[]
  /** The licensed applications the job belongs to: offered when the licence covers one of them. */
  applications?: string[]
  /** the application package that delivers it (it travels, installs, upgrades with that application) */
  package?: string
  /** The environment (pool) its function, report and API steps work on, unless a step names its own. */
  pool?: string | null
  retry?: JobRetry | null
  alerts?: JobAlerts | null
  steps: StepConfig[]
  timeout_seconds?: number
  /** Job-level kwargs merged UNDER every python step's op_kwargs (step wins on
   *  conflict, run-time override wins over both). For agent jobs (nomasx1-security,
   *  nomasx1-database) that fire N module callables sharing the same apps_id /
   *  source_connector / target_connector, set those once here instead of duplicating
   *  on every step. Defaults to `{}` — irrelevant for jobs whose steps are all
   *  sql_copy / sql_query (those executors don't consume op_kwargs). */
  params?: Record<string, unknown>
  /** What a USER may set when starting the job from its menu page — and the dropdown the
   *  Run-with-parameters window shows for it (services/jobParams.ts). */
  user_params?: UserParamConfig[]
  /** A parameter whose several values make one run per value, one after another. */
  for_each?: string | null
  /** When set, the installation runs this job once, in ascending order (deploy the databases, then the schema…). */
  install_step?: number | null
  /** The installation's own version of the job: an upgrade of the application leaves it exactly as saved. */
  override?: boolean
  /** Per-run logging verbosity. INFO (default) gives row counts + business
   *  progress markers. DEBUG also emits the full SQL of every run_query.
   *  The Run-with-parameters modal can override this per-fire without editing
   *  the TOML; the per-fire value wins. */
  log_level?: 'WARNING' | 'INFO' | 'DEBUG'
  /** Named snapshots of the Run-with-parameters modal state. The modal
   *  surfaces them as a "Preset" dropdown above the form; picking one
   *  layers its log_level / params / op_kwargs / step_enabled onto the
   *  job's saved defaults. Operators save current state via the modal's
   *  "Save as preset…" button. Empty array hides the dropdown. */
  presets?: JobPreset[]
  /** Steps turned off for this install: never run, whatever a run or a preset selects. */
  disabled_steps?: string[]
}

export interface JobPreset {
  name: string
  log_level?: 'WARNING' | 'INFO' | 'DEBUG' | null
  params?: Record<string, unknown>
  op_kwargs?: Record<string, Record<string, unknown>>
  step_enabled?: Record<string, boolean>
}

export interface JobsParsedResponse {
  path: string
  jobs: JobConfig[]
  /** Each job holding steps that reach the server: approved, or awaiting a superuser's approval. */
  approvals?: Record<string, JobApprovalState>
}

// ── run detail (GET /admin/jobs/runs/<id>) ───────────────────────────────────────

export interface RunInfo {
  id: string
  job_id: string
  state: RunState
  trigger_kind: string
  triggered_by: string | null
  /** The environment (pool) the run was for; null = each connector's main database. */
  pool?: string | null
  scheduled_at: string | null
  started_at: string | null
  finished_at: string | null
  rows_affected: number | null
  error_message: string | null
}

export interface StepRunInfo {
  step_index: number
  step_name: string
  step_type: string
  attempt: number
  state: RunState
  started_at: string | null
  finished_at: string | null
  rows_affected: number | null
  error_message: string | null
  /** Free-form extras the executor attached to the StepResult — today the
   *  only writer is CallJobExecutor, which records
   *  ``{child_run_id, child_job_id}`` so the Run Detail page can render the
   *  step row as a link to the spawned child run. Null when the step's
   *  executor didn't write extras. */
  extras?: {
    child_run_id?: string
    child_job_id?: string
    /** file_load: the files loaded, the counts, and the rejects report's name (downloadable). */
    files?: string[]
    read?: number
    inserted?: number
    rejected?: number
    deleted?: number
    rejects_file?: string
    /** report: the file written to the run's work area (downloadable); notify: the names attached. */
    file?: string
    format?: string
    title?: string
    attached?: string[]
  } | null
}

export interface RunDetailResponse {
  run: RunInfo
  steps: StepRunInfo[]
  /** The run's log text — live in-memory buffer while it's running, the
   *  durable nomaflow_run_logs row once finished. */
  logs: string
  /** Per-fire overrides captured at run start — what the operator picked in
   *  the Run-with-params modal (empty for scheduled fires or runs from
   *  before the RunOverrides table existed). Shape mirrors POST /admin/jobs/<id>/run:
   *  ``{log_level, params, op_kwargs: {step: {k: v}}, step_enabled: {step: bool}}``.
   *  ``parent_chain`` is added by the runner for call_job-spawned children. */
  overrides?: {
    log_level?: 'WARNING' | 'INFO' | 'DEBUG'
    params?: Record<string, unknown>
    op_kwargs?: Record<string, Record<string, unknown>>
    step_enabled?: Record<string, boolean>
    parent_chain?: Array<[string, string]>
  }
  /** The files uploaded for this run, per file_load step (the name as sent). */
  inputs?: RunInput[]
}

export interface RunInput { step: string; name: string; size: number }

