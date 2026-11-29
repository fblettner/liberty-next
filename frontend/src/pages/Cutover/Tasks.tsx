// The plan's tasks: searched, filtered by phase, team and status, grouped by phase and section; the picked one
// changed beside (TaskPanel).
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Button, Input, SearchSelect } from '../../common'
import { colors, fontSize } from '../../theme'
import { closed, duration, groups, KIND_TONE, late, local, plus, say, STATUS_TONE, STATUSES, type CutoverApi, type Task } from '../../services/cutover'
import { Box, Line, Table, Tag } from './parts'
import TaskPanel from './TaskPanel'

const Split = styled.div`display: grid; grid-template-columns: minmax(0, 1fr) 400px; gap: 12px; min-height: 0; flex: 1; @media (max-width: 1200px) { grid-template-columns: 1fr; }`
const Toolbar = styled.div`display: flex; gap: 8px; align-items: center; flex-wrap: wrap; padding: 8px 14px; border-bottom: 1px solid ${colors.border}; & > .f { min-width: 170px; } & > .s { flex: 1; min-width: 200px; }`

/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Tasks({ api, d, fr, people, picked, setPicked, reload }: {
  api: CutoverApi; d: any; fr: boolean; people: { username: string; name: string }[]; picked: Task | null; setPicked: (x: Task | null) => void; reload: (keep?: number) => void
}) {
  const { t } = useTranslation()
  const s = say(fr)
  const phases = d.plan.phases as any[]
  const [phase, setPhase] = useState('')
  const [team, setTeam] = useState('')
  const [status, setStatus] = useState('')
  const [needle, setNeedle] = useState('')
  const q = needle.trim().toLowerCase()
  const shown = (d.tasks as Task[]).filter((x) => (phase === '' || x.phase === Number(phase)) && (!team || x.team === team)
    && (!status || (status === 'open' ? !closed(x) : x.status === status))
    && (!q || [x.code, x.title, x.title_fr, x.team, x.owner, x.comments].some((v) => String(v ?? '').toLowerCase().includes(q))))
  const planned = (x: Task) => (x.timeline ? (x.timeline.start_at ? local(x.timeline.start_at) : plus(x.timeline.start)) : local(x.due, false))
  const add = () => setPicked({ phase: phase !== '' ? Number(phase) : Math.max(0, phases.findIndex((p) => p.when === 'window')), section: '', section_fr: '', title: '', title_fr: '', kind: 'manual', minutes: 30, status: 'todo', after: '' })
  return (
    <Split>
      <Box>
        <Toolbar data-co-filters>
          <div className="s"><Input value={needle} placeholder={t('cutover.search')} onChange={(e) => setNeedle(e.target.value)} /></div>
          <div className="f"><SearchSelect value={phase} clearable placeholder={t('cutover.allPhases')} options={phases.map((p, i) => ({ value: String(i), label: `${i + 1} · ${s.phase(p)}` }))} onChange={(v) => setPhase(v ?? '')} /></div>
          <div className="f"><SearchSelect value={team} clearable placeholder={t('cutover.allTeams')} options={(d.teams as string[]).map((x) => ({ value: x, label: x }))} onChange={(v) => setTeam(v ?? '')} /></div>
          <div className="f"><SearchSelect value={status} clearable placeholder={t('cutover.allStatuses')} options={[{ value: 'open', label: t('cutover.open') }, ...STATUSES.map((x) => ({ value: x, label: t(`cutover.status.${x}`) }))]} onChange={(v) => setStatus(v ?? '')} /></div>
          <span style={{ color: colors.text.muted, fontSize: fontSize.sm }}>{shown.length}</span>
          <Button $size="sm" $variant="ghost" data-co-add onClick={add}>{t('cutover.addTask')}</Button>
        </Toolbar>
        <div style={{ overflow: 'auto', minHeight: 0, flex: 1 }}>
          <Table data-co-tasks><thead><tr><th>{t('cutover.t.code')}</th><th>{t('cutover.t.title')}</th><th>{t('cutover.t.team')}</th><th>{t('cutover.t.kind')}</th><th className="num">{t('cutover.t.minutes')}</th><th>{t('cutover.t.after')}</th><th>{t('cutover.t.planned')}</th><th>{t('cutover.t.status')}</th></tr></thead>
            <tbody>{groups(shown).map((g) => [
              <tr key={g.key} className="sec"><td colSpan={8}>{s.phase(phases[g.first.phase])} — {s.section(g.first)}</td></tr>,
              ...g.tasks.map((x) => (
                <tr key={x.id} className={`row${picked?.id === x.id ? ' pick' : ''}`} onClick={() => setPicked(x)} data-co-task={x.code}>
                  <td className={`mono${x.timeline?.critical ? ' crit' : ''}`}>{x.code}</td><td>{s.title(x)}</td><td className="muted">{x.team}{x.owner ? ` · ${x.owner}` : ''}</td>
                  <td><Tag $tone={KIND_TONE[x.kind] ?? 'muted'}>{t(`cutover.kind.${x.kind}`)}</Tag></td><td className="num">{duration(x.minutes, fr)}</td>
                  <td className="mono">{x.after}</td><td className={late(x) ? 'late' : 'muted'} style={{ whiteSpace: 'nowrap' }}>{planned(x)}</td>
                  <td><Tag $tone={STATUS_TONE[x.status] ?? 'muted'}>{t(`cutover.status.${x.status}`)}</Tag></td>
                </tr>)),
            ])}</tbody></Table>
        </div>
      </Box>
      {picked ? <TaskPanel api={api} d={d} fr={fr} people={people} task={picked} onSaved={(keep) => reload(keep)} onClose={() => setPicked(null)} />
        : <Box><div style={{ padding: 14 }}><Line>{t('cutover.pick')}</Line></div></Box>}
    </Split>
  )
}
