// ScreenDialog — the modal form shown when the TableView opens a row for editing or "Add row".
// Built from a Screen's `dialog` (tabs → fields → optional lookup_param_binds). For each
// `ScreenField.name` we look up the matching column on the read result to pick the right widget
// (BOOLEAN / ENUM / LOOKUP / number / date / text) and reuse the dictionary's resolved display
// rule. LOOKUP combos resolve their `lookup_param_binds` at *call time* — a `source` bind reads
// the current form's value of `<source>`, a `value` bind is a literal; both feed the lookup spec's
// `params`, which the lookup service already passes as URL binds and uses as a client-side filter.
//
// Save POSTs to /api/sql/{connector}/{update_query|insert_query} with the row's values (uppercased
// + `:_ORIGINAL` keys for edit, same shape the inline grid editor sends). Cancel discards. Tabs
// flagged `hide_on_add` / `hide_on_edit` drop out in the matching mode. Fields with `hidden=true`
// are skipped; `disabled=true` renders read-only; `required=true` triggers HTML5 validation; a
// `colspan` widens the field across the tab's CSS grid (`cols` wide). When a screen has no dialog
// the TableView falls back to its existing inline grid-edit flow.
import { createContext, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { Copy, Lock as LockIcon, Maximize2, Minimize2, Save, Trash2, X, Zap } from 'lucide-react'
import { ApiError } from '../../api/client'
import { useToasts } from '../../common/Toasts'
import { savedToast } from '../../services/toasts'
import { Banner, Button, ConfirmModal, ErrorDetails, Modal, ModalBody, ModalFooter, ModalHeader, NestedOverlay, NestedScreenDialogModal, Overlay, Row as FlexRow, ScreenDialogModal, SpinnerRing, useViewport } from '../../common'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import type { Column } from '../../types/connectors'
import type { Action, ColumnGroup, FormTab, ScreenDetail, ScreenField, ScreenTab } from '../../types/screens'
import { colors, fontSize, fonts, media } from '../../theme'
import { entityKeyOf, evalConditions, matchedDefaultWhen, offeredOn, type Row } from './dialogHelpers'
import { saveScreenRow, deleteScreenRow } from './saveScreenRow'
import { CellWrap, FieldRow, isPassword } from './FieldRow'
import { NestedFormView, NestedTableView } from './NestedTab'
import { useActionPrompt } from './useActionPrompt'
import { useRecordLock } from './useRecordLock'
import { usePanel } from './usePanel'
import { resolveAutoFill, runChain } from './actionRunner'
import { useDirtyGuard } from '../../tabs/dirtyGuard'
import StageStrip, { type StageTone } from '../../common/StageStrip'
import { iconFor } from '../../components/SidebarMenu'
import { fillText } from '../../services/reader'
import { useDescribe } from './useDescribe'

/** Narrow a ScreenTab to FormTab — the original "grid of fields" kind. A tab without a
 *  ``type`` discriminator is treated as a form (matches `parse_screens` backward compat).
 *  Used to skip nested-tab kinds from the parent's seeding / submit loops — those tabs
 *  manage their own read query + form state internally. */
function isFormTab(tab: ScreenTab): tab is FormTab {
  return tab.type === undefined || tab.type === 'form'
}

export type DialogMode = 'edit' | 'add'

/** A reference-mode NestedFormView registers a save function with its parent ScreenDialog via this
 *  context. After the parent's own update/insert succeeds, ``submit()`` walks the registry and
 *  awaits each entry sequentially — main row first, then each reused child form contributes its own
 *  write. A throwing save aborts the chain and surfaces on the parent's error banner; the dialog
 *  stays open so the operator can retry.
 *
 *  ``parentExtra`` carries values the parent write just produced that aren't in the parent's form
 *  state yet — specifically the server-assigned SEQUENCE/auto-ID PK from an ADD (returned on the
 *  insert as ``resolved_binds``). The nested saver resolves its ``source`` binds against the parent
 *  form state MERGED with these, so a child insert can tie to the parent's brand-new PK in the same
 *  Save instead of requiring the operator to save the parent first. */
export type NestedSaver = (parentExtra?: Record<string, unknown>) => Promise<void>
export interface NestedSaversCtx {
  /** Mount a saver under *tabId*. Idempotent — re-registering replaces the previous fn (which is
   *  exactly what we want when NestedFormView's closure captures a new `formValues`). */
  register: (tabId: string, fn: NestedSaver) => void
  unregister: (tabId: string) => void
}
export const NestedSaversContext = createContext<NestedSaversCtx | null>(null)

// the form drawn beside its list (a screen's editor view): a card filling its column, no overlay
const InlineOuter = styled.div`display: flex; flex-direction: column; flex: 1; min-height: 0; min-width: 0;`
const InlineCard = styled.div`
  display: flex; flex-direction: column; flex: 1; min-height: 0; border: 1px solid ${colors.border}; border-radius: 10px;
  background: ${colors.bg.card}; overflow: hidden;
  & > div:nth-of-type(2) { flex: 1; min-height: 0; overflow: auto; }
`
const STAGE_TONES: StageTone[] = ['blue', 'green', 'purple', 'orange']
const TabStrip = styled.div`
  display: flex; gap: 4px; margin-bottom: 12px; border-bottom: 1px solid ${colors.border};
  /* Phone-width window: the tabs scroll sideways in their bar (overflow-y pinned: with only
     overflow-x set the browser adds a vertical scroll too). */
  ${media.tablet} {
    flex-shrink: 0; overflow-x: auto; overflow-y: hidden; scrollbar-width: none;
    & > button { flex-shrink: 0; white-space: nowrap; }
  }
`
const TabBtn = styled.button<{ $active?: boolean }>`
  height: 32px; padding: 0 14px; border: none; border-bottom: 2px solid transparent; background: transparent;
  color: ${({ $active }) => ($active ? colors.text.primary : colors.text.muted)};
  border-bottom-color: ${({ $active }) => ($active ? colors.blue.main : 'transparent')};
  font-size: ${fontSize.sm}; font-family: ${fonts.sans}; cursor: pointer;
  font-weight: ${({ $active }) => ($active ? 600 : 400)};
  &:hover { color: ${colors.text.primary}; }
`
const FieldGrid = styled.div<{ $cols: number }>`
  display: grid; grid-template-columns: repeat(${({ $cols }) => $cols}, 1fr); gap: 12px;
  /* Phone-width window: one field per line (a field's own span folds too: FieldRow's CellWrap). */
  ${media.tablet} { grid-template-columns: minmax(0, 1fr); }
`

// what a save or an action said, kept in sight between the scrolling body and the buttons
const SaidStrip = styled.div`
  flex-shrink: 0; display: flex; flex-direction: column; gap: 8px; padding: 10px 20px 12px; max-height: 32vh; overflow: auto;
  border-top: 1px solid ${colors.border};
`

export function ScreenDialog({
  open, mode, screen, columns, row, connector, keyColumns, saveContext, onClose, onSaved, nested = false, inline = false, onDirtyChange, heading,
}: {
  open: boolean
  mode: DialogMode
  /** the full screen definition (dialog + update/insert query refs) */
  screen: ScreenDetail
  /** the read result's columns — used to resolve display rules / widget kinds per field. */
  columns: Column[]
  /** the row being edited (mode='edit'). For 'add' an empty / default-filled row. */
  row: Row
  /** the screen's effective connector — same one the screen's read query lives on. */
  connector: string
  /** Result columns that identify a row (v1's ``col_key`` / ``QueryDef.key_columns``). In
   *  ``mode='add'`` the dialog auto-suppresses the LOOKUP widget on these fields — the user is
   *  *creating* a new key value, not picking an existing one (v1 hand-set ``col_rules =
   *  "DISABLED"`` on these columns; v2 derives it from the existing ``key_columns`` metadata
   *  so no operator config is needed). On ``edit`` mode the LOOKUP renders as usual. */
  keyColumns?: string[]
  /** Values every save carries under the row's own (an API screen's parameters). */
  saveContext?: Row
  onClose: () => void
  /** The row changed — refresh the grid (the TableView reruns its SELECT). Refresh only: the form
   *  closes itself (``onClose``) after a successful save / delete, and stays open with its error
   *  when a hook failed after the row was written (closing it here hid that error). */
  onSaved: () => void
  /** When opened from inside another ScreenDialog (e.g. NestedTableView's row click → edit a
   *  related-rules row), use the smaller auto-height modal variant + bumped Overlay z-index so
   *  the parent's frame remains visible behind it and the sub doesn't dominate the viewport. */
  nested?: boolean
  /** Drawn in place (a screen's editor view): a card filling its column, no overlay; Cancel discards the edits. */
  inline?: boolean
  /** Told whether the record holds edits not saved (the editor view asks before moving to another record). */
  onDirtyChange?: (dirty: boolean) => void
  /** Drawn in place: the record's own name as the heading (its list's card title) */
  heading?: string
}) {
  const { t } = useTranslation()
  const { describe } = useDescribe(columns)
  const showPanel = usePanel()   // a notify step marked `panel`: its text read in a dialog
  const toasts = useToasts()
  const { sharedActions } = useWorkspace()
  const dlg = screen.dialog
  // Filter tabs by mode (v1's tab_disable_add/_edit → hide_on_add/_edit). An empty list after the
  // filter shouldn't happen in practice but we surface it as a banner instead of crashing.
  const tabs = useMemo<ScreenTab[]>(() => {
    if (!dlg) return []
    return dlg.tabs.filter((tab) => (mode === 'add' ? !tab.hide_on_add : !tab.hide_on_edit))
  }, [dlg, mode])

  // Lowercase set of key-column names — used on ``add`` to suppress the LOOKUP dropdown for
  // a key column (the user is creating a new PK value, not picking an existing one — same
  // intent as v1's ``col_rules = "DISABLED"`` for PKs, but auto-derived from ``key_columns``
  // so no per-field operator config is needed). Recomputed when the metadata changes.
  const keyColumnSet = useMemo(() => new Set((keyColumns ?? []).map((k) => k.toLowerCase())), [keyColumns])
  // Key columns that arrived PRE-SEEDED from the parent — a nested sub-dialog binds the parent's
  // PK into the FK key via ``param_binds`` (see NestedTab: the add row is ``{...bound}``). On add we
  // suppress the lookup ONLY for these: the lookup's async options would otherwise clobber the
  // seeded value and cause an FK violation, so the seed renders as a plain input. The OTHER key
  // columns (user-picked FKs — e.g. license_csi_components' component / metric) are NOT seeded, so
  // they keep their lookups. A top-level dialog seeds nothing → no suppression at all.
  const seededKeySet = useMemo(() => {
    const s = new Set<string>()
    const r = row as Record<string, unknown> | null | undefined
    if (!r) return s
    const lc = new Map(Object.entries(r).map(([k, v]) => [k.toLowerCase(), v]))
    for (const k of keyColumnSet) {
      const v = lc.get(k)
      if (v != null && v !== '') s.add(k)
    }
    return s
  }, [row, keyColumnSet])

  const [tabIdx, setTabIdx] = useState(0)
  const [formValues, setFormValues] = useState<Row>({})
  const [savedRow, setSavedRow] = useState<Row>({})  // the *original* values keyed by field name (for `:<FIELD>_ORIGINAL`)
  // What the nested tabs bind from: every loaded column of the row (a link column need not be a
  // field — a detail's key the screen hides), the live form values on top.
  const bindValues = useMemo<Row>(() => ({ ...savedRow, ...formValues }), [savedRow, formValues])
  // Per-field "already-seeded" baseline for editable (lock=false) default_when rules: the forced
  // value last applied, so the seed fires once when the condition becomes active and the operator's
  // later edits aren't clobbered. Locked defaults don't use this (they force continuously).
  const seededRef = useRef<Record<string, string>>({})
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Fullscreen / restore toggle for the top-level dialog — the default 900×700 envelope can be
  // tight on a many-tab / many-field screen (NOMASX1 settings_applications has 31 fields on the
  // Default tab alone). Operator clicks the maximize icon in the header, the modal grows to
  // 100vw / 100vh. Doesn't apply when ``nested`` (those are intentionally smaller so the parent
  // remains visible behind). Resets to windowed on each open.
  const [fullscreen, setFullscreen] = useState(false)
  // Phone-width window: the form already takes the whole screen (Modal's media rule).
  const { compact } = useViewport()
  useEffect(() => { if (!open) setFullscreen(false) }, [open])

  // Duplicate: in EDIT mode, "Duplicate" turns the current record into a NEW one — the form keeps
  // every value the operator sees, but the dialog now behaves as ADD (Save → insert_query, a fresh
  // PK is assigned). ``duplicating`` overrides the parent's ``mode`` prop for that purpose; it's
  // reset whenever the dialog (re-)opens or the underlying row changes so reopening an existing row
  // is a normal edit again.
  const [duplicating, setDuplicating] = useState(false)
  // The ORIGINAL record at the moment Duplicate was clicked — surfaced to on_duplicate actions under
  // ``SOURCE_<col>`` keys so they can read the source's key (which the new row drops).
  const duplicateSourceRef = useRef<Row>({})
  useEffect(() => { setDuplicating(false) }, [open, row])
  const effMode: DialogMode = duplicating ? 'add' : mode

  // Reference-mode nested-form save coordination — each NestedFormView (a ``nested_form`` tab that
  // reuses another screen's form) registers its own save function here. Stored in a ref so
  // re-registers (each time the nested form's closure captures a new ``formValues``) don't re-render
  // the parent; the registry is only walked when the parent's submit() fires.
  const nestedSaversRef = useRef<Map<string, NestedSaver>>(new Map())
  const nestedSaversCtx = useMemo<NestedSaversCtx>(() => ({
    register: (id, fn) => { nestedSaversRef.current.set(id, fn) },
    unregister: (id) => { nestedSaversRef.current.delete(id) },
  }), [])

  // Case-insensitive lookup: the DB result rows have lowercase keys (Postgres folds unquoted
  // identifiers); a ScreenField.name from the migration is uppercase (col_target). Match by
  // lower-casing on both sides so we read the right cell when seeding the form.
  const valueFor = useCallback((field: string, src: Row): unknown => {
    if (field in src) return src[field]
    const lk = field.toLowerCase()
    if (lk in src) return src[lk]
    for (const k of Object.keys(src)) if (k.toLowerCase() === lk) return src[k]
    return undefined
  }, [])

  // Resolve each ScreenField.name to its read-result column (case-insensitive), once per change.
  // Hoisted above the seeding effect so we can skip password fields when seeding.
  const colByName = useMemo(() => {
    const m = new Map<string, Column>()
    for (const c of columns) m.set(c.name.toLowerCase(), c)
    return m
  }, [columns])

  // Re-seed when the dialog (re-)opens or the underlying row changes. The form state is keyed by
  // ScreenField.name (whatever case the screen uses) so on save we can post `{NAME: v}` with the
  // case the migrated update_query expects. `add` mode also applies field defaults. Password
  // fields are NEVER seeded with the stored value — that's a hash / ENC: ciphertext, and putting
  // it in the form means it (a) shows up in the masked input as long-look-alike dots, (b) gets
  // posted back on save, overwriting whatever the user might have set elsewhere. The seeded
  // `savedRow` still carries the original for non-password `:<COL>_ORIGINAL` binds.
  // Seed once per (open, mode, row, dialog): the grid's refresh after a save hands the form a NEW
  // columns array for the same row — re-seeding on it wiped the values and the error of a form kept
  // open because a hook failed after the row was written.
  const seededFor = useRef<{ open: boolean; mode: DialogMode; row: Row; dlg: unknown } | null>(null)
  useEffect(() => {
    if (!open || !dlg) { seededFor.current = null; return }
    const last = seededFor.current
    if (last && last.open === open && last.mode === mode && last.row === row && last.dlg === dlg) return
    seededFor.current = { open, mode, row, dlg }
    const seeded: Row = {}
    const original: Row = {}
    // ``savedRow`` carries the ORIGINAL of EVERY loaded column (not just the rendered fields) so the
    // migrated _put's WHERE ``:<COL>_ORIGINAL`` binds resolve even for hidden / non-field key columns
    // (mirrors NestedTab). Keyed by the canonical column name so the case matches the bind; passwords
    // are never rebound. Seeding of the visible fields happens in the loop below.
    for (const [k, v] of Object.entries(row ?? {})) {
      const rc = colByName.get(k.toLowerCase()) ?? null
      if (isPassword(rc)) continue
      original[rc?.name ?? k] = v
    }
    // Only seed the parent's own form tabs — nested-form / nested-table tabs manage their own
    // read query + state inside the NestedFormView / NestedTableView components.
    for (const tab of dlg.tabs.filter(isFormTab)) {
      for (const f of tab.fields ?? []) {
        const col = colByName.get(f.name.toLowerCase()) ?? null
        const v = valueFor(f.name, row)
        if (v !== undefined) original[f.name] = v
        if (isPassword(col)) continue   // seeded blank — user types a new password to change it
        if (v !== undefined) seeded[f.name] = v
        else if (mode === 'add' && f.default != null && f.default !== '') seeded[f.name] = f.default
        else if (mode === 'add' && col?.rule?.kind === 'auto_fill') {
          // v1's `dd_rules` SYSDATE / CURRENT_DATE / LOGIN — auto-fill the field on add. The
          // operator can still type over the seed. Explicit `f.default` above wins (the operator
          // set it on this dialog specifically, so they meant it). Edit mode keeps the row's
          // existing value, even when the column is auto_fill-ruled — we don't want to overwrite
          // the original SYSDATE / LOGIN that was captured at insert time.
          const filled = resolveAutoFill(col.rule.source)
          if (filled != null) seeded[f.name] = filled
        }
      }
    }
    // Editable (lock=false) defaults: in a true EDIT, mark the active default as already-applied so
    // the seed doesn't overwrite the loaded value; in add leave it unset so it seeds (Duplicate
    // clears the baseline itself). Keyed on ``mode``, not ``effMode``: this effect must NOT re-run
    // when Duplicate flips the mode — it would re-seed the SOURCE row (key included) into the form
    // and into ``savedRow``, and the saved key then makes every 1:1 column group look existing, so
    // the group is UPDATEd under the new key (0 rows, silently) instead of INSERTed.
    const baseline: Record<string, string> = {}
    if (mode === 'edit') {
      for (const tab of dlg.tabs.filter(isFormTab)) {
        for (const f of (tab as FormTab).fields ?? []) {
          const dw = matchedDefaultWhen(f.default_when, seeded)
          if (dw && dw.lock === false) baseline[f.name] = dw.default
        }
      }
    }
    seededRef.current = baseline
    setFormValues(seeded)
    setSavedRow(original)
    setTabIdx(0)
    setError(null)
  }, [open, mode, row, dlg, valueFor, colByName])

  // Conditional forced defaults (column ``default_when``): when a discriminator field matches, set
  // the target field to the rule's value. Reactive — re-runs as the form changes so a discriminator
  // flip updates dependents live. Two modes per the rule's ``lock``:
  //   • lock !== false (default): the value is system-determined — force it continuously
  //     (``fieldStateOf`` also disables the field, so the operator never edits it).
  //   • lock === false: SEED once when the default becomes active (its forced value differs from the
  //     remembered baseline), then leave the field editable — the operator's edits aren't clobbered.
  useEffect(() => {
    if (!dlg) return
    const updates: Record<string, unknown> = {}
    const active = new Set<string>()
    for (const tab of dlg.tabs.filter(isFormTab)) {
      for (const f of (tab as FormTab).fields ?? []) {
        const dw = matchedDefaultWhen(f.default_when, formValues)
        if (!dw) continue
        active.add(f.name)
        const forced = String(dw.default)
        if (dw.lock !== false) {
          if (String(formValues[f.name] ?? '') !== forced) updates[f.name] = dw.default
        } else if (seededRef.current[f.name] !== forced) {
          // Newly active (or discriminator changed value) → seed once; thereafter leave it alone.
          seededRef.current[f.name] = forced
          if (String(formValues[f.name] ?? '') !== forced) updates[f.name] = dw.default
        }
      }
    }
    // Forget the baseline for fields whose default_when no longer matches, so a return to the
    // condition re-seeds.
    for (const k of Object.keys(seededRef.current)) if (!active.has(k)) delete seededRef.current[k]
    if (Object.keys(updates).length) setFormValues((prev) => ({ ...prev, ...updates }))
  }, [formValues, dlg])

  // The row lock: another session's lock (``foreignLock``) makes the form read-only.
  const { foreignLock, formatLockTime } = useRecordLock({ open, mode, screen, keyColumns, row, valueFor })
  // A foreign lock, the screen's own ``read_only`` flag, or an existing row that fails the
  // screen's ``editable_when`` rule makes the dialog view-only: the same gate already hides
  // Save / Delete / Duplicate and disables every field input below.
  const rowLockedByRule = mode === 'edit' && !!screen.editable_when?.length && !evalConditions(screen.editable_when, row ?? {})
  const readOnly = foreignLock != null || !!screen.read_only || rowLockedByRule


  const onFieldChange = useCallback((name: string, v: unknown) => {
    setFormValues((p) => ({ ...p, [name]: v }))
  }, [])

  // column_name → actual field_name (case-insensitive) across every FormTab. Drives the lookup
  // return-bind write-back: a LOOKUP pick produces a ``{targetColumn: value}`` map per the picked
  // column's ``return_binds`` (the explicit replacement for v1's auto-by-dd return mapping); we
  // write each value to the matching sibling field. Case-insensitive — return_binds.column is
  // normalised uppercase, form fields keep their own case.
  const nameToFieldName = useMemo(() => {
    const m = new Map<string, string>()
    if (!dlg) return m
    for (const tab of dlg.tabs.filter(isFormTab)) {
      for (const f of tab.fields ?? []) {
        const key = f.name.toLowerCase()
        if (!m.has(key)) m.set(key, f.name)
      }
    }
    return m
  }, [dlg])
  const onLookupReturnValues = useCallback((returnValues: Record<string, unknown>) => {
    setFormValues((p) => {
      const next = { ...p }
      let touched = false
      for (const [col, v] of Object.entries(returnValues)) {
        next[nameToFieldName.get(col.toLowerCase()) ?? col] = v
        touched = true
      }
      return touched ? next : p
    })
  }, [nameToFieldName])

  // The action prompt (``prompt_fields``): ``requestPrompt`` for the action runner, the dialog it opens.
  const { requestPrompt, confirmStep, promptDialog } = useActionPrompt()

  // Run a list of actions through the recursive runner (:file:`actionRunner.ts`). Slice B
  // (Phase 6 4d) added the chain context — each action lands its prompt values under
  // ``INPUT.<name>`` and (when ``bind_result = true``) its rows under the step's ``id``, so
  // a later step can reference them via ``ParamBind {source: '<id>.first_row.<col>'}``.
  // ChainAction / IfAction / LoopAction / ReturnAction execute recursively from there.
  //
  // The runner is decoupled from React via ``ActionRunnerDeps``: we pass the screen's
  // effective connector (``defaultConnector``) and the same imperative-prompt resolver the
  // old inline runner used (``requestPrompt``). The result shape stays the same
  // ``{ok, warnings, refresh, error?}`` the old runner returned, plus a ``returnedValues``
  // dict from any :class:`ReturnAction` / :class:`SetFieldAction` — we merge that back into
  // ``formValues`` so the dialog reflects the workflow's output (v1's RETURN semantics).
  //
  // Backward-compat: a hand-written flat ``list[Action]`` (no chain wrapper) still works —
  // each top-level action runs sequentially against the same chain context, just without the
  // explicit grouping a v1 named-workflow migration would emit.
  const runOnSaveActions = useCallback(async (
    actions: Action[],
    baseCtx: Row,
    opts?: { track?: boolean },
  ): Promise<{ ok: boolean; warnings: string[]; errors: string[]; refresh: boolean; error?: string; cancelled?: boolean }> => {
    // Only the write hooks (on_save/insert/update, on_delete) tag their action calls for change
    // capture — on_load / on_cancel are read/UI and must not land in the package. Gated on the
    // screen actually being change-tracked.
    // entity_key = the firing row's natural key (e.g. AUUSER=DEMO), so an action's writes/calls
    // group under the record they fired for instead of showing keyless in the package.
    const changeContext = opts?.track && screen.change_tracked
      ? { app: screen.app, screen: screen.id, entity_key: entityKeyOf(screen.columns, baseCtx) }
      : undefined
    const result = await runChain(actions, baseCtx, baseCtx, {
      showPanel,
      defaultConnector: connector,
      requestPrompt,
      confirm: confirmStep,
      sharedActions: sharedActions ?? undefined,
      changeContext,
    })
    // :class:`ReturnAction` / :class:`SetFieldAction` write into the caller's form — apply
    // those before returning so the dialog reflects the workflow's output. Match by
    // field-name case-insensitively (Postgres lowercases columns; v1 migration emits upper).
    if (Object.keys(result.returnedValues).length > 0) {
      setFormValues(prev => {
        const next: Row = { ...prev }
        for (const [k, v] of Object.entries(result.returnedValues)) {
          const matched = Object.keys(next).find(existing => existing.toLowerCase() === k.toLowerCase())
          next[matched ?? k] = v
        }
        return next
      })
    }
    // Soft cancel (a prompt dismissed) maps to ok=true with no error (no banner); ``cancelled`` says
    // so — a tab action then reports nothing rather than "· OK".
    return {
      ok: result.ok,
      warnings: result.warnings,
      errors: result.errors,
      refresh: result.refresh,
      error: result.error,
      cancelled: result.cancelled,
    }
  }, [connector, requestPrompt, confirmStep, sharedActions, screen.change_tracked, screen.app, screen.id, screen.columns, showPanel])

  // ``screen.actions`` was previously mirrored as in-dialog buttons in the footer. Removed —
  // the v1 model attaches actions either to *events* (``ly_evt_cpt`` → ``dialog.on_save``,
  // fires automatically on Save) or as *per-tab InputAction buttons* (``ly_dlg_col
  // col_component='InputAction'`` → ``tab.actions``). ``actionStatus`` surfaces the outcome
  // of a per-tab button click; ``actionBusy`` tracks the firing button to show a spinner.
  const [actionStatus, setActionStatus] = useState<{ message: string; tone: 'ok' | 'error' } | null>(null)
  const [actionBusy, setActionBusy] = useState<string | null>(null)
  // ``on_load`` fires once per record the form opens on — after seeding completes — and again when
  // Duplicate turns it into a new record. The ref gates against refiring on every formValues change
  // while the dialog stays open.
  const onLoadFiredRef = useRef(false)
  useEffect(() => { if (!open) onLoadFiredRef.current = false }, [open])
  const fireTabAction = useCallback(async (a: Action) => {
    setActionBusy(a.id); setActionStatus(null)
    // Action ParamBinds resolve against the live form state — same context as on_save.
    const ctx: Row = { ...savedRow, ...formValues }
    // A tab button is an operator-initiated write (e.g. "import security" / "merge security"), so
    // track it like on_save/on_insert: ``track: true`` tags its calls so a change-tracked screen
    // captures them into the package. Read-only tab actions (refresh / navigate) tag nothing —
    // capture is gated by an actual write / change_replay on the backend, so this is safe for all.
    const result = await runOnSaveActions([a], ctx, { track: true })
    setActionBusy(null)
    if (result.cancelled) return   // the operator dismissed the action's prompt: nothing ran, nothing to report
    if (!result.ok) {
      setActionStatus({ message: result.error || a.label || a.id, tone: 'error' })
    } else if (result.errors.length > 0) {
      // The chain continued (stop_on_error=false) but a step failed — show it with an error tone
      // so a swallowed query failure can't masquerade as success.
      setActionStatus({ message: result.errors.join(' · '), tone: 'error' })
    } else {
      // For ``notify`` the action emits its own message via warnings; for run_query / refresh
      // / navigate we surface a generic "<label> · OK" so the operator sees feedback.
      const msg = result.warnings.length > 0
        ? result.warnings.join(' · ')
        : `${a.label || a.id} · ${t('http.ok')}`
      setActionStatus({ message: msg, tone: 'ok' })
    }
    // An action that asks for a refresh changed the data: refresh the grid and close the form — left
    // open, it would keep the values it loaded and a later Save would write them back over the change.
    if (result.refresh) { onSaved(); onClose() }
  }, [formValues, savedRow, runOnSaveActions, onSaved, onClose, t])

  // ``dialog.on_load`` — fires once after the dialog opens *and* the seeding effect has run
  // (so formValues + savedRow reflect the loaded row). Useful for: refreshing a lookup,
  // prefetching related data, logging the open. Failures surface on the action status banner
  // but don't block the open — the user can still edit. The ``onLoadFiredRef`` gate above
  // makes sure we only fire once per open session, not on every formValues tick.
  useEffect(() => {
    if (!open || !dlg || onLoadFiredRef.current) return
    const actions = (dlg.on_load ?? []) as Action[]
    onLoadFiredRef.current = true
    if (actions.length === 0) return
    void (async () => {
      // The record the form opened on is part of what the actions see even before the seeding above has
      // reached the state (both effects run on the same render): without it an action that asks "is
      // this field empty?" answered yes on a record being EDITED — and replaced its key with a new one.
      // Not after Duplicate: the form then holds a new record, its key dropped.
      const opened: Row = mode === 'add' || duplicating ? {} : (row ?? {})
      const ctx: Row = { ...opened, ...savedRow, ...formValues }
      const result = await runOnSaveActions(actions, ctx)
      if (!result.ok) setActionStatus({ message: result.error || t('dialog.onLoadFailed'), tone: 'error' })
      else if (result.errors.length > 0) setActionStatus({ message: result.errors.join(' · '), tone: 'error' })
      if (result.refresh) onSaved()
    })()
  }, [open, dlg, formValues, savedRow, runOnSaveActions, onSaved, t, mode, duplicating, row])

  // Dirty tracking — true when any field's current value differs from the seeded original.
  // Compared as strings so a number-typed input that the user typed identical to the saved
  // value doesn't show as dirty. Used by ``handleClose`` to gate the close on an unsaved-
  // changes confirm; cleared by a successful submit (formValues is replaced + savedRow
  // updates implicitly via the seeding effect on the next open).
  //
  // Password fields are skipped: their seeded value is the stored hash / ``ENC:`` blob and
  // the form is *intentionally* empty (the dialog's "leave blank to keep" pattern). Without
  // this skip every dialog with a password column shows the "Unsaved changes" modal on
  // close even with no edits — settings_applications hit this on every open via the
  // Connection / Audit Trail / Custom SQL tabs.
  const isDirty = useMemo(() => {
    // Compare only the EDITABLE form fields against their originals — NOT every key in savedRow.
    // savedRow now carries every loaded column (for the _put's :<COL>_ORIGINAL binds), so iterating
    // it would flag hidden / non-field columns (absent from formValues) as changed and pop the
    // unsaved-changes modal on a no-op cancel. A field with any value is always in formValues
    // (seeding adds it whenever the row value is defined), so its keys are the complete edit set.
    for (const k of Object.keys(formValues)) {
      const cur = formValues[k]
      const curStr = cur == null ? '' : String(cur)
      // A password field with the form left blank is *not* dirty even though savedRow holds
      // the stored hash — that's the intentional seeding skip. Once the user types anything,
      // the field becomes dirty (curStr ≠ "") and flows through to the regular comparison.
      if (curStr === '' && isPassword(colByName.get(k.toLowerCase()) ?? null)) continue
      const seed = savedRow[k]
      const seedStr = seed == null ? '' : String(seed)
      if (curStr !== seedStr) return true
    }
    return false
  }, [formValues, savedRow, colByName])
  useEffect(() => { onDirtyChange?.(isDirty) }, [isDirty, onDirtyChange])
  useDirtyGuard(isDirty)          // an open record with edits not saved: the shell asks before a closed tab or a reload loses them

  // ``dialog.on_cancel`` — fires before the dialog actually closes. A failing action *blocks*
  // the close (the operator sees the error and can retry or fix); when stop_on_error = false
  // on every step, the close goes through anyway. The Overlay's click-outside and the Cancel
  // button both go through ``handleClose``; with unsaved changes the close is gated on a
  // Save / Discard / Stay confirm modal so a misclick can't lose edits.
  const [closing, setClosing] = useState(false)
  const [confirmClose, setConfirmClose] = useState(false)
  const runCancelChain = useCallback(async (): Promise<boolean> => {
    const actions = (dlg?.on_cancel ?? []) as Action[]
    if (actions.length === 0) return true
    setClosing(true); setActionStatus(null)
    const ctx: Row = { ...savedRow, ...formValues }
    const result = await runOnSaveActions(actions, ctx)
    setClosing(false)
    if (!result.ok || result.errors.length > 0) {
      const msg = result.error || result.errors.join(' · ') || t('dialog.onCancelFailed')
      setActionStatus({ message: msg, tone: 'error' })
      return false   // block the close
    }
    return true
  }, [dlg, savedRow, formValues, runOnSaveActions, t])
  const handleClose = useCallback(async () => {
    if (closing) return
    if (isDirty) { setConfirmClose(true); return }
    const ok = await runCancelChain()
    if (ok) onClose()
  }, [closing, isDirty, runCancelChain, onClose])

  // Delete (edit mode + screen.delete_query). v1 didn't have this; v2 adds it as a useful
  // convenience — you're already editing a row, you decide to drop it. Confirms first. After
  // the row is deleted, ``screen.on_delete`` fires with the row's original values; on success
  // the dialog closes + the caller's onSaved() refreshes the grid.
  const [deleting, setDeleting] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  // Duplicate the open record into a new one: drop the key columns (so a fresh PK is assigned by
  // the sequence, or typed by the operator) and flip to add-mode behaviour. Every other value the
  // operator sees is kept, so they just tweak + Save → insert_query writes a new row. ``savedRow``
  // is cleared so no ``:_ORIGINAL`` WHERE binds carry over from the source record.
  const handleDuplicate = useCallback(() => {
    setFormValues((prev) => {
      duplicateSourceRef.current = { ...prev }   // full original incl. key — for on_duplicate
      const next = { ...prev }
      for (const k of Object.keys(next)) {
        if (keyColumnSet.has(k.toLowerCase())) delete next[k]
      }
      return next
    })
    setSavedRow({})
    seededRef.current = {}   // editable (lock=false) defaults seed again on the copy, as on an Add
    // the form now holds a NEW record: its opening actions run again, as when a form opens to add
    // (an identifier an action asks an outside system for is asked for the copy too)
    onLoadFiredRef.current = false
    setError(null)
    setDuplicating(true)
  }, [keyColumnSet])

  const handleDelete = useCallback(async () => {
    if (!screen.delete_query) return
    setDeleting(true); setError(null); setActionStatus(null)
    try {
      const targetConn = screen.connector || connector
      // Delete the related 1:1 group rows first (FK-safe), then the main row — mirrors the
      // multi-table split on Save so a delete doesn't orphan the related rows. Capture the main
      // delete's rowcount so we can detect a no-op delete (200 OK + rowcount 0). The most common
      // cause is a CHAR-padding mismatch on the WHERE clause — covered by the pool's
      // ``trim_strings`` flag on Oracle/JDE — but stale data, the wrong delete_query, or a race
      // with another deleter can also produce it. We surface as a hard error here (rather than the
      // chain's soft warning) because the operator's intent on Delete is unambiguous.
      const resp = await deleteScreenRow({
        connector: targetConn, saveConnector: screen.save_connector, screenRef: { app: screen.app, id: screen.id }, row: savedRow,
        columnGroups: (screen.column_groups ?? []) as ColumnGroup[],
        mainDeleteQuery: screen.delete_query,
        context: saveContext,
      })
      if (resp?.rowcount === 0) {
        setDeleting(false)
        setError(t('dialog.deleteNoMatch', {
          }))
        return
      }
      // Row-level on_delete hook — fires once with the deleted row's values as context.
      const onDelete = (screen.on_delete ?? []) as Action[]
      if (onDelete.length > 0) {
        const result = await runOnSaveActions(onDelete, savedRow, { track: true })
        if (!result.ok || result.errors.length > 0) {
          // Row was deleted; the chain failed (aborted, or continued past a stop_on_error=false
          // step that still failed). Surface clearly and still refresh so the user sees the new
          // state. Same convention as on_save failure.
          setError(t('dialog.onSaveFailed', { message: result.error || result.errors.join(' · ') || '' }))
          onSaved()
          setDeleting(false)
          return
        }
      }
      setDeleting(false)
      onSaved()
      onClose()
    } catch (e) {
      setDeleting(false)
      setError(e instanceof ApiError ? e.message : String(e))
    }
  }, [screen, savedRow, connector, runOnSaveActions, onSaved, onClose, t, saveContext])

  // The active tab's action buttons — shown in the footer (always visible, regardless of
  // body scroll). Each tab kind (form / nested_table) carries its own list via the shared
  // ``_ScreenTabBase.actions`` field.
  // A button with a ``visible_when`` is offered when its conditions hold on the record (the form's values over it).
  const currentTabActions: Action[] = useMemo(() => {
    const tab = tabs[Math.min(tabIdx, tabs.length - 1)] ?? null
    return offeredOn((tab?.actions ?? []) as Action[], { ...(row ?? {}), ...formValues })
  }, [tabs, tabIdx, row, formValues])

  // a plain function, not a useCallback: only buttons call it (its identity never mattered), and it reads the
  // state of the moment — `duplicating` / `effMode` among others — where the memoized one could hold an old value
  const submit = async () => {
    const targetQuery = effMode === 'edit' ? screen.update_query : screen.insert_query
    if (!targetQuery) {
      setError(t(effMode === 'edit' ? 'table.editNoUpdate' : 'table.editNoInsert'))
      return
    }
    // Collect every value that's on a *currently visible* field on a non-hidden tab. Fields
    // hidden by `visible_when` (or `hidden = true`) are dropped on UPDATE so a now-irrelevant
    // column keeps its current DB value (same behaviour as v1 — a hidden field on save isn't
    // written). On INSERT we INCLUDE hidden fields when they carry a value in formValues —
    // there's no current DB value to preserve, and seeded binds (e.g. a nested_table tab's
    // parent-PK bind into the FK column) MUST land or the backend's sequence-auto-fill /
    // default-substitution machinery fires for an empty bind and the row gets the wrong PK.
    // Password fields with empty values are still dropped on both modes so we don't overwrite
    // the stored hash / ENC: ciphertext with NULL or "".
    const sent: Row = {}
    // The parent's save only collects its own form tabs' fields. Nested-form tabs write through
    // their own update/insert queries (slice 2 — coordinated via a register-on-parent-save hook).
    for (const tab of tabs.filter(isFormTab)) {
      for (const f of tab.fields ?? []) {
        if (!fieldStateOf(f).visible && effMode !== 'add') continue
        if (!(f.name in formValues)) continue
        const v = formValues[f.name]
        // On add, also skip empty hidden fields — there's no point binding NULL to a hidden
        // column the operator never saw; let the backend's defaults take over. Only hidden
        // fields WITH a value (from seed / bind / explicit default) flow through.
        if (effMode === 'add' && !fieldStateOf(f).visible && (v == null || v === '')) continue
        const col = colByName.get(f.name.toLowerCase()) ?? null
        if (isPassword(col) && (v == null || v === '')) continue
        sent[f.name] = v
      }
    }
    // Required fields (static ``required`` or a ``required_when`` that holds) block the save when
    // empty — the asterisk is a promise, not a hint. Only visible fields count: a field hidden by
    // ``visible_when`` is not written, so it cannot be demanded either.
    const missing: string[] = []
    for (const tab of tabs.filter(isFormTab)) {
      for (const f of tab.fields ?? []) {
        const st = fieldStateOf(f)
        if (!st.visible || !st.required) continue
        const v = formValues[f.name]
        if (v == null || v === '') missing.push(f.label || f.name)
      }
    }
    if (missing.length > 0) {
      setError(t('dialog.requiredMissing', { fields: missing.join(', ') }))
      return
    }
    setSaving(true); setError(null)
    try {
      // For password fields we never had the original ciphertext in the form (seeded blank), so
      // dropping them from `savedRow` keeps the update-query's SET clause from binding `:PASSWORD`
      // to undefined — text() omits unmentioned params, but a key with the wrong value would still
      // overwrite. The migrated _put queries reference :PASSWORD only in their SET clause; not
      // sending it means the column keeps its current DB value. (When the user *did* type a new
      // password, `sent` carries it and overrides.)
      // Write the main row + any related 1:1 column groups in one pass — the multi-table split
      // lives in the shared saveScreenRow helper (also used by the grid). Captures the server-
      // assigned SEQUENCE PK on add.
      const { rowcount: mainRowcount, resolvedBinds, said } = await saveScreenRow({
        connector,
        saveConnector: screen.save_connector,
        screenRef: { app: screen.app, id: screen.id },
        mode: effMode,
        sent,
        savedRow,
        columns,
        columnGroups: (screen.column_groups ?? []) as ColumnGroup[],
        mainUpdateQuery: screen.update_query,
        mainInsertQuery: screen.insert_query,
        isPassword: (name) => isPassword(colByName.get(name.toLowerCase()) ?? null),
        context: saveContext,
      })
      // Values the server assigned for binds we left empty — the SEQUENCE/auto-ID PK on an ADD.
      // Merge into the parent state handed to nested savers so a child insert can bind the new PK.
      const parentExtra: Row = { ...sent, ...resolvedBinds }
      // No-op UPDATE — same pathology as the no-op DELETE above: the SQL succeeded but
      // the WHERE clause matched 0 rows (most often a CHAR-padding mismatch covered by
      // the pool's ``trim_strings`` flag, sometimes a stale primary-key value or the
      // wrong update_query). INSERT can't be 0-row at this layer (the SQL would have
      // raised), so only edit mode is checked.
      if (effMode === 'edit' && mainRowcount === 0) {
        setSaving(false)
        setError(t('dialog.updateNoMatch', {
          }))
        return
      }
      // Reference-mode nested-form saves — walk the registry of NestedFormView savers in
      // registration order (Map iteration is insertion order), each contributing its own reused
      // screen's ``update_query`` / ``insert_query``. A throwing saver aborts the chain and surfaces
      // on the parent's banner; the main row is already written so the user can retry the nested save.
      for (const [tabId, save] of nestedSaversRef.current) {
        try {
          await save(parentExtra)
        } catch (e) {
          setSaving(false)
          setError(t('dialog.nestedSaveFailed', {
            tab: tabId,
            message: e instanceof ApiError ? e.message : String(e),
          }))
          onSaved()  // main row was written — refresh so the user sees the new primary state
          return
        }
      }
      // Run on_save actions against a snapshot of the full form (sent values + savedRow merged so
      // ParamBind `source` can reach untouched columns too, e.g. the PK on the main row).
      // Then run the matching row-level hook on the screen — on_insert (add) or on_update (edit).
      // Both chains see the same context. on_insert / on_update are independent of dialog.on_save
      // so an operator can wire e.g. v1 FormsTable evt 2 actions there without polluting on_save.
      // Include the server-assigned binds (a SEQUENCE/auto-ID PK filled on insert) so a hook can
      // bind the NEW row's key even when it wasn't typed in the form.
      const ctx: Row = { ...savedRow, ...sent, ...resolvedBinds }
      // Duplicate: expose the ORIGINAL record under ``SOURCE_<col>`` keys so on_duplicate actions can
      // read the source row's key (dropped on the new row) — e.g. copy F95921 role rows from
      // SOURCE_RLUSER to the new RLUSER. The duplicate fires on_duplicate INSTEAD of on_insert.
      if (duplicating) {
        for (const [k, v] of Object.entries(duplicateSourceRef.current)) ctx[`SOURCE_${k}`] = v
      }
      const dialogActions = (screen.dialog?.on_save ?? []) as Action[]
      const screenRowActions = duplicating
        ? ((screen.on_duplicate ?? []) as Action[])
        : effMode === 'add'
          ? ((screen.on_insert ?? []) as Action[])
          : ((screen.on_update ?? []) as Action[])
      const actions = [...dialogActions, ...screenRowActions]
      const result = actions.length > 0
        ? await runOnSaveActions(actions, ctx, { track: true })
        : { ok: true, warnings: [], errors: [], refresh: false }
      setSaving(false)
      if (!result.ok) {
        // The *main* save succeeded; only the action chain failed. Tell the user clearly that the
        // primary row is written but some follow-up did not — they decide whether to retry, edit,
        // or close.
        setError(t('dialog.onSaveFailed', { message: result.error || '' }))
        onSaved()  // refresh anyway so the user sees the new primary state
        return
      }
      // The chain didn't abort (every failing step had stop_on_error=false), but a step still
      // FAILED — surface it. ``stop_on_error: false`` means "keep going", NOT "hide it"; a silently
      // swallowed query error is exactly the regression we're fixing. Keep the dialog open with the
      // error banner; the primary row is saved, so still refresh.
      if (result.errors.length > 0) {
        setError(t('dialog.onSaveFailed', { message: result.errors.join(' · ') }))
        onSaved()
        return
      }
      // success — surface any non-fatal warnings (notify messages, skipped stubs with
      // stop_on_error=false) but proceed to close + refresh.
      // What the save said stays on screen once the form is closed: the server's own words on what it did
      // (an endpoint's ``message_field``), what it warned about, and the messages of the on-save steps.
      const record = (keyColumns ?? []).map((k) => valueFor(k, ctx)).filter((v) => v !== null && v !== undefined && v !== '').join(' ')
      const about = [screen.label || screen.id, record].filter(Boolean).join(' · ')
      const notice = savedToast(about, said)
      if (notice) toasts.show(notice)
      if (result.warnings.length > 0) toasts.show({ tone: 'info', title: about, message: result.warnings.join(' · '), sticky: false })
      onSaved()
      onClose()
      void result.refresh  // refresh is implied by onSaved() — the caller (TableView) re-runs the read.
    } catch (e) {
      setSaving(false)
      setError(e instanceof ApiError ? e.message : String(e))
    }
  }

  // Resolve a field's effective hidden / required / disabled per render — `*_when` lists, when
  // non-empty, override the static flags. The eval runs against the live `formValues`, so as the
  // user types in field A, dependent fields B/C re-render with new visibility / requirement.
  const fieldStateOf = (f: ScreenField) => {
    const visibleByRule = (f.visible_when?.length ?? 0) > 0
      ? evalConditions(f.visible_when, formValues)
      : !f.hidden
    const requiredByRule = (f.required_when?.length ?? 0) > 0
      ? evalConditions(f.required_when, formValues)
      : !!f.required
    const disabledByRule = (f.disabled_when?.length ?? 0) > 0
      ? evalConditions(f.disabled_when, formValues)
      : !!f.disabled
    // Per-row-mode lock (column-level): a column flagged disable_on_add is read-only while adding,
    // disable_on_edit while editing — the SAME setting the grid bulk-editor honours. `effMode`
    // already folds Duplicate (an edit-of → add). ORed on top of the rule/static disabled.
    const modeLocked = effMode === 'add' ? !!f.disable_on_add : !!f.disable_on_edit
    // A conditional forced default (default_when) currently holds AND it locks (lock !== false) →
    // the value is system-determined, so disable the field. A lock=false default only seeds the
    // value (handled by the effect above) and leaves the field editable.
    const dw = matchedDefaultWhen(f.default_when, formValues)
    const forcedLocked = dw !== undefined && dw.lock !== false
    return { visible: visibleByRule, required: requiredByRule, disabled: disabledByRule || modeLocked || forcedLocked }
  }

  if (!open || !dlg) return null
  const currentTab = tabs[Math.min(tabIdx, tabs.length - 1)] ?? null
  const title = dlg.title || screen.label || screen.id
  // The parent's grid `cols` only applies when the current tab is a form-shaped tab; nested
  // form tabs carry their own `cols`, nested tables ignore it. Default 2 columns.
  const isForm = currentTab ? isFormTab(currentTab) : false
  const gridCols = isForm && currentTab && (currentTab as FormTab).cols ? (currentTab as FormTab).cols! : 2
  // Drop fields that don't pass their visibility rule. Their values stay in form state so a
  // condition flipping back later restores them — but on submit, the same eval drops them again.
  const visibleFields = isForm && currentTab
    ? ((currentTab as FormTab).fields ?? []).filter((f) => fieldStateOf(f).visible)
    : []

  // Pick the modal frame: top-level dialogs get the fixed-height ScreenDialogModal (so the
  // Save button doesn't move as tabs swap content); a nested sub-dialog gets the smaller
  // auto-height variant on a bumped-z-index Overlay so the parent stays visible behind it.
  const OverlayEl = inline ? InlineOuter : nested ? NestedOverlay : Overlay
  const ModalEl = inline ? InlineCard : nested ? NestedScreenDialogModal : ScreenDialogModal
  return (
    <NestedSaversContext.Provider value={nestedSaversCtx}>
    <OverlayEl onClick={() => { void handleClose() }}>
      <ModalEl $fullscreen={!nested && !inline && fullscreen} onClick={(e) => e.stopPropagation()} data-dialog-inline={inline ? '' : undefined}>
        <ModalHeader>
          <FlexRow gap={8} style={{ justifyContent: 'space-between', alignItems: 'center' }}>
            <span style={{ flex: 1 }}>
              {inline && heading ? heading : effMode !== 'edit' ? t('dialog.addTitle', { title }) : readOnly ? t('dialog.viewTitle', { title }) : t('dialog.editTitle', { title })}
            </span>
            {/* Fullscreen / restore — only meaningful for the top-level dialog (nested ones are
                deliberately smaller so the parent's frame stays visible). Same affordance the
                Screen Designer modal uses; ``aria-pressed`` exposes the on/off state without
                two icons in the DOM. */}
            {!nested && !inline && !compact && (
              <Button
                $variant="ghost"
                $size="sm"
                onClick={() => setFullscreen((v) => !v)}
                title={fullscreen ? t('common.restore') : t('common.maximize')}
                aria-pressed={fullscreen}
              >
                {fullscreen ? <Minimize2 size={13} /> : <Maximize2 size={13} />}
              </Button>
            )}
          </FlexRow>
        </ModalHeader>
        <ModalBody>
          {tabs.length === 0 ? (
            <Banner $tone="info">{t('dialog.noVisibleTabs')}</Banner>
          ) : (
            <>
              {tabs.length > 1 && dlg.stages ? (
                // the tabs as stages: a card each (its icon, its title, what its summary says of the record)
                <div style={{ marginBottom: 12 }} data-dialog-stages>
                  <StageStrip compact={inline} current={tabs[Math.min(tabIdx, tabs.length - 1)].id} onPick={(id) => setTabIdx(Math.max(0, tabs.findIndex((x) => x.id === id)))}
                    stages={tabs.map((tab, i) => {
                      const Icon = iconFor(tab.icon ?? undefined) ?? Zap
                      return { id: tab.id, tone: STAGE_TONES[i % STAGE_TONES.length], icon: <Icon size={14} />, title: tab.label || tab.id,
                        // its ``summary`` filled as a card says it: a code as its label, a day as it reads
                        what: fillText(tab.summary, { ...row, ...formValues }, describe) || '—' }
                    })} />
                </div>
              ) : tabs.length > 1 && (
                <TabStrip role="tablist">
                  {tabs.map((tab, i) => (
                    <TabBtn key={tab.id} type="button" role="tab" aria-selected={i === tabIdx} $active={i === tabIdx} onClick={() => setTabIdx(i)}>
                      {tab.label || tab.id}
                    </TabBtn>
                  ))}
                </TabStrip>
              )}
              {/* Render every tab, hide inactive ones via CSS — nested-form / nested-table tabs need
                  to stay MOUNTED across tab switches so their form/fetch state + saver registration
                  persist (otherwise a user editing JD Edwards, switching to Connexion, and coming
                  back would lose their edits). FormTab content reads from the parent's shared
                  `formValues` so it can render only the active tab safely. */}
              {tabs.map((tab, i) => {
                const active = i === tabIdx
                if (tab.type === 'nested_form') {
                  return (
                    <div key={tab.id} style={{ display: active ? 'block' : 'none' }}>
                      <NestedFormView tab={tab} parentFormValues={bindValues} parentConnector={connector} app={screen.app} parentMode={mode} parentDuplicating={duplicating} parentReadOnly={readOnly} />
                    </div>
                  )
                }
                if (tab.type === 'nested_table') {
                  return (
                    <div key={tab.id} style={{ display: active ? 'block' : 'none' }}>
                      <NestedTableView tab={tab} parentFormValues={bindValues} parentConnector={connector} app={screen.app} parentReadOnly={readOnly} />
                    </div>
                  )
                }
                // FormTab — lazy render: only mount when active. The state (formValues) lives on
                // the parent, so switching tabs keeps the values intact. Filters its fields through
                // `fieldStateOf` (visible_when / required_when / disabled_when).
                if (!active) return null
                return (
                  <div key={tab.id}>
                    <FieldGrid $cols={gridCols}>
                      {visibleFields.map((f) => {
                        const st = fieldStateOf(f)
                        return (
                          <FieldRow
                            key={f.name}
                            field={f}
                            column={colByName.get(f.name.toLowerCase()) ?? null}
                            formValues={formValues}
                            onChange={onFieldChange}
                            connector={connector}
                            fileKeys={keyColumns}
                            fileRow={row}
                            // Foreign-lock wins over per-field rules: every input is
                            // disabled when someone else holds the row's lock. The
                            // banner above the body explains why.
                            disabled={st.disabled || readOnly}
                            required={st.required}
                            // Suppress a key column's lookup on add ONLY when it was SEEDED from
                            // the parent (nested sub-dialog FK) — the async lookup would clobber
                            // the seed (FK violation). Non-seeded keys keep their lookups so a
                            // user-picked composite key works (license_csi_components: CSI is
                            // seeded → plain; component + metric are picked → lookups).
                            suppressLookup={effMode === 'add' && seededKeySet.has(f.name.toLowerCase())}
                            onLookupPick={onLookupReturnValues}
                          />
                        )
                      })}
                      {visibleFields.length === 0 && (
                        <CellWrap $span={gridCols}>
                          <Banner $tone="info">{t('dialog.noVisibleFields')}</Banner>
                        </CellWrap>
                      )}
                    </FieldGrid>
                  </div>
                )
              })}
            </>
          )}
          {/* Foreign-lock banner — shown when another user holds the row's lock. Every
              input is disabled (see ``disabled={st.disabled || readOnly}`` above), Save
              + Delete are hidden in the footer; the banner tells the operator *why*.
              Auto-clears when the other user releases the lock — no reopen needed,
              the live broadcast updates ``foreignLock`` and the form becomes editable. */}
          {foreignLock && (
            <Banner $tone="info">
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
                <LockIcon size={14} />
                {t('dialog.lockedBy', {
                  user: foreignLock.username, when: formatLockTime(foreignLock.acquired_at),
                })}
              </span>
            </Banner>
          )}
        </ModalBody>
        {/* What a save or an action said: between the body and the buttons, never scrolled out of sight —
            a tall field (an XML shown as code) used to push it below the fold. */}
        {(error || actionStatus) && (
          <SaidStrip data-dialog-said>
            {error && <ErrorDetails message={error} />}
            {actionStatus && (
              <Banner $tone={actionStatus.tone}>
                <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <span style={{ flex: 1 }}>{actionStatus.message}</span>
                  <button
                    type="button"
                    onClick={() => setActionStatus(null)}
                    style={{ background: 'transparent', border: 'none', cursor: 'pointer', color: 'inherit', padding: 0, display: 'inline-flex' }}
                    aria-label={t('common.cancel')}
                  >
                    <X size={12} />
                  </button>
                </span>
              </Banner>
            )}
          </SaidStrip>
        )}
        <ModalFooter>
          {/* Tab actions live on the LEFT of the footer (always visible — they used to sit
              inside the scrolling body, so on a tall tab content the user had to scroll past
              the nested table to reach Import Security / Merge Roles). ``marginRight: auto`` on
              the left group pushes Delete / Cancel / Save to the right. */}
          {currentTabActions.length > 0 && (
            <FlexRow gap={6} style={{ marginRight: 'auto', flexWrap: 'wrap' }}>
              {currentTabActions.map((a) => (
                <Button
                  key={a.id}
                  $size="sm"
                  $variant="ghost"
                  onClick={() => { void fireTabAction(a) }}
                  disabled={saving || closing || actionBusy != null}
                  title={a.id}
                >
                  {actionBusy === a.id
                    ? <SpinnerRing size={13} thickness={2} />
                    : <Zap size={13} />} {a.label || a.id}
                </Button>
              ))}
            </FlexRow>
          )}
          <FlexRow gap={8}>
            {/* Delete (edit mode + delete_query). v1 didn't have this — delete lived on the
                table — but it's a useful v2 extension: you may want to edit + decide to drop
                the row without closing the dialog first. Confirms before firing. */}
            {effMode === 'edit' && screen.delete_query && !readOnly && (
              <Button
                $size="sm"
                $variant="danger"
                onClick={() => setConfirmDelete(true)}
                disabled={saving || closing || deleting}
                title={t('common.delete')}
              >
                {deleting ? <SpinnerRing size={13} thickness={2} /> : <Trash2 size={13} />} {t('common.delete')}
              </Button>
            )}
            {/* Duplicate (edit mode + insert_query) — turn this record into a new one: drop the key
                columns, switch to add behaviour, keep the rest. Mirrors the table's bulk-edit
                duplicate, but from inside the open form. Hidden once duplicating (effMode → add). */}
            {effMode === 'edit' && screen.insert_query && !screen.disable_add && !readOnly && (
              <Button
                $size="sm"
                $variant="ghost"
                onClick={handleDuplicate}
                disabled={saving || closing || deleting}
                title={t('dialog.duplicate')}
              >
                <Copy size={13} /> {t('dialog.duplicate')}
              </Button>
            )}
            <Button $size="sm" $variant="ghost" onClick={() => { void handleClose() }} disabled={saving || closing || deleting}>
              {closing ? <SpinnerRing size={13} thickness={2} /> : <X size={13} />} {t('common.cancel')}
            </Button>
            {/* Save hidden when another user holds the lock — they can't save anyway
                (every input is disabled), and removing the button makes the read-only
                state unambiguous. Cancel stays so the operator can close the dialog. */}
            {!readOnly && (
              <Button $size="sm" $variant="primary" onClick={submit} disabled={saving || closing || deleting || tabs.length === 0}>
                {saving ? <SpinnerRing size={13} thickness={2} /> : <Save size={13} />} {t('common.save')}
              </Button>
            )}
          </FlexRow>
        </ModalFooter>
      </ModalEl>
    </OverlayEl>
    {/* Unsaved-changes guard — Save / Discard / Stay. Shown only when the form is dirty AND
        the user attempts to close. Stops a misclick on the overlay (or Cancel) from blowing
        away edits. ``Save`` reuses the main submit flow so on_save / on_insert / on_update
        all fire as if the user clicked Save in the footer; ``Discard`` runs on_cancel then
        closes; ``Stay`` simply dismisses the prompt and leaves the dialog open. */}
    {confirmClose && (
      <Overlay onClick={(e) => { e.stopPropagation(); setConfirmClose(false) }} style={{ zIndex: 600 }}>
        <Modal style={{ width: 'min(440px, 95vw)' }} onClick={(e) => e.stopPropagation()}>
          <ModalHeader>{t('dialog.unsavedTitle')}</ModalHeader>
          <ModalBody>{t('dialog.unsavedMessage')}</ModalBody>
          <ModalFooter>
            <FlexRow gap={8}>
              <Button $size="sm" $variant="ghost" onClick={() => setConfirmClose(false)} disabled={saving || closing}>
                {t('dialog.unsavedStay')}
              </Button>
              <Button
                $size="sm"
                $variant="danger"
                onClick={async () => {
                  setConfirmClose(false)
                  const ok = await runCancelChain()
                  if (ok) onClose()
                }}
                disabled={saving || closing}
              >
                {closing ? <SpinnerRing size={13} thickness={2} /> : <X size={13} />} {t('dialog.unsavedDiscard')}
              </Button>
              <Button
                $size="sm"
                $variant="primary"
                onClick={() => { setConfirmClose(false); void submit() }}
                disabled={saving || closing}
              >
                {saving ? <SpinnerRing size={13} thickness={2} /> : <Save size={13} />} {t('common.save')}
              </Button>
            </FlexRow>
          </ModalFooter>
        </Modal>
      </Overlay>
    )}
    {/* Delete-row guard — single confirm, fires ``handleDelete`` on Yes. */}
    {confirmDelete && (
      <ConfirmModal
        title={t('dialog.deleteTitle')}
        message={t('dialog.deleteMessage')}
        confirmLabel={t('common.delete')}
        variant="danger"
        onConfirm={() => { setConfirmDelete(false); void handleDelete() }}
        onCancel={() => setConfirmDelete(false)}
      />
    )}
    {/* The action prompt — above the form's modal, below any further nested confirm. */}
    {promptDialog}
    </NestedSaversContext.Provider>
  )
}
