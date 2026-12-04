// "Export…" of an endpoint in the API connector editor: the endpoint written as files ANOTHER tool imports
// (a JD Edwards endpoint as an Orchestrator Studio orchestration…).
//
// The logic is the application's — a plugin function declared in the connector's `exports`
// (liberty/connectors/config.py::EndpointExport) — called through POST /admin/config/api/export in two
// steps: options → what to ask about the endpoint; build → the files, which the operator downloads.
// The endpoint is sent as it is edited (saved or not); the function reads the SAVED connector's server.
// Nothing is written by Liberty.
import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { Download, FileDown } from 'lucide-react'
import { api, ApiError } from '../../api/client'
import { Banner, Button, Modal, ModalBody, ModalFooter, ModalHeader, Overlay, SearchSelect, SpinnerRing } from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'
import { optionAnswers, type OptionAnswers, type OptionField } from '../../services/optionFields'
import { downloadFiles, type ExportFile } from '../../services/exportFiles'
import { OptionFields, OptionHelp, OptionLabel } from './OptionFields'

export interface EndpointExportDef {
  id: string
  label: string
  callable: string
  description?: string | null
}

const Box = styled(Modal)`width: min(720px, 95vw);`
const Files = styled.div`border: 1px solid ${colors.border}; border-radius: ${radius.md};`
const FileRow = styled.div`
  display: flex; gap: 10px; align-items: center; padding: 7px 12px; border-bottom: 1px solid ${colors.border};
  &:last-of-type { border-bottom: 0; }
  & .path { font-family: ${fonts.mono}; font-size: ${fontSize.sm}; color: ${colors.text.primary}; flex: 1; overflow: hidden; text-overflow: ellipsis; }
`

export function EndpointExportModal({ connector, exports, endpoint, onClose }: {
  connector: string
  exports: EndpointExportDef[]
  /** The endpoint as it is edited, saved or not. */
  endpoint: Record<string, unknown>
  onClose: () => void
}) {
  const { t } = useTranslation()
  const [exportId, setExportId] = useState(exports[0]?.id ?? '')
  const [fields, setFields] = useState<OptionField[] | null>(null)
  const [note, setNote] = useState<string | null>(null)
  const [answers, setAnswers] = useState<OptionAnswers>({})
  const [files, setFiles] = useState<ExportFile[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const chosen = exports.find((e) => e.id === exportId)

  const step = async <T,>(name: string, extra: Record<string, unknown>): Promise<T | null> => {
    setBusy(true); setError(null)
    try {
      return await api.post<T>('/admin/config/api/export', { connector, export: exportId, step: name, definition: endpoint, ...extra })
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
      return null
    } finally {
      setBusy(false)
    }
  }
  // what to ask, each time the export changes (an export that cannot write this endpoint says why at once)
  useEffect(() => {
    setFields(null); setNote(null); setFiles(null)
    if (!exportId) return
    void step<{ options: OptionField[]; note?: string | null }>('options', {}).then((r) => {
      if (!r) return
      setFields(r.options ?? [])
      setNote(r.note ?? null)
      setAnswers(optionAnswers(r.options ?? []))
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps -- asked again only when another export is picked
  }, [exportId])
  const build = async () => {
    const r = await step<{ files: ExportFile[]; note?: string | null }>('build', { options: answers })
    if (r) { setFiles(r.files); setNote(r.note ?? null) }
  }

  // Portalled to document.body, as the generator's dialog is (the builder's panel is a stacking context).
  return createPortal(
    <Overlay onClick={onClose} style={{ zIndex: 600 }}>
      <Box onClick={(e) => e.stopPropagation()}>
        <ModalHeader>{t('settings.api.export.title', { name: String(endpoint.name ?? '') })}</ModalHeader>
        <ModalBody>
          {exports.length > 1 && (
            <>
              <OptionLabel>{t('settings.api.export.which')}</OptionLabel>
              <SearchSelect value={exportId} disabled={busy || !!files} options={exports.map((e) => ({ value: e.id, label: e.label }))}
                onChange={(v) => setExportId(v ?? '')} />
            </>
          )}
          {chosen?.description && <OptionHelp>{chosen.description}</OptionHelp>}
          {note && <div style={{ marginTop: 12 }}><Banner $tone={files ? 'ok' : 'info'}>{note}</Banner></div>}
          {error && <div style={{ marginTop: 12 }}><Banner $tone="error">{error}</Banner></div>}
          {busy && !fields && <div style={{ marginTop: 12 }}><SpinnerRing size={14} thickness={2} /></div>}
          {fields && !files && <OptionFields fields={fields} answers={answers} onChange={setAnswers} />}
          {files && (
            <>
              <OptionLabel>{t('settings.api.export.files')}</OptionLabel>
              <Files>
                {files.map((f) => (
                  <FileRow key={f.path}>
                    <span className="path" title={f.path}>{f.path}</span>
                    <Button $variant="ghost" $size="sm" onClick={() => downloadFiles([f])}>
                      <Download size={13} /> {t('settings.api.export.download')}
                    </Button>
                  </FileRow>
                ))}
              </Files>
            </>
          )}
        </ModalBody>
        <ModalFooter>
          {files && <Button $variant="ghost" onClick={() => setFiles(null)}>{t('settings.api.export.back')}</Button>}
          <Button $variant="ghost" onClick={onClose}>{t('common.close')}</Button>
          {files ? (
            <Button $variant="primary" onClick={() => downloadFiles(files)}>
              <Download size={13} /> {t('settings.api.export.downloadAll')}
            </Button>
          ) : (
            <Button $variant="primary" onClick={() => void build()} disabled={busy || !fields}>
              {busy && fields ? <SpinnerRing size={13} thickness={2} /> : <FileDown size={13} />} {t('settings.api.export.build')}
            </Button>
          )}
        </ModalFooter>
      </Box>
    </Overlay>,
    document.body,
  )
}
