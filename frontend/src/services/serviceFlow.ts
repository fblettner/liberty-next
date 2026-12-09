// What the studio's flow of a service says about a step, in words: an endpoint step's checks (called again while a
// warning holds the form, what it expects) and how many steps a group holds. No React here — used by ActionFlow.

type Row = Record<string, unknown>

export interface StepCheck {
  kind: 'again' | 'expect'
  /** The condition, as the step stores it. */
  source: string
  operator: string
  value: string
  /** Called again: the endpoint (blank = the step's own); expect: the error when it does not hold. */
  detail: string
}

function text(v: unknown): string { return typeof v === 'string' ? v : v == null ? '' : String(v) }

/** An endpoint step's checks, in the order they run: called again, then expected. */
export function stepChecks(a: Row): StepCheck[] {
  if (a.type !== 'call_api') return []
  const out: StepCheck[] = []
  for (const kind of ['again', 'expect'] as const) {
    const c = a[kind === 'again' ? 'again_when' : 'expect']
    if (!c || typeof c !== 'object') continue
    const cond = c as Row
    out.push({
      kind, source: text(cond.source), operator: text(cond.operator) || 'truthy', value: text(cond.value),
      detail: kind === 'again' ? text(a.again_endpoint) : text(a.expect_message),
    })
  }
  return out
}

/** A source as read on the step it belongs to: ``this.first_row.currentApp`` → ``currentApp``, ``this.warnings`` → ``warnings``. */
export function shortSource(source: string): string {
  return source.replace(/^this\.first_row\./i, '').replace(/^this\./i, '')
}

/** The steps a group holds (a condition's both sides, a loop's or a group's body), nested ones counted. */
export function stepsInside(a: Row): number {
  let n = 0
  for (const key of ['steps', 'then_steps', 'else_steps']) {
    const list = a[key]
    if (!Array.isArray(list)) continue
    for (const child of list as Row[]) n += 1 + stepsInside(child)
  }
  return n
}

/** Whether a step is drawn as a group (folded under its card, unfolded on a click). */
export function isGroup(a: Row): boolean {
  return a.type === 'if' || a.type === 'loop' || a.type === 'chain'
}

/** The names an endpoint gives its answer (``response_map``: ``form_on_top`` → ``currentApp``), as a check reads them:
 *  ``this.mapped.<name>``, labelled in words (``form on top``). */
export function answerNames(responseMap: Record<string, string> | null | undefined): { value: string; label: string; path: string }[] {
  return Object.entries(responseMap ?? {})
    .map(([name, path]) => ({ value: `this.mapped.${name}`, label: name.replace(/_/g, ' '), path }))
    .sort((x, y) => x.label.localeCompare(y.label))
}

/** A check's source as a user reads it: a name the endpoint gives its answer (``this.mapped.form_on_top``, or the path
 *  it names, ``this.first_row.currentApp``) → ``form on top``; else the source without ``this.``. */
export function sourceName(source: string, responseMap: Record<string, string> | null | undefined): string {
  for (const n of answerNames(responseMap)) {
    if (source === n.value || source === `this.first_row.${n.path}`) return n.label
  }
  return shortSource(source)
}

/** The operators of a condition, in the order a user thinks of them; those that compare with nothing take no value. */
export const CONDITION_OPERATORS = ['equals', 'not_equals', 'contains', 'truthy', 'falsy', 'has_rows', 'no_rows', 'greater_than', 'less_than'] as const
export function takesValue(operator: string): boolean {
  return !['truthy', 'falsy', 'has_rows', 'no_rows'].includes(operator)
}

/** Whether a step's kind has checks after its call: ``expect`` (a query, an endpoint, a function) and ``again_when``
 *  (an endpoint, a function). */
export function checkKinds(type: unknown): { again: boolean; expect: boolean } {
  return { again: type === 'call_api' || type === 'call_plugin', expect: type === 'call_api' || type === 'call_plugin' || type === 'run_query' }
}
