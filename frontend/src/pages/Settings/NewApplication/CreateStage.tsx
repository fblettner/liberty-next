// New application → 7 · Create: what will be done, one line per call, then — once Create is pressed in the page's header
// — each line as it runs: ✓ done (with what the server says), ● running, ○ waiting, ✗ failed with the server's words.
// A failure stops there: what was done stays done and is said (nothing is undone), the rest is not run.
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Check, Circle, CircleDot, Workflow, X } from 'lucide-react'
import { Banner, Button, SectionTitle } from '../../../common'
import { planSteps } from '../../../services/newApplication'
import type { DraftProblem, NewAppDraft, PlanStep, StageId, StepState } from '../../../types/newApplication'
import { colors, fontSize, fonts } from '../../../theme'
import { problemText } from './problems'

export interface RunState {
  steps: PlanStep[]
  states: Record<string, StepState>
  /** what each step's answer said */
  notes: Record<string, (string | { key: string; values?: Record<string, string | number> })[]>
  failed: { id: string; message: string } | null
  running: boolean
}

const List = styled.ol`list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; font-family: ${fonts.sans}; font-size: ${fontSize.sm};`
const Item = styled.li<{ $state: StepState }>`
  display: grid; grid-template-columns: 18px 1fr; gap: 8px; align-items: start;
  color: ${(p) => (p.$state === 'done' ? colors.green.main : p.$state === 'running' ? colors.blue.main : p.$state === 'failed' ? colors.red.main : colors.text.muted)};
  & .notes { grid-column: 2; color: ${colors.text.muted}; font-size: ${fontSize.micro}; display: flex; flex-direction: column; gap: 1px; }
  & .error { grid-column: 2; color: ${colors.red.main}; white-space: pre-wrap; }
`
const Fix = styled.button`
  border: 0; background: none; padding: 0; cursor: pointer; text-align: left; color: ${colors.orange.main}; font-family: ${fonts.sans}; font-size: ${fontSize.sm};
  &:hover { text-decoration: underline; }
`

const ICON: Record<StepState, typeof Check> = { done: Check, running: CircleDot, waiting: Circle, failed: X }

export default function CreateStage({ draft, run, problems, onStage, onStudio }: {
  draft: NewAppDraft; run: RunState | null; problems: DraftProblem[]; onStage: (s: StageId) => void; onStudio: () => void
}) {
  const { t } = useTranslation()
  const steps = run?.steps ?? planSteps(draft)
  const stateOf = (id: string): StepState => run?.states[id] ?? 'waiting'
  const done = steps.filter((s) => stateOf(s.id) === 'done')
  const finished = !!run && !run.running && !run.failed
  return (
    <>
      {!run && problems.length > 0 && (
        <>
          <SectionTitle tone="muted">{t('newApp.create.toFix', { count: problems.length })}</SectionTitle>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }} data-new-app-fix>
            {problems.map((p, i) => <Fix key={i} type="button" onClick={() => onStage(p.stage)}>{t(`newApp.stage.${p.stage}`)} · {problemText(t, p)}</Fix>)}
          </div>
        </>
      )}
      <SectionTitle tone="muted">{run ? t('newApp.create.running') : t('newApp.create.willDo', { count: steps.length })}</SectionTitle>
      <List data-new-app-steps>
        {steps.map((s) => {
          const state = stateOf(s.id)
          const Icon = ICON[state]
          return (
            <Item key={s.id} $state={state} data-step={s.id} data-state={state}>
              <Icon size={14} style={{ marginTop: 2 }} />
              <span>{t(s.text.key, s.text.values ?? {})}</span>
              {(run?.notes[s.id] ?? []).length > 0 && (
                <span className="notes">{run!.notes[s.id].map((n, i) => <span key={i}>{typeof n === 'string' ? n : t(n.key, n.values ?? {})}</span>)}</span>
              )}
              {run?.failed?.id === s.id && <span className="error">{run.failed.message}</span>}
            </Item>
          )
        })}
      </List>
      {run?.failed && (
        <Banner $tone="error" data-new-app-failed>
          {done.length ? t('newApp.create.failedAfter', { done: done.map((s) => t(s.text.key, s.text.values ?? {})).join(' · ') }) : t('newApp.create.failedFirst')}
        </Banner>
      )}
      {finished && (
        <Banner $tone="ok" data-new-app-done>
          {t('newApp.create.done', { app: draft.label.trim() || draft.app })}{' '}
          <Button $variant="primary" $size="sm" style={{ marginLeft: 8 }} onClick={onStudio}><Workflow size={13} /> {t('overview.openInStudio')}</Button>
        </Banner>
      )}
    </>
  )
}
