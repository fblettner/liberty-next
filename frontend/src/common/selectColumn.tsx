// A grid's selection column: a box per row and one in the heading that takes every row the grid's search and
// filters leave (across its pages, the selectable ones), half-ticked while only some are. The box is a button: a
// tick never opens the row a click opens. What is selected is the caller's (a set of keys it chooses), so a
// selection outlives a sort, a filter or rows read again. Used by the pages' grid (sdk.Grid `selection`).
import styled from '@emotion/styled'
import type { ColumnDef, RowData } from '../types/table'
import { Check, Minus } from 'lucide-react'
import { colors } from '../theme'

export const SELECT_COLUMN_ID = '__select'

const Box = styled.button<{ $on: boolean }>`
  width: 15px; height: 15px; padding: 0; flex-shrink: 0; border-radius: 3px; cursor: pointer;
  border: 1.5px solid ${({ $on }) => ($on ? colors.blue.main : colors.border)};
  background: ${({ $on }) => ($on ? colors.blue.main : 'transparent')};
  display: inline-flex; align-items: center; justify-content: center; color: #fff; vertical-align: middle;
  transition: background 0.12s, border-color 0.12s;
  &:hover { border-color: ${colors.blue.main}; }
`

// the area around a row's box that takes the click: it reaches over the cell's own padding to its edges
const Hit = styled.span`
  display: flex; align-items: center; justify-content: center; cursor: pointer;
  margin: -8px -10px; padding: 8px 10px; min-height: 100%;
`

export interface SelectColumnOptions<T extends RowData> {
  /** the row's key in the selection */
  keyOf: (row: T) => string
  /** the selected keys */
  selected: ReadonlySet<string>
  /** the selection changed: the new set of keys */
  onChange: (next: Set<string>) => void
  /** whether the row may be selected (default: every row) */
  selectable?: (row: T) => boolean
  /** the boxes' titles */
  titles: { all: string; none: string; row: string }
}

export function selectColumn<T extends RowData>({ keyOf, selected, onChange, selectable, titles }: SelectColumnOptions<T>): ColumnDef<T, unknown> {
  const can = (row: T) => (selectable ? selectable(row) : true)
  return {
    id: SELECT_COLUMN_ID,
    header: ({ table }) => {
      const keys = table.getFilteredRowModel().rows
        .filter((r) => !r.getIsGrouped?.() && can(r.original)).map((r) => keyOf(r.original))
      const on = keys.filter((k) => selected.has(k)).length
      const all = keys.length > 0 && on === keys.length
      const next = () => {
        const n = new Set(selected)
        for (const k of keys) { if (all) n.delete(k); else n.add(k) }
        onChange(n)
      }
      return (
        <Box type="button" $on={on > 0} disabled={!keys.length} onClick={next} title={all ? titles.none : titles.all}
          aria-label={all ? titles.none : titles.all} data-select-all>
          {all ? <Check size={10} /> : on > 0 ? <Minus size={10} /> : null}
        </Box>
      )
    },
    size: 34, minSize: 34,
    enableSorting: false, enableHiding: false, enableColumnFilter: false, enableGrouping: false, enableResizing: false,
    meta: { internal: true, align: 'center' },
    cell: (info) => {
      if (info.row.getIsGrouped?.() || !can(info.row.original)) return null
      const key = keyOf(info.row.original)
      const on = selected.has(key)
      const flip = () => { const n = new Set(selected); if (on) n.delete(key); else n.add(key); onChange(n) }
      // the whole cell takes the click, not the box alone: a click just beside the box must tick the row, never open it
      return (
        <Hit onClick={(e) => { e.stopPropagation(); flip() }} data-select-hit>
          <Box type="button" $on={on} title={titles.row} aria-label={titles.row} aria-pressed={on} data-select-row>
            {on && <Check size={10} />}
          </Box>
        </Hit>
      )
    },
  }
}
