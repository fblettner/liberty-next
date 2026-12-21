// Liberty → Applications: the picked application's page — what can be done (Install / Upgrade to x / Go back), its facts
// (installed, on offer and from where, licence, what it needs, its database), then four tabs: About (its catalogue:
// pitch, description, points, pictures, figures), What changes (the import's check of the version on offer), Versions
// (those kept in the library) and History and logs (its installs and upgrades, each run's log).
// GET /admin/applications/{app}/catalog · …/database · …/history · POST …/library/{file}/check · /admin/jobs/runs/{id}.
import { Fragment, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { ArrowUpCircle, Code2, Download, ExternalLink, FileArchive, RotateCcw, ScrollText, Trash2, Workflow } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { api, apiDownload, ApiError } from '../../../api/client'
import { Banner, Button, SpinnerRing, Tag } from '../../../common'
import { colors, fontSize, fonts, radius } from '../../../theme'
import {
  figureLines, importLines, versionsOf,
  type AppPageData, type Applications, type PackageCheck,
} from '../../../services/applications'
import { endDate } from '../../../services/licenseKeys'
import { appSteps, type ManagerLine } from '../../../services/applicationsManager'
import { usePicture } from './AppCover'
import { useRemoveApplication } from '../OverviewApps'

export interface HistoryRow { at: string; kind: string; from: string | null; to: string; who: string | null; summary: string | null; source: 'package' | 'schema' | 'delivery'; run: string | null }
interface Database { status: 'up-to-date' | 'pending' | 'not-set-up' | 'not-licensed' | 'none' | 'error'; pending: string[]; reason?: string | null }
type TabKey = 'about' | 'changes' | 'versions' | 'history'

const Wrap = styled.div`display: flex; flex-direction: column; gap: 14px; min-height: 0;`
const Facts = styled.div`
  display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px;
  & > div { border: 1px solid ${colors.border}; border-radius: ${radius.md}; padding: 9px 12px; background: ${colors.bg.input}; }
  .k { font-size: ${fontSize.micro}; letter-spacing: .06em; text-transform: uppercase; color: ${colors.text.muted}; font-weight: 600; }
  .v { margin-top: 3px; font-weight: 600; font-variant-numeric: tabular-nums; }
  .ok { color: ${colors.green.main}; } .warn { color: ${colors.orange.main}; } .bad { color: ${colors.red.main}; } .new { color: ${colors.blue.main}; }
`
const TabBar = styled.div`display: flex; gap: 2px; border-bottom: 1px solid ${colors.border};
  button { border: none; background: none; padding: 8px 12px; cursor: pointer; color: ${colors.text.muted}; font-family: ${fonts.sans}; font-size: ${fontSize.sm};
    border-bottom: 2px solid transparent; }
  button[aria-selected='true'] { color: ${colors.text.primary}; border-bottom-color: ${colors.blue.main}; }`
const Text = styled.div`color: ${colors.text.secondary}; line-height: 1.55; font-size: ${fontSize.sm};
  ul { margin: 4px 0 0 18px; padding: 0; } h4 { margin: 14px 0 4px; font-size: ${fontSize.micro}; letter-spacing: .06em; text-transform: uppercase; color: ${colors.text.muted}; }`
const Pics = styled.div`display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 8px;
  img { width: 100%; border-radius: ${radius.md}; border: 1px solid ${colors.border}; display: block; }`
const Rows = styled.div`display: flex; flex-direction: column;
  & > div, & > button { display: flex; align-items: center; gap: 10px; padding: 7px 4px; border: none; border-bottom: 1px solid ${colors.border};
    background: none; color: ${colors.text.primary}; text-align: left; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; }
  & > div[aria-current] { background: ${colors.blue.bg}; }
  & > div:has(> pre) { display: block; border-bottom: none; padding: 6px 0 10px; }
  & > div:has(> pre) > pre { margin-bottom: 6px; }
  .v { font-family: ${fonts.mono}; } .m { color: ${colors.text.muted}; flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }`
const Log = styled.pre`margin: 0; padding: 10px 12px; border-radius: ${radius.md}; border: 1px solid ${colors.border}; background: ${colors.bg.base};
  font-family: ${fonts.mono}; font-size: ${fontSize.micro}; line-height: 1.6; color: ${colors.text.secondary}; white-space: pre-wrap; max-height: 420px; overflow: auto;`

function Picture({ app, file, caption }: { app: string; file: string; caption: string }) {
  const url = usePicture(app, file)
  return url ? <img src={url} alt={caption} title={caption} /> : null
}

/** What an application holds, in a few words ("86 screens · 104 menu entries · …"). */
function useSizeLine() {
  const { t } = useTranslation()
  return (figures: Record<string, number>, max = 3) =>
    figureLines(figures, max).map((f) => t(`appStore.count.${f.key}`, { count: f.n })).join(' · ')
}

export function AppManagerPanel({ line, data, manage = true, onAct, onPickFile, onGetCheck }: {
  line: ManagerLine
  data: Applications | null
  /** a superuser's: install, upgrade, go back, remove, the database and the history; false (a developer): the content
   *  and what builds it (Export, a workspace, the Studio) */
  manage?: boolean
  /** the main action: install or upgrade to the version on offer */
  onAct: (line: ManagerLine) => void
  /** a kept version imported (upgrade or go back) */
  onPickFile: (file: string) => void
  /** a source's version taken into the library, its check answered (What changes of a version not kept yet) */
  onGetCheck: (line: ManagerLine) => Promise<PackageCheck | null>
}) {
  const { t } = useTranslation()
  const size = useSizeLine()
  const navigate = useNavigate()
  const app = line.app
  const [tab, setTab] = useState<TabKey>('about')
  const [about, setAbout] = useState<AppPageData | null>(null)
  const [database, setDatabase] = useState<Database | null>(null)
  const [history, setHistory] = useState<HistoryRow[] | null>(null)
  const [check, setCheck] = useState<PackageCheck | null>(null)
  const [checking, setChecking] = useState(false)
  const [run, setRun] = useState<{ id: string; logs: string } | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setTab('about'); setAbout(null); setDatabase(null); setHistory(null); setCheck(null); setRun(null); setError(null)
    api.get<AppPageData>(`/admin/applications/${encodeURIComponent(app)}/catalog`).then(setAbout).catch(() => setAbout(null))
    if (!manage) return
    if (line.isInstalled) {
      api.get<Database>(`/admin/applications/${encodeURIComponent(app)}/database`).then(setDatabase).catch(() => setDatabase(null))
    }
    api.get<{ history: HistoryRow[] }>(`/admin/applications/${encodeURIComponent(app)}/history`).then((r) => setHistory(r.history)).catch(() => setHistory([]))
  }, [app, line.isInstalled, manage])

  const offer = line.offer
  const loadCheck = async () => {
    if (!offer || offer.from === 'delivery') return
    setChecking(true); setError(null)
    try {
      setCheck(offer.from === 'library'
        ? await api.post<PackageCheck>(`/admin/applications/library/${encodeURIComponent(offer.file)}/check`, {})
        : await onGetCheck(line))
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally { setChecking(false) }
  }
  useEffect(() => { if (tab === 'changes' && !check && !checking) void loadCheck() }, [tab]) // eslint-disable-line react-hooks/exhaustive-deps

  const [loadingRun, setLoadingRun] = useState<string | null>(null)
  const [whole, setWhole] = useState(false)          // the run's whole log, not only this application's steps
  const openRun = async (id: string) => {
    if (run?.id === id) { setRun(null); return }
    setLoadingRun(id); setWhole(false)
    try {
      const r = await api.get<{ logs: string }>(`/admin/jobs/runs/${encodeURIComponent(id)}`)
      setRun({ id, logs: r.logs || t('appsManager.noLog') })
    } catch (e) {
      setRun({ id, logs: e instanceof ApiError ? e.message : String(e) })
    } finally { setLoadingRun(null) }
  }

  const versions = versionsOf(data, app)
  // removing it: what it takes and what stays asked first, refused while another application uses it (useRemoveApplication)
  const installedLine = (data?.installed ?? []).find((l) => l.app === app)
  const remove = useRemoveApplication()
  const older = versions.find((v) => v.state === 'older')
  const licence = line.covered === false || (about && !about.covered) ? { cls: 'bad', text: t('appStore.notInLicence') }
    : about?.licence_until ? { cls: 'ok', text: t('appsManager.until', { date: endDate(about.licence_until) }) }
      : about?.licensed ? { cls: 'ok', text: t('appStore.inLicence') }      // a key without an end
        : { cls: '', text: t('appsManager.noLicenceNeeded') }
  // an application the licence does not cover is not installed from here: Nomana adds it to the licence first
  const outside = !line.isInstalled && (line.covered === false || (about && !about.covered))
  const needs = about?.requires ?? []
  const dbText: Record<Database['status'], [string, string]> = {
    'up-to-date': ['ok', t('appsManager.db.upToDate')], pending: ['warn', t('appsManager.db.pending', { count: database?.pending.length ?? 0 })],
    'not-set-up': ['warn', t('appsManager.db.notSetUp')], 'not-licensed': ['', t('appsManager.db.notLicensed')], none: ['', t('appsManager.db.none')], error: ['bad', t('appsManager.db.error')],
  }
  const offerFrom = !offer ? '' : offer.from === 'library' ? t('appsManager.from.library')
    : offer.from === 'source' ? t('appsManager.from.source', { source: offer.source }) : t('appsManager.from.delivery')

  return (
    <Wrap data-apps-manager-panel={app}>
      <div style={{ color: colors.text.secondary }}>{about?.pitch || line.pitch}</div>
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
        {manage && offer && !outside && (
          <Button $variant="primary" $size="sm" onClick={() => onAct(line)} data-apps-manager-act={app}>
            {line.isInstalled ? <ArrowUpCircle size={14} /> : <Download size={14} />}{' '}
            {line.isInstalled ? t('appsManager.upgradeTo', { version: offer.version }) : t('appsManager.install')}
          </Button>
        )}
        {manage && older && <Button $variant="ghost" $size="sm" onClick={() => onPickFile(older.file)}><RotateCcw size={13} /> {t('appsManager.goBack', { version: older.version })}</Button>}
        {line.isInstalled && (
          <Button $variant="ghost" $size="sm" onClick={() => navigate(`/liberty/applications/${encodeURIComponent(app)}`)}>
            <ExternalLink size={13} /> {t('appsManager.openPage')}</Button>
        )}
        {line.isInstalled && (
          <Button $variant="ghost" $size="sm" onClick={() => navigate(`/liberty/studio?app=${encodeURIComponent(app)}`)} data-apps-manager-studio={app}>
            <Workflow size={13} /> {t('appsManager.studio')}</Button>
        )}
        {/* the application as one package (Export: for another installation) or as a workspace (VS Code, Claude Code) */}
        {installedLine && (
          <>
            <Button $variant="ghost" $size="sm" title={t('appPackage.exportHint')} data-apps-manager-export={app}
              onClick={() => void apiDownload(`/admin/applications/${encodeURIComponent(app)}/export`, `${app}.zip`)
                .catch((e) => setError(e instanceof ApiError ? e.message : String(e)))}>
              <FileArchive size={13} /> {t('appPackage.export')}</Button>
            <Button $variant="ghost" $size="sm" title={t('appPackage.workspaceAppHint')} data-apps-manager-workspace-app={app}
              onClick={() => void apiDownload(`/admin/applications/${encodeURIComponent(app)}/workspace`, `${app}-workspace.zip`)
                .catch((e) => setError(e instanceof ApiError ? e.message : String(e)))}>
              <Code2 size={13} /> {t('appPackage.workspaceAppButton')}</Button>
            {manage && (
              <Button $variant="ghost" $size="sm" onClick={() => void remove(installedLine)} data-apps-manager-remove={app}>
                <Trash2 size={13} /> {t('overview.removeApp')}</Button>
            )}
          </>
        )}
      </div>
      {manage && outside && <div style={{ color: colors.text.muted, fontSize: fontSize.sm }} data-apps-manager-ask={app}>{t('appStore.askHint')}</div>}
      <Facts>
        <div><div className="k">{t('appsManager.fact.installed')}</div><div className="v">{line.installed ?? (line.isInstalled ? '?' : '—')}</div></div>
        <div><div className="k">{t('appsManager.fact.offered')}</div>
          <div className={`v ${offer ? 'new' : 'ok'}`}>{offer ? `${offer.version || '—'} · ${offerFrom}` : t('appsManager.upToDate')}</div></div>
        <div><div className="k">{t('appsManager.fact.licence')}</div><div className={`v ${licence.cls}`}>{licence.text}</div></div>
        <div><div className="k">{t('appsManager.fact.needs')}</div>
          <div className="v">{needs.length ? needs.map((r) => `${r.label || r.app} ${r.ok ? '✓' : '✗'}`).join(' · ') : '—'}</div></div>
        {manage && line.isInstalled && (
          <div><div className="k">{t('appsManager.fact.database')}</div>
            <div className={`v ${database ? dbText[database.status][0] : ''}`} title={database?.reason ?? undefined}>
              {database ? dbText[database.status][1] : '…'}</div></div>
        )}
      </Facts>
      <TabBar role="tablist">
        {(['about', 'changes', 'versions', 'history'] as TabKey[]).filter((k) => k === 'about' || (manage && (k !== 'changes' || (offer && offer.from !== 'delivery')))).map((k) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>
            {t(`appsManager.tab.${k}`)}{k === 'versions' && versions.length ? ` (${versions.length})` : ''}
          </button>
        ))}
      </TabBar>
      {error && <Banner $tone="error">{error}</Banner>}

      {tab === 'about' && (
        <Text>
          {about?.description && <p>{about.description}</p>}
          {(about?.points?.length ?? 0) > 0 && <><h4>{t('appsManager.whatItDoes')}</h4><ul>{about!.points.map((p) => <li key={p}>{p}</li>)}</ul></>}
          {(about?.pictures?.length ?? 0) > 0 && <Pics>{about!.pictures.map((p) => <Picture key={p.file} app={app} file={p.file} caption={p.caption} />)}</Pics>}
          {figureLines(about?.figures).length > 0 && (
            <><h4>{t('appsManager.whatItHolds')}</h4>
              <div>{size(about?.figures ?? {}, 99)}</div></>
          )}
          {(about?.needs?.length ?? 0) > 0 && <><h4>{t('appStore.needs')}</h4><ul>{about!.needs.map((n) => <li key={n}>{n}</li>)}</ul></>}
          {!about && <span>{t('appsManager.noCatalogue')}</span>}
        </Text>
      )}

      {tab === 'changes' && (
        <Text>
          {checking && <SpinnerRing size={14} thickness={2} />}
          {check?.report.plan && (
            <>
              <h4>{t('appsManager.changesOf', { from: line.installed ?? '—', to: check.report.plan.version })}</h4>
              <Rows>{importLines(check.report.plan).map((l) => (
                <div key={l.part}><span className="v">{l.part}</span>
                  <span className="m">{t('appsManager.changeLine', { added: l.added, updated: l.updated, removed: l.removed, kept: l.kept })}</span></div>
              ))}</Rows>
              {importLines(check.report.plan).length === 0 && <p>{t('appsManager.noConfigChange')}</p>}
              {check.report.plan.code_changed.length > 0 && <p>{t('appsManager.codeChanged', { count: check.report.plan.code_changed.length })}</p>}
            </>
          )}
          {check?.report.warnings.map((w) => <Banner key={w} $tone="warning">{w}</Banner>)}
          {check?.report.problems.map((p) => <Banner key={p} $tone="error">{p}</Banner>)}
        </Text>
      )}

      {tab === 'versions' && (
        <Rows>
          {versions.map((v) => (
            <div key={v.file}>
              <span className="v">{v.version || '—'}</span>
              <span className="m">{[v.at.slice(0, 10), v.author].filter(Boolean).join(' · ')}</span>
              {v.state === 'installed' ? <Tag $tone="blue" $sans>{t('appPackage.state.installed')}</Tag>
                : <Button $size="sm" $variant="ghost" onClick={() => onPickFile(v.file)}>
                  {t(v.state === 'older' ? 'appPackage.back' : v.state === 'newer' ? 'appPackage.upgrade' : 'appPackage.import')}</Button>}
            </div>
          ))}
          {versions.length === 0 && <Text>{t('appsManager.noVersionKept')}</Text>}
        </Rows>
      )}

      {tab === 'history' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <Rows>
            {(history ?? []).map((h, i) => {
              const tone = h.kind === 'rollback' ? 'orange' : h.source === 'schema' ? 'purple' : 'green'
              const body = (
                <>
                  <Tag $tone={tone} $sans>{t(`appsManager.kind.${h.source === 'schema' ? 'schema' : h.kind}`, h.kind)}</Tag>
                  <span className="v">{h.from ? `${h.from} → ${h.to}` : h.to}</span>
                  <span className="m">{[h.at.slice(0, 16).replace('T', ' '), h.source === 'delivery' ? t('appsManager.from.delivery') : '', h.who].filter(Boolean).join(' · ')}</span>
                </>
              )
              const open = !!h.run && run?.id === h.run
              return (
                <Fragment key={i}>
                  <div aria-current={open || undefined}>
                    {body}
                    {h.run && (
                      <Button $variant="ghost" $size="sm" onClick={() => void openRun(h.run!)} data-apps-manager-log-button={h.run}
                        disabled={loadingRun === h.run}>
                        {loadingRun === h.run ? <SpinnerRing size={12} thickness={2} /> : <ScrollText size={13} />}{' '}
                        {open ? t('appsManager.hideLog') : t('appsManager.log')}
                      </Button>
                    )}
                  </div>
                  {/* the run's log right under its line: this application's steps (its check, import, database), or the
                      whole log of the run (an Upgrade all's: every application, the framework's own lines) */}
                  {open && (
                    <div>
                      <Log data-apps-manager-log>{(whole ? run!.logs : appSteps(run!.logs, app).join('\n')) || run!.logs}</Log>
                      <Button $variant="ghost" $size="sm" onClick={() => setWhole((w) => !w)} data-apps-manager-whole-log>
                        {whole ? t('appsManager.stepsOnly') : t('appsManager.wholeLog')}</Button>
                    </div>
                  )}
                </Fragment>
              )
            })}
          </Rows>
          {history && history.length === 0 && <Text>{t('appsManager.noHistory')}</Text>}
        </div>
      )}
    </Wrap>
  )
}
