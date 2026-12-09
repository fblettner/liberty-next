// A text written with names filled in later (a message with {doc}, {status}: a column's ``insert_names``): the names a
// dictionary enum (said in words) or lookup offers, picked beside the field and inserted in braces where the cursor is
// (services/insertName.ts).
import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { SearchSelect } from '../../common'
import type { DisplayRule } from '../../types/connectors'
import { lookupKey, lookupOptions, useLookupTables } from '../../services/lookups'
import { specForRule } from './importRules'

export function InsertNames({ rule, onPick, placeholder }: { rule: DisplayRule; onPick: (name: string) => void; placeholder?: string }) {
  const { t } = useTranslation()
  const spec = useMemo(() => (rule.kind === 'enum' ? null : specForRule(rule, undefined, {})), [rule])
  const tables = useLookupTables(spec ? [spec] : [])
  const data = spec ? tables.get(lookupKey(spec)) : undefined
  // an enum: its values said in words, the name shown beside; a lookup: its rows
  const options = rule.kind === 'enum'
    ? rule.values.map((v) => ({ value: v.value, label: v.label || v.value, mono: v.value }))
    : data ? lookupOptions(data) : []
  return (
    <div style={{ alignSelf: 'flex-end', width: 'min(360px, 100%)', marginTop: 4 }} data-insert-names>
      <SearchSelect value="" onChange={(v) => { if (v) onPick(v) }} options={options} placeholder={placeholder ?? t('dialog.insertName')} />
    </div>
  )
}
