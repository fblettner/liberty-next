// An application's page, `/liberty/applications/<app>` — opened from Liberty → Overview (an available application's
// card, or an installed one's "…"), Back returns there. What its catalogue says (plugins/<app>/catalog/catalog.toml:
// pitch, description, points, needs, pictures), its figures counted from the configuration, what it needs, and the
// action that fits its state: Install (the add flow of OverviewApps), Open it (the Studio) and Remove (the remove flow
// of OverviewApps), or — not in the licence — a disabled "Ask Nomana". GET /admin/applications/{app}/catalog.
import { lazy, Suspense, useCallback, useEffect, useState, type KeyboardEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { CheckCircle2, ChevronLeft, ChevronRight, CircleDot, Code2, Download, FileArchive, Mail, Package, Tag as TagIcon, Trash2, Workflow, XCircle } from 'lucide-react'
import { api, apiDownload, ApiError } from '../../../api/client'
import { useAuth } from '../../../auth/AuthContext'
import { Banner, Button, Centered, PageLayout, Tag } from '../../../common'
import { figureLines, mainAction, stateTone, stepPicture, versionsOf, type AppPageData } from '../../../services/applications'
import { endDate } from '../../../services/licenseKeys'
import { useTabTitle } from '../../../tabs/tabTitles'
import { colors, fontSize, fonts, media, radius } from '../../../theme'
import { useAddApplication, useApplications, useAppsChanged, useRemoveApplication } from '../OverviewApps'
import { DrawnCover, usePicture } from './AppCover'

const ImportAppModal = lazy(() => import('./ImportAppModal'))

// the page holds on one screen: the picture is sized by the screen's height (16:9 kept), the text beside it tight, the
// figures a strip under the text
const Hero = styled.div`
  display: grid; grid-template-columns: auto minmax(320px, 1fr); gap: 24px; align-items: start;
  ${media.narrow} { grid-template-columns: minmax(0, 1fr); }
`
const Gallery = styled.div`
  display: flex; flex-direction: column; gap: 8px; outline: none; border-radius: ${radius.lg};
  &:focus-visible { box-shadow: 0 0 0 2px ${colors.blue.border}; }
  & .big { position: relative; border-radius: ${radius.lg}; overflow: hidden; border: 1px solid ${colors.border}; background: ${colors.bg.input};
    aspect-ratio: 16 / 9; display: flex; width: min(58vw, calc((100vh - 270px) * 16 / 9)); max-width: 100%; }
  ${media.narrow} { & .big { width: 100%; } }
  & .big img { width: 100%; height: 100%; object-fit: contain; display: block; }
  & .big > div { flex: 1; }
  & .step { position: absolute; top: 50%; transform: translateY(-50%); width: 30px; height: 30px; border-radius: 50%; cursor: pointer;
    display: inline-flex; align-items: center; justify-content: center; border: 1px solid ${colors.border}; background: ${colors.bg.dropdown};
    color: ${colors.text.secondary}; }
  & .step:hover { color: ${colors.text.primary}; border-color: ${colors.blue.border}; }
  & .prev { left: 8px; } & .next { right: 8px; }
  & .thumbs { display: flex; gap: 8px; flex-wrap: wrap; }
  & .caption { font-size: ${fontSize.sm}; color: ${colors.text.muted}; }
`
const Thumb = styled.button<{ $on: boolean }>`
  width: 76px; height: 46px; padding: 0; border-radius: ${radius.md}; overflow: hidden; cursor: pointer; background: ${colors.bg.input};
  border: 2px solid ${(p) => (p.$on ? colors.blue.main : colors.border)};
  & img { width: 100%; height: 100%; object-fit: cover; object-position: top left; display: block; }
`
const Text = styled.div`
  display: flex; flex-direction: column; gap: 9px; font-family: ${fonts.sans};
  & .pitch { font-size: ${fontSize.lg}; font-weight: 600; color: ${colors.text.primary}; line-height: 1.4; }
  & .desc { font-size: ${fontSize.base}; color: ${colors.text.secondary}; line-height: 1.5; }
  & ul { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 3px; color: ${colors.text.secondary}; font-size: ${fontSize.base}; line-height: 1.45; }
  & h4 { margin: 4px 0 0; font-size: ${fontSize.md}; font-weight: 600; color: ${colors.text.primary}; }
  & .needs { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 4px 14px; }
  & .need { display: flex; align-items: flex-start; gap: 7px; font-size: ${fontSize.base}; color: ${colors.text.secondary}; line-height: 1.4; }
  & .need svg { flex-shrink: 0; margin-top: 2px; }
  & .ok { color: ${colors.green.main}; } & .no { color: ${colors.orange.main}; } & .other { color: ${colors.text.muted}; }
  & .hint { font-size: ${fontSize.base}; color: ${colors.text.muted}; line-height: 1.5; }
`
// what the delivery holds, counted: small pills under the text (the picture keeps the room)
const Figures = styled.div`display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px;
  & .fig { display: inline-flex; align-items: baseline; gap: 5px; padding: 4px 10px; border-radius: ${radius.md}; border: 1px solid ${colors.border};
    background: ${colors.bg.input}; font-size: ${fontSize.sm}; color: ${colors.text.muted}; }
  & .fig b { color: ${colors.text.primary}; font-weight: 600; font-variant-numeric: tabular-nums; }`
const Head = styled.span`display: inline-flex; align-items: center; gap: 10px; flex-wrap: wrap;`
// the versions of the application kept in the library: one line each, what it would do
const Versions = styled.div`display: flex; flex-direction: column; border: 1px solid ${colors.border}; border-radius: ${radius.md};
  & > div { display: flex; align-items: center; gap: 10px; padding: 6px 10px; border-bottom: 1px solid ${colors.border}; font-size: ${fontSize.sm}; }
  & > div:last-of-type { border-bottom: none; }
  & .v { font-family: ${fonts.mono}; color: ${colors.text.primary}; min-width: 70px; }
  & .when { color: ${colors.text.muted}; flex: 1; }`

/** A picture of the catalogue, from memory (fetched with the session); the drawn cover while none is there. */
function Picture({ app, file, alt }: { app: string; file: string; alt: string }) {
  const url = usePicture(app, file)
  return url ? <img src={url} alt={alt} /> : <DrawnCover app={app} height="100%" />
}

function ThumbPicture({ app, file }: { app: string; file: string }) {
  const url = usePicture(app, file)
  return url ? <img src={url} alt="" /> : null
}

export default function ApplicationPage({ app }: { app: string }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [data, setData] = useState<AppPageData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [shown, setShown] = useState(0)
  const load = useCallback(() => {
    api.get<AppPageData>(`/admin/applications/${encodeURIComponent(app)}/catalog`)
      .then((d) => { setData(d); setError(null) })
      .catch((e) => setError(e instanceof ApiError ? e.message : String(e)))
  }, [app])
  useEffect(load, [load])
  useAppsChanged(load)
  useTabTitle(data?.label ?? app)
  const add = useAddApplication()
  const remove = useRemoveApplication()
  // installing or removing an application is a superuser's (the jobs liberty-app-add / -remove): a developer reads the page
  const superuser = !!useAuth().user?.is_superuser
  const applications = useApplications()
  const [pick, setPick] = useState<string | null>(null)      // a kept package, opened in the Import dialog

  if (error) return <PageLayout icon={<Package size={18} />} title={app}><Banner $tone="error">{error}</Banner></PageLayout>
  if (!data) return <Centered />

  const pictures = data.pictures
  const picture = pictures[Math.min(shown, Math.max(pictures.length - 1, 0))]
  const step = (delta: number) => setShown((i) => stepPicture(i, pictures.length, delta))
  const onKey = (e: KeyboardEvent) => {
    if (e.key === 'ArrowLeft') { e.preventDefault(); step(-1) }
    if (e.key === 'ArrowRight') { e.preventDefault(); step(1) }
  }
  const action = mainAction(data.state)
  const studio = () => navigate(`/liberty/studio?app=${encodeURIComponent(app)}`)
  const figures = figureLines(data.figures)
  const versions = [
    data.delivery ? t('appStore.delivered', { version: data.delivery }) : '',
    data.liberty ? t('appStore.needsLiberty', { version: data.liberty }) : '',
  ].filter(Boolean).join(' · ')
  const installing = data.state === 'installed'
    ? (data.not_removable ? t('appStore.frameworkText') : t('appStore.installedText'))
    : data.installing || t('appStore.installingText')

  const header = (
    <>
      {data.release_notes && (
        <Button $variant="ghost" onClick={() => navigate('/liberty/release-notes', { state: { component: 'apps' } })}><TagIcon size={14} /> {t('appStore.releaseNotes')}</Button>
      )}
      {/* the application as one package (its configuration, code, pages), for another installation: Import an application */}
      {data.state === 'installed' && data.not_removable !== 'framework' && (
        <Button $variant="ghost" data-app-page-export={app} title={t('appPackage.exportHint')}
          onClick={() => void apiDownload(`/admin/applications/${encodeURIComponent(app)}/export`, `${app}.zip`)
            .catch((e) => setError(e instanceof ApiError ? e.message : String(e)))}>
          <FileArchive size={14} /> {t('appPackage.export')}
        </Button>
      )}
      {/* the same as a workspace: to evolve it in VS Code with Claude Code (the kit, the page contract, a README) */}
      {data.state === 'installed' && data.not_removable !== 'framework' && (
        <Button $variant="ghost" data-app-page-workspace={app} title={t('appPackage.workspaceAppHint')}
          onClick={() => void apiDownload(`/admin/applications/${encodeURIComponent(app)}/workspace`, `${app}-workspace.zip`)
            .catch((e) => setError(e instanceof ApiError ? e.message : String(e)))}>
          <Code2 size={14} /> {t('appPackage.workspaceAppButton')}
        </Button>
      )}
      {data.removable && superuser && (
        <Button $variant="ghost" onClick={() => void remove(data.line)} data-app-page-remove={app}><Trash2 size={14} /> {t('appStore.remove')}</Button>
      )}
      {action === 'open' && <Button $variant="primary" onClick={studio} data-app-page-open={app}><Workflow size={14} /> {t('appStore.open')}</Button>}
      {action === 'install' && superuser && <Button $variant="primary" onClick={() => void add(data.line)} data-app-page-install={app}><Download size={14} /> {t('appStore.install')}</Button>}
      {action === 'ask' && (
        <span title={t('appStore.askHint')}><Button $variant="primary" disabled data-app-page-ask={app}><Mail size={14} /> {t('appStore.ask')}</Button></span>
      )}
    </>
  )

  return (
    <PageLayout icon={<Package size={18} />} description={versions || undefined} headerRight={header}
      title={<Head>{data.label}<Tag $tone={stateTone(data.state)} $sans>{t(`appStore.state.${data.state}`)}</Tag></Head>}>
      <Hero>
        <Gallery tabIndex={pictures.length > 1 ? 0 : -1} onKeyDown={onKey} aria-label={t('appStore.pictures')} data-app-gallery>
          <div className="big">
            {picture ? <Picture app={app} file={picture.file} alt={picture.caption || data.label} /> : <DrawnCover app={app} height="100%" />}
            {pictures.length > 1 && (
              <>
                <button type="button" className="step prev" aria-label={t('appStore.previous')} onClick={() => step(-1)}><ChevronLeft size={16} /></button>
                <button type="button" className="step next" aria-label={t('appStore.next')} onClick={() => step(1)}><ChevronRight size={16} /></button>
              </>
            )}
          </div>
          {pictures.length > 1 && (
            <div className="thumbs">
              {pictures.map((p, i) => (
                <Thumb key={p.file} type="button" $on={i === shown} onClick={() => setShown(i)} aria-label={p.caption || p.file}>
                  <ThumbPicture app={app} file={p.file} />
                </Thumb>
              ))}
            </div>
          )}
          {picture && (
            <div className="caption">{pictures.length > 1 ? `${t('appStore.pictureOf', { n: shown + 1, total: pictures.length })} — ` : ''}{picture.caption}</div>
          )}
        </Gallery>

        <Text>
          {data.pitch && <div className="pitch">{data.pitch}</div>}
          {data.description && <div className="desc">{data.description}</div>}
          {!data.catalog && <div className="hint">{t('appStore.noCatalog')}</div>}
          {data.points.length > 0 && <ul>{data.points.map((p) => <li key={p}>{p}</li>)}</ul>}

          <h4>{t('appStore.needs')}</h4>
          <div className="needs">
          {data.liberty && (
            <div className="need">
              {data.liberty_ok === false ? <XCircle size={15} className="no" /> : <CheckCircle2 size={15} className="ok" />}
              <span>{data.liberty_ok === false
                ? t('appStore.libertyOld', { version: data.liberty, running: data.running })
                : t('appStore.libertyNeed', { version: data.liberty })}</span>
            </div>
          )}
          <div className="need">
            {data.covered ? <CheckCircle2 size={15} className="ok" /> : <XCircle size={15} className="no" />}
            <span>{!data.covered ? t('appStore.notInLicence') : data.licence_until ? t('appStore.inLicenceUntil', { date: endDate(data.licence_until) }) : t('appStore.inLicence')}</span>
          </div>
          {(data.requires ?? []).map((r) => (
            <div key={r.app} className="need" data-app-requires={r.app}>
              {r.ok ? <CheckCircle2 size={15} className="ok" /> : <XCircle size={15} className="no" />}
              <span>{!r.installed
                ? t('appStore.requiresMissing', { app: r.label, version: r.oldest ? ` ${r.oldest}+` : '' })
                : r.ok ? t('appStore.requiresOk', { app: r.label, version: r.version ?? '' })
                  : t('appStore.requiresOld', { app: r.label, version: r.oldest, installed: r.version })}</span>
            </div>
          ))}
          {data.needs.map((n) => <div key={n} className="need"><CircleDot size={15} className="other" /><span>{n}</span></div>)}
          </div>
          {!data.covered && <div className="hint">{t('appStore.askHint')}</div>}

          <h4>{data.state === 'installed' ? t('appStore.installed') : t('appStore.installing')}</h4>
          <div className="hint">{installing}</div>
          {figures.length > 0 && (
            <Figures data-app-figures>
              {figures.map((f) => <span key={f.key} className="fig" data-figure><b>{f.n}</b> {t(`appStore.figure.${f.key}`)}</span>)}
            </Figures>
          )}
          {superuser && versionsOf(applications.data, app).length > 0 && (
            <>
              <h4>{t('appPackage.versions')}</h4>
              <Versions data-app-versions>
                {versionsOf(applications.data, app).map((v) => (
                  <div key={v.file}>
                    <span className="v">{v.version || '—'}</span>
                    <span className="when">{[v.at.slice(0, 10), v.author].filter(Boolean).join(' · ')}</span>
                    {v.covered === false && <Tag $tone="orange" $sans>{t('appStore.notInLicence')}</Tag>}
                    {v.state === 'installed'
                      ? <Tag $tone="blue" $sans>{t('appPackage.state.installed')}</Tag>
                      : (
                        <Button $size="sm" $variant="ghost" onClick={() => setPick(v.file)} data-app-version={v.version}>
                          {t(v.state === 'older' ? 'appPackage.back' : v.state === 'newer' ? 'appPackage.upgrade' : 'appPackage.import')}
                        </Button>
                      )}
                  </div>
                ))}
              </Versions>
            </>
          )}
        </Text>
      </Hero>
      {pick && <Suspense fallback={null}><ImportAppModal library={pick} onClose={() => setPick(null)} /></Suspense>}
    </PageLayout>
  )
}
