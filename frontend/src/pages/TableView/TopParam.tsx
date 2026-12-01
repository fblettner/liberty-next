// A parameter a screen shows at the top (`Screen.top_bar`): a yes / no box, a list with its labels, or the plain
// parameter field — what the dictionary entry of its name says it is, in the reader's language.
import { Checkbox, ParamInput, SearchSelect } from '../../common'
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
  return (
    <span style={{ minWidth: 170 }} data-top-param={name} title={label}>
      {def ? <ParamInput def={def} value={value} names={names} values={values} onChange={onChange} title={label} /> : null}
    </span>
  )
}
