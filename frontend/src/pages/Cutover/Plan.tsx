// One plan: its T0, end and state; five tabs — the overview, the tasks, the timeline, the runs, its people — its runbook as an
// Excel file — and, for who may change the plan, that runbook brought back once filled in Excel (ImportRunbook) — and
// the plan as a file another installation imports (Export). A run opened from the runs tab (or from a notification)
// shows its live board.
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { BarChart3, LayoutDashboard, Play, Table as TableIcon, Users } from 'lucide-react'
import { Banner, Button, Centered, DateTimePicker, SearchSelect, useModals, ViewCards } from '../../common'
import { colors, fontSize, fonts } from '../../theme'
import { useAuth } from '../../auth/AuthContext'
import { can } from '../../services/permissions'
import { fromPicker, local, STATES, toPicker, type CutoverApi, type Task } from '../../services/cutover'
import { errorOf, Lab, Wrap } from './parts'
import ImportRunbook from './ImportRunbook'
import Live from './Live'
import Overview from './Overview'
import Resources from './Resources'
import Runs from './Runs'
import Tasks from './Tasks'
import Timeline from './Timeline'

type Tab = 'overview' | 'tasks' | 'timeline' | 'runs' | 'resources'
const TAB_KEY = 'liberty.cutover.tab'
const TAB_ICON = { overview: LayoutDashboard, tasks: TableIcon, timeline: BarChart3, runs: Play, resources: Users }
// the people's tone: the theme's other violet (the assistant's accent), apart from the timeline's purple
const TAB_TONE = { overview: colors.green.main, tasks: colors.blue.main, timeline: colors.purple.main, runs: colors.orange.main, resources: colors.ai.main }

/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Plan({ api, fr, id, run, onBack }: { api: CutoverApi; fr: boolean; id: number; run: number | null; onBack: () => void }) {
  const { t } = useTranslation()
  const modals = useModals()
  const { user } = useAuth()
  const [st, setSt] = useState<{ data: any; error: string | null }>({ data: null, error: null })
  const [picked, setPicked] = useState<Task | null>(null)
  const [live, setLive] = useState<number | null>(run)
  const [importing, setImporting] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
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
  const fail = (e: unknown) => setSt((x) => ({ ...x, error: errorOf(e) }))
  const savePlan = (values: Record<string, unknown>) => api.savePlan(id, values).then(() => reload(picked?.id)).catch(fail)
  const del = async () => {
    if (!(await modals.confirm({ title: t('cutover.deletePlan'), message: t('cutover.confirmPlan', { name: d.plan.name, n: d.tasks.length }), confirmLabel: t('cutover.deletePlan'), variant: 'danger' }))) return
    api.deletePlan(id).then(onBack).catch(fail)
  }
  // the runbook is built by the server (styled, grouped, a status list, a summary with formulas — what the browser's
  // xlsx library cannot write), in the page's language and the reader's time zone
  const excel = () => api.runbook(id, d.plan.name, fr ? 'fr' : 'en', Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC').catch(fail)
  // bringing a filled runbook back changes the plan: who may change it (the server checks it again)
  const mayChange = can(user, `cutover:${d.plan.app}:change`)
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
        {mayChange && <Button $size="sm" $variant="ghost" onClick={() => { setNotice(null); setImporting(true) }} title={t('cutover.runbook.openHint')} data-co-runbook-open>{t('cutover.runbook.open')}</Button>}
        <Button $size="sm" $variant="ghost" onClick={() => api.exportPlan(id, d.plan.name).catch(fail)} title={t('cutover.exportHint')} data-co-export>{t('cutover.export')}</Button>
        <Button $size="sm" $variant="ghost" onClick={del}>{t('cutover.deletePlan')}</Button>
      </div>
      {st.error && <Banner $tone="error">{st.error}</Banner>}
      {notice && <Banner $tone="ok" data-co-runbook-applied>{notice}</Banner>}
      {d.summary.cycle?.length > 0 && <Banner $tone="warning">{t('cutover.cycle', { codes: d.summary.cycle.join(', ') })}</Banner>}
      <div data-co-tab={tab} style={{ flexShrink: 0 }}><ViewCards compact value={tab} onChange={pick} items={items} /></div>
      {tab === 'overview' && <Overview d={d} fr={fr} onTask={(x) => { setPicked(x); pick('tasks') }} />}
      {tab === 'tasks' && <Tasks api={api} d={d} fr={fr} people={people} picked={picked} setPicked={setPicked} reload={reload} />}
      {tab === 'timeline' && <Timeline d={d} fr={fr} onTask={(x) => { setPicked(x); pick('tasks') }} />}
      {tab === 'runs' && <Runs api={api} d={d} fr={fr} onOpen={setLive} onPlanChanged={() => reload(picked?.id)} />}
      {tab === 'resources' && <Resources api={api} d={d} fr={fr} people={people} mayChange={mayChange} reload={() => reload(picked?.id)} onTask={(x) => { setPicked(x); pick('tasks') }} />}
      {importing && <ImportRunbook api={api} id={id} fr={fr} onClose={() => setImporting(false)}
        onApplied={(r) => { setImporting(false); setNotice(t('cutover.runbook.applied', { n: r.tasks })); reload(picked?.id) }} />}
    </Wrap>
  )
}
