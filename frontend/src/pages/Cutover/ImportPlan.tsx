// "Import a plan": a plan's file exported from another Liberty installation (<name>.cutover.json) made a new plan of
// this application in the environment picked — its name (prefilled from the file), its statuses back to do or kept,
// what it holds said before it is sent. The server checks the rest and names each problem.
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Banner, Button, Checkbox, FileInput, Hint, Input, Modal, ModalBody, ModalFooter, ModalHeader, Overlay } from '../../common'
import { readPlanFile, type CutoverApi, type PlanFileSummary } from '../../services/cutover'
import { errorOf, Fields, Tag } from './parts'

export default function ImportPlan({ api, app, onClose, onMade }: { api: CutoverApi; app: string; onClose: () => void; onMade: (id: number) => void }) {
  const { t } = useTranslation()
  const [file, setFile] = useState<File | null>(null)
  const [read, setRead] = useState<{ data: unknown; summary: PlanFileSummary } | null>(null)
  const [name, setName] = useState('')
  const [reset, setReset] = useState(true)
  const [state, setState] = useState<{ busy: boolean; error: string | null }>({ busy: false, error: null })
  const pick = (f: File | null) => {
    setFile(f)
    setRead(null)
    setState({ busy: false, error: null })
    if (!f) return
    f.text().then((text) => {
      const r = readPlanFile(text)
      if (!r.ok) { setState({ busy: false, error: t(`cutover.import.bad.${r.error}`) }); return }
      setRead({ data: r.data, summary: r.summary })
      setName(r.summary.name)
    }).catch((e) => setState({ busy: false, error: errorOf(e) }))
  }
  const s = read?.summary
  const otherApp = !!s && s.app !== app
  const go = () => {
    if (!read) return
    setState({ busy: true, error: null })
    api.importPlan(read.data, name, reset).then((r) => onMade(r.id)).catch((e) => setState({ busy: false, error: errorOf(e) }))
  }
  return (
    <Overlay>
      <Modal style={{ width: 'min(640px, 96vw)' }} data-co-import>
        <ModalHeader>{t('cutover.import.title')}</ModalHeader>
        <ModalBody><div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <Hint>{t('cutover.import.intro')}</Hint>
          <div data-co-f="file"><FileInput value={file} onChange={pick} accept=".json,application/json" disabled={state.busy} /></div>
          {s && (
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }} data-co-import-summary>
              <Tag $tone="muted">{t('cutover.create.phases', { n: s.phases })}</Tag>
              <Tag $tone="muted">{t('cutover.create.tasks', { n: s.tasks })}</Tag>
              <Tag $tone="muted">{t('cutover.import.owners', { n: s.owners })}</Tag>
              {s.started > 0 && <Tag $tone={reset ? 'orange' : 'blue'}>{t(reset ? 'cutover.import.startedReset' : 'cutover.import.startedKept', { n: s.started })}</Tag>}
            </div>)}
          {otherApp && <Banner $tone="error">{t('cutover.import.otherApp', { app: s.app, here: app })}</Banner>}
          {s && !otherApp && (
            <Fields style={{ gridTemplateColumns: '1fr' }}>
              <div data-co-f="name"><label>{t('cutover.create.name')}</label><Input value={name} maxLength={200} onChange={(e) => setName(e.target.value)} /></div>
              <div data-co-f="reset">
                <Checkbox checked={reset} onChange={setReset} label={t('cutover.import.reset')} />
                <Hint>{t('cutover.import.resetHint')}</Hint>
              </div>
            </Fields>)}
          {state.error && <Banner $tone="error">{state.error}</Banner>}
        </div></ModalBody>
        <ModalFooter>
          <Button $size="sm" $variant="ghost" disabled={state.busy} onClick={onClose}>{t('cutover.create.cancel')}</Button>
          <Button $size="sm" disabled={state.busy || !read || otherApp || !name.trim()} onClick={go} data-co-import-go>{t('cutover.import.go')}</Button>
        </ModalFooter>
      </Modal>
    </Overlay>
  )
}
