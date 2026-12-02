// The window of a long job a `follow` step follows (services/follow): a bar, what is processed, succeeded, failed, the
// line its function says; Cancel (when the job can be stopped, after a confirmation) and Run in background — the job
// goes on, its dashboard card shows it and opens this window again. Mounted once, by the Layout; a job that ends in the
// background says so in a toast.
import { useEffect, useRef, useSyncExternalStore } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Overlay, Modal, ModalHeader, ModalBody, ModalFooter } from './Modal'
import { Button } from './Button'
import { Banner } from './Banner'
import { useModals } from './Modals'
import { useToasts } from './Toasts'
import { colors, fontSize, fonts, radius } from '../theme'
import { cancelJob, ended, followedJobs, forget, progressOf, showJob, subscribeFollow, type FollowedJob } from '../services/follow'

const Bar = styled.div`height: 8px; border-radius: ${radius.sm}; background: var(--hover-subtle); overflow: hidden;
  & > i { display: block; height: 100%; background: ${colors.blue.main}; transition: width .4s ease; }
  & > i.wait { width: 30% !important; animation: follow-wait 1.2s ease-in-out infinite alternate; }
  @keyframes follow-wait { from { margin-left: 0; } to { margin-left: 70%; } }
  @media (prefers-reduced-motion: reduce) { & > i.wait { animation: none; } }`
const Counts = styled.div`display: flex; gap: 22px; font-family: ${fonts.sans};
  & b { display: block; font-size: 18px; font-variant-numeric: tabular-nums; } & span { font-size: ${fontSize.micro}; color: ${colors.text.muted}; }`
const Line = styled.div`font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.secondary};`

const KNOWN = ['queued', 'running', 'succeeded', 'failed', 'cancelled', 'done', 'finished', 'error']
/** a state in the reader's words (an unknown state as its function said it) */
function useStateWord() {
  const { t } = useTranslation()
  return (state: unknown) => { const k = String(state ?? 'running').toLowerCase(); return KNOWN.includes(k) ? t(`follow.state.${k}`) : String(state) }
}

/** what a state says, in a word (the window's tone) */
export function followTone(job: FollowedJob): 'ok' | 'error' | 'warning' | 'info' {
  const s = String(job.state.state ?? '').toLowerCase()
  return s === 'succeeded' || s === 'done' || s === 'finished' ? (Number(job.state.failed ?? 0) > 0 ? 'warning' : 'ok') : s === 'failed' || s === 'error' ? 'error' : s === 'cancelled' ? 'warning' : 'info'
}

export function FollowWindow() {
  const { t } = useTranslation()
  const modals = useModals()
  const { show } = useToasts()
  const word = useStateWord()
  const jobs = useSyncExternalStore(subscribeFollow, followedJobs)
  // a job that ends in the background says so once
  const said = useRef(new Set<number>())
  useEffect(() => {
    for (const j of jobs) {
      if (!j.open && ended(j.state) && !said.current.has(j.id)) {
        said.current.add(j.id)
        const tone = followTone(j)
        show({ tone: tone === 'info' ? 'ok' : tone, title: `${j.title} · ${word(j.state.state)}`,
          message: j.state.error || j.state.summary || undefined, sticky: tone === 'error' })
        // said: forgotten a moment later (its card has read itself again by then)
        setTimeout(() => forget(j.id), 1500)
      }
    }
  }, [jobs, show, word])
  const job = [...jobs].reverse().find((j) => j.open)
  if (!job) return null
  const s = job.state
  const done = ended(s)
  const p = progressOf(s)
  const n = (v: unknown) => (v == null || v === '' ? '—' : Number(v).toLocaleString())
  const cancel = async () => {
    if (await modals.confirm({ title: t('follow.cancelTitle'), message: job.cancelMessage || t('follow.cancelAsk'), confirmLabel: t('follow.stop'), variant: 'danger' })) await cancelJob(job.id)
  }
  return (
    <Overlay style={{ zIndex: 1500 }}>
      <Modal style={{ width: 'min(560px, 94vw)' }} role="dialog" aria-label={job.title} data-follow-window>
        <ModalHeader><b>{job.title}</b></ModalHeader>
        <ModalBody style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <Bar><i className={p === null ? 'wait' : ''} style={{ width: `${Math.round((p ?? 0) * 100)}%` }} /></Bar>
          {(s.total != null || s.processed != null || s.succeeded != null || s.failed != null) && (
            <Counts>
              <div><b>{n(s.processed)}{s.total != null ? ` / ${n(s.total)}` : ''}</b><span>{t('follow.processed')}</span></div>
              {s.succeeded != null && <div><b style={{ color: colors.green.main }}>{n(s.succeeded)}</b><span>{t('follow.succeeded')}</span></div>}
              {s.failed != null && <div><b style={{ color: Number(s.failed) > 0 ? colors.red.main : undefined }}>{n(s.failed)}</b><span>{t('follow.failed')}</span></div>}
            </Counts>)}
          {s.summary && <Line>{s.summary}</Line>}
          {done ? <Banner $tone={followTone(job)}>{word(s.state)}{s.error ? ` — ${s.error}` : ''}</Banner>
            : <Line style={{ color: colors.text.muted }}>{job.cancelling ? t('follow.cancelling') : t('follow.background')}</Line>}
          {!done && s.error && <Banner $tone="warning">{s.error}</Banner>}
        </ModalBody>
        <ModalFooter>
          {!done && job.cancellable && <Button $size="sm" $variant="danger" disabled={job.cancelling} onClick={() => void cancel()} data-follow-cancel>{t('follow.cancel')}</Button>}
          <span style={{ flex: 1 }} />
          <Button $size="sm" $variant={done ? 'primary' : 'ghost'} onClick={() => showJob(job.id, false)} data-follow-close>{done ? t('common.close') : t('follow.runInBackground')}</Button>
        </ModalFooter>
      </Modal>
    </Overlay>
  )
}
