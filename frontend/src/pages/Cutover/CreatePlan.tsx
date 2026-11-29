// "New plan": one of the application's templates (or empty), a name, T0 and the end of the window.
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Rocket, Settings2, TrendingUp } from 'lucide-react'
import styled from '@emotion/styled'
import { Banner, Button, Centered, DateTimePicker, Input, Modal, ModalBody, ModalFooter, ModalHeader, Overlay } from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'
import { duration, fromPicker, type CutoverApi } from '../../services/cutover'
import { errorOf, Fields, Line, Tag } from './parts'

const ICONS = [Settings2, TrendingUp, Rocket]
const TONES = ['purple', 'blue', 'green'] as const
const Tpls = styled.div`display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; @media (max-width: 900px) { grid-template-columns: 1fr; }`
const Tpl = styled.button<{ $on: boolean; $tone: (typeof TONES)[number] }>`text-align: left; cursor: pointer; padding: 12px; border-radius: ${radius.lg}; display: flex; flex-direction: column; gap: 6px; font-family: ${fonts.sans}; color: ${colors.text.primary};
  border: 1px solid ${(p) => (p.$on ? colors[p.$tone].main : colors.border)}; background: ${(p) => (p.$on ? colors[p.$tone].bg : colors.bg.input)};
  & b { font-size: ${fontSize.md}; } & p { margin: 0; color: ${colors.text.secondary}; font-size: ${fontSize.sm}; line-height: 1.4; } & ul { margin: 0; padding-left: 16px; color: ${colors.text.muted}; font-size: ${fontSize.micro}; line-height: 1.5; }
  & .f { display: flex; gap: 6px; flex-wrap: wrap; }`

export default function CreatePlan({ api, onClose, onMade }: { api: CutoverApi; onClose: () => void; onMade: (id: number) => void }) {
  const { t, i18n } = useTranslation()
  const fr = i18n.language.startsWith('fr')
  const [tpls, setTpls] = useState<any[] | null>(null)                                 // eslint-disable-line @typescript-eslint/no-explicit-any
  const [form, setForm] = useState({ template: '', name: '', t0: '', end_by: '' })
  const [state, setState] = useState<{ busy: boolean; error: string | null }>({ busy: false, error: null })
  useEffect(() => {
    api.templates(i18n.language).then((r) => { setTpls(r.templates); setForm((f) => ({ ...f, template: f.template || r.templates[0]?.id || '' })) })
      .catch((e) => setState({ busy: false, error: errorOf(e) }))
  }, [api, i18n.language])
  const make = (template: string) => {
    setState({ busy: true, error: null })
    api.create({ name: form.name, template, t0: fromPicker(form.t0), end_by: fromPicker(form.end_by) })
      .then((r) => onMade(r.id)).catch((e) => setState({ busy: false, error: errorOf(e) }))
  }
  const ready = form.name.trim().length > 0
  return (
    <Overlay>
      <Modal style={{ width: 'min(1040px, 96vw)' }} data-co-create>
        <ModalHeader>{t('cutover.create.title')}</ModalHeader>
        <ModalBody><div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          {!tpls && !state.error && <Centered />}
          {tpls && tpls.length === 0 && <Line>{t('cutover.create.noTemplate')}</Line>}
          {tpls && tpls.length > 0 && <Tpls>{tpls.map((x, i) => {
            const Icon = ICONS[i % ICONS.length]
            return (
              <Tpl key={x.id} type="button" $on={form.template === x.id} $tone={TONES[i % TONES.length]} data-co-template={x.id} onClick={() => setForm((f) => ({ ...f, template: x.id }))}>
                <span style={{ display: 'flex', gap: 8, alignItems: 'center' }}><Icon size={16} /><b>{x.label}</b></span>
                <p>{x.description}</p>
                <ul>{(x.sections as string[]).map((s) => <li key={s}>{s}</li>)}</ul>
                <div className="f"><Tag $tone="muted">{t('cutover.create.phases', { n: x.phases })}</Tag><Tag $tone="muted">{t('cutover.create.tasks', { n: x.tasks })}</Tag>
                  <Tag $tone="muted">{t('cutover.create.window', { h: duration(x.window_minutes, fr) })}</Tag></div>
              </Tpl>)
          })}</Tpls>}
          <Fields style={{ gridTemplateColumns: '1.2fr 1fr 1fr' }}>
            <div data-co-f="name"><label>{t('cutover.create.name')}</label><Input value={form.name} maxLength={200} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} /></div>
            <div data-co-f="t0"><label>{t('cutover.col.t0')}</label><DateTimePicker value={form.t0} onChange={(v) => setForm((f) => ({ ...f, t0: v }))} /></div>
            <div data-co-f="end"><label>{t('cutover.col.end')}</label><DateTimePicker value={form.end_by} onChange={(v) => setForm((f) => ({ ...f, end_by: v }))} /></div>
          </Fields>
          {state.error && <Banner $tone="error">{state.error}</Banner>}
        </div></ModalBody>
        <ModalFooter>
          <Button $size="sm" $variant="ghost" disabled={state.busy} onClick={onClose}>{t('cutover.create.cancel')}</Button>
          <Button $size="sm" $variant="ghost" disabled={state.busy || !ready} onClick={() => make('')} data-co-empty>{t('cutover.create.empty')}</Button>
          <Button $size="sm" disabled={state.busy || !ready || !form.template} onClick={() => make(form.template)} data-co-go>{t('cutover.create.go')}</Button>
        </ModalFooter>
      </Modal>
    </Overlay>
  )
}
