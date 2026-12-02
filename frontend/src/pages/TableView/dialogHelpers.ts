// Small helpers shared between ScreenDialog and the nested-table component — pulling these out
// of ScreenDialog so NestedTableTab can reuse the same param-bind resolution and case-insensitive
// value lookup. Everything here stays type-light + side-effect-free.
import type { Column } from '../../types/connectors'
import type { FieldCondition, ParamBind } from '../../types/screens'

export type Row = Record<string, unknown>

/** The firing row's natural key — ``{KEYCOL: value}`` from the screen columns flagged ``key``,
 *  read case-insensitively and upper-cased to match the capture's key convention. Threaded into
 *  ``_change_context`` so an action's writes/invocations are stamped with the record they fired
 *  for (e.g. AUUSER=DEMO) and group under it in the change package. ``undefined`` when the screen
 *  declares no key columns or the row carries no value for them. */
export function entityKeyOf(columns: readonly Column[] | undefined, row: Row): Record<string, unknown> | undefined {
  const out: Record<string, unknown> = {}
  for (const c of columns ?? []) {
    if (!c.key) continue
    const v = valueFor(c.name, row)
    if (v != null && v !== '') out[c.name.toUpperCase()] = v
  }
  return Object.keys(out).length ? out : undefined
}

/** Send both the as-is keys and UPPERCASE copies — same trick as the inline grid editor:
 *  the migrated `_put`/`_post`/`_delete` queries use v1's uppercase column names, while
 *  Postgres returns the read result's columns lowercased. `text()` only binds what its SQL
 *  references, so the extras are harmless. */
export function withUpper(o: Row): Row {
  const out: Row = { ...o }
  for (const [k, v] of Object.entries(o)) out[k.toUpperCase()] = v
  return out
}

/** For the migrated `_put`'s WHERE rebind: each `:<NAME>` becomes `:<NAME>_ORIGINAL` so editing
 *  a key column still updates the right row (the SET clause untouched — the new value). */
export function originalKeys(row: Row): Row {
  return Object.fromEntries(Object.entries(row).map(([k, v]) => [`${k}_ORIGINAL`, v]))
}

/** Case-insensitive lookup over a row's keys. The DB result rows have lowercase keys
 *  (Postgres folds unquoted identifiers); a ScreenField.name from the migration is uppercase.
 *  Match by lower-casing on both sides so we read the right cell. */
export function valueFor(field: string, src: Row): unknown {
  if (field in src) return src[field]
  const lk = field.toLowerCase()
  if (lk in src) return src[lk]
  for (const k of Object.keys(src)) if (k.toLowerCase() === lk) return src[k]
  return undefined
}

/** Evaluate a list of FieldCondition predicates against the dialog's current form state. The
 *  list AND-s — every predicate must hold. An empty list returns `false` (= no condition
 *  asserted; the caller falls back to the static flag). `value` is a literal (string match)
 *  or a list (membership). Field names match case-insensitively (Postgres lowercases). */
export function evalConditions(rules: FieldCondition[] | undefined, formValues: Row): boolean {
  if (!rules || rules.length === 0) return false
  for (const r of rules) {
    const key = Object.keys(formValues).find((k) => k.toLowerCase() === r.field.toLowerCase())
    const live = key != null ? formValues[key] : undefined
    // Trim both sides — a field value picked from a JDE UDC lookup can be space-padded while the
    // condition's allowed values are clean config (matches the grid's columnVisibleNow).
    const liveStr = (live == null ? '' : String(live)).trim()
    if (Array.isArray(r.value)) {
      if (!r.value.some((x) => String(x).trim() === liveStr)) return false
    } else if (liveStr !== String(r.value).trim()) {
      return false
    }
  }
  return true
}

/** Whether a click on this row follows the screen's route: there is one, and the row is one it is for
 *  (``row_click_route_when``, every rule holding — none: every row). Any other row opens the screen's own record. */
export function routeIsFor(route: string | null | undefined, when: FieldCondition[] | undefined, row: Row): boolean {
  return !!route && (!when?.length || evalConditions(when, row))
}

/** A conditional forced-default rule (``ColumnHint.default_when``). ``lock`` (default true) forces +
 *  disables the field; ``lock === false`` seeds the value but leaves it editable. */
export type DefaultWhenRule = { field: string; value: string | string[]; default: string; lock?: boolean }

/** The FIRST default_when rule whose {field, value} condition holds, or undefined. Caller decides
 *  what to do with it (force the value; lock the field only when ``rule.lock !== false``). */
export function matchedDefaultWhen(rules: DefaultWhenRule[] | undefined, values: Row): DefaultWhenRule | undefined {
  if (!rules || rules.length === 0) return undefined
  for (const r of rules) {
    if (evalConditions([{ field: r.field, value: r.value }], values)) return r
  }
  return undefined
}

/** The conditional forced-default value for a column given the current values (the matched rule's
 *  ``default``), or undefined when none match. Reuses {@link evalConditions} for trim-tolerant,
 *  case-insensitive matching. */
export function forcedDefault(rules: DefaultWhenRule[] | undefined, values: Row): string | undefined {
  return matchedDefaultWhen(rules, values)?.default
}

/** The ACTIVE display rule for a column/field given the current row/form values: the first
 *  ``rules_when`` whose {field, value} condition holds wins (its rule may be null → plain input),
 *  else the base rule. Generic over the rule type so it serves both the grid (Column.rule) and the
 *  dialog (ScreenField.rule). The discriminator match reuses {@link evalConditions}. */
export function applyRulesWhen<R>(
  rulesWhen: { field: string; value: string | string[]; rule: R | null }[] | undefined,
  baseRule: R | null | undefined,
  values: Row,
): R | null {
  if (rulesWhen && rulesWhen.length) {
    for (const rw of rulesWhen) {
      if (evalConditions([{ field: rw.field, value: rw.value }], values)) return rw.rule
    }
  }
  return baseRule ?? null
}

/** The active ``rules_when`` ENTRY for the current values (the first whose {field, value} holds),
 *  or null when none match (→ use the base rule + the column's BASE binds). Lets a caller read the
 *  active rule AND its per-rule ``lookup_param_binds`` / ``return_binds`` together — they travel as
 *  one entry, so a conditional lookup binds exactly the params it needs (and no sibling rule's). */
export function activeRulesWhen<E extends { field: string; value: string | string[] }>(
  rulesWhen: E[] | undefined,
  values: Row,
): E | null {
  for (const rw of rulesWhen ?? []) {
    if (evalConditions([{ field: rw.field, value: rw.value }], values)) return rw
  }
  return null
}

/** Resolve a list of ParamBinds against the current form state. `value` binds are literals;
 *  `source` binds read the live value of another field on the same form (column name,
 *  case-insensitive). Empty / missing values are dropped — the caller decides whether that
 *  means "no narrowing" (a lookup), "this column keeps its current DB value" (a writable
 *  query), or "skip this fetch" (a nested form that needs its FK to resolve). Reserved
 *  built-ins (`#LOGIN_USER#`/`#SYSDATE#`/…) are skipped — wired in a future auth slice. */
/** Whether every bind of *binds* got a value in *bound* — a nested tab filtered on part of its link
 *  (an address's line number without the address) would show other parents' rows, so it loads
 *  nothing until the whole link resolves. Built-in sources (``#…#``) are not the parent's to give. */
export function bindsComplete(binds: ReadonlyArray<ParamBind> | undefined, bound: Record<string, string>): boolean {
  return (binds ?? []).every((b) => (b.source?.startsWith('#') && (b.value == null || b.value === '')) || b.param in bound)
}

/** *base* with *top* laid over it, a key of *top* replacing the same key in any case — Postgres
 *  returns ``apps_id`` where the server's resolved binds say ``APPS_ID``; a plain spread keeps both and
 *  a case-insensitive lookup then finds the stale one first. */
export function overlayCI(base: Row, top: Row): Row {
  const out: Row = { ...base }
  for (const [k, v] of Object.entries(top)) {
    for (const existing of Object.keys(out)) if (existing !== k && existing.toLowerCase() === k.toLowerCase()) delete out[existing]
    out[k] = v
  }
  return out
}

export function resolveBindList(binds: ReadonlyArray<ParamBind> | undefined, formValues: Row): Record<string, string> {
  const out: Record<string, string> = {}
  for (const b of binds ?? []) {
    if (b.value != null && b.value !== '') { out[b.param] = String(b.value); continue }
    if (b.source && !b.source.startsWith('#')) {
      const key = Object.keys(formValues).find((k) => k.toLowerCase() === b.source!.toLowerCase())
      const v = key != null ? formValues[key] : undefined
      if (v != null && String(v) !== '') out[b.param] = String(v)
    }
  }
  return out
}

/** The actions offered on *row*: those without a ``visible_when``, and those whose conditions all hold on it. */
export function offeredOn<A extends { visible_when?: FieldCondition[] }>(actions: A[], row: Row): A[] {
  return actions.filter((a) => !a.visible_when?.length || evalConditions(a.visible_when, row))
}
