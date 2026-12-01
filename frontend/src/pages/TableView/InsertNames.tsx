// A text written with names filled in later (a message with {doc}, {status}: a column's ``insert_names``): the names a
// dictionary lookup offers, picked beside the field and inserted in braces where the cursor is (services/insertName.ts).
import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { SearchSelect } from '../../common'
import type { DisplayRule } from '../../types/connectors'
import { lookupKey, lookupOptions, useLookupTables } from '../../services/lookups'
import { specForRule } from './importRules'

export function InsertNames({ rule, onPick }: { rule: DisplayRule; onPick: (name: string) => void }) {
  const { t } = useTranslation()
  const spec = useMemo(() => specForRule(rule, undefined, {}), [rule])
  const tables = useLookupTables(spec ? [spec] : [])
  const data = spec ? tables.get(lookupKey(spec)) : undefined
  const options = data ? lookupOptions(data) : []
  return (
    <div style={{ alignSelf: 'flex-end', width: 'min(320px, 100%)', marginTop: 4 }} data-insert-names>
      <SearchSelect value="" onChange={(v) => { if (v) onPick(v) }} options={options} placeholder={t('dialog.insertName')} />
    </div>
  )
}
