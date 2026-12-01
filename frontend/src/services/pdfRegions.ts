// A PDF's regions — where each part of a document was drawn — placed over its pages as drawn on screen: the plain
// geometry of common/PdfView (no React). A region is in PDF points (1/72 inch), its origin the page's bottom-left
// corner as PDF says it (a renderer that writes from the top passes ``origin: 'top'``).

export interface PdfRegion {
  /** what the region is (a section's id): the value picked when it is clicked */
  id: string
  /** the page, from 0 */
  page: number
  x: number
  y: number
  width: number
  height: number
  /** said on the region when it is picked or hovered */
  label?: string
}

export interface Box { left: number; top: number; width: number; height: number }

/** a region as a box over its page drawn at *scale* (CSS pixels per PDF point), the page *pageHeight* points tall */
export function regionBox(r: PdfRegion, pageHeight: number, scale: number, origin: 'bottom' | 'top' = 'bottom'): Box {
  const top = origin === 'top' ? r.y : pageHeight - (r.y + r.height)
  return { left: r.x * scale, top: top * scale, width: r.width * scale, height: r.height * scale }
}

/** the regions of one page, the larger first — a smaller one drawn last stays clickable over the one it lies in */
export function regionsOf(regions: PdfRegion[] | undefined, page: number): PdfRegion[] {
  return (regions ?? []).filter((r) => r.page === page).sort((a, b) => b.width * b.height - a.width * a.height)
}

/** the regions a server gave as JSON text (often base64: an HTTP header), the malformed ones left out */
export function parseRegions(text: string | null | undefined, base64 = true): PdfRegion[] {
  if (!text) return []
  try {
    const raw = JSON.parse(base64 ? decodeBase64(text) : text)
    if (!Array.isArray(raw)) return []
    return raw.flatMap((r) => {
      const page = Number(r?.pageIndex ?? r?.page), x = Number(r?.x), y = Number(r?.y), width = Number(r?.width), height = Number(r?.height)
      const id = String(r?.sectionId ?? r?.id ?? '')
      return id && [page, x, y, width, height].every(Number.isFinite) ? [{ id, page, x, y, width, height }] : []
    })
  } catch {
    return []
  }
}

function decodeBase64(s: string): string {
  const bin = atob(s.trim())
  const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0))
  return new TextDecoder().decode(bytes)
}
