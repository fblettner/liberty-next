// A small read-only table (sdk.ui.SimpleTable): a summary of a few lines with its total — not the data grid. Plain
// <table> markup: <th> headings, `num` right-aligned figures, `muted` / `mono` cells, a <tfoot> total in bold.
import styled from '@emotion/styled'
import { colors, fontSize, fonts } from '../theme'

export const SimpleTable = styled.table`
  width: 100%; border-collapse: collapse; font-size: ${fontSize.sm}; font-family: ${fonts.sans};
  & th { text-align: left; padding: 4px 8px; font-size: ${fontSize.micro}; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em;
    color: ${colors.text.muted}; border-bottom: 1px solid ${colors.border}; white-space: nowrap; }
  & td { padding: 5px 8px; border-bottom: 1px solid ${colors.border}; color: ${colors.text.primary}; vertical-align: top; }
  & .num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
  & .muted { color: ${colors.text.muted}; } & .mono { font-family: ${fonts.mono}; }
  & tfoot td { font-weight: 600; border-bottom: none; border-top: 1px solid ${colors.border}; }
  & tbody tr:last-of-type td { border-bottom: none; }
`
