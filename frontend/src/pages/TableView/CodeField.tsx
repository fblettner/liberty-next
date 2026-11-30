// A record's long text shown as code (a column's format `xml` / `code`): the text in the shared editor, with
// Copy and Download. Read-only, an XML is laid out for reading; what is copied, downloaded and saved is the
// stored text. The editor (Monaco) is loaded when such a field is first shown.
import { lazy, Suspense, useMemo, useState } from 'react'
import styled from '@emotion/styled'
import { Check, Copy, Download } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { saveBlob } from '../../api/client'
import { Button, Centered } from '../../common'
import { prettyXml, type CodeFormat } from '../../services/codeText'
import { colors, fontSize } from '../../theme'

const CodeEditor = lazy(() => import('../../common/CodeEditor'))

const Wrap = styled.div`display: flex; flex-direction: column; gap: 6px; width: 100%; min-width: 0;`
const Bar = styled.div`display: flex; align-items: center; gap: 6px; justify-content: flex-end;`
const Size = styled.span`margin-right: auto; font-size: ${fontSize.micro}; color: ${colors.text.muted};`
const Empty = styled.div`
  padding: 10px 12px; border: 1px dashed ${colors.border}; border-radius: 8px; color: ${colors.text.muted}; font-size: ${fontSize.sm};
`

export function CodeField({ value, format, disabled, fileName, onChange }: {
  value: string
  format: CodeFormat
  disabled: boolean
  /** The name of the downloaded file. */
  fileName: string
  onChange: (text: string | null) => void
}) {
  const { t } = useTranslation()
  const [copied, setCopied] = useState(false)
  const shown = useMemo(() => (disabled && format === 'xml' ? prettyXml(value) : value), [value, disabled, format])
  if (!value && disabled) return <Empty aria-readonly>{t('dialog.codeEmpty')}</Empty>
  const lines = shown ? shown.split('\n').length : 0
  const copy = async () => {
    try { await navigator.clipboard.writeText(value); setCopied(true); window.setTimeout(() => setCopied(false), 1500) } catch { /* the browser refused: nothing to say */ }
  }
  const download = () => saveBlob(new Blob([value], { type: format === 'xml' ? 'application/xml' : 'text/plain' }), fileName)
  return (
    <Wrap data-code-field={format}>
      <Bar>
        <Size>{t('dialog.codeSize', { lines, kb: Math.max(1, Math.round(value.length / 1024)) })}</Size>
        <Button type="button" $variant="ghost" $size="sm" disabled={!value} onClick={() => void copy()}>
          {copied ? <Check size={13} /> : <Copy size={13} />} {copied ? t('dialog.codeCopied') : t('dialog.codeCopy')}
        </Button>
        <Button type="button" $variant="ghost" $size="sm" disabled={!value} onClick={download} title={fileName}>
          <Download size={13} /> {t('dialog.codeDownload')}
        </Button>
      </Bar>
      <Suspense fallback={<Centered />}>
        <CodeEditor
          value={shown} language={format === 'xml' ? 'xml' : 'plaintext'} readOnly={disabled}
          height={Math.min(520, Math.max(160, lines * 19 + 24))}
          onChange={(text) => onChange(text === '' ? null : text)}
        />
      </Suspense>
    </Wrap>
  )
}
