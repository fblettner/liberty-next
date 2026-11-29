// Liberty Next → Connectors → a table → Structure: the columns and indexes of a table the application owns
// (TableDef.structure). The framework creates and widens it (liberty/connectors/ddl.py; `liberty-admin migrate` too);
// nothing is dropped or narrowed by itself. From here: read an existing table's structure, preview the changes, apply
// them, write the table's four statements from its columns, load a file into it (seed data). The declaration is
// saved with the connector; applying changes the database only. Logic in services/tableStructure.ts, tested.
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { ArrowDown, ArrowUp, Database, FileUp, Play, Plus, Search, Trash2, Wand2 } from 'lucide-react'
import { api, ApiError, apiUpload } from '../../api/client'
import { Banner, Button, Checkbox, FileInput, Input, SearchSelect, useModals } from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'
import {
  COLUMN_TYPES, cleanColumn, crudStatements, physicalName, startStructure, structureProblems,
  type ColumnDef, type IndexDef, type TableStructure,
} from '../../services/tableStructure'
import type { TableEntry } from './connectorTables'
import { useOwnedTables } from './ownedTables'
import { useWorkspace } from '../../workspace/WorkspaceContext'

interface Plan { table: string; exists: boolean; statements: string[]; refused: string[]; kept: string[] }

const Wrap = styled.div`display: flex; flex-direction: column; gap: 12px;`
const Hint = styled.div`color: ${colors.text.muted}; font-size: ${fontSize.sm}; font-family: ${fonts.sans};`
const Bar = styled.div`display: flex; gap: 8px; flex-wrap: wrap; align-items: center;`
const Grid = styled.table`
  width: 100%; border-collapse: collapse; font-family: ${fonts.sans}; font-size: ${fontSize.sm};
  & th { text-align: left; padding: 4px 6px; font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.05em; color: ${colors.text.muted}; white-space: nowrap; }
  & td { padding: 3px 6px; vertical-align: middle; }
  & td.n { width: 84px; } & td.c { width: 60px; text-align: center; } & td.a { width: 96px; white-space: nowrap; }`
const Pre = styled.pre`
  margin: 0; padding: 10px 12px; border-radius: ${radius.md}; border: 1px solid ${colors.border}; background: ${colors.bg.input};
  font-family: ${fonts.mono}; font-size: ${fontSize.sm}; color: ${colors.text.primary}; white-space: pre-wrap; max-height: 320px; overflow: auto;`
const Section = styled.div`font-size: ${fontSize.sm}; font-weight: 600; color: ${colors.text.primary}; font-family: ${fonts.sans};`

export default function TableStructureEditor({ table, connectorName, onChange }: {
  table: TableEntry
  connectorName: string
  onChange: (next: TableEntry) => void
}) {
  const { t } = useTranslation()
  const modals = useModals()
  const st = (table.structure as TableStructure | undefined) ?? null
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [plan, setPlan] = useState<{ plan: Plan; applied: boolean } | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [replace, setReplace] = useState(false)
  const [loaded, setLoaded] = useState<string | null>(null)
  // a table the application's own models declare: shown as they are, read-only (its upgrade changes it)
  const owned = useOwnedTables(connectorName)
  // the database worked on: the connector's own, or another of its environments (liberty-admin migrate does them all)
  const { connectors } = useWorkspace()
  const meta = (connectors ?? []).find((c) => c.name === connectorName) as { pool?: string; pools?: string[] } | undefined
  const pools = [...new Set([...(meta?.pool ? [meta.pool] : []), ...(meta?.pools ?? [])])].sort((a, b) => a.localeCompare(b))
  const [pool, setPool] = useState<string>('')
  const onPool = pool || meta?.pool || ''
  const poolPicker = pools.length > 1 && (
    <Bar>
      <span style={{ color: colors.text.muted, fontSize: fontSize.sm, fontFamily: fonts.sans }}>{t('settings.tables.structure.database')}</span>
      <div style={{ width: 220 }}><SearchSelect value={onPool} options={pools.map((p) => ({ value: p, label: p }))} onChange={(v) => { if (v) { setPool(v); setPlan(null) } }} /></div>
      <Hint>{t('settings.tables.structure.databaseHint')}</Hint>
    </Bar>
  )
  const model = owned?.app ? owned.tables[(st ? physicalName(table.name, st) : table.name).toLowerCase()] : undefined

  const setStructure = (next: TableStructure | null) => {
    const out: TableEntry = { ...table }
    if (next) out.structure = { ...next, columns: next.columns.map(cleanColumn) }
    else delete out.structure
    onChange(out)
    setPlan(null)
  }
  const fail = (e: unknown) => setError(e instanceof ApiError ? e.message : String(e))
  const run = async (what: () => Promise<void>) => { setBusy(true); setError(null); try { await what() } catch (e) { fail(e) } finally { setBusy(false) } }

  const readFromDatabase = () => run(async () => {
    const read = await api.post<TableStructure>('/admin/config/tables/read', { connector: connectorName, name: st ? physicalName(table.name, st) : table.name, pool: onPool || null })
    setStructure({ ...read, table: read.table === table.name ? null : read.table })
  })

  const seedSection = (physical: string, schema: string) => (
    <>
      <Section>{t('settings.tables.structure.seed')}</Section>
      <Hint>{t('settings.tables.structure.seedHint')}</Hint>
      <Bar>
        <div style={{ minWidth: 260 }}><FileInput value={file} onChange={setFile} accept=".xlsx,.xlsm,.csv,.txt,.tsv" /></div>
        <Checkbox checked={replace} onChange={setReplace} label={t('settings.tables.structure.replace')} />
        <Button $size="sm" disabled={busy || !file} onClick={() => void load(physical, schema)} data-structure-load><FileUp size={13} /> {t('settings.tables.structure.load')}</Button>
      </Bar>
      {loaded && <Banner $tone="ok">{loaded}</Banner>}
    </>
  )
  const load = (physical: string, schema: string) => run(async () => {
    if (!file) return
    const r = await apiUpload<{ rows: number; columns: string[] }>('/admin/config/tables/load', file, 'file', {
      connector: connectorName, table: physical, schema, replace: replace ? 'true' : 'false', ...(onPool ? { pool: onPool } : {}),
    })
    setLoaded(t('settings.tables.structure.loaded', { n: r.rows, columns: r.columns.join(', ') }))
    setFile(null)
  })
  const writeStatementsFrom = async (structure: TableStructure) => {
    const made = crudStatements(table.name, structure)
    const existing = (['get', 'put', 'post', 'delete'] as const).filter((k) => table[k] && (table[k] as { sql?: unknown }).sql)
    if (existing.length && !(await modals.confirm({ title: t('settings.tables.structure.write'), message: t('settings.tables.structure.writeConfirm', { slots: existing.join(', ') }) }))) return
    const next: TableEntry = { ...table, get: { ...(table.get ?? {}), sql: made.get } }
    for (const k of ['put', 'post', 'delete'] as const) {
      if (made[k]) next[k] = { ...(table[k] ?? {}), sql: made[k]!, writable: true }
    }
    onChange(next)
  }

  if (!st && model) {
    return (
      <Wrap data-structure-owned={owned?.app}>
        <Banner $tone="info">{t('settings.tables.structure.ownedBy', { app: owned?.app })}</Banner>
        {poolPicker}
        <Section>{t('settings.tables.structure.columns')}</Section>
        <Grid>
          <thead><tr><th>{t('settings.tables.structure.name')}</th><th>{t('settings.tables.structure.typeLabel')}</th>
            <th>{t('settings.tables.structure.key')}</th><th>{t('settings.tables.structure.required')}</th></tr></thead>
          <tbody>{model.columns.map((c) => (
            <tr key={c.name} data-structure-column={c.name}>
              <td style={{ fontFamily: fonts.mono }}>{c.name}</td>
              <td style={{ fontFamily: fonts.mono, color: colors.text.secondary }}>{c.model_type ?? c.type}</td>
              <td className="c">{c.key ? '✓' : ''}</td>
              <td className="c">{c.key || c.nullable === false ? '✓' : ''}</td>
            </tr>
          ))}</tbody>
        </Grid>
        {(model.indexes ?? []).length > 0 && (
          <>
            <Section>{t('settings.tables.structure.indexes')}</Section>
            {(model.indexes ?? []).map((x) => <Hint key={x.name} style={{ fontFamily: fonts.mono }}>{x.name} ({x.columns.join(', ')}){x.unique ? ` · ${t('settings.tables.structure.unique')}` : ''}</Hint>)}
          </>
        )}
        <Bar><Button $size="sm" $variant="ghost" onClick={() => void writeStatementsFrom(model)} data-structure-write><Wand2 size={13} /> {t('settings.tables.structure.write')}</Button></Bar>
        {seedSection(model.table ?? table.name, model.schema ?? '')}
        {error && <Banner $tone="error">{error}</Banner>}
      </Wrap>
    )
  }

  if (!st) {
    return (
      <Wrap data-structure-none>
        <Hint>{t('settings.tables.structure.none')}</Hint>
        {poolPicker}
        <Bar>
          <Button $size="sm" onClick={() => setStructure(startStructure())} data-structure-start><Plus size={13} /> {t('settings.tables.structure.start')}</Button>
          <Button $size="sm" $variant="ghost" disabled={busy} onClick={() => void readFromDatabase()} data-structure-read><Search size={13} /> {t('settings.tables.structure.read')}</Button>
        </Bar>
        {error && <Banner $tone="error">{error}</Banner>}
      </Wrap>
    )
  }

  const problems = structureProblems(st)
  const columns = st.columns
  const indexes = st.indexes ?? []
  const editColumn = (i: number, patch: Partial<ColumnDef>) => setStructure({ ...st, columns: columns.map((c, j) => (j === i ? { ...c, ...patch } : c)) })
  const moveColumn = (i: number, by: number) => {
    const j = i + by
    if (j < 0 || j >= columns.length) return
    const next = [...columns];[next[i], next[j]] = [next[j], next[i]]
    setStructure({ ...st, columns: next })
  }
  const editIndex = (i: number, patch: Partial<IndexDef>) => setStructure({ ...st, indexes: indexes.map((x, j) => (j === i ? { ...x, ...patch } : x)) })
  const body = { connector: connectorName, table: { name: table.name, structure: st }, pool: onPool || null }
  const typeOptions = COLUMN_TYPES.map((v) => ({ value: v, label: t(`settings.tables.structure.type.${v}`) }))

  const preview = () => run(async () => setPlan({ plan: await api.post<Plan>('/admin/config/tables/plan', body), applied: false }))
  const apply = () => run(async () => {
    const p = await api.post<Plan>('/admin/config/tables/plan', body)
    if (!p.statements.length) { setPlan({ plan: p, applied: false }); return }
    const ok = await modals.confirm({
      title: t('settings.tables.structure.apply'), confirmLabel: t('settings.tables.structure.apply'),
      message: <><div>{t('settings.tables.structure.applyConfirm', { table: p.table, n: p.statements.length })}</div><Pre>{p.statements.join(';\n\n')}</Pre></>,
    })
    if (!ok) return
    setPlan({ plan: await api.post<Plan>('/admin/config/tables/apply', body), applied: true })
  })
  const writeStatements = () => writeStatementsFrom(st)

  return (
    <Wrap data-structure>
      <Hint>{t('settings.tables.structure.hint')}</Hint>
      {poolPicker}
      <Bar>
        <div style={{ width: 220 }}><Input value={st.table ?? ''} placeholder={table.name} onChange={(e) => setStructure({ ...st, table: e.target.value || null })} title={t('settings.tables.structure.physical')} /></div>
        <div style={{ width: 160 }}><Input value={st.schema ?? ''} placeholder={t('settings.tables.structure.schema')} onChange={(e) => setStructure({ ...st, schema: e.target.value || null })} /></div>
      </Bar>
      <Section>{t('settings.tables.structure.columns')}</Section>
      <Grid>
        <thead><tr><th>{t('settings.tables.structure.name')}</th><th>{t('settings.tables.structure.typeLabel')}</th><th>{t('settings.tables.structure.size')}</th>
          <th>{t('settings.tables.structure.scale')}</th><th>{t('settings.tables.structure.key')}</th><th>{t('settings.tables.structure.required')}</th>
          <th>{t('settings.tables.structure.default')}</th><th>{t('settings.tables.structure.dd')}</th><th /></tr></thead>
        <tbody>{columns.map((c, i) => (
          <tr key={i} data-structure-column={c.name}>
            <td><Input value={c.name} onChange={(e) => editColumn(i, { name: e.target.value })} /></td>
            <td style={{ width: 150 }}><SearchSelect value={c.type ?? 'text'} options={typeOptions} onChange={(v) => v && editColumn(i, { type: v as ColumnDef['type'] })} /></td>
            <td className="n">{(c.type ?? 'text') === 'text' ? <Input type="number" min={1} value={c.size ?? ''} placeholder="255" onChange={(e) => editColumn(i, { size: e.target.value ? Number(e.target.value) : null })} />
              : c.type === 'number' ? <Input type="number" min={1} value={c.precision ?? ''} onChange={(e) => editColumn(i, { precision: e.target.value ? Number(e.target.value) : null })} /> : null}</td>
            <td className="n">{c.type === 'number' ? <Input type="number" min={0} value={c.scale ?? ''} onChange={(e) => editColumn(i, { scale: e.target.value ? Number(e.target.value) : null })} /> : null}</td>
            <td className="c"><Checkbox checked={!!c.key} onChange={(v) => editColumn(i, { key: v })} /></td>
            <td className="c"><Checkbox checked={!!c.key || c.nullable === false} disabled={!!c.key} onChange={(v) => editColumn(i, { nullable: !v })} /></td>
            <td className="n"><Input value={c.default ?? ''} onChange={(e) => editColumn(i, { default: e.target.value || null })} /></td>
            <td><Input value={c.dd ?? ''} onChange={(e) => editColumn(i, { dd: e.target.value || null })} /></td>
            <td className="a">
              <Button $size="sm" $variant="ghost" onClick={() => moveColumn(i, -1)} disabled={i === 0} aria-label={t('common.up')}><ArrowUp size={12} /></Button>
              <Button $size="sm" $variant="ghost" onClick={() => moveColumn(i, 1)} disabled={i === columns.length - 1} aria-label={t('common.down')}><ArrowDown size={12} /></Button>
              <Button $size="sm" $variant="ghost" onClick={() => setStructure({ ...st, columns: columns.filter((_, j) => j !== i) })} aria-label={t('common.delete')}><Trash2 size={12} /></Button>
            </td>
          </tr>
        ))}</tbody>
      </Grid>
      <Bar><Button $size="sm" $variant="ghost" onClick={() => setStructure({ ...st, columns: [...columns, { name: '', type: 'text' }] })} data-structure-add><Plus size={13} /> {t('settings.tables.structure.addColumn')}</Button></Bar>
      <Section>{t('settings.tables.structure.indexes')}</Section>
      {indexes.map((x, i) => (
        <Bar key={i}>
          <div style={{ width: 200 }}><Input value={x.name} placeholder={t('settings.tables.structure.name')} onChange={(e) => editIndex(i, { name: e.target.value })} /></div>
          <div style={{ flex: 1, minWidth: 200 }}><Input value={x.columns.join(', ')} placeholder={t('settings.tables.structure.indexColumns')}
            onChange={(e) => editIndex(i, { columns: e.target.value.split(',').map((s) => s.trim()).filter(Boolean) })} /></div>
          <Checkbox checked={!!x.unique} onChange={(v) => editIndex(i, { unique: v || undefined })} label={t('settings.tables.structure.unique')} />
          <Button $size="sm" $variant="ghost" onClick={() => setStructure({ ...st, indexes: indexes.filter((_, j) => j !== i) })} aria-label={t('common.delete')}><Trash2 size={12} /></Button>
        </Bar>
      ))}
      <Bar><Button $size="sm" $variant="ghost" onClick={() => setStructure({ ...st, indexes: [...indexes, { name: `${physicalName(table.name, st)}_ix${indexes.length + 1}`, columns: [] }] })}>
        <Plus size={13} /> {t('settings.tables.structure.addIndex')}</Button></Bar>
      {problems.length > 0 && <Banner $tone="warning">{problems.map((p) => t(p.key, p.values)).join(' · ')}</Banner>}
      <Bar>
        <Button $size="sm" $variant="ghost" disabled={busy || problems.length > 0} onClick={() => void preview()} data-structure-plan><Search size={13} /> {t('settings.tables.structure.preview')}</Button>
        <Button $size="sm" disabled={busy || problems.length > 0} onClick={() => void apply()} data-structure-apply><Play size={13} /> {t('settings.tables.structure.apply')}</Button>
        <Button $size="sm" $variant="ghost" disabled={problems.length > 0} onClick={() => void writeStatements()} data-structure-write><Wand2 size={13} /> {t('settings.tables.structure.write')}</Button>
        <Button $size="sm" $variant="ghost" disabled={busy} onClick={() => void readFromDatabase()}><Database size={13} /> {t('settings.tables.structure.read')}</Button>
        <Button $size="sm" $variant="ghost" onClick={async () => { if (await modals.confirm({ title: t('settings.tables.structure.forget'), message: t('settings.tables.structure.forgetConfirm'), variant: 'danger' })) setStructure(null) }}>
          <Trash2 size={13} /> {t('settings.tables.structure.forget')}</Button>
      </Bar>
      {error && <Banner $tone="error">{error}</Banner>}
      {plan && (
        <div data-structure-result>
          <Banner $tone={plan.plan.refused.length ? 'warning' : 'ok'}>
            {plan.plan.statements.length === 0 ? t('settings.tables.structure.inStep', { table: plan.plan.table })
              : plan.applied ? t('settings.tables.structure.applied', { table: plan.plan.table, n: plan.plan.statements.length })
                : t(plan.plan.exists ? 'settings.tables.structure.willChange' : 'settings.tables.structure.willCreate', { table: plan.plan.table, n: plan.plan.statements.length })}
            {plan.plan.refused.length > 0 && <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>{plan.plan.refused.map((r) => <li key={r}>{r}</li>)}</ul>}
            {plan.plan.kept.length > 0 && <div>{t('settings.tables.structure.kept', { columns: plan.plan.kept.join(', ') })}</div>}
          </Banner>
          {plan.plan.statements.length > 0 && <Pre>{plan.plan.statements.join(';\n\n')}</Pre>}
        </div>
      )}
      {seedSection(physicalName(table.name, st), st.schema ?? '')}
    </Wrap>
  )
}
