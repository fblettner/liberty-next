// Lines inside a card (sdk.ui.LineButton / EventLine): a line that opens what it says — its text, a line under it, a
// value at the end — and a line of a history — a tag, what happened, when, the message under it.
import type { ReactNode } from 'react'
import styled from '@emotion/styled'
import { colors, fontSize, fonts, radius } from '../theme'

const Btn = styled.button`
  display: flex; align-items: center; gap: 10px; width: calc(100% + 20px); margin: 0 -10px; padding: 8px 10px; border-radius: ${radius.md};
  border: none; border-top: 1px solid ${colors.border}; background: transparent; cursor: pointer; text-align: left;
  font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.secondary};
  &:disabled { cursor: default; } &:hover:not(:disabled) { background: var(--hover-subtle); }
  & .grow { flex: 1; min-width: 0; }
  & .main { color: ${colors.text.primary}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  & .sub { font-size: ${fontSize.micro}; color: ${colors.text.muted}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-top: 1px; }
  & .value { flex-shrink: 0; font-variant-numeric: tabular-nums; color: ${colors.text.primary}; font-weight: 600; }
  & .icon { flex-shrink: 0; display: inline-flex; color: ${colors.text.muted}; }
`

/** A line of a card that opens something: *main*, *sub* under it, *value* at the end; disabled when *onClick* is absent. */
export function LineButton({ icon, main, sub, value, aside, onClick, title, ...rest }: {
  icon?: ReactNode; main: ReactNode; sub?: ReactNode; value?: ReactNode; aside?: ReactNode; onClick?: () => void; title?: string
} & Record<`data-${string}`, string | undefined>) {
  return (
    <Btn type="button" onClick={onClick} disabled={!onClick} title={title} {...rest}>
      {icon != null && <span className="icon">{icon}</span>}
      <span className="grow"><div className="main">{main}</div>{sub != null && sub !== '' && <div className="sub">{sub}</div>}</span>
      {aside}
      {value != null && <span className="value">{value}</span>}
    </Btn>
  )
}

const Event = styled.div`
  display: grid; grid-template-columns: auto 1fr auto; gap: 2px 12px; align-items: baseline; padding: 8px 0; border-top: 1px solid ${colors.border};
  font-family: ${fonts.sans}; font-size: ${fontSize.sm};
  & .w { color: ${colors.text.primary}; overflow-wrap: anywhere; min-width: 0; }
  & .d { color: ${colors.text.muted}; font-family: ${fonts.mono}; font-size: ${fontSize.micro}; white-space: nowrap; }
  & .m { grid-column: 2 / 4; color: ${colors.text.secondary}; white-space: pre-wrap; overflow-wrap: anywhere; font-size: ${fontSize.micro}; line-height: 1.5; }
`

/** A line of a history: *tag* (a status, a kind), *what* happened, *when*, the *message* under it. */
export function EventLine({ tag, what, when, message, ...rest }: {
  tag?: ReactNode; what: ReactNode; when?: ReactNode; message?: ReactNode
} & Record<`data-${string}`, string | undefined>) {
  return (
    <Event {...rest}>
      <span>{tag}</span><span className="w">{what}</span><span className="d">{when}</span>
      {message != null && message !== '' && <span className="m">{message}</span>}
    </Event>
  )
}
