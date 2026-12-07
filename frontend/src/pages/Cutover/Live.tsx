// A run, live: the clock since T0, ahead or behind the plan, the end expected; what runs, what waits on a decision,
// what may start — Start / Done / Failed / Review / Skip —; every task of the run; notes and the log. The lists may be
// narrowed to an application or an entity (the figures stay the whole run's). Refreshed every 30 seconds while it runs.
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Pencil } from 'lucide-react'
import { Banner, Button, Centered, Input, Panel, SearchSelect, Stat, Stats, useModals } from '../../common'
import { colors, fontSize, fonts } from '../../theme'
import { alerted, closed, distinct, duration, filterTasks, local, plus, say, STATUS_TONE, STATUSES, type CutoverApi, type Task } from '../../services/cutover'
import { Box, Details, errorOf, Lab, Line, Scroll, Table, Tag, Wrap } from './parts'

const ORDER = ['failed', 'review', 'in_progress', 'todo']
const EVENTS = ['run_started', 'run_ended', 'note', 'notified']

/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Live({ api, fr, id, onBack }: { api: CutoverApi; fr: boolean; id: number; onBack: () => void }) {
  const { t } = useTranslation()
  const modals = useModals()
  const s = say(fr)
  const [st, setSt] = useState<{ data: any; error: string | null }>({ data: null, error: null })
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [application, setApplication] = useState('')
  const [entity, setEntity] = useState('')
  const load = useCallback(() => { api.run(id).then((data) => setSt({ data, error: null })).catch((e) => setSt((x) => ({ ...x, error: errorOf(e) }))) }, [api, id])
  useEffect(() => { load() }, [load])
  const running = st.data?.run?.state === 'running'
  useEffect(() => {
    if (!running) return undefined
    const timer = setInterval(load, 30000)
    return () => clearInterval(timer)
  }, [running, load])
  const d = st.data
  if (st.error && !d) return <Banner $tone="error">{st.error}</Banner>
  if (!d) return <Centered />
  const fail = (e: unknown) => setSt((x) => ({ ...x, error: errorOf(e) }))
  const setStatus = (task: Task, status: string) => {
    setBusy(true)
    api.runStatus(id, task.id, status).then(load).catch(fail).finally(() => setBusy(false))
  }
  // a task's comment: what the comparison of the runs keeps as a lesson
  const comment = async (task: Task) => {
    const text = await modals.prompt({ title: t('cutover.run.comment', { code: task.code }), message: t('cutover.run.commentDesc'),
      defaultValue: task.comments ?? '', allowEmpty: true, submitLabel: t('common.save') })
    if (text == null || text === (task.comments ?? '')) return
    setBusy(true)
    api.runStatus(id, task.id, task.status, text).then(load).catch(fail).finally(() => setBusy(false))
  }
  const addNote = () => { if (note.trim()) api.note(id, note).then(() => { setNote(''); load() }).catch(fail) }
  const end = async (state: 'done' | 'cancelled') => {
    const label = state === 'done' ? t('cutover.run.end') : t('cutover.run.cancel')
    const message = state === 'done' ? t('cutover.run.endConfirm', { name: d.run.name }) : t('cutover.run.cancelConfirm', { name: d.run.name })
    if (!(await modals.confirm({ title: label, message, confirmLabel: label, variant: state === 'done' ? 'primary' : 'danger' }))) return
    api.endRun(id, state).then(load).catch(fail)
  }
  const del = async () => {
    if (!(await modals.confirm({ title: t('cutover.run.del'), message: t('cutover.run.delConfirm', { name: d.run.name }), confirmLabel: t('cutover.run.del'), variant: 'danger' }))) return
    api.deleteRun(id).then(onBack).catch(fail)
  }
  const tasks = d.tasks as Task[]
  const applications = distinct(tasks, 'application')
  const entities = distinct(tasks, 'entity')
  const view = filterTasks(tasks, { application, entity })
  const pj = d.projection
  const ready = new Set(d.ready as string[])
  const counts = { done: tasks.filter(closed).length, running: tasks.filter((x) => x.status === 'in_progress').length, review: tasks.filter(alerted).length, ready: ready.size }
  const pct = pj.expected ? Math.min(100, (100 * pj.elapsed) / pj.expected) : 0
  const plannedPct = pj.expected ? Math.min(100, (100 * pj.planned) / pj.expected) : 0
  const now = view.filter((x) => x.status === 'in_progress' || alerted(x) || ready.has(x.code)).sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status) || a.seq - b.seq)
  const actions = (x: Task) => (x.status === 'todo' ? ['in_progress', 'done', 'skipped'] : x.status === 'in_progress' ? ['done', 'failed', 'review'] : alerted(x) ? ['in_progress', 'done', 'skipped'] : ['todo'])
  const phases = d.plan.phases as any[]
  const at = (m: number) => local(new Date(new Date(d.run.t0).getTime() + m * 60000).toISOString())
  const behind = pj.behind > 0 ? t('cutover.run.behindBy', { d: duration(pj.behind, fr) }) : pj.behind < 0 ? t('cutover.run.aheadBy', { d: duration(-pj.behind, fr) }) : t('cutover.run.onTime')
  return (
    <Wrap>
      <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap', flexShrink: 0 }} data-co-live={d.run.id}>
        <Button $size="sm" $variant="ghost" onClick={onBack}>← {t('cutover.run.back')}</Button>
        <div style={{ flex: 1, minWidth: 220, fontFamily: fonts.sans }}><div style={{ fontWeight: 700, fontSize: fontSize.md }}>{d.plan.name} · {d.run.name}</div>
          <div style={{ color: colors.text.muted, fontSize: fontSize.sm }}>{t(`cutover.run.kinds.${d.run.kind}`)}{d.run.target ? ` · ${d.run.target}` : ''} · T0 {local(d.run.t0)}{running ? ` · ${t('cutover.run.refreshed')}` : ''}</div></div>
        <Tag $tone={running ? 'blue' : d.run.state === 'done' ? 'green' : 'muted'}>{t(`cutover.run.states.${d.run.state}`)}</Tag>
        {running && <Button $size="sm" onClick={() => end('done')} data-co-run-end>{t('cutover.run.end')}</Button>}
        {running && <Button $size="sm" $variant="ghost" onClick={() => end('cancelled')}>{t('cutover.run.cancel')}</Button>}
        {!running && <Button $size="sm" $variant="ghost" onClick={del}>{t('cutover.run.del')}</Button>}
      </div>
      {st.error && <Banner $tone="error">{st.error}</Banner>}
      <Scroll>
        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(280px, 1fr) 2fr', gap: 12, alignItems: 'start' }}>
          <Box><div style={{ padding: '12px 14px', fontFamily: fonts.sans, display: 'flex', flexDirection: 'column', gap: 8 }} data-co-clock>
            <Lab>{t('cutover.run.elapsed')}</Lab>
            <div style={{ fontSize: '2.4rem', fontWeight: 800, fontVariantNumeric: 'tabular-nums' }}>{plus(pj.elapsed)}</div>
            <div style={{ position: 'relative', height: 10, borderRadius: 5, background: colors.bg.input, border: `1px solid ${colors.border}`, overflow: 'hidden' }}>
              <div style={{ position: 'absolute', inset: 0, width: `${pct}%`, background: colors.blue.main }} />
              <div style={{ position: 'absolute', top: 0, bottom: 0, left: `${plannedPct}%`, width: 2, background: colors.orange.main }} />
            </div>
            <div style={{ fontSize: fontSize.sm, color: colors.text.secondary }}>
              <span style={{ color: pj.behind > 0 ? colors.orange.main : colors.green.main, fontWeight: 600 }}>{behind}</span>
              {' · '}{t('cutover.run.expectedEnd', { at: local(pj.expected_end_at) })}{d.allowed != null ? ` · ${t('cutover.run.mustEnd', { at: at(d.allowed) })}` : ''}</div>
          </div></Box>
          <Stats>
            <Stat tone="green" value={`${counts.done} / ${tasks.length}`} label={t('cutover.run.fig.done')} />
            <Stat tone="blue" value={counts.running} label={t('cutover.run.fig.running')} />
            <Stat tone={counts.review ? 'orange' : 'green'} value={counts.review} label={t('cutover.run.fig.review')} />
            <Stat tone="purple" value={counts.ready} label={t('cutover.run.fig.ready')} />
            <Stat tone="neutral" value={tasks.length - counts.done - counts.running - counts.review} label={t('cutover.run.fig.todo')} />
          </Stats>
        </div>
        {(applications.length > 0 || entities.length > 0 || application || entity) && (
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }} data-co-run-filters>
            {(applications.length > 0 || application) && <div style={{ minWidth: 190 }} data-co-filter="application"><SearchSelect value={application} clearable placeholder={t('cutover.allApplications')} options={applications.map((x) => ({ value: x, label: x }))} onChange={(v) => setApplication(v ?? '')} /></div>}
            {(entities.length > 0 || entity) && <div style={{ minWidth: 190 }} data-co-filter="entity"><SearchSelect value={entity} clearable placeholder={t('cutover.allEntities')} options={entities.map((x) => ({ value: x, label: x }))} onChange={(v) => setEntity(v ?? '')} /></div>}
            {(application || entity) && <span style={{ color: colors.text.muted, fontSize: fontSize.sm, fontFamily: fonts.sans }}>{view.length} / {tasks.length}</span>}
          </div>)}
        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1.5fr) minmax(0, 1fr)', gap: 12, alignItems: 'start' }}>
          <Panel data-co-now title={t('cutover.run.now')} badge={t('cutover.run.nowDesc')} wide flush>
            {now.length === 0 ? <div style={{ padding: 14 }}><Line>{t('cutover.run.nothingNow')}</Line></div> : (
              <Table><tbody>{now.map((x) => (
                <tr key={x.id} data-co-now-task={x.code}>
                  <td className={`mono${x.timeline?.critical ? ' crit' : ''}`}>{x.code}</td>
                  <td><div>{s.title(x)}</div><Details x={x} /><div className="muted" style={{ fontSize: fontSize.micro }}>{x.team}{x.owner ? ` · ${x.owner}` : ''} · {duration(x.minutes, fr)}{x.started_at ? ` · ${t('cutover.t.started')} ${local(x.started_at)}` : ''}</div></td>
                  <td><Tag $tone={ready.has(x.code) ? 'purple' : STATUS_TONE[x.status] ?? 'muted'}>{ready.has(x.code) ? t('cutover.run.fig.ready') : t(`cutover.status.${x.status}`)}</Tag></td>
                  <td style={{ whiteSpace: 'nowrap', textAlign: 'right' }}>{running && actions(x).map((a) => (
                    <Button key={a} $size="sm" $variant={a === 'done' || a === 'in_progress' ? undefined : 'ghost'} disabled={busy} style={{ marginLeft: 4 }} onClick={() => setStatus(x, a)} data-co-act={`${x.code}:${a}`}>{t(`cutover.run.act.${a}`)}</Button>))}</td>
                </tr>))}</tbody></Table>)}
          </Panel>
          <Panel data-co-log title={t('cutover.run.log')} wide flush
            toolbar={running ? <>
              <div style={{ flex: 1 }}><Input value={note} placeholder={t('cutover.run.note')} onChange={(e) => setNote(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') addNote() }} /></div>
              <Button $size="sm" $variant="ghost" onClick={addNote} disabled={!note.trim()}>{t('cutover.run.addNote')}</Button></> : undefined}>
            <div style={{ maxHeight: 420, overflow: 'auto' }}><Table><tbody>{(d.events as any[]).map((e, i) => (
              <tr key={i}><td className="muted" style={{ whiteSpace: 'nowrap' }}>{local(e.at).slice(5)}</td><td className="mono">{e.code ?? ''}</td>
                <td>{(STATUSES as readonly string[]).includes(e.event) ? t(`cutover.status.${e.event}`) : (EVENTS.includes(e.event) ? t(`cutover.run.ev.${e.event}`) : e.event)}{e.detail ? ` — ${e.detail}` : ''}</td><td className="muted">{e.user ?? ''}</td></tr>))}</tbody></Table></div>
          </Panel>
        </div>
        <Panel data-co-run-all title={t('cutover.run.all')} badge={view.length} wide flush>
          <Table><thead><tr><th>{t('cutover.t.code')}</th><th>{t('cutover.t.title')}</th><th>{t('cutover.t.team')}</th><th className="num">{t('cutover.t.minutes')}</th><th className="num">{t('cutover.run.col.took')}</th><th>{t('cutover.t.started')}</th><th>{t('cutover.t.status')}</th><th>{t('cutover.t.comments')}</th></tr></thead>
            <tbody>{view.map((x) => (
              <tr key={x.id}><td className={`mono${x.timeline?.critical ? ' crit' : ''}`}>{x.code}</td><td>{s.title(x)}<Details x={x} /><div className="muted" style={{ fontSize: fontSize.micro }}>{s.phase(phases[x.phase])} — {s.section(x)}</div></td>
                <td className="muted">{x.team}{x.owner ? ` · ${x.owner}` : ''}</td><td className="num muted">{duration(x.minutes, fr)}</td>
                <td className={`num${x.actual != null && x.actual > x.minutes * 1.1 ? ' late' : ''}`}>{x.actual != null ? duration(x.actual, fr) : ''}</td>
                <td className="muted" style={{ whiteSpace: 'nowrap' }}>{local(x.started_at)}</td>
                <td>{running ? <div style={{ minWidth: 130 }}><SearchSelect value={x.status} options={STATUSES.map((v) => ({ value: v, label: t(`cutover.status.${v}`) }))} onChange={(v) => { if (v && v !== x.status) setStatus(x, v) }} /></div>
                  : <Tag $tone={STATUS_TONE[x.status] ?? 'muted'}>{t(`cutover.status.${x.status}`)}</Tag>}</td>
                <td style={{ minWidth: 160 }}><div style={{ display: 'flex', gap: 6, alignItems: 'flex-start' }}>
                  <span style={{ flex: 1, whiteSpace: 'pre-wrap', fontSize: fontSize.sm }}>{x.comments ?? ''}</span>
                  {running && <Button $size="sm" $variant="ghost" disabled={busy} onClick={() => void comment(x)} title={t('cutover.run.comment', { code: x.code })} data-co-comment={x.code}><Pencil size={13} /></Button>}
                </div></td>
              </tr>))}</tbody></Table>
        </Panel>
      </Scroll>
    </Wrap>
  )
}
