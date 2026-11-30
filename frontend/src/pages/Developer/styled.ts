// Shared layout of the Developer reference views (C12): the search over the list on the left (a NavList), the
// head card and the grid on the right, the detail popup's facts and code references.
import styled from '@emotion/styled'
import { Card } from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'

// the search box at the top of a NavList (its `header`)
export const NavSearch = styled.div`
  position: relative;
  & svg { position: absolute; left: 10px; top: 50%; transform: translateY(-50%); color: ${colors.text.muted}; }
  & input { width: 100%; box-sizing: border-box; padding: 7px 10px 7px 30px; border-radius: ${radius.md}; border: 1px solid ${colors.border};
    background: ${colors.bg.input}; color: ${colors.text.primary}; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; outline: none; }
  & input:focus { border-color: ${colors.blue.border}; }
`
/** a NavList header's row: its first part (the search, a filter) takes the room, then the buttons acting on the list (expand / collapse all) */
export const NavTools = styled.div`display: flex; align-items: center; gap: 2px; flex-wrap: wrap;
  & > :first-child { flex: 1 1 160px; min-width: 0; margin-right: 4px; }`
/** a NavList line's part dimmed: a section with no match while searching */
export const Dim = styled.span<{ $on: boolean }>`opacity: ${(p) => (p.$on ? 0.45 : 1)};`
/** the missing count at a NavList line's end */
export const Gaps = styled.span`color: ${colors.red.main};`
// beside a NavList (in a NavSplit): the right side takes the rest of the width and the full height
export const Main = styled.div`display: flex; flex-direction: column; gap: 12px; min-height: 0; flex: 1; min-width: 0; align-self: stretch;`
export const Head = styled(Card)`display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
  & .title { font-family: ${fonts.mono}; font-size: ${fontSize.lg}; font-weight: 600; color: ${colors.text.primary}; }
  & .sub { color: ${colors.text.muted}; font-size: ${fontSize.sm}; }`
export const Mono = styled.span`font-family: ${fonts.mono};`
export const Tags = styled.span`display: inline-flex; gap: 4px; flex-wrap: nowrap; overflow: hidden; max-width: 100%;`
export const TAGS_SHOWN = 3
export const RefRow = styled.div`
  display: grid; grid-template-columns: 110px minmax(0, 1fr); gap: 14px; padding: 6px 0; border-bottom: 1px solid ${colors.border};
  &:last-child { border-bottom: none; }
  & .file { font-family: ${fonts.mono}; font-size: ${fontSize.micro}; color: ${colors.blue.main}; }
  & .code { font-family: ${fonts.mono}; font-size: ${fontSize.micro}; color: ${colors.text.secondary}; white-space: pre-wrap; overflow-wrap: anywhere; margin-top: 2px; }
`
export const Label = styled.div`color: ${colors.text.muted}; font-size: ${fontSize.sm}; font-weight: 600; margin: 14px 0 4px; padding-bottom: 4px; border-bottom: 1px solid ${colors.border};`
