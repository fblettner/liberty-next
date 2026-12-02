// nomaflow run detail — run summary + step table + the run's LOG. The point of
// this page: a scheduled job's log is viewable in the UI, not just stdout.
//
// GET /admin/jobs/runs/:runId returns {run, steps, logs}. While the run is
// RUNNING/QUEUED the page polls every 2s — the logs endpoint serves the live
// in-memory buffer for an active run, so the log grows in view even mid-step
// (including a hung step). Once the run reaches a terminal state, polling stops
// and the log is the durable copy.
import { Fragment, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { ArrowLeft, Download, Pause, Play, RefreshCw, ScrollText, Sparkles, Workflow } from 'lucide-react'
import { api, ApiError } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { PageLayout, Button, Banner, Centered, Card, Tag, Mono } from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'
import type { RunDetailResponse, RunState, StepRunInfo } from './types'
import { STATE_TONE, downloadRunFile, downloadRunInput } from './util'
import { skippedOnPurpose } from '../../services/runSteps'
import { can } from '../../services/permissions'
import { askAssistant } from '../../services/askAssistant'
import { failedStep, runQuestion, stepFailed } from '../../services/runQuestion'

const POLL_MS = 2000
const ACTIVE: RunState[] = ['RUNNING', 'QUEUED']

const Toolbar = styled.div`display: flex; align-items: center; gap: 8px; margin-bottom: 14px; flex-wrap: wrap;`
const Spacer = styled.div`flex: 1;`
const Section = styled(Card)`display: flex; flex-direction: column; gap: 10px; margin-bottom: 14px;`
const SectionTitle = styled.div`
  display: flex; align-items: center; gap: 7px;
  font-weight: 600; color: ${colors.text.primary}; font-size: ${fontSize.md};
`
const SummaryGrid = styled.div`
  display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 10px;
`
const Field = styled.div`display: flex; flex-direction: column; gap: 2px;`
const FieldLabel = styled.span`font-size: ${fontSize.sm}; color: ${colors.text.muted};`
const FieldValue = styled.span`font-size: ${fontSize.sm}; color: ${colors.text.secondary};`
const StepHeaderRow = styled.div`
  display: grid; grid-template-columns: 28px 1.4fr 0.9fr 0.6fr 0.9fr 2fr;
  gap: 10px; padding: 4px 8px; font-size: ${fontSize.sm}; color: ${colors.text.muted};
`
const StepRow = styled.div`
  display: grid; grid-template-columns: 28px 1.4fr 0.9fr 0.6fr 0.9fr 2fr;
  gap: 10px; padding: 7px 8px; align-items: center;
  border-top: 1px solid ${colors.border}; font-size: ${fontSize.sm};
`
// "→ <child_job_id>" link next to a call_job step's name — clickable, takes
// the operator into the child run's detail page. Renders inline so the row
// height stays compact.
const ChildRunLink = styled.button`
  background: transparent; border: none; padding: 0 2px; cursor: pointer;
  font-family: ${fonts.mono}; font-size: ${fontSize.sm};
  color: ${colors.blue.main};
  &:hover { text-decoration: underline; }
`
const StepCell = styled.span`
  color: ${colors.text.secondary}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
`
// The error column — collapsed by default (one line, ellipsis) so the table reads compactly;
// click toggles to a wrapped pre-block that shows the full message. Hover hint communicates
// that it's clickable. Long stack traces stay readable via the scrollable max-height.
const ErrorCell = styled.span<{ $expanded?: boolean }>`
  color: ${({ $expanded }) => ($expanded ? colors.text.primary : colors.text.secondary)};
  cursor: pointer; user-select: text;
  ${({ $expanded }) => $expanded
    ? `white-space: pre-wrap; word-break: break-word; max-height: 240px; overflow: auto;
       background: ${colors.bg.input}; padding: 6px 8px; border-radius: ${radius.sm};
       font-family: ${fonts.mono}; font-size: ${fontSize.sm};`
    : `overflow: hidden; text-overflow: ellipsis; white-space: nowrap;`}
  &:hover { color: ${colors.text.primary}; }
`
const LogBox = styled.pre`
  margin: 0; padding: 12px; max-height: 460px; overflow: auto;
  background: ${colors.bg.input}; border: 1px solid ${colors.border}; border-radius: ${radius.md};
  font-family: ${fonts.mono}; font-size: ${fontSize.sm}; color: ${colors.text.secondary};
  white-space: pre-wrap; word-break: break-word;
`
const LiveDot = styled.span`
  display: inline-flex; align-items: center; gap: 5px; font-size: ${fontSize.sm}; color: ${colors.blue.main};
  &::before {
    content: ''; width: 7px; height: 7px; border-radius: 50%;
    background: ${colors.blue.main}; animation: nfpulse 1.4s ease-in-out infinite;
  }
  @keyframes nfpulse { 0%,100% { opacity: 0.3; } 50% { opacity: 1; } }
`
const EmptyLog = styled.div`color: ${colors.text.muted}; font-size: ${fontSize.sm}; padding: 8px 2px;`
// Right-aligned controls inside the log SectionTitle row (follow toggle + status hint).
const LogControls = styled.div`
  margin-left: auto; display: inline-flex; align-items: center; gap: 8px;
  font-size: ${fontSize.sm}; color: ${colors.text.muted};
`

function fmt(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString() : '—'
}

/**
 * @param runIdProp When provided, the component reads its run id from props instead of
 * react-router's ``useParams`` — lets the TabHost render this page inside a workspace tab
 * (the row_click_route on Job Runs opens a ``nomaflow_run`` tab whose id is the run id).
 * Falls back to the route param so the standalone ``/nomaflow/runs/:runId`` route still works.
 */
export default function RunDetail({ runId: runIdProp }: { runId?: string } = {}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  // Back to where the run was opened from (the jobs list, the runs list, a parent run); opened from a
  // link with nothing before it in this tab's history, to the jobs list.
  const location = useLocation()
  const goBack = () => (location.key !== 'default' ? navigate(-1) : navigate('/nomaflow'))
  const params = useParams()
  const runId = runIdProp ?? params.runId ?? ''
  const [data, setData] = useState<RunDetailResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const logRef = useRef<HTMLPreElement | null>(null)
  // Follow mode (auto-scroll the log to the bottom as new lines arrive).
  // Default: ON while the run is live. Toggled OFF when the operator scrolls
  // up (smart auto-pause — matches Datadog / Grafana / kubectl follow UX) or
  // clicks the Pause button. Resumes automatically when the operator scrolls
  // back to within 8px of the bottom, OR explicitly via the Follow button.
  const [follow, setFollow] = useState(true)
  // Step rows whose error cell the operator has expanded. The cell starts truncated to keep
  // the table dense; click toggles to a wrapped scroll-block. Keyed by ``${step_index}.${attempt}``
  // (one row per retry attempt) so a retried step's per-attempt errors expand independently.
  const [expandedErrors, setExpandedErrors] = useState<Set<string>>(new Set())
  const toggleError = useCallback((key: string) => {
    setExpandedErrors((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key); else next.add(key)
      return next
    })
  }, [])

  const load = useCallback(() => {
    api.get<RunDetailResponse>(`/admin/jobs/runs/${encodeURIComponent(runId)}`)
      .then((r) => { setData(r); setError(null) })
      .catch((e) => setError(e instanceof ApiError
        ? (e.status === 403 ? t('nomaflow.superuserRequired') : e.message)
        : String(e)))
  }, [runId, t])
  useEffect(load, [load])

  // Poll while the run is active — the logs endpoint serves the live buffer,
  // so the log + step states refresh in view. Stop once it's terminal.
  const active = data != null && ACTIVE.includes(data.run.state)
  useEffect(() => {
    if (!active) return
    const h = setInterval(load, POLL_MS)
    return () => clearInterval(h)
  }, [active, load])

  // Keep the log scrolled to the tail while follow is on AND the run is live —
  // useLayoutEffect so the scroll happens before paint (no visible jump).
  // When follow is off the position is left alone so the operator can read
  // earlier lines without the 2-second poll snapping them back to the bottom.
  useLayoutEffect(() => {
    if (active && follow && logRef.current) {
      logRef.current.scrollTop = logRef.current.scrollHeight
    }
  }, [data, active, follow])

  // Smart auto-pause: as soon as the operator scrolls up from the bottom, drop
  // follow. As soon as they scroll back to the bottom (within 8px tolerance —
  // any tighter and a 1px rounding glitch breaks resume), re-enable it. The
  // explicit toggle button still works either way.
  const onLogScroll = useCallback(() => {
    const el = logRef.current
    if (!el) return
    const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight <= 8
    setFollow((prev) => (prev === atBottom ? prev : atBottom))
  }, [])

  // Save the current log buffer as a .log file. Reuses the blob+anchor pattern
  // from common/DataTable.tsx (the codebase's download convention). Uses the
  // in-view ``data.logs`` rather than re-fetching, so what you download is
  // exactly what you see on screen at click time.
  const downloadLog = useCallback(() => {
    if (!data?.logs) return
    const blob = new Blob([data.logs], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    Object.assign(document.createElement('a'), {
      href: url,
      download: `nomaflow-run-${runId}.log`,
    }).click()
    URL.revokeObjectURL(url)
  }, [data?.logs, runId])

  // "Ask the assistant" about a failure: on a failed run (about its failed step, else the run) and on each failed
  // step — offered to who may chat; the chat drawer opens on the question (services/runQuestion, askAssistant).
  const { user } = useAuth()
  const mayAsk = can(user, 'ai:chat')
  const ask = (step: StepRunInfo | null) => {
    if (data) askAssistant(runQuestion(data.run, step, (key, values) => t(key, values)))
  }

  return (
    <PageLayout
      icon={<Workflow size={18} />}
      title={t('nomaflow.run.title')}
      description={data ? `${data.run.job_id} · ${runId}` : runId}
    >
      <Toolbar>
        <Button $variant="ghost" $size="sm" onClick={goBack}>
          <ArrowLeft size={14} /> {t('common.goBack')}
        </Button>
        <Spacer />
        {active && <LiveDot>{t('nomaflow.run.live')}</LiveDot>}
        <Button $variant="ghost" $size="sm" onClick={load}>
          <RefreshCw size={14} /> {t('common.reload')}
        </Button>
      </Toolbar>

      {error && <Banner $tone="error">{error}</Banner>}
      {!data && !error && <Centered />}

      {data && (
        <>
          <Section>
            <SectionTitle>
              {t('nomaflow.run.summary')}
              <Tag $tone={STATE_TONE[data.run.state]}>{t(`jobrun.state.${data.run.state}`, { defaultValue: data.run.state })}</Tag>
              {mayAsk && data.run.state === 'FAILED' && (
                <LogControls>
                  <Button $variant="ghost" $size="sm" data-run-ask onClick={() => ask(failedStep(data.steps))}>
                    <Sparkles size={14} /> {t('nomaflow.run.ask')}
                  </Button>
                </LogControls>
              )}
            </SectionTitle>
            <SummaryGrid>
              <Field>
                <FieldLabel>{t('nomaflow.run.job')}</FieldLabel>
                <FieldValue><Mono>{data.run.job_id}</Mono></FieldValue>
              </Field>
              <Field>
                <FieldLabel>{t('nomaflow.run.trigger')}</FieldLabel>
                <FieldValue>{data.run.trigger_kind}{data.run.triggered_by ? ` · ${data.run.triggered_by}` : ''}</FieldValue>
              </Field>
              <Field data-run-pool>
                <FieldLabel>{t('nomaflow.run.environment')}</FieldLabel>
                <FieldValue>{data.run.pool ? <Mono>{data.run.pool}</Mono> : t('nomaflow.run.environmentMain')}</FieldValue>
              </Field>
              <Field>
                <FieldLabel>{t('nomaflow.run.started')}</FieldLabel>
                <FieldValue>{fmt(data.run.started_at)}</FieldValue>
              </Field>
              <Field>
                <FieldLabel>{t('nomaflow.run.finished')}</FieldLabel>
                <FieldValue>{fmt(data.run.finished_at)}</FieldValue>
              </Field>
              <Field>
                <FieldLabel>{t('nomaflow.run.rows')}</FieldLabel>
                <FieldValue>{data.run.rows_affected ?? '—'}</FieldValue>
              </Field>
            </SummaryGrid>
            {data.run.error_message && (
              <Banner $tone="error">{data.run.error_message}</Banner>
            )}
          </Section>

          {/* Per-fire overrides — shows what the operator picked when they
              clicked Run (log_level, step_enabled toggles, params, op_kwargs).
              Empty for scheduled fires + runs from before the RunOverrides
              table existed; the OverridesSection helper hides itself in that
              case so the page stays clean. */}
          <OverridesSection overrides={data.overrides} />

          <Section>
            <SectionTitle>{t('nomaflow.run.steps', { count: data.steps.length })}</SectionTitle>
            <div>
              <StepHeaderRow>
                <span>#</span>
                <span>{t('nomaflow.steps.name')}</span>
                <span>{t('nomaflow.run.colType')}</span>
                <span>{t('nomaflow.run.colAttempt')}</span>
                <span>{t('nomaflow.run.colState')}</span>
                <span>{t('nomaflow.run.colError')}</span>
              </StepHeaderRow>
              {data.steps.map((s) => {
                const key = `${s.step_index}.${s.attempt}`
                const expanded = expandedErrors.has(key)
                // a step the user did not pick (or turned off here): Skipped, not a failure — no error text
                const skipped = skippedOnPurpose(s)
                const err = skipped ? '' : s.error_message ?? ''
                // call_job step that spawned a child run — surface the child
                // as a clickable Mono next to the step name (parent → child
                // drill-through, the natural follow-up after a failed parent
                // step). Falls back to the step name alone for any other step
                // type or for call_job steps whose child wasn't tracked.
                const childRunId = s.extras?.child_run_id
                const childJobId = s.extras?.child_job_id
                const rejectsFile = s.extras?.rejects_file
                const input = (data.inputs ?? []).find((x) => x.step === s.step_name)
                const reportFile = s.step_type === 'report' ? s.extras?.file : undefined
                const attached = s.step_type === 'notify' && Array.isArray(s.extras?.attached) ? (s.extras.attached as string[]) : []
                const loadCounts = s.step_type === 'file_load' && s.extras && typeof s.extras.read === 'number'
                  ? t('nomaflow.run.loadCounts', { read: s.extras.read, inserted: s.extras.inserted ?? 0, rejected: s.extras.rejected ?? 0 })
                  : null
                return (
                  <StepRow key={key}>
                    <StepCell>{s.step_index}</StepCell>
                    <StepCell>
                      <Mono>{s.step_name}</Mono>
                      {childRunId && (
                        <>
                          {' '}
                          <ChildRunLink
                            onClick={() => navigate(`/nomaflow/runs/${encodeURIComponent(childRunId)}`)}
                            title={t('nomaflow.run.openChildRun')}
                          >
                            → {childJobId ?? 'child'}
                          </ChildRunLink>
                        </>
                      )}
                      {loadCounts && <div style={{ fontSize: fontSize.micro, color: colors.text.muted }}>{loadCounts}</div>}
                      {input && (
                        <div>
                          <ChildRunLink onClick={() => { if (runId) void downloadRunInput(runId, input.step, input.name).catch(() => undefined) }} title={t('nomaflow.run.uploadedFile')}>
                            <Download size={11} /> {input.name}
                          </ChildRunLink>
                        </div>
                      )}
                      {rejectsFile && (
                        <div>
                          <ChildRunLink onClick={() => { if (runId) void downloadRunFile(runId, rejectsFile).catch(() => undefined) }} title={rejectsFile}>
                            <Download size={11} /> {t('nomaflow.run.rejects')}
                          </ChildRunLink>
                        </div>
                      )}
                      {reportFile && (
                        <div>
                          <ChildRunLink onClick={() => { if (runId) void downloadRunFile(runId, reportFile).catch(() => undefined) }} title={reportFile}>
                            <Download size={11} /> {reportFile.replace(`${runId}-`, '')}
                          </ChildRunLink>
                        </div>
                      )}
                      {attached.length > 0 && <div style={{ fontSize: fontSize.micro, color: colors.text.muted }}>{t('nomaflow.run.attached', { files: attached.join(', ') })}</div>}
                    </StepCell>
                    <StepCell>{s.step_type}</StepCell>
                    <StepCell>{s.attempt}</StepCell>
                    <StepCell>{skipped
                      ? <Tag $tone="neutral" data-step-skipped>{t('nomaflow.run.skipped')}</Tag>
                      : <Tag $tone={STATE_TONE[s.state]}>{t(`jobrun.state.${s.state}`, { defaultValue: s.state })}</Tag>}
                      {mayAsk && stepFailed(s) && (
                        <>
                          {' '}
                          <ChildRunLink data-step-ask onClick={() => ask(s)} title={t('nomaflow.run.askStepTitle')} aria-label={t('nomaflow.run.askStepTitle')}>
                            <Sparkles size={12} />
                          </ChildRunLink>
                        </>
                      )}
                    </StepCell>
                    {/* Errors are long (psycopg messages, stack traces) so the cell starts
                        truncated and clicks toggle a wrapped scroll-block. Empty errors aren't
                        clickable — there's nothing to expand. */}
                    <ErrorCell
                      $expanded={expanded && err.length > 0}
                      onClick={err ? () => toggleError(key) : undefined}
                      title={!expanded && err ? t('nomaflow.run.clickToExpand') : undefined}
                    >
                      {err}
                    </ErrorCell>
                  </StepRow>
                )
              })}
            </div>
          </Section>

          <Section>
            <SectionTitle>
              <ScrollText size={15} /> {t('nomaflow.run.log')}
              {/* Right-aligned log controls. The Download button is always
                  available when there's a log to download (live OR terminal);
                  the Follow toggle only matters while the run is streaming. */}
              <LogControls>
                {active && (
                  <>
                    <span>{follow ? t('nomaflow.run.followOn') : t('nomaflow.run.followOff')}</span>
                    <Button $variant="ghost" $size="sm" onClick={() => setFollow((v) => !v)}>
                      {follow
                        ? <><Pause size={14} /> {t('nomaflow.run.followPause')}</>
                        : <><Play size={14} /> {t('nomaflow.run.followResume')}</>}
                    </Button>
                  </>
                )}
                {data.logs && (
                  <Button $variant="ghost" $size="sm" onClick={downloadLog}>
                    <Download size={14} /> {t('nomaflow.run.downloadLog')}
                  </Button>
                )}
              </LogControls>
            </SectionTitle>
            {data.logs
              ? <LogBox ref={logRef} onScroll={onLogScroll}>{data.logs}</LogBox>
              : <EmptyLog>{t('nomaflow.run.noLog')}</EmptyLog>}
          </Section>
        </>
      )}
    </PageLayout>
  )
}

// ── per-fire overrides section ────────────────────────────────────────────────────
//
// Renders the snapshot the runner captured when the operator clicked Run —
// log_level, step toggles, params, op_kwargs. Hides itself entirely when
// nothing was overridden (scheduled fires + pre-feature runs) so the page
// stays clean for the common case. Kept inline in this file because it's
// purely a presentational helper; lifting it to its own module would be
// premature abstraction.
const OverridesGrid = styled.div`
  display: grid; grid-template-columns: 200px 1fr; gap: 8px 14px;
  align-items: start;
`
const OverridesKey = styled.span`
  font-family: ${fonts.mono}; font-size: ${fontSize.sm}; color: ${colors.text.muted};
`
const OverridesValue = styled.span`
  font-family: ${fonts.mono}; font-size: ${fontSize.sm}; color: ${colors.text.primary};
  white-space: pre-wrap; word-break: break-word;
`
const OverridesSubHead = styled.div`
  font-size: ${fontSize.sm}; color: ${colors.text.secondary}; font-weight: 600;
  margin-top: 6px;
`

function OverridesSection({ overrides }: { overrides: RunDetailResponse['overrides'] }) {
  const { t } = useTranslation()
  if (!overrides) return null
  const hasLogLevel = !!overrides.log_level
  const hasParams = !!overrides.params && Object.keys(overrides.params).length > 0
  const opKwargsEntries = Object.entries(overrides.op_kwargs ?? {})
  const stepEnabledEntries = Object.entries(overrides.step_enabled ?? {})
  const parentChain = overrides.parent_chain ?? []
  const empty = !hasLogLevel && !hasParams && opKwargsEntries.length === 0
    && stepEnabledEntries.length === 0 && parentChain.length === 0
  if (empty) return null
  // Format a value as JSON when it's an object / array so nested values stay
  // legible (and the mono font keeps them aligned). Primitives render as-is.
  const fmtVal = (v: unknown): string =>
    v === null || v === undefined ? '—'
      : typeof v === 'object' ? JSON.stringify(v)
      : String(v)
  return (
    <Section>
      <SectionTitle>{t('nomaflow.run.overrides')}</SectionTitle>
      <OverridesGrid>
        {hasLogLevel && (
          <>
            <OverridesKey>log_level</OverridesKey>
            <OverridesValue>{overrides.log_level}</OverridesValue>
          </>
        )}
        {hasParams && Object.entries(overrides.params ?? {}).map(([k, v]) => (
          <Fragment key={k}>
            <OverridesKey>params.{k}</OverridesKey>
            <OverridesValue>{fmtVal(v)}</OverridesValue>
          </Fragment>
        ))}
        {stepEnabledEntries.length > 0 && (
          <>
            <OverridesKey>step_enabled</OverridesKey>
            <OverridesValue>
              {stepEnabledEntries
                .map(([step, on]) => `${step} = ${on}`)
                .join('\n')}
            </OverridesValue>
          </>
        )}
        {opKwargsEntries.length > 0 && (
          <>
            <OverridesKey>op_kwargs</OverridesKey>
            <OverridesValue>
              {opKwargsEntries
                .map(([step, kw]) =>
                  `${step}:\n  ${Object.entries(kw).map(([k, v]) => `${k} = ${fmtVal(v)}`).join('\n  ')}`,
                )
                .join('\n')}
            </OverridesValue>
          </>
        )}
        {parentChain.length > 0 && (
          <>
            <OverridesKey>parent_chain</OverridesKey>
            <OverridesValue>
              {parentChain.map(([jobId, runId]) => `${jobId} (${runId})`).join(' → ')}
            </OverridesValue>
          </>
        )}
      </OverridesGrid>
      <OverridesSubHead>{t('nomaflow.run.overridesHint')}</OverridesSubHead>
    </Section>
  )
}
