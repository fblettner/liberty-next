// Liberty Next → Operate → Databases: every PostgreSQL database the pools point at, as PostgreSQL sees it now —
// size and growth, largest tables, autovacuum, connections — what a rule says of it, and the jobs of the last days.
// GET /admin/databases (liberty/databases.py); the growth comes from the built-in job liberty-databases-snapshot.
// It was the nomaflow application's page "Liberty databases". Logic in services/databases.ts, tested.
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Activity, Database, Download, Table as TableIcon, Trash2 } from 'lucide-react'
import { api, apiDownload } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { Banner, Button, Centered, Finding, Findings, HeaderActions, Panel, SimpleTable, Stat, Stats, ViewCards, useModals } from '../../common'
import { colors, fontSize, fonts } from '../../theme'
import {
  bytes, count, DB_TABS, findingsFor, findingValues, moment, oneDecimal, warningsIn, type DbTab, type Finding as DbFinding,
} from '../../services/databases'

/* eslint-disable @typescript-eslint/no-explicit-any */
const TAB_KEY = 'liberty.databases.tab'
const GROWTH_DAYS = 30
const HISTORY_DAYS = 90
const TAB_ICON = { overview: Database, tables: TableIcon, jobs: Activity }
const TAB_TONE: Record<DbTab, keyof typeof colors> = { overview: 'blue', tables: 'green', jobs: 'purple' }

const Wrap = styled.div`display: flex; flex-direction: column; gap: 12px; min-height: 0; padding-bottom: 8px; & > * { flex-shrink: 0; }`
// the small tables: the shared one, a figure to look at in orange
const Table = styled(SimpleTable)`& td { vertical-align: middle; } & .warn { color: ${colors.orange.main}; font-weight: 600; }`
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
  const superuser = !!useAuth().user?.is_superuser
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
  const all: DbFinding[] = d?.findings ?? []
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
      <Panel data-dbs-findings={x} title={t('databases.findings')} wide>
        {list.length === 0 && <Line>{t('databases.noFinding')}</Line>}
        {list.length > 0 && (
          <Findings>
            {list.map((q, i) => (
              <Finding key={i} tone={q.level === 'warn' ? 'orange' : q.level === 'ok' ? 'green' : 'blue'} area={t(`databases.areas.${q.area}`)} data-dbs-finding={q.code}>
                {t(`databases.f.${q.code}`, findingValues(q, lang))}
              </Finding>
            ))}
          </Findings>
        )}
      </Panel>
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
            <Stat tone={f.read < f.databases ? 'orange' : 'green'} value={`${f.read} / ${f.databases}`} label={t('databases.fig.databases')} />
            <Stat tone="blue" value={size(f.size_bytes)} label={t('databases.fig.size')} />
            <Stat tone="blue" value={n(f.tables)} label={t('databases.fig.tables')} />
            <Stat tone={f.max_connections && f.connections >= 0.8 * f.max_connections ? 'orange' : 'purple'}
              value={`${n(f.connections)} / ${n(f.max_connections)}`} label={t('databases.fig.connections')} />
            <Stat tone="green" value={n(f.snapshots)} label={t('databases.fig.snapshots')} />
          </Stats>
          <div style={on('overview')}>{findingList('overview')}</div>
          <Panel data-dbs-area="databases" style={on('overview')} title={t('databases.areas.databases')} badge={t('databases.auto')} wide>
            <Table>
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
                        {/* a backup and a drop reach the server: a superuser's — a developer reads the list and the figures */}
                        <td>{superuser && <><Button $size="sm" $variant="ghost" disabled={!!backup.running} onClick={() => takeBackup(x.read_by, x.database)}
                          title={t('databases.backupHint')} data-dbs-backup={x.database}><Download size={13} /> {backup.running === x.read_by ? t('databases.backingUp') : t('databases.backup')}</Button>
                          {!x.framework && !SERVER_DATABASES.includes(x.database) && <Button $size="sm" $variant="ghost" onClick={() => dropDatabase(x.read_by, x.database, x.pools ?? [])}
                            title={t('databases.dropHint')} data-dbs-drop={x.database}><Trash2 size={13} /> {t('databases.drop')}</Button>}</>}</td>
                      </>
                    )}
                  </tr>
                )
              })}</tbody>
            </Table>
          </Panel>
          <div style={on('tables')}>{findingList('tables')}</div>
          {dbs.filter((x) => x.reading).map((x) => (
            <Panel key={x.key} data-dbs-tables={x.database} style={on('tables')} title={x.database} wide
              badge={`${size(x.reading.size_bytes)} · ${n(x.reading.tables)} ${t('databases.fig.tables')}`}>
              <Table>
                <thead><tr><th>{t('databases.table')}</th><th className="num">{t('databases.size')}</th><th className="num">{t('databases.live')}</th>
                  <th className="num">{t('databases.dead')}</th><th className="num">{t('databases.changed')}</th><th>{t('databases.lastVacuum')}</th><th>{t('databases.lastAnalyze')}</th></tr></thead>
                <tbody>{(x.reading.largest ?? []).map((r: any) => (
                  <tr key={`${r.schema}.${r.name}`}>
                    <td className="mono">{r.schema === 'public' ? r.name : `${r.schema}.${r.name}`}</td><td className="num">{size(r.size_bytes)}</td><td className="num">{n(r.live_rows)}</td>
                    <td className={`num${r.dead_rows >= 10000 && r.dead_rows > 0.2 * Math.max(r.live_rows, 1) ? ' warn' : ' muted'}`}>{n(r.dead_rows)}</td>
                    <td className="num muted">{n(r.changed_since_analyze)}</td><td className="muted">{moment(r.last_vacuum)}</td><td className="muted">{moment(r.last_analyze)}</td>
                  </tr>
                ))}</tbody>
              </Table>
            </Panel>
          ))}
          <div style={on('jobs')}>{findingList('jobs')}</div>
          <Panel data-dbs-area="jobs" style={on('jobs')} title={t('databases.states')} badge={jobs ? t('databases.tabsDesc.jobs', { d: jobs.days }) : undefined} wide>
              {!jobs && <Line>{t('databases.jobsNotRead')}</Line>}
              {jobs && jobs.runs === 0 && <Line>{t('databases.noJob')}</Line>}
              {jobs && jobs.runs > 0 && (
                <Stats>{Object.entries(jobs.by_state as Record<string, number>).sort(([a], [b]) => a.localeCompare(b)).map(([s, k]) => (
                  <Stat key={s} tone={s === 'FAILED' || s === 'MISSED' ? 'orange' : s === 'SUCCEEDED' ? 'green' : 'blue'} value={n(k)} label={i18n.exists(`databases.state.${s}`) ? t(`databases.state.${s}`) : s.toLowerCase()} />
                ))}</Stats>
              )}
              {jobs && (jobs.failing ?? []).length > 0 && (
                <Table><thead><tr><th>{t('databases.job')}</th><th className="num">{t('databases.failed')}</th><th className="num">{t('databases.runs')}</th></tr></thead>
                  <tbody>{jobs.failing.map((j: any) => (
                    <tr key={j.job_id}><td title={j.job_id}>{(lang.startsWith('fr') ? j.label_fr : j.label) || j.job_id}</td>
                      <td className="num warn">{n(j.failed)}</td><td className="num">{n(j.runs)}</td></tr>
                  ))}</tbody></Table>
              )}
          </Panel>
        </>
      )}
    </Wrap>
  )
}
