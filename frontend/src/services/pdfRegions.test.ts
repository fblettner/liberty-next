import { describe, expect, it } from 'vitest'
import { parseRegions, regionBox, regionsOf } from './pdfRegions'

describe('pdfRegions', () => {
  it('places a region from the bottom-left origin onto the page drawn from the top', () => {
    // A4 is 842 points tall: a band 100 points tall whose bottom is 642 points up starts 100 points from the top
    expect(regionBox({ id: 'h', page: 0, x: 20, y: 642, width: 555, height: 100 }, 842, 1.5))
      .toEqual({ left: 30, top: 150, width: 832.5, height: 150 })
    expect(regionBox({ id: 'h', page: 0, x: 20, y: 100, width: 10, height: 10 }, 842, 1, 'top').top).toBe(100)
  })

  it('lists a page\'s regions, the larger first so the smaller stay clickable', () => {
    const rs = [{ id: 'a', page: 0, x: 0, y: 0, width: 10, height: 10 }, { id: 'b', page: 0, x: 0, y: 0, width: 100, height: 100 },
      { id: 'c', page: 1, x: 0, y: 0, width: 5, height: 5 }]
    expect(regionsOf(rs, 0).map((r) => r.id)).toEqual(['b', 'a'])
    expect(regionsOf(undefined, 0)).toEqual([])
  })

  it('reads NomaUBL\'s X-Pdf-Regions header (base64 JSON), the malformed left out', () => {
    const json = JSON.stringify([{ sectionId: 'lineTable', pageIndex: 0, x: 20, y: 300, width: 555, height: 200 }, { sectionId: 'x', pageIndex: 'z' }])
    const b64 = btoa(json)
    expect(parseRegions(b64)).toEqual([{ id: 'lineTable', page: 0, x: 20, y: 300, width: 555, height: 200 }])
    expect(parseRegions(json, false)).toHaveLength(1)
    expect(parseRegions('not base64 !')).toEqual([])
    expect(parseRegions('')).toEqual([])
  })
})
