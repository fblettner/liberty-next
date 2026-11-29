// The runs of a plan: a rehearsal or the go-live started, the runs listed against the plan, compared phase by phase,
// where the time went, the lessons — and a run's real durations taken as the plan's.
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Banner, Button, Centered, DateTimePicker, Input, Modal, ModalBody, ModalFooter, ModalHeader, Overlay, useModals } from '../../common'
import { duration, fromPicker, local, say, type CutoverApi } from '../../services/cutover'
import { Box, errorOf, Fields, Grid2, Head, Lab, Line, Scroll, Table, Tag } from './parts'

/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Runs({ api, d, fr, onOpen, onPlanChanged }: { api: CutoverApi; d: any; fr: boolean; onOpen: (id: number) => void; onPlanChanged: () => void }) {
  const { t } = useTranslation()
  const modals = useModals()
  const s = say(fr)
  const [st, setSt] = useState<{ runs: any[] | null; cmp: any; error: string | null; note: string | null }>({ runs: null, cmp: null, error: null, note: null })
  const [start, setStart] = useState<any>(null)
  const load = useCallback(() => {
    Promise.all([api.runs(d.plan.id), api.compare(d.plan.id)])
      .then(([a, b]) => setSt((x) => ({ ...x, runs: a.runs, cmp: b, error: null }))).catch((e) => setSt((x) => ({ ...x, error: errorOf(e) })))
  }, [api, d.plan.id])
  useEffect(() => { load() }, [load])
  const go = () => api.startRun(d.plan.id, { kind: start.kind, name: start.name, target: start.target, t0: fromPicker(start.t0) })
    .then((x) => { setStart(null); onOpen(x.id) }).catch((e) => setStart((y: any) => ({ ...y, error: errorOf(e) })))
  const take = async (run: any) => {
    if (!(await modals.confirm({ title: t('cutover.run.take'), message: t('cutover.run.takeConfirm', { name: run.name }), confirmLabel: t('cutover.run.take') }))) return
    api.take(d.plan.id, run.id).then((x) => { setSt((y) => ({ ...y, note: t('cutover.run.taken', { n: x.changed }) })); onPlanChanged(); load() })
      .catch((e) => setSt((y) => ({ ...y, error: errorOf(e) })))
  }
  const behind = (m: number) => (m > 0 ? t('cutover.run.behindBy', { d: duration(m, fr) }) : m < 0 ? t('cutover.run.aheadBy', { d: duration(-m, fr) }) : t('cutover.run.onTime'))
  const phases = d.plan.phases as any[]
  const cmp = st.cmp
  return (
    <Scroll>
      <div style={{ display: 'flex', gap: 8 }}>
        <Button $size="sm" onClick={() => setStart({ kind: 'rehearsal', name: '', target: '', t0: '' })} data-co-run-new="rehearsal">{t('cutover.run.rehearsal')}</Button>
        <Button $size="sm" $variant="ghost" onClick={() => setStart({ kind: 'golive', name: '', target: '', t0: '' })} data-co-run-new="golive">{t('cutover.run.golive')}</Button>
      </div>
      {st.error && <Banner $tone="error">{st.error}</Banner>}
      {st.note && <Banner $tone="ok">{st.note}</Banner>}
      {!st.runs && !st.error && <Centered />}
      {st.runs && (
        <Box data-co-runs={st.runs.length}><Head><span className="t">{t('cutover.tabs.runs')}</span><span className="n" /></Head>
          {st.runs.length === 0 ? <div style={{ padding: 14 }}><Line>{t('cutover.run.none')}</Line></div> : (
            <Table><thead><tr><th>{t('cutover.run.col.name')}</th><th>{t('cutover.run.col.kind')}</th><th>{t('cutover.run.col.target')}</th><th>{t('cutover.run.col.t0')}</th>
              <th className="num">{t('cutover.run.col.done')}</th><th className="num">{t('cutover.run.col.took')}</th><th>{t('cutover.run.col.behind')}</th><th>{t('cutover.run.col.state')}</th></tr></thead>
              <tbody>{st.runs.map((x) => (
                <tr key={x.id} className="row" onClick={() => onOpen(x.id)} data-co-run={x.id}>
                  <td style={{ fontWeight: 600 }}>{x.name}</td><td><Tag $tone={x.kind === 'golive' ? 'orange' : 'purple'}>{t(`cutover.run.kinds.${x.kind}`)}</Tag></td><td className="muted">{x.target ?? ''}</td>
                  <td>{local(x.t0)}</td><td className="num">{x.done} / {x.tasks}</td><td className="num">{duration(x.state === 'running' ? x.expected : x.elapsed, fr)} / {duration(x.planned, fr)}</td>
                  <td className={x.behind > 0 ? 'late' : 'muted'}>{behind(x.behind)}</td>
                  <td><Tag $tone={x.state === 'running' ? 'blue' : x.state === 'done' ? 'green' : 'muted'}>{t(`cutover.run.states.${x.state}`)}</Tag></td>
                </tr>))}</tbody></Table>)}
        </Box>)}
      {cmp && cmp.runs.length > 0 && (
        <Box data-co-compare><Head><span className="t">{t('cutover.run.cmp')}</span><span className="n" /></Head>
          <div style={{ overflow: 'auto' }}><Table><thead><tr><th>{t('cutover.t.phase')}</th><th className="num">{t('cutover.run.planned')}</th>{cmp.runs.map((x: any) => <th key={x.id} className="num">{x.name}</th>)}</tr></thead>
            <tbody>
              {cmp.phases.map((ph: any) => (
                <tr key={ph.phase}><td>{ph.phase + 1} · {s.phase(phases[ph.phase])}</td><td className="num">{duration(ph.planned, fr)}</td>
                  {cmp.runs.map((x: any) => { const v = x.phases[String(ph.phase)]; return <td key={x.id} className={`num${v != null && v > ph.planned * 1.1 ? ' late' : ''}`}>{v != null ? duration(v, fr) : '—'}</td> })}</tr>))}
              <tr><td><b>{t('cutover.run.total')}</b></td><td className="num"><b>{duration(cmp.planned, fr)}</b></td>{cmp.runs.map((x: any) => <td key={x.id} className={`num${x.total > cmp.planned ? ' late' : ''}`}><b>{duration(x.total, fr)}</b></td>)}</tr>
            </tbody></Table></div>
        </Box>)}
      {cmp && cmp.runs.length > 0 && (
        <Grid2>{cmp.runs.slice().reverse().map((x: any) => (
          <Box key={x.id} data-co-run-lessons={x.id}><Head><span className="t">{x.name}</span><span className="n">{x.target ?? ''}</span>
            {x.done > 0 && <Button $size="sm" $variant="ghost" onClick={() => take(x)} data-co-take={x.id}>{t('cutover.run.take')}</Button>}</Head>
            <div style={{ padding: '8px 14px' }}><Lab>{t('cutover.run.over')}</Lab></div>
            {x.over.length === 0 ? <div style={{ padding: '0 14px 10px' }}><Line>{t('cutover.ov.nothing')}</Line></div> : (
              <Table><tbody>{x.over.map((o: any) => <tr key={o.code}><td className="mono">{o.code}</td><td>{s.title(o)}</td><td className="num muted">{duration(o.planned, fr)}</td><td className="num late">{duration(o.actual, fr)}</td></tr>)}</tbody></Table>)}
            <div style={{ padding: '8px 14px' }}><Lab>{t('cutover.run.lessons')}</Lab></div>
            {x.lessons.length === 0 ? <div style={{ padding: '0 14px 10px' }}><Line>{t('cutover.ov.nothing')}</Line></div> : (
              <Table><tbody>{x.lessons.map((l: any, i: number) => <tr key={i}><td className="mono">{l.code}</td><td>{l.comments}</td></tr>)}</tbody></Table>)}
          </Box>))}</Grid2>)}
      {start && (
        <Overlay>
          <Modal style={{ width: 'min(640px, 95vw)' }} data-co-run-start>
            <ModalHeader>{start.kind === 'golive' ? t('cutover.run.golive') : t('cutover.run.rehearsal')}</ModalHeader>
            <ModalBody><Fields>
              <div><label>{t('cutover.run.name')}</label><Input value={start.name} placeholder={t(`cutover.run.kinds.${start.kind}`)} onChange={(e) => setStart((x: any) => ({ ...x, name: e.target.value }))} /></div>
              <div><label>{t('cutover.run.target')}</label><Input value={start.target} placeholder={t('cutover.run.targetHint')} onChange={(e) => setStart((x: any) => ({ ...x, target: e.target.value }))} data-co-run-target /></div>
              <div className="wide"><label>{t('cutover.run.t0')}</label><DateTimePicker value={start.t0} onChange={(v) => setStart((x: any) => ({ ...x, t0: v }))} /></div>
              {start.error && <div className="wide"><Banner $tone="error">{start.error}</Banner></div>}
            </Fields></ModalBody>
            <ModalFooter><Button $size="sm" $variant="ghost" onClick={() => setStart(null)}>{t('cutover.create.cancel')}</Button><Button $size="sm" onClick={go} data-co-run-go>{t('cutover.run.start')}</Button></ModalFooter>
          </Modal>
        </Overlay>)}
    </Scroll>
  )
}
