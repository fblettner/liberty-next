// A themed Monaco editor for a text shown as code (XML, a log): the generic sibling of SqlEditor, without
// anything SQL. NOT re-exported from `common/index.ts` — its consumers load it lazily, so Monaco stays out of
// the entry bundle.
import '../services/monaco' // side effect: register Monaco and its languages; no-op when already loaded
import MonacoEditor, { DiffEditor, type OnMount } from '@monaco-editor/react'
import styled from '@emotion/styled'
import { useIsLight } from './useIsLight'
import { Centered } from './Spinner'
import { colors, radius, EDITOR_FONT_PX } from '../theme'

const Frame = styled.div<{ $h: number }>`
  border: 1px solid ${colors.border}; border-radius: ${radius.md}; overflow: hidden; background: ${colors.bg.input};
  height: ${({ $h }) => $h}px; min-height: 120px; max-height: 80vh; resize: vertical;
`

/** The cursor of the editor in the shape a text field gives it (`selectionStart` / `selectionEnd` as offsets in the
 *  text, `focus`, `setSelectionRange`): what PlaceholderPicker reads from an input, so a name is put where the cursor is. */
export interface TextCaret {
  readonly selectionStart: number | null
  readonly selectionEnd: number | null
  focus(): void
  setSelectionRange(start: number, end: number): void
}

type Editor = Parameters<OnMount>[0]
export function caretOf(ed: Editor): TextCaret {
  const offset = (end: boolean) => {
    const m = ed.getModel(), s = ed.getSelection()
    return m && s ? m.getOffsetAt(end ? s.getEndPosition() : s.getStartPosition()) : null
  }
  return {
    get selectionStart() { return offset(false) },
    get selectionEnd() { return offset(true) },
    focus: () => ed.focus(),
    setSelectionRange: (a, b) => {
      const m = ed.getModel()
      if (!m) return
      const p = m.getPositionAt(a), q = m.getPositionAt(b)
      ed.setSelection({ startLineNumber: p.lineNumber, startColumn: p.column, endLineNumber: q.lineNumber, endColumn: q.column })
    },
  }
}

export interface CodeEditorProps {
  value: string
  onChange?: (v: string) => void
  /** Monaco's language id: `xml`, `plaintext`… */
  language: string
  readOnly?: boolean
  /** The initial height, in pixels (the box can be dragged taller). */
  height?: number
  /** Given the editor's cursor once it is drawn (see TextCaret): a { } picker inserts at it. */
  caretRef?: { current: TextCaret | null }
  /** A text to compare with: the two shown side by side, *original* on the left and *value* on the right (read only). */
  original?: string
}

export default function CodeEditor({ value, onChange, language, readOnly, height = 360, caretRef, original }: CodeEditorProps) {
  const isLight = useIsLight()
  if (original !== undefined) {
    return (
      <Frame $h={height}>
        <DiffEditor original={original} modified={value} language={language} theme={isLight ? 'vs' : 'vs-dark'} loading={<Centered />}
          options={{ readOnly: true, renderSideBySide: true, minimap: { enabled: false }, fontSize: EDITOR_FONT_PX, scrollBeyondLastLine: false,
            automaticLayout: true, contextmenu: false, originalEditable: false }} />
      </Frame>
    )
  }
  return (
    <Frame $h={height}>
      <MonacoEditor
        value={value}
        language={language}
        theme={isLight ? 'vs' : 'vs-dark'}
        loading={<Centered />}
        onChange={(v) => onChange?.(v ?? '')}
        onMount={(ed) => { if (caretRef) caretRef.current = caretOf(ed) }}
        options={{
          readOnly: !!readOnly, minimap: { enabled: false }, fontSize: EDITOR_FONT_PX, scrollBeyondLastLine: false,
          automaticLayout: true, wordWrap: 'off', lineNumbers: 'on', folding: true, renderLineHighlight: readOnly ? 'none' : 'line',
          domReadOnly: !!readOnly, contextmenu: false,
        }}
      />
    </Frame>
  )
}
