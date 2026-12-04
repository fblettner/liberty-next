// "Export…" of an endpoint in the API connector editor: the endpoint written as files ANOTHER tool imports
// (a JD Edwards endpoint as an Orchestrator Studio orchestration…).
//
// The logic is the application's — a plugin function declared in the connector's `exports`
// (liberty/connectors/config.py::EndpointExport) — called through POST /admin/config/api/export in two
// steps: options → what to ask about the endpoint; build → the files, which the operator downloads.
// The endpoint is sent as it is edited (saved or not); the function reads the SAVED connector's server.
// Nothing is written by Liberty. EXPERIMENTAL, when the export says `deliver` (the customer turned it on for
// the connector): after the build, the function may also import the files into the other tool itself —
// `check` (how the tool reads each file, nothing created), then `deliver` once every file is new.
import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { Download, FileDown, SearchCheck, Upload } from 'lucide-react'
import { api, ApiError } from '../../api/client'
import { Banner, Button, Modal, ModalBody, ModalFooter, ModalHeader, Overlay, SearchSelect, SpinnerRing, Tag } from '../../common'
import type { Tone } from '../../common/Tag'
import { colors, fontSize, fonts, radius } from '../../theme'
import { optionAnswers, type OptionAnswers, type OptionField } from '../../services/optionFields'
import { downloadFiles, type ExportFile } from '../../services/exportFiles'
import { OptionFields, OptionHelp, OptionLabel } from './OptionFields'

export interface EndpointExportDef {
  id: string
  label: string
  callable: string
  description?: string | null
  /** EXPERIMENTAL: the function may also import the files into the other tool (turned on per connector). */
  deliver?: boolean
}

interface Delivery { label: string; help?: string | null }
interface DeliveryRow { name: string; object: string; kind: string; state: 'new' | 'exists' | 'refused' | 'done' | 'failed'; message: string }
interface DeliveryAnswer { rows: DeliveryRow[]; ready: boolean; done: boolean; note?: string | null }
const STATE_TONE: Record<DeliveryRow['state'], Tone> = { new: 'blue', exists: 'orange', refused: 'red', done: 'green', failed: 'red' }

const Box = styled(Modal)`width: min(720px, 95vw);`
const Files = styled.div`border: 1px solid ${colors.border}; border-radius: ${radius.md};`
const FileRow = styled.div`
  display: flex; gap: 10px; align-items: center; padding: 7px 12px; border-bottom: 1px solid ${colors.border};
  &:last-of-type { border-bottom: 0; }
  & .path { font-family: ${fonts.mono}; font-size: ${fontSize.sm}; color: ${colors.text.primary}; flex: 1; overflow: hidden; text-overflow: ellipsis; }
  & .said { color: ${colors.text.muted}; font-size: ${fontSize.sm}; }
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
  const [delivery, setDelivery] = useState<Delivery | null>(null)
  const [checked, setChecked] = useState<DeliveryAnswer | null>(null)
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
    setFields(null); setNote(null); setFiles(null); setDelivery(null); setChecked(null)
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
    const r = await step<{ files: ExportFile[]; note?: string | null; deliver?: Delivery }>('build', { options: answers })
    if (r) { setFiles(r.files); setNote(r.note ?? null); setDelivery(chosen?.deliver ? r.deliver ?? null : null); setChecked(null) }
  }
  // the files handed to the other tool: checked first, imported only once every one is new
  const deliver = async (name: 'check' | 'deliver') => {
    const r = await step<DeliveryAnswer>(name, { options: answers })
    if (r) setChecked(r)
  }
  const back = () => { setFiles(null); setDelivery(null); setChecked(null) }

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
              {delivery && (
                <>
                  <OptionLabel>{delivery.label} · {t('settings.api.export.experimental')}</OptionLabel>
                  {delivery.help && <OptionHelp>{delivery.help}</OptionHelp>}
                  {checked && (
                    <Files style={{ marginTop: 8 }}>
                      {checked.rows.map((x) => (
                        <FileRow key={x.name}>
                          <span className="path" title={x.object || x.name}>{x.name}</span>
                          <Tag $tone={STATE_TONE[x.state]}>{t(`settings.api.export.state.${x.state}`)}</Tag>
                          <span className="said">{x.message}</span>
                        </FileRow>
                      ))}
                    </Files>
                  )}
                  {checked?.note && <div style={{ marginTop: 8 }}><Banner $tone={checked.done ? 'ok' : checked.ready ? 'info' : 'warning'}>{checked.note}</Banner></div>}
                  {!checked?.done && (
                    <div style={{ display: 'flex', gap: 8, marginTop: 10 }}>
                      <Button $variant="ghost" $size="sm" disabled={busy} onClick={() => void deliver('check')}>
                        <SearchCheck size={13} /> {t('settings.api.export.check')}
                      </Button>
                      {checked?.ready && (
                        <Button $variant="primary" $size="sm" disabled={busy} onClick={() => void deliver('deliver')}>
                          {busy ? <SpinnerRing size={13} thickness={2} /> : <Upload size={13} />} {delivery.label}
                        </Button>
                      )}
                    </div>
                  )}
                </>
              )}
            </>
          )}
        </ModalBody>
        <ModalFooter>
          {files && <Button $variant="ghost" onClick={back}>{t('settings.api.export.back')}</Button>}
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
