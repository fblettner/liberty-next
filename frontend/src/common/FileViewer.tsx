// A file shown in the page, by its kind: a PDF drawn (pdf.js), an image, a text (XML, JSON, CSV, a log, code…) in the
// code editor read only — XML and JSON laid out on demand; anything else says it has no preview (the caller offers the
// download). pdf.js and Monaco are loaded the first time one is shown. Shared by the pages (sdk.ui.FileViewer,
// page contract 20). The kind rules: services/fileKinds.
import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Centered } from './Spinner'
import { Segmented, Segment } from './Segmented'
import { colors, fontSize, fonts, radius } from '../theme'
import { fileKind, languageOf, layOut, TEXT_SHOWN_MAX } from '../services/fileKinds'

const PdfView = lazy(() => import('./PdfView'))
const CodeEditor = lazy(() => import('./CodeEditor'))

const Frame = styled.div`flex: 1; min-height: 0; display: flex; flex-direction: column; gap: 8px; font-family: ${fonts.sans};`
const Img = styled.div`flex: 1; min-height: 0; display: grid; place-items: center; overflow: auto; border-radius: ${radius.md};
  background: repeating-conic-gradient(var(--hover-subtle) 0% 25%, transparent 0% 50%) 50% / 18px 18px;
  & img { max-width: 100%; max-height: 100%; object-fit: contain; }`
const Note = styled.div`padding: 40px 16px; text-align: center; color: ${colors.text.muted}; font-size: ${fontSize.sm};`

export interface FileViewerProps {
  /** the file's bytes (null while they come) */
  blob: Blob | null
  name: string
  /** its media type when the server says it */
  type?: string
  /** said instead of the file (it could not be read) */
  error?: string
  /** the editor's height for a text (default: 620) */
  height?: number
}

export function FileViewer({ blob, name, type, error, height = 620 }: FileViewerProps) {
  const { t } = useTranslation()
  const kind = fileKind(name, type)
  const [text, setText] = useState<string | null>(null)
  const lang = languageOf(name)
  const [laid, setLaid] = useState(lang === 'xml' || lang === 'json')
  const [url, setUrl] = useState('')
  useEffect(() => {
    // XML and JSON open laid out (a machine's file is often one line); "As it is" is one click away
    setText(null); setLaid(lang === 'xml' || lang === 'json')
    if (!blob || kind !== 'text') return
    let on = true
    void blob.slice(0, TEXT_SHOWN_MAX).text().then((s) => { if (on) setText(s) })
    return () => { on = false }
  }, [blob, kind, lang])
  useEffect(() => {
    if (!blob || kind !== 'image') { setUrl(''); return }
    const u = URL.createObjectURL(blob)
    setUrl(u)
    return () => URL.revokeObjectURL(u)
  }, [blob, kind])
  const shown = useMemo(() => (text !== null && laid ? layOut(text, lang) : text), [text, laid, lang])
  if (error) return <Note>{error}</Note>
  if (!blob) return <Centered />
  if (kind === 'pdf') return <Frame><Suspense fallback={<Centered />}><PdfView data={blob} /></Suspense></Frame>
  if (kind === 'image') return <Img>{url && <img src={url} alt={name} />}</Img>
  if (kind === 'text') return (
    <Frame>
      {(lang === 'xml' || lang === 'json') && (
        <Segmented style={{ alignSelf: 'flex-end' }}>
          <Segment on={!laid} onClick={() => setLaid(false)}>{t('fileViewer.asIs')}</Segment>
          <Segment on={laid} onClick={() => setLaid(true)}>{t('fileViewer.laidOut')}</Segment>
        </Segmented>)}
      {blob.size > TEXT_SHOWN_MAX && <Note style={{ padding: 4, textAlign: 'left' }}>{t('fileViewer.cut', { mb: Math.round(TEXT_SHOWN_MAX / 1048576) })}</Note>}
      {shown === null ? <Centered /> : <Suspense fallback={<Centered />}><CodeEditor value={shown} language={lang} readOnly height={height} /></Suspense>}
    </Frame>
  )
  return <Note>{t('fileViewer.none')}</Note>
}
