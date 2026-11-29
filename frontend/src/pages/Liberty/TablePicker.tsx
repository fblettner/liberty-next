// A table of a pool, picked in two steps: its schema (the pool's own `#SCHEMA.<KEY>#` first — the interface then
// follows the environment —, then the database's others), then the table, each with what a connector on the pool says
// of it. The value is `schema.table` (or the table alone: the connection's own schema). Logic: services/interfaces.ts.
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../../api/client'
import { Plus } from 'lucide-react'
import { Button, SearchSelect, useModals } from '../../common'
import { joinTable, schemaOptions, splitTable, tableOptions, type SchemaChoice, type TableChoice } from '../../services/interfaces'

interface Listing { schemas: SchemaChoice[]; tables: TableChoice[] }
const cache = new Map<string, Promise<Listing>>()          // pool|schema → its listing, for the page's life
const listing = (pool: string, schema: string): Promise<Listing> => {
  const key = `${pool}|${schema}`
  if (!cache.has(key)) {
    const p = api.get<Listing>(`/admin/interfaces/tables?pool=${encodeURIComponent(pool)}${schema ? `&schema=${encodeURIComponent(schema)}` : ''}`)
    p.catch(() => cache.delete(key))
    cache.set(key, p)
  }
  return cache.get(key)!
}

export default function TablePicker({ pool, value, onChange, Field, newTable }: {
  pool: string; value: string; onChange: (v: string) => void
  /** A table not there yet may be named (the target: created at the first run) — the name proposed. */
  newTable?: string
  /** The page's labelled cell: the two pickers sit in the form's grid like its other fields. */
  Field: (p: { label: string; children: React.ReactNode }) => React.ReactElement
}) {
  const { t } = useTranslation()
  const modals = useModals()
  const parts = splitTable(value)
  const [schema, setSchema] = useState(parts.schema)
  const [data, setData] = useState<Listing | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  useEffect(() => { setSchema(splitTable(value).schema) }, [pool])   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!pool) return
    let live = true
    setData(null); setProblem(null)
    listing(pool, schema).then((r) => { if (live) setData(r) }).catch((e) => { if (live) setProblem(e?.message ?? String(e)) })
    return () => { live = false }
  }, [pool, schema])
  const ownSchemas = (data?.schemas ?? []).some((s) => s.own)
  return (
    <>
      <Field label={t('interfaces.schema')}>
        <SearchSelect value={schema} disabled={!pool} loading={!!pool && !data && !problem} allowCustom title={t('interfaces.schema')}
          anyLabel={ownSchemas ? undefined : t('interfaces.ownSchema')} placeholder={ownSchemas ? t('interfaces.pickSchema') : t('interfaces.ownSchema')}
          options={schemaOptions(data?.schemas ?? [], t('interfaces.poolSchemas'), t('interfaces.otherSchemas'))}
          onChange={(v) => { setSchema(v); onChange(joinTable(v, parts.name)) }} />
      </Field>
      <Field label={t('interfaces.table')}>
        <div style={{ display: 'flex', gap: 6 }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <SearchSelect value={parts.name} disabled={!pool} loading={!!pool && !data && !problem} allowCustom sort title={t('interfaces.table')}
              placeholder={problem ?? (ownSchemas && !schema ? t('interfaces.pickSchemaFirst') : '')}
              options={tableOptions(data?.tables ?? [])} cellColumns={[{ label: t('interfaces.tableSaid') }]}
              onChange={(v) => onChange(joinTable(schema, v))} />
          </div>
          {newTable != null && (
            <Button $size="sm" $variant="ghost" disabled={!pool} title={t('interfaces.newTableHint')} data-iface-new-table onClick={async () => {
              const name = (await modals.prompt({ title: t('interfaces.newTable'), message: t('interfaces.newTableHint'), defaultValue: newTable,
                validate: (v) => (/^[A-Za-z_][A-Za-z0-9_$#]*$/.test(v.trim()) ? null : t('interfaces.newTableName')) }))?.trim()
              if (name) onChange(joinTable(schema, name))
            }}><Plus size={13} /> {t('interfaces.newTableButton')}</Button>
          )}
        </div>
      </Field>
    </>
  )
}
