// The shared code editor for a page an application ships (`sdk.CodeEditor`, contract version 15): a text shown as code
// (XML, XSL, JSON…) in Liberty's Monaco editor, themed, with line numbers and folding. Monaco is loaded the first time
// a page draws one, never with the page itself.
//
//   <sdk.CodeEditor value={xsl} onChange={setXsl} language="xml" height={560} />
import { lazy, Suspense } from 'react'
import { Centered } from '../../common'
import type { CodeEditorProps } from '../../common/CodeEditor'

const CodeEditor = lazy(() => import('../../common/CodeEditor'))

export function PageCodeEditor(props: CodeEditorProps) {
  return (
    <Suspense fallback={<Centered />}>
      <CodeEditor {...props} />
    </Suspense>
  )
}
