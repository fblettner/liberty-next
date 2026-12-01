// What a value of a result column says and its colour, from the column's own rule — an enum's label and tone, a
// lookup's label and its tone column, yes / no — as the grid shows it; a date as a reader reads it. Shared by the screen's reader and rows views.
import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import type { Column } from '../../types/connectors'
import { lookupKey, useLookupTables, type LookupSpec } from '../../services/lookups'
import { enumTones, lookupTones } from '../../services/tones'
import type { Describe, Described } from '../../services/reader'
import { specForRule } from './importRules'
import { isDateColumn, isDateTimeColumn, readableDate } from '../../services/cells'

export function useDescribe(columns: Column[]): { describe: Describe; colOf: (name: string) => Column | undefined; labelOf: (name: string) => string } {
  const { t, i18n } = useTranslation()
  const byName = useMemo(() => new Map(columns.map((c) => [c.name.toLowerCase(), c])), [columns])
  // the lists the coded columns read their labels and colours from (fetched once, shared with the grid's cache)
  const specs = useMemo(() => {
    const out: LookupSpec[] = []
    for (const c of columns) { const s = specForRule(c.rule, undefined, {}); if (s && !out.some((o) => lookupKey(o) === lookupKey(s))) out.push(s) }
    return out
  }, [columns])
  const tables = useLookupTables(specs)
  const describe: Describe = useMemo(() => {
    const kept = new Map<string, Described>()
    return (name: string, value: unknown): Described => {
      if (value === null || value === undefined || value === '') return { text: '' }
      const col = byName.get(name.toLowerCase())
      const raw = String(value).trim()
      const key = `${name}\u0000${raw}`
      const hit = kept.get(key)
      if (hit) return hit
      // a day, or a day and time, as a reader reads it (today / yesterday, else in the reader's language and time zone)
      const dated = col && (isDateTimeColumn(col) || isDateColumn(col)) ? readableDate(raw, i18n.language, isDateTimeColumn(col)) : null
      let d: Described = { text: dated ?? raw }
      const rule = col?.rule
      if (rule?.kind === 'enum') {
        d = { text: rule.values.find((v) => String(v.value) === raw)?.label || raw, tone: enumTones(rule.values).get(raw) }
      } else if (rule?.kind === 'lookup') {
        const s = specForRule(rule, undefined, {})
        const data = s ? tables.get(lookupKey(s)) : undefined
        const toneKey = rule.tone ? (data?.byColLower.get(rule.tone.toLowerCase()) ?? rule.tone) : undefined
        d = { text: data?.map.get(raw) || raw, tone: lookupTones(data?.rows, data?.vKey ?? rule.value, toneKey).get(raw) }
      } else if (rule?.kind === 'boolean') {
        d = { text: raw === rule.true_value ? t('common.yes') : t('common.no') }
      }
      kept.set(key, d)
      return d
    }
  }, [byName, tables, t, i18n.language])
  return { describe, colOf: (name) => byName.get(name.toLowerCase()), labelOf: (name) => byName.get(name.toLowerCase())?.label || name }
}
