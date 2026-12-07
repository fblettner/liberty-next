// The window from T0 as a timeline: each section a heading with its span drawn as a capped bar, each task a bar where
// the plan puts it — done, the part in progress, what is still to do — with its owner, the links to what it waits for,
// a milestone as a diamond with its moment, the days as bands, "now" as a dashed line and the end the plan must reach.
// A bar opens its task. Rows, axis, days, links and the drawing helpers: services/cutoverGantt.ts.
import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Maximize2, Minus, Plus } from 'lucide-react'
import { Checkbox } from '../../common'
import { dotted } from '../../common/flowKit'
import { colors, fonts, fontSize, radius, shadow } from '../../theme'
import { duration, local, plus, say, type Task } from '../../services/cutover'
import {
  dayBands, fitScale, ganttLinks, ganttRows, ganttTicks, initials, nowAt, progressOf, SCALES, shortWhen, tint, type GanttRow,
} from '../../services/cutoverGantt'
import { Line } from './parts'

const LEFT = 380, ROW = 40, HEAD = 56, PAD = 120, BAR = 20, MIN_BAR = 8
const SCALE_KEY = 'liberty.cutover.scale'
const COMFORT = 34   // px per hour the first time: a 15-minute task stays a readable bar

const DONE = colors.green.main, PROGRESS = colors.ai.main, TODO = colors.ai.border
const ALERT: Record<string, string> = { review: colors.orange.main, failed: colors.red.main }
const PEOPLE = [colors.blue.main, colors.green.main, colors.purple.main, colors.orange.main, colors.red.main, colors.yellow.main, colors.ai.main]

const Wrap = styled.div`display: flex; flex-direction: column; gap: 10px; flex: 1; min-height: 0;`
const Tools = styled.div`display: flex; align-items: center; justify-content: flex-end; gap: 16px; flex-wrap: wrap; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.secondary};`
const Zoom = styled.div`display: inline-flex; align-items: center; border: 1px solid ${colors.border}; border-radius: ${radius.md}; overflow: hidden; background: ${colors.bg.modal};
  & button { display: inline-flex; align-items: center; gap: 4px; height: 26px; padding: 0 9px; border: none; background: transparent; cursor: pointer; color: ${colors.text.secondary}; font-size: ${fontSize.micro}; font-family: ${fonts.sans}; }
  & button:hover:not(:disabled) { color: ${colors.text.primary}; background: var(--hover-subtle); }
  & button:disabled { opacity: 0.4; cursor: default; }`
const Frame = styled.div`position: relative; flex: 1; min-height: 0; overflow: auto; border: 1px solid ${colors.border}; border-radius: ${radius.lg}; ${dotted}`
const Corner = styled.div`position: sticky; left: 0; z-index: 6; width: ${LEFT}px; flex-shrink: 0; box-sizing: border-box; background: ${colors.bg.dropdown};`
const Head = styled.div`position: sticky; top: 0; z-index: 5; display: flex; height: ${HEAD}px; background: ${colors.bg.dropdown}; border-bottom: 1px solid ${colors.border};`
const Row = styled.div<{ $dim?: boolean }>`display: flex; height: ${ROW}px; position: relative;
  & > .lane { opacity: ${(p) => (p.$dim ? 0.25 : 1)}; transition: opacity 0.15s ease; border-bottom: 1px solid ${colors.border}; box-sizing: border-box; }
  &:hover > .lane { background: var(--hover-subtle); }
  &:hover > .lab { background-image: linear-gradient(var(--hover-subtle), var(--hover-subtle)); }`
const Lab = styled.div<{ $section?: boolean }>`position: sticky; left: 0; z-index: 4; width: ${LEFT}px; flex-shrink: 0; box-sizing: border-box; display: flex; align-items: center; gap: 10px;
  padding: 0 16px 0 ${(p) => (p.$section ? 16 : 34)}px; background: ${colors.bg.dropdown}; border-bottom: 1px solid ${colors.border}; font-family: ${fonts.sans}; white-space: nowrap; overflow: hidden;
  ${(p) => (p.$section
    ? `font-size: ${fontSize.sm}; font-weight: 700; letter-spacing: 0.12em; text-transform: uppercase; color: ${colors.text.secondary};`
    : `font-size: ${fontSize.base}; color: ${colors.text.primary};`)}
  & .code { font-family: ${fonts.mono}; font-size: ${fontSize.micro}; color: ${colors.text.muted}; flex-shrink: 0; letter-spacing: 0; }
  & .txt { overflow: hidden; text-overflow: ellipsis; flex: 1; min-width: 0; }
  & .dur { font-size: ${fontSize.micro}; color: ${colors.text.muted}; flex-shrink: 0; font-variant-numeric: tabular-nums; letter-spacing: 0; font-weight: 400; text-transform: none; }
  & .who { width: 24px; height: 24px; border-radius: 50%; flex-shrink: 0; display: inline-flex; align-items: center; justify-content: center;
    font-size: ${fontSize.micro}; font-weight: 700; color: ${colors.text.inverse}; }
  & .crit { width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0; background: ${colors.red.main}; }`
const Bar = styled.button`position: absolute; top: ${(ROW - BAR) / 2}px; height: ${BAR}px; z-index: 3; padding: 0; border: none; border-radius: 6px; overflow: hidden; cursor: pointer;
  display: flex; transition: transform 0.12s ease, box-shadow 0.12s ease;
  &:hover { transform: translateY(-1px); box-shadow: ${shadow.md}; }
  & > span { height: 100%; }`
const Phase = styled.div`position: absolute; top: ${ROW / 2 - 4}px; height: 8px; background: ${colors.text.primary}; border-radius: 2px 2px 0 0;
  &::before, &::after { content: ''; position: absolute; top: 8px; border-top: 6px solid ${colors.text.primary}; }
  &::before { left: 0; border-right: 6px solid transparent; }
  &::after { right: 0; border-left: 6px solid transparent; }`
const Diamond = styled.button`position: absolute; top: ${(ROW - 16) / 2}px; width: 16px; height: 16px; z-index: 3; padding: 0; border: none; cursor: pointer;
  transform: rotate(45deg); border-radius: 3px; background: ${colors.red.main}; box-shadow: ${shadow.sm};`
const When = styled.span`position: absolute; top: 0; height: ${ROW}px; display: flex; align-items: center; z-index: 3; white-space: nowrap; pointer-events: none;
  font-family: ${fonts.sans}; font-size: ${fontSize.sm}; font-weight: 700; color: ${colors.red.main};`
const Flag = styled.span<{ $color: string }>`position: absolute; bottom: 5px; transform: translateX(-50%); z-index: 2; white-space: nowrap;
  font-family: ${fonts.sans}; font-size: ${fontSize.micro}; font-weight: 800; letter-spacing: 0.1em; text-transform: uppercase; color: ${(p) => p.$color};`
const Legend = styled.div`display: flex; align-items: center; gap: 22px; flex-wrap: wrap; padding: 2px 4px; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; font-weight: 600; color: ${colors.text.secondary};
  & .key { display: inline-flex; align-items: center; gap: 8px; }
  & .sw { width: 30px; height: 10px; border-radius: 3px; }`

/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Timeline({ d, fr, onTask }: { d: any; fr: boolean; onTask?: (x: Task) => void }) {
  const { t, i18n } = useTranslation()
  const s = say(fr)
  const [critical, setCritical] = useState(false)
  const rows = useMemo(() => ganttRows(d.tasks as Task[]), [d.tasks])
  const links = useMemo(() => ganttLinks(rows), [rows])
  const allowed: number | null = d.summary.allowed ?? null
  const total = Math.max(d.summary.minutes, allowed ?? 0, 60)
  const frame = useRef<HTMLDivElement>(null)
  const [scale, setScaleState] = useState<number | null>(() => { try { const v = Number(localStorage.getItem(SCALE_KEY)); return SCALES.includes(v) ? v : null } catch { return null } })
  const fitNow = () => fitScale(total * 1.03, (frame.current?.clientWidth ?? 1100) - LEFT - PAD)
  // first time (nothing remembered): wide enough to read, the whole window when the screen holds it at that size
  useLayoutEffect(() => { if (scale == null && frame.current) setScaleState(Math.max(COMFORT, fitScale(total * 1.03, frame.current.clientWidth - LEFT - PAD))) }, [scale, total])
  const setScale = (v: number | null) => { setScaleState(v ?? fitNow()); try { if (v == null) localStorage.removeItem(SCALE_KEY); else localStorage.setItem(SCALE_KEY, String(v)) } catch { /* not remembered */ } }
  const px = scale ?? COMFORT
  const W = Math.ceil((total / 60) * px) + PAD
  const x = (m: number) => (m / 60) * px
  const ticks = useMemo(() => ganttTicks(total, px, d.plan.t0, i18n.language), [total, px, d.plan.t0, i18n.language])
  const days = useMemo(() => dayBands(d.plan.t0, total), [d.plan.t0, total])
  const now = nowAt(d.plan.t0, total)
  const fits = d.summary.fits
  const at = SCALES.indexOf(px)

  if (!(d.tasks as Task[]).some((r) => r.timeline)) return <Line>{t('cutover.noWindow')}</Line>

  const rowY = new Map<string, number>()
  const byCode = new Map<string, Task>()
  let y = 0
  for (const r of rows) {
    if (r.kind === 'task') { rowY.set(r.task.code, y + ROW / 2); byCode.set(r.task.code, r.task) }
    y += ROW
  }
  const height = y

  const tip = (r: Task) => [`${r.code} ${s.title(r)}`, `${plus(r.timeline.start)} → ${plus(r.timeline.end)} · ${duration(r.timeline.end - r.timeline.start, fr)}`,
    r.timeline.start_at ? `${local(r.timeline.start_at)} → ${local(r.timeline.end_at)}` : '', [r.team, r.owner, r.application, r.entity].filter(Boolean).join(' · '),
    r.after ? `${t('cutover.gantt.waitsFor')} ${r.after}` : '', t(`cutover.status.${r.status}`) + (r.timeline.critical ? ` · ${t('cutover.critical')}` : '')].filter(Boolean).join('\n')

  const lane = (r: GanttRow) => {
    if (r.kind === 'section') return <Phase style={{ left: x(r.start), width: Math.max(x(r.end) - x(r.start), 12) }} />
    const task = r.task, tl = task.timeline
    const open = { onClick: () => onTask?.(task), title: tip(task), 'aria-label': t('cutover.gantt.open'), 'data-co-bar': task.code }
    if (tl.end === tl.start) return (
      <><Diamond type="button" style={{ left: x(tl.start) - 8 }} {...open} />
        <When style={{ left: x(tl.start) + 16 }}>{shortWhen(tl.start_at, i18n.language) || plus(tl.start)}</When></>)
    const w = Math.max(x(tl.end) - x(tl.start), MIN_BAR)
    const alert = ALERT[task.status]
    const done = progressOf(task, now)
    const fill = alert ?? (done >= 1 ? DONE : PROGRESS)
    return (
      <Bar type="button" style={{ left: x(tl.start), width: w, background: TODO, opacity: task.status === 'skipped' ? 0.4 : 1 }} {...open}>
        {(alert || done > 0) && <span style={{ width: `${alert ? 100 : done * 100}%`, background: fill }} />}
      </Bar>)
  }

  // the waits, always drawn: out of the end of what a task waits for, down to its row, into its start; when it
  // starts at once (no room), the line turns back half a row above it
  const paths = links.map((l) => {
    const a = byCode.get(l.from), b = byCode.get(l.to), y1 = rowY.get(l.from), y2 = rowY.get(l.to)
    if (!a || !b || y1 == null || y2 == null) return null
    const x1 = x(a.timeline.end), x2 = x(b.timeline.start), out = x1 + 8
    const d2 = x2 - out >= 8
      ? `M${x1},${y1} H${out} V${y2} H${x2 - 1}`
      : `M${x1},${y1} H${out} V${y2 - Math.sign(y2 - y1) * (ROW / 2)} H${x2 - 10} V${y2} H${x2 - 1}`
    return <path key={`${l.from}>${l.to}`} d={d2} fill="none" stroke={colors.text.secondary} strokeWidth={1.3} strokeLinejoin="round" markerEnd="url(#co-arrow)"
      opacity={critical && !l.critical ? 0.2 : 0.9} />
  })

  return (
    <Wrap data-co-gantt>
      <Tools>
        <Checkbox checked={critical} onChange={setCritical} label={t('cutover.gantt.criticalOnly')} />
        <Zoom>
          <button type="button" disabled={at <= 0} title={t('cutover.gantt.narrower')} aria-label={t('cutover.gantt.narrower')} onClick={() => setScale(SCALES[at - 1])}><Minus size={13} /></button>
          <button type="button" title={t('cutover.gantt.fit')} onClick={() => setScale(null)}><Maximize2 size={12} />{t('cutover.gantt.fit')}</button>
          <button type="button" disabled={at < 0 || at >= SCALES.length - 1} title={t('cutover.gantt.wider')} aria-label={t('cutover.gantt.wider')} onClick={() => setScale(SCALES[at + 1])}><Plus size={13} /></button>
        </Zoom>
      </Tools>
      <Frame ref={frame}>
        <div style={{ width: LEFT + W, position: 'relative' }}>
          <Head>
            <Corner />
            <div style={{ position: 'relative', width: W, flexShrink: 0, fontFamily: fonts.sans }}>
              {ticks.map((k) => (
                <div key={k.m} style={{ position: 'absolute', left: x(k.m), top: 8, paddingLeft: 6, whiteSpace: 'nowrap', borderLeft: `1px solid ${k.day ? colors.text.muted : colors.border}`, height: 30 }}>
                  <div style={{ fontSize: fontSize.sm, fontWeight: 600, color: colors.text.primary, height: 16 }}>{k.day ?? ''}</div>
                  <div style={{ fontSize: fontSize.micro, color: colors.text.muted }}>{k.clock}</div>
                </div>))}
              {now != null && <Flag $color={colors.red.main} style={{ left: x(now) }}>{t('cutover.gantt.now')}</Flag>}
              {allowed != null && <Flag $color={fits ? colors.green.main : colors.red.main} style={{ left: x(allowed) }}>{t('cutover.endLine')} · {shortWhen(d.plan.end_by, i18n.language)}</Flag>}
            </div>
          </Head>
          <div style={{ position: 'relative', height }}>
            {/* the days as bands, what runs past the end, the end, now — under the rows */}
            <div style={{ position: 'absolute', left: LEFT, top: 0, width: W, height, pointerEvents: 'none' }}>
              {days.map((b, i) => i % 2 === 1 && <div key={b.start} style={{ position: 'absolute', left: x(b.start), width: x(b.end - b.start), top: 0, bottom: 0, background: colors.bg.input }} />)}
              {ticks.map((k) => <div key={`t${k.m}`} style={{ position: 'absolute', left: x(k.m), top: 0, bottom: 0, borderLeft: `1px solid ${colors.border}`, opacity: k.day ? 1 : 0.5 }} />)}
              {allowed != null && !fits && <div style={{ position: 'absolute', left: x(allowed), top: 0, bottom: 0, width: x(d.summary.minutes - allowed), background: colors.red.bg }} />}
              {allowed != null && <div style={{ position: 'absolute', left: x(allowed), top: 0, bottom: 0, borderLeft: `2px solid ${fits ? colors.green.main : colors.red.main}` }} />}
              {now != null && <div style={{ position: 'absolute', left: x(now), top: 0, bottom: 0, borderLeft: `2px dashed ${colors.red.main}` }} />}
            </div>
            <svg width={W} height={height} style={{ position: 'absolute', left: LEFT, top: 0, zIndex: 2, pointerEvents: 'none', overflow: 'visible' }}>
              <defs><marker id="co-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill={colors.text.secondary} /></marker></defs>
              {paths}
            </svg>
            {rows.map((r) => r.kind === 'section' ? (
              <Row key={r.key} $dim={critical && !r.critical}>
                <Lab className="lab" $section><span className="txt">{s.section(r.first) || s.phase(d.plan.phases?.[r.first.phase])}</span><span className="dur">{r.done}/{r.count}</span></Lab>
                <div className="lane" style={{ position: 'relative', width: W, flexShrink: 0 }}>{lane(r)}</div>
              </Row>
            ) : (
              <Row key={r.key} $dim={critical && !r.task.timeline.critical}>
                <Lab className="lab" title={`${r.task.code} ${s.title(r.task)}`}>
                  <span className="code">{r.task.code}</span><span className="txt">{s.title(r.task)}</span>
                  {critical && r.task.timeline.critical && <span className="crit" />}
                  <span className="dur">{duration(r.task.timeline.end - r.task.timeline.start, fr)}</span>
                  {(() => { const who = r.task.owner || r.task.team; return who
                    ? <span className="who" title={who} style={{ background: PEOPLE[tint(who, PEOPLE.length)] }}>{initials(who)}</span>
                    : <span className="who" /> })()}
                </Lab>
                <div className="lane" style={{ position: 'relative', width: W, flexShrink: 0 }}>{lane(r)}</div>
              </Row>))}
          </div>
        </div>
      </Frame>
      <Legend>
        <span className="key"><span className="sw" style={{ background: DONE }} />{t('cutover.status.done')}</span>
        <span className="key"><span className="sw" style={{ background: PROGRESS }} />{t('cutover.status.in_progress')}</span>
        <span className="key"><span className="sw" style={{ background: TODO }} />{t('cutover.gantt.toDo')}</span>
        <span className="key"><span className="sw" style={{ background: colors.orange.main }} />{t('cutover.status.review')}</span>
        <span className="key"><span className="sw" style={{ background: colors.red.main }} />{t('cutover.status.failed')}</span>
        <span className="key"><svg width="26" height="10" aria-hidden><path d="M0,5 H22" stroke={colors.text.secondary} strokeWidth="1.5" /><path d="M18,1 L25,5 L18,9 z" fill={colors.text.secondary} /></svg>{t('cutover.gantt.dependency')}</span>
        <span className="key"><span className="sw" style={{ background: colors.text.primary, height: 6 }} />{t('cutover.gantt.phase')}</span>
        <span className="key"><span style={{ width: 11, height: 11, background: colors.red.main, transform: 'rotate(45deg)', borderRadius: 2, display: 'inline-block' }} />{t('cutover.gantt.milestone')}</span>
      </Legend>
    </Wrap>
  )
}
