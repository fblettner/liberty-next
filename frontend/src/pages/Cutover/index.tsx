// The cutover plans of an application (route /cutover/<app>): the plans of the environment picked, a new one from the
// application's templates, one imported from another installation's file, one plan opened. A notification's link
// (?run=<id>) opens that run's live board.
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { CalendarClock } from 'lucide-react'
import { Banner, Button, Centered, PageLayout, Panel } from '../../common'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import { cutoverApi, local, runOf } from '../../services/cutover'
import { errorOf, Line, Scroll, Table, Tag } from './parts'
import CreatePlan from './CreatePlan'
import ImportPlan from './ImportPlan'
import Plan from './Plan'

/* eslint-disable @typescript-eslint/no-explicit-any */
export default function CutoverPage({ app }: { app: string }) {
  const { t, i18n } = useTranslation()
  const fr = i18n.language.startsWith('fr')
  const api = useMemo(() => cutoverApi(app), [app])
  const { currentPool } = useWorkspace()
  const [open, setOpen] = useState<{ plan: number; run: number | null } | null>(null)
  const [creating, setCreating] = useState(false)
  const [importing, setImporting] = useState(false)
  const [nonce, setNonce] = useState(0)
  const [st, setSt] = useState<{ data: any; error: string | null }>({ data: null, error: null })
  const askedRun = useMemo(() => runOf(window.location.search), [])
  useEffect(() => {
    if (open != null) return
    api.plans().then((data) => setSt({ data, error: null })).catch((e) => setSt({ data: null, error: errorOf(e) }))
  }, [api, open, nonce, currentPool])
  useEffect(() => { setOpen(null) }, [currentPool])
  // a notification's link: open the run it names, in its plan
  useEffect(() => {
    if (!askedRun) return
    api.run(askedRun).then((r) => setOpen({ plan: r.plan.id, run: askedRun })).catch(() => undefined)
  }, [api, askedRun])
  return (
    <PageLayout icon={<CalendarClock size={18} />} title={t('cutover.title')} description={t('cutover.description')}
      headerRight={open == null ? <span style={{ display: 'inline-flex', gap: 8 }}><Button $size="sm" $variant="ghost" onClick={() => setNonce((n) => n + 1)}>{t('cutover.refresh')}</Button>
        <Button $size="sm" $variant="ghost" onClick={() => setImporting(true)} data-co-import-open>{t('cutover.import.open')}</Button>
        <Button $size="sm" onClick={() => setCreating(true)} data-co-new>{t('cutover.newPlan')}</Button></span> : undefined}>
      {open != null ? <Plan api={api} fr={fr} id={open.plan} run={open.run} onBack={() => setOpen(null)} /> : (
        <Scroll>
          {st.error && <Banner $tone="error">{st.error}</Banner>}
          {!st.data && !st.error && <Centered />}
          {st.data && (
            <Panel data-co-plans={st.data.plans.length} title={t('cutover.plans')} badge={st.data.environment || ''} wide flush>
              {st.data.plans.length === 0 ? <div style={{ padding: 14 }}><Line>{t('cutover.none')}</Line></div> : (
                <Table><thead><tr><th>{t('cutover.col.name')}</th><th>{t('cutover.col.template')}</th><th>{t('cutover.col.t0')}</th><th>{t('cutover.col.end')}</th><th className="num">{t('cutover.col.tasks')}</th><th className="num">{t('cutover.col.done')}</th><th>{t('cutover.col.state')}</th></tr></thead>
                  <tbody>{st.data.plans.map((x: any) => (
                    <tr key={x.id} className="row" onClick={() => setOpen({ plan: x.id, run: null })} data-co-open={x.id}>
                      <td style={{ fontWeight: 600 }}>{x.name}</td><td className="muted">{x.template ?? ''}</td><td>{local(x.t0)}</td><td>{local(x.end_by)}</td>
                      <td className="num">{x.tasks}</td><td className="num">{x.done}{x.review ? <Tag $tone="orange" style={{ marginLeft: 6 }}>{x.review}</Tag> : null}</td>
                      <td><Tag $tone={x.state === 'running' ? 'blue' : x.state === 'done' ? 'green' : x.state === 'cancelled' ? 'muted' : 'purple'}>{t(`cutover.state.${x.state}`)}</Tag></td>
                    </tr>))}</tbody></Table>)}
            </Panel>)}
        </Scroll>)}
      {importing && <ImportPlan api={api} app={app} onClose={() => setImporting(false)} onMade={(id) => { setImporting(false); setOpen({ plan: id, run: null }) }} />}
      {creating && <CreatePlan api={api} onClose={() => setCreating(false)} onMade={(id) => { setCreating(false); setOpen({ plan: id, run: null }) }} />}
    </PageLayout>
  )
}
