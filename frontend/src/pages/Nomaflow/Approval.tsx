// A job's approval as the nomaflow pages show it: the "Awaiting approval" tag, and a superuser's Approve — the steps to
// approve (function and arguments, folders) shown in the shared confirm dialog first. The rules are the server's
// (liberty/jobs/approval.py); the shapes and calls are in services/jobApproval.ts.
import { useCallback } from 'react'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { ShieldAlert } from 'lucide-react'
import { ApiError } from '../../api/client'
import { Tag, useModals } from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'
import { argLines, approveJob, fetchPending, isAwaiting, type JobApprovalState } from '../../services/jobApproval'

/** "Awaiting approval" — nothing when the job is approved or has no step needing one. */
export function ApprovalTag({ state }: { state: JobApprovalState | null | undefined }) {
  const { t } = useTranslation()
  if (!isAwaiting(state)) return null
  const who = state?.changed_by ? t('nomaflow.approval.changedBy', { who: state.changed_by }) : ''
  return (
    <Tag $tone="orange" $sans data-job-awaiting-approval title={[t('nomaflow.approval.awaitingHint'), who].filter(Boolean).join(' — ')}>
      <ShieldAlert size={11} /> {t('nomaflow.approval.awaiting')}
    </Tag>
  )
}

const Steps = styled.div`
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 10px;
`
const StepBox = styled.div`
  border: 1px solid ${colors.border};
  border-radius: ${radius.sm};
  padding: 8px 10px;
  background: ${colors.bg.input};
  .head { font-weight: 600; color: ${colors.text.primary}; }
  .kind { color: ${colors.text.muted}; font-size: ${fontSize.sm}; margin-left: 6px; }
  pre {
    margin: 6px 0 0;
    font-family: ${fonts.mono};
    font-size: ${fontSize.sm};
    color: ${colors.text.secondary};
    white-space: pre-wrap;
    word-break: break-word;
  }
`

/** ``approve(jobId)``: the steps awaiting approval read from the server, shown in a confirm dialog, approved on
 *  confirm (bound to what was shown). Resolves true when approved; an error is thrown for the caller to say. */
export function useApproveJob(): (jobId: string) => Promise<boolean> {
  const { t } = useTranslation()
  const modals = useModals()
  return useCallback(async (jobId: string) => {
    const { approvals } = await fetchPending(jobId)
    const pending = approvals.find((p) => p.job_id === jobId)
    if (!pending) return false
    const ok = await modals.confirm({
      title: t('nomaflow.approval.title', { job: pending.label || jobId }),
      confirmLabel: t('nomaflow.approval.approve'),
      message: (
        <div>
          <div>{t('nomaflow.approval.intro')}</div>
          {pending.changed_by && <div style={{ color: colors.text.muted, marginTop: 4 }}>{t('nomaflow.approval.changedBy', { who: pending.changed_by })}</div>}
          <Steps>
            {pending.steps.map((s) => {
              const lines = [
                ...(s.callable ? [`${t('nomaflow.approval.function')}: ${s.callable}`] : []),
                ...(s.path ? [`${t('nomaflow.approval.path')}: ${s.path}`] : []),
                ...(s.watch_dir ? [`${t('nomaflow.approval.watchDir')}: ${s.watch_dir}`] : []),
                ...argLines(s),
              ]
              return (
                <StepBox key={s.name} data-approve-step={s.name}>
                  <span className="head">{s.name}</span><span className="kind">{s.type}</span>
                  <pre>{lines.length ? lines.join('\n') : t('nomaflow.approval.noArguments')}</pre>
                </StepBox>
              )
            })}
          </Steps>
        </div>
      ),
    })
    if (!ok) return false
    try {
      await approveJob(jobId, pending.digest)
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) throw new Error(t('nomaflow.approval.changedSince'), { cause: e })
      throw e
    }
    return true
  }, [modals, t])
}
