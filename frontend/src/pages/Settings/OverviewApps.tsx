// Liberty → Overview: an application removed from this installation, or one of the delivery added — the "…" of an
// application's card (its page, the Studio, Remove the application…) and an application's page (Install / Remove,
// pages/Settings/Applications/ApplicationPage.tsx). The page asks with the facts (GET /admin/applications: what goes or
// comes, where the data stays, what uses it), then starts the framework's job (liberty-app-remove / liberty-app-add,
// POST /admin/jobs/{id}/run) and follows it in the shared window (services/follow, common/FollowWindow); when it ends,
// every page that shows the applications reads them again (APPS_CHANGED). Logic in services/applications.ts, tested.
import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Info, MoreHorizontal, Trash2, Workflow } from 'lucide-react'
import { api, ApiError } from '../../api/client'
import { PortalPanel, useModals } from '../../common'
import { follow } from '../../services/follow'
import { partLines, runState, type AppLine, type Applications } from '../../services/applications'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import { useAuth } from '../../auth/AuthContext'
import { colors, fontSize, fonts, radius } from '../../theme'

/** Sent on `window` when an application was added or removed: the overview and the applications' pages read again. */
export const APPS_CHANGED = 'liberty:applications-changed'

/** *fn* each time an application was added or removed. */
export function useAppsChanged(fn: () => void) {
  const latest = useRef(fn)
  latest.current = fn
  useEffect(() => {
    const on = () => latest.current()
    window.addEventListener(APPS_CHANGED, on)
    return () => window.removeEventListener(APPS_CHANGED, on)
  }, [])
}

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

/** The applications this installation may add or remove, read again when one was added or removed. */
export function useApplications() {
  const [data, setData] = useState<Applications | null>(null)
  const load = useCallback(() => { api.get<Applications>('/admin/applications').then(setData).catch(() => setData(null)) }, [])
  useEffect(load, [load])
  useAppsChanged(load)
  return { data, reload: load }
}

/** Start the framework's job for *app* and follow it; when it ends (or is sent to the background) the menus are read
 *  again and APPS_CHANGED is sent. */
function useRunJob() {
  const { refresh } = useWorkspace()
  const modals = useModals()
  return async (job: 'liberty-app-add' | 'liberty-app-remove' | 'liberty-app-import', step: 'add' | 'remove' | 'import',
    key: string, kwargs: Record<string, string>, title: string) => {
    let runId: string
    try {
      runId = (await api.post<{ run_id: string }>(`/admin/jobs/${job}/run`, { op_kwargs: { [step]: kwargs } })).run_id
    } catch (e) {
      await modals.alert({ title, message: e instanceof ApiError ? e.message : String(e) })
      return
    }
    await follow({ key: `${job}:${key}`, title, poll: async () => runState(await api.get(`/admin/jobs/runs/${encodeURIComponent(runId)}`)) })
    refresh()                // its menu, screens, connectors came or went
    window.dispatchEvent(new Event(APPS_CHANGED))
  }
}

/** Import (or upgrade) an application from a package already uploaded and checked (ImportAppModal): the framework's job
 *  liberty-app-import, followed like the others. */
export function useImportApplication() {
  const { t } = useTranslation()
  const run = useRunJob()
  return (pkg: string, app: string, trustCode: boolean, allowOlder = false) =>
    run('liberty-app-import', 'import', app,
      { package: pkg, trust_code: trustCode ? 'true' : 'false', allow_older: allowOlder ? 'true' : 'false' }, t('appPackage.importing', { app }))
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

/** Remove an installed application: what it takes and what stays asked first (what uses it refuses), then the job. */
export function useRemoveApplication() {
  const { t } = useTranslation()
  const modals = useModals()
  const run = useRunJob()
  return async (line: AppLine) => {
    const app = line.app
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
    if (ok) await run('liberty-app-remove', 'remove', app, { application: app }, t('overview.removing', { app }))
  }
}

/** Add an application of the delivery: what it brings asked first, then the job (its install jobs follow). */
export function useAddApplication() {
  const { t } = useTranslation()
  const modals = useModals()
  const run = useRunJob()
  return async (line: AppLine) => {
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
    if (ok) await run('liberty-app-add', 'add', line.app, { application: line.app }, t('overview.adding', { app: line.app }))
  }
}

/** The "…" of an installed application's card: its page, the Studio, or remove it (when it may be removed: *line*). */
export function AppMore({ app, line, onAbout, onStudio }: { app: string; line: AppLine | undefined; onAbout: () => void; onStudio: () => void }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const btn = useRef<HTMLButtonElement>(null)
  const remove = useRemoveApplication()
  const superuser = !!useAuth().user?.is_superuser   // removing an application is a superuser's
  return (
    <>
      <More ref={btn} type="button" aria-label={t('overview.more')} title={t('overview.more')} onClick={(e) => { e.stopPropagation(); setOpen((o) => !o) }} data-app-more={app}>
        <MoreHorizontal size={15} />
      </More>
      {open && (
        <PortalPanel triggerRef={btn} minWidth={220} roomBelow={150} onDismiss={() => setOpen(false)}>
          <Item type="button" onClick={() => { setOpen(false); onAbout() }} data-app-about={app}><Info size={14} /> {t('appStore.about')}</Item>
          <Item type="button" onClick={() => { setOpen(false); onStudio() }}><Workflow size={14} /> {t('overview.openInStudio')}</Item>
          {line && superuser && <Item type="button" $danger onClick={() => { setOpen(false); void remove(line) }} data-app-remove={app}><Trash2 size={14} /> {t('overview.removeApp')}</Item>}
        </PortalPanel>
      )}
    </>
  )
}
