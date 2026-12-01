// A PDF drawn page by page (pdf.js), with the regions a server says it drew (a template's sections) laid over it:
// hovered, picked, clicked to pick. NOT re-exported from `common/index.ts` — pdf.js is heavy, its consumers load this
// lazily (pages/AppPage/PagePdfView). Geometry in services/pdfRegions.
import * as pdfjs from 'pdfjs-dist'
import pdfWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import styled from '@emotion/styled'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { colors, fonts, fontSize, radius } from '../theme'
import { Centered } from './Spinner'
import { regionBox, regionsOf, type PdfRegion } from '../services/pdfRegions'

;(pdfjs.GlobalWorkerOptions as { workerSrc: string }).workerSrc = pdfWorker as string

const Wrap = styled.div`display: flex; flex-direction: column; align-items: center; gap: 14px; padding: 14px; overflow: auto; min-height: 0; flex: 1;
  background: var(--hover-subtle); border-radius: ${radius.md};`
const Page = styled.div`position: relative; background: white; box-shadow: 0 8px 26px rgba(0, 0, 0, .35); border-radius: 2px; flex: none;`
const Region = styled.button<{ $on: boolean }>`position: absolute; border-radius: 3px; cursor: pointer; padding: 0; background: transparent;
  border: ${(p) => (p.$on ? `2px solid ${colors.blue.main}` : '1px dashed transparent')};
  &:hover { border-color: ${colors.blue.main}; background: rgba(10, 132, 255, .05); }
  & .tg { position: absolute; top: -10px; left: 6px; display: none; font-family: ${fonts.sans}; font-size: 10px; line-height: 1; padding: 3px 6px;
    border-radius: 4px; background: ${colors.blue.main}; color: white; white-space: nowrap; }
  &:hover .tg { display: block; } ${(p) => (p.$on ? '& .tg { display: block; }' : '')}`
const Note = styled.div`font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.muted}; padding: 30px 0;`

export interface PdfViewProps {
  /** the PDF: its bytes, a Blob, or base64 text; null while there is none */
  data: Blob | ArrayBuffer | Uint8Array | string | null
  /** where each part was drawn (PDF points, see services/pdfRegions) — clickable when *onPick* is given */
  regions?: PdfRegion[]
  /** the region picked (its id): outlined */
  picked?: string | null
  onPick?: (id: string) => void
  /** CSS pixels per PDF point (1.4 draws an A4 page about 830 pixels tall); left out, the page fits the width it has */
  scale?: number
  /** a new PDF is on its way: the one shown stays, dimmed */
  loading?: boolean
  /** the regions' origin: PDF's bottom-left (default), or the top */
  origin?: 'bottom' | 'top'
}

type Drawn = { height: number; width: number; points: number }

async function bytesOf(data: NonNullable<PdfViewProps['data']>): Promise<Uint8Array> {
  if (typeof data === 'string') return Uint8Array.from(atob(data), (c) => c.charCodeAt(0))
  if (data instanceof Blob) return new Uint8Array(await data.arrayBuffer())
  return data instanceof Uint8Array ? data : new Uint8Array(data)
}

export default function PdfView({ data, regions, picked, onPick, scale: given, loading, origin = 'bottom' }: PdfViewProps) {
  const { t } = useTranslation()
  const [pages, setPages] = useState<Drawn[]>([])
  const [error, setError] = useState('')
  const canvases = useRef<(HTMLCanvasElement | null)[]>([])
  // no scale given: the page as wide as the frame (an A4 page is 595 points wide), followed when the frame resizes
  const wrap = useRef<HTMLDivElement | null>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    const el = wrap.current
    if (given || !el) return
    const ro = new ResizeObserver(() => setWidth(Math.round(el.clientWidth)))
    ro.observe(el)
    return () => ro.disconnect()
  }, [given, data])
  const scale = given ?? (width > 0 ? Math.max(0.5, Math.min(2.2, (width - 30) / 595)) : 1.2)

  useEffect(() => {
    let gone = false
    if (!data) { setPages([]); return }
    void (async () => {
      try {
        const pdf = await pdfjs.getDocument({ data: await bytesOf(data) }).promise
        const drawn: Drawn[] = []
        for (let i = 1; i <= pdf.numPages; i++) {
          const page = await pdf.getPage(i)
          const vp = page.getViewport({ scale })
          drawn.push({ width: vp.width, height: vp.height, points: page.getViewport({ scale: 1 }).height })
        }
        if (gone) return
        setError(''); setPages(drawn)
        // the canvases are there once the pages are laid out: draw them then
        requestAnimationFrame(async () => {
          for (let i = 1; i <= pdf.numPages && !gone; i++) {
            const canvas = canvases.current[i - 1]
            if (!canvas) continue
            const page = await pdf.getPage(i)
            const vp = page.getViewport({ scale: scale * (window.devicePixelRatio || 1) })
            canvas.width = vp.width; canvas.height = vp.height
            const ctx = canvas.getContext('2d')
            if (ctx) await page.render({ canvas, canvasContext: ctx, viewport: vp }).promise
          }
        })
      } catch (e) {
        if (!gone) setError(e instanceof Error ? e.message : String(e))
      }
    })()
    return () => { gone = true }
  }, [data, scale])

  if (error) return <Wrap><Note>{t('pdfView.unreadable', { e: error })}</Note></Wrap>
  if (!data) return <Wrap>{loading ? <Centered /> : <Note>{t('pdfView.none')}</Note>}</Wrap>
  return (
    <Wrap ref={wrap} style={{ opacity: loading ? 0.55 : 1 }} data-pdf-view>
      {pages.map((p, i) => (
        <Page key={i} style={{ width: p.width, height: p.height }}>
          <canvas ref={(el) => { canvases.current[i] = el }} style={{ width: p.width, height: p.height, display: 'block' }} />
          {onPick && regionsOf(regions, i).map((r) => {
            const b = regionBox(r, p.points, scale, origin)
            return (
              <Region key={`${r.id}@${b.top}`} type="button" $on={picked === r.id} style={b} title={r.label ?? r.id} aria-label={r.label ?? r.id}
                onClick={() => onPick(r.id)} data-region={r.id}>
                <span className="tg">{r.label ?? r.id}</span>
              </Region>)
          })}
        </Page>))}
    </Wrap>
  )
}
