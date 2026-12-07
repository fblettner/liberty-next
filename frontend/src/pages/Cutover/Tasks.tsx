// The plan's tasks: searched, filtered by phase, team, status, application and entity, grouped by phase and section;
// the picked one changed beside (TaskPanel).
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Button, Input, SearchSelect } from '../../common'
import { colors, fontSize } from '../../theme'
import { distinct, duration, filterTasks, groups, KIND_TONE, late, local, plus, say, STATUS_TONE, STATUSES, type CutoverApi, type Task } from '../../services/cutover'
import { After, Box, Details, Line, Table, Tag } from './parts'
import TaskPanel from './TaskPanel'

// a task picked: the panel takes 640 px (its fields in groups, two per line) and the list folds its team / kind / after /
// planned columns under the title
const Split = styled.div<{ $editing: boolean }>`display: grid; grid-template-columns: minmax(0, 1fr) ${(p) => (p.$editing ? 'minmax(480px, 640px)' : '400px')}; gap: 12px; min-height: 0; flex: 1;
  @media (max-width: 1200px) { grid-template-columns: 1fr; }`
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
  const [application, setApplication] = useState('')
  const [entity, setEntity] = useState('')
  const [needle, setNeedle] = useState('')
  const all = d.tasks as Task[]
  const applications = distinct(all, 'application')
  const entities = distinct(all, 'entity')
  const shown = filterTasks(all, { phase, team, status, application, entity, q: needle })
  const planned = (x: Task) => (x.timeline ? (x.timeline.start_at ? local(x.timeline.start_at) : plus(x.timeline.start)) : local(x.due, false))
  const add = () => setPicked({ phase: phase !== '' ? Number(phase) : Math.max(0, phases.findIndex((p) => p.when === 'window')), section: '', section_fr: '', title: '', title_fr: '', kind: 'manual', minutes: 30, status: 'todo', after: '' })
  const editing = !!picked
  const cols = editing ? 4 : 8
  return (
    <Split $editing={editing}>
      <Box>
        <Toolbar data-co-filters>
          <div className="s"><Input value={needle} placeholder={t('cutover.search')} onChange={(e) => setNeedle(e.target.value)} /></div>
          <div className="f"><SearchSelect value={phase} clearable placeholder={t('cutover.allPhases')} options={phases.map((p, i) => ({ value: String(i), label: `${i + 1} · ${s.phase(p)}` }))} onChange={(v) => setPhase(v ?? '')} /></div>
          <div className="f"><SearchSelect value={team} clearable placeholder={t('cutover.allTeams')} options={(d.teams as string[]).map((x) => ({ value: x, label: x }))} onChange={(v) => setTeam(v ?? '')} /></div>
          {(applications.length > 0 || application) && <div className="f" data-co-filter="application"><SearchSelect value={application} clearable placeholder={t('cutover.allApplications')} options={applications.map((x) => ({ value: x, label: x }))} onChange={(v) => setApplication(v ?? '')} /></div>}
          {(entities.length > 0 || entity) && <div className="f" data-co-filter="entity"><SearchSelect value={entity} clearable placeholder={t('cutover.allEntities')} options={entities.map((x) => ({ value: x, label: x }))} onChange={(v) => setEntity(v ?? '')} /></div>}
          <div className="f"><SearchSelect value={status} clearable placeholder={t('cutover.allStatuses')} options={[{ value: 'open', label: t('cutover.open') }, ...STATUSES.map((x) => ({ value: x, label: t(`cutover.status.${x}`) }))]} onChange={(v) => setStatus(v ?? '')} /></div>
          <span style={{ color: colors.text.muted, fontSize: fontSize.sm }}>{shown.length}</span>
          <Button $size="sm" $variant="ghost" data-co-add onClick={add}>{t('cutover.addTask')}</Button>
        </Toolbar>
        <div style={{ overflow: 'auto', minHeight: 0, flex: 1 }}>
          <Table data-co-tasks data-co-editing={editing ? 'yes' : 'no'}><thead><tr><th>{t('cutover.t.code')}</th><th>{t('cutover.t.title')}</th>
            {!editing && <><th>{t('cutover.t.team')}</th><th>{t('cutover.t.kind')}</th></>}<th className="num">{t('cutover.t.minutes')}</th>
            {!editing && <><th>{t('cutover.t.after')}</th><th>{t('cutover.t.planned')}</th></>}<th>{t('cutover.t.status')}</th></tr></thead>
            <tbody>{groups(shown).map((g) => [
              <tr key={g.key} className="sec"><td colSpan={cols}>{s.phase(phases[g.first.phase])} — {s.section(g.first)}</td></tr>,
              ...g.tasks.map((x) => (
                <tr key={x.id} className={`row${picked?.id === x.id ? ' pick' : ''}`} onClick={() => setPicked(x)} data-co-task={x.code}>
                  <td className={`mono${x.timeline?.critical ? ' crit' : ''}`}>{x.code}</td>
                  <td>{s.title(x)}
                    {editing && (x.team || x.owner) && <div className="muted" style={{ fontSize: fontSize.micro, marginTop: 2 }}>{x.team}{x.owner ? `${x.team ? ' · ' : ''}${x.owner}` : ''}</div>}
                    <Details x={x} /></td>
                  {!editing && <><td className="muted">{x.team}{x.owner ? ` · ${x.owner}` : ''}</td>
                    <td><Tag $tone={KIND_TONE[x.kind] ?? 'muted'}>{t(`cutover.kind.${x.kind}`)}</Tag></td></>}
                  <td className="num">{duration(x.minutes, fr)}</td>
                  {!editing && <><td className="mono"><After after={x.after} /></td><td className={late(x) ? 'late' : 'muted'} style={{ whiteSpace: 'nowrap' }}>{planned(x)}</td></>}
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
