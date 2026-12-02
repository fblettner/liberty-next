// A superuser's approval of the job steps that reach the server (liberty/jobs/approval.py): the shapes the server
// says, the calls the pages make, and the plain helpers they share. No React here.
import { api } from '../api/client'

/** A job's steps that reach the server: approved (by an approval, as delivered by an application, or the
 *  framework's own) or awaiting a superuser's approval. Absent (null) when the job has none. */
export interface JobApprovalState {
  status: 'approved' | 'awaiting'
  /** The names of the steps that need an approval. */
  steps: string[]
  source?: 'approval' | 'delivered' | 'framework'
  by?: string | null
  at?: string | null
  changed_by?: string | null
  changed_at?: string | null
}

/** One step a superuser approves: its function and arguments (python), its folders (file_load), its whole definition. */
export interface StepToApprove {
  name: string
  type: string
  callable?: string | null
  op_kwargs?: Record<string, unknown>
  job_params?: Record<string, unknown>
  path?: string | null
  watch_dir?: string | null
  definition: Record<string, unknown>
}

/** A job awaiting approval — `GET /admin/jobs/approvals`. */
export interface PendingApproval {
  job_id: string
  label: string
  digest: string
  changed_by?: string | null
  changed_at?: string | null
  steps: StepToApprove[]
}

export const isAwaiting = (state: JobApprovalState | null | undefined): boolean => state?.status === 'awaiting'

/** The status filter of the Jobs list: `awaiting` keeps the jobs awaiting an approval. */
export function keptByApprovalFilter(state: JobApprovalState | null | undefined, filter: string): boolean {
  return filter !== 'awaiting' || isAwaiting(state)
}

/** A value as one line: text as it is, anything else as JSON. */
export function argText(value: unknown): string {
  if (typeof value === 'string') return value
  try { return JSON.stringify(value) } catch { return String(value) }
}

/** The arguments a step is called with, one `name = value` line each, sorted by name: the step's own over the job's
 *  shared parameters (as the runner merges them). */
export function argLines(step: StepToApprove): string[] {
  const merged: Record<string, unknown> = { ...(step.job_params ?? {}), ...(step.op_kwargs ?? {}) }
  return Object.keys(merged).sort().map((k) => `${k} = ${argText(merged[k])}`)
}

export function fetchPending(jobId?: string): Promise<{ approvals: PendingApproval[] }> {
  return api.get(`/admin/jobs/approvals${jobId ? `?job=${encodeURIComponent(jobId)}` : ''}`)
}

/** Approve what was shown (`digest`): the server refuses when the steps changed since. */
export function approveJob(jobId: string, digest: string): Promise<{ job_id: string; approval: JobApprovalState }> {
  return api.post(`/admin/jobs/${encodeURIComponent(jobId)}/approve`, { digest })
}
