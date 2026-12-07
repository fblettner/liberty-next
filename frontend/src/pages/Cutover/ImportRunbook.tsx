// "Import the runbook": the plan's Excel runbook, filled in Excel (statuses, start and finish, comments, owners…),
// brought back. The server reads the workbook and says what it would change — per task, each field before → after —
// and what it cannot read; nothing is written until Apply, refused while a cell cannot be read, a runbook downloaded
// from another plan only once ticked (liberty/cutover/runbook_import.py).
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Banner, Button, Checkbox, FileInput, Hint, Modal, ModalBody, ModalFooter, ModalHeader, Overlay } from '../../common'
import { colors, fontSize } from '../../theme'
import { changesByTask, runbookProblems, runbookValue, say, type CutoverApi, type RunbookApplied, type RunbookPreview } from '../../services/cutover'
import { errorOf, Table, Tag } from './parts'

export default function ImportRunbook({ api, id, fr, onClose, onApplied }: {
  api: CutoverApi; id: number; fr: boolean; onClose: () => void; onApplied: (r: RunbookApplied) => void
}) {
  const { t } = useTranslation()
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<RunbookPreview | null>(null)
  const [other, setOther] = useState(false)
  const [state, setState] = useState<{ busy: boolean; error: string | null }>({ busy: false, error: null })
  const asked = useRef(0)                       // the last file picked: an earlier one's answer is dropped
  const pick = (f: File | null) => {
    const n = ++asked.current
    setFile(f)
    setPreview(null)
    setOther(false)
    setState({ busy: !!f, error: null })
    if (!f) return
    api.runbookPreview(id, f)
      .then((p) => { if (n === asked.current) { setPreview(p); setState({ busy: false, error: null }) } })
      .catch((e) => { if (n === asked.current) setState({ busy: false, error: errorOf(e) }) })
  }
  const go = () => {
    if (!file) return
    setState({ busy: true, error: null })
    api.runbookApply(id, file, other).then(onApplied).catch((e) => setState({ busy: false, error: errorOf(e) }))
  }
  const p = preview
  const problems = p ? runbookProblems(p.problems) : { blocking: [], unknown: [] }
  const groups = p ? changesByTask(p.changes) : []
  const s = say(fr)
  const shown = (field: string, v: unknown) => runbookValue(field, v, fr, (x) => t(`cutover.status.${x}`)) || '—'
  const ready = !!p && !state.busy && p.blocking === 0 && p.changes.length > 0 && (!p.other_plan || other)
  return (
    <Overlay>
      <Modal style={{ width: 'min(860px, 96vw)' }} data-co-runbook-import>
        <ModalHeader>{t('cutover.runbook.title')}</ModalHeader>
        <ModalBody><div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <Hint>{t('cutover.runbook.intro')}</Hint>
          <div data-co-f="file"><FileInput value={file} onChange={pick} accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" disabled={state.busy && !!p} /></div>
          {state.busy && !p && <Hint>{t('cutover.runbook.reading')}</Hint>}
          {p && (
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }} data-co-runbook-summary>
              <Tag $tone="muted">{t('cutover.runbook.of', { name: p.meta.name, tz: p.meta.tz })}</Tag>
              <Tag $tone="muted">{t('cutover.runbook.rows', { n: p.rows })}</Tag>
              <Tag $tone={p.changes.length ? 'blue' : 'muted'}>{t('cutover.runbook.changes', { n: p.changes.length, tasks: p.tasks })}</Tag>
              {p.ignored > 0 && <Tag $tone="muted">{t('cutover.runbook.ignored', { n: p.ignored })}</Tag>}
            </div>)}
          {p?.other_plan && (
            <Banner $tone="warning" data-co-runbook-other>
              <div>{t('cutover.runbook.otherPlan', { name: p.meta.name || String(p.meta.plan) })}</div>
              <div style={{ marginTop: 6 }}><Checkbox checked={other} onChange={setOther} label={t('cutover.runbook.otherConfirm')} /></div>
            </Banner>)}
          {problems.blocking.length > 0 && (
            <Banner $tone="error" data-co-runbook-blocking={problems.blocking.length}>
              <div>{t('cutover.runbook.blocking')}</div>
              <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>{problems.blocking.map((x, i) => (
                <li key={i}>{t(`cutover.runbook.problem.${x.kind as 'status' | 'date' | 'duration' | 'duplicate'}`, {
                  row: x.row, code: x.code ?? '', value: x.value ?? '', field: x.field ? t(`cutover.runbook.field.${x.field}`) : '' })}</li>))}</ul>
            </Banner>)}
          {problems.unknown.length > 0 && <Banner $tone="info" data-co-runbook-unknown>{t('cutover.runbook.unknown', { codes: problems.unknown.join(', ') })}</Banner>}
          {p && p.changes.length === 0 && problems.blocking.length === 0 && <Banner $tone="ok">{t('cutover.runbook.none')}</Banner>}
          {groups.length > 0 && (
            <div style={{ maxHeight: 360, overflow: 'auto', border: `1px solid ${colors.border}` }} data-co-runbook-changes>
              <Table><thead><tr><th>{t('cutover.t.code')}</th><th>{t('cutover.runbook.col.task')}</th><th>{t('cutover.runbook.col.field')}</th><th>{t('cutover.runbook.col.change')}</th></tr></thead>
                <tbody>{groups.map((g) => g.changes.map((c, i) => (
                  <tr key={`${g.code}|${c.field}`} data-co-runbook-change={`${g.code}|${c.field}`}>
                    {i === 0 && <td className="mono" rowSpan={g.changes.length} style={{ verticalAlign: 'top' }}>{g.code}</td>}
                    {i === 0 && <td rowSpan={g.changes.length} style={{ verticalAlign: 'top', fontWeight: 600 }}>{s.title(g)}</td>}
                    <td className="muted" style={{ whiteSpace: 'nowrap' }}>{t(`cutover.runbook.field.${c.field}`)}</td>
                    <td style={{ fontSize: fontSize.sm }}>
                      <span style={{ color: colors.text.muted, textDecoration: 'line-through' }}>{shown(c.field, c.before)}</span>
                      {' → '}<span style={{ whiteSpace: 'pre-wrap' }}>{shown(c.field, c.after)}</span>
                    </td>
                  </tr>)))}</tbody></Table>
            </div>)}
          {state.error && <Banner $tone="error">{state.error}</Banner>}
        </div></ModalBody>
        <ModalFooter>
          <Button $size="sm" $variant="ghost" disabled={state.busy && !!p} onClick={onClose}>{t('cutover.create.cancel')}</Button>
          <Button $size="sm" disabled={!ready} onClick={go} data-co-runbook-go>{t('cutover.runbook.go')}</Button>
        </ModalFooter>
      </Modal>
    </Overlay>
  )
}
