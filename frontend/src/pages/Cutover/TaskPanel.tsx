// The picked task, changed beside the list, in groups: the Task (its texts in both languages), its Planning (phase,
// section, kind, minutes, what it waits for — or its due date outside the window —, status), its People (team, owner —
// a Liberty user is notified when the task may start —, referent, contributors, told too), its Context (application,
// entity, the file it uses: a link when it holds one) and its Comments. Save / Discard / Remove in the panel's heading;
// unsaved changes are known to the shell (a tab closed asks first).
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Banner, Button, DateTimePicker, Input, Panel, SearchSelect, useModals } from '../../common'
import { colors } from '../../theme'
import { useDirtyGuard } from '../../tabs/dirtyGuard'
import { distinct, fileLink, fromPicker, KINDS, local, plus, say, STATUSES, toPicker, type CutoverApi, type Task } from '../../services/cutover'
import { Area, errorOf, Fields, FileLink, Group, Line } from './parts'

/* eslint-disable @typescript-eslint/no-explicit-any */
export default function TaskPanel({ api, d, fr, people, task, onSaved, onClose }: {
  api: CutoverApi; d: any; fr: boolean; people: { username: string; name: string }[]; task: Task; onSaved: (id?: number) => void; onClose: () => void
}) {
  const { t } = useTranslation()
  const modals = useModals()
  const s = say(fr)
  const [f, setF] = useState<Task>(task)
  const [state, setState] = useState<{ busy: boolean; error: string | null }>({ busy: false, error: null })
  useEffect(() => { setF(task); setState({ busy: false, error: null }) }, [task])
  const dirty = JSON.stringify(f) !== JSON.stringify(task)
  useDirtyGuard(dirty)
  const phases = d.plan.phases as any[]
  const sections: Task[] = []
  for (const x of d.tasks as Task[]) if (x.phase === f.phase && !sections.some((y) => y.section === x.section)) sections.push(x)
  const inWindow = phases[f.phase]?.when === 'window'
  const set = (k: string) => (v: unknown) => setF((x) => ({ ...x, [k]: v }))
  const [mine, other] = fr ? ['title_fr', 'title'] : ['title', 'title_fr']
  const pickSection = (v: string | null) => {
    const known = sections.find((x) => x.section === v)
    setF((x) => (known ? { ...x, section: known.section, section_fr: known.section_fr } : { ...x, section: v ?? '', section_fr: v ?? '' }))
  }
  const save = () => {
    setState({ busy: true, error: null })
    api.saveTask(d.plan.id, { ...f, due: f.due_local !== undefined ? fromPicker(f.due_local) : f.due })
      .then((r) => onSaved(r.id)).catch((e) => setState({ busy: false, error: errorOf(e) }))
  }
  const remove = async () => {
    if (!(await modals.confirm({ title: t('cutover.remove'), message: t('cutover.confirmTask', { code: f.code }), confirmLabel: t('cutover.remove'), variant: 'danger' }))) return
    setState({ busy: true, error: null })
    api.deleteTask(d.plan.id, f.id).then(() => onSaved()).catch((e) => setState({ busy: false, error: errorOf(e) }))
  }
  const titled = !!String(f.title ?? '').trim() || !!String(f.title_fr ?? '').trim()
  const known = (k: string) => distinct(d.tasks as Task[], k).map((x) => ({ value: x, label: x }))
  const users = people.map((u) => ({ value: u.username, label: u.name || u.username, mono: u.username }))
  const actions = (
    <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}>
      <span style={{ color: colors.text.muted }}>{s.phase(phases[f.phase])}{f.timeline?.critical ? ` · ${t('cutover.critical')}` : ''}</span>
      {f.id && <Button $size="sm" $variant="ghost" disabled={state.busy} onClick={remove} data-co-remove>{t('cutover.remove')}</Button>}
      <Button $size="sm" $variant="ghost" disabled={state.busy || !dirty} onClick={() => setF(task)} data-co-discard>{t('cutover.discard')}</Button>
      <Button $size="sm" disabled={state.busy || !titled || (!dirty && !!f.id)} onClick={save} data-co-save>{t('cutover.save')}</Button>
      <Button $size="sm" $variant="ghost" onClick={onClose} data-co-close>{t('cutover.close')}</Button>
    </span>
  )
  return (
    <Panel data-co-panel={f.code ?? 'new'} title={f.id ? f.code : t('cutover.newTask')} wide style={{ minHeight: 0 }} badge={actions}>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 10, minWidth: 0 }}>
        {state.error && <Banner $tone="error">{state.error}</Banner>}
        <Group title={t('cutover.group.task')} tone={colors.blue.main} data-co-group="task">
          <Fields>
            <div className="wide"><label>{t('cutover.t.title')}</label><Area value={f[mine] ?? ''} style={{ minHeight: 48 }} onChange={(e) => set(mine)(e.target.value)} data-co-f="title" /></div>
            <div className="wide"><label>{t('cutover.t.other')}</label><Area value={f[other] ?? ''} style={{ minHeight: 40 }} onChange={(e) => set(other)(e.target.value)} data-co-f="title-other" /></div>
          </Fields>
        </Group>
        <Group title={t('cutover.group.planning')} tone={colors.purple.main} data-co-group="planning">
          <Fields>
            <div><label>{t('cutover.t.phase')}</label><SearchSelect value={String(f.phase)} options={phases.map((p, i) => ({ value: String(i), label: `${i + 1} · ${s.phase(p)}` }))} onChange={(v) => v != null && setF((x) => ({ ...x, phase: Number(v) }))} /></div>
            <div><label>{t('cutover.t.section')}</label><SearchSelect value={f.section ?? ''} allowCustom options={sections.map((x) => ({ value: x.section, label: s.section(x) }))} onChange={pickSection} /></div>
            <div><label>{t('cutover.t.kind')}</label><SearchSelect value={f.kind ?? 'manual'} options={KINDS.map((x) => ({ value: x, label: t(`cutover.kind.${x}`) }))} onChange={(v) => set('kind')(v || 'manual')} /></div>
            <div><label>{t('cutover.t.minutes')}</label><Input type="number" min={0} value={f.minutes ?? 0} onChange={(e) => set('minutes')(Number(e.target.value) || 0)} data-co-f="minutes" /></div>
            <div className={inWindow ? 'wide' : undefined}><label>{t('cutover.t.status')}</label><SearchSelect value={f.status ?? 'todo'} options={STATUSES.map((x) => ({ value: x, label: t(`cutover.status.${x}`) }))} onChange={(v) => set('status')(v || 'todo')} /></div>
            {!inWindow && <div><label>{t('cutover.t.due')}</label><DateTimePicker value={f.due_local ?? toPicker(f.due)} onChange={(v) => set('due_local')(v)} /></div>}
            {/* what it waits for: in the window it sets the timeline; before or after it, what may start (a run's "ready") */}
            <div className="wide"><label>{t('cutover.t.after')}</label><Input value={f.after ?? ''} placeholder={t('cutover.t.afterHint')} title={f.after ?? ''} onChange={(e) => set('after')(e.target.value)} data-co-f="after" /></div>
            {f.timeline && <div className="wide"><Line>{t('cutover.t.planned')}: {plus(f.timeline.start)} → {plus(f.timeline.end)}{f.timeline.start_at ? ` · ${local(f.timeline.start_at)} → ${local(f.timeline.end_at)}` : ''}</Line></div>}
            {(f.started_at || f.finished_at) && <div className="wide"><Line>{f.started_at ? `${t('cutover.t.started')} ${local(f.started_at)}` : ''}{f.finished_at ? ` · ${t('cutover.t.finished')} ${local(f.finished_at)}` : ''}</Line></div>}
          </Fields>
        </Group>
        <Group title={t('cutover.group.people')} tone={colors.green.main} data-co-group="people">
          <Fields>
            <div><label>{t('cutover.t.team')}</label><SearchSelect value={f.team ?? ''} allowCustom clearable options={(d.teams as string[]).map((x) => ({ value: x, label: x }))} onChange={(v) => set('team')(v ?? '')} /></div>
            <div data-co-f="owner"><label>{t('cutover.t.owner')}</label><SearchSelect value={f.owner ?? ''} allowCustom clearable options={users} onChange={(v) => set('owner')(v ?? '')} /></div>
            <div data-co-f="referent"><label>{t('cutover.t.referent')}</label><SearchSelect value={f.referent ?? ''} allowCustom clearable options={users} onChange={(v) => set('referent')(v ?? '')} /></div>
            <div data-co-f="contributors"><label>{t('cutover.t.contributors')}</label><Input value={f.contributors ?? ''} placeholder={t('cutover.t.contributorsHint')} title={t('cutover.t.contributorsTip')} onChange={(e) => set('contributors')(e.target.value)} /></div>
          </Fields>
        </Group>
        <Group title={t('cutover.group.context')} tone={colors.orange.main} data-co-group="context">
          <Fields>
            <div data-co-f="application"><label>{t('cutover.t.application')}</label><SearchSelect value={f.application ?? ''} allowCustom clearable options={known('application')} onChange={(v) => set('application')(v ?? '')} /></div>
            <div data-co-f="entity"><label>{t('cutover.t.entity')}</label><SearchSelect value={f.entity ?? ''} allowCustom clearable options={known('entity')} onChange={(v) => set('entity')(v ?? '')} /></div>
            <div className="wide" data-co-f="file"><label>{t('cutover.t.file')}</label><Input value={f.file ?? ''} placeholder={t('cutover.t.fileHint')} title={f.file ?? ''} onChange={(e) => set('file')(e.target.value)} />
              {fileLink(f.file).url && <div style={{ marginTop: 4, minWidth: 0, display: 'flex' }}><FileLink text={f.file} /></div>}</div>
          </Fields>
        </Group>
        <Group title={t('cutover.group.comments')} tone={colors.text.muted} data-co-group="comments">
          <Area value={f.comments ?? ''} aria-label={t('cutover.t.comments')} onChange={(e) => set('comments')(e.target.value)} data-co-f="comments" />
        </Group>
      </div>
    </Panel>
  )
}
