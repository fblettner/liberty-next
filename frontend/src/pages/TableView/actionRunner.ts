// Recursive action runner — fires a list of v2 ``Action``s (typically a screen hook like
// ``dialog.on_save`` or a per-tab button click) and walks ``ChainAction.steps`` / IfAction
// branches / LoopAction iterations recursively. Maintains a chain context that accumulates
// each step's result so later steps can read ``ParamBind {source: "<step_id>.first_row.<col>"}``
// (v2's port of v1's ``allParams.current = {INPUT, TASK_<id>: {RESULTS: …}}``).
//
// Why a separate module: the original runner lived inline in :file:`ScreenDialog.tsx`. The
// recursion + new step variants would make that file too long; the runner is also called from
// other places (e.g. row_menu fires) that can now share the same code path.
//
// Slice B scope:
// - run_query / call_api with ``bind_result`` capture rows in the chain context
// - chain / if / loop / return execute correctly
// - ParamBind.source supports dotted paths: ``INPUT.AUUSER`` / ``select.first_row.COL`` /
//   ``select.rows.0.COL`` / ``loop.OBJECT`` — with case-insensitive segment matching
// - prompt_fields collected once per Action (v2's port of v1's ly_act_params)
//
// Slice B does *not* tackle: navigate (URL push from the runner), set_field side-effects,
// confirm modals from inside the runner (the dialog injects its own confirm provider).
import { api, ApiError, environmentOf, saveBlob } from '../../api/client'
import { fileNameOf, fillTextTemplate, fillUrlTemplate, safeUrl } from '../../services/urlTemplate'
import type { Action, Condition, ParamBind, PromptField, SharedAction } from '../../types/screens'
import { follow, type FollowState } from '../../services/follow'
import { askAssistant, askQuestion } from '../../services/askAssistant'

export type Row = Record<string, unknown>

/** The chain context — accumulates as the chain walks. v2's port of v1's flat
 *  ``allParams.current = {INPUT, TASK_<id>: {RESULTS: …}}``. Each ``run_query`` / ``call_api``
 *  with ``bind_result = true`` lands its rows under the step's ``id`` as
 *  ``{rows, first_row, success}`` so subsequent steps reference them via
 *  ``ParamBind {source: '<id>.first_row.<col>'}``. ``loop`` is set inside a :class:`LoopAction`
 *  iteration and points at the current element. */
export interface ChainCtx {
  INPUT: Row
  loop?: Row
  // Any other key is a step's bind_result payload: { rows, first_row, success }.
  [stepId: string]: unknown
}

/** Result of running a list of actions — surfaces warnings / refresh request / soft cancel /
 *  any values a :class:`ReturnAction` collected (caller writes them back to the form). */
export interface ChainResult {
  /** False when an action failed *and* its ``stop_on_error`` is not false (the chain aborted). */
  ok: boolean
  /** Benign, informational messages — ``notify`` actions, "no handler in this surface" notices. */
  warnings: string[]
  /** How the messages read: the strongest tone a ``notify`` step asked for (error > warn > info > ok); absent = ok. */
  tone?: 'info' | 'ok' | 'warn' | 'error'
  /** Real step failures that did NOT abort the chain because the step's ``stop_on_error`` is
   *  ``false``. The chain continued, but these MUST still be surfaced to the operator (a failed
   *  query is never silent) — ``stop_on_error: false`` controls *flow*, not *visibility*. */
  errors: string[]
  /** True when a :class:`RefreshAction` fired — caller re-runs the read query. */
  refresh: boolean
  /** True when a prompt was cancelled — caller treats as a no-op, no error banner. */
  cancelled: boolean
  /** ``{caller_field_name: value}`` written by :class:`ReturnAction` / :class:`SetFieldAction`. */
  returnedValues: Row
  /** Set when ``ok`` is false — the message to show the operator. */
  error?: string
}

/** Pluggable dependencies the runner needs from the calling component. Keeping them in a
 *  deps bag means the runner stays decoupled from the React layer + we can mock for tests. */
export interface ActionRunnerDeps {
  /** SQL connector used when a ``run_query`` / ``navigate`` action doesn't set its own. */
  defaultConnector: string
  /** Show the prompt dialog and resolve with values, or ``null`` for a soft cancel. */
  requestPrompt: (
    spec: { fields: PromptField[]; title: string | null; cols: number | null; submitLabel: string | null },
    fallbackTitle: string,
  ) => Promise<Row | null>
  /** Optional confirm provider — used by :class:`ConfirmAction`. */
  confirm?: (message: string, opts?: { confirmLabel?: string | null; cancelLabel?: string | null }) => Promise<boolean>
  /** Optional router push — used by :class:`NavigateAction`. The runner resolves the action's
   *  param_binds + passes them as ``params``; the caller decides how to build the URL (the
   *  row-menu / toolbar use ``/sql/<connector>/<to>?<qs>``, or ``/screen/<connector>/<screen>``
   *  when the action pins a specific screen). When unset, ``navigate`` actions land a soft
   *  warning (ScreenDialog has no navigation target; row-menu / toolbar do). */
  /** `inline`: the action's own choice; undefined = follow the app's `drill_inline` default. */
  /** What the chain starts with beside ``INPUT`` — the ticked rows of an action on several rows (``SELECTION``). */
  context?: Row
  /** Who starts a `follow` step's job (a dashboard card's key): the card shows the job while it runs in the background. */
  followKey?: string
  /** Hands a file to the user (a `download` step); the browser's own save when absent. */
  saveFile?: (blob: Blob, name: string) => void
  navigate?: (to: string, connector: string, params: Record<string, string>, screen?: string | null, inline?: boolean, record?: boolean) => void
  /** Hands an ``ask_assistant`` step's filled question to the chat — services/askAssistant when unset (injected by the tests). */
  askAssistant?: (question: string, send: boolean) => void
  /** Opens an ``open_url`` action's URL — ``window.open`` when unset (injected by the tests). */
  openUrl?: (url: string, newTab: boolean) => void
  /** Shows a ``notify`` step marked ``panel``: its text read in a dialog (Markdown); a passing message when absent. */
  showPanel?: (title: string, text: string) => Promise<void> | void
  /** Shared-action catalog (actions.toml, via ``GET /api/actions``), keyed by id — the runner
   *  resolves a ``call_action`` against this and inlines the referenced action's steps. */
  sharedActions?: Record<string, SharedAction>
  /** When the chain fires from a CHANGE-TRACKED screen's lifecycle hook, this carries the
   *  originating screen so the runner can tag each backend call with ``_change_context``. The
   *  backend then captures the action into that screen's change package: run_query writes are
   *  captured physically; call_api / call_plugin are captured as replayable invocations but only
   *  when the action opts in via ``change_replay``. Unset (most call sites) → no tagging. */
  changeContext?: { app: string; screen: string; entity_key?: Record<string, unknown> }
  /** Internal — when running INSIDE a ``call_action``, this carries that call_action's
   *  ``change_replay`` so the shared action's call_api/call_plugin steps inherit the replay
   *  decision the operator made on the SCREEN action (they don't edit the shared steps). Unset at
   *  the top level → a direct call_api/call_plugin uses its own ``change_replay``. */
  _replayOverride?: boolean
  /** Internal — the LABEL of the top-level action currently running (set per top-level action in
   *  runChain, inherited by nested call_action steps). Threaded into ``_change_context`` so a
   *  captured write records which action fired it, for grouping/naming in the change package. */
  _originAction?: string
  /** Internal — the chain of shared-action ids currently being inlined, for cycle detection.
   *  Callers leave this unset; the runner threads it through nested ``call_action`` runs. */
  _actionStack?: string[]
}

// ── source-path resolution ──────────────────────────────────────────────────────────────────
//
// ``source`` paths come in four flavours:
//
// * **Plain** (no dots, e.g. ``USR_ID``) — a form-field reference. Falls back to ``formCtx``;
//   keeps the slice-2 behaviour for hand-written dialogs that don't use chain context.
// * **``INPUT.<X>``** — reads the prompt-collected (or caller-passed) values stored under
//   ``ctx.INPUT.<X>``. Case-insensitive segment matching.
// * **``<step_id>.first_row.<col>`` / ``<step_id>.rows.<N>.<col>``** — references a previous
//   step's captured result. Numeric segments index arrays; non-numeric segments lookup object
//   keys (case-insensitive). ``loop.<field>`` reads the current iteration's element.
// * **``#LOGIN_USER#`` / ``#SYSDATE#`` / …** — auth + runtime built-ins. v2's port of v1's
//   `dd_rules` LOGIN / SYSDATE / CURRENT_DATE / PASSWORD resolvers. See :func:`resolveBuiltin`.
//
// Anything else starting with ``#`` (an unknown built-in) → ``undefined``, same as before.
export function resolveSource(path: string, ctx: ChainCtx, formCtx: Row): unknown {
  if (!path) return undefined
  if (path.startsWith('#') && path.endsWith('#') && path.length > 2) {
    return resolveBuiltin(path.slice(1, -1))
  }
  if (!path.includes('.')) {
    // Plain key: try chain context first (covers ``INPUT`` / ``loop`` / step ids), then form.
    if (path in ctx) return ctx[path]
    return resolveFromForm(path, formCtx)
  }
  const segments = path.split('.')
  let cur: unknown = ctx
  for (const seg of segments) {
    if (cur == null) return undefined
    if (Array.isArray(cur)) {
      const idx = Number(seg)
      if (!Number.isInteger(idx) || idx < 0 || idx >= cur.length) return undefined
      cur = cur[idx]
      continue
    }
    if (typeof cur === 'object') {
      const obj = cur as Record<string, unknown>
      if (seg in obj) { cur = obj[seg]; continue }
      const lower = seg.toLowerCase()
      const matched = Object.keys(obj).find(k => k.toLowerCase() === lower)
      cur = matched ? obj[matched] : undefined
      continue
    }
    return undefined
  }
  return cur
}

function resolveFromForm(name: string, formCtx: Row): unknown {
  if (name in formCtx) return formCtx[name]
  const lower = name.toLowerCase()
  const matched = Object.keys(formCtx).find(k => k.toLowerCase() === lower)
  return matched ? formCtx[matched] : undefined
}

// ── built-in resolvers (v2's port of v1's `dd_rules` LOGIN / SYSDATE / CURRENT_DATE) ─────────
//
// A small set of runtime-provided values an action's ``ParamBind {source: '#X#'}`` can read.
// Static date / language values resolve from the JS runtime; auth-dependent ones (the user's
// username / email) read from the auth context installed via :func:`installAuthBuiltins` —
// the calling layer wires this up once at mount so the runner doesn't need a React handle.
//
// All built-ins return ``undefined`` if not installed; ``resolveBinds`` then skips the bind
// (same behaviour as a missing chain-context path — no NULL gets sent server-side).

interface BuiltinProvider {
  /** Currently authenticated user's username — wired from ``useAuth().user?.username``. */
  username?: string | null
  /** Currently authenticated user's email — null if the IdP didn't return one. */
  email?: string | null
  /** Current i18n language tag, ``en`` / ``fr`` / …. */
  language?: string | null
  /** The install's named addresses (``[app] external_urls``) — ``#URL.<NAME>#``. */
  urls?: Record<string, string>
}
let authProvider: BuiltinProvider = {}

/** Install the auth + language built-in values. Call once on app mount (Layout / App) +
 *  whenever the user / language changes. Subsequent ``resolveSource('#LOGIN_USER#', …)`` calls
 *  read from the installed provider. */
export function installAuthBuiltins(next: BuiltinProvider): void {
  authProvider = next
}

/** Resolve one built-in by its inner key (the part between the ``#`` markers). Returns
 *  ``undefined`` for an unknown key or an uninstalled auth value — callers (``resolveBinds``)
 *  drop the bind silently. */
function resolveBuiltin(key: string): string | undefined {
  const k = key.toUpperCase()
  // Auth-bound — wait on the installed provider.
  if (k === 'LOGIN_USER' || k === 'LOGIN' || k === 'USER') {
    return authProvider.username ?? undefined
  }
  if (k === 'LOGIN_EMAIL' || k === 'EMAIL') {
    return authProvider.email ?? undefined
  }
  if (k === 'LANGUAGE' || k === 'LANG') {
    return authProvider.language ?? undefined
  }
  // The environment picked in the menu. A confirm / notify message names the environment of the
  // screen's connector instead (``messageSource``): the pick when that connector has it, else its pool.
  if (k === 'POOL' || k === 'ENVIRONMENT') {
    return environmentOf(null) ?? undefined
  }
  // An install's named address (``[app] external_urls``): ``#URL.JDE_WEB#``.
  if (k.startsWith('URL.')) {
    return authProvider.urls?.[k.slice(4)] ?? undefined
  }
  // Date / time — resolved lazily at each call (so a chain spanning seconds picks them up).
  // ``SYSDATE`` matches Oracle's lingo; ``CURRENT_DATE`` matches Postgres + v1 dd_rules.
  if (k === 'SYSDATE' || k === 'CURRENT_DATE' || k === 'TODAY') {
    return new Date().toISOString().split('T')[0]    // YYYY-MM-DD
  }
  if (k === 'NOW' || k === 'CURRENT_TIMESTAMP') {
    return new Date().toISOString()                  // YYYY-MM-DDTHH:mm:ss.sssZ
  }
  if (k === 'CURRENT_TIME') {
    return new Date().toISOString().split('T')[1]?.slice(0, 8)   // HH:MM:SS
  }
  return undefined
}

/** Resolve a form-side ``auto_fill`` rule's source id (e.g. ``"current_date"`` / ``"login_user"``)
 *  to the value that should pre-fill the field on dialog open (add mode only). v2's port of
 *  v1's ``dd_rules`` SYSDATE / CURRENT_DATE / LOGIN. Source ids match the matching built-ins
 *  (uppercased), so a single source of truth keeps action-bind built-ins + form auto-fills
 *  consistent. Unknown source → ``undefined`` (the seeder treats that as "no auto-fill"). */
export function resolveAutoFill(source: string): string | undefined {
  const v = resolveBuiltin(source.toUpperCase())
  return v == null || v === '' ? undefined : v
}

/** A confirm / notify message's placeholder: ``#POOL#`` is the environment the screen's connector
 *  runs on — the menu's pick when it has that pool, else its own (an AIS call follows the same) —,
 *  the rest as any source. */
function messageSource(name: string, ctx: ChainCtx, formCtx: Row, connector: string): unknown {
  const k = name.toUpperCase()
  if (k === '#POOL#' || k === '#ENVIRONMENT#') return environmentOf(connector) ?? undefined
  return resolveSource(name, ctx, formCtx)
}

/** Catalog of built-in source paths surfaced as autocomplete options in the ParamBind editor.
 *  The runtime resolver above is the source of truth — keep them in sync. Labels are i18n-able
 *  *only* at the caller (the editor is the single consumer); the runtime never reads these. */
export const BUILTIN_SOURCE_PATHS: ReadonlyArray<{ value: string; label: string }> = [
  { value: '#LOGIN_USER#',  label: 'Connected user (username)' },
  { value: '#LOGIN_EMAIL#', label: 'Connected user (email)' },
  { value: '#LANGUAGE#',    label: 'Current language (en / fr / …)' },
  { value: '#POOL#',        label: 'Current environment (pool)' },
  { value: '#SYSDATE#',     label: 'Today (YYYY-MM-DD)' },
  { value: '#NOW#',         label: 'Now (ISO timestamp)' },
  { value: '#CURRENT_TIME#', label: 'Current time (HH:MM:SS)' },
]

/** Resolve a ParamBind list to a string-keyed param dict. Drops null / empty values (the
 *  call site decides whether that means "skip the bind" or "send NULL" — for v2 SQL writes
 *  the migrated queries omit-binding-the-key matches the desired "leave column unchanged"
 *  semantic). ``#X#`` built-ins (LOGIN_USER / SYSDATE / NOW / …) resolve via
 *  :func:`resolveBuiltin`; an *unknown* / uninstalled built-in is dropped (same as a missing
 *  chain-context path).
 *
 *  ``ParamBind.default`` (v2's port of v1's ``ly_act_tasks_params.map_default``) is the
 *  fallback bound in *source mode* when the source resolves to NULL / empty. Useful for an
 *  optional workflow input where a blank source should default to a sane literal (e.g. an
 *  ``UPMJ`` defaulting to today / ``"0"`` for a numeric column). The default itself is also
 *  built-in-aware — a default of ``"#SYSDATE#"`` resolves to today's date. In *value mode*
 *  the literal already wins outright, so ``default`` is ignored. */
export function resolveBinds(
  binds: ReadonlyArray<ParamBind> | undefined,
  ctx: ChainCtx,
  formCtx: Row,
): Record<string, string> {
  const out: Record<string, string> = {}
  for (const b of binds ?? []) {
    if (b.value != null && b.value !== '') { out[b.param] = String(b.value); continue }
    if (b.source) {
      const v = resolveSource(b.source, ctx, formCtx)
      if (v != null && String(v) !== '') { out[b.param] = String(v); continue }
    }
    // Source resolved to nothing → try the default. v1's ``map_default`` was almost always
    // a literal (``"0"``, ``""``, an account-code default), but v2 lets it also be a built-in
    // (``"#SYSDATE#"`` / ``"#LOGIN_USER#"``) or a chain-context path. We dispatch by *shape*:
    //   * starts + ends with ``#`` → built-in (resolves via ``resolveSource``);
    //   * contains a dot → chain-context path (drops the default silently if it doesn't
    //     resolve — a typo in a path shouldn't accidentally bind the path string itself);
    //   * otherwise → literal, bound verbatim.
    if (b.default != null && b.default !== '') {
      const d = String(b.default)
      const isBuiltin = d.startsWith('#') && d.endsWith('#') && d.length > 2
      const isPath = d.includes('.')
      if (isBuiltin || isPath) {
        const dv = resolveSource(d, ctx, formCtx)
        if (dv != null && String(dv) !== '') out[b.param] = String(dv)
      } else {
        out[b.param] = d
      }
    }
  }
  return out
}

/** Evaluate a :class:`Condition` against the chain context. Source resolves the same way
 *  ParamBind.source does (dotted-path or form-field fallback). Operator semantics mirror v2's
 *  Pydantic ``Condition`` shape — see ``liberty/screens/config.py``. */
/** *test()* with ``this`` = the step *id*'s answer in the chain (``this.first_row.currentApp``). */
function withThis<T>(ctx: ChainCtx, id: string, test: () => T): T {
  const saved = ctx.this
  ctx.this = ctx[id]
  try { return test() } finally { if (saved === undefined) delete ctx.this; else ctx.this = saved }
}

/** A step's ``expect`` that does not hold: the run's error (``expect_message`` filled, or what did not hold); null when it holds. */
function expectFails(a: { id: string; label?: string | null; expect?: Condition | null; expect_message?: string | null },
                     ctx: ChainCtx, formCtx: Row, connector: string): string | null {
  const c = a.expect
  if (!c || withThis(ctx, a.id, () => evalCondition(c, ctx, formCtx))) return null
  const said = withThis(ctx, a.id, () => fillTextTemplate(a.expect_message ?? '', (name) => messageSource(name, ctx, formCtx, connector)))
  return said || `${a.label || a.id}: ${[c.source, c.operator, c.value ?? ''].filter(Boolean).join(' ')} does not hold`
}

export function evalCondition(condition: Condition, ctx: ChainCtx, formCtx: Row): boolean {
  const value = resolveSource(condition.source, ctx, formCtx)
  const cmp = (condition.value ?? '').toString()
  switch (condition.operator) {
    case 'equals':
      return String(value ?? '') === cmp
    case 'not_equals':
      return String(value ?? '') !== cmp
    case 'contains':
      return String(value ?? '').toLowerCase().includes(cmp.toLowerCase())
    case 'truthy':
      return isTruthyV1(value)
    case 'falsy':
      return !isTruthyV1(value)
    case 'has_rows':
      return Array.isArray(value) && value.length > 0
    case 'no_rows':
      return !Array.isArray(value) || value.length === 0
    case 'greater_than':
      return Number(value) > Number(condition.value)
    case 'less_than':
      return Number(value) < Number(condition.value)
    default:
      return false
  }
}

/** v1-flavoured "is true" — handles the ``'Y'`` / ``'N'`` convention JDE workflows use plus
 *  the standard JS falsy set. ``'N'`` / ``'0'`` / ``'false'`` are treated as falsy regardless
 *  of casing. v2's hand-written conditions should generally use ``equals`` over a string;
 *  this helper exists to keep migrated v1 IFs working without re-wiring each one. */
function isTruthyV1(value: unknown): boolean {
  if (value == null || value === '') return false
  if (typeof value === 'boolean') return value
  if (typeof value === 'number') return value !== 0
  const s = String(value).trim().toLowerCase()
  if (s === '' || s === 'n' || s === 'no' || s === '0' || s === 'false' || s === 'null') return false
  return true
}

// ── core runner ─────────────────────────────────────────────────────────────────────────────
function withUpper(o: Row): Row {
  const out: Row = { ...o }
  for (const [k, v] of Object.entries(o)) out[k.toUpperCase()] = v
  return out
}

/** Pull the prompt spec off any promptable action variant. Returns null for non-promptable
 *  variants or when ``prompt_fields`` is empty. */
function actionPrompt(a: Action): { fields: PromptField[]; title: string | null; cols: number | null; submitLabel: string | null } | null {
  if (a.type !== 'run_query' && a.type !== 'call_api' && a.type !== 'call_plugin' && a.type !== 'navigate' && a.type !== 'chain' && a.type !== 'call_action') return null
  // The promptable variants share the ``_PromptableMixin`` shape via the Pydantic union. For
  // call_action the prompt fires first → its values merge into ctx.INPUT, which the shared action's
  // steps read as INPUT.<field> (and the call_action's param_binds can map them onto params too).
  const r = a as Action & {
    prompt_fields?: PromptField[]; prompt_title?: string | null;
    prompt_cols?: number | null; prompt_submit_label?: string | null
  }
  const fields = r.prompt_fields
  if (!fields || fields.length === 0) return null
  return {
    fields,
    title: r.prompt_title ?? null,
    cols: r.prompt_cols ?? null,
    submitLabel: r.prompt_submit_label ?? null,
  }
}

/** Run a single Action. Returns ``{abort}`` — true when the chain should stop (hard error or
 *  soft cancel). Mutates ``ctx`` (merges prompt values into INPUT, binds step results, sets
 *  ``loop`` during a LoopAction iteration) and ``result`` (warnings / refresh / error). */
async function runOneAction(
  a: Action,
  ctx: ChainCtx,
  formCtx: Row,
  deps: ActionRunnerDeps,
  result: ChainResult,
): Promise<{ abort: boolean }> {
  // Prompt-before-fire (only on promptable variants). Cancelling → soft abort, no error.
  const prompt = actionPrompt(a)
  if (prompt) {
    const v = await deps.requestPrompt(prompt, a.label || a.id)
    if (v == null) { result.cancelled = true; return { abort: true } }
    ctx.INPUT = { ...ctx.INPUT, ...v }
  }
  try {
    switch (a.type) {
      case 'chain': {
        for (const step of (a.steps as Action[] | undefined) ?? []) {
          const r = await runOneAction(step, ctx, formCtx, deps, result)
          if (r.abort) return r
        }
        break
      }
      case 'call_action': {
        // Resolve + inline a SHARED action (actions.toml). The referenced action's steps run in
        // the SAME chain context — its results land under their own step ids, and INPUT carries
        // both the caller's param_binds (seeded first) and the shared action's own prompt.
        const shared = deps.sharedActions?.[a.ref]
        if (!shared) {
          const msg = `${a.label || a.id}: shared action '${a.ref}' is not defined`
          if (a.stop_on_error !== false) { result.error = msg; result.ok = false; return { abort: true } }
          result.errors.push(msg)
          break
        }
        // Cycle guard — a shared action that (transitively) calls itself would loop forever.
        const stack = deps._actionStack ?? []
        if (stack.includes(a.ref)) {
          result.error = `shared action cycle: ${[...stack, a.ref].join(' → ')}`
          result.ok = false
          return { abort: true }
        }
        // Build INPUT in precedence order: the action's declared param defaults (lowest), then the
        // call_action's param_binds (the caller maps its own source → each param), which win. So
        // the same action takes ``role`` from AUUSER on one screen and ULUSER on another, while its
        // defaults live on the action itself.
        const paramDefaults: Row = {}
        for (const p of shared.params ?? []) {
          if (p.default == null) continue
          // A default may be a built-in (``#LOGIN_USER#`` / ``#SYSDATE#`` / …) — resolve those;
          // a plain literal (``Y`` / ``QPRINT``) passes through unchanged.
          const d = p.default
          paramDefaults[p.name] = (d.startsWith('#') && d.endsWith('#') && d.length > 2)
            ? (resolveBuiltin(d.slice(1, -1)) ?? d)
            : d
        }
        const seed = resolveBinds(a.param_binds, ctx, formCtx)
        ctx.INPUT = { ...ctx.INPUT, ...paramDefaults, ...seed }
        // Prompt for the shared action's own prompt_fields (if any); the caller's seeded binds win
        // over the prompt for the same key (re-applied after) so a bound input isn't overwritten.
        if (shared.prompt_fields && shared.prompt_fields.length > 0) {
          const v = await deps.requestPrompt(
            { fields: shared.prompt_fields, title: shared.label ?? null, cols: null, submitLabel: null },
            shared.label || a.ref,
          )
          if (v == null) { result.cancelled = true; return { abort: true } }
          ctx.INPUT = { ...ctx.INPUT, ...v, ...seed }
        }
        // The shared action's call_api/call_plugin steps inherit THIS call_action's change_replay —
        // the operator decides replay on the screen action, not by editing the shared steps.
        if (shared.runs_on_server) {
          // its endpoints work in a session of their server (a JD Edwards form stack): run as a whole on the server, where
          // one session lasts the whole run — called step by step from here, each call would be a session of its own
          const resp = await api.post<{ ok: boolean; error?: string; errors?: string[]; messages?: string[]; returned?: Row; context?: Row }>(
            `/api/actions/${encodeURIComponent(a.ref)}/run`, { inputs: ctx.INPUT ?? {} },
          )
          Object.assign(ctx, resp.context ?? {})
          Object.assign(result.returnedValues, resp.returned ?? {})
          result.warnings.push(...(resp.messages ?? []))
          if (!resp.ok) {
            const msg = resp.error || (resp.errors ?? []).join('; ') || `${a.label || a.id}: the shared action failed`
            if (resp.error && a.stop_on_error !== false) { result.error = msg; result.ok = false; return { abort: true } }
            result.errors.push(...(resp.errors?.length ? resp.errors : [msg]))
          }
          break
        }
        const childDeps: ActionRunnerDeps = { ...deps, _actionStack: [...stack, a.ref], _replayOverride: deps._replayOverride ?? !!a.change_replay }
        for (const step of shared.steps ?? []) {
          const r = await runOneAction(step, ctx, formCtx, childDeps, result)
          if (r.abort) return r
        }
        break
      }
      case 'if': {
        const branch = evalCondition(a.condition, ctx, formCtx) ? (a.then_steps as Action[] | undefined) : (a.else_steps as Action[] | undefined)
        for (const step of branch ?? []) {
          const r = await runOneAction(step, ctx, formCtx, deps, result)
          if (r.abort) return r
        }
        break
      }
      case 'loop': {
        const arr = resolveSource(a.source, ctx, formCtx)
        if (!Array.isArray(arr)) {
          const msg = `loop '${a.id}': source '${a.source}' did not resolve to an array`
          if (a.stop_on_error !== false) { result.error = msg; result.ok = false; return { abort: true } }
          result.errors.push(msg)
          break
        }
        const savedLoop = ctx.loop
        for (const elem of arr) {
          ctx.loop = (elem && typeof elem === 'object') ? (elem as Row) : { value: elem }
          for (const step of (a.steps as Action[] | undefined) ?? []) {
            const r = await runOneAction(step, ctx, formCtx, deps, result)
            if (r.abort) { ctx.loop = savedLoop; return r }
          }
        }
        ctx.loop = savedLoop
        break
      }
      case 'return': {
        for (const [destField, sourcePath] of Object.entries(a.bindings ?? {})) {
          const v = resolveSource(sourcePath, ctx, formCtx)
          if (v != null) result.returnedValues[destField] = v
        }
        break
      }
      case 'set_field': {
        let v: unknown
        if (a.value != null) v = a.value
        else if (a.source) v = resolveSource(a.source, ctx, formCtx)
        if (v != null) result.returnedValues[a.target] = v
        break
      }
      case 'run_query': {
        // ``QueryResult.to_dict`` returns ``{rows, columns, row_count, rowcount, statement_type,
        // …}``. If we get past ``api.post`` without throwing, the call succeeded; on error
        // ``api.post`` raises ``ApiError`` which the outer ``try`` catches.
        const target = a.connector || deps.defaultConnector
        const bound = resolveBinds(a.param_binds, ctx, formCtx)
        const resp = await api.post<{
          rows?: Row[]; columns?: unknown; row_count?: number; rowcount?: number;
          statement_type?: string;
        }>(
          `/api/sql/${encodeURIComponent(target)}/${encodeURIComponent(a.query)}`,
          // Tag with the originating change-tracked screen so the backend captures this action
          // write into its package (physical capture — run_query writes are always captured).
          { params: withUpper(bound), ...(deps.changeContext ? { _change_context: { ...deps.changeContext, action: deps._originAction } } : {}) },
        )
        // 0-row write — CAN signal a config bug (CHAR-padding mismatch, wrong query variant), but
        // is also perfectly normal in a multi-step chain (an idempotent DELETE with nothing to
        // remove, an INSERT…SELECT whose source is empty for this key). It is NOT an error, so it
        // must not clutter a successful run's status — the user wants "successful", details only on
        // failure. Keep it as a console diagnostic (and the backend still logs the same case to the
        // server console with the "check the WHERE clause" hint); don't push it onto result.warnings.
        if (resp?.statement_type && resp.statement_type !== 'SELECT' && resp.rowcount === 0) {
          console.info(`action ${a.label || a.id}: ${resp.statement_type} affected 0 rows on ${target}.${a.query}`)
        }
        if (a.bind_result || a.expect) {
          const rows = Array.isArray(resp?.rows) ? resp.rows : []
          ctx[a.id] = {
            rows,
            first_row: (rows[0] ?? {}) as Row,
            success: true,
          }
        }
        const notHeld = expectFails(a, ctx, formCtx, deps.defaultConnector)
        if (notHeld) { result.error = notHeld; result.ok = false; return { abort: true } }
        break
      }
      case 'call_api': {
        // ``ApiResult.to_dict`` from the backend is
        // ``{success, status_code, url, json, body, extracted, mapped, error, duration_ms}``
        // — the parsed payload is in ``json`` (null when the response wasn't JSON), with the
        // raw text in ``body``. Note: a non-2xx response is **not** an exception — the route
        // returns HTTP 200 with ``success: false`` set, so we check the flag explicitly.
        type ApiAnswer = {
          success?: boolean; status_code?: number; error?: string | null; json?: unknown; body?: string | null
          extracted?: unknown; rows?: Row[]; warnings?: string | null; mapped?: Row
        }
        const call = (endpoint: string, binds: ParamBind[] | undefined) => {
          const bound = resolveBinds(binds, ctx, formCtx)
          return api.post<ApiAnswer>(
            `/api/http/${encodeURIComponent(a.connector)}/${encodeURIComponent(endpoint)}`,
            // A change-tracked screen CAPTURES every call (so the package shows it for review); the
            // ``replay`` opt-in rides along and decides whether APPLY re-fires it (an API call's side
            // effects can't be drift-checked). When this step runs inside a call_action, the screen's
            // call_action.change_replay (``_replayOverride``) governs; a direct call uses its own.
            deps.changeContext
              ? { ...bound, _change_context: { ...deps.changeContext, replay: deps._replayOverride ?? !!a.change_replay, action: deps._originAction } }
              : bound,
          )
        }
        const bind = (resp: ApiAnswer, warned = '') => {
          // Prefer the endpoint's ``response_field`` projection (``extracted``) when configured, then the endpoint's rows
          // when a screen can read it (``rows_field`` / ``row_map``: columns by name), else the whole answer — wrapped in
          // ``rows`` so ``<id>.first_row.<col>`` works for an object and ``<id>.rows`` for a list.
          const payload = resp?.extracted != null ? resp.extracted : resp?.rows !== undefined ? resp.rows : resp?.json
          const rows = Array.isArray(payload) ? (payload as Row[]) : (payload == null ? [] : [payload as Row])
          ctx[a.id] = {
            rows,
            first_row: (rows[0] ?? {}) as Row,
            success: true,
            // what the server warned of — the call stood (a form that stopped its button on a warning): an ``if`` reads it
            warnings: [warned, resp?.warnings ?? ''].filter(Boolean).join('; '),
            // the names the endpoint gives its answer (``response_map``: form_on_top → currentApp)
            mapped: resp?.mapped ?? {},
          }
        }
        const refused = (resp: ApiAnswer, again: boolean): { abort: boolean } | null => {
          if (resp?.success !== false) return null
          const msg = `${a.label || a.id}${again ? ' (again)' : ''}: API ${resp?.status_code ?? ''} ${resp?.error ?? ''}`.trim()
          if (a.stop_on_error !== false) { result.error = msg; result.ok = false; return { abort: true } }
          result.errors.push(msg)
          return { abort: false }
        }
        const resp = await call(a.endpoint, a.param_binds)
        const no = refused(resp, false)
        if (no) { if (no.abort) return no; break }
        const checks = a.again_when != null || a.expect != null
        if (a.bind_result || checks) bind(resp)
        // after the call — what a user does when the server answers (``this.`` = this step's answer): called again once
        // while a warning holds the form, then what must hold, else the run stops with its words
        if (a.again_when && withThis(ctx, a.id, () => evalCondition(a.again_when as Condition, ctx, formCtx))) {
          const warned = String((ctx[a.id] as Row | undefined)?.warnings ?? '')
          const again = await call(a.again_endpoint || a.endpoint, a.again_endpoint ? a.again_binds : a.param_binds)
          const stop = refused(again, true)
          if (stop) { if (stop.abort) return stop; break }
          bind(again, warned)
        }
        const notHeld = expectFails(a, ctx, formCtx, deps.defaultConnector)
        if (notHeld) { result.error = notHeld; result.ok = false; return { abort: true } }
        break
      }
      case 'call_plugin': {
        // Invoke a server-side plugin callable (``module:function``). The endpoint resolves it via
        // the same machinery nomaflow's python steps use — coerces ``params`` to each kwarg's
        // annotated type, injects ``connectors`` / ``settings``, runs it synchronously, and returns
        // ``{success, rows_affected, extras, rows, first_row}``. A failing callable comes back as a
        // 4xx → ``api.post`` raises ``ApiError``, caught by the outer try.
        const bound = resolveBinds(a.param_binds, ctx, formCtx)
        const resp = await api.post<{
          success?: boolean
          rows_affected?: number | null
          extras?: Row
          rows?: Row[]
          first_row?: Row
        }>(
          '/api/plugins/run',
          // Captured on any change-tracked screen (visible in the package); ``replay`` gates whether
          // APPLY re-runs the callable. Inside a call_action the screen's call_action.change_replay
          // (``_replayOverride``) governs; a direct call_plugin uses its own change_replay.
          { callable: a.callable, params: bound, ...(deps.changeContext ? { _change_context: { ...deps.changeContext, replay: deps._replayOverride ?? !!a.change_replay, action: deps._originAction } } : {}) },
        )
        const bindPlugin = (r: { rows?: Row[]; first_row?: Row }) => {
          const rows = Array.isArray(r?.rows) ? r.rows : []
          ctx[a.id] = { rows, first_row: (r?.first_row ?? rows[0] ?? {}) as Row, success: true }
        }
        if (a.bind_result || a.again_when || a.expect) bindPlugin(resp)
        if (a.again_when && withThis(ctx, a.id, () => evalCondition(a.again_when as Condition, ctx, formCtx))) {
          // the same function, the same values
          bindPlugin(await api.post<{ rows?: Row[]; first_row?: Row }>('/api/plugins/run', { callable: a.callable, params: bound }))
        }
        const notHeld = expectFails(a, ctx, formCtx, deps.defaultConnector)
        if (notHeld) { result.error = notHeld; result.ok = false; return { abort: true } }
        break
      }
      case 'fail': {
        // stops the run whatever stop_on_error says: it IS the error
        result.error = fillTextTemplate(a.message, (name) => messageSource(name, ctx, formCtx, deps.defaultConnector)) || a.label || a.id
        result.ok = false
        return { abort: true }
      }
      case 'notify': {
        const said = fillTextTemplate(a.message, (name) => messageSource(name, ctx, formCtx, deps.defaultConnector))
        // a long answer read in a panel (a dry run, a report): shown now, the chain going on once it is closed
        if (a.panel && deps.showPanel) { await deps.showPanel(a.label || '', said); break }
        result.warnings.push(said)
        result.tone = strongerTone(result.tone, a.tone)
        break
      }
      case 'send_notification': {
        // The rule owns channels + recipients; we send the values: the firing row / form (the
        // chain's current context) plus the explicit binds. 404 when the rule is not an action rule.
        const bound = resolveBinds(a.param_binds, ctx, formCtx)
        const resp = await api.post<{ portal_users: string[]; emails: string[]; action_ran: boolean; errors: Record<string, string> }>(
          '/api/notify/fire', { rule: a.rule, payload: { ...withUpper(formCtx), ...withUpper(bound) } },
        )
        ctx[a.id] = { rows: [], first_row: resp as unknown as Row, success: Object.keys(resp.errors ?? {}).length === 0 }
        if (Object.keys(resp.errors ?? {}).length) result.warnings.push(`${a.label || a.id}: ${Object.values(resp.errors).join('; ')}`)
        break
      }
      case 'refresh': {
        result.refresh = true
        break
      }
      case 'follow': {
        // A long job an earlier step started: its window reads the state function again every few seconds until the job
        // ends (services/follow, common/FollowWindow). Run in background lets the chain go on at once, the job still
        // followed. The last state lands under the step's id; a job that failed is said, not thrown.
        const bound = resolveBinds(a.param_binds, ctx, formCtx)
        const call = async (callable: string): Promise<FollowState> => {
          const resp = await api.post<{ extras?: Row; first_row?: Row; rows?: Row[] }>('/api/plugins/run', { callable, params: bound })
          return (resp?.extras ?? resp?.first_row ?? resp?.rows?.[0] ?? {}) as FollowState
        }
        const title = fillTextTemplate(a.title || a.label || a.id, (name) => messageSource(name, ctx, formCtx, deps.defaultConnector))
        const cancelWith = a.cancel_callable
        const last = await follow({ key: deps.followKey ?? a.id, title, poll: () => call(a.callable), everyMs: a.every_ms,
          cancel: cancelWith ? async () => { await call(cancelWith) } : undefined, cancelMessage: a.cancel_message })
        const state: Row = last === 'background' ? { state: 'running' } : (last as Row)
        ctx[a.id] = { rows: [state], first_row: state, success: last === 'background' || !['failed', 'error'].includes(String(state.state ?? '').toLowerCase()) }
        if (last !== 'background') {
          const st = String(state.state ?? '').toLowerCase()
          const line = [state.summary, state.error].filter(Boolean).join(' — ')
          if (st === 'failed' || st === 'error') { result.warnings.push(`${title}: ${line || st}`); result.tone = strongerTone(result.tone, 'error') }
          else if (line) { result.warnings.push(`${title}: ${line}`); result.tone = strongerTone(result.tone, st === 'cancelled' || Number(state.failed ?? 0) > 0 ? 'warn' : 'ok') }
        }
        break
      }
      case 'ask_assistant': {
        // The chat drawer opens on the question, filled from the row like a message (services/askAssistant). The
        // user's attention moves to the chat: the chain ends here, as after a navigate — nothing failed.
        const question = askQuestion(a.question, (name) => messageSource(name, ctx, formCtx, deps.defaultConnector))
        if (!question) throw new Error(`ask_assistant '${a.id}': the question is empty`)
        if (deps.askAssistant) deps.askAssistant(question, a.send !== false)
        else askAssistant(question, { send: a.send !== false })
        return { abort: true }
      }
      case 'confirm': {
        if (deps.confirm) {
          // ``{FIELD}`` / ``{INPUT.x}`` / ``#POOL#`` … in the message: "Reset the password of {INPUT.user} on #POOL#?"
          const ok = await deps.confirm(fillTextTemplate(a.message, (name) => messageSource(name, ctx, formCtx, deps.defaultConnector)), { confirmLabel: a.confirm_label ?? undefined, cancelLabel: a.cancel_label ?? undefined })
          if (!ok) { result.cancelled = true; return { abort: true } }
        } else {
          // No confirm provider configured — treat as a notify warning so the operator notices
          // (don't silently auto-confirm; that could fire something irreversible).
          result.warnings.push(`confirm '${a.id}': no confirm provider`)
        }
        break
      }
      case 'download': {
        // A text handed over as a file: taken from the firing context (an earlier step's answer, a column of the row),
        // the name filled like a message. Nothing to hand over is an error — an empty file would pass for the real one.
        const text = resolveSource(a.source, ctx, formCtx)
        if (text === null || text === undefined || text === '') throw new Error(`download '${a.id}': nothing to download (${a.source})`)
        const name = fileNameOf(fillTextTemplate(a.filename, (n) => resolveSource(n, ctx, formCtx)))
        const blob = new Blob([typeof text === 'string' ? text : JSON.stringify(text, null, 2)], { type: a.content_type || 'text/plain' })
        if (deps.saveFile) deps.saveFile(blob, name)
        else saveBlob(blob, name)
        break
      }
      case 'open_url': {
        // Fill the template from the firing context (chain → form / row → built-ins), then open it —
        // only an http(s) address or a path of this server; anything else is refused, not opened.
        const url = safeUrl(fillUrlTemplate(a.url, (name) => resolveSource(name, ctx, formCtx)))
        if (!url) throw new Error(`open_url '${a.id}': only http(s) addresses and paths of this server can be opened`)
        const newTab = a.new_tab !== false
        if (deps.openUrl) deps.openUrl(url, newTab)
        else window.open(url, newTab ? '_blank' : '_self', 'noopener')
        break
      }
      case 'navigate': {
        // Navigation is router-side — the caller (row-menu / toolbar) supplies the router push
        // via ``deps.navigate``. ScreenDialog hooks usually don't navigate (the dialog stays
        // open, the user saves and reads from there), so the dialog leaves ``navigate``
        // undefined; in that case we soft-warn so a stray ``navigate`` in a dialog chain
        // doesn't crash the page.
        if (deps.navigate) {
          const target = a.connector || deps.defaultConnector
          const bound = resolveBinds(a.param_binds, ctx, formCtx)
          const inline = a.inline == null ? undefined : a.inline
          // `record`: the target screen's record form, opened over this one — said only when asked
          if (a.record) deps.navigate(a.to ?? '', target, bound, a.screen, inline, true)
          else deps.navigate(a.to ?? '', target, bound, a.screen, inline)
          // The route change will unmount the firing surface — abort the rest of the chain.
          return { abort: true }
        }
        const msg = `action '${a.id}' (navigate) — no navigate handler in this context`
        console.warn(msg)
        if (a.stop_on_error !== false) { result.error = msg; result.ok = false; return { abort: true } }
        result.warnings.push(msg)
        break
      }
    }
    return { abort: false }
  } catch (e) {
    const msg = `${a.label || a.id}: ${e instanceof ApiError ? e.message : String(e)}`
    if (a.stop_on_error !== false) { result.error = msg; result.ok = false; return { abort: true } }
    // stop_on_error=false → don't abort the chain, but a step that THREW genuinely failed — record
    // it as an error (always surfaced), not a benign warning that gets console-logged and lost.
    result.errors.push(msg)
    return { abort: false }
  }
}

/** Top-level entry — runs a list of actions sequentially with a fresh chain context. The
 *  ``initialInput`` seeds ``ctx.INPUT`` (caller-passed params + any pre-existing form state
 *  the caller wants to expose under the INPUT bucket). ``formCtx`` is the firing context the
 *  plain-field source fallback reads from (dialog form / clicked row).
 *
 *  ScreenDialog calls this for ``dialog.on_load`` / ``on_save`` / ``on_cancel`` / per-tab
 *  ``actions`` button clicks. Future row_menu / toolbar wiring (Slice C) will reuse it. */
/** The tone that wins when several messages are shown together: the one that asks most of the reader. */
export function strongerTone(a: ChainResult['tone'], b: ChainResult['tone']): ChainResult['tone'] {
  const rank = { ok: 0, info: 1, warn: 2, error: 3 } as const
  if (!a) return b ?? undefined
  if (!b) return a
  return rank[b] > rank[a] ? b : a
}

export async function runChain(
  actions: ReadonlyArray<Action>,
  initialInput: Row,
  formCtx: Row,
  deps: ActionRunnerDeps,
): Promise<ChainResult> {
  const ctx: ChainCtx = { ...(deps.context ?? {}), INPUT: { ...initialInput } }
  const result: ChainResult = {
    ok: true,
    warnings: [],
    errors: [],
    refresh: false,
    cancelled: false,
    returnedValues: {},
  }
  for (const a of actions) {
    // Tag this top-level action's whole subtree (incl. nested call_action steps) with its label,
    // so captured writes record which action triggered them ("import security") and the change
    // package can group + name the batch by action rather than showing a bare count.
    const subDeps = { ...deps, _originAction: deps._originAction ?? (a.label || a.id) }
    const { abort } = await runOneAction(a, ctx, formCtx, subDeps, result)
    if (abort) break
  }
  return result
}
