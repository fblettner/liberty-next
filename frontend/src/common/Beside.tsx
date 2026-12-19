// A list with the picked item's panel beside it (sdk.ui.Beside): a grid of rows, and — when something is picked — its
// panel to the right, the list keeping the rest of the width. On a narrow window the panel goes under the list.
import type { ReactNode } from 'react'
import styled from '@emotion/styled'
import { useViewport } from './useViewport'

const Wrap = styled.div<{ $cols: string }>`
  display: grid; grid-template-columns: ${(p) => p.$cols}; gap: 14px; flex: 1; min-height: 0; min-width: 0;
  & > .list { display: flex; flex-direction: column; min-height: 0; min-width: 0; }
  & > .side { display: flex; flex-direction: column; min-height: 0; min-width: 0; }
`

/** *children*: the list (a grid, filling the height); *side*: the picked item's panel, or nothing — then the list takes
 *  the whole width. *min* / *max*: the panel's width (default 420px to 560px). */
export function Beside({ side, children, min = '420px', max = '560px', ...rest }: {
  side?: ReactNode; children: ReactNode; min?: string; max?: string
} & Record<`data-${string}`, string | undefined>) {
  const { narrow } = useViewport()
  const shown = side != null && side !== false
  const cols = !shown ? 'minmax(0, 1fr)' : narrow ? 'minmax(0, 1fr)' : `minmax(0, 1fr) minmax(${min}, ${max})`
  return (
    <Wrap $cols={cols} {...rest}>
      <div className="list">{children}</div>
      {shown && <div className="side">{side}</div>}
    </Wrap>
  )
}
