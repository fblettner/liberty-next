// A PDF drawn for a page an application ships (`sdk.PdfView`, contract version 19), with the regions a server says
// it drew laid over it — pdf.js is loaded the first time a page draws one, never with the page itself.
//
//   <sdk.PdfView data={pdfBytes} regions={sdk.parseRegions(header)} picked={id} onPick={setId} />
import { lazy, Suspense } from 'react'
import { Centered } from '../../common'
import type { PdfViewProps } from '../../common/PdfView'

const PdfView = lazy(() => import('../../common/PdfView'))

export function PagePdfView(props: PdfViewProps) {
  return (
    <Suspense fallback={<Centered />}>
      <PdfView {...props} />
    </Suspense>
  )
}
