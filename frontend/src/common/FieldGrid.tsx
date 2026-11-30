// A form's fields on one grid (sdk.ui.FieldGrid / GridField) — the App settings' and the pool editor's grid, shared: the
// same columns in every row and, in each row, three lines shared by its fields (the labels, the controls, the
// explanations), so the controls line up whatever a label or an explanation takes. Every child of the grid is a GridField
// (a button that ends the line is a GridField without a label). A field alone, not on a grid: `Field`.
import type { CSSProperties, ReactNode } from 'react'
import styled from '@emotion/styled'
import { colors, fontSize, fonts } from '../theme'
import { FieldLabel } from './Input'

/** *min*: the narrowest a column gets (default 210 px); *cols*: a fixed number of columns instead */
export const FieldGrid = styled.div<{ min?: string; cols?: number }>`
  display: grid; gap: 12px 14px;
  grid-template-columns: ${(p) => (p.cols ? `repeat(${p.cols}, minmax(0, 1fr))` : `repeat(auto-fill, minmax(${p.min ?? '210px'}, 1fr))`)};
  @media (max-width: 700px) { grid-template-columns: minmax(0, 1fr); }
`
const Cell = styled.div<{ $span?: string }>`
  display: grid; grid-template-rows: subgrid; grid-row: span 3; row-gap: 4px; min-width: 0; grid-column: ${(p) => p.$span ?? 'auto'};
  & > label { align-self: end; margin: 0; }
  & > .help { font-size: ${fontSize.sm}; color: ${colors.text.muted}; font-family: ${fonts.sans}; }
  @media (max-width: 700px) { grid-column: auto; }
`

/** A field: its label above, the control, a line of explanation under it. *wide*: two columns, or 'full' for the line. */
export function GridField({ label, help, wide, style, children, ...rest }: {
  label?: ReactNode; help?: ReactNode; wide?: boolean | 'full'; style?: CSSProperties; children: ReactNode
} & Record<`data-${string}`, string | undefined>) {
  return (
    <Cell $span={wide === 'full' ? '1 / -1' : wide ? 'span 2' : undefined} style={style} {...rest}>
      <FieldLabel>{label ?? ''}</FieldLabel>
      <div>{children}</div>
      <div className="help">{help ?? ''}</div>
    </Cell>
  )
}
