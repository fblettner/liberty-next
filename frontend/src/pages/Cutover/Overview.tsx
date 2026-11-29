// The plan's overview: the figures, progress by phase and by team, what needs attention, what comes next.
import { useTranslation } from 'react-i18next'
import { fontSize } from '../../theme'
import { alerted, closed, duration, late, local, plus, say, STATUS_TONE, when, type Task } from '../../services/cutover'
import { Bar, Box, Grid2, Head, Line, Scroll, Stat, Stats, Table, Tag } from './parts'

/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Overview({ d, fr, onTask }: { d: any; fr: boolean; onTask: (x: Task) => void }) {
  const { t } = useTranslation()
  const s = say(fr)
  const tasks = d.tasks as Task[]
  const phases = d.plan.phases as any[]
  const sum = d.summary, p = d.progress
  const overdue = tasks.filter((x) => late(x)).length
  const teams = new Map<string, { team: string; tasks: number; done: number; alerts: number; window: number }>()
  for (const x of tasks) {
    const k = x.team || '—'
    const r = teams.get(k) ?? { team: k, tasks: 0, done: 0, alerts: 0, window: 0 }
    r.tasks++
    if (closed(x)) r.done++
    if (alerted(x)) r.alerts++
    if (x.timeline) r.window += x.minutes || 0
    teams.set(k, r)
  }
  const attention = tasks.filter((x) => alerted(x) || late(x)).slice(0, 12)
  const next = tasks.filter((x) => !closed(x) && !alerted(x)).sort((a, b) => (when(a) || '9').localeCompare(when(b) || '9') || a.seq - b.seq).slice(0, 10)
  const lines = (rows: Task[]) => (rows.length === 0 ? <div style={{ padding: 14 }}><Line>{t('cutover.ov.nothing')}</Line></div> : (
    <Table><tbody>{rows.map((x) => (
      <tr key={x.id} className="row" onClick={() => onTask(x)} data-co-ov-task={x.code}>
        <td className="mono">{x.code}</td><td>{s.title(x)}</td><td className="muted">{x.team}</td>
        <td className={late(x) ? 'late' : 'muted'} style={{ whiteSpace: 'nowrap' }}>{local(when(x)) || (x.timeline ? plus(x.timeline.start) : '')}</td>
        <td><Tag $tone={STATUS_TONE[x.status] ?? 'muted'}>{t(`cutover.status.${x.status}`)}</Tag></td>
      </tr>))}</tbody></Table>))
  return (
    <Scroll>
      <Stats data-co-figures>
        <Stat $tone="green"><div className="v">{(p.done ?? 0) + (p.skipped ?? 0)} / {p.total}</div><div className="l">{t('cutover.fig.done')}</div></Stat>
        <Stat $tone={(p.review ?? 0) + (p.failed ?? 0) ? 'orange' : 'green'}><div className="v">{(p.review ?? 0) + (p.failed ?? 0)}</div><div className="l">{t('cutover.fig.review')}</div></Stat>
        <Stat $tone={overdue ? 'red' : 'green'}><div className="v">{overdue}</div><div className="l">{t('cutover.fig.overdue')}</div></Stat>
        <Stat $tone="blue"><div className="v">{duration(sum.minutes, fr)}</div><div className="l">{t('cutover.fig.window')}</div></Stat>
        {sum.allowed != null && <Stat $tone="blue"><div className="v">{duration(sum.allowed, fr)}</div><div className="l">{t('cutover.fig.allowed')}</div></Stat>}
        {sum.margin != null && <Stat $tone={sum.fits ? 'green' : 'red'}><div className="v">{duration(Math.abs(sum.margin), fr)}</div><div className="l">{sum.fits ? t('cutover.fig.margin') : t('cutover.fig.over')}</div></Stat>}
        <Stat $tone="red"><div className="v">{sum.critical}</div><div className="l">{t('cutover.fig.critical')}</div></Stat>
      </Stats>
      <Grid2>
        <Box data-co-ov="phases"><Head><span className="t">{t('cutover.ov.phases')}</span><span className="n" /></Head>
          <Table><thead><tr><th>{t('cutover.t.phase')}</th><th>{t('cutover.ov.when')}</th><th className="num">{t('cutover.ov.tasks')}</th><th className="num">{t('cutover.ov.done')}</th><th className="num">{t('cutover.ov.alerts')}</th><th>{t('cutover.ov.progress')}</th></tr></thead>
            <tbody>{phases.map((ph, i) => {
              const mine = tasks.filter((x) => x.phase === i)
              const done = mine.filter(closed).length
              const span = d.phases[i]
              const dues = mine.map((x) => x.due).filter(Boolean).sort()
              return (
                <tr key={i}><td><b>{i + 1} · {s.phase(ph)}</b><div className="muted" style={{ fontSize: fontSize.micro }}>{t(`cutover.when.${ph.when}`)}</div></td>
                  <td className="muted" style={{ whiteSpace: 'nowrap' }}>{span ? `${plus(span.start)} → ${plus(span.end)}` : dues.length ? `${local(dues[0], false)} → ${local(dues[dues.length - 1], false)}` : ''}</td>
                  <td className="num">{mine.length}</td><td className="num">{done}</td><td className="num">{mine.filter(alerted).length || ''}</td>
                  <td><Bar $pct={mine.length ? (100 * done) / mine.length : 0} /></td></tr>)
            })}</tbody></Table></Box>
        <Box data-co-ov="teams"><Head><span className="t">{t('cutover.ov.teams')}</span><span className="n" /></Head>
          <Table><thead><tr><th>{t('cutover.t.team')}</th><th className="num">{t('cutover.ov.tasks')}</th><th className="num">{t('cutover.ov.done')}</th><th className="num">{t('cutover.ov.alerts')}</th><th className="num">{t('cutover.ov.inWindow')}</th><th>{t('cutover.ov.progress')}</th></tr></thead>
            <tbody>{Array.from(teams.values()).sort((a, b) => a.team.localeCompare(b.team)).map((r) => (
              <tr key={r.team}><td>{r.team}</td><td className="num">{r.tasks}</td><td className="num">{r.done}</td><td className="num">{r.alerts || ''}</td><td className="num">{r.window ? duration(r.window, fr) : ''}</td>
                <td><Bar $pct={r.tasks ? (100 * r.done) / r.tasks : 0} /></td></tr>))}</tbody></Table></Box>
        <Box data-co-ov="attention"><Head><span className="t">{t('cutover.ov.attention')}</span><span className="n">{attention.length || ''}</span></Head>{lines(attention)}</Box>
        <Box data-co-ov="next"><Head><span className="t">{t('cutover.ov.next')}</span><span className="n" /></Head>{lines(next)}</Box>
      </Grid2>
    </Scroll>
  )
}
