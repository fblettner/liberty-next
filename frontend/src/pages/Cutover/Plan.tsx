// One plan: its T0, end and state; four tabs — the overview, the tasks, the timeline, the runs — and its runbook as an
// Excel file. A run opened from the runs tab (or from a notification) shows its live board.
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { BarChart3, LayoutDashboard, Play, Table as TableIcon } from 'lucide-react'
import { Banner, Button, Centered, DateTimePicker, SearchSelect, useModals, ViewCards } from '../../common'
import { colors, fontSize, fonts } from '../../theme'
import { fromPicker, local, plus, say, STATES, toPicker, type CutoverApi, type Task } from '../../services/cutover'
import { Box, errorOf, Lab, Wrap } from './parts'
import Live from './Live'
import Overview from './Overview'
import Runs from './Runs'
import Tasks from './Tasks'
import Timeline from './Timeline'

type Tab = 'overview' | 'tasks' | 'timeline' | 'runs'
const TAB_KEY = 'liberty.cutover.tab'
const TAB_ICON = { overview: LayoutDashboard, tasks: TableIcon, timeline: BarChart3, runs: Play }
const TAB_TONE = { overview: colors.green.main, tasks: colors.blue.main, timeline: colors.purple.main, runs: colors.orange.main }

/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Plan({ api, fr, id, run, onBack }: { api: CutoverApi; fr: boolean; id: number; run: number | null; onBack: () => void }) {
  const { t } = useTranslation()
  const modals = useModals()
  const [st, setSt] = useState<{ data: any; error: string | null }>({ data: null, error: null })
  const [picked, setPicked] = useState<Task | null>(null)
  const [live, setLive] = useState<number | null>(run)
  const [people, setPeople] = useState<{ username: string; name: string }[]>([])
  const [tab, setTab] = useState<Tab>(() => { try { const x = localStorage.getItem(TAB_KEY) as Tab | null; return x && x in TAB_ICON ? x : 'overview' } catch { return 'overview' } })
  const pick = (x: Tab) => { setTab(x); try { localStorage.setItem(TAB_KEY, x) } catch { /* the choice is just not remembered */ } }
  const reload = useCallback((keep?: number) => {
    api.plan(id).then((data) => { setSt({ data, error: null }); setPicked(keep ? (data.tasks as Task[]).find((x) => x.id === keep) ?? null : null) })
      .catch((e) => setSt((s) => ({ ...s, error: errorOf(e) })))
  }, [api, id])
  useEffect(() => { reload() }, [reload])
  useEffect(() => { api.people().then((x) => setPeople(x.people ?? [])).catch(() => setPeople([])) }, [api])
  useEffect(() => { setLive(run) }, [run])
  if (live != null) return <Live api={api} fr={fr} id={live} onBack={() => { setLive(null); reload() }} />
  const d = st.data
  if (st.error && !d) return <Banner $tone="error">{st.error}</Banner>
  if (!d) return <Centered />
  const s = say(fr)
  const phases = d.plan.phases as any[]
  const fail = (e: unknown) => setSt((x) => ({ ...x, error: errorOf(e) }))
  const savePlan = (values: Record<string, unknown>) => api.savePlan(id, values).then(() => reload(picked?.id)).catch(fail)
  const del = async () => {
    if (!(await modals.confirm({ title: t('cutover.deletePlan'), message: t('cutover.confirmPlan', { name: d.plan.name, n: d.tasks.length }), confirmLabel: t('cutover.deletePlan'), variant: 'danger' }))) return
    api.deletePlan(id).then(onBack).catch(fail)
  }
  const excel = async () => {
    const XLSX = await import('xlsx')
    const rows = (d.tasks as Task[]).map((x) => ({
      [t('cutover.t.code')]: x.code, [t('cutover.t.phase')]: s.phase(phases[x.phase]), [t('cutover.t.section')]: s.section(x), [t('cutover.t.title')]: s.title(x),
      [t('cutover.t.team')]: x.team ?? '', [t('cutover.t.owner')]: x.owner ?? '', [t('cutover.t.kind')]: t(`cutover.kind.${x.kind}`), [t('cutover.t.minutes')]: x.minutes, [t('cutover.t.after')]: x.after,
      [t('cutover.t.planned')]: x.timeline ? (x.timeline.start_at ? `${local(x.timeline.start_at)} → ${local(x.timeline.end_at)}` : `${plus(x.timeline.start)} → ${plus(x.timeline.end)}`) : '',
      [t('cutover.t.due')]: local(x.due), [t('cutover.t.status')]: t(`cutover.status.${x.status}`), [t('cutover.t.started')]: local(x.started_at), [t('cutover.t.finished')]: local(x.finished_at), [t('cutover.t.comments')]: x.comments ?? '',
    }))
    const wb = XLSX.utils.book_new()
    XLSX.utils.book_append_sheet(wb, XLSX.utils.json_to_sheet(rows), t('cutover.tabs.tasks').slice(0, 31))
    XLSX.writeFile(wb, `cutover-${String(d.plan.name).replace(/[^\w.-]+/g, '_')}.xlsx`)
  }
  const items = (Object.keys(TAB_ICON) as Tab[]).map((k) => { const Icon = TAB_ICON[k]; return { id: k, label: t(`cutover.tabs.${k}`), desc: t(`cutover.tabsDesc.${k}`), icon: <Icon size={15} />, color: TAB_TONE[k] } })
  return (
    <Wrap>
      <div style={{ display: 'flex', gap: 12, alignItems: 'flex-end', flexWrap: 'wrap', flexShrink: 0 }} data-co-plan={d.plan.id}>
        <Button $size="sm" $variant="ghost" onClick={onBack}>← {t('cutover.back')}</Button>
        <div style={{ flex: 1, minWidth: 220, fontFamily: fonts.sans }}><div style={{ fontWeight: 700, fontSize: fontSize.md }}>{d.plan.name}</div>
          <div style={{ color: colors.text.muted, fontSize: fontSize.sm }}>{d.plan.t0 ? `T0 ${local(d.plan.t0)}` : t('cutover.noT0')}{d.plan.end_by ? ` · ${t('cutover.col.end')} ${local(d.plan.end_by)}` : ''}</div></div>
        <div style={{ width: 300 }}><Lab>{t('cutover.col.t0')}</Lab><DateTimePicker value={toPicker(d.plan.t0)} onChange={(v) => { if (v) savePlan({ t0: fromPicker(v) }) }} /></div>
        <div style={{ width: 300 }}><Lab>{t('cutover.col.end')}</Lab><DateTimePicker value={toPicker(d.plan.end_by)} onChange={(v) => { if (v) savePlan({ end_by: fromPicker(v) }) }} /></div>
        <div style={{ width: 160 }}><Lab>{t('cutover.col.state')}</Lab><SearchSelect value={d.plan.state} options={STATES.map((x) => ({ value: x, label: t(`cutover.state.${x}`) }))} onChange={(v) => { if (v) savePlan({ state: v }) }} /></div>
        <Button $size="sm" $variant="ghost" onClick={excel} data-co-excel>{t('cutover.excel')}</Button>
        <Button $size="sm" $variant="ghost" onClick={del}>{t('cutover.deletePlan')}</Button>
      </div>
      {st.error && <Banner $tone="error">{st.error}</Banner>}
      {d.summary.cycle?.length > 0 && <Banner $tone="warning">{t('cutover.cycle', { codes: d.summary.cycle.join(', ') })}</Banner>}
      <div data-co-tab={tab} style={{ flexShrink: 0 }}><ViewCards compact value={tab} onChange={pick} items={items} /></div>
      {tab === 'overview' && <Overview d={d} fr={fr} onTask={(x) => { setPicked(x); pick('tasks') }} />}
      {tab === 'tasks' && <Tasks api={api} d={d} fr={fr} people={people} picked={picked} setPicked={setPicked} reload={reload} />}
      {tab === 'timeline' && <Box style={{ flex: 1 }}><div style={{ overflow: 'auto', padding: 8 }}><Timeline d={d} fr={fr} /></div></Box>}
      {tab === 'runs' && <Runs api={api} d={d} fr={fr} onOpen={setLive} onPlanChanged={() => reload(picked?.id)} />}
    </Wrap>
  )
}
