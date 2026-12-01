// A parameter a screen shows at the top (`Screen.top_bar`): a yes / no box, a list with its labels, or the plain
// parameter field — what the dictionary entry of its name says it is, in the reader's language. A list read from a
// lookup offers its values with their labels.
import { useMemo } from 'react'
import { Checkbox, ParamInput, SearchSelect, Segment, Segmented } from '../../common'
import type { Column } from '../../types/connectors'
import type { ServerFilter } from '../../services/serverFilters'
import { lookupKey, lookupOptions, useLookupTables } from '../../services/lookups'
import { specForRule } from './importRules'
import type { ParamDef } from '../../types/connectors'
import type { DisplayRule } from '../../types/screens'

export function TopParam({ name, def, hint, value, names, values, onChange }: {
  name: string
  def?: ParamDef
  hint?: { label?: string | null; rule?: DisplayRule }
  value: string
  names: string[]
  values: Record<string, string>
  onChange: (v: string) => void
}) {
  const label = hint?.label || def?.label || name
  const rule = hint?.rule
  if (rule?.kind === 'boolean') {
    const off = rule.false_value ?? ''
    return <Checkbox checked={value === rule.true_value} label={label} onChange={(on) => onChange(on ? rule.true_value : off)} data-top-param={name} />
  }
  if (rule?.kind === 'enum') {
    return (
      <span style={{ minWidth: 190 }} data-top-param={name} title={label}>
        <SearchSelect value={value} options={rule.values.map((v) => ({ value: v.value, label: v.label || v.value }))} anyLabel={rule.title || label}
          placeholder={label} onChange={(v) => onChange(v ?? '')} />
      </span>
    )
  }
  if (rule?.kind === 'lookup') return <TopLookup name={name} label={label} rule={rule} value={value} onChange={onChange} />
  return (
    <span style={{ minWidth: 170 }} data-top-param={name} title={label}>
      {def ? <ParamInput def={def} value={value} names={names} values={values} onChange={onChange} title={label} /> : null}
    </span>
  )
}

/** A top parameter whose dictionary entry is a LOOKUP: its values, each with its label, in a searchable list. */
function TopLookup({ name, label, rule, value, onChange }: {
  name: string; label: string; rule: Extract<DisplayRule, { kind: 'lookup' }>; value: string; onChange: (v: string) => void
}) {
  const specs = useMemo(() => { const s = specForRule(rule, undefined, {}); return s ? [s] : [] }, [rule])
  const tables = useLookupTables(specs)
  const data = specs[0] ? tables.get(lookupKey(specs[0])) : undefined
  const options = useMemo(() => (data ? lookupOptions(data, undefined, rule.display_fields, rule.hide_value) : []), [data, rule])
  return (
    <span style={{ minWidth: 260 }} data-top-param={name} title={label}>
      <SearchSelect value={value} options={options} anyLabel={rule.title || label} placeholder={label} onChange={(v) => onChange(v ?? '')} />
    </span>
  )
}

/** most values a fixed list may have to be drawn as segments at the top (beyond, the filter field stays) */
export const SEGMENTS_MAX = 7

/** True when a filter column placed at the top is drawn as segments: a fixed list (ENUM) of a few values. */
export function asSegments(col: Column): boolean {
  return col.rule?.kind === 'enum' && col.rule.values.length > 0 && col.rule.values.length <= SEGMENTS_MAX && !col.multiple
}

/** A filter column at the top drawn as segments — "All", then each value with its label: one click filters on it. */
export function TopSegments({ col, value, allLabel, onChange }: {
  col: Column; value?: ServerFilter; allLabel: string; onChange: (next: ServerFilter) => void
}) {
  if (col.rule?.kind !== 'enum') return null
  const picked = value && value.op === 'equals' ? value.val : ''
  return (
    <Segmented tall role="group" aria-label={col.label ?? col.name} data-top-segments={col.name} title={col.label ?? col.name}>
      <Segment on={!picked} onClick={() => onChange({ op: 'equals', val: '' })}>{allLabel}</Segment>
      {col.rule.values.map((v) => (
        <Segment key={v.value} on={picked === v.value} onClick={() => onChange({ op: 'equals', val: v.value })}>{v.label || v.value}</Segment>
      ))}
    </Segmented>
  )
}
