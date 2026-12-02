// New application → 3 · Tables: the list of the application's tables, the picked one beside it. A table is typed (New
// table), started from a file (its header row → the columns, their types guessed from a few rows — and its rows loaded
// once the table is made, when ticked) or read from the database of the pool picked (kept as it is: never created).
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Database, FileUp, Plus, Table2, Trash2 } from 'lucide-react'
import { Button, Card, Checkbox, FieldGrid, GridField, Input, NavList, NavPanel, NavSplit, Tag, useModals, useOtherLanguages } from '../../../common'
import { columnsFromRows, humanize, newTable, slugName } from '../../../services/newApplication'
import type { AppTable, DraftProblem, NewAppDraft } from '../../../types/newApplication'
import { colors, fontSize, fonts } from '../../../theme'
import ColumnsTable from './ColumnsTable'
import ReadTableModal from './ReadTableModal'
import ProblemLines from './ProblemLines'
import { problemText } from './problems'

const Adds = styled.div`display: flex; flex-wrap: wrap; gap: 6px; padding: 10px 2px 0;`
const Empty = styled.div`color: ${colors.text.muted}; font-size: ${fontSize.sm}; padding: 24px 4px; text-align: center; font-family: ${fonts.sans};`

let seq = 0
const nextId = () => `t${Date.now().toString(36)}${(seq += 1)}`

export default function TablesStage({ draft, update, files, problems }: {
  draft: NewAppDraft; update: (fn: (d: NewAppDraft) => NewAppDraft) => void; files: Map<string, File>; problems: DraftProblem[]
}) {
  const { t } = useTranslation()
  const modals = useModals()
  const others = useOtherLanguages()
  const [sel, setSel] = useState<string | null>(null)
  const [reading, setReading] = useState(false)
  const [fileError, setFileError] = useState<string | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const table = draft.tables.find((x) => x.id === sel) ?? null
  const canRead = draft.database.mode === 'existing' && !!draft.database.pool

  const add = (tb: AppTable) => { update((d) => ({ ...d, tables: [...d.tables, tb] })); setSel(tb.id) }
  const patch = (id: string, p: Partial<AppTable>) => update((d) => ({ ...d, tables: d.tables.map((x) => (x.id === id ? { ...x, ...p } : x)) }))
  const remove = (id: string) => {
    files.delete(id)
    update((d) => ({
      ...d, tables: d.tables.filter((x) => x.id !== id)
        // a list naming the table goes with it
        .map((x) => ({ ...x, columns: x.columns.map((c) => (c.lookup?.kind === 'table' && c.lookup.table === id ? { ...c, lookup: null } : c)) })),
    }))
    setSel(null)
  }
  const addNew = async () => {
    const taken = draft.tables.map((x) => x.name.toLowerCase())
    const name = (await modals.prompt({
      title: t('newApp.tables.new'), message: t('newApp.tables.namePrompt'),
      validate: (v) => (!/^[a-z_][a-z0-9_]*$/.test(v.trim()) ? t('newApp.problem.badName') : taken.includes(v.trim()) ? t('newApp.problem.nameTaken') : null),
    }))?.trim()
    if (name) add(newTable(nextId(), name))
  }
  const fromFile = async (file: File) => {
    setFileError(null)
    try {
      const XLSX = await import('xlsx')
      const wb = XLSX.read(await file.arrayBuffer(), { type: 'array', cellDates: true })
      const ws = wb.Sheets[wb.SheetNames[0]]
      const rows = ws ? XLSX.utils.sheet_to_json<unknown[]>(ws, { header: 1, raw: true, defval: null }) : []
      const columns = columnsFromRows(rows)
      if (!columns.length) { setFileError(t('newApp.tables.fileEmpty', { file: file.name })); return }
      const id = nextId()
      files.set(id, file)
      const name = slugName(file.name.replace(/\.[^.]+$/, ''), 'table')
      add({ id, name, label: humanize(name), l: {}, source: 'file', fileName: file.name, loadRows: false, columns })
    } catch (e) { setFileError(e instanceof Error ? e.message : String(e)) }
  }

  const tableProblems = problems.filter((p) => p.stage === 'tables').map((p) => problemText(t, p))
  const sourceTag = (x: AppTable) => (x.source === 'database' ? t('newApp.tables.read') : x.source === 'file' ? t('newApp.tables.fromFile') : t('newApp.tables.typed'))
  const keysOf = (x: AppTable) => x.columns.filter((c) => c.key).map((c) => c.name).join(', ')

  return (
    <>
      <input ref={fileRef} type="file" accept=".xlsx,.xls,.csv,.txt" style={{ display: 'none' }} tabIndex={-1}
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void fromFile(f) }} />
      {fileError && <ProblemLines lines={[fileError]} />}
      <NavSplit>
        {/* the ways to add a table stay under the list, an empty one included (a group's `after` shows only with lines) */}
        <NavList value={sel} onPick={setSel} empty={t('newApp.tables.none')} footer={(
          <Adds>
            <Button $variant="ghost" $size="sm" onClick={() => void addNew()} data-new-app-add-table><Plus size={13} /> {t('newApp.tables.new')}</Button>
            <Button $variant="ghost" $size="sm" onClick={() => fileRef.current?.click()} title={t('newApp.tables.fromFileHint')}><FileUp size={13} /> {t('newApp.tables.fromFileButton')}</Button>
            <Button $variant="ghost" $size="sm" disabled={!canRead} onClick={() => setReading(true)} title={canRead ? undefined : t('newApp.tables.readNeedsPool')}>
              <Database size={13} /> {t('newApp.tables.fromDatabaseButton')}
            </Button>
          </Adds>
        )} groups={[{
          id: 'tables', title: t('newApp.stage.tables'), count: draft.tables.length,
          items: draft.tables.map((x) => ({
            id: x.id, title: x.name || '—', mono: true, icon: x.source === 'database' ? <Database size={14} /> : <Table2 size={14} />,
            sub: [sourceTag(x), t('newApp.tables.columns', { count: x.columns.length }), keysOf(x) && t('newApp.tables.keyed', { keys: keysOf(x) })].filter(Boolean).join(' · '),
            data: { 'data-new-app-table': x.name },
          })),
        }]} />
        {table ? (
          <NavPanel icon={<Table2 size={14} />} title={<span style={{ fontFamily: fonts.mono, textTransform: 'none' }}>{table.name || '—'}</span>} badge={
            <span style={{ display: 'inline-flex', gap: 8, alignItems: 'center' }}>
              <Tag $tone={table.source === 'database' ? 'purple' : 'blue'}>{sourceTag(table)}</Tag>
              <Button $variant="danger" $size="sm" onClick={() => remove(table.id)}><Trash2 size={13} /> {t('common.remove')}</Button>
            </span>
          }>
            <FieldGrid>
              <GridField label={t('newApp.tables.name')}>
                <Input value={table.name} style={{ fontFamily: fonts.mono }} disabled={table.source === 'database'}
                  onChange={(e) => patch(table.id, { name: e.target.value.toLowerCase() })} />
              </GridField>
              <GridField label={t('newApp.tables.label')}><Input value={table.label} onChange={(e) => patch(table.id, { label: e.target.value })} /></GridField>
              {others.map((lang) => (
                <GridField key={lang} label={t('newApp.tables.labelIn', { lang: lang.toUpperCase() })}>
                  <Input value={table.l[lang] ?? ''} placeholder={table.label} onChange={(e) => patch(table.id, { l: { ...table.l, [lang]: e.target.value } })} />
                </GridField>
              ))}
              {table.source === 'file' && (
                <GridField label={t('newApp.tables.file')} help={t('newApp.tables.loadRowsHelp')}>
                  <Checkbox checked={!!table.loadRows} onChange={(v) => patch(table.id, { loadRows: v })} label={t('newApp.tables.loadRows', { file: table.fileName ?? '' })} />
                </GridField>
              )}
              {table.source === 'database' && (
                <GridField label={t('newApp.tables.schema')}><Input value={table.schema ?? ''} disabled style={{ fontFamily: fonts.mono }} /></GridField>
              )}
            </FieldGrid>
            <ColumnsTable table={table} tables={draft.tables} others={others} onChange={(columns) => patch(table.id, { columns })} />
          </NavPanel>
        ) : (
          <Card style={{ flex: 1 }}><Empty>{draft.tables.length ? t('newApp.tables.pickOne') : t('newApp.tables.howTo')}</Empty></Card>
        )}
      </NavSplit>
      {tableProblems.length > 0 && <ProblemLines lines={tableProblems} />}
      {reading && (
        <ReadTableModal pool={draft.database.pool} taken={draft.tables.map((x) => x.name.toLowerCase())} onClose={() => setReading(false)}
          onRead={(tb) => { setReading(false); add({ ...tb, id: nextId() }) }} />
      )}
    </>
  )
}
