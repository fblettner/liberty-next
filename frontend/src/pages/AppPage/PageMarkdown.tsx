// sdk.Markdown: a page draws markdown text (release notes, a flow's description…) as the framework does
// (common/Markdown). The markdown library is loaded only when a page draws some. Part of the CONTRACT (sdk.ts).
import { lazy, Suspense } from 'react'

const Impl = lazy(() => import('../../common/Markdown'))

export interface PageMarkdownProps {
  /** the markdown text */
  children: string
  /** tighter spacing (a side panel, a card) */
  compact?: boolean
}

export function PageMarkdown({ children, compact }: PageMarkdownProps) {
  return (
    <Suspense fallback={null}>
      <Impl compact={compact}>{children}</Impl>
    </Suspense>
  )
}
