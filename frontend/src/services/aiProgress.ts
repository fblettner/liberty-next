/** The assistant's turn as it goes, for the chat's progress card: each tool call said in words, the
 *  phase the turn is in, the time it has taken. No React here — the card is in pages/Chat. */

/** The tools the framework ships, each said by `chat.step.<name>` (en / fr). A tool an application
 *  ships (`<app>_<id>`, ai/app_tools.py) or a new one is said by `chat.step.other` with its name. */
export const STEP_TOOLS = [
  'api_call', 'api_run', 'change_endpoint', 'change_screen', 'create_from_server', 'describe_instance',
  'explorer_fields', 'explorer_models', 'explorer_query', 'explorer_save_analysis', 'explorer_save_dashboard',
  'explorer_saved', 'export_endpoint', 'integrity_checks', 'introspect_table', 'job_form', 'job_run', 'jobs_status',
  'list_connectors', 'list_playbooks', 'load_playbook', 'remember_note', 'scaffold_crud_queries',
  'scaffold_dict_entries', 'scaffold_menu_item', 'scaffold_screen', 'screen_action', 'screen_form', 'screen_write',
  'screen_write_many', 'search_catalog', 'server_log', 'sql_query',
] as const

/** The locale key that says the tool *name* in words. */
export function stepKey(name: string): string {
  return (STEP_TOOLS as readonly string[]).includes(name) ? `chat.step.${name}` : 'chat.step.other'
}

/** `m:ss` (`h:mm:ss` past an hour) of *ms*. */
export function elapsedText(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000))
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60
  const two = (n: number) => String(n).padStart(2, '0')
  return h > 0 ? `${h}:${two(m)}:${two(r)}` : `${m}:${two(r)}`
}

export type Phase = 'thinking' | 'tool' | 'writing'

/** What the turn is doing now: a tool still running, the answer being written (text came after the
 *  last step), else thinking (before the first step, or between a result and what follows). */
export function phaseOf(steps: readonly { ok: boolean | null }[], writing: boolean): Phase {
  if (steps.some((s) => s.ok === null)) return 'tool'
  return writing ? 'writing' : 'thinking'
}

/** The last *max* steps shown, the earlier ones counted (a long turn keeps the card small). */
export function visibleSteps<T>(steps: readonly T[], max = 6): { hidden: number; shown: T[] } {
  const hidden = Math.max(0, steps.length - max)
  return { hidden, shown: steps.slice(hidden) }
}

/** *entry* (a tool call) put before the turn's answer — the last entry *isAnswer* says is one — so the transcript
 *  reads in the order of the turn: what was looked up, then the answer. Appended when there is no answer yet. */
export function beforeAnswer<T>(entries: readonly T[], entry: T, isAnswer: (e: T) => boolean): T[] {
  for (let i = entries.length - 1; i >= 0; i--) {
    if (isAnswer(entries[i])) return [...entries.slice(0, i), entry, ...entries.slice(i)]
  }
  return [...entries, entry]
}
