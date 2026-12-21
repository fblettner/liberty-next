// Liberty → Applications: install, upgrade and follow every application of the installation in one place. On the left,
// the applications grouped (an upgrade waiting · up to date · available to install — the library, the package sources,
// the delivery: services/applicationsManager.ts); on the right, the picked one's page (AppManagerPanel). Nothing is
// picked at first: the right side says what waits. Upgrade all, Import an application and reading the package sources
// again in the header. A superuser's (the routes are).
import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { ArrowUpCircle, Boxes, Code2, PackageOpen, RefreshCw } from 'lucide-react'
import { api, ApiError } from '../../../api/client'
import { useAuth } from '../../../auth/AuthContext'
import { Banner, Button, NavList, NavPanel, NavSplit, PageLayout, SpinnerRing, Tag } from '../../../common'
import { colors, fontSize, radius } from '../../../theme'
import { coverTone, pendingUpgrades, type CoverTone, type PackageCheck } from '../../../services/applications'
import { initials, managerLines, type ManagerGroup, type ManagerLine } from '../../../services/applicationsManager'
import type { SourceListing } from '../../../services/packageSources'
import { useAddApplication, useApplications, useAppsChanged } from '../OverviewApps'
import { AppManagerPanel } from './AppManagerPanel'

const ImportAppModal = lazy(() => import('./ImportAppModal'))
const UpgradeAllModal = lazy(() => import('./UpgradeAllModal'))
const NewWorkspaceModal = lazy(() => import('./NewWorkspaceModal'))

const Badge = styled.span<{ $tone: CoverTone }>`
  width: 28px; height: 28px; border-radius: ${radius.md}; display: inline-flex; align-items: center; justify-content: center; flex: none;
  font-size: ${fontSize.micro}; font-weight: 700; color: ${colors.text.inverse};
  background: ${(p) => colors[p.$tone].main};`
const Summary = styled.div`display: flex; flex-direction: column; gap: 10px; color: ${colors.text.secondary}; font-size: ${fontSize.sm};
  b { color: ${colors.text.primary}; font-size: 20px; margin-right: 6px; }`

const GROUPS: ManagerGroup[] = ['upgrade', 'current', 'available']

export default function ApplicationsManager() {
  const { t, i18n } = useTranslation()
  const applications = useApplications()
  const addApplication = useAddApplication()
  const [sources, setSources] = useState<SourceListing[] | null>(null)
  const [reading, setReading] = useState(false)
  // the application named in the address (an application's page → Manage it), else none: the summary
  const [params] = useSearchParams()
  const [picked, setPicked] = useState<string | null>(params.get('app'))
  const [importing, setImporting] = useState<string | null>(null)
  const [upgradingAll, setUpgradingAll] = useState(false)
  // a workspace to build a new application in VS Code with Claude Code (downloaded: nothing written here)
  const [workspace, setWorkspace] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // a developer sees what builds the applications (their content, Export, a workspace); installing, upgrading and
  // removing them — the sources, the imports, the history — are a superuser's (the routes are)
  const { user } = useAuth()
  const manage = !!user?.is_superuser
  const readSources = useCallback(async (refresh: boolean) => {
    if (!manage) { setSources([]); return }
    setReading(true)
    try {
      setSources((await api.get<{ sources: SourceListing[] }>(`/admin/applications/sources${refresh ? '?refresh=true' : ''}`)).sources)
    } catch (e) {                    // the sources not read: said, never an empty list that looks like nothing new
      setSources([]); setError(e instanceof ApiError ? e.message : String(e))
    } finally { setReading(false) }
  }, [manage])
  useEffect(() => { void readSources(false) }, [readSources])
  useAppsChanged(useCallback(() => { void readSources(false) }, [readSources]))

  const lines = useMemo(() => managerLines(applications.data, sources, i18n.language), [applications.data, sources, i18n.language])
  const line = lines.find((l) => l.app === picked) ?? null
  const upgrades = pendingUpgrades(applications.data)
  // every application with an upgrade waiting, from the library or a package source: Upgrade all takes the sources'
  // versions into the library first (the job upgrades from the library), then opens its dialog
  const waiting = lines.filter((l) => l.group === 'upgrade')
  const [taking, setTaking] = useState<{ n: number; of: number } | null>(null)
  const startUpgradeAll = async () => {
    setError(null)
    const fromSources = waiting.filter((l) => l.offer?.from === 'source')
    try {
      for (let i = 0; i < fromSources.length; i++) {
        setTaking({ n: i + 1, of: fromSources.length })
        await getFromSource(fromSources[i])
      }
      if (fromSources.length) await applications.reload()
      setUpgradingAll(true)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
      void applications.reload()
    } finally { setTaking(null) }
  }
  const failedSources = (sources ?? []).filter((s) => s.error)

  // a source's version: taken into the library first — its check answered (what the import's dialog shows too)
  const getFromSource = async (l: ManagerLine): Promise<PackageCheck & { file: string }> => {
    if (l.offer?.from !== 'source') throw new Error('not from a source')
    return api.post<PackageCheck & { file: string }>(`/admin/applications/sources/${encodeURIComponent(l.offer.source)}/get`,
      { path: l.offer.path })
  }
  const act = async (l: ManagerLine) => {
    setError(null)
    const offer = l.offer
    if (!offer) return
    if (offer.from === 'library') { setImporting(offer.file); return }
    if (offer.from === 'delivery') { await addApplication(offer.line); return }
    try {
      const got = await getFromSource(l)
      applications.reload()
      setImporting(got.file)
    } catch (e) { setError(e instanceof ApiError ? e.message : String(e)) }
  }

  const tone = (app: string) => coverTone(app)
  const groups = GROUPS.map((g) => {
    const items = lines.filter((l) => l.group === g)
    return {
      id: g, title: t(`appsManager.group.${g}`), count: items.length,
      items: items.map((l) => ({
        id: l.app,
        title: l.label,
        sub: l.group === 'upgrade' ? `${l.installed ?? '?'} → ${l.offer?.version ?? ''}`
          : l.group === 'current' ? (l.installed ?? '') : `${l.offer?.version || ''} · ${t(`appsManager.from.${l.offer?.from ?? 'library'}`, { source: l.offer && 'source' in l.offer ? l.offer.source : '' })}`,
        icon: <Badge $tone={tone(l.app)}>{initials(l.label)}</Badge>,
        aside: l.covered === false ? <Tag $tone="orange" $sans>{t('appsManager.notCovered')}</Tag> : undefined,
        data: { 'data-apps-manager-line': l.app },
      })),
    }
  }).filter((g) => g.items.length > 0)

  const header = (
    <>
      {manage && (
        <>
          <Button $variant="ghost" onClick={() => void readSources(true)} disabled={reading}>
            {reading ? <SpinnerRing size={12} thickness={2} /> : <RefreshCw size={14} />} {t('appPackage.sourcesRefresh')}</Button>
          <Button $variant="ghost" onClick={() => setImporting('')}><PackageOpen size={14} /> {t('appPackage.importButton')}</Button>
        </>
      )}
      <Button $variant="ghost" onClick={() => setWorkspace(true)} title={t('appPackage.workspaceHint')} data-apps-manager-workspace>
        <Code2 size={14} /> {t('appPackage.workspaceButton')}</Button>
      {manage && waiting.length > 0 && (
        <Button $variant="primary" onClick={() => void startUpgradeAll()} disabled={taking !== null} data-apps-manager-upgrade-all>
          {taking ? <SpinnerRing size={12} thickness={2} /> : <ArrowUpCircle size={14} />}{' '}
          {taking ? t('appPackage.upgradeAllTaking', { n: taking.n, of: taking.of }) : t('appPackage.upgradeAllButton', { count: waiting.length })}</Button>
      )}
    </>
  )

  return (
    <PageLayout icon={<Boxes size={18} />} title={t('appsManager.title')} description={t('appsManager.lead')} headerRight={header}>
      {error && <Banner $tone="error">{error}</Banner>}
      {failedSources.map((s) => <Banner key={s.source} $tone="warning">{t('appPackage.sourceUnread', { source: s.source, error: s.error })}</Banner>)}
      {!applications.data ? <SpinnerRing size={16} thickness={2} /> : (
        <NavSplit>
          <NavList value={picked} onPick={setPicked} groups={groups} empty={t('appsManager.none')} />
          {line ? (
            <NavPanel icon={<Badge $tone={tone(line.app)}>{initials(line.label)}</Badge>} title={line.label} wide>
              <AppManagerPanel key={line.app} line={line} data={applications.data} manage={manage}
                onAct={(l) => void act(l)} onPickFile={setImporting}
                onGetCheck={async (l) => { const got = await getFromSource(l); applications.reload(); return got }} />
            </NavPanel>
          ) : (
            <NavPanel icon={<Boxes size={16} />} title={t('appsManager.summaryTitle')} wide>
              <Summary data-apps-manager-summary>
                <div><b>{lines.filter((l) => l.isInstalled).length}</b>{t('appsManager.countInstalled')}</div>
                <div><b style={{ color: colors.blue.main }}>{lines.filter((l) => l.group === 'upgrade').length}</b>{t('appsManager.countUpgrades')}</div>
                <div><b style={{ color: colors.purple.main }}>{lines.filter((l) => l.group === 'available').length}</b>{t('appsManager.countAvailable')}</div>
                <div>{t('appsManager.pick')}</div>
              </Summary>
            </NavPanel>
          )}
        </NavSplit>
      )}
      {importing !== null && <Suspense fallback={null}><ImportAppModal library={importing || undefined} onClose={() => { setImporting(null); applications.reload() }} /></Suspense>}
      {workspace && <Suspense fallback={null}><NewWorkspaceModal onClose={() => setWorkspace(false)} /></Suspense>}
      {upgradingAll && <Suspense fallback={null}><UpgradeAllModal upgrades={upgrades} onClose={() => setUpgradingAll(false)} /></Suspense>}
    </PageLayout>
  )
}
