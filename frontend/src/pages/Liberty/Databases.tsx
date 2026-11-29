// Liberty Next → Operate → Databases: every PostgreSQL database the pools point at, as PostgreSQL sees it now —
// size and growth, largest tables, autovacuum, connections — what a rule says of it, and the jobs of the last days.
// GET /admin/databases (liberty/databases.py); the growth comes from the built-in job liberty-databases-snapshot.
// It was the nomaflow application's page "Liberty databases". Logic in services/databases.ts, tested.
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Activity, Database, Download, Table as TableIcon, Trash2 } from 'lucide-react'
import { api, apiDownload } from '../../api/client'
import { Banner, Button, Card, Centered, HeaderActions, ViewCards, useModals } from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'
import {
  bytes, count, DB_TABS, findingsFor, findingValues, moment, oneDecimal, warningsIn, type DbTab, type Finding,
} from '../../services/databases'

/* eslint-disable @typescript-eslint/no-explicit-any */
const TAB_KEY = 'liberty.databases.tab'
const GROWTH_DAYS = 30
const HISTORY_DAYS = 90
const TAB_ICON = { overview: Database, tables: TableIcon, jobs: Activity }
const TAB_TONE: Record<DbTab, keyof typeof colors> = { overview: 'blue', tables: 'green', jobs: 'purple' }

const Wrap = styled.div`display: flex; flex-direction: column; gap: 12px; min-height: 0; padding-bottom: 8px; & > * { flex-shrink: 0; }`
const Box = styled(Card)`padding: 0; overflow: hidden; display: flex; flex-direction: column;`
const Head = styled.div`
  display: flex; align-items: center; gap: 10px; padding: 8px 14px; border-bottom: 1px solid ${colors.border}; background: ${colors.bg.input}; font-family: ${fonts.sans};
  & .t { font-size: ${fontSize.sm}; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: ${colors.text.primary}; }
  & .n { flex: 1; font-size: ${fontSize.sm}; color: ${colors.text.muted}; }`
const Body = styled.div`padding: 12px 14px; display: flex; flex-direction: column; gap: 10px; min-width: 0; overflow-x: auto;`
const Stats = styled.div`display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px;`
const Stat = styled.div<{ $tone: keyof typeof colors }>`
  padding: 10px 12px; border-radius: ${radius.lg}; border: 1px solid ${colors.border}; background: ${colors.bg.modal}; font-family: ${fonts.sans};
  & .v { font-size: 1.5rem; font-weight: 700; color: ${(p) => (colors[p.$tone] as { main: string }).main}; font-variant-numeric: tabular-nums; }
  & .l { font-size: ${fontSize.micro}; color: ${colors.text.muted}; text-transform: uppercase; letter-spacing: 0.05em; }`
const FindingLine = styled.div<{ $level: string }>`
  display: flex; gap: 8px; align-items: baseline; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.primary};
  & .dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; transform: translateY(-1px);
    background: ${(p) => (p.$level === 'warn' ? colors.orange.main : p.$level === 'ok' ? colors.green.main : colors.blue.main)}; }
  & .s { color: ${colors.text.muted}; font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.05em; flex-shrink: 0; min-width: 110px; }`
const Table = styled.table`
  width: 100%; border-collapse: collapse; font-size: ${fontSize.sm}; font-family: ${fonts.sans};
  & th { text-align: left; padding: 5px 8px; font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.05em; color: ${colors.text.muted}; border-bottom: 1px solid ${colors.border}; white-space: nowrap; }
  & td { padding: 5px 8px; border-bottom: 1px solid ${colors.border}; color: ${colors.text.primary}; vertical-align: middle; }
  & .num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; } & .mono { font-family: ${fonts.mono}; } & .muted { color: ${colors.text.muted}; }
  & .warn { color: ${colors.orange.main}; font-weight: 600; }`
const Line = styled.div`font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.secondary};`

/** The size over the snapshots, as a line. */
function Spark({ points }: { points: number[] }) {
  if (points.length < 2) return null
  const w = 120, h = 24, lo = Math.min(...points), hi = Math.max(...points), span = hi - lo || 1
  const path = points.map((p, i) => `${(i * w) / (points.length - 1)},${h - 2 - ((p - lo) / span) * (h - 4)}`).join(' ')
  return <svg width={w} height={h} role="img"><polyline points={path} fill="none" stroke={colors.blue.main} strokeWidth={1.5} /></svg>
}

// PostgreSQL's own databases: never offered to drop (the server refuses them too — provision.py MAINTENANCE)
const SERVER_DATABASES = ['postgres', 'template0', 'template1']

export default function Databases() {
  const { t, i18n } = useTranslation()
  const lang = i18n.language
  const [nonce, setNonce] = useState(0)
  const [state, setState] = useState<{ busy: boolean; data: any; error: string | null }>({ busy: true, data: null, error: null })
  const [backup, setBackup] = useState<{ running: string | null; error: string | null }>({ running: null, error: null })
  const takeBackup = (pool: string, database: string) => {
    setBackup({ running: pool, error: null })
    apiDownload(`/admin/databases/${encodeURIComponent(pool)}/backup`, `${database}.dump`)
      .then(() => setBackup({ running: null, error: null }))
      .catch((e) => setBackup({ running: null, error: e?.message ?? String(e) }))
  }
  // a database dropped: its name typed in the dialog; Liberty's own (`framework`) never offered — the server refuses them too
  const modals = useModals()
  const [dropped, setDropped] = useState<{ tone: 'ok' | 'warning'; text: string } | null>(null)
  const dropDatabase = async (pool: string, database: string, pools: string[]) => {
    const typed = await modals.prompt({
      title: t('databases.dropTitle', { database }),
      message: t('databases.dropMessage', { database, pools: pools.join(', '), count: pools.length }),
      placeholder: database, submitLabel: t('databases.drop'),
      validate: (v) => (v.trim() === database ? null : t('databases.dropType', { database })),
    })
    if (typed == null) return
    try {
      const r = await api.post<{ steps: string[]; pools: string[] }>(`/admin/databases/${encodeURIComponent(pool)}/drop`, { confirm: typed.trim() })
      setDropped({ tone: 'ok', text: t('databases.dropped', { database, pools: (r.pools ?? []).join(', '), count: (r.pools ?? []).length }) })
      setNonce((x) => x + 1)
    } catch (e: any) {
      setDropped({ tone: 'warning', text: e?.message ?? String(e) })
    }
  }
  const [tab, setTab] = useState<DbTab>(() => {
    try { const x = localStorage.getItem(TAB_KEY) as DbTab | null; return x && DB_TABS.includes(x) ? x : 'overview' } catch { return 'overview' }
  })
  const pick = (x: DbTab) => { setTab(x); try { localStorage.setItem(TAB_KEY, x) } catch { /* the choice is just not remembered */ } }
  useEffect(() => {
    let live = true
    setState((s) => ({ ...s, busy: true, error: null }))
    api.get<any>(`/admin/databases?history_days=${HISTORY_DAYS}`)
      .then((data) => { if (live) setState({ busy: false, data, error: null }) })
      .catch((e) => { if (live) setState({ busy: false, data: null, error: e?.message ?? String(e) }) })
    return () => { live = false }
  }, [nonce])

  const d = state.data
  const f = d?.figures ?? {}
  const dbs: any[] = d?.databases ?? []
  const jobs = d?.jobs
  const all: Finding[] = d?.findings ?? []
  const n = (v: unknown) => count(v, lang)
  const size = (v: number | null | undefined) => bytes(v, lang)
  const tabItems = DB_TABS.map((x) => {
    const Icon = TAB_ICON[x]
    const warns = warningsIn(all, x)
    return {
      id: x, label: t(`databases.tabs.${x}`), icon: <Icon size={15} />, color: (colors[TAB_TONE[x]] as { main: string }).main,
      desc: t(`databases.tabsDesc.${x}`, { d: jobs?.days ?? 30 }) + (warns ? ` · ${t('databases.toReview', { n: warns })}` : ''),
    }
  })
  const on = (x: DbTab) => (tab === x ? undefined : { display: 'none' })
  const findingList = (x: DbTab) => {
    const list = findingsFor(all, x)
    return (
      <Box data-dbs-findings={x}>
        <Head><span className="t">{t('databases.findings')}</span><span className="n" /></Head>
        <Body>
          {list.length === 0 && <Line>{t('databases.noFinding')}</Line>}
          {list.map((q, i) => (
            <FindingLine key={i} $level={q.level} data-dbs-finding={q.code}>
              <span className="dot" /><span className="s">{t(`databases.areas.${q.area}`)}</span>
              <span>{t(`databases.f.${q.code}`, findingValues(q, lang))}</span>
            </FindingLine>
          ))}
        </Body>
      </Box>
    )
  }

  return (
    <Wrap>
      <HeaderActions>
        <Button $size="sm" $variant="ghost" disabled={state.busy} data-dbs-refresh onClick={() => setNonce((x) => x + 1)}>{t('databases.refresh')}</Button>
      </HeaderActions>
      <Line>{t('databases.description')}</Line>
      {state.error && <Banner $tone="error">{state.error}</Banner>}
      {backup.error && <Banner $tone="warning">{backup.error}</Banner>}
      {dropped && <Banner $tone={dropped.tone}>{dropped.text}</Banner>}
      {!d && !state.error && <Centered />}
      {d && (
        <>
          <div data-dbs-tabs={tab}><ViewCards compact value={tab} onChange={pick} items={tabItems} /></div>
          <Stats data-dbs-figures style={on('overview')}>
            <Stat $tone={f.read < f.databases ? 'orange' : 'green'}><div className="v">{f.read} / {f.databases}</div><div className="l">{t('databases.fig.databases')}</div></Stat>
            <Stat $tone="blue"><div className="v">{size(f.size_bytes)}</div><div className="l">{t('databases.fig.size')}</div></Stat>
            <Stat $tone="blue"><div className="v">{n(f.tables)}</div><div className="l">{t('databases.fig.tables')}</div></Stat>
            <Stat $tone={f.max_connections && f.connections >= 0.8 * f.max_connections ? 'orange' : 'purple'}>
              <div className="v">{n(f.connections)} / {n(f.max_connections)}</div><div className="l">{t('databases.fig.connections')}</div></Stat>
            <Stat $tone="green"><div className="v">{n(f.snapshots)}</div><div className="l">{t('databases.fig.snapshots')}</div></Stat>
          </Stats>
          <div style={on('overview')}>{findingList('overview')}</div>
          <Box data-dbs-area="databases" style={on('overview')}>
            <Head><span className="t">{t('databases.areas.databases')}</span><span className="n">{t('databases.auto')}</span></Head>
            <Body><Table>
              <thead><tr><th>{t('databases.database')}</th><th>{t('databases.pools')}</th><th className="num">{t('databases.size')}</th>
                <th className="num">{t('databases.growth', { d: GROWTH_DAYS })}</th><th>{t('databases.history', { d: HISTORY_DAYS })}</th>
                <th className="num">{t('databases.deadRows')}</th><th className="num">{t('databases.connections')}</th><th className="num">{t('databases.cache')}</th>
                <th>{t('databases.version')}</th><th /></tr></thead>
              <tbody>{dbs.map((x) => {
                const r = x.reading ?? {}
                const g = x.growth
                const points = (x.history ?? []).map((p: any) => p.size_bytes).filter((v: any) => typeof v === 'number')
                return (
                  <tr key={x.key} data-dbs-db={x.database}>
                    <td className="mono">{x.database}</td><td className="muted">{(x.pools ?? []).join(', ')}</td>
                    {x.error ? <td colSpan={8} className="warn">{x.error}</td> : (
                      <>
                        <td className="num">{size(r.size_bytes)}</td>
                        <td className={`num${g && g.share >= 0.5 ? ' warn' : ' muted'}`}>{g ? `${g.share >= 0 ? '+' : ''}${n(Math.round(100 * g.share))} %` : '—'}
                          {g && g.days < GROWTH_DAYS && <div className="muted" style={{ fontSize: fontSize.micro }}>{t('databases.inDays', { d: g.days })}</div>}</td>
                        <td>{points.length > 1 ? <Spark points={points} /> : <span className="muted">{t('databases.noHistory')}</span>}</td>
                        <td className="num muted">{n(r.dead_rows)}</td><td className="num">{n(r.connections)}</td>
                        <td className="num muted">{r.cache_hit != null ? `${oneDecimal(100 * r.cache_hit, lang)} %` : ''}</td><td className="muted">{r.version}</td>
                        <td><Button $size="sm" $variant="ghost" disabled={!!backup.running} onClick={() => takeBackup(x.read_by, x.database)}
                          title={t('databases.backupHint')} data-dbs-backup={x.database}><Download size={13} /> {backup.running === x.read_by ? t('databases.backingUp') : t('databases.backup')}</Button>
                          {!x.framework && !SERVER_DATABASES.includes(x.database) && <Button $size="sm" $variant="ghost" onClick={() => dropDatabase(x.read_by, x.database, x.pools ?? [])}
                            title={t('databases.dropHint')} data-dbs-drop={x.database}><Trash2 size={13} /> {t('databases.drop')}</Button>}</td>
                      </>
                    )}
                  </tr>
                )
              })}</tbody>
            </Table></Body>
          </Box>
          <div style={on('tables')}>{findingList('tables')}</div>
          {dbs.filter((x) => x.reading).map((x) => (
            <Box key={x.key} data-dbs-tables={x.database} style={on('tables')}>
              <Head><span className="t">{x.database}</span><span className="n">{size(x.reading.size_bytes)} · {n(x.reading.tables)} {t('databases.fig.tables')}</span></Head>
              <Body><Table>
                <thead><tr><th>{t('databases.table')}</th><th className="num">{t('databases.size')}</th><th className="num">{t('databases.live')}</th>
                  <th className="num">{t('databases.dead')}</th><th className="num">{t('databases.changed')}</th><th>{t('databases.lastVacuum')}</th><th>{t('databases.lastAnalyze')}</th></tr></thead>
                <tbody>{(x.reading.largest ?? []).map((r: any) => (
                  <tr key={`${r.schema}.${r.name}`}>
                    <td className="mono">{r.schema === 'public' ? r.name : `${r.schema}.${r.name}`}</td><td className="num">{size(r.size_bytes)}</td><td className="num">{n(r.live_rows)}</td>
                    <td className={`num${r.dead_rows >= 10000 && r.dead_rows > 0.2 * Math.max(r.live_rows, 1) ? ' warn' : ' muted'}`}>{n(r.dead_rows)}</td>
                    <td className="num muted">{n(r.changed_since_analyze)}</td><td className="muted">{moment(r.last_vacuum)}</td><td className="muted">{moment(r.last_analyze)}</td>
                  </tr>
                ))}</tbody>
              </Table></Body>
            </Box>
          ))}
          <div style={on('jobs')}>{findingList('jobs')}</div>
          <Box data-dbs-area="jobs" style={on('jobs')}>
            <Head><span className="t">{t('databases.states')}</span><span className="n">{jobs ? t('databases.tabsDesc.jobs', { d: jobs.days }) : ''}</span></Head>
            <Body>
              {!jobs && <Line>{t('databases.jobsNotRead')}</Line>}
              {jobs && jobs.runs === 0 && <Line>{t('databases.noJob')}</Line>}
              {jobs && jobs.runs > 0 && (
                <Stats>{Object.entries(jobs.by_state as Record<string, number>).sort(([a], [b]) => a.localeCompare(b)).map(([s, k]) => (
                  <Stat key={s} $tone={s === 'FAILED' || s === 'MISSED' ? 'orange' : s === 'SUCCEEDED' ? 'green' : 'blue'}>
                    <div className="v">{n(k)}</div><div className="l">{i18n.exists(`databases.state.${s}`) ? t(`databases.state.${s}`) : s.toLowerCase()}</div></Stat>
                ))}</Stats>
              )}
              {jobs && (jobs.failing ?? []).length > 0 && (
                <Table><thead><tr><th>{t('databases.job')}</th><th className="num">{t('databases.failed')}</th><th className="num">{t('databases.runs')}</th></tr></thead>
                  <tbody>{jobs.failing.map((j: any) => (
                    <tr key={j.job_id}><td title={j.job_id}>{(lang.startsWith('fr') ? j.label_fr : j.label) || j.job_id}</td>
                      <td className="num warn">{n(j.failed)}</td><td className="num">{n(j.runs)}</td></tr>
                  ))}</tbody></Table>
              )}
            </Body>
          </Box>
        </>
      )}
    </Wrap>
  )
}
