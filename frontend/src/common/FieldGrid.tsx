// A form's fields on one grid (sdk.ui.FieldGrid / GridField) — the App settings' and the pool editor's grid, shared: the
// same columns in every row and, in each row, three lines shared by its fields (the labels, the controls, the
// explanations), so the controls line up whatever a label or an explanation takes. Every child of the grid is a GridField
// (a button that ends the line is a GridField without a label). A field alone, not on a grid: `Field`.
import { useState, type CSSProperties, type ReactNode } from 'react'
import styled from '@emotion/styled'
import { colors, fontSize, fonts } from '../theme'
import { FieldLabel } from './Input'

/** *min*: the narrowest a column gets (default 210 px); *cols*: a fixed number of columns instead; *fit*: the fields
 *  share the whole width (as many columns as there are fields on the row, none left empty) — for a grid whose own
 *  width is already sized to its fields */
export const FieldGrid = styled.div<{ min?: string; cols?: number; fit?: boolean }>`
  display: grid; gap: 12px 14px;
  grid-template-columns: ${(p) => (p.cols ? `repeat(${p.cols}, minmax(0, 1fr))` : `repeat(${p.fit ? 'auto-fit' : 'auto-fill'}, minmax(min(${p.min ?? '210px'}, 100%), 1fr))`)};
  @media (max-width: 700px) { grid-template-columns: minmax(0, 1fr); }
`
const Cell = styled.div<{ $span?: string }>`
  display: grid; grid-template-rows: subgrid; grid-row: span 3; row-gap: 4px; min-width: 0; grid-column: ${(p) => p.$span ?? 'auto'};
  & > label { align-self: end; margin: 0; }
  /* the control never widens its column: a long choice is cut with an ellipsis, not drawn over the next field */
  & > div { min-width: 0; }
  & > .help { font-size: ${fontSize.sm}; color: ${colors.text.muted}; font-family: ${fonts.sans}; }
  /* a long explanation kept to one line until asked for (brief) */
  & > .help.brief { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; cursor: pointer; }
  & > .help.brief:hover { color: ${colors.text.secondary}; }
  & > .help.open { cursor: pointer; }
  @media (max-width: 700px) { grid-column: auto; }
`

/** A field: its label above, the control, a line of explanation under it. *wide*: two columns, or 'full' for the line.
 *  The explanation takes ONE line, cut with an ellipsis — the whole of it on hover, unfolded by a click — so a form
 *  whose explanations are long keeps its fields close together; ``brief={false}`` writes it in full. */
export function GridField({ label, help, wide, brief = true, style, children, ...rest }: {
  label?: ReactNode; help?: ReactNode; wide?: boolean | 'full'; brief?: boolean; style?: CSSProperties; children: ReactNode
} & Record<`data-${string}`, string | undefined>) {
  const [open, setOpen] = useState(false)
  const folds = brief && typeof help === 'string' && help.length > 0
  return (
    <Cell $span={wide === 'full' ? '1 / -1' : wide ? 'span 2' : undefined} style={style} {...rest}>
      <FieldLabel>{label ?? ''}</FieldLabel>
      <div>{children}</div>
      <div className={folds ? (open ? 'help open' : 'help brief') : 'help'} title={folds && !open && typeof help === 'string' ? help : undefined}
        onClick={folds ? () => setOpen((o) => !o) : undefined}>{help ?? ''}</div>
    </Cell>
  )
}
