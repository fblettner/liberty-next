// New application: what stops Create in a stage, one short line each.
import styled from '@emotion/styled'
import { colors, fontSize, fonts } from '../../../theme'

const List = styled.ul`margin: 0; padding-left: 18px; color: ${colors.orange.main}; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; line-height: 1.5;`

export default function ProblemLines({ lines }: { lines: string[] }) {
  return <List data-new-app-problems>{[...new Set(lines)].map((l) => <li key={l}>{l}</li>)}</List>
}
