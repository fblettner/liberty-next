// One field row inside a ScreenDialog tab — a switch over the column's resolved rule (when
// present) + format/type to pick the right widget. Pulled out of ScreenDialog so the dialog
// grid renders each field consistently: BOOLEAN → Checkbox, ENUM → SearchSelect (rule values),
// LOOKUP → SearchSelect (resolved options from useLookupTables), password → masked Input,
// numeric/date/text → Input of the matching type. `disabled` / `required` come pre-computed
// from the parent (they fold both the static flag and the per-condition rule). Values are
// kept in the parent's `formValues` map by column name (the read result's case — which is
// what the row already uses).
import { lookupTones, toneOf } from '../../services/tones'
import { CodeField } from './CodeField'
import { codeFileName, codeFormat } from '../../services/codeText'
import { useMemo, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Checkbox, DatePicker, DateTimePicker, Field, Input, SearchSelect, SearchSelectMulti, Tag, Textarea, matchOption } from '../../common'
import { joinCodes, splitCodes } from '../../services/multiCodes'
import type { Column } from '../../types/connectors'
import type { ScreenField } from '../../types/screens'
import { type LookupSpec, lookupKey, lookupOptions, lookupCellColumns, useLookupTables } from '../../services/lookups'
import { colors, fontSize, fonts, radius, media } from '../../theme'
import { cssColor, formatLink, isDateTimeColumn, localDateTime } from '../../services/cells'
import { OpenFormatted } from './FormatValue'
import { PairsField } from './PairsField'
import { InsertNames } from './InsertNames'
import { ChecklistField } from './ChecklistField'
import { checklistGroups } from '../../services/checklist'
import { insertName } from '../../services/insertName'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import { type Row, resolveBindList, applyRulesWhen, activeRulesWhen } from './dialogHelpers'
import { endpointParams, serviceParams } from '../../services/pairs'
import type { ParamDef } from '../../types/connectors'

export const CellWrap = styled.div<{ $span: number }>`
  grid-column: span ${({ $span }) => $span}; min-width: 0;
  /* Phone-width window: the form is one column — a span would open a second one. */
  ${media.tablet} { grid-column: auto; }
`
const ReadOnlyBox = styled.div`
  display: block; width: 100%; box-sizing: border-box; padding: 6px 10px; min-height: 32px;
  border: 1px solid ${colors.border}; border-radius: ${radius.md}; background: ${colors.bg.input};
  color: ${colors.text.muted}; font-size: ${fontSize.sm}; font-family: ${fonts.mono};
  white-space: pre-wrap; overflow-wrap: anywhere;
`

// ── widget choice mirrors ResultTable.editCtrlOf — keep both in sync. ─────────
function isNumericish(fmt: string, typ: string) { return fmt === 'number' || fmt === 'integer' || /int|numeric|decimal|float|double|real/.test(typ) }
// ``jdedate`` is a JDE Julian (CYYDDD) date: stored as an integer, but the read path converts it to
// an ISO ``YYYY-MM-DD`` string (``_from_jde_julian``) and Save re-encodes the picked date back to
// Julian — so it edits as a real date with a calendar, not a number. (Its SQL ``typ`` is integer,
// which is why matching on ``typ`` alone missed it.)
// an input with a control inside its right end (the url / email open button, the colour swatch)
const FormatWrap = styled.div`position: relative; width: 100%;`
const ColorPick = styled.label`
  position: absolute; top: 50%; transform: translateY(-50%); right: 6px; width: 20px; height: 20px; cursor: pointer;
  border-radius: ${radius.sm}; border: 1px solid ${colors.border}; overflow: hidden;
  & input { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; cursor: pointer; border: none; padding: 0; }
`
function isDateish(fmt: string, typ: string) { return /^(date|datetime|timestamp|jdedate)$/.test(fmt) || /date|timestamp/.test(typ) }
export function isPassword(c: Column | null): boolean { return (c?.format ?? '').toLowerCase() === 'password' }

export function FieldRow({
  field, column, formValues, onChange, disabled, required, suppressLookup = false, onLookupPick, connector, fileKeys, fileRow,
}: {
  /** Where the key values are when the form does not hold them (a nested form shows its own fields only). */
  fileRow?: Row | null
  /** The record's key columns: a text shown as code (format `xml` / `code`) is downloaded under their values. */
  fileKeys?: string[]
  /** The screen's connector — where a `pairs` column finds the endpoint whose parameters it holds (`params_of`). */
  connector?: string
  field: ScreenField
  column: Column | null
  formValues: Row
  onChange: (name: string, v: unknown) => void
  disabled: boolean
  required: boolean
  /** When ``true``, render the field's plain widget (text/number/date) even if the column
   *  resolves to a LOOKUP rule — used by ScreenDialog on ``add`` for key columns where the
   *  user must *create* the value rather than pick from existing rows (v2 auto-derivation
   *  of v1's per-field ``col_rules = "DISABLED"`` convention for PKs). */
  suppressLookup?: boolean
  /** Lookup return-params hook (v1 ly_lkp_params lkp_dir='OUT'). When the user picks a row
   *  from a LOOKUP whose rule has ``return_params``, this fires with a ``{dd_id: value}``
   *  map carrying the picked row's *additional* columns (beyond the headline value). The
   *  parent (ScreenDialog) looks up sibling fields by dd and writes them. */
  onLookupPick?: (returnValues: Record<string, unknown>) => void
}) {
  const { t } = useTranslation()
  const value = formValues[field.name]
  const textValue = value === null || value === undefined ? '' : String(value)
  const label = field.label ?? column?.label ?? field.name
  // Active conditional rule entry (rules_when) for the live form, or null → the base rule. Carries
  // the rule AND its PER-RULE binds, so a conditional lookup binds exactly its own params (f00950
  // FSDTAI: FSSETY 6/8 → get_form_name narrowed by OBNM; FSSETY 2/4 → get_data_item with NO narrow).
  const activeWhen = activeRulesWhen(field.rules_when, formValues)
  // Effective rule — the active conditional rule, else the field's override, else the column's.
  const effectiveRule = activeWhen ? (activeWhen.rule ?? null) : applyRulesWhen(undefined, field.rule ?? column?.rule, formValues)
  // Effective binds — the active rule's OWN binds when a rules_when matched; otherwise the field's
  // base ``lookup_param_binds`` / ``return_binds`` (which apply to the base rule).
  const effBinds = useMemo(() => (activeWhen ? (activeWhen.lookup_param_binds ?? []) : (field.lookup_param_binds ?? [])), [activeWhen, field.lookup_param_binds])
  const effReturnBinds = activeWhen ? (activeWhen.return_binds ?? []) : (field.return_binds ?? [])

  // For a LOOKUP field we need a live lookup spec — the *static* params from the rule plus the
  // dynamic ones from the active rule's lookup_param_binds (resolved against the current form values).
  const lookupSpec: LookupSpec | null = useMemo(() => {
    if (!effectiveRule || effectiveRule.kind !== 'lookup') return null
    // a bind may name a column the form does not show (the record's hidden key): read from the record, the form's values over it
    const dyn = resolveBindList(effBinds, fileRow ? { ...fileRow, ...formValues } : formValues)
    return {
      connector: effectiveRule.connector,
      query: effectiveRule.query,
      value: effectiveRule.value,
      label: effectiveRule.label,
      params: { ...(effectiveRule.params ?? {}), ...dyn },
      sources: effectiveRule.sources,
    }
  }, [effectiveRule, effBinds, formValues, fileRow])
  // Mount a single-spec hook unconditionally (React requires stable hook order). The spec list is
  // either [lookupSpec] (lookup field) or [] (everything else); the lookup service caches per spec
  // key so re-renders that don't change the key don't refetch.
  const lookupMaps = useLookupTables(lookupSpec ? [lookupSpec] : [])
  // a text with names inserted in braces where the cursor is (``insert_names``)
  const textRef = useRef<HTMLTextAreaElement & HTMLInputElement>(null)
  const lookupData = lookupSpec ? lookupMaps.get(lookupKey(lookupSpec)) : undefined

  // a `pairs` column holding an endpoint's parameters (`params_of` = the field naming the endpoint): its declared
  // parameters, from the connectors the workspace already holds — or the inputs of the Service the field names
  const { connectors, sharedActions } = useWorkspace()
  const isPairs = (column?.format ?? '').toLowerCase() === 'pairs'
  const endpointField = isPairs ? column?.params_of : undefined
  const endpointName = useMemo(() => {
    if (!endpointField) return ''
    const key = Object.keys(formValues).find((k) => k.toLowerCase() === endpointField.toLowerCase())
    return key && formValues[key] != null ? String(formValues[key]) : ''
  }, [endpointField, formValues])
  const paramDefs = useMemo(
    () => (endpointField
      ? (endpointParams(connectors as unknown as Parameters<typeof endpointParams>[0], connector, endpointName) as ParamDef[] | null)
        ?? (serviceParams(sharedActions, endpointName) as ParamDef[] | null)
      : null),
    [connectors, sharedActions, connector, endpointField, endpointName])

  const asCode = codeFormat(column?.format)
  let widget: React.ReactNode
  if (asCode) {
    // a long text shown as code, read-only or not: the editor, Copy, Download
    const low = new Map(Object.entries({ ...(fileRow ?? {}), ...formValues }).map(([k, v]) => [k.toLowerCase(), v]))
    widget = (
      <CodeField
        value={textValue} format={asCode} disabled={disabled}
        fileName={codeFileName((fileKeys ?? []).map((k) => low.get(k.toLowerCase())), field.name, asCode)}
        onChange={(text) => onChange(field.name, text)}
      />
    )
  } else if (isPairs) {
    widget = (
      <PairsField
        value={textValue} disabled={disabled} required={required}
        defs={endpointField ? paramDefs : undefined} pickFirst={!!endpointField && !endpointName}
        insertRule={column?.insert_rule ?? null}
        onChange={(text) => onChange(field.name, text)}
      />
    )
  } else if (column?.multiple && (effectiveRule?.kind === 'enum' || (effectiveRule?.kind === 'lookup' && lookupSpec))) {
    // several codes in one value (``multiple``): a tag per code to read, a list to tick several to change
    const sep = column.separator || ','
    const codes = splitCodes(textValue, sep)
    const options = effectiveRule.kind === 'enum'
      ? effectiveRule.values.map((v) => ({ value: v.value, label: v.label || v.value, mono: v.value }))
      : (lookupData ? lookupOptions(lookupData, undefined, effectiveRule.display_fields, effectiveRule.hide_value) : [])
    const toneOfCode = (code: string) => (effectiveRule.kind === 'enum'
      ? toneOf(effectiveRule.values.find((v) => v.value === code)?.tone)
      : lookupData && effectiveRule.tone ? lookupTones(lookupData.rows, lookupData.vKey, lookupData.byColLower.get(effectiveRule.tone.toLowerCase()) ?? effectiveRule.tone).get(code) : undefined)
    // the choices as cards to tick, grouped, each with its hint (``checklist``: a lookup's rows)
    const cards = column.checklist && effectiveRule.kind === 'lookup' && lookupData
      ? checklistGroups(lookupData.rows, {
          value: lookupData.vKey, label: lookupData.lKey,
          group: column.checklist.group ? (lookupData.byColLower.get(column.checklist.group.toLowerCase()) ?? column.checklist.group) : null,
          hint: column.checklist.hint ? (lookupData.byColLower.get(column.checklist.hint.toLowerCase()) ?? column.checklist.hint) : null,
        })
      : null
    widget = cards ? (
      <ChecklistField groups={cards} codes={codes} disabled={disabled} onChange={(next) => onChange(field.name, next.length ? joinCodes(next, sep) : null)} />
    ) : disabled ? (
      <ReadOnlyBox aria-readonly style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
        {codes.length ? codes.map((code) => <Tag key={code} $sans $tone={toneOfCode(code) ?? 'neutral'} title={code}>{options.find((o) => o.value === code)?.label ?? code}</Tag>)
          : <span style={{ color: colors.text.muted }}>—</span>}
      </ReadOnlyBox>
    ) : (
      <SearchSelectMulti value={codes} options={options} placeholder={t('common.pick')} maxChips={6}
        onChange={(next) => onChange(field.name, next.length ? joinCodes(next, sep) : null)} />
    )
  } else if (disabled && effectiveRule?.kind === 'boolean') {
    // A disabled boolean still reads as a (read-only) checkbox — matching the grid — not a raw 1/0.
    const checked = textValue === effectiveRule.true_value
    widget = <Checkbox checked={checked} disabled label={checked ? t('common.tickedYes') : t('common.tickedNo')} />
  } else if (disabled && effectiveRule?.kind === 'enum') {
    // A disabled enum shows its label, not the stored code.
    const opt = effectiveRule.values.find((v) => v.value === textValue)
    const tone = toneOf(opt?.tone)
    widget = tone && opt
      ? <ReadOnlyBox aria-readonly><Tag $sans $tone={tone}>{opt.label}</Tag></ReadOnlyBox>
      : <ReadOnlyBox aria-readonly>{opt?.label ?? (textValue || <span style={{ color: colors.text.muted }}>—</span>)}</ReadOnlyBox>
  } else if (disabled && effectiveRule?.kind === 'lookup') {
    // A disabled lookup shows its description beside the code, matched like the dropdown does
    // (matchOption: exact, then JDE-padding tolerant) — a read-only screen's UDC values.
    const opt = lookupData ? matchOption(lookupOptions(lookupData), textValue) : undefined
    const tone = lookupData && effectiveRule.tone
      ? lookupTones(lookupData.rows, lookupData.vKey, lookupData.byColLower.get(effectiveRule.tone.toLowerCase()) ?? effectiveRule.tone).get(textValue.trim())
      : undefined
    widget = tone && textValue ? (
      <ReadOnlyBox aria-readonly>
        <Tag $sans $tone={tone}>{effectiveRule.hide_value && opt ? opt.label : [textValue.trim(), opt && opt.label !== opt.value ? opt.label : ''].filter(Boolean).join(' – ')}</Tag>
      </ReadOnlyBox>
    ) : (
      <ReadOnlyBox aria-readonly>
        {textValue
          ? (effectiveRule.hide_value && opt ? <>{opt.label}</> : <>{textValue}{opt && opt.label !== opt.value && <span style={{ color: colors.text.secondary }}> — {opt.label}</span>}</>)
          : <span style={{ color: colors.text.muted }}>—</span>}
      </ReadOnlyBox>
    )
  } else if (disabled) {
    // Read-only echo for the remaining kinds (text / number / date) — value visible + copyable; a zoned
    // date-time in local time, as the grid shows it.
    const shown = column && isDateTimeColumn(column) ? (localDateTime(textValue) ?? textValue) : textValue
    widget = <ReadOnlyBox aria-readonly>{shown || <span style={{ color: colors.text.muted }}>—</span>}</ReadOnlyBox>
  } else if (effectiveRule?.kind === 'boolean') {
    const trueV = effectiveRule.true_value
    // false_value is the value to send on uncheck — explicit per ``DictionaryEntry.false_value``,
    // or inferred by the backend (Y→N, 1→0, true→false). Omitted → uncheck sends null (the v1
    // default; the DB column must accept NULL for that to work — see CSI_STATUS where it doesn't).
    const falseV = effectiveRule.false_value ?? null
    const checked = textValue === trueV
    widget = (
      <Checkbox
        checked={checked}
        onChange={(v) => onChange(field.name, v ? trueV : falseV)}
        // Label the STATE, not the raw stored code: a user sees "Yes / No", not "1 / 0"
        // (the true/false values like Y/1/01 are storage detail, meaningless on a checkbox).
        label={checked ? t('common.tickedYes') : t('common.tickedNo')}
      />
    )
  } else if (effectiveRule?.kind === 'enum') {
    const options = effectiveRule.values.map((v) => ({ value: v.value, label: v.label, mono: v.value }))
    widget = (
      <SearchSelect
        value={textValue}
        onChange={(v) => onChange(field.name, v === '' ? null : v)}
        options={options}
        anyLabel={required ? undefined : (effectiveRule.title || t('common.none'))}
        placeholder={(!required && effectiveRule.empty_label) || t('common.pick')}
      />
    )
  } else if (effectiveRule?.kind === 'lookup' && lookupSpec && !suppressLookup) {
    const opts = lookupData ? lookupOptions(lookupData, undefined, effectiveRule.display_fields, effectiveRule.hide_value) : []
    // Lookup pick handler — writes the picked value, then applies this field's ``return_binds``:
    // for each {param, column}, read the picked row's ``param`` column (case-insensitive) and fire
    // ``onLookupPick`` with a ``{targetColumn: value}`` map. The parent (ScreenDialog) writes each
    // to the matching sibling field. Example on f00950: pick OBNM → {FSSY: <picked row's SY>} →
    // parent fills the product-code field. No-op when lookupData isn't loaded yet.
    const handlePick = (picked: string) => {
      onChange(field.name, picked === '' ? null : picked)
      const binds = effReturnBinds
      if (!picked || binds.length === 0 || !lookupData || !onLookupPick) return
      const valueCol = effectiveRule.value
      const row = lookupData.rows.find((r) => {
        const rv = r[valueCol] ?? r[valueCol.toLowerCase()] ?? r[valueCol.toUpperCase()]
        return rv != null && String(rv) === picked
      })
      if (!row) return
      const lcRow = new Map(Object.entries(row).map(([k, v]) => [k.toLowerCase(), v]))
      const aux: Record<string, unknown> = {}
      for (const b of binds) {
        const v = lcRow.get(b.param.toLowerCase())
        if (v !== undefined) aux[b.column] = v
      }
      if (Object.keys(aux).length > 0) onLookupPick(aux)
    }
    widget = (
      <SearchSelect
        value={textValue}
        onChange={handlePick}
        options={opts}
        cellColumns={lookupCellColumns(effectiveRule)}
        anyLabel={required ? undefined : (effectiveRule.title || t('common.none'))}
        loading={!lookupData}
        placeholder={(!required && effectiveRule.empty_label) || t('common.pick')}
      />
    )
  } else if (isPassword(column)) {
    // Never round-trip the stored value: it's an ``ENC:`` blob and showing it in the dialog
    // leaks ciphertext (and, when it's a plain hash, lets a casual observer copy it). Render
    // a masked input with a placeholder that hints "leave blank to keep". Seeding code skips
    // password fields, so `textValue` here is always empty when the dialog opens — the user
    // types a new value if they want to change the password, or leaves it blank to keep the
    // current one. (The submit path only includes a password field when the user typed
    // something — see ScreenDialog.submit.)
    widget = (
      <Input
        type="password" autoComplete="new-password" required={required}
        value={textValue}
        placeholder={t('dialog.passwordPlaceholder')}
        onChange={(e) => onChange(field.name, e.target.value === '' ? null : e.target.value)}
      />
    )
  } else {
    const fmt = (column?.format ?? '').toLowerCase()
    const typ = (column?.type ?? '').toLowerCase()
    const type = isDateish(fmt, typ) ? 'date' : isNumericish(fmt, typ) ? 'number' : 'text'
    const dv = type === 'date' && textValue ? textValue.slice(0, 10) : textValue
    // url / email: an open button once the value is an address; color: a swatch opening the system picker
    const link = (fmt === 'url' || fmt === 'email') && dv ? formatLink({ format: fmt }, String(dv)) : null
    const input = (
      <Input
        ref={textRef} type={type} required={required} value={dv}
        style={link || fmt === 'color' ? { paddingRight: 34 } : undefined}
        onChange={(e) => {
          const raw = e.target.value
          if (raw === '') onChange(field.name, null)
          else if (type === 'number') onChange(field.name, Number(raw))
          else onChange(field.name, raw)
        }}
      />
    )
    const swatch = fmt === 'color' ? cssColor(String(dv ?? '')) : null
    // a long text (format textarea) keeps its lines: a one-line input would drop them
    const longText = fmt === 'textarea' && type === 'text'
    // a date-time (format datetime / timestamp, or a timestamp column) edits its day AND its time
    const withTime = type === 'date' && (fmt === 'datetime' || fmt === 'timestamp' || (!fmt && /timestamp|datetime/.test(typ)))
    widget = longText ? (
      <Textarea
        ref={textRef} required={required} value={textValue} rows={Math.min(12, Math.max(3, textValue.split('\n').length + 1))}
        style={{ minHeight: 0, fontFamily: fonts.mono }}
        onChange={(e) => onChange(field.name, e.target.value === '' ? null : e.target.value)}
      />
    ) : withTime ? (
      <DateTimePicker required={required} value={textValue} onChange={(v) => onChange(field.name, v === '' ? null : v)} />
    ) : type === 'date' ? (
      <DatePicker required={required} value={dv} onChange={(v) => onChange(field.name, v === '' ? null : v)} />
    ) : fmt === 'color' ? (
      <FormatWrap>
        {input}
        <ColorPick title={t('common.pickColor')} style={{ background: swatch ?? 'transparent' }}>
          <input type="color" aria-label={t('common.pickColor')} value={/^#[0-9a-f]{6}$/i.test(swatch ?? '') ? swatch! : '#000000'}
            onChange={(e) => onChange(field.name, String(dv ?? '').startsWith('#') || !dv ? e.target.value : e.target.value.slice(1))} />
        </ColorPick>
      </FormatWrap>
    ) : link && link.kind !== 'color' ? (
      <FormatWrap>{input}<OpenFormatted kind={link.kind} href={link.href} title={t(link.kind === 'url' ? 'common.openLink' : 'common.sendMail')} /></FormatWrap>
    ) : input
  }
  // a text with names inserted in braces (``insert_names``): the names offered under it, the one picked put at the cursor
  if (column?.insert_rule && !disabled && !isPairs) {
    const into = widget
    const put = (name: string) => {
      const el = textRef.current
      const r = insertName(textValue, name, el?.selectionStart, el?.selectionEnd)
      onChange(field.name, r.text)
      window.requestAnimationFrame(() => { el?.focus(); el?.setSelectionRange(r.cursor, r.cursor) })
    }
    widget = <div style={{ display: 'flex', flexDirection: 'column' }}>{into}<InsertNames rule={column.insert_rule} onPick={put} /></div>
  }

  return (
    <CellWrap $span={Math.max(1, field.colspan ?? 1)}>
      <Field label={`${label}${required ? ' *' : ''}`} help={column?.help}>{widget}</Field>
    </CellWrap>
  )
}
