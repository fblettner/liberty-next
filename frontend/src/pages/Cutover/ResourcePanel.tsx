// A person of the plan, changed beside the list, in groups: the Person (name — a rename reaches every task of the plan
// —, organisation, role, e-mail, phone), the Liberty user it is (picked, or the one suggested linked in one click) and
// how it is told when a task of theirs may start, and the Tasks naming it (a code opens the task). Save / Discard /
// Remove / Close in the panel's heading; unsaved changes are known to the shell.
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Banner, Button, Input, Panel, SearchSelect, useModals } from '../../common'
import { colors, fontSize, fonts } from '../../theme'
import { useDirtyGuard } from '../../tabs/dirtyGuard'
import { nameKey, say, suggestionFor, toldOf, usesOf, type CutoverApi, type Person, type Resource, type Task } from '../../services/cutover'
import { errorOf, Fields, Group, Line, Tag, ToldMark } from './parts'

const KEYS = ['name', 'organisation', 'role', 'email', 'phone', 'username'] as const
const same = (a: Resource, b: Resource) => KEYS.every((k) => (a[k] ?? '').toString().trim() === (b[k] ?? '').toString().trim())

/* eslint-disable @typescript-eslint/no-explicit-any */
export default function ResourcePanel({ api, d, fr, people, organisations, resource, mayChange, onTask, onSaved, onRemoved, onClose }: {
  api: CutoverApi; d: any; fr: boolean; people: Person[]; organisations: string[]; resource: Resource; mayChange: boolean
  onTask: (x: Task) => void; onSaved: (id: number, renamed: number) => void; onRemoved: () => void; onClose: () => void
}) {
  const { t } = useTranslation()
  const modals = useModals()
  const s = say(fr)
  const [f, setF] = useState<Resource>(resource)
  const [state, setState] = useState<{ busy: boolean; error: string | null }>({ busy: false, error: null })
  useEffect(() => { setF(resource); setState({ busy: false, error: null }) }, [resource])
  const dirty = !same(f, resource)
  useDirtyGuard(dirty)
  const set = (k: keyof Resource) => (v: string | null) => setF((x) => ({ ...x, [k]: v ?? '' }))
  const uses = usesOf(d.tasks as Task[], resource.name)
  const usernames = people.map((u) => u.username)
  const told = toldOf(f, usernames)
  // the server's suggestion (it knows the users' e-mails) while the form says what was read, else the page's own
  const suggested = f.username ? null : (same(f, resource) && resource.suggestion) || suggestionFor(f, people)
  const suggestedName = people.find((u) => u.username === suggested)?.name
  const save = () => {
    setState({ busy: true, error: null })
    const body = Object.fromEntries(KEYS.map((k) => [k, (f[k] ?? '').toString().trim() || null]))
    const done = resource.id ? api.saveResource(d.plan.id, resource.id, body) : api.addResource(d.plan.id, body)
    done.then((r) => onSaved(r.id, r.renamed ?? 0)).catch((e) => setState({ busy: false, error: errorOf(e) }))
  }
  const remove = async () => {
    if (!resource.id) return
    const n = uses.tasks.length
    const message = n ? t('cutover.res.confirmUsed', { name: resource.name, n }) : t('cutover.res.confirm', { name: resource.name })
    if (!(await modals.confirm({ title: t('cutover.remove'), message, confirmLabel: t('cutover.remove'), variant: 'danger' }))) return
    setState({ busy: true, error: null })
    api.deleteResource(d.plan.id, resource.id, n > 0).then(onRemoved).catch((e) => setState({ busy: false, error: errorOf(e) }))
  }
  const named = !!(f.name ?? '').trim()
  const userOptions = people.map((u) => ({ value: u.username, label: u.name || u.username, mono: u.username }))
  const roles = (x: Task) => {
    const k = nameKey(resource.name)
    const holds = (v: unknown) => String(v ?? '').split(/[,;/]+/).some((n) => nameKey(n) === k)
    return (['owner', 'referent', 'contributors'] as const).filter((r) => holds(x[r])).map((r) => t(`cutover.res.uses.${r === 'contributors' ? 'contributor' : r}`))
  }
  const actions = (
    <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}>
      {mayChange && resource.id && <Button $size="sm" $variant="ghost" disabled={state.busy} onClick={remove} data-co-res-remove>{t('cutover.remove')}</Button>}
      {mayChange && <Button $size="sm" $variant="ghost" disabled={state.busy || !dirty} onClick={() => setF(resource)} data-co-res-discard>{t('cutover.discard')}</Button>}
      {mayChange && <Button $size="sm" disabled={state.busy || !named || (!dirty && !!resource.id)} onClick={save} data-co-res-save>{t('cutover.save')}</Button>}
      <Button $size="sm" $variant="ghost" onClick={onClose} data-co-res-close>{t('cutover.close')}</Button>
    </span>
  )
  return (
    <Panel data-co-res-panel={resource.name || 'new'} title={resource.id ? resource.name : t('cutover.res.newOne')} wide style={{ minHeight: 0 }} badge={actions}>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 10, minWidth: 0 }}>
        {state.error && <Banner $tone="error">{state.error}</Banner>}
        <Group title={t('cutover.res.group.person')} tone={colors.ai.main} data-co-group="person">
          <Fields>
            <div className="wide"><label>{t('cutover.res.f.name')}</label><Input value={f.name ?? ''} onChange={(e) => set('name')(e.target.value)} data-co-f="res-name" />
              {resource.id && <Line style={{ marginTop: 4, fontSize: fontSize.micro, color: colors.text.muted }}>{t('cutover.res.renameNote')}</Line>}</div>
            <div><label>{t('cutover.res.f.organisation')}</label><SearchSelect value={f.organisation ?? ''} allowCustom clearable options={organisations.map((x) => ({ value: x, label: x }))} onChange={set('organisation')} /></div>
            <div><label>{t('cutover.res.f.role')}</label><Input value={f.role ?? ''} onChange={(e) => set('role')(e.target.value)} data-co-f="res-role" /></div>
            <div><label>{t('cutover.res.f.email')}</label><Input type="email" value={f.email ?? ''} onChange={(e) => set('email')(e.target.value)} data-co-f="res-email" /></div>
            <div><label>{t('cutover.res.f.phone')}</label><Input value={f.phone ?? ''} onChange={(e) => set('phone')(e.target.value)} data-co-f="res-phone" /></div>
          </Fields>
        </Group>
        <Group title={t('cutover.res.group.user')} tone={colors.blue.main} data-co-group="user">
          <Fields>
            <div className="wide" data-co-f="res-user"><SearchSelect value={f.username ?? ''} clearable sort placeholder={t('cutover.res.notLinked')} options={userOptions} onChange={set('username')} /></div>
            {suggested && (
              <div className="wide" style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }} data-co-res-suggest={suggested}>
                <Line>{t('cutover.res.suggest', { user: suggestedName ? `${suggestedName} (${suggested})` : suggested })}</Line>
                {mayChange && <Button $size="sm" $variant="ghost" onClick={() => set('username')(suggested)} data-co-res-link>{t('cutover.res.link')}</Button>}
              </div>)}
            <div className="wide" style={{ display: 'flex', gap: 8, alignItems: 'flex-start' }}>
              <ToldMark told={told} label={t(`cutover.res.told.${told}`)} />
              <Line style={{ fontSize: fontSize.sm }}>{t(`cutover.res.toldSay.${told}`, { email: (f.email ?? '').trim() })}</Line>
            </div>
          </Fields>
        </Group>
        <Group title={t('cutover.res.group.tasks')} tone={colors.green.main} data-co-group="res-tasks">
          {uses.tasks.length === 0 ? <Line>{t('cutover.res.noTasks')}</Line> : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {uses.tasks.map((x) => (
                <div key={x.id} style={{ display: 'flex', gap: 8, alignItems: 'baseline', minWidth: 0, fontFamily: fonts.sans, fontSize: fontSize.sm }}>
                  <Button $size="sm" $variant="ghost" onClick={() => onTask(x)} data-co-res-task={x.code} style={{ fontFamily: fonts.mono }}>{x.code}</Button>
                  <span style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: colors.text.primary }} title={s.title(x)}>{s.title(x)}</span>
                  <span style={{ display: 'inline-flex', gap: 4 }}>{roles(x).map((r) => <Tag key={r} $tone="muted">{r}</Tag>)}</span>
                </div>))}
            </div>)}
        </Group>
      </div>
    </Panel>
  )
}
