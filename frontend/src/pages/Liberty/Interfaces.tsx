// Liberty Next → Build → Interfaces: the framework's small ETL. An interface reads a source (a table and its joins, a
// query, or an API endpoint that gives rows — once, or once for each row of a SELECT), transforms each row (a mapping with rules — or nothing: a copy of the shared columns) and writes a target
// (added, replaced, merged on keys — the rows deleted at the source removed; created when missing), in one transaction,
// read in full or in delta (the rows changed since its last successful run: its watermark). Drawn as its flow — the source tables,
// the transform, the target —, each box opening its settings below. Preview transforms the first rows and writes
// nothing; Run runs the saved interface now; a nomaflow job runs several on a schedule (step "Run an interface").
// Routes: /admin/config/interfaces/parsed, /admin/interfaces/* (liberty/web/admin/interfaces.py). Logic in
// services/interfaces.ts, tested.
import { Suspense, lazy, useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { ArrowRight, Columns3, Database, Eye, GitMerge, Globe, Play, Plus, Repeat, RotateCcw, Save, Search, Shuffle, Table2, Trash2, Undo2, Wand2, X } from 'lucide-react'
import { api, ApiError } from '../../api/client'
import {
  Banner, Button, Card, Centered, Checkbox, FieldLabel, HeaderActions, Hint, Input, LocalizedTexts, ParamInput, PlaceholderPicker, SearchSelect, SearchSelectMulti, Textarea, useModals,
  type SearchSelectOption,
} from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'
import { dotted } from '../../common/flowKit'
import { useDirtyGuard } from '../../tabs/dirtyGuard'
import {
  DELTA_KINDS, MISSING, RULES, TYPES, apiParamLines, apiSources, argsOf, cleanInterface, columnName, dblinkOptions, endpointOptions, interfaceId, interfaceProblems,
  autoMap, interfaceApps, interfaceList, keyChoices, missingApplies, modesFor, newInterface, paramValue, setLoad, setParamValue, sourceLine, splitLink, splitTable, valuesFromText, valuesToText, withLink,
  type DeltaDef, type DeltaKind, type InterfaceDef, type InterfaceMark, type JoinDef, type Load, type MapDef, type Missing, type Mode, type SourceDef, type SourceKind,
} from '../../services/interfaces'
import TablePicker from './TablePicker'
import ColumnsRead from './ColumnsRead'
import type { Localized } from '../../services/localized'
import { useWorkspace } from '../../workspace/WorkspaceContext'

// Monaco is heavy: the editor of "for each row of" is loaded when an API source asks for it
const SqlEditor = lazy(() => import('../../common/SqlEditor').then((m) => ({ default: m.SqlEditor })))

type Node = 'source' | `join:${number}` | 'columns' | 'transform' | 'target'
interface Preview {
  sql: string; binds?: Record<string, unknown>; source_columns: string[]; columns: string[]; rows: Record<string, unknown>[]; target_exists: boolean; calls?: number
  load?: Load; since?: string | null
}
interface Ran { read: number; written: number; seconds: number; calls?: number; capped?: boolean; cap?: number; load?: Load; since?: string | null; deleted?: number; flagged?: number; note?: string }
interface PoolChoice { name: string; dialect: string; dblinks?: Record<string, string> }
/** a connector on several pools: what `#ENVIRONMENT.<connector>#` stands for (the environment picked, else `own`) */
interface EnvConnector { name: string; own: string; environments: string[] }

const Split = styled.div`display: flex; gap: 14px; flex: 1; min-height: 0; align-items: stretch;`
const List = styled(Card)`flex: 0 0 min(300px, 30%); min-width: 0; padding: 10px; display: flex; flex-direction: column; gap: 6px; overflow: hidden;`
// the application and the search stay in view; the interfaces scroll under them
const Lines = styled.div`flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 4px;`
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
  width: 210px; flex: none; padding: 10px 12px;   /* every box of the train the same size: a long name ends in … */ border-radius: ${radius.lg}; text-align: left; cursor: pointer; font-family: ${fonts.sans};
  border: 1.5px solid ${(p) => (p.$on ? colors[p.$tone].main : colors[p.$tone].border)}; background: ${(p) => (p.$on ? colors[p.$tone].bg : colors.bg.input)};
  box-shadow: ${(p) => (p.$on ? `0 0 0 3px ${colors[p.$tone].bg}` : 'none')};
  & .h { display: flex; align-items: center; gap: 6px; font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.06em; color: ${(p) => colors[p.$tone].main}; font-weight: 700; }
  & .t { margin-top: 4px; font-size: ${fontSize.sm}; font-weight: 600; color: ${colors.text.primary}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .m { font-size: ${fontSize.micro}; color: ${colors.text.muted}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }`
const Group = styled.div`flex-shrink: 0; padding: 8px 4px 2px; font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.06em; color: ${colors.text.muted}; font-family: ${fonts.sans};`
const Arrow = styled.div`color: ${colors.text.muted}; flex-shrink: 0;`
const Grid = styled.div`display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px 14px;`
// a part of a box's settings (what is read, which rows): its title, then its fields four to a line
const Part = styled.div`display: flex; flex-direction: column; gap: 10px; & + & { padding-top: 12px; border-top: 1px solid ${colors.border}; }`
const PartTitle = styled.div`font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.06em; color: ${colors.text.muted}; font-family: ${fonts.sans}; font-weight: 600;`
const Four = styled.div`display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px 14px; @media (max-width: 1100px) { grid-template-columns: repeat(2, minmax(0, 1fr)); }`
// a text field with its { } button: the values a run puts in it (today, n days before, the last run)
const WithTokens = styled.div`display: flex; gap: 6px; align-items: flex-start; & > :first-child { flex: 1; min-width: 0; }`
const Cell = styled.div<{ $wide?: boolean }>`display: flex; flex-direction: column; gap: 4px; min-width: 0; grid-column: ${(p) => (p.$wide ? '1 / -1' : 'auto')};`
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
  const [appSel, setAppSel] = useState<string | null>(null)     // the application whose interfaces are listed (as the Studio)
  const [query, setQuery] = useState('')
  const [node, setNode] = useState<Node>('source')
  const [pools, setPools] = useState<PoolChoice[]>([])
  const [marks, setMarks] = useState<Record<string, InterfaceMark>>({})
  const [envConns, setEnvConns] = useState<EnvConnector[]>([])
  const [env, setEnv] = useState('')                 // the environment a preview / a run is on ('' = the connectors' own)
  const [targetCols, setTargetCols] = useState<string[] | null>(null)
  const [preview, setPreview] = useState<Preview | null>(null)
  const [sourceCols, setSourceCols] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<{ text: string; tone: 'ok' | 'warning' } | null>(null)
  const filterRef = useRef<HTMLInputElement>(null)
  const queryRef = useRef<HTMLTextAreaElement>(null)

  const load = () => {
    setError(null)
    Promise.all([api.get<{ interfaces: Record<string, InterfaceDef> }>('/admin/config/interfaces/parsed'), api.get<{ pools: PoolChoice[] }>('/admin/interfaces/pools')])
      .then(([f, p]) => { setAll(f.interfaces); setOriginal(JSON.stringify(f.interfaces)); setPools(p.pools); setSel((s) => (s && f.interfaces[s] ? s : Object.keys(f.interfaces).sort()[0] ?? null)) })
      .catch((e) => setError(e instanceof ApiError ? e.message : String(e)))
    loadMarks()
    api.get<{ connectors: EnvConnector[] }>('/admin/interfaces/environments').then((r) => setEnvConns(r.connectors)).catch(() => setEnvConns([]))
  }
  // the delta interfaces' watermarks: the start of each one's last successful run (read only)
  const loadMarks = () => { api.get<{ marks: Record<string, InterfaceMark> }>('/admin/interfaces/marks').then((r) => setMarks(r.marks)).catch(() => setMarks({})) }
  useEffect(load, [])
  const dirty = useMemo(() => all != null && JSON.stringify(all) !== original, [all, original])
  useDirtyGuard(dirty)
  const x = sel && all ? all[sel] : null
  // the connectors this interface names in #ENVIRONMENT.<connector>#: a preview or a run may be on one of their environments
  const usedEnv = useMemo(() => {
    const text = x ? JSON.stringify(x).toLowerCase() : ''
    return envConns.filter((c) => text.includes(`#environment.${c.name.toLowerCase()}#`))
  }, [x, envConns])
  const envOpts: SearchSelectOption[] = [...new Set(usedEnv.flatMap((c) => c.environments))].sort().map((e) => ({ value: e, label: e }))
  const runEnv = envOpts.some((o) => o.value === env) ? env : ''
  // its watermark is kept per environment (`name@<environment>` off the connectors' own: liberty/etl/interfaces.mark_key)
  const markKey = (name: string) => {
    const others = [...new Set(usedEnv.filter((c) => runEnv && runEnv !== c.own && c.environments.includes(runEnv)).map(() => runEnv))].sort()
    return others.length ? `${name}@${others.join('+')}` : name
  }
  const fail = (e: unknown) => setError(e instanceof ApiError ? e.message : String(e))
  const set = (next: InterfaceDef) => { if (sel) { setAll((a) => ({ ...(a ?? {}), [sel]: next })); setStatus(null) } }
  useEffect(() => {
    setTargetCols(null)
    if (!x?.target.pool || !x.target.table) return
    api.get<{ columns: { name: string }[] }>(`/admin/interfaces/columns?pool=${encodeURIComponent(x.target.pool)}&table=${encodeURIComponent(x.target.table)}`)
      .then((r) => setTargetCols(r.columns.map((c) => c.name))).catch(() => setTargetCols([]))
  }, [x?.target.pool, x?.target.table])
  useEffect(() => { setPreview(null); setNode('source') }, [sel])
  // the list follows the interface picked (the first one, one a failed save points at)
  useEffect(() => { if (sel && all?.[sel]) setAppSel(all[sel].app ?? '') }, [sel])   // eslint-disable-line react-hooks/exhaustive-deps
  // the source's columns, read without a row as soon as the source is complete: what the mapping offers
  const sourceKey = x ? JSON.stringify(x.source) : ''
  useEffect(() => {
    setSourceCols([])
    if (!x || interfaceProblems({ ...x, target: { pool: 'x', table: 'x' }, mapping: [] }).length) return
    const timer = setTimeout(() => {
      api.post<{ columns: string[] }>('/admin/interfaces/source-columns', { interface: cleanInterface({ ...x, mapping: [] }) })
        .then((r) => setSourceCols(r.columns)).catch(() => setSourceCols([]))
    }, x.source.kind === 'api' ? 1200 : 500)     // an API source may call its endpoint to know its columns
    return () => clearTimeout(timer)
  }, [sourceKey])   // eslint-disable-line react-hooks/exhaustive-deps

  const run = async (what: () => Promise<void>) => { setBusy(true); setError(null); try { await what() } catch (e) { fail(e) } finally { setBusy(false) } }
  const add = async () => {
    const label = (await modals.prompt({ title: t('interfaces.new'), message: t('interfaces.newPrompt') }))?.trim()
    if (!label || !all) return
    const id = interfaceId(label, Object.keys(all))
    // made in the application listed
    setAll({ ...all, [id]: { ...newInterface(pools.find((p) => p.name === 'default')?.name ?? pools[0]?.name ?? ''), label, ...(appSel ? { app: appSel } : {}) } })
    setQuery('')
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
    setAll(rest); setSel(interfaceList(rest, appSel ?? '', '')[0]?.[0] ?? null)
  }
  const save = () => run(async () => {
    if (!all) return
    const bad = Object.entries(all).find(([, v]) => interfaceProblems(v).length)
    if (bad) { setSel(bad[0]); setError(t('interfaces.cannotSave', { name: bad[1].label || bad[0] })); return }
    const body = Object.fromEntries(Object.entries(all).map(([k, v]) => [k, cleanInterface(v)]))
    await api.put('/admin/config/interfaces/parsed', { interfaces: body })
    setOriginal(JSON.stringify(all)); setStatus({ text: t('interfaces.saved'), tone: 'ok' })
  })
  // a saved interface is previewed under its name: a delta then reads from its watermark, as its next run
  const doPreview = () => run(async () => { if (x) setPreview(await api.post<Preview>('/admin/interfaces/preview', { interface: cleanInterface(x), ...(sel && !dirty ? { id: sel } : {}) }, { pool: runEnv })) })
  const doRun = (full = false) => run(async () => {
    if (!sel || !x) return
    if (dirty) { setError(t('interfaces.saveFirst')); return }
    if (!(await modals.confirm({ title: full ? t('interfaces.runFull') : t('interfaces.run'), confirmLabel: full ? t('interfaces.runFull') : t('interfaces.run'),
      message: `${t(`interfaces.runConfirm.${x.target.mode ?? 'append'}`, { table: `${x.target.pool}.${x.target.table}` })}${full ? ` ${t('interfaces.runFullConfirm')}` : ''}${runEnv ? ` ${t('interfaces.runOn', { env: runEnv })}` : ''}` }))) return
    const r = await api.post<Ran>('/admin/interfaces/run', { id: sel, full }, { pool: runEnv })
    const n = new Intl.NumberFormat(i18n.language)
    // an API source: the calls made; a delta: from when; the rows removed; where the run stopped when it reached its cap
    const ran = [t(r.calls != null ? 'interfaces.ranApi' : 'interfaces.ran', { read: n.format(r.read), written: n.format(r.written), seconds: n.format(r.seconds), calls: n.format(r.calls ?? 0) }),
      (x.load ?? 'full') === 'delta' ? (r.load === 'delta' ? t('interfaces.ranDelta', { since: r.since ?? '' }) : t('interfaces.ranFull')) : '',
      r.deleted != null ? t('interfaces.ranDeleted', { count: r.deleted, n: n.format(r.deleted) }) : '',
      r.flagged != null ? t('interfaces.ranFlagged', { count: r.flagged, n: n.format(r.flagged) }) : ''].filter(Boolean).join(' ')
    setStatus(r.capped ? { text: `${ran} ${t('interfaces.capped', { cap: n.format(r.cap ?? 0) })}`, tone: 'warning' }
      : r.note ? { text: `${ran} ${r.note}`, tone: 'warning' } : { text: ran, tone: 'ok' })
    loadMarks()
  })

  if (error && !all) return <Banner $tone="error">{error}</Banner>
  if (!all) return <Centered />
  // the pool's name first, its kind of database beside
  const poolOpts: SearchSelectOption[] = pools.map((p) => ({ value: p.name, label: p.name, cells: [p.dialect] }))
  const sourceColumns = preview?.source_columns ?? (sourceCols.length ? sourceCols : (x?.source.columns ?? []).map(columnName))
  const ruleOpts: SearchSelectOption[] = RULES.map((r) => ({ value: r.id, label: t(`interfaces.rule.${r.id}`) }))
  const typeOpts: SearchSelectOption[] = [{ value: '', label: t('interfaces.typeText') }, ...TYPES.map((v) => ({ value: v, label: t(`settings.tables.structure.type.${v}`) }))]
  const problems = x ? interfaceProblems(x) : []
  // the left list: the applications the interfaces name (and the one picked, even with none yet), then the search
  const apps = [...new Set([...interfaceApps(all), ...(appSel != null ? [appSel] : [])])]
  const listed = interfaceList(all, appSel ?? apps[0] ?? '', query)
  // the applications an interface may belong to: the connectors loaded here, and those the interfaces already name
  const appOpts: SearchSelectOption[] = [...new Set([...(connectors ?? []).map((c) => c.name), ...Object.values(all).map((v) => v.app ?? '').filter(Boolean)])]
    .map((a) => ({ value: a, label: a }))

  const kind: SourceKind = x?.source.kind ?? 'table'
  const setSource = (patch: Partial<SourceDef>) => x && set({ ...x, source: { ...x.source, ...patch } })
  // an API source: the API connectors that have an endpoint giving rows, the one picked, its endpoint and parameters
  const apiConns = apiSources(connectors)
  const apiConn = apiConns.find((c) => c.name === x?.source.connector) ?? null
  const endpoint = apiConn?.endpoints.find((e) => e.name === x?.source.endpoint) ?? null
  const params = x?.source.params ?? {}
  const paramLines = apiParamLines(endpoint, params)
  const each = x?.source.each ?? null
  const apiPanel = x && (
    <>
      <F label={t('interfaces.apiConnector')}><SearchSelect value={x.source.connector ?? ''} sort placeholder={t('interfaces.pickConnector')}
        options={apiConns.map((c) => ({ value: c.name, label: c.name, cells: [c.base_url ?? ''] }))}
        onChange={(v) => v && v !== x.source.connector && setSource({ connector: v, endpoint: '', params: {} })} /></F>
      <F label={t('interfaces.endpoint')}><SearchSelect value={x.source.endpoint ?? ''} disabled={!apiConn} placeholder={t('interfaces.pickEndpoint')} options={endpointOptions(apiConn)}
        onChange={(v) => v && setSource({ endpoint: v })} /></F>
      {!apiConns.length && <Cell $wide><Hint>{t('interfaces.noApiConnector')}</Hint></Cell>}
      {endpoint?.description && <Cell $wide><Hint>{endpoint.description}</Hint></Cell>}
      {endpoint && (
        <Cell $wide>
          <FieldLabel>{t('interfaces.params')}</FieldLabel>
          {paramLines.declared.length + paramLines.others.length === 0 ? <Hint>{t('interfaces.noParams')}</Hint> : (
            <Grid>
              {paramLines.declared.map((p) => (
                <Cell key={p.name}>
                  <FieldLabel>{p.label || p.name}{p.required ? ' *' : ''}</FieldLabel>
                  <ParamInput def={p} value={paramValue(params, p.name)} names={paramLines.declared.map((d) => d.name)} values={params} title={p.help ?? undefined}
                    onChange={(v) => setSource({ params: setParamValue(params, p.name, v) })} />
                  {(endpoint.limit_param ?? '').toLowerCase() === p.name.toLowerCase()
                    ? <Hint>{t(endpoint.page_param ? 'interfaces.pageSizeHint' : 'interfaces.limitHint')}</Hint>
                    : p.help ? <Hint>{p.help}</Hint> : null}
                </Cell>
              ))}
              {paramLines.others.map((name) => (
                <Cell key={`x-${name}`}>
                  <FieldLabel>{name}</FieldLabel>
                  <div style={{ display: 'flex', gap: 4 }}>
                    <Input value={params[name] ?? ''} onChange={(e) => setSource({ params: { ...params, [name]: e.target.value } })} />
                    <Button $size="sm" $variant="ghost" aria-label={t('common.delete')} onClick={() => setSource({ params: setParamValue(params, name, '') })}><X size={12} /></Button>
                  </div>
                  <Hint>{t('interfaces.paramUndeclared')}</Hint>
                </Cell>
              ))}
            </Grid>
          )}
          <Hint>{t('interfaces.paramsHint', { today: '{{TODAY}}', ago: '{{TODAY-7}}' })}</Hint>
        </Cell>
      )}
      <Cell $wide><Checkbox checked={!!each} label={t('interfaces.each')}
        onChange={(v) => setSource({ each: v ? { pool: pools.find((p) => p.name === 'default')?.name ?? pools[0]?.name ?? '', query: '' } : null })} /></Cell>
      {each && (
        <>
          <F label={t('interfaces.eachPool')}><SearchSelect value={each.pool} options={poolOpts} onChange={(v) => v && setSource({ each: { ...each, pool: v } })} /></F>
          <F label={t('interfaces.eachQuery')} wide>
            <Suspense fallback={<Centered />}><SqlEditor value={each.query} rows={6} onChange={(v) => setSource({ each: { ...each, query: v } })} /></Suspense>
          </F>
          <Cell $wide><Hint>{t('interfaces.eachHint')}</Hint></Cell>
        </>
      )}
    </>
  )
  // a table read through one of the source pool's database links: the table picked as any other, its link beside
  const sourcePool = pools.find((p) => p.name === x?.source.pool) ?? null
  // shown only when the source pool has database links (Pools → DB Links), or the table already names one
  const linkField = (value: string, onChange: (v: string) => void) => {
    const { table, link } = splitLink(value)
    const opts = dblinkOptions(sourcePool?.dblinks)
    if (!opts.length && !link) return null
    return (
      <F label={t('interfaces.dblink')}>
        <SearchSelect value={link} clearable allowCustom placeholder={t('interfaces.noDblink')} options={opts} title={t('interfaces.dblinkTitle')}
          cellColumns={[{ label: t('interfaces.dblinkTo') }]} onChange={(v) => onChange(withLink(table, v))} />
      </F>
    )
  }
  // the values a run puts in a condition or a query, offered by the { } button beside it
  const dateTokens = [
    { name: 'TODAY', label: t('interfaces.tokens.today') }, { name: 'TODAY-7', label: t('interfaces.tokens.ago') },
    { name: 'TODAY+1', label: t('interfaces.tokens.ahead') }, { name: 'SINCE', label: t('interfaces.tokens.since') },
  ]
  // …and, for a connector on several pools, the environment of the run
  const envTokens = envConns.map((c) => ({ name: `#ENVIRONMENT.${c.name}#`, label: t('interfaces.tokens.environment', { connector: c.name }) }))
  const tokens = [...dateTokens, ...envTokens]
  const curly = (n: string) => (n.startsWith('#') ? n : `{{${n}}}`)
  // full or delta: the column that says when a row changed, its kind, its time, the overlap; the watermark kept
  const reads: Load = x?.load ?? 'full'
  const delta: DeltaDef = x?.delta ?? {}
  const setDelta = (patch: Partial<DeltaDef>) => x && set({ ...x, delta: { ...delta, ...patch } })
  const mark = sel ? marks[markKey(sel)] : undefined
  const colOpts: SearchSelectOption[] = sourceColumns.map((c) => ({ value: c, label: c }))
  const loadPanel = x && (
    <>
      <F label={t('interfaces.load')}><SearchSelect value={reads} options={(['full', 'delta'] as Load[]).map((v) => ({ value: v, label: t(`interfaces.loads.${v}`) }))}
        onChange={(v) => v && set(setLoad(x, v as Load))} /></F>
      {reads === 'delta' && kind !== 'api' && (
        <>
          <F label={t('interfaces.deltaColumn')}><SearchSelect value={delta.column ?? ''} allowCustom clearable sort placeholder={t('interfaces.deltaColumnPick')} options={colOpts}
            onChange={(v) => setDelta({ column: v || null })} /></F>
          <F label={t('interfaces.deltaKind')}><SearchSelect value={delta.kind ?? 'date'} options={DELTA_KINDS.map((k) => ({ value: k, label: t(`interfaces.deltaKinds.${k}`) }))}
            onChange={(v) => v && setDelta({ kind: v as DeltaKind, ...(v === 'timestamp' ? { time_column: null } : {}) })} /></F>
          {(delta.kind ?? 'date') !== 'timestamp' && (
            <F label={t('interfaces.deltaTime')}><SearchSelect value={delta.time_column ?? ''} allowCustom clearable sort placeholder={t('interfaces.deltaTimeNone')} options={colOpts}
              onChange={(v) => setDelta({ time_column: v || null })} /></F>
          )}
        </>
      )}
      {reads === 'delta' && (
        <F label={t('interfaces.overlap')}><Input type="number" min={0} value={delta.overlap_minutes ?? ''} placeholder="0" title={t('interfaces.overlapHint')}
          onChange={(e) => setDelta({ overlap_minutes: e.target.value ? Number(e.target.value) : null })} /></F>
      )}
      {reads === 'delta' && (
        <Cell $wide>
          <Hint>{kind === 'api' ? t('interfaces.deltaApiHint', { since: '{{SINCE}}' }) : t('interfaces.deltaHint', { since: '{{SINCE}}' })}</Hint>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', marginTop: 6 }} data-iface-mark>
            <span style={{ fontSize: fontSize.sm, color: colors.text.secondary }}>
              {mark ? t('interfaces.mark', { at: mark.mark, load: t(`interfaces.loads.${mark.load}`), count: mark.read ?? 0, read: new Intl.NumberFormat(i18n.language).format(mark.read ?? 0) })
                : t('interfaces.noMark')}
            </span>
            <Button $size="sm" $variant="ghost" disabled={busy || dirty || problems.length > 0} title={t('interfaces.runFullHint')} onClick={() => void doRun(true)} data-iface-run-full>
              <RotateCcw size={13} /> {t('interfaces.runFull')}</Button>
          </div>
        </Cell>
      )}
    </>
  )
  const filterField = x && (
    <F label={t('interfaces.filter')} wide>
      <WithTokens>
        <Input ref={filterRef} value={x.source.filter ?? ''} placeholder="t.ABAT1 = 'C'" onChange={(e) => setSource({ filter: e.target.value })} />
        <PlaceholderPicker options={tokens} wrap={curly} value={x.source.filter ?? ''} targetRef={filterRef} onChange={(v) => setSource({ filter: v })} />
      </WithTokens>
    </F>
  )
  const sourcePanel = x && (
    <Stack>
      <Part>
        <PartTitle>{t('interfaces.partRead')}</PartTitle>
        <Four>
          <F label={t('interfaces.kind')}><SearchSelect value={kind}
            options={[{ value: 'table', label: t('interfaces.kindTable') }, { value: 'query', label: t('interfaces.kindQuery') }, { value: 'api', label: t('interfaces.kindApi') }]}
            onChange={(v) => v && setSource({ kind: v as SourceKind })} /></F>
          {kind !== 'api' && <F label={t('interfaces.pool')}><SearchSelect value={x.source.pool} options={poolOpts} onChange={(v) => v && setSource({ pool: v })} /></F>}
          {kind === 'table' && (
            <>
              <TablePicker pool={x.source.pool} value={splitLink(x.source.table).table} Field={F}
                onChange={(v) => set({ ...x, source: { ...x.source, table: withLink(v, splitLink(x.source.table).link) } })} />
              {linkField(x.source.table ?? '', (v) => setSource({ table: v }))}
            </>
          )}
          {kind === 'api' && apiPanel}
        </Four>
        {kind === 'query' && (
          <F label={t('interfaces.query')} wide>
            <WithTokens>
              <Textarea ref={queryRef} rows={8} value={x.source.query ?? ''} placeholder="SELECT …" onChange={(e) => setSource({ query: e.target.value })} style={{ fontFamily: fonts.mono }} />
              <PlaceholderPicker options={tokens} wrap={curly} value={x.source.query ?? ''} targetRef={queryRef} onChange={(v) => setSource({ query: v })} />
            </WithTokens>
          </F>
        )}
      </Part>
      {kind === 'table' && (
        <Part>
          <div><Button $size="sm" $variant="ghost" onClick={() => { const joins: JoinDef[] = [...(x.source.joins ?? []), { table: '', alias: `j${(x.source.joins ?? []).length + 1}`, type: 'inner', on: [''] }]; set({ ...x, source: { ...x.source, joins } }); setNode(`join:${joins.length - 1}`) }}>
            <GitMerge size={13} /> {t('interfaces.addJoin')}</Button></div>
        </Part>
      )}
      <Part>
        <PartTitle>{t('interfaces.partRows')}</PartTitle>
        <Four>
          {kind === 'table' && filterField}
          {loadPanel}
        </Four>
      </Part>
    </Stack>
  )
  // the COLUMNS step (a table source): the table's columns and those read, in two lists
  const readTables = x ? [{ alias: 't', table: x.source.table ?? '' }, ...(x.source.joins ?? []).filter((j) => j.alias && j.table).map((j) => ({ alias: j.alias, table: j.table }))] : []
  const columnsPanel = x && kind === 'table' && (
    <ColumnsRead pool={x.source.pool} app={x.app} columns={x.source.columns} tables={readTables} onChange={(columns) => setSource({ columns })} />
  )
  const plainRead = (x?.source.columns ?? []).filter((c) => /^\s*(?:[A-Za-z_][\w$#]*\.)?[A-Za-z_][\w$#]*\s*$/.test(c)).length
  const exprRead = (x?.source.columns ?? []).length - plainRead
  const joinPanel = (i: number) => {
    const j = x?.source.joins?.[i]
    if (!x || !j) return null
    const setJoin = (patch: Partial<JoinDef>) => set({ ...x, source: { ...x.source, joins: (x.source.joins ?? []).map((y, k) => (k === i ? { ...y, ...patch } : y)) } })
    return (
      <Grid>
        <TablePicker pool={x.source.pool} value={splitLink(j.table).table} Field={F} onChange={(v) => setJoin({ table: withLink(v, splitLink(j.table).link) })} />
        {linkField(j.table, (v) => setJoin({ table: v }))}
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
  const missing: Missing = x?.target.missing ?? 'keep'
  const targetPanel = x && (
    <Grid>
      <F label={t('interfaces.pool')}><SearchSelect value={x.target.pool} options={poolOpts} onChange={(v) => v && set({ ...x, target: { ...x.target, pool: v } })} /></F>
      <TablePicker pool={x.target.pool} value={x.target.table} Field={F} onChange={(v) => set({ ...x, target: { ...x.target, table: v, create: true } })}
        newTable={kind === 'query' ? '' : kind === 'api' ? (x.source.endpoint ?? '').toLowerCase() : splitTable(x.source.table ?? '').name.toLowerCase()} />
      <F label={t('interfaces.mode')}><SearchSelect value={x.target.mode ?? 'append'} options={modesFor(x.load).map((m: Mode) => ({ value: m, label: t(`interfaces.modes.${m}`) }))}
        onChange={(v) => v && set({ ...x, target: { ...x.target, mode: v as Mode, ...(v === 'merge' ? {} : { missing: undefined, missing_column: undefined, missing_kind: undefined, missing_where: undefined }) } })} /></F>
      <F label={t('interfaces.keys')}><SearchSelectMulti value={x.target.keys ?? []} allowCustom placeholder={t('interfaces.keysHint')}
        options={keyChoices(mapping, targetCols, sourceColumns).map((c) => ({ value: c, label: c }))}
        onChange={(keys) => set({ ...x, target: { ...x.target, keys } })} /></F>
      <F label={t('interfaces.batchSize')}><Input type="number" min={10} max={50000} value={x.batch_size ?? ''} placeholder="1000" title={t('interfaces.batchSizeHint')}
        onChange={(e) => set({ ...x, batch_size: e.target.value ? Number(e.target.value) : undefined })} /></F>
      {x.target.mode === 'recreate'
        ? <Cell $wide><Banner $tone="warning">{t('interfaces.recreateHint')}</Banner></Cell>
        : <Cell $wide><Checkbox checked={!!x.target.create} onChange={(v) => set({ ...x, target: { ...x.target, create: v } })} label={t('interfaces.create')} /></Cell>}
      {missingApplies(x) && (
        <>
          {/* what becomes of the target's rows the source no longer gives: kept, deleted, or flagged in a column */}
          <F label={t('interfaces.missing')}><SearchSelect value={missing} options={MISSING.map((m) => ({ value: m, label: t(`interfaces.missingChoice.${m}`) }))} data-iface-missing
            onChange={(v) => v && set({ ...x, target: { ...x.target, missing: v === 'keep' ? undefined : v as Missing, ...(v === 'flag' ? {} : { missing_column: undefined, missing_kind: undefined }), ...(v === 'keep' ? { missing_where: undefined } : {}) } })} /></F>
          {missing === 'flag' && (
            <F label={t('interfaces.missingColumn')}><SearchSelect value={x.target.missing_column ?? ''} allowCustom clearable sort placeholder="deleted_at"
              options={(targetCols ?? []).map((c) => ({ value: c, label: c }))} onChange={(v) => set({ ...x, target: { ...x.target, missing_column: v || null } })} /></F>
          )}
          {missing === 'flag' && (
            <F label={t('interfaces.missingKind')}><SearchSelect value={x.target.missing_kind ?? 'datetime'} data-iface-missing-kind
              options={(['datetime', 'jdedate'] as const).map((k) => ({ value: k, label: t(`interfaces.missingKinds.${k}`) }))}
              onChange={(v) => v && set({ ...x, target: { ...x.target, missing_kind: v === 'jdedate' ? 'jdedate' : undefined } })} /></F>
          )}
          {missing !== 'keep' && (
            <Cell $wide><F label={t('interfaces.missingWhere')}><Input value={x.target.missing_where ?? ''} placeholder="origin = 'jde'" data-iface-missing-where
              title={t('interfaces.missingWhereHint')} onChange={(e) => set({ ...x, target: { ...x.target, missing_where: e.target.value || null } })} /></F></Cell>
          )}
          <Cell $wide>
            <Hint>{t(`interfaces.missingHint.${missing}`)}</Hint>
            {missing !== 'keep' && (x.load ?? 'full') === 'delta' && <Hint>{t('interfaces.missingDelta')}</Hint>}
          </Cell>
        </>
      )}
      <Cell $wide><Hint>{targetCols === null ? '' : targetCols.length ? t('interfaces.targetColumns', { columns: targetCols.join(', ') }) : t('interfaces.targetMissing')}</Hint></Cell>
    </Grid>
  )

  return (
    <Split>
      <HeaderActions>
        {dirty && <span style={{ color: colors.text.muted, fontSize: fontSize.sm }}>{t('settings.unsaved')}</span>}
        <Button $variant="ghost" $size="sm" onClick={() => { setAll(JSON.parse(original || '{}')); setStatus(null) }} disabled={busy || !dirty}><Undo2 size={13} /> {t('common.discard')}</Button>
        <Button $variant="primary" $size="sm" onClick={() => void save()} disabled={busy || !dirty} data-iface-save><Save size={13} /> {t('common.save')}</Button>
      </HeaderActions>
      <List>
        {/* the application first, as the Studio; then a search over the interfaces of it */}
        <div><FieldLabel>{t('interfaces.app')}</FieldLabel>
          <SearchSelect value={appSel ?? ''} options={apps.map((a) => ({ value: a, label: a || t('interfaces.noApp') }))} placeholder={t('interfaces.app')} data-iface-app
            onChange={(v) => { const a = v ?? ''; setAppSel(a); setQuery(''); if ((x?.app ?? '') !== a) setSel(interfaceList(all, a, '')[0]?.[0] ?? null) }} /></div>
        <div style={{ position: 'relative' }}>
          <Search size={13} style={{ position: 'absolute', left: 9, top: '50%', transform: 'translateY(-50%)', color: colors.text.muted }} />
          <Input value={query} placeholder={t('interfaces.find')} style={{ paddingLeft: 28 }} onChange={(e) => setQuery(e.target.value)} data-iface-find />
        </div>
        {Object.keys(all).length > 0 && <Group>{t('interfaces.count', { count: listed.length })}</Group>}
        <Lines>
          {Object.keys(all).length === 0 ? <Hint>{t('interfaces.none')}</Hint> : listed.length === 0 ? <Hint>{t('interfaces.noneHere')}</Hint> : listed.map(([id, v]) => (
            <Line key={id} $on={id === sel} onClick={() => setSel(id)} data-iface={id}>
              <span className="n">{v.label || id}</span>
              <span className="w">{sourceLine(v.source)} → {v.target.pool}.{v.target.table} · {t(`interfaces.modes.${v.target.mode ?? 'append'}`)}</span>
            </Line>
          ))}
        </Lines>
        <div><Button $variant="ghost" $size="sm" onClick={() => void add()} disabled={busy} data-iface-new><Plus size={13} /> {t('interfaces.new')}</Button></div>
      </List>
      <Side>
        {!x ? <Hint>{t('interfaces.pick')}</Hint> : (
          <>
            <div style={{ display: 'flex', gap: 10, alignItems: 'flex-end', flexWrap: 'wrap' }}>
              <div style={{ flex: 1, minWidth: 220 }}><FieldLabel>{t('interfaces.label')}</FieldLabel><Input value={x.label ?? ''} onChange={(e) => set({ ...x, label: e.target.value })} /></div>
              <div style={{ flex: 2, minWidth: 260 }}><FieldLabel>{t('interfaces.description')}</FieldLabel><Input value={x.description ?? ''} onChange={(e) => set({ ...x, description: e.target.value })} /></div>
              <div style={{ width: 180 }}><FieldLabel>{t('interfaces.app')}</FieldLabel>
                <SearchSelect value={x.app ?? ''} allowCustom clearable sort placeholder={t('interfaces.noApp')} options={appOpts} onChange={(v) => { set({ ...x, app: v || null }); setAppSel(v || '') }} /></div>
              <div style={{ paddingBottom: 8 }} title={t('interfaces.overrideHint')}>
                <Checkbox checked={!!x.override} label={t('interfaces.override')} onChange={(v) => set({ ...x, override: v || undefined })} data-iface-override /></div>
              {envOpts.length > 0 && (
                <div style={{ width: 180 }} title={t('interfaces.environmentHint')}><FieldLabel>{t('interfaces.environment')}</FieldLabel>
                  <SearchSelect value={runEnv} options={envOpts} anyLabel={t('interfaces.envOwn')} placeholder={t('interfaces.envOwn')} onChange={(v) => setEnv(v)} data-iface-env /></div>
              )}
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
                {kind === 'api' && each && (
                  <Box $on={node === 'source'} $tone="blue" onClick={() => setNode('source')} data-iface-node="each">
                    <div className="h"><Repeat size={12} /> {t('interfaces.eachShort')}</div>
                    <div className="t">{each.query.trim().split('\n')[0] || '—'}</div>
                    <div className="m">{each.pool}</div>
                  </Box>
                )}
                <Box $on={node === 'source'} $tone="blue" onClick={() => setNode('source')} data-iface-node="source"
                  title={kind === 'api' ? `${x.source.connector ?? ''} · ${x.source.endpoint ?? ''}` : `${x.source.pool} · ${kind === 'query' ? t('interfaces.kindQuery') : x.source.table ?? ''}${x.source.filter ? ` · ${x.source.filter}` : ''}`}>
                  {kind === 'api' ? (
                    <>
                      <div className="h"><Globe size={12} /> {t('interfaces.sourceApi')}</div>
                      <div className="t">{endpoint?.label || x.source.endpoint || '—'}</div>
                      <div className="m">{x.source.connector || '—'}{Object.keys(params).length ? ` · ${Object.entries(params).map(([k, v]) => `${k}=${v}`).join(', ')}` : ''}</div>
                    </>
                  ) : (
                    <>
                      <div className="h"><Database size={12} /> {t('interfaces.source')}</div>
                      <div className="t">{kind === 'query' ? t('interfaces.kindQuery') : (x.source.table || '—')}</div>
                      <div className="m">{x.source.pool}{reads === 'delta' ? ` · ${t('interfaces.loads.delta')}` : ''}{x.source.filter ? ` · ${x.source.filter}` : ''}</div>
                    </>
                  )}
                </Box>
                {(kind === 'table' ? x.source.joins ?? [] : []).map((j, i) => (
                  <Box key={i} $on={node === `join:${i}`} $tone="blue" onClick={() => setNode(`join:${i}`)} data-iface-node={`join:${i}`} title={`${j.table} ${j.alias} · ${j.on.join(' AND ')}`}>
                    <div className="h"><GitMerge size={12} /> {t(j.type === 'left' ? 'interfaces.left' : 'interfaces.inner')}</div>
                    <div className="t">{j.table || '—'} <span style={{ color: colors.text.muted, fontWeight: 400 }}>{j.alias}</span></div>
                    <div className="m">{j.on.join(' AND ')}</div>
                  </Box>
                ))}
              </Stack>
              <Arrow><ArrowRight size={20} /></Arrow>
              {kind === 'table' && (
                <>
                  <Box $on={node === 'columns'} $tone="blue" onClick={() => setNode('columns')} data-iface-node="columns">
                    <div className="h"><Columns3 size={12} /> {t('interfaces.columnsBox')}</div>
                    <div className="t">{plainRead ? t('interfaces.columnsN', { count: plainRead }) : t('interfaces.columnsAll')}</div>
                    <div className="m">{exprRead ? t('interfaces.exprN', { count: exprRead }) : '\u00a0'}</div>
                  </Box>
                  <Arrow><ArrowRight size={20} /></Arrow>
                </>
              )}
              <Box $on={node === 'transform'} $tone="purple" onClick={() => setNode('transform')} data-iface-node="transform">
                <div className="h"><Shuffle size={12} /> {t('interfaces.transform')}</div>
                <div className="t">{mapping.length ? t('interfaces.columnsCount', { count: mapping.length }) : t('interfaces.copy')}</div>
                <div className="m">{mapping.filter((m) => m.rule && m.rule !== 'none').length ? t('interfaces.rulesCount', { count: mapping.filter((m) => m.rule && m.rule !== 'none').length }) : ''}</div>
              </Box>
              <Arrow><ArrowRight size={20} /></Arrow>
              <Box $on={node === 'target'} $tone="green" onClick={() => setNode('target')} data-iface-node="target"
                title={`${x.target.pool} · ${x.target.table} · ${t(`interfaces.modes.${x.target.mode ?? 'append'}`)}${missing !== 'keep' && x.target.mode === 'merge' ? ` · ${t(`interfaces.missingShort.${missing}`)}` : ''}`}>
                <div className="h"><Table2 size={12} /> {t('interfaces.target')}</div>
                <div className="t">{x.target.table || '—'}</div>
                <div className="m">{x.target.pool} · {t(`interfaces.modes.${x.target.mode ?? 'append'}`)}{missing !== 'keep' && x.target.mode === 'merge' ? ` · ${t(`interfaces.missingShort.${missing}`)}` : ''}</div>
              </Box>
            </Canvas>
            <Body>
            {node === 'source' && sourcePanel}
            {node.startsWith('join:') && joinPanel(Number(node.slice(5)))}
            {node === 'columns' && (columnsPanel || sourcePanel)}
            {node === 'transform' && transformPanel}
            {node === 'target' && targetPanel}
            {problems.length > 0 && <Banner $tone="warning">{problems.map((p) => t(p)).join(' · ')}</Banner>}
            {error && <Banner $tone="error">{error}</Banner>}
            {status && <Banner $tone={status.tone}>{status.text}</Banner>}
            {preview && (
              <Stack data-iface-result>
                <FieldLabel>{t('interfaces.previewOf', { n: preview.rows.length })}{preview.calls != null ? ` · ${t('interfaces.previewCalls', { count: preview.calls })}` : ''}</FieldLabel>
                <Pre>{preview.sql}</Pre>
                {!!preview.binds && Object.keys(preview.binds).length > 0 && (
                  <Hint>{t('interfaces.previewBinds', { binds: Object.entries(preview.binds).map(([k, v]) => `:${k} = ${String(v)}`).join(', ') })}</Hint>
                )}
                {(x.load ?? 'full') === 'delta' && <Hint>{preview.since ? t('interfaces.previewSince', { since: preview.since }) : t('interfaces.previewEverything')}</Hint>}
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
