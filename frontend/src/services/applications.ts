// Liberty → Overview: the applications added or removed (GET /admin/applications; the work done by the framework's
// jobs liberty-app-add / liberty-app-remove, followed in the shared window). Pure logic, no React.
import type { FollowState } from './follow'

export interface AppParts { files: Record<string, number>; jobs: string[]; pools: string[]; shared: string[]; dependents: string[] }
/** ``covered``: false for a licensed application the licence key does not cover (added, it would stay hidden). */
export interface AppLine { app: string; label: string; optional: boolean; removed: boolean; covered: boolean; parts: AppParts; data?: string[] }
export interface Applications { installed: AppLine[]; addable: AppLine[]; shipment: boolean }

/** The files an application's parts live in, in the order they are said (the key of their name: apps.part.<stem>). */
const ORDER = ['screens', 'menus', 'dashboards', 'charts', 'explorer', 'connectors', 'dictionary', 'interfaces', 'roles', 'ai', 'notifications', 'actions']

/** What an application holds, line by line: ``{part, n}`` in the order above, its jobs last; empty parts left out. */
export function partLines(parts: AppParts): { part: string; n: number }[] {
  const stem = (f: string) => f.replace(/\.toml$/, '')
  const known = ORDER.filter((s) => (parts.files[`${s}.toml`] ?? 0) > 0).map((s) => ({ part: s, n: parts.files[`${s}.toml`] }))
  const others = Object.entries(parts.files).filter(([f, n]) => n > 0 && !ORDER.includes(stem(f))).map(([f, n]) => ({ part: stem(f), n }))
  return [...known, ...others, ...(parts.jobs.length ? [{ part: 'jobs', n: parts.jobs.length }] : [])]
}

/** A run of the add / remove job (GET /admin/jobs/runs/{id}) as the follow window reads it: its state, the last line
 *  of its log as the summary (the logger's stamp and run id left out), its error. */
export function runState(detail: { run?: { state?: string | null; error_message?: string | null } | null; logs?: string | null }): FollowState {
  const state = (detail.run?.state ?? 'running').toLowerCase()
  const lines = (detail.logs ?? '').split('\n').map((l) => l.trim()).filter(Boolean)
  const last = lines.length ? lines[lines.length - 1] : ''
  const summary = last.replace(/^.*?\bapplications run=\S+\s+/, '').replace(/^\d{4}-\d{2}-\d{2}[ T][\d:.,]+\s+\S+\s+/, '')
  return { state, summary: summary || null, error: state === 'failed' ? detail.run?.error_message ?? null : null }
}
