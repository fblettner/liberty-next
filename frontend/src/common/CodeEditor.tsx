// A themed Monaco editor for a text shown as code (XML, a log): the generic sibling of SqlEditor, without
// anything SQL. NOT re-exported from `common/index.ts` — its consumers load it lazily, so Monaco stays out of
// the entry bundle.
import '../services/monaco' // side effect: register Monaco and its languages; no-op when already loaded
import MonacoEditor from '@monaco-editor/react'
import styled from '@emotion/styled'
import { useIsLight } from './useIsLight'
import { Centered } from './Spinner'
import { colors, radius, EDITOR_FONT_PX } from '../theme'

const Frame = styled.div<{ $h: number }>`
  border: 1px solid ${colors.border}; border-radius: ${radius.md}; overflow: hidden; background: ${colors.bg.input};
  height: ${({ $h }) => $h}px; min-height: 120px; max-height: 80vh; resize: vertical;
`

export interface CodeEditorProps {
  value: string
  onChange?: (v: string) => void
  /** Monaco's language id: `xml`, `plaintext`… */
  language: string
  readOnly?: boolean
  /** The initial height, in pixels (the box can be dragged taller). */
  height?: number
}

export default function CodeEditor({ value, onChange, language, readOnly, height = 360 }: CodeEditorProps) {
  const isLight = useIsLight()
  return (
    <Frame $h={height}>
      <MonacoEditor
        value={value}
        language={language}
        theme={isLight ? 'vs' : 'vs-dark'}
        loading={<Centered />}
        onChange={(v) => onChange?.(v ?? '')}
        options={{
          readOnly: !!readOnly, minimap: { enabled: false }, fontSize: EDITOR_FONT_PX, scrollBeyondLastLine: false,
          automaticLayout: true, wordWrap: 'off', lineNumbers: 'on', folding: true, renderLineHighlight: readOnly ? 'none' : 'line',
          domReadOnly: !!readOnly, contextmenu: false,
        }}
      />
    </Frame>
  )
}
