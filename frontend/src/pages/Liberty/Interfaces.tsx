// Liberty Next → Build → Interfaces: the framework's small ETL. An interface reads a source (a table and its joins, or a
// query), transforms each row (a mapping with rules — or nothing: a copy of the shared columns) and writes a target
// (added, replaced, merged on keys; created when missing), in one transaction. Drawn as its flow — the source tables,
// the transform, the target —, each box opening its settings below. Preview transforms the first rows and writes
// nothing; Run runs the saved interface now; a nomaflow job runs several on a schedule (step "Run an interface").
// Routes: /admin/config/interfaces/parsed, /admin/interfaces/* (liberty/web/admin/interfaces.py). Logic in
// services/interfaces.ts, tested.
import { Fragment, useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { ArrowRight, Database, Eye, GitMerge, Play, Plus, Save, Shuffle, Table2, Trash2, Undo2, Wand2 } from 'lucide-react'
import { api, ApiError } from '../../api/client'
import {
  Banner, Button, Card, Centered, Checkbox, FieldLabel, HeaderActions, Input, LocalizedTexts, SearchSelect, SearchSelectMulti, Textarea, useModals, type SearchSelectOption,
} from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'
import { dotted } from '../../common/flowKit'
import { useDirtyGuard } from '../../tabs/dirtyGuard'
import {
  RULES, TYPES, argsOf, cleanInterface, columnName, interfaceId, interfaceProblems, autoMap, keyChoices, newInterface, splitTable, valuesFromText, valuesToText,
  type InterfaceDef, type JoinDef, type MapDef, type Mode,
} from '../../services/interfaces'
import TablePicker from './TablePicker'
import type { Localized } from '../../services/localized'
import { useWorkspace } from '../../workspace/WorkspaceContext'

type Node = 'source' | `join:${number}` | 'transform' | 'target'
interface Preview { sql: string; source_columns: string[]; columns: string[]; rows: Record<string, unknown>[]; target_exists: boolean }

const Split = styled.div`display: flex; gap: 14px; flex: 1; min-height: 0; align-items: stretch;`
const List = styled(Card)`flex: 0 0 min(280px, 28%); min-width: 0; padding: 10px; display: flex; flex-direction: column; gap: 4px; overflow-y: auto;`
const Line = styled.button<{ $on: boolean }>`
  display: flex; flex-direction: column; gap: 1px; width: 100%; padding: 8px 10px; text-align: left; cursor: pointer; font-family: ${fonts.sans}; flex-shrink: 0;
  border: 1px solid ${(p) => (p.$on ? colors.blue.main : colors.border)}; border-radius: ${radius.md}; background: ${(p) => (p.$on ? colors.blue.bg : colors.bg.input)};
  & .n { font-size: ${fontSize.sm}; font-weight: 600; color: ${colors.text.primary}; }
  & .w { font-size: ${fontSize.micro}; color: ${colors.text.muted}; font-family: ${fonts.mono}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }`
// the name and the flow stay in view; what is picked in the flow (and the preview) scrolls under them
const Side = styled(Card)`flex: 1; min-width: 0; min-height: 0; padding: 14px; display: flex; flex-direction: column; gap: 12px; overflow: hidden;`
const Canvas = styled.div`${dotted} flex-shrink: 0; border: 1px solid ${colors.border}; border-radius: ${radius.lg}; padding: 22px 18px; display: flex; align-items: center; gap: 14px; overflow-x: auto;`
const Body = styled.div`flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 12px; padding-right: 2px;`
const Stack = styled.div`display: flex; flex-direction: column; gap: 10px;`
const Box = styled.button<{ $on: boolean; $tone: 'blue' | 'purple' | 'green' }>`
  min-width: 170px; max-width: 240px; padding: 10px 12px; border-radius: ${radius.lg}; text-align: left; cursor: pointer; font-family: ${fonts.sans};
  border: 1.5px solid ${(p) => (p.$on ? colors[p.$tone].main : colors[p.$tone].border)}; background: ${(p) => (p.$on ? colors[p.$tone].bg : colors.bg.input)};
  box-shadow: ${(p) => (p.$on ? `0 0 0 3px ${colors[p.$tone].bg}` : 'none')};
  & .h { display: flex; align-items: center; gap: 6px; font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.06em; color: ${(p) => colors[p.$tone].main}; font-weight: 700; }
  & .t { margin-top: 4px; font-size: ${fontSize.sm}; font-weight: 600; color: ${colors.text.primary}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .m { font-size: ${fontSize.micro}; color: ${colors.text.muted}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }`
const Group = styled.div`flex-shrink: 0; padding: 8px 4px 2px; font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.06em; color: ${colors.text.muted}; font-family: ${fonts.sans};`
const Arrow = styled.div`color: ${colors.text.muted}; flex-shrink: 0;`
const Grid = styled.div`display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px 14px;`
const Cell = styled.div<{ $wide?: boolean }>`display: flex; flex-direction: column; gap: 4px; min-width: 0; grid-column: ${(p) => (p.$wide ? '1 / -1' : 'auto')};`
const Hint = styled.div`color: ${colors.text.muted}; font-size: ${fontSize.sm}; font-family: ${fonts.sans};`
const Rows = styled.table`
  width: 100%; border-collapse: collapse; font-family: ${fonts.sans}; font-size: ${fontSize.sm};
  & th { text-align: left; padding: 4px 6px; font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.05em; color: ${colors.text.muted}; white-space: nowrap; }
  & td { padding: 3px 6px; vertical-align: middle; border-bottom: 1px solid ${colors.border}; }
  & .mono { font-family: ${fonts.mono}; }`
const Pre = styled.pre`margin: 0; padding: 8px 10px; border-radius: ${radius.md}; border: 1px solid ${colors.border}; background: ${colors.bg.input};
  font-family: ${fonts.mono}; font-size: ${fontSize.sm}; color: ${colors.text.primary}; white-space: pre-wrap;`

function F({ label, wide, children }: { label: string; wide?: boolean; children: React.ReactNode }) {
  return <Cell $wide={wide}><FieldLabel>{label}</FieldLabel>{children}</Cell>
}

export default function Interfaces() {
  const { t, i18n } = useTranslation()
  const { connectors } = useWorkspace()
  const modals = useModals()
  const [all, setAll] = useState<Record<string, InterfaceDef> | null>(null)
  const [original, setOriginal] = useState('')
  const [sel, setSel] = useState<string | null>(null)
  const [node, setNode] = useState<Node>('source')
  const [pools, setPools] = useState<{ name: string; dialect: string }[]>([])
  const [targetCols, setTargetCols] = useState<string[] | null>(null)
  const [preview, setPreview] = useState<Preview | null>(null)
  const [sourceCols, setSourceCols] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)

  const load = () => {
    setError(null)
    Promise.all([api.get<{ interfaces: Record<string, InterfaceDef> }>('/admin/config/interfaces/parsed'), api.get<{ pools: { name: string; dialect: string }[] }>('/admin/interfaces/pools')])
      .then(([f, p]) => { setAll(f.interfaces); setOriginal(JSON.stringify(f.interfaces)); setPools(p.pools); setSel((s) => (s && f.interfaces[s] ? s : Object.keys(f.interfaces).sort()[0] ?? null)) })
      .catch((e) => setError(e instanceof ApiError ? e.message : String(e)))
  }
  useEffect(load, [])
  const dirty = useMemo(() => all != null && JSON.stringify(all) !== original, [all, original])
  useDirtyGuard(dirty)
  const x = sel && all ? all[sel] : null
  const fail = (e: unknown) => setError(e instanceof ApiError ? e.message : String(e))
  const set = (next: InterfaceDef) => { if (sel) { setAll((a) => ({ ...(a ?? {}), [sel]: next })); setStatus(null) } }
  useEffect(() => {
    setTargetCols(null)
    if (!x?.target.pool || !x.target.table) return
    api.get<{ columns: { name: string }[] }>(`/admin/interfaces/columns?pool=${encodeURIComponent(x.target.pool)}&table=${encodeURIComponent(x.target.table)}`)
      .then((r) => setTargetCols(r.columns.map((c) => c.name))).catch(() => setTargetCols([]))
  }, [x?.target.pool, x?.target.table])
  useEffect(() => { setPreview(null); setNode('source') }, [sel])
  // the source's columns, read without a row as soon as the source is complete: what the mapping offers
  const sourceKey = x ? JSON.stringify(x.source) : ''
  useEffect(() => {
    setSourceCols([])
    if (!x || interfaceProblems({ ...x, target: { pool: 'x', table: 'x' }, mapping: [] }).length) return
    const timer = setTimeout(() => {
      api.post<{ columns: string[] }>('/admin/interfaces/source-columns', { interface: cleanInterface({ ...x, mapping: [] }) })
        .then((r) => setSourceCols(r.columns)).catch(() => setSourceCols([]))
    }, 500)
    return () => clearTimeout(timer)
  }, [sourceKey])   // eslint-disable-line react-hooks/exhaustive-deps

  const run = async (what: () => Promise<void>) => { setBusy(true); setError(null); try { await what() } catch (e) { fail(e) } finally { setBusy(false) } }
  const add = async () => {
    const label = (await modals.prompt({ title: t('interfaces.new'), message: t('interfaces.newPrompt') }))?.trim()
    if (!label || !all) return
    const id = interfaceId(label, Object.keys(all))
    setAll({ ...all, [id]: { ...newInterface(pools.find((p) => p.name === 'default')?.name ?? pools[0]?.name ?? ''), label } })
    setSel(id)
  }
  const remove = async () => {
    if (!sel || !all) return
    // an interface a job runs is not deleted: the jobs are named (the server refuses the save too)
    const users = await api.get<{ usages: Record<string, { id: string; label?: string | null }[]> }>('/admin/interfaces/usages').then((r) => r.usages[sel] ?? []).catch(() => [])
    if (users.length) {
      await modals.alert({ title: t('interfaces.delete'), message: t('interfaces.usedBy', { name: x?.label || sel, jobs: users.map((j) => j.label || j.id).join(', '), count: users.length }) })
      return
    }
    if (!(await modals.confirm({ title: t('interfaces.delete'), message: t('interfaces.deleteConfirm', { name: x?.label || sel }), variant: 'danger', confirmLabel: t('common.delete') }))) return
    const { [sel]: _gone, ...rest } = all
    setAll(rest); setSel(Object.keys(rest).sort()[0] ?? null)
  }
  const save = () => run(async () => {
    if (!all) return
    const bad = Object.entries(all).find(([, v]) => interfaceProblems(v).length)
    if (bad) { setSel(bad[0]); setError(t('interfaces.cannotSave', { name: bad[1].label || bad[0] })); return }
    const body = Object.fromEntries(Object.entries(all).map(([k, v]) => [k, cleanInterface(v)]))
    await api.put('/admin/config/interfaces/parsed', { interfaces: body })
    setOriginal(JSON.stringify(all)); setStatus(t('interfaces.saved'))
  })
  const doPreview = () => run(async () => { if (x) setPreview(await api.post<Preview>('/admin/interfaces/preview', { interface: cleanInterface(x) })) })
  const doRun = () => run(async () => {
    if (!sel || !x) return
    if (dirty) { setError(t('interfaces.saveFirst')); return }
    if (!(await modals.confirm({ title: t('interfaces.run'), confirmLabel: t('interfaces.run'),
      message: t(`interfaces.runConfirm.${x.target.mode ?? 'append'}`, { table: `${x.target.pool}.${x.target.table}` }) }))) return
    const r = await api.post<{ read: number; written: number; seconds: number }>('/admin/interfaces/run', { id: sel })
    const n = new Intl.NumberFormat(i18n.language)
    setStatus(t('interfaces.ran', { read: n.format(r.read), written: n.format(r.written), seconds: n.format(r.seconds) }))
  })

  if (error && !all) return <Banner $tone="error">{error}</Banner>
  if (!all) return <Centered />
  // the pool's name first, its kind of database beside
  const poolOpts: SearchSelectOption[] = pools.map((p) => ({ value: p.name, label: p.name, cells: [p.dialect] }))
  const sourceColumns = preview?.source_columns ?? (sourceCols.length ? sourceCols : (x?.source.columns ?? []).map(columnName))
  const ruleOpts: SearchSelectOption[] = RULES.map((r) => ({ value: r.id, label: t(`interfaces.rule.${r.id}`) }))
  const typeOpts: SearchSelectOption[] = [{ value: '', label: t('interfaces.typeText') }, ...TYPES.map((v) => ({ value: v, label: t(`settings.tables.structure.type.${v}`) }))]
  const problems = x ? interfaceProblems(x) : []
  // the applications an interface may belong to: the connectors loaded here, and those the interfaces already name
  const appOpts: SearchSelectOption[] = [...new Set([...(connectors ?? []).map((c) => c.name), ...Object.values(all).map((v) => v.app ?? '').filter(Boolean)])]
    .map((a) => ({ value: a, label: a }))

  const sourcePanel = x && (
    <Grid>
      <F label={t('interfaces.pool')}><SearchSelect value={x.source.pool} options={poolOpts} onChange={(v) => v && set({ ...x, source: { ...x.source, pool: v } })} /></F>
      <F label={t('interfaces.kind')}><SearchSelect value={x.source.kind ?? 'table'} options={[{ value: 'table', label: t('interfaces.kindTable') }, { value: 'query', label: t('interfaces.kindQuery') }]}
        onChange={(v) => v && set({ ...x, source: { ...x.source, kind: v as 'table' | 'query' } })} /></F>
      {(x.source.kind ?? 'table') === 'table' ? (
        <>
          <TablePicker pool={x.source.pool} value={x.source.table ?? ''} Field={F} onChange={(v) => set({ ...x, source: { ...x.source, table: v } })} />
          <F label={t('interfaces.columns')} wide><Input value={(x.source.columns ?? []).join(', ')} placeholder={t('interfaces.columnsHint')}
            onChange={(e) => set({ ...x, source: { ...x.source, columns: e.target.value.split(',').map((c) => c.trim()).filter(Boolean) } })} /></F>
          <F label={t('interfaces.filter')} wide><Input value={x.source.filter ?? ''} placeholder="t.ABAT1 = 'C'" onChange={(e) => set({ ...x, source: { ...x.source, filter: e.target.value } })} /></F>
          <Cell $wide><Button $size="sm" $variant="ghost" onClick={() => { const joins: JoinDef[] = [...(x.source.joins ?? []), { table: '', alias: `j${(x.source.joins ?? []).length + 1}`, type: 'inner', on: [''] }]; set({ ...x, source: { ...x.source, joins } }); setNode(`join:${joins.length - 1}`) }}>
            <GitMerge size={13} /> {t('interfaces.addJoin')}</Button></Cell>
        </>
      ) : (
        <F label={t('interfaces.query')} wide><Textarea rows={8} value={x.source.query ?? ''} placeholder="SELECT …" onChange={(e) => set({ ...x, source: { ...x.source, query: e.target.value } })} style={{ fontFamily: fonts.mono }} /></F>
      )}
    </Grid>
  )
  const joinPanel = (i: number) => {
    const j = x?.source.joins?.[i]
    if (!x || !j) return null
    const setJoin = (patch: Partial<JoinDef>) => set({ ...x, source: { ...x.source, joins: (x.source.joins ?? []).map((y, k) => (k === i ? { ...y, ...patch } : y)) } })
    return (
      <Grid>
        <TablePicker pool={x.source.pool} value={j.table} Field={F} onChange={(v) => setJoin({ table: v })} />
        <F label={t('interfaces.alias')}><Input value={j.alias} onChange={(e) => setJoin({ alias: e.target.value })} /></F>
        <F label={t('interfaces.joinType')}><SearchSelect value={j.type ?? 'inner'} options={[{ value: 'inner', label: t('interfaces.inner') }, { value: 'left', label: t('interfaces.left') }]} onChange={(v) => v && setJoin({ type: v as 'inner' | 'left' })} /></F>
        <F label={t('interfaces.on')} wide><Input value={j.on.join(' AND ')} placeholder={`${j.alias || 'j1'}.COL = t.COL`} onChange={(e) => setJoin({ on: e.target.value.split(/\s+AND\s+/i) })} /></F>
        <Cell $wide><Button $size="sm" $variant="ghost" onClick={() => { set({ ...x, source: { ...x.source, joins: (x.source.joins ?? []).filter((_, k) => k !== i) } }); setNode('source') }}>
          <Trash2 size={13} /> {t('interfaces.removeJoin')}</Button></Cell>
      </Grid>
    )
  }
  const mapping = x?.mapping ?? []
  const editMap = (i: number, patch: Partial<MapDef>) => x && set({ ...x, mapping: mapping.map((m, k) => (k === i ? { ...m, ...patch } : m)) })
  const transformPanel = x && (
    <Stack>
      <Hint>{mapping.length ? t('interfaces.mappingHint') : t('interfaces.copyHint')}</Hint>
      {mapping.length > 0 && (
        <Rows>
          <thead><tr><th>{t('interfaces.mapTarget')}</th><th>{t('interfaces.mapSource')}</th><th>{t('interfaces.mapRule')}</th><th>{t('interfaces.mapArgs')}</th><th>{t('interfaces.mapType')}</th><th /></tr></thead>
          <tbody>{mapping.map((m, i) => (
            <tr key={i} data-map={m.target}>
              <td style={{ width: 170 }}><SearchSelect allowCustom value={m.target} options={(targetCols ?? []).map((c) => ({ value: c, label: c }))} onChange={(v) => editMap(i, { target: v })} /></td>
              <td style={{ width: 170 }}><SearchSelect allowCustom clearable value={m.source ?? ''} options={sourceColumns.map((c) => ({ value: c, label: c }))} onChange={(v) => editMap(i, { source: v || null })} /></td>
              <td style={{ width: 170 }}><SearchSelect value={m.rule ?? 'none'} options={ruleOpts} onChange={(v) => v && editMap(i, { rule: v })} /></td>
              <td>{argsOf(m.rule).map((a) => (
                <Input key={a} style={{ marginBottom: 2 }} placeholder={t(`interfaces.arg.${a}`)} title={t(`interfaces.arg.${a}`)}
                  value={a === 'values' ? valuesToText(m.args?.values) : a === 'columns' ? ((m.args?.columns as string[] | undefined) ?? []).join(', ') : String(m.args?.[a] ?? '')}
                  onChange={(e) => editMap(i, { args: { ...(m.args ?? {}), [a]: a === 'values' ? valuesFromText(e.target.value) : a === 'columns' ? e.target.value.split(',').map((c) => c.trim()).filter(Boolean) : e.target.value } })} />
              ))}</td>
              <td style={{ width: 220 }}><div style={{ display: 'flex', gap: 4 }}>
                <div style={{ flex: 1, minWidth: 0 }}><SearchSelect value={m.type ?? ''} options={typeOpts} onChange={(v) => editMap(i, { type: v || null })} /></div>
                {(!m.type || m.type === 'text') && <div style={{ width: 70 }}><Input type="number" min={1} value={m.size ?? ''} placeholder="4000" title={t('interfaces.mapSize')}
                  onChange={(e) => editMap(i, { size: e.target.value ? Number(e.target.value) : null })} /></div>}
              </div></td>
              <td><Button $size="sm" $variant="ghost" onClick={() => set({ ...x, mapping: mapping.filter((_, k) => k !== i) })} aria-label={t('common.delete')}><Trash2 size={12} /></Button></td>
            </tr>
          ))}</tbody>
        </Rows>
      )}
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        <Button $size="sm" $variant="ghost" disabled={!sourceColumns.length && !targetCols?.length} title={t('interfaces.autoMapHint')} data-iface-automap
          onClick={() => set({ ...x, mapping: autoMap(mapping, targetCols, sourceColumns) })}><Wand2 size={13} /> {t('interfaces.autoMap')}</Button>
        <Button $size="sm" $variant="ghost" onClick={() => set({ ...x, mapping: [...mapping, { target: '', source: null, rule: 'none' }] })}><Plus size={13} /> {t('interfaces.addMap')}</Button>
        {mapping.length > 0 && <Button $size="sm" $variant="ghost" onClick={() => set({ ...x, mapping: [] })}><Undo2 size={13} /> {t('interfaces.asCopy')}</Button>}
      </div>
      {!sourceColumns.length && <Hint>{t('interfaces.sourceColumnsHint')}</Hint>}
    </Stack>
  )
  const targetPanel = x && (
    <Grid>
      <F label={t('interfaces.pool')}><SearchSelect value={x.target.pool} options={poolOpts} onChange={(v) => v && set({ ...x, target: { ...x.target, pool: v } })} /></F>
      <TablePicker pool={x.target.pool} value={x.target.table} Field={F} onChange={(v) => set({ ...x, target: { ...x.target, table: v, create: true } })}
        newTable={x.source.kind === 'query' ? '' : splitTable(x.source.table ?? '').name.toLowerCase()} />
      <F label={t('interfaces.mode')}><SearchSelect value={x.target.mode ?? 'append'} options={(['append', 'replace', 'merge', 'recreate'] as Mode[]).map((m) => ({ value: m, label: t(`interfaces.modes.${m}`) }))}
        onChange={(v) => v && set({ ...x, target: { ...x.target, mode: v as Mode } })} /></F>
      <F label={t('interfaces.keys')}><SearchSelectMulti value={x.target.keys ?? []} allowCustom placeholder={t('interfaces.keysHint')}
        options={keyChoices(mapping, targetCols, sourceColumns).map((c) => ({ value: c, label: c }))}
        onChange={(keys) => set({ ...x, target: { ...x.target, keys } })} /></F>
      <F label={t('interfaces.batchSize')}><Input type="number" min={10} max={50000} value={x.batch_size ?? ''} placeholder="1000" title={t('interfaces.batchSizeHint')}
        onChange={(e) => set({ ...x, batch_size: e.target.value ? Number(e.target.value) : undefined })} /></F>
      {x.target.mode === 'recreate'
        ? <Cell $wide><Banner $tone="warning">{t('interfaces.recreateHint')}</Banner></Cell>
        : <Cell $wide><Checkbox checked={!!x.target.create} onChange={(v) => set({ ...x, target: { ...x.target, create: v } })} label={t('interfaces.create')} /></Cell>}
      <Cell $wide><Hint>{targetCols === null ? '' : targetCols.length ? t('interfaces.targetColumns', { columns: targetCols.join(', ') }) : t('interfaces.targetMissing')}</Hint></Cell>
    </Grid>
  )

  return (
    <Split>
      <HeaderActions>
        {dirty && <span style={{ color: colors.text.muted, fontSize: fontSize.sm }}>{t('settings.unsaved')}</span>}
        <Button $variant="ghost" $size="sm" onClick={() => void add()} disabled={busy} data-iface-new><Plus size={13} /> {t('interfaces.new')}</Button>
        <Button $variant="ghost" $size="sm" onClick={() => { setAll(JSON.parse(original || '{}')); setStatus(null) }} disabled={busy || !dirty}><Undo2 size={13} /> {t('common.discard')}</Button>
        <Button $variant="primary" $size="sm" onClick={() => void save()} disabled={busy || !dirty} data-iface-save><Save size={13} /> {t('common.save')}</Button>
      </HeaderActions>
      <List>
        {Object.keys(all).length === 0 && <Hint>{t('interfaces.none')}</Hint>}
        {Object.entries(all).sort(([a, va], [b, vb]) => (va.app ?? '').localeCompare(vb.app ?? '') || (va.label || a).localeCompare(vb.label || b)).map(([id, v], i, list) => (
          <Fragment key={id}>
          {Object.values(all).some((y) => y.app) && (i === 0 || (list[i - 1][1].app ?? '') !== (v.app ?? '')) && <Group>{v.app || t('interfaces.noApp')}</Group>}
          <Line $on={id === sel} onClick={() => setSel(id)} data-iface={id}>
            <span className="n">{v.label || id}</span>
            <span className="w">{v.source.pool}.{v.source.kind === 'query' ? 'query' : v.source.table} → {v.target.pool}.{v.target.table}</span>
          </Line>
          </Fragment>
        ))}
      </List>
      <Side>
        {!x ? <Hint>{t('interfaces.pick')}</Hint> : (
          <>
            <div style={{ display: 'flex', gap: 10, alignItems: 'flex-end', flexWrap: 'wrap' }}>
              <div style={{ flex: 1, minWidth: 220 }}><FieldLabel>{t('interfaces.label')}</FieldLabel><Input value={x.label ?? ''} onChange={(e) => set({ ...x, label: e.target.value })} /></div>
              <div style={{ flex: 2, minWidth: 260 }}><FieldLabel>{t('interfaces.description')}</FieldLabel><Input value={x.description ?? ''} onChange={(e) => set({ ...x, description: e.target.value })} /></div>
              <div style={{ width: 180 }}><FieldLabel>{t('interfaces.app')}</FieldLabel>
                <SearchSelect value={x.app ?? ''} allowCustom clearable sort placeholder={t('interfaces.noApp')} options={appOpts} onChange={(v) => set({ ...x, app: v || null })} /></div>
              <Button $size="sm" $variant="ghost" disabled={busy || problems.length > 0} onClick={() => void doPreview()} data-iface-preview><Eye size={13} /> {t('interfaces.preview')}</Button>
              <Button $size="sm" disabled={busy || problems.length > 0} onClick={() => void doRun()} data-iface-run><Play size={13} /> {t('interfaces.run')}</Button>
              <Button $size="sm" $variant="ghost" onClick={() => void remove()} aria-label={t('common.delete')}><Trash2 size={13} /></Button>
            </div>
            {!!(x.label ?? '').trim() && (
              <LocalizedTexts
                value={Object.fromEntries(Object.entries(x.l ?? {}).map(([lang, v]) => [lang, { label: v }])) as Localized}
                onChange={(l) => { const next = Object.fromEntries(Object.entries(l ?? {}).map(([lang, texts]) => [lang, String(texts.label ?? '')]).filter(([, v]) => v)); set({ ...x, l: Object.keys(next).length ? next : undefined }) }}
                fields={[{ key: 'label', label: t('interfaces.label'), base: x.label ?? '' }]} />
            )}
            <Canvas data-iface-flow>
              <Stack>
                <Box $on={node === 'source'} $tone="blue" onClick={() => setNode('source')} data-iface-node="source">
                  <div className="h"><Database size={12} /> {t('interfaces.source')}</div>
                  <div className="t">{x.source.kind === 'query' ? t('interfaces.kindQuery') : (x.source.table || '—')}</div>
                  <div className="m">{x.source.pool}{x.source.filter ? ` · ${x.source.filter}` : ''}</div>
                </Box>
                {(x.source.joins ?? []).map((j, i) => (
                  <Box key={i} $on={node === `join:${i}`} $tone="blue" onClick={() => setNode(`join:${i}`)} data-iface-node={`join:${i}`}>
                    <div className="h"><GitMerge size={12} /> {t(j.type === 'left' ? 'interfaces.left' : 'interfaces.inner')}</div>
                    <div className="t">{j.table || '—'} <span style={{ color: colors.text.muted, fontWeight: 400 }}>{j.alias}</span></div>
                    <div className="m">{j.on.join(' AND ')}</div>
                  </Box>
                ))}
              </Stack>
              <Arrow><ArrowRight size={20} /></Arrow>
              <Box $on={node === 'transform'} $tone="purple" onClick={() => setNode('transform')} data-iface-node="transform">
                <div className="h"><Shuffle size={12} /> {t('interfaces.transform')}</div>
                <div className="t">{mapping.length ? t('interfaces.columnsCount', { count: mapping.length }) : t('interfaces.copy')}</div>
                <div className="m">{mapping.filter((m) => m.rule && m.rule !== 'none').length ? t('interfaces.rulesCount', { count: mapping.filter((m) => m.rule && m.rule !== 'none').length }) : ''}</div>
              </Box>
              <Arrow><ArrowRight size={20} /></Arrow>
              <Box $on={node === 'target'} $tone="green" onClick={() => setNode('target')} data-iface-node="target">
                <div className="h"><Table2 size={12} /> {t('interfaces.target')}</div>
                <div className="t">{x.target.table || '—'}</div>
                <div className="m">{x.target.pool} · {t(`interfaces.modes.${x.target.mode ?? 'append'}`)}</div>
              </Box>
            </Canvas>
            <Body>
            {node === 'source' && sourcePanel}
            {node.startsWith('join:') && joinPanel(Number(node.slice(5)))}
            {node === 'transform' && transformPanel}
            {node === 'target' && targetPanel}
            {problems.length > 0 && <Banner $tone="warning">{problems.map((p) => t(p)).join(' · ')}</Banner>}
            {error && <Banner $tone="error">{error}</Banner>}
            {status && <Banner $tone="ok">{status}</Banner>}
            {preview && (
              <Stack data-iface-result>
                <FieldLabel>{t('interfaces.previewOf', { n: preview.rows.length })}</FieldLabel>
                <Pre>{preview.sql}</Pre>
                <div style={{ overflowX: 'auto' }}>
                  <Rows>
                    <thead><tr>{preview.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
                    <tbody>{preview.rows.map((r, i) => <tr key={i}>{preview.columns.map((c) => <td key={c} className="mono">{r[c] == null ? '' : String(r[c])}</td>)}</tr>)}</tbody>
                  </Rows>
                </div>
                {!preview.target_exists && <Hint>{x.target.create ? t('interfaces.willCreate') : t('interfaces.targetMissing')}</Hint>}
              </Stack>
            )}
            </Body>
          </>
        )}
      </Side>
    </Split>
  )
}
