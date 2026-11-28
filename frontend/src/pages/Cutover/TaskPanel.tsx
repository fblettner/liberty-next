// The picked task, changed beside the list: its texts in both languages, phase, section, status, kind, team, owner
// (a Liberty user is notified when the task may start), minutes, what it waits for — or its due date outside the window.
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Banner, Button, DateTimePicker, Input, SearchSelect, useModals } from '../../common'
import { fromPicker, KINDS, local, plus, say, STATUSES, toPicker, type CutoverApi, type Task } from '../../services/cutover'
import { Area, Box, errorOf, Fields, Head, Line } from './parts'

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
  return (
    <Box data-co-panel={f.code ?? 'new'}>
      <Head><span className="t">{f.id ? f.code : t('cutover.newTask')}</span><span className="n">{s.phase(phases[f.phase])}{f.timeline?.critical ? ` · ${t('cutover.critical')}` : ''}</span>
        <Button $size="sm" $variant="ghost" onClick={onClose}>{t('cutover.close')}</Button></Head>
      <div style={{ padding: '12px 14px', overflow: 'auto', display: 'flex', flexDirection: 'column', gap: 12 }}>
        <Fields>
          <div className="wide"><label>{t('cutover.t.title')}</label><Area value={f[mine] ?? ''} style={{ minHeight: 48 }} onChange={(e) => set(mine)(e.target.value)} data-co-f="title" /></div>
          <div className="wide"><label>{t('cutover.t.other')}</label><Area value={f[other] ?? ''} style={{ minHeight: 40 }} onChange={(e) => set(other)(e.target.value)} data-co-f="title-other" /></div>
          <div><label>{t('cutover.t.phase')}</label><SearchSelect value={String(f.phase)} options={phases.map((p, i) => ({ value: String(i), label: `${i + 1} · ${s.phase(p)}` }))} onChange={(v) => v != null && setF((x) => ({ ...x, phase: Number(v) }))} /></div>
          <div><label>{t('cutover.t.section')}</label><SearchSelect value={f.section ?? ''} allowCustom options={sections.map((x) => ({ value: x.section, label: s.section(x) }))} onChange={pickSection} /></div>
          <div><label>{t('cutover.t.status')}</label><SearchSelect value={f.status ?? 'todo'} options={STATUSES.map((x) => ({ value: x, label: t(`cutover.status.${x}`) }))} onChange={(v) => set('status')(v || 'todo')} /></div>
          <div><label>{t('cutover.t.kind')}</label><SearchSelect value={f.kind ?? 'manual'} options={KINDS.map((x) => ({ value: x, label: t(`cutover.kind.${x}`) }))} onChange={(v) => set('kind')(v || 'manual')} /></div>
          <div><label>{t('cutover.t.team')}</label><SearchSelect value={f.team ?? ''} allowCustom clearable options={(d.teams as string[]).map((x) => ({ value: x, label: x }))} onChange={(v) => set('team')(v ?? '')} /></div>
          <div data-co-f="owner"><label>{t('cutover.t.owner')}</label><SearchSelect value={f.owner ?? ''} allowCustom clearable options={people.map((u) => ({ value: u.username, label: u.name || u.username, mono: u.username }))} onChange={(v) => set('owner')(v ?? '')} /></div>
          <div><label>{t('cutover.t.minutes')}</label><Input type="number" min={0} value={f.minutes ?? 0} onChange={(e) => set('minutes')(Number(e.target.value) || 0)} data-co-f="minutes" /></div>
          {inWindow
            ? <div><label>{t('cutover.t.after')}</label><Input value={f.after ?? ''} placeholder={t('cutover.t.afterHint')} onChange={(e) => set('after')(e.target.value)} data-co-f="after" /></div>
            : <div><label>{t('cutover.t.due')}</label><DateTimePicker value={f.due_local ?? toPicker(f.due)} onChange={(v) => set('due_local')(v)} /></div>}
          {f.timeline && <div className="wide"><Line>{t('cutover.t.planned')}: {plus(f.timeline.start)} → {plus(f.timeline.end)}{f.timeline.start_at ? ` · ${local(f.timeline.start_at)} → ${local(f.timeline.end_at)}` : ''}</Line></div>}
          {(f.started_at || f.finished_at) && <div className="wide"><Line>{f.started_at ? `${t('cutover.t.started')} ${local(f.started_at)}` : ''}{f.finished_at ? ` · ${t('cutover.t.finished')} ${local(f.finished_at)}` : ''}</Line></div>}
          <div className="wide"><label>{t('cutover.t.comments')}</label><Area value={f.comments ?? ''} onChange={(e) => set('comments')(e.target.value)} /></div>
        </Fields>
        {state.error && <Banner $tone="error">{state.error}</Banner>}
        <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
          {f.id && <Button $size="sm" $variant="ghost" disabled={state.busy} onClick={remove} data-co-remove>{t('cutover.remove')}</Button>}
          <Button $size="sm" disabled={state.busy || !titled} onClick={save} data-co-save>{t('cutover.save')}</Button>
        </div>
      </div>
    </Box>
  )
}
