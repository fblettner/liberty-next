// Liberty → New application: one page that makes an application from nothing, in six stages drawn as a strip — its
// name, where its data lives (a new PostgreSQL database, a pool that exists, another database), its tables (typed, from a
// file's header, read from the database), a screen per table, its menu, then Create (who may open it
// is said in Access, where a role may open several applications). Every
// stage only describes; Create runs the calls one after the other and shows each as it runs (✓ / ● / ○ / ✗), a failure
// stopping there with what was already done said. Each call is a route that already does the work (pools/create-database,
// tables/apply, assistant/scaffold) but the application's base (POST /admin/applications/new). Logic in
// services/newApplication.ts (tested), shapes in types/newApplication.ts.
import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import styled from '@emotion/styled'
import { AppWindow, Database, LayoutGrid, ListTree, Rocket, Table2, Workflow } from 'lucide-react'
import { api, ApiError, apiUpload } from '../../../api/client'
import { Banner, Button, Card, Centered, HeaderActions, SpinnerRing, StageStrip, type FrameworkEnums, type JsonSchema, type StageView } from '../../../common'
import { useDirtyGuard } from '../../../tabs/dirtyGuard'
import { useWorkspace } from '../../../workspace/WorkspaceContext'
import { newPassword, postgresPools } from '../../../services/newDatabase'
import { draftProblems, emptyDraft, menuOrder, planSteps, resultLines, stepRequest } from '../../../services/newApplication'
import { poolFigures } from '../../../services/poolUrl'
import type { KnownNames, NewAppDraft, PlanStep, StageId, StepState } from '../../../types/newApplication'
import { colors, fontSize } from '../../../theme'
import ApplicationStage from './ApplicationStage'
import DatabaseStage from './DatabaseStage'
import TablesStage from './TablesStage'
import ScreensStage from './ScreensStage'
import MenuStage from './MenuStage'
import CreateStage, { type RunState } from './CreateStage'

const Wrap = styled.div`display: flex; flex-direction: column; gap: 4px; max-width: 1500px; min-width: 0;`
const Body = styled(Card)`padding: 16px; display: flex; flex-direction: column; gap: 14px; min-width: 0;`
const Muted = styled.span`color: ${colors.text.muted}; font-size: ${fontSize.sm};`

type Pools = Record<string, Record<string, unknown>>
interface Loaded { known: KnownNames; pools: Pools; schema: JsonSchema; enums: FrameworkEnums }

export default function NewApplication() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { refresh } = useWorkspace()
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [draft, setDraft] = useState<NewAppDraft | null>(null)
  const [stage, setStage] = useState<StageId>('application')
  const [run, setRun] = useState<RunState | null>(null)
  const files = useRef(new Map<string, File>())             // a table started from a file: the file, for its rows

  useEffect(() => {
    Promise.all([
      api.get<{ connectors: Record<string, unknown> }>('/admin/config/connectors/parsed'),
      api.get<{ menus: Record<string, unknown> }>('/admin/config/menus/parsed'),
      api.get<{ pools: Pools }>('/admin/config/pools'),
      api.get<{ pool: JsonSchema; framework_enums: FrameworkEnums }>('/admin/config/schema'),
    ]).then(([c, m, p, s]) => {
      const known: KnownNames = {
        connectors: Object.keys(c.connectors), menus: Object.keys(m.menus), pools: Object.keys(p.pools),
        postgres: postgresPools(p.pools),
      }
      setLoaded({ known, pools: p.pools, schema: s.pool, enums: s.framework_enums })
      setDraft(emptyDraft(known, () => newPassword()))
    }).catch((e) => setError(e instanceof ApiError ? (e.status === 403 ? t('settings.superuserRequired') : e.message) : String(e)))
  }, [t])

  const problems = useMemo(() => (draft && loaded ? draftProblems(draft, loaded.known) : []), [draft, loaded])
  const started = run != null
  const touched = !!draft && (!!draft.app.trim() || !!draft.label.trim() || draft.tables.length > 0)
  useDirtyGuard((touched && !started) || (run?.running ?? false))   // asks before closing what was described, or a Create running

  if (error) return <Banner $tone="error">{error}</Banner>
  if (!draft || !loaded) return <Centered />
  const { known } = loaded
  const update = (fn: (d: NewAppDraft) => NewAppDraft) => setDraft((d) => (d ? fn(d) : d))

  const create = async () => {
    const snapshot = draft
    const steps = planSteps(snapshot)
    setStage('create')
    setRun({ steps, states: {}, notes: {}, failed: null, running: true })
    const mark = (id: string, state: StepState, notes?: RunState['notes'][string]) =>
      setRun((r) => (r ? { ...r, states: { ...r.states, [id]: state }, notes: notes ? { ...r.notes, [id]: notes } : r.notes } : r))
    let created: Record<string, unknown> | null = null
    for (const step of steps) {
      mark(step.id, 'running')
      try {
        const answer = await runStep(step, snapshot, created)
        if (step.kind === 'database') created = ((answer ?? {}) as { pool?: Record<string, unknown> }).pool ?? null
        mark(step.id, 'done', resultLines(step, answer))
      } catch (e) {
        const message = e instanceof ApiError ? e.message : String(e)
        setRun((r) => (r ? { ...r, states: { ...r.states, [step.id]: 'failed' }, failed: { id: step.id, message }, running: false } : r))
        refresh()
        return
      }
    }
    setRun((r) => (r ? { ...r, running: false } : r))
    refresh()                                                     // the menus, screens and connectors of the new application
  }
  const runStep = async (step: PlanStep, d: NewAppDraft, created: Record<string, unknown> | null): Promise<unknown> => {
    if (step.kind === 'load') {
      const table = d.tables.find((x) => x.id === step.table)
      const file = table ? files.current.get(table.id) : undefined
      if (!table || !file) throw new Error(t('newApp.problem.fileGone'))
      return apiUpload('/admin/config/tables/load', file, 'file', { connector: d.app.trim(), table: table.name.trim(), replace: 'false' })
    }
    const req = stepRequest(step, d, { created })
    if (!req) return null
    return req.method === 'PUT' ? api.put(req.path, req.body) : api.post(req.path, req.body)
  }

  const baseDone = run?.states.base === 'done'
  const finished = !!run && !run.running && !run.failed
  const studio = () => navigate(`/liberty/studio?app=${encodeURIComponent(draft.app.trim())}`)

  // ── the strip: what each stage holds ──────────────────────────────────────────────────────────────────────────────
  const warn = (s: StageId) => problems.some((p) => p.stage === s)
  const db = draft.database
  const dbWhat = db.mode === 'new' ? t('newApp.db.new') : db.mode === 'existing' ? t('newApp.db.existing') : t('newApp.db.other')
  const dbMore = db.mode === 'new' ? (db.adminPool ? t('newApp.db.onServerOf', { pool: db.adminPool }) : '')
    : db.mode === 'existing' ? db.pool : [poolFigures(db.poolConfig).dialect, db.poolName].filter(Boolean).join(' · ')
  const shown = menuOrder(draft)
  const read = draft.tables.filter((x) => x.source === 'database').length
  const runDone = run ? Object.values(run.states).filter((s) => s === 'done').length : 0
  const stages: StageView[] = [
    { id: 'application', tone: 'blue', icon: <AppWindow size={15} />, title: t('newApp.stage.application'),
      what: draft.label.trim() || t('newApp.stage.noName'), more: draft.app.trim(), warn: warn('application') },
    { id: 'database', tone: 'blue', icon: <Database size={15} />, title: t('newApp.stage.database'), what: dbWhat, more: dbMore, warn: warn('database') },
    { id: 'tables', tone: 'green', icon: <Table2 size={15} />, title: t('newApp.stage.tables'), what: t('newApp.tables.count', { count: draft.tables.length }),
      more: draft.tables.length ? t('newApp.tables.split', { made: draft.tables.length - read, read }) : '', warn: warn('tables') },
    { id: 'screens', tone: 'green', icon: <LayoutGrid size={15} />, title: t('newApp.stage.screens'), what: t('newApp.screens.count', { count: shown.length }),
      more: shown.length ? t('newApp.screens.each') : '' },
    { id: 'menu', tone: 'purple', icon: <ListTree size={15} />, title: t('newApp.stage.menu'), what: t('newApp.menu.count', { count: shown.length }),
      more: draft.menu.folders.length ? t('newApp.menu.folders', { count: draft.menu.folders.length }) : '', warn: warn('menu') },
    { id: 'create', tone: 'orange', icon: <Rocket size={15} />, title: t('newApp.stage.create'),
      what: run ? t('newApp.create.progress', { done: runDone, total: run.steps.length }) : t('newApp.create.review'),
      more: run?.failed ? t('newApp.create.failedShort') : finished ? t('newApp.create.doneShort') : problems.length ? t('newApp.create.toFix', { count: problems.length }) : t('newApp.create.ready'),
      warn: !!run?.failed || (!run && problems.length > 0) },
  ]

  return (
    <Wrap data-new-application>
      <HeaderActions>
        {!started && problems.length > 0 && <Muted>{t('newApp.create.toFix', { count: problems.length })}</Muted>}
        {(finished || (run?.failed && baseDone)) && (
          <Button $variant={finished ? 'primary' : 'ghost'} $size="sm" onClick={studio} data-new-app-studio><Workflow size={13} /> {t('overview.openInStudio')}</Button>
        )}
        {!finished && (
          <Button $variant="primary" $size="sm" disabled={started || problems.length > 0} onClick={() => void create()} data-new-app-create>
            {run?.running ? <SpinnerRing size={13} thickness={2} /> : <Rocket size={13} />} {t('newApp.create.button')}
          </Button>
        )}
      </HeaderActions>
      {/* six stages: compact cards, so the strip fits a laptop's width instead of scrolling */}
      <StageStrip compact stages={stages} current={stage} onPick={(id) => setStage(id as StageId)} />
      {started && stage !== 'create' && <Banner $tone="info">{t('newApp.create.frozen')}</Banner>}
      <Body>
        <fieldset disabled={started && stage !== 'create'} style={{ border: 0, margin: 0, padding: 0, minWidth: 0, display: 'contents' }}>
          {stage === 'application' && <ApplicationStage draft={draft} update={update} known={known} problems={problems} />}
          {stage === 'database' && <DatabaseStage draft={draft} update={update} known={known} pools={loaded.pools} schema={loaded.schema} enums={loaded.enums} problems={problems} />}
          {stage === 'tables' && <TablesStage draft={draft} update={update} files={files.current} problems={problems} />}
          {stage === 'screens' && <ScreensStage draft={draft} update={update} />}
          {stage === 'menu' && <MenuStage draft={draft} update={update} problems={problems} />}
          {stage === 'create' && <CreateStage draft={draft} run={run} problems={problems} onStage={setStage} onStudio={studio} />}
        </fieldset>
      </Body>
    </Wrap>
  )
}
