// Liberty Next → Applications → "Import an application": a package (a zip, exported by another installation, a partner, the
// vendor — liberty.app_package) picked, uploaded and checked against this installation (POST
// /admin/applications/packages: nothing is written yet), what it would do said — a new application or an upgrade, file
// by file what comes, changes, goes, and what this installation changed that stays —, its problems (refused) and
// notes; the code it brings trusted explicitly. Import then starts the framework's job liberty-app-import, followed in
// the shared window (OverviewApps.useImportApplication). Logic in services/applications.ts, tested.
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { PackageOpen } from 'lucide-react'
import { api, apiUpload, ApiError } from '../../../api/client'
import { Banner, Button, Checkbox, FileInput, Modal, ModalBody, ModalFooter, ModalHeader, Overlay, SpinnerRing, Tag } from '../../../common'
import { canImport, importKind, importLines, type PackageCheck } from '../../../services/applications'
import { colors, fontSize, fonts, radius } from '../../../theme'
import { useImportApplication } from '../OverviewApps'

const Body = styled.div`display: flex; flex-direction: column; gap: 12px; font-family: ${fonts.sans}; font-size: ${fontSize.base};
  color: ${colors.text.secondary};
  & .lead { line-height: 1.5; }
  & .busy { display: flex; align-items: center; gap: 10px; color: ${colors.text.muted}; }
  & .who { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; font-size: ${fontSize.md}; color: ${colors.text.primary}; font-weight: 600; }
  & .who small { font-weight: 400; color: ${colors.text.muted}; font-size: ${fontSize.sm}; }
  & ul { margin: 4px 0 0; padding-left: 18px; display: flex; flex-direction: column; gap: 2px; }`
const Lines = styled.div`display: flex; flex-direction: column; border: 1px solid ${colors.border}; border-radius: ${radius.md};
  & > div { display: grid; grid-template-columns: 1fr repeat(4, 64px); gap: 8px; padding: 6px 10px; font-size: ${fontSize.sm};
    border-bottom: 1px solid ${colors.border}; font-variant-numeric: tabular-nums; }
  & > div:last-of-type { border-bottom: none; }
  & .head { color: ${colors.text.muted}; font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.03em; }
  & .n { text-align: right; } & .add { color: ${colors.green.main}; } & .rm { color: ${colors.red.main}; } & .keep { color: ${colors.orange.main}; }`
const Trust = styled.div`display: flex; flex-direction: column; gap: 8px; padding: 10px 12px; border-radius: ${radius.md};
  background: ${colors.orange.bg}; border: 1px solid ${colors.orange.border}; color: ${colors.text.primary}; font-size: ${fontSize.sm}; line-height: 1.45;`

/** *library*: a package kept here (the library, <config>/../packages) — checked at once, nothing to upload. */
export function ImportAppModal({ onClose, library }: { onClose: () => void; library?: string }) {
  const { t, i18n } = useTranslation()
  const importApp = useImportApplication()
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [check, setCheck] = useState<PackageCheck | null>(null)
  const [trusted, setTrusted] = useState(false)
  const [goBack, setGoBack] = useState(false)
  const partName = (part: string) => (i18n.exists(`overview.part.${part}`) ? t(`overview.part.${part}`) : part)

  const pick = async (f: File | null) => {
    setFile(f); setCheck(null); setError(null); setTrusted(false); setGoBack(false)
    if (!f) return
    setBusy(true)
    try {
      setCheck(await apiUpload<PackageCheck>('/admin/applications/packages', f))
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    if (!library) return
    let live = true
    setBusy(true)
    api.post<PackageCheck>(`/admin/applications/library/${encodeURIComponent(library)}/check`)
      .then((c) => { if (live) setCheck(c) })
      .catch((e) => { if (live) setError(e instanceof ApiError ? e.message : String(e)) })
      .finally(() => { if (live) setBusy(false) })
    return () => { live = false }
  }, [library])

  const plan = check?.report.plan ?? null
  const kind = importKind(plan)
  const lines = importLines(plan)
  const m = check?.manifest
  const label = m ? (m.l?.[i18n.language.split('-')[0]] || m.label || m.id) : ''
  const go = () => {
    if (!check || !canImport(check, trusted, goBack)) return
    onClose()
    void importApp(check.package, check.manifest.id, trusted, goBack)
  }

  return (
    <Overlay>
      <Modal onClick={(e) => e.stopPropagation()} style={{ width: 'min(620px, 96vw)' }} data-import-app>
        <ModalHeader><PackageOpen size={16} /> {t('appPackage.importTitle')}</ModalHeader>
        <ModalBody>
          <Body>
            <div className="lead">{t('appPackage.importLead')}</div>
            {library
              ? <div className="lead" data-import-library>{t('appPackage.fromLibrary', { file: library })}</div>
              : <FileInput value={file} onChange={(f) => void pick(f)} accept=".zip" disabled={busy} placeholder={t('appPackage.pick')} />}
            {busy && <div className="busy"><SpinnerRing size={16} /> {t('appPackage.checking')}</div>}
            {error && <Banner $tone="error">{error}</Banner>}
            {check && m && (
              <>
                <div className="who">
                  {label}
                  <small>{m.id}{m.version ? ` · ${m.version}` : ''}{m.author ? ` · ${m.author}` : ''}</small>
                  <Tag $tone={kind === 'new' ? 'green' : kind === 'upgrade' ? 'blue' : kind === 'back' ? 'orange' : 'neutral'} $sans>
                    {(kind === 'upgrade' || kind === 'back') && plan?.installed_version
                      ? t(kind === 'back' ? 'appPackage.kind.backFrom' : 'appPackage.kind.upgradeFrom', { from: plan.installed_version, to: m.version || '?' })
                      : t(`appPackage.kind.${kind}`)}
                  </Tag>
                </div>
                {lines.length > 0 && (
                  <Lines data-import-lines>
                    <div className="head"><span>{t('appPackage.col.part')}</span><span className="n">{t('appPackage.col.added')}</span>
                      <span className="n">{t('appPackage.col.updated')}</span><span className="n">{t('appPackage.col.removed')}</span>
                      <span className="n">{t('appPackage.col.kept')}</span></div>
                    {lines.map((l) => (
                      <div key={l.part}><span>{partName(l.part)}</span>
                        <span className="n add">{l.added || ''}</span><span className="n">{l.updated || ''}</span>
                        <span className="n rm">{l.removed || ''}</span><span className="n keep">{l.kept || ''}</span></div>
                    ))}
                  </Lines>
                )}
                {lines.some((l) => l.kept > 0) && <div className="lead">{t('appPackage.keptHint')}</div>}
                {plan && plan.previous === 'none' && plan.installed && <Banner $tone="info">{t('appPackage.noPrevious')}</Banner>}
                {check.report.problems.length > 0 && (
                  <Banner $tone="error" data-import-problems>{t('appPackage.refused')}
                    <ul>{check.report.problems.map((p) => <li key={p}>{p}</li>)}</ul></Banner>
                )}
                {check.report.warnings.length > 0 && (
                  <Banner $tone="warning">{t('appPackage.notes')}<ul>{check.report.warnings.map((w) => <li key={w}>{w}</li>)}</ul></Banner>
                )}
                {plan?.needs_trust && check.report.ok && (
                  <Trust>
                    <span>{t('appPackage.codeWarning', { count: plan.code_changed.length })}</span>
                    <Checkbox checked={trusted} onChange={setTrusted} label={t('appPackage.trust')} data-import-trust />
                  </Trust>
                )}
                {plan?.older && check.report.ok && (
                  <Trust>
                    <span>{t('appPackage.olderWarning', { version: m.version, installed: plan.installed_version })}</span>
                    <Checkbox checked={goBack} onChange={setGoBack} label={t('appPackage.goBack', { version: m.version })} data-import-go-back />
                  </Trust>
                )}
                {kind === 'same' && check.report.ok && <Banner $tone="ok">{t('appPackage.nothingToDo')}</Banner>}
              </>
            )}
          </Body>
        </ModalBody>
        <ModalFooter>
          <Button $size="sm" $variant="ghost" onClick={onClose}>{t('common.cancel')}</Button>
          <Button $size="sm" $variant="primary" disabled={!canImport(check, trusted, goBack) || kind === 'same'} onClick={go} data-import-go>
            {kind === 'upgrade' ? t('appPackage.upgrade') : kind === 'back' ? t('appPackage.back') : t('appPackage.import')}
          </Button>
        </ModalFooter>
      </Modal>
    </Overlay>
  )
}

export default ImportAppModal
