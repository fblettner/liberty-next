// The fields an application's plugin function asks before it works — an API connector's generator
// ("Create from…", EndpointGeneratorModal) and its exports ("Export…", EndpointExportModal): one per
// option, a text, a choice or several, with its help. The answers' starting values: services/optionFields.
import styled from '@emotion/styled'
import { Input, SearchSelect, SearchSelectMulti } from '../../common'
import { colors, fontSize } from '../../theme'
import type { OptionAnswers, OptionField } from '../../services/optionFields'

export const OptionLabel = styled.div`
  color: ${colors.text.muted}; font-size: ${fontSize.micro}; letter-spacing: 0.5px; text-transform: uppercase; margin: 14px 0 6px;
`
export const OptionHelp = styled.div`color: ${colors.text.muted}; font-size: ${fontSize.sm}; margin-top: 4px; white-space: pre-wrap;`

export function OptionFields({ fields, answers, onChange }: {
  fields: OptionField[]
  answers: OptionAnswers
  onChange: (next: OptionAnswers) => void
}) {
  const set = (name: string, value: string | string[]) => onChange({ ...answers, [name]: value })
  const text = (name: string) => (typeof answers[name] === 'string' ? (answers[name] as string) : '')
  return (
    <>
      {fields.map((f) => (
        <div key={f.name}>
          <OptionLabel>{f.label ?? f.name}</OptionLabel>
          {f.kind === 'multi' ? (
            <SearchSelectMulti
              value={Array.isArray(answers[f.name]) ? (answers[f.name] as string[]) : []}
              options={(f.choices ?? []).map((c) => ({ value: c.value, label: c.label ?? c.value }))}
              onChange={(v) => set(f.name, v)}
              maxChips={6}
            />
          ) : f.kind === 'choice' ? (
            <SearchSelect
              value={text(f.name)}
              options={(f.choices ?? []).map((c) => ({ value: c.value, label: c.label ?? c.value }))}
              onChange={(v) => set(f.name, v ?? '')}
            />
          ) : (
            <Input value={text(f.name)} onChange={(e) => set(f.name, e.target.value)} />
          )}
          {f.help && <OptionHelp>{f.help}</OptionHelp>}
        </div>
      ))}
    </>
  )
}
