// The window from T0: each task a bar where the timeline puts it, the critical path outlined, the end it must reach.
import { Fragment } from 'react'
import { useTranslation } from 'react-i18next'
import { colors, fonts, fontSize } from '../../theme'
import { closed, local, plus, say, type Task } from '../../services/cutover'
import { Line } from './parts'

/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Timeline({ d, fr }: { d: any; fr: boolean }) {
  const { t } = useTranslation()
  const s = say(fr)
  const rows = (d.tasks as Task[]).filter((x) => x.timeline).sort((a, b) => a.timeline.start - b.timeline.start || a.seq - b.seq)
  const total = Math.max(d.summary.minutes, d.summary.allowed ?? 0, 60)
  const step = total > 2880 ? 720 : total > 1440 ? 240 : total > 480 ? 120 : 60
  const LEFT = 360, W = 940, ROW = 22
  const x = (m: number) => LEFT + (m / total) * W
  if (!rows.length) return <Line>{t('cutover.noWindow')}</Line>
  const ticks: number[] = []
  for (let m = 0; m <= total; m += step) ticks.push(m)
  const fits = d.summary.fits
  return (
    <div style={{ position: 'relative', fontFamily: fonts.sans, fontSize: fontSize.micro, height: rows.length * ROW + 40, minWidth: LEFT + W + 40 }} data-co-gantt>
      {ticks.map((m) => <div key={m} style={{ position: 'absolute', left: x(m), top: 0, bottom: 0, borderLeft: `1px solid ${colors.border}` }}><span style={{ position: 'absolute', top: 2, left: 4, color: colors.text.muted }}>{plus(m)}</span></div>)}
      {d.summary.allowed != null && <div style={{ position: 'absolute', left: x(d.summary.allowed), top: 18, bottom: 0, borderLeft: `2px solid ${fits ? colors.green.main : colors.red.main}` }}>
        <span style={{ position: 'absolute', bottom: 2, right: 6, whiteSpace: 'nowrap', color: fits ? colors.green.main : colors.red.main, fontWeight: 600 }}>{t('cutover.endLine')} {local(d.plan.end_by)}</span></div>}
      {rows.map((r, i) => {
        const tone = closed(r) ? colors.green.main : r.status === 'failed' ? colors.red.main : r.status === 'review' ? colors.orange.main : r.status === 'in_progress' ? colors.blue.main : colors.purple.main
        return (
          <Fragment key={r.id}>
            <div title={`${r.code} ${s.title(r)}`} style={{ position: 'absolute', left: 8, width: LEFT - 16, top: 24 + i * ROW, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', color: colors.text.secondary }}>
              <span style={{ fontFamily: fonts.mono, color: colors.text.muted }}>{r.code}</span> {s.title(r)}</div>
            <div title={`${plus(r.timeline.start)} → ${plus(r.timeline.end)}${r.timeline.start_at ? ` (${local(r.timeline.start_at)} → ${local(r.timeline.end_at)})` : ''}`} data-co-bar={r.code}
              style={{ position: 'absolute', left: x(r.timeline.start), width: Math.max(x(r.timeline.end) - x(r.timeline.start), 3), top: 28 + i * ROW, height: 12, borderRadius: 4, background: tone, opacity: 0.85,
                boxShadow: r.timeline.critical ? `0 0 0 2px ${colors.red.main}` : 'none' }} />
          </Fragment>)
      })}
    </div>
  )
}
