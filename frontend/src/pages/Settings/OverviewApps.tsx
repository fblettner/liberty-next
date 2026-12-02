// Liberty → Overview: an application removed from this installation, or one of the delivery added — the "…" of an
// application's card (Remove the application…) and the "Not installed here" section (+ Add). The page asks with the
// facts (GET /admin/applications: what goes or comes, where the data stays, what uses it), then starts the framework's
// job (liberty-app-remove / liberty-app-add, POST /admin/jobs/{id}/run) and follows it in the shared window
// (services/follow, common/FollowWindow); the overview and the menus are read again when it ends. Logic in
// services/applications.ts, tested.
import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { MoreHorizontal, Plus, Trash2, Workflow } from 'lucide-react'
import { api, ApiError } from '../../api/client'
import { Button, PortalPanel, useModals } from '../../common'
import { follow } from '../../services/follow'
import { partLines, runState, type AppLine, type Applications } from '../../services/applications'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import { colors, fontSize, fonts, radius } from '../../theme'

const More = styled.button`
  position: absolute; right: 12px; bottom: 12px; display: inline-flex; align-items: center; justify-content: center; width: 30px; height: 26px;
  border-radius: ${radius.md}; border: 1px solid ${colors.border}; background: ${colors.bg.input}; color: ${colors.text.secondary}; cursor: pointer;
  &:hover { color: ${colors.text.primary}; border-color: ${colors.blue.border}; }`
const Item = styled.button<{ $danger?: boolean }>`
  display: flex; align-items: center; gap: 8px; width: 100%; padding: 8px 14px; border: none; background: none; cursor: pointer; text-align: left;
  font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${(p) => (p.$danger ? colors.red.main : colors.text.primary)};
  &:hover { background: var(--hover-subtle); }`
const Lines = styled.div`display: flex; flex-direction: column; margin: 8px 0;
  & > div { display: flex; justify-content: space-between; gap: 16px; padding: 5px 0; border-bottom: 1px solid ${colors.border}; font-size: ${fontSize.sm}; }
  & span { color: ${colors.text.muted}; font-variant-numeric: tabular-nums; }`
const Note = styled.div<{ $tone: 'blue' | 'orange' }>`margin-top: 8px; padding: 8px 10px; border-radius: ${radius.md}; font-size: ${fontSize.sm};
  color: ${(p) => colors[p.$tone].main}; background: ${(p) => colors[p.$tone].bg}; border: 1px solid ${(p) => colors[p.$tone].border};`
const Off = styled.div`
  display: flex; flex-direction: column; gap: 8px; padding: 14px 16px; border-radius: ${radius.lg}; border: 1.5px dashed ${colors.border}; font-family: ${fonts.sans};
  & .name { display: flex; align-items: center; gap: 8px; font-size: ${fontSize.md}; font-weight: 600; color: ${colors.text.primary}; }
  & .name code { font-family: ${fonts.mono}; font-size: ${fontSize.sm}; color: ${colors.text.muted}; font-weight: 400; }
  & .tag { font-size: ${fontSize.micro}; padding: 1px 8px; border-radius: 999px; border: 1px solid ${colors.border}; color: ${colors.text.muted}; font-weight: 400; }
  & .tag.warn { color: ${colors.orange.main}; border-color: ${colors.orange.border}; background: ${colors.orange.bg}; }
  & .what { font-size: ${fontSize.sm}; color: ${colors.text.muted}; }`

/** The applications this installation may add or remove, read again when a job ends. */
export function useApplications() {
  const [data, setData] = useState<Applications | null>(null)
  const load = useCallback(() => { api.get<Applications>('/admin/applications').then(setData).catch(() => setData(null)) }, [])
  useEffect(load, [load])
  return { data, reload: load }
}

/** Start the framework's job for *app* and follow it; *done* when it ends (or is sent to the background). */
function useRunJob(done: () => void) {
  const { refresh } = useWorkspace()
  const modals = useModals()
  return async (job: 'liberty-app-add' | 'liberty-app-remove', step: 'add' | 'remove', app: string, title: string) => {
    let runId: string
    try {
      runId = (await api.post<{ run_id: string }>(`/admin/jobs/${job}/run`, { op_kwargs: { [step]: { application: app } } })).run_id
    } catch (e) {
      await modals.alert({ title, message: e instanceof ApiError ? e.message : String(e) })
      return
    }
    await follow({ key: `${job}:${app}`, title, poll: async () => runState(await api.get(`/admin/jobs/runs/${encodeURIComponent(runId)}`)) })
    refresh()                // its menu, screens, connectors came or went
    done()
  }
}

/** A part's name: its word when the framework knows the file, else the file's own name. */
function usePartName() {
  const { t, i18n } = useTranslation()
  return (part: string) => (i18n.exists(`overview.part.${part}`) ? t(`overview.part.${part}`) : part)
}

/** What an application holds or brings, line by line. */
function PartsList({ line }: { line: AppLine }) {
  const name = usePartName()
  return <Lines>{partLines(line.parts).map((p) => <div key={p.part}>{name(p.part)}<span>{p.n}</span></div>)}</Lines>
}

/** The "…" of an installed application's card: open it in the Studio, or remove it. */
export function AppMore({ app, line, onStudio, onDone }: { app: string; line: AppLine | undefined; onStudio: () => void; onDone: () => void }) {
  const { t } = useTranslation()
  const modals = useModals()
  const [open, setOpen] = useState(false)
  const btn = useRef<HTMLButtonElement>(null)
  const run = useRunJob(onDone)
  const remove = async () => {
    setOpen(false)
    if (!line) return
    const title = t('overview.removeTitle', { app })
    if (line.parts.dependents.length) {
      await modals.alert({ title, message: <>{t('overview.removeUsed', { app })}<Lines>{line.parts.dependents.slice(0, 12).map((d) => <div key={d}>{d}</div>)}</Lines></> })
      return
    }
    const ok = await modals.confirm({
      title, variant: 'danger', confirmLabel: t('overview.removeConfirm'),
      message: (
        <>
          <div>{t('overview.removeLead')}</div>
          <PartsList line={line} />
          <Note $tone="blue">{line.data?.length ? t('overview.dataKept', { pools: line.data.join(', ') }) : t('overview.noData')} {t('overview.notBack')}</Note>
          {line.parts.shared.length > 0 && <Note $tone="orange">{t('overview.sharedKept', { count: line.parts.shared.length })}</Note>}
        </>
      ),
    })
    if (ok) await run('liberty-app-remove', 'remove', app, t('overview.removing', { app }))
  }
  return (
    <>
      <More ref={btn} type="button" aria-label={t('overview.more')} title={t('overview.more')} onClick={(e) => { e.stopPropagation(); setOpen((o) => !o) }} data-app-more={app}>
        <MoreHorizontal size={15} />
      </More>
      {open && (
        <PortalPanel triggerRef={btn} minWidth={220} roomBelow={120} onDismiss={() => setOpen(false)}>
          <Item type="button" onClick={() => { setOpen(false); onStudio() }}><Workflow size={14} /> {t('overview.openInStudio')}</Item>
          <Item type="button" $danger disabled={!line} onClick={() => void remove()} data-app-remove={app}><Trash2 size={14} /> {t('overview.removeApp')}</Item>
        </PortalPanel>
      )}
    </>
  )
}

/** The applications of the delivery this installation does not hold (optional, or removed here): each with + Add. */
export function NotInstalled({ lines, onDone }: { lines: AppLine[]; onDone: () => void }) {
  const { t } = useTranslation()
  const modals = useModals()
  const name = usePartName()
  const run = useRunJob(onDone)
  const add = async (line: AppLine) => {
    const title = t('overview.addTitle', { app: line.app })
    const ok = await modals.confirm({
      title, confirmLabel: t('overview.add'),
      message: (
        <>
          <div>{t('overview.addLead')}</div>
          <PartsList line={line} />
          {line.parts.pools.length > 0 && <Note $tone="orange">{t('overview.addDatabase', { pools: line.parts.pools.join(', ') })}</Note>}
        </>
      ),
    })
    if (ok) await run('liberty-app-add', 'add', line.app, t('overview.adding', { app: line.app }))
  }
  return (
    <>
      {lines.map((line) => {
        const parts = partLines(line.parts)
        return (
          <Off key={line.app} data-app-addable={line.app}>
            <div className="name">{line.label}{line.label !== line.app && <code>{line.app}</code>}
              <span className="tag">{line.removed ? t('overview.removedHere') : t('overview.optional')}</span>
              {!line.covered && <span className="tag warn">{t('overview.notCovered')}</span>}</div>
            <div className="what">{parts.slice(0, 4).map((p) => `${p.n} ${name(p.part).toLowerCase()}`).join(' · ')}</div>
            {/* a licensed application the key does not cover would stay hidden once added: not offered */}
            <div><Button $variant="primary" $size="sm" disabled={!line.covered} title={line.covered ? undefined : t('overview.notCoveredHint')}
              onClick={() => void add(line)}><Plus size={13} /> {t('overview.add')}</Button></div>
          </Off>
        )
      })}
    </>
  )
}
