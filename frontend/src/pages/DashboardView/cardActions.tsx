// A dashboard card that acts (a stat card's `actions`, a list's `row_actions`): its buttons, run by the screens' action
// runner with the card's row as their context — `{COUNT}` in a label, `source = "COUNT"` in a bind —, a confirmation or
// a prompt as on a screen, a long job followed in its window (a `follow` step, keyed to the card); what it said shown
// on the card, the card read again after — and again when a job it started ends in the background.
import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Button } from '../../common/Button'
import { runChain } from '../TableView/actionRunner'
import { useActionPrompt } from '../TableView/useActionPrompt'
import { evalConditions, valueFor } from '../TableView/dialogHelpers'
import { fillTextTemplate } from '../../services/urlTemplate'
import { ended, followedJobs, progressOf, showJob, subscribeFollow } from '../../services/follow'
import type { Action } from '../../types/screens'
import { colors, fontSize, fonts, radius } from '../../theme'

type Row = Record<string, unknown>
type Said = { tone: 'ok' | 'warning' | 'error'; text: string }

const Chip = styled.button`display: inline-flex; align-items: center; gap: 6px; border: 1px solid ${colors.blue.border}; background: ${colors.blue.bg};
  color: ${colors.blue.main}; border-radius: ${radius.sm}; padding: 3px 8px; font-family: ${fonts.sans}; font-size: ${fontSize.micro}; cursor: pointer;
  & i { width: 7px; height: 7px; border-radius: 50%; background: ${colors.blue.main}; animation: card-job 1s ease-in-out infinite alternate; }
  @keyframes card-job { from { opacity: .3; } to { opacity: 1; } } @media (prefers-reduced-motion: reduce) { & i { animation: none; } }`
const SaidLine = styled.div<{ $tone: Said['tone'] }>`font-family: ${fonts.sans}; font-size: ${fontSize.micro}; line-height: 1.35;
  color: ${(p) => (p.$tone === 'error' ? colors.red.main : p.$tone === 'warning' ? colors.orange.main : colors.green.main)};`

/** an action is offered on a row when its `visible_when` holds there (none: always) */
export const offered = (a: Action, row: Row) => !a.visible_when?.length || evalConditions(a.visible_when, row)
/** an action's label with the row's values: "Resend all {COUNT}" */
export const labelOf = (a: Action, row: Row) => fillTextTemplate(a.label || a.id, (name) => valueFor(name, row) as string | undefined)

export function useCardActions(connector: string, cardKey: string, reload: () => void) {
  const navigate = useNavigate()
  const { requestPrompt, confirmStep, promptDialog } = useActionPrompt()
  const [busy, setBusy] = useState<string | null>(null)
  const [said, setSaid] = useState<Said | null>(null)
  // the jobs this card started: running in the background (a chip), read again when one ends
  const jobs = useSyncExternalStore(subscribeFollow, followedJobs).filter((j) => j.key === cardKey || j.key.startsWith(`${cardKey}#`))
  const endedSeen = useRef(new Set<number>())
  useEffect(() => {
    for (const j of jobs) if (ended(j.state) && !endedSeen.current.has(j.id)) { endedSeen.current.add(j.id); reload() }
  }, [jobs, reload])

  const run = async (a: Action, row: Row, rowKey?: string) => {
    setBusy(`${a.id}:${rowKey ?? ''}`); setSaid(null)
    try {
      const r = await runChain([a], {}, row, {
        defaultConnector: connector, requestPrompt, confirm: confirmStep, followKey: rowKey ? `${cardKey}#${rowKey}` : cardKey,
        navigate: (to, conn, params, screen) => {
          const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v != null && v !== '').map(([k, v]) => [k, String(v)])).toString()
          navigate((screen ? `/screen/${encodeURIComponent(conn)}/${encodeURIComponent(screen)}` : `/sql/${encodeURIComponent(conn)}/${encodeURIComponent(to)}`) + (qs ? `?${qs}` : ''))
        },
      })
      if (r.cancelled) return
      if (!r.ok) setSaid({ tone: 'error', text: r.error || labelOf(a, row) })
      else if (r.errors.length) setSaid({ tone: 'error', text: r.errors.join(' · ') })
      else if (r.warnings.length) setSaid({ tone: r.tone === 'error' ? 'error' : r.tone === 'warn' ? 'warning' : 'ok', text: r.warnings.join(' · ') })
      reload()
    } catch (e) {
      setSaid({ tone: 'error', text: e instanceof Error ? e.message : String(e) })
    } finally { setBusy(null) }
  }
  return { run, busy, said, promptDialog, jobs }
}

/** a card's foot: its buttons, the jobs it runs in the background, what the last one said */
export function CardFoot({ actions, row, card, extra }: { actions: Action[]; row: Row; card: ReturnType<typeof useCardActions>; extra?: ReactNode }) {
  const { t } = useTranslation()
  const shown = actions.filter((a) => offered(a, row))
  const running = card.jobs.filter((j) => !j.open && !ended(j.state))
  if (!shown.length && !running.length && !card.said && !extra) return null
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }} data-card-foot>
      {(shown.length > 0 || running.length > 0) && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
          {shown.map((a, i) => (
            <Button key={a.id} $size="sm" $variant={i === 0 ? 'primary' : 'ghost'} disabled={!!card.busy} onClick={() => void card.run(a, row)} data-card-action={a.id}>
              {card.busy === `${a.id}:` ? t('common.working') : labelOf(a, row)}</Button>))}
          {running.map((j) => {
            const p = progressOf(j.state)
            return <Chip key={j.id} type="button" onClick={() => showJob(j.id, true)} title={t('dashboard.jobOpen')} data-card-job>
              <i />{j.title}{p !== null ? ` · ${Math.round(p * 100)} %` : ''}</Chip>
          })}
        </div>)}
      {card.said && <SaidLine $tone={card.said.tone}>{card.said.text}</SaidLine>}
      {extra}
      {card.promptDialog}
    </div>
  )
}

/** the dashboard's own buttons, in its bar (`actions` of the dashboard: "Recompute"): run with no row, the jobs they
 *  run in the background, what the last one said — every card read again after (the `reload` of `useCardActions`) */
export function BarActions({ actions, card }: { actions: Action[]; card: ReturnType<typeof useCardActions> }) {
  const { t } = useTranslation()
  const running = card.jobs.filter((j) => !j.open && !ended(j.state))
  if (!actions.length) return null
  return (
    <span style={{ display: 'inline-flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }} data-dash-actions>
      {actions.map((a) => (
        <Button key={a.id} $size="sm" $variant="ghost" disabled={!!card.busy} onClick={() => void card.run(a, {})} data-dash-action={a.id}>
          {card.busy === `${a.id}:` ? t('common.working') : labelOf(a, {})}</Button>))}
      {running.map((j) => {
        const p = progressOf(j.state)
        return <Chip key={j.id} type="button" onClick={() => showJob(j.id, true)} title={t('dashboard.jobOpen')} data-card-job>
          <i />{j.title}{p !== null ? ` · ${Math.round(p * 100)} %` : ''}</Chip>
      })}
      {card.said && <SaidLine $tone={card.said.tone} as="span">{card.said.text}</SaidLine>}
      {card.promptDialog}
    </span>
  )
}
