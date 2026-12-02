// Liberty Next → Build → Notifications: the rules of notifications.toml. A list on the left, the rule editor on
// the right: a trigger (a screen event with its app / screen / events / row condition, a job event
// with its jobs and threshold, or "fired by a screen action"), the channels, the recipients, the
// subject / body / link templates, and the action channel's target. "Send a test" dispatches the
// rule with sample values through POST /admin/notify/test so SMTP and webhooks can be checked. Below the rules, the
// notice sources (`[sources.<app>]`): the applications whose own notices the bell lists — NoticeSourceEditor.
import { useCallback, useEffect, useMemo, useState, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Bell, BellRing, Plus, Send, Trash2, X } from 'lucide-react'
import { api, ApiError } from '../../api/client'
import { failureOf, type SaveFailure } from '../../services/saveProblems'
import { freeMapText, mergeFreeMap } from '../../services/freeMap'
import { Banner, Button, Card, Centered, Checkbox, Field, HeaderActions, Input, ObjectTitle, SaveProblems, SearchSelect, StringMapEditor, SpinnerRing, Tag, Textarea, useModals, type SearchSelectOption, PlaceholderPicker, SearchSelectMulti, Segment, Segmented } from '../../common'
import { JOB_EVENT_TOKENS, SCREEN_EVENT_TOKENS } from '../../services/placeholders'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import { validateId } from '../../services/idValidator'
import { colors, fontSize, fonts, radius } from '../../theme'
import type { DispatchReportWire, JobEvent, NoticeSourceConfig, NotificationChannel, NotificationRule, RuleTrigger, RuleWhen, ScreenEvent } from '../../types/notifications'
import { NoticeSourceEditor } from './NoticeSourceEditor'
import { PermChip } from './Access/OtherAccess'
import { useDirtyGuard } from '../../tabs/dirtyGuard'

const Split = styled.div`display: flex; gap: 12px; flex: 1; min-height: 0;`
const Side = styled.div`width: 300px; flex-shrink: 0; display: flex; flex-direction: column; gap: 10px; min-height: 0;`
const List = styled(Card)`flex: 1; min-height: 0; overflow-y: auto; padding: 8px; display: flex; flex-direction: column; gap: 6px;`
const Item = styled.div<{ $selected?: boolean }>`
  display: flex; align-items: center; gap: 10px; padding: 9px 11px; border-radius: ${radius.md}; cursor: pointer;
  border: 1px solid ${({ $selected }) => ($selected ? colors.blue.border : colors.border)};
  background: ${({ $selected }) => ($selected ? colors.blue.bg : colors.bg.input)}; min-width: 0;
  &:hover { border-color: ${colors.blue.border}; background: ${colors.blue.bg}; }
  & .text { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  & .name { font-family: ${fonts.mono}; font-size: ${fontSize.base}; color: ${colors.text.primary}; }
  & .sub { font-size: ${fontSize.micro}; color: ${colors.text.muted}; display: flex; gap: 5px; flex-wrap: wrap; align-items: center; }
`
const Panel = styled.div`flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column; border: 1px solid ${colors.border}; border-radius: ${radius.lg}; background: ${colors.bg.card}; overflow: hidden;`
const Head = styled.div`display: flex; align-items: center; gap: 10px; padding: 12px 16px; border-bottom: 1px solid ${colors.border}; & .title { font-size: ${fontSize.lg}; font-weight: 700; color: ${colors.text.primary}; font-family: ${fonts.mono}; } & .dirty { font-size: ${fontSize.micro}; color: ${colors.orange.main}; font-weight: 600; }`
const Body = styled.div`flex: 1; min-height: 0; overflow-y: auto; padding: 14px 16px; display: flex; flex-direction: column; gap: 14px;`
const Foot = styled.div`display: flex; gap: 8px; padding: 10px 16px; border-top: 1px solid ${colors.border}; align-items: center;`
const Section = styled.div`& > .h { font-size: ${fontSize.sm}; font-weight: 700; color: ${colors.text.primary}; margin-bottom: 6px; } & > .h .hint { font-weight: 500; color: ${colors.text.muted}; margin-left: 6px; }`
const Grid = styled.div`display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px;`
const Hint = styled.div`font-size: ${fontSize.micro}; color: ${colors.text.muted}; margin-top: 3px; line-height: 1.4;`
const Chips = styled.div`display: flex; flex-wrap: wrap; gap: 5px; align-items: center;`
const ListTitle = styled.div`font-size: ${fontSize.micro}; font-weight: 700; color: ${colors.text.muted}; text-transform: uppercase; letter-spacing: 0.04em; padding: 6px 4px 2px;`
const Placeholder = styled(Card)`flex: 1; display: flex; align-items: center; justify-content: center; color: ${colors.text.muted}; font-size: ${fontSize.sm};`

const SCREEN_EVENTS: ScreenEvent[] = ['insert', 'update', 'delete']
const JOB_EVENTS: JobEvent[] = ['failure', 'succeeded', 'canceled', 'missed', 'long_run', 'late']
const CHANNELS: NotificationChannel[] = ['portal', 'email', 'action']

type Doc = Record<string, NotificationRule>
type Sources = Record<string, NoticeSourceConfig>

type Tr = (key: string, defaultValue?: string) => string

function triggerSummary(r: NotificationRule, t: Tr): string {
  const tr = r.trigger
  if (tr.kind === 'screen') return `${tr.app}.${tr.screen} · ${(tr.events ?? SCREEN_EVENTS).join(', ')}${tr.when?.length ? ' · when' : ''}`
  if (tr.kind === 'job') return `${t('settings.notify.job')} ${(tr.jobs ?? []).join(', ') || '*'} · ${(tr.events ?? ['failure']).join(', ')}`
  return t('settings.notify.byAction')
}

function RuleEditor({ id, initial, isNew, takenIds, jobIds, onSaved, onCancel, onDelete }: {
  id: string; initial: NotificationRule; isNew: boolean; takenIds: string[]; jobIds: string[]
  onSaved: (id: string, rule: NotificationRule) => Promise<void>; onCancel: () => void; onDelete?: () => void
}) {
  const { t } = useTranslation()
  const { connectors, screens } = useWorkspace()
  const [rid, setRid] = useState(id)
  const [rule, setRule] = useState<NotificationRule>(() => JSON.parse(JSON.stringify(initial)))
  const [recipientKind, setRecipientKind] = useState<'user' | 'role' | 'email'>('role')
  const [recipientText, setRecipientText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // a save the server refused: what to correct in this rule
  const [failure, setFailure] = useState<SaveFailure | null>(null)
  const [testReport, setTestReport] = useState<DispatchReportWire | null>(null)
  const [users, setUsers] = useState<string[]>([])
  const [roles, setRoles] = useState<string[]>([])
  useEffect(() => {
    api.get<{ users: { username: string }[] }>('/admin/access/users').then((r) => setUsers(r.users.map((u) => u.username))).catch(() => undefined)
    api.get<{ roles: { name: string }[] }>('/admin/access/roles').then((r) => setRoles(r.roles.map((x) => x.name))).catch(() => undefined)
  }, [])

  const dirty = isNew || JSON.stringify(rule) !== JSON.stringify(initial)
  useDirtyGuard(dirty)          // the shell asks before a closed tab or a reload loses these edits
  const patch = (p: Partial<NotificationRule>) => setRule((r) => ({ ...r, ...p }))
  const setTrigger = (tr: RuleTrigger) => patch({ trigger: tr })
  const tr = rule.trigger
  // the placeholders a message can use: the job event's fields, or a screen / action event's
  const tokens = tr.kind === 'job' ? JOB_EVENT_TOKENS : SCREEN_EVENT_TOKENS
  const subjectRef = useRef<HTMLInputElement>(null)
  const bodyRef = useRef<HTMLTextAreaElement>(null)
  const linkRef = useRef<HTMLInputElement>(null)
  const apps = Object.keys(screens ?? {})
  const appOpts: SearchSelectOption[] = apps.map((a) => ({ value: a, label: a, mono: a }))
  const screenOpts: SearchSelectOption[] = tr.kind === 'screen' ? (screens?.[tr.app] ?? []).map((s) => ({ value: s.id, label: s.label || s.id, mono: s.id })) : []
  const jobOpts: SearchSelectOption[] = jobIds.map((j) => ({ value: j, label: j, mono: j }))
  const sqlConns = (connectors ?? []).filter((c) => c.type === 'sql')
  const connOpts: SearchSelectOption[] = (connectors ?? []).map((c) => ({ value: c.name, label: `${c.name} (${c.type})`, mono: c.name }))
  const recipientOpts: SearchSelectOption[] = recipientKind === 'user' ? users.map((u) => ({ value: u, label: u, mono: u })) : recipientKind === 'role' ? roles.map((r) => ({ value: r, label: r, mono: r })) : []
  // what the action channel may run: the queries of the picked database connector, or the services of the picked service connector
  const actionConn = (connectors ?? []).find((c) => c.name === rule.action?.connector)
  const actionTargets: SearchSelectOption[] = actionConn?.type === 'sql'
    ? (actionConn.queries ?? []).map((q) => ({ value: q.name, label: q.description || q.label || q.name, mono: q.name }))
    : actionConn?.type === 'api' ? (actionConn.endpoints ?? []).map((e) => ({ value: e.name, label: e.description || e.label || e.name, mono: e.name })) : []
  const channels = rule.channels ?? ['portal']
  const toggleIn = <T,>(list: T[] | undefined, v: T, fallback: T[]): T[] => { const cur = list ?? fallback; return cur.includes(v) ? cur.filter((x) => x !== v) : [...cur, v] }
  const addRecipient = (v: string) => { const s = v.trim(); if (!s) return; const entry = `${recipientKind}:${s}`; if (!(rule.recipients ?? []).includes(entry)) patch({ recipients: [...(rule.recipients ?? []), entry] }); setRecipientText('') }

  const save = async () => {
    const check = validateId({ kind: 'actions', proposed: rid, existing: takenIds, mode: isNew ? 'add' : 'rename', currentName: id })
    if (check.error) { setError(check.error); return }
    if (!rule.subject.trim()) { setError(t('settings.notify.errSubject')); return }
    if (tr.kind === 'screen' && (!tr.app || !tr.screen)) { setError(t('settings.notify.errScreen')); return }
    // the "query or endpoint" channel runs something: it must say what
    if (channels.includes('action') && (!rule.action?.connector || !(rule.action.query || rule.action.endpoint))) { setError(t('settings.notify.errAction')); return }
    setBusy(true); setError(null); setFailure(null)
    // a value added and left without a name is not one
    const named = Object.fromEntries(Object.entries(rule.action?.params ?? {}).filter(([k]) => k.trim() !== ''))
    const toSave: NotificationRule = rule.action ? { ...rule, action: { ...rule.action, params: named } } : rule
    try { await onSaved(rid.trim(), toSave) } catch (e) { setFailure(failureOf(e)) } finally { setBusy(false) }
  }
  const sendTest = async () => {
    setBusy(true); setError(null); setTestReport(null)
    try {
      const sample: Record<string, unknown> = { USER: 'test', APP: tr.kind === 'screen' ? tr.app : '', SCREEN: tr.kind === 'screen' ? tr.screen : '', EVENT: 'test', JOB: 'test-job', STATE: 'FAILED', ERROR: 'sample error', RUN_ID: 'run-test' }
      const action = rule.action?.connector ? { connector: rule.action.connector, query: rule.action.query || undefined, endpoint: rule.action.endpoint || undefined, params: rule.action.params ?? {} } : undefined
      setTestReport(await api.post<DispatchReportWire>('/admin/notify/test', { channels, recipients: rule.recipients ?? [], subject: rule.subject, body: rule.body ?? null, link: rule.link ?? null, payload: sample, action }))
    } catch (e) { setError(e instanceof ApiError ? e.message : String(e)) } finally { setBusy(false) }
  }

  return (
    <Panel>
      <Head><Bell size={16} color={colors.blue.main} /><span className="title">{isNew ? t('settings.notify.newRule') : <ObjectTitle label={rule.label} id={id ?? ''} />}</span>{dirty && !isNew && <span className="dirty">{t('settings.access.unsaved')}</span>}</Head>
      <Body>
        {error && <Banner $tone="error">{error}</Banner>}
        <SaveProblems failure={failure} />
        {testReport && (
          <Banner $tone={Object.keys(testReport.errors).length ? 'error' : 'ok'}>
            {t('settings.notify.testResult', { portal: testReport.portal_users.join(', ') || '—', email: testReport.emails.join(', ') || '—', action: testReport.action_ran ? 'ok' : '—' })}
            {Object.entries(testReport.errors).map(([k, v]) => <div key={k}>{k}: {v}</div>)}
          </Banner>
        )}
        <Grid>
          <Field label={t('settings.notify.id')}><Input value={rid} disabled={!isNew} onChange={(e) => setRid(e.target.value)} placeholder="period_closed" /></Field>
          <Field label={t('settings.notify.label')}><Input value={rule.label ?? ''} onChange={(e) => patch({ label: e.target.value || null })} /></Field>
          <div style={{ display: 'flex', alignItems: 'end', paddingBottom: 6 }}><Checkbox checked={rule.enabled !== false} onChange={(v: boolean) => patch({ enabled: v })} label={t('settings.notify.enabled')} /></div>
          <div style={{ gridColumn: '1 / -1' }} data-rule-keep>
            <Checkbox checked={rule.override === true} onChange={(v: boolean) => patch({ override: v || undefined })} label={t('settings.notify.keepOnUpgrade')} />
          </div>
        </Grid>

        <Section>
          <div className="h">{t('settings.notify.trigger')}</div>
          <Segmented style={{ marginBottom: 10 }}>
            <Segment on={tr.kind === 'screen'} onClick={() => setTrigger({ kind: 'screen', app: apps[0] ?? '', screen: '', events: ['update'], when: [] })}>{t('settings.notify.kindScreen')}</Segment>
            <Segment on={tr.kind === 'job'} onClick={() => setTrigger({ kind: 'job', events: ['failure'], jobs: [] })}>{t('settings.notify.kindJob')}</Segment>
            <Segment on={tr.kind === 'action'} onClick={() => setTrigger({ kind: 'action' })}>{t('settings.notify.kindAction')}</Segment>
          </Segmented>
          {tr.kind === 'screen' && (
            <>
              <Grid>
                <Field label={t('settings.notify.app')}><SearchSelect sort value={tr.app} onChange={(v) => setTrigger({ ...tr, app: v, screen: '' })} options={appOpts} /></Field>
                <Field label={t('settings.notify.screen')}><SearchSelect sort value={tr.screen} onChange={(v) => setTrigger({ ...tr, screen: v })} options={screenOpts} allowCustom /></Field>
                <Field label={t('settings.notify.events')}>
                  <div style={{ display: 'flex', gap: 12, paddingTop: 8 }}>
                    {SCREEN_EVENTS.map((ev) => <Checkbox key={ev} checked={(tr.events ?? SCREEN_EVENTS).includes(ev)} onChange={() => setTrigger({ ...tr, events: toggleIn(tr.events, ev, SCREEN_EVENTS) })} label={t(`settings.notify.event.${ev}`)} />)}
                  </div>
                </Field>
              </Grid>
              <Field label={t('settings.notify.when')}>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {(tr.when ?? []).map((w: RuleWhen, i: number) => (
                    <div key={i} style={{ display: 'grid', gridTemplateColumns: '1fr 2fr auto', gap: 8 }}>
                      <Input value={w.field} placeholder="STATUS" onChange={(e) => setTrigger({ ...tr, when: (tr.when ?? []).map((x, j) => (j === i ? { ...x, field: e.target.value.toUpperCase() } : x)) })} />
                      <Input value={Array.isArray(w.value) ? w.value.join(', ') : w.value} placeholder="closed, validated" onChange={(e) => { const parts = e.target.value.split(',').map((s) => s.trim()).filter(Boolean); setTrigger({ ...tr, when: (tr.when ?? []).map((x, j) => (j === i ? { ...x, value: parts.length > 1 ? parts : (parts[0] ?? '') } : x)) }) }} />
                      <Button $size="sm" $variant="ghost" onClick={() => setTrigger({ ...tr, when: (tr.when ?? []).filter((_, j) => j !== i) })}><X size={13} /></Button>
                    </div>
                  ))}
                  <div><Button $size="sm" $variant="ghost" onClick={() => setTrigger({ ...tr, when: [...(tr.when ?? []), { field: '', value: '' }] })}><Plus size={13} /> {t('settings.notify.addWhen')}</Button></div>
                </div>
              </Field>
            </>
          )}
          {tr.kind === 'job' && (
            <Grid>
              <Field label={t('settings.notify.jobs')}>
                <SearchSelectMulti sort value={tr.jobs ?? []} onChange={(v) => setTrigger({ ...tr, jobs: v })} options={jobOpts} placeholder={t('settings.notify.addJob')} />
              </Field>
              <Field label={t('settings.notify.events')}>
                <div style={{ display: 'flex', gap: 12, paddingTop: 8, flexWrap: 'wrap' }}>
                  {JOB_EVENTS.map((ev) => <Checkbox key={ev} checked={(tr.events ?? ['failure']).includes(ev)} onChange={() => setTrigger({ ...tr, events: toggleIn(tr.events, ev, ['failure']) })} label={t(`settings.notify.event.${ev}`)} />)}
                </div>
              </Field>
              <Field label={t('settings.notify.longRun')}>
                <Input type="number" min={1} value={tr.long_run_minutes ?? ''} onChange={(e) => setTrigger({ ...tr, long_run_minutes: e.target.value ? Number(e.target.value) : null })} disabled={!(tr.events ?? []).includes('long_run')} />
              </Field>
            </Grid>
          )}
        </Section>

        <Section>
          <div className="h">{t('settings.notify.delivery')}</div>
          <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap', marginBottom: 10 }}>
            {CHANNELS.map((c) => <Checkbox key={c} checked={channels.includes(c)} onChange={() => patch({ channels: toggleIn(rule.channels, c, ['portal']) })} label={t(`settings.notify.channel_${c}`, c)} />)}
          </div>
          <Field label={t('settings.notify.recipients')}>
            <Chips>
              {(rule.recipients ?? []).map((r) => <PermChip key={r}>{r}<button type="button" onClick={() => patch({ recipients: (rule.recipients ?? []).filter((x) => x !== r) })}><X size={11} /></button></PermChip>)}
              <Segmented>
                {(['role', 'user', 'email'] as const).map((k) => <Segment key={k} on={recipientKind === k} onClick={() => { setRecipientKind(k); setRecipientText('') }}>{t(`settings.notify.rk_${k}`, k)}</Segment>)}
              </Segmented>
              <div style={{ minWidth: 220, flex: 1 }}>
                <SearchSelect sort value={recipientText} onChange={addRecipient} options={recipientOpts} allowCustom placeholder={recipientKind === 'email' ? 'name@example.com' : t('settings.notify.pickRecipient')} />
              </div>
            </Chips>
          </Field>
          {channels.includes('action') && (
            <Grid style={{ marginTop: 10 }}>
              <Field label={t('settings.notify.actionConnector')}><SearchSelect sort value={rule.action?.connector ?? ''} onChange={(v) => patch({ action: { ...(rule.action ?? { connector: '' }), connector: v } })} options={connOpts} /></Field>
              {/* what is run: a query of a database connector, or a service of a service connector — picked from the connector's own */}
              {sqlConns.some((c) => c.name === rule.action?.connector) ? (
                <Field label={t('settings.notify.actionQuery')}>
                  <SearchSelect sort allowCustom value={rule.action?.query ?? ''} options={actionTargets}
                    onChange={(v) => patch({ action: { ...(rule.action ?? { connector: '' }), query: v || null, endpoint: null } })} />
                </Field>
              ) : (
                <Field label={t('settings.notify.actionEndpoint')}>
                  <SearchSelect sort allowCustom value={rule.action?.endpoint ?? ''} options={actionTargets}
                    onChange={(v) => patch({ action: { ...(rule.action ?? { connector: '' }), endpoint: v || null, query: null } })} />
                </Field>
              )}
              <div style={{ gridColumn: '1 / -1' }} data-rule-action-params>
                <Field label={t('settings.notify.actionParams')}>
                  <StringMapEditor
                    value={freeMapText((rule.action?.params ?? {}) as Record<string, unknown>)}
                    onChange={(v) => patch({ action: { ...(rule.action ?? { connector: '' }), params: mergeFreeMap((rule.action?.params ?? {}) as Record<string, unknown>, v) } })}
                  />
                </Field>
                <Hint>{t('settings.notify.actionParamsHint')}</Hint>
              </div>
            </Grid>
          )}
        </Section>

        <Section>
          <div className="h">{t('settings.notify.message')}</div>
          <Field label={t('settings.notify.subject')}>
            <div style={{ display: 'flex', gap: 6 }}>
              <Input ref={subjectRef} value={rule.subject} onChange={(e) => patch({ subject: e.target.value })} placeholder="Period {PERIOD} closed by {USER}" />
              <PlaceholderPicker options={tokens} value={rule.subject} onChange={(v) => patch({ subject: v })} targetRef={subjectRef} />
            </div>
          </Field>
          <Field label={t('settings.notify.body')}>
            <div style={{ display: 'flex', gap: 6, alignItems: 'flex-start' }}>
              <Textarea ref={bodyRef} value={rule.body ?? ''} onChange={(e) => patch({ body: e.target.value || null })} rows={3} />
              <PlaceholderPicker options={tokens} value={rule.body ?? ''} onChange={(v) => patch({ body: v || null })} targetRef={bodyRef} />
            </div>
          </Field>
          <Field label={t('settings.notify.link')}>
            <div style={{ display: 'flex', gap: 6 }}>
              <Input ref={linkRef} value={rule.link ?? ''} onChange={(e) => patch({ link: e.target.value || null })} placeholder="/screen/nomajde/period_status" />
              <PlaceholderPicker options={tokens} value={rule.link ?? ''} onChange={(v) => patch({ link: v || null })} targetRef={linkRef} />
            </div>
          </Field>
        </Section>
      </Body>
      <Foot>
        {onDelete && <Button $size="sm" $variant="ghost" onClick={onDelete}><Trash2 size={13} /> {t('common.delete')}</Button>}
        <Button $size="sm" $variant="ghost" onClick={() => void sendTest()} disabled={busy} title={t('settings.notify.sendTestTitle')}><Send size={13} /> {t('settings.notify.sendTest')}</Button>
        <div style={{ flex: 1 }} />
        <Button $size="sm" $variant="ghost" onClick={onCancel}>{t('common.cancel')}</Button>
        <Button $size="sm" $variant="primary" onClick={() => void save()} disabled={busy || !dirty}>{busy ? <SpinnerRing size={13} thickness={2} /> : t('common.save')}</Button>
      </Foot>
    </Panel>
  )
}

export default function NotificationsBuilder() {
  const { t } = useTranslation()
  const { confirm } = useModals()
  const [doc, setDoc] = useState<Doc | null>(null)
  const [sources, setSources] = useState<Sources>({})
  const [jobIds, setJobIds] = useState<string[]>([])
  // the rule (or the source) open beside the list: an id, null = a new one, undefined = none
  const [editing, setEditingRule] = useState<string | null | undefined>(undefined)
  const [editingSource, setEditingSourceState] = useState<string | null | undefined>(undefined)
  const setEditing = (id: string | null | undefined) => { setEditingRule(id); if (id !== undefined) setEditingSourceState(undefined) }
  const setEditingSource = (app: string | null | undefined) => { setEditingSourceState(app); if (app !== undefined) setEditingRule(undefined) }
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    api.get<{ notifications: Doc; sources?: Sources }>('/admin/config/notifications/parsed').then((r) => { setDoc(r.notifications); setSources(r.sources ?? {}) }).catch((e) => setError(e instanceof ApiError ? e.message : String(e)))
    api.get<{ jobs: { id: string }[] }>('/admin/jobs').then((r) => setJobIds(r.jobs.map((j) => j.id))).catch(() => undefined)
  }, [])
  useEffect(load, [load])

  const persist = async (next: Doc) => {
    await api.put('/admin/config/notifications/parsed', { notifications: next })
    setDoc(next)
  }
  const onSaved = async (id: string, rule: NotificationRule) => { await persist({ ...(doc ?? {}), [id]: rule }); setEditing(id) }
  const remove = async (id: string) => {
    if (!(await confirm({ title: t('common.delete'), message: t('settings.notify.confirmDelete', { id }), variant: 'danger' }))) return
    const next = { ...(doc ?? {}) }; delete next[id]
    try { await persist(next); setEditing(undefined) } catch (e) { setError(e instanceof ApiError ? e.message : String(e)) }
  }
  const ids = useMemo(() => Object.keys(doc ?? {}), [doc])
  const sourceApps = useMemo(() => Object.keys(sources).sort(), [sources])
  const persistSources = async (next: Sources) => {
    await api.put('/admin/config/notifications/parsed', { sources: next })
    setSources(next)
  }
  const onSourceSaved = async (app: string, src: NoticeSourceConfig) => { await persistSources({ ...sources, [app]: src }); setEditingSource(app) }
  const removeSource = async (app: string) => {
    if (!(await confirm({ title: t('common.delete'), message: t('settings.notify.source.confirmDelete', { app }), variant: 'danger' }))) return
    const next = { ...sources }; delete next[app]
    try { await persistSources(next); setEditingSource(undefined) } catch (e) { setError(e instanceof ApiError ? e.message : String(e)) }
  }

  if (error && !doc) return <Banner $tone="error">{error}</Banner>
  if (!doc) return <Centered />
  const blank: NotificationRule = { enabled: true, trigger: { kind: 'screen', app: '', screen: '', events: ['update'], when: [] }, channels: ['portal'], recipients: [], subject: '' }

  return (
    <Split>
      <Side>
        {/* "Add rule" is in the page header: the list starts on the same line as the rule beside it */}
        <HeaderActions>
          <Button $size="sm" $variant="ghost" onClick={() => setEditingSource(null)}><Plus size={13} /> {t('settings.notify.source.add')}</Button>
          <Button $size="sm" $variant="primary" onClick={() => setEditing(null)}><Plus size={13} /> {t('settings.notify.addRule')}</Button>
        </HeaderActions>
        {error && <Banner $tone="error">{error}</Banner>}
        <List>
          {ids.length === 0 && <span style={{ fontSize: fontSize.sm, color: colors.text.muted, padding: 8 }}>{t('settings.notify.none')}</span>}
          {ids.map((id) => {
            const r = doc[id]
            return (
              <Item key={id} $selected={editing === id} onClick={() => setEditing(id)}>
                <Bell size={15} color={colors.text.muted} />
                <span className="text">
                  <span className="name">{id}</span>
                  <span className="sub">
                    {r.enabled === false && <Tag $tone="red">{t('settings.notify.disabled')}</Tag>}
                    <span>{triggerSummary(r, (k, d) => t(k, d ?? k))}</span>
                    {(r.channels ?? ['portal']).map((c) => <Tag key={c} $tone="blue">{c}</Tag>)}
                  </span>
                </span>
              </Item>
            )
          })}
          {/* the applications whose own notices the bell lists */}
          <ListTitle>{t('settings.notify.source.title')}</ListTitle>
          {sourceApps.length === 0 && <span style={{ fontSize: fontSize.sm, color: colors.text.muted, padding: 8 }}>{t('settings.notify.source.none')}</span>}
          {sourceApps.map((app) => {
            const s = sources[app]
            return (
              <Item key={`source:${app}`} $selected={editingSource === app} onClick={() => setEditingSource(app)}>
                <BellRing size={15} color={colors.text.muted} />
                <span className="text">
                  <span className="name">{app}</span>
                  <span className="sub">
                    {s.enabled === false && <Tag $tone="red">{t('settings.notify.disabled')}</Tag>}
                    <span>{s.label || app}</span>
                    <Tag $tone="blue">{s.list}</Tag>
                  </span>
                </span>
              </Item>
            )
          })}
        </List>
      </Side>
      {editingSource !== undefined ? (
        <NoticeSourceEditor key={`source:${editingSource ?? '__new__'}`} app={editingSource ?? ''} isNew={editingSource == null}
          initial={editingSource ? sources[editingSource] : { list: '', enabled: true }} takenApps={sourceApps}
          onSaved={onSourceSaved} onCancel={() => setEditingSource(undefined)} onDelete={editingSource ? () => void removeSource(editingSource) : undefined} />
      ) : editing !== undefined ? (
        <RuleEditor key={editing ?? '__new__'} id={editing ?? ''} initial={editing ? doc[editing] : blank} isNew={editing == null} takenIds={ids} jobIds={jobIds}
          onSaved={onSaved} onCancel={() => setEditing(undefined)} onDelete={editing ? () => void remove(editing) : undefined} />
      ) : (
        <Placeholder>{ids.length ? t('settings.notify.pick') : t('settings.notify.pickNone')}</Placeholder>
      )}
    </Split>
  )
}
