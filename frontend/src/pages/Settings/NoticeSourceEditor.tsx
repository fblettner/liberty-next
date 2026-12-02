// Notifications builder → a notice source (`[sources.<app>]` of notifications.toml): an application whose own
// notices the bell lists beside Liberty's. Its label (in each language), the application's functions that list
// the user's notices and mark them read (THE function picker, CallableSelect), and the route of its own inbox.
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { BellRing, Trash2 } from 'lucide-react'
import { Banner, Button, CallableSelect, Checkbox, Field, Input, LocalizedTexts, SaveProblems, SearchSelect, SpinnerRing, type SearchSelectOption } from '../../common'
import { failureOf, type SaveFailure } from '../../services/saveProblems'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import { useDirtyGuard } from '../../tabs/dirtyGuard'
import { colors, fontSize, fonts, radius } from '../../theme'
import type { NoticeSourceConfig } from '../../types/notifications'

const Panel = styled.div`flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column; border: 1px solid ${colors.border}; border-radius: ${radius.lg}; background: ${colors.bg.card}; overflow: hidden;`
const Head = styled.div`display: flex; align-items: center; gap: 10px; padding: 12px 16px; border-bottom: 1px solid ${colors.border}; & .title { font-size: ${fontSize.lg}; font-weight: 700; color: ${colors.text.primary}; font-family: ${fonts.mono}; } & .dirty { font-size: ${fontSize.micro}; color: ${colors.orange.main}; font-weight: 600; }`
const Body = styled.div`flex: 1; min-height: 0; overflow-y: auto; padding: 14px 16px; display: flex; flex-direction: column; gap: 14px;`
const Foot = styled.div`display: flex; gap: 8px; padding: 10px 16px; border-top: 1px solid ${colors.border}; align-items: center;`
const Grid = styled.div`display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px;`
const Hint = styled.div`font-size: ${fontSize.micro}; color: ${colors.text.muted}; margin-top: 3px; line-height: 1.4;`

/** The flat `l` table ({fr: "…"}) as the shared component edits it ({fr: {label: "…"}}), and back. */
const textsOf = (l: Record<string, string> | undefined) => Object.fromEntries(Object.entries(l ?? {}).map(([lang, label]) => [lang, { label }]))
const textsBack = (next: Record<string, Record<string, unknown>> | undefined): Record<string, string> =>
  Object.fromEntries(Object.entries(next ?? {}).map(([lang, v]) => [lang, String(v?.label ?? '')]).filter(([, v]) => v.trim() !== ''))

export function NoticeSourceEditor({ app, initial, isNew, takenApps, onSaved, onCancel, onDelete }: {
  app: string; initial: NoticeSourceConfig; isNew: boolean; takenApps: string[]
  onSaved: (app: string, source: NoticeSourceConfig) => Promise<void>; onCancel: () => void; onDelete?: () => void
}) {
  const { t } = useTranslation()
  const { menus } = useWorkspace()
  const [key, setKey] = useState(app)
  const [src, setSrc] = useState<NoticeSourceConfig>(() => JSON.parse(JSON.stringify(initial)))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [failure, setFailure] = useState<SaveFailure | null>(null)
  const dirty = isNew || JSON.stringify(src) !== JSON.stringify(initial)
  useDirtyGuard(dirty)
  const patch = (p: Partial<NoticeSourceConfig>) => setSrc((s) => ({ ...s, ...p }))
  const appOpts: SearchSelectOption[] = Object.keys(menus ?? {}).filter((a) => a === app || !takenApps.includes(a)).map((a) => ({ value: a, label: menus?.[a]?.label || a, mono: a }))

  const save = async () => {
    const k = key.trim()
    if (!/^[A-Za-z_][\w-]*$/.test(k)) { setError(t('settings.notify.source.errApp')); return }
    if (isNew && takenApps.includes(k)) { setError(t('settings.notify.source.errTaken', { app: k })); return }
    if (!src.list) { setError(t('settings.notify.source.errList')); return }
    if (src.inbox && !src.inbox.startsWith('/')) { setError(t('settings.notify.source.errInbox')); return }
    setBusy(true); setError(null); setFailure(null)
    const clean: NoticeSourceConfig = { ...src, label: src.label?.trim() || null, read: src.read || null, read_all: src.read_all || null, inbox: src.inbox?.trim() || null }
    try { await onSaved(k, clean) } catch (e) { setFailure(failureOf(e)) } finally { setBusy(false) }
  }

  return (
    <Panel>
      <Head><BellRing size={16} color={colors.blue.main} /><span className="title">{isNew ? t('settings.notify.source.new') : (src.label || app)}</span>{dirty && !isNew && <span className="dirty">{t('settings.access.unsaved')}</span>}</Head>
      <Body>
        <Hint>{t('settings.notify.source.intro')}</Hint>
        {error && <Banner $tone="error">{error}</Banner>}
        <SaveProblems failure={failure} />
        <Grid>
          <Field label={t('settings.notify.source.app')}>
            <SearchSelect sort allowCustom value={key} options={appOpts} disabled={!isNew} onChange={(v) => setKey(v)} />
          </Field>
          <Field label={t('settings.notify.label')}><Input value={src.label ?? ''} placeholder={key} onChange={(e) => patch({ label: e.target.value || null })} /></Field>
          <div style={{ gridColumn: '1 / -1' }}>
            <LocalizedTexts value={textsOf(src.l)} onChange={(next) => patch({ l: textsBack(next) })}
              fields={[{ key: 'label', label: t('settings.notify.label'), base: src.label || key }]} />
          </div>
          <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', gridColumn: '1 / -1' }}>
            <Checkbox checked={src.enabled !== false} onChange={(v: boolean) => patch({ enabled: v })} label={t('settings.notify.enabled')} />
            <Checkbox checked={src.override === true} onChange={(v: boolean) => patch({ override: v || undefined })} label={t('settings.notify.source.keepOnUpgrade')} />
          </div>
        </Grid>
        <Field label={t('settings.notify.source.list')}>
          <CallableSelect value={src.list} onChange={(v) => patch({ list: v })} />
          <Hint>{t('settings.notify.source.listHint')}</Hint>
        </Field>
        <Grid>
          <Field label={t('settings.notify.source.read')}>
            <CallableSelect clearable value={src.read ?? ''} onChange={(v) => patch({ read: v || null })} />
            <Hint>{t('settings.notify.source.readHint')}</Hint>
          </Field>
          <Field label={t('settings.notify.source.readAll')}>
            <CallableSelect clearable value={src.read_all ?? ''} onChange={(v) => patch({ read_all: v || null })} />
            <Hint>{t('settings.notify.source.readAllHint')}</Hint>
          </Field>
        </Grid>
        <Field label={t('settings.notify.source.inbox')}>
          <Input value={src.inbox ?? ''} placeholder={`/screen/${key || 'app'}/notifications`} onChange={(e) => patch({ inbox: e.target.value || null })} />
          <Hint>{t('settings.notify.source.inboxHint')}</Hint>
        </Field>
      </Body>
      <Foot>
        {onDelete && <Button $size="sm" $variant="ghost" onClick={onDelete}><Trash2 size={13} /> {t('common.delete')}</Button>}
        <div style={{ flex: 1 }} />
        <Button $size="sm" $variant="ghost" onClick={onCancel}>{t('common.cancel')}</Button>
        <Button $size="sm" $variant="primary" onClick={() => void save()} disabled={busy || !dirty}>{busy ? <SpinnerRing size={13} thickness={2} /> : t('common.save')}</Button>
      </Foot>
    </Panel>
  )
}
