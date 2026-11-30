// The applications' environments, set up from one form (sdk.Environments; GET / PUT / DELETE /admin/environments):
// each application that ships what one of its environments is made of lists the environments set up; the picked one —
// or a new one — shows each part (its database, the servers it calls) as fields: a database's kind, host, port,
// database or service, account, password; a server's address, account, password or token, signing key, TLS check.
// Saving writes the pools (secrets encrypted on the server) and binds them to the application's connectors; removing
// unbinds them (and deletes the pools when asked). Superusers only: the server refuses anyone else.
import { Fragment, useCallback, useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Database, Layers, Plus, Server } from 'lucide-react'
import { api, ApiError } from '../api/client'
import { fieldsOf, missingOf, urlOf, type PartFields } from '../services/envForm'
import { DIALECT_LABELS, DIALECTS } from '../services/poolUrl'
import { Banner } from './Banner'
import { Button } from './Button'
import { Checkbox } from './Checkbox'
import { FieldGrid, GridField } from './FieldGrid'
import { Input, PasswordInput } from './Input'
import { NavList, NavPanel, NavSplit, Panel } from './NavList'
import { Segment, Segmented } from './Segmented'
import StageStrip, { type StageView } from './StageStrip'
import { Centered } from './Spinner'
import { Hint } from './Text'
import { useModals } from './Modals'
import { Card } from './Card'

interface EnvPart { id: string; kind: 'database' | 'server'; label: string; help: string; pool: string; main: boolean; account: 'user' | 'token' | 'none'; signing_key: boolean; dialects: string[]; missing: string[] }
interface PoolView { pool: string; url?: string; user?: string | null; has_password?: boolean; has_key?: boolean; verify_ssl?: boolean; missing?: boolean }
interface EnvView { name: string; main_pool: string; parts: Record<string, PoolView> }
interface AppEnvs { app: string; label: string; parts: EnvPart[]; environments: EnvView[] }
interface PartState { fields: PartFields; password: string; signing_key: string; verify_ssl: boolean; had_password: boolean; had_key: boolean }

/** What a page may open the form on: an application's new environment, its name and its parts' addresses filled in
 *  (nomahub's "Attach": a hub environment's address). */
export interface EnvironmentsPrefill { app: string; name?: string; parts?: Record<string, { url?: string }> }

const keyOf = (app: string, name: string) => `${app}|${name}`

/** *formOnly*: just the form of *prefill*'s environment (a page attaching one in place), no list; *onSaved* is told
 *  the environment saved. */
export function EnvironmentsEditor({ app: only, prefill, formOnly, onSaved }: {
  app?: string; prefill?: EnvironmentsPrefill | null; formOnly?: boolean; onSaved?: (app: string, name: string) => void
}) {
  const { t } = useTranslation()
  const modals = useModals()
  const [data, setData] = useState<AppEnvs[] | null>(null)
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  const [picked, setPicked] = useState<{ app: string; name: string; isNew: boolean } | null>(null)
  const [name, setName] = useState('')
  const [parts, setParts] = useState<Record<string, PartState>>({})
  const [busy, setBusy] = useState(false)
  // the part shown: one at a time, the others as stages above it
  const [stage, setStage] = useState('')

  const load = useCallback(() => {
    api.get<{ applications: AppEnvs[] }>('/admin/environments')
      .then((r) => { setData(r.applications.filter((a) => !only || a.app === only)); setError('') })
      .catch((e) => setError(e instanceof ApiError && e.status === 403 ? t('environments.superuser') : String(e instanceof Error ? e.message : e)))
  }, [only, t])
  useEffect(load, [load])

  const appOf = (a: string) => data?.find((x) => x.app === a)
  const open = useCallback((a: AppEnvs, env: EnvView | null, fill?: EnvironmentsPrefill) => {
    const next: Record<string, PartState> = {}
    for (const p of a.parts) {
      const pv = env?.parts[p.id]
      const url = fill?.parts?.[p.id]?.url ?? pv?.url ?? ''
      next[p.id] = { fields: fieldsOf(url, p.kind, p.dialects), password: '', signing_key: '', verify_ssl: pv?.verify_ssl ?? true,
        had_password: !!pv?.has_password, had_key: !!pv?.has_key }
    }
    setParts(next)
    setName(fill?.name ?? env?.name ?? '')
    setPicked({ app: a.app, name: env?.name ?? '', isNew: !env })
    setStage((a.parts.find((p) => p.main) ?? a.parts[0])?.id ?? '')
    setNote('')
  }, [])
  // a page opened on a new environment (nomahub's Attach): the form filled in once the applications are read
  useEffect(() => {
    if (!data || !prefill) return
    const a = data.find((x) => x.app === prefill.app)
    if (a) open(a, a.environments.find((e) => e.name === (prefill.name ?? '')) ?? null, prefill)
  }, [data, prefill, open])

  const groups = useMemo(() => (data ?? []).map((a) => ({
    id: a.app, title: a.label,
    items: a.environments.map((e) => {
      const main = a.parts.find((p) => p.main) ?? a.parts[0]
      const pv = e.parts[main.id]
      return { id: keyOf(a.app, e.name), title: e.name || t('environments.first'), sub: pv?.url ?? e.main_pool, mono: !!e.name,
        icon: <Layers size={14} />, data: { 'data-env': keyOf(a.app, e.name) } }
    }),
    after: <Button $size="sm" $variant="ghost" style={{ alignSelf: 'flex-start', margin: '2px 0 6px' }} onClick={() => open(a, null)} data-env-add={a.app}>
      <Plus size={13} /> {t('environments.add')}
    </Button>,
  })), [data, open, t])

  const cur = picked ? appOf(picked.app) : undefined
  const setPart = (id: string, patch: Partial<PartState>) => setParts((p) => ({ ...p, [id]: { ...p[id], ...patch } }))
  const setField = (id: string, patch: Partial<PartFields>) => setParts((p) => ({ ...p, [id]: { ...p[id], fields: { ...p[id].fields, ...patch } } }))
  const missing = cur ? cur.parts.flatMap((p) => (parts[p.id] ? missingOf(parts[p.id].fields).map((m) => `${p.label}: ${t(`environments.f.${m}`)}`) : [])) : []
  const nameOk = !picked?.isNew || /^[a-z0-9][a-z0-9_]{0,30}$/.test(name) || (name === '' && !(cur?.environments.length))

  const save = async () => {
    if (!cur || !picked) return
    setBusy(true); setError(''); setNote('')
    try {
      const body = { name: picked.isNew ? name.trim() : picked.name, parts: Object.fromEntries(cur.parts.map((p) => {
        const s = parts[p.id]
        return [p.id, { url: urlOf(s.fields), ...(s.password ? { password: s.password } : {}), ...(p.signing_key && s.signing_key ? { signing_key: s.signing_key } : {}),
          ...(p.kind === 'server' ? { verify_ssl: s.verify_ssl } : {}) }]
      })) }
      await api.put(`/admin/environments/${encodeURIComponent(cur.app)}`, body)
      setNote(t('environments.saved'))
      const r = await api.get<{ applications: AppEnvs[] }>('/admin/environments')
      const apps = r.applications.filter((a) => !only || a.app === only)
      setData(apps)
      const a = apps.find((x) => x.app === cur.app)
      const e = a?.environments.find((x) => x.name === body.name)
      if (a && e) open(a, e)
      setNote(t('environments.saved'))
      onSaved?.(cur.app, body.name)
    } catch (e) { setError(e instanceof Error ? e.message : String(e)) } finally { setBusy(false) }
  }
  const remove = async () => {
    if (!cur || !picked || !picked.name) return
    const how = await modals.choose({
      title: t('environments.removeTitle', { name: picked.name }), message: t('environments.removeAsk'),
      options: [{ value: 'unbind', label: t('environments.unbind') }, { value: 'drop', label: t('environments.unbindDrop'), variant: 'danger' }],
      cancelLabel: t('common.cancel'),
    })
    if (!how) return
    setBusy(true)
    try {
      await api.del(`/admin/environments/${encodeURIComponent(cur.app)}/${encodeURIComponent(picked.name)}?drop_pools=${how === 'drop'}`)
      setPicked(null); setNote(t('environments.removed')); load()
    } catch (e) { setError(e instanceof Error ? e.message : String(e)) } finally { setBusy(false) }
  }

  function renderForm() {
    if (!cur || !picked) return null
    // beside the list: the list's panel; alone (formOnly, inside a page's panel): a panel of its own height
    const Frame = formOnly ? Panel : NavPanel
    return (
        <Frame icon={<Layers size={15} />} wide fill={!formOnly}
          title={picked.isNew ? t('environments.newOf', { app: cur.label }) : `${cur.label} · ${picked.name || t('environments.first')}`}
          badge={<Fragment>
            {!picked.isNew && picked.name && <Button $size="sm" $variant="ghost" disabled={busy} onClick={remove} data-env-remove>{t('environments.remove')}</Button>}
            <Button $size="sm" $variant="primary" disabled={busy || !nameOk || missing.length > 0} onClick={save} data-env-save>{t('common.save')}</Button>
          </Fragment>}>
          {error && <Banner $tone="error">{error}</Banner>}
          {note && <Banner $tone="ok">{note}</Banner>}
          {missing.length > 0 && <Hint>{t('environments.missing', { what: missing.join(' · ') })}</Hint>}
          {picked.isNew && (
            <FieldGrid>
              <GridField label={t('environments.name')} help={t('environments.nameHint', { pools: cur.parts.map((p) => `${p.pool}_${name || '…'}`).join(', ') })}>
                <Input value={name} onChange={(e) => setName(e.target.value.toLowerCase())} placeholder="py" data-env-name />
              </GridField>
            </FieldGrid>
          )}
          {cur.parts.length > 1 && <StageStrip current={stage} onPick={setStage} stages={cur.parts.map((p): StageView => {
            const s = parts[p.id]
            const lack = s ? missingOf(s.fields) : []
            return { id: p.id, tone: p.kind === 'database' ? 'blue' : 'green', icon: p.kind === 'database' ? <Database size={15} /> : <Server size={15} />,
              title: p.label, what: s?.fields.host ? `${s.fields.host}${s.fields.port ? `:${s.fields.port}` : ''}` : t('environments.noAddress'),
              more: s?.fields.user || (s?.had_password || s?.password ? t('environments.secretSet') : ''), warn: lack.length > 0 }
          })} />}
          {cur.parts.filter((p) => p.id === stage).map((p) => {
            const s = parts[p.id]
            if (!s) return null
            const f = s.fields
            const pool = picked.isNew ? (name ? `${p.pool}_${name}` : p.pool) : (cur.environments.find((e) => e.name === picked.name)?.parts[p.id]?.pool ?? p.pool)
            return (
              <div key={p.id} style={{ display: 'flex', flexDirection: 'column', gap: 12 }} data-env-part={p.id}>
                <Hint>{p.help} · <code>{pool}</code></Hint>
                {p.missing.length > 0 && <Banner $tone="warning">{t('environments.noConnector', { names: p.missing.join(', ') })}</Banner>}
                <FieldGrid>
                  {p.kind === 'database' && p.dialects.length > 1 && (
                    <GridField label={t('environments.f.kind')} wide="full">
                      <Segmented>{p.dialects.map((d) => (
                        <Segment key={d} on={f.kind === d} onClick={() => setField(p.id, { kind: d, port: f.port === (DIALECTS[f.kind]?.port ?? '') || !f.port ? DIALECTS[d]?.port ?? '' : f.port })}>
                          {DIALECT_LABELS[d] ?? d}
                        </Segment>))}
                      </Segmented>
                    </GridField>
                  )}
                  <GridField label={t('environments.f.host')}><Input value={f.host} onChange={(e) => setField(p.id, { host: e.target.value })} placeholder="host.example.com" /></GridField>
                  <GridField label={t('environments.f.port')}><Input value={f.port} onChange={(e) => setField(p.id, { port: e.target.value.replace(/\D/g, '') })} placeholder={p.kind === 'database' ? DIALECTS[f.kind]?.port : '443'} /></GridField>
                  <GridField label={p.kind === 'server' ? t('environments.f.path') : f.kind === 'oracle' ? t('environments.f.service') : t('environments.f.target')}>
                    <Input value={f.target} onChange={(e) => setField(p.id, { target: e.target.value })} placeholder={p.kind === 'server' ? 'jderest/v2' : f.kind === 'oracle' ? 'JDEPY' : 'jde'} />
                  </GridField>
                  {p.account !== 'token' && p.account !== 'none' && (
                    <GridField label={t('environments.f.user')}><Input value={f.user} onChange={(e) => setField(p.id, { user: e.target.value })} /></GridField>
                  )}
                  {p.account !== 'none' && (
                    <GridField label={p.account === 'token' ? t('environments.f.token') : t('environments.f.password')}>
                      <PasswordInput value={s.password} autoComplete="new-password" onChange={(e) => setPart(p.id, { password: e.target.value })}
                        placeholder={s.had_password ? t('environments.unchanged') : ''} />
                    </GridField>
                  )}
                  {p.signing_key && (
                    <GridField label={t('environments.f.signingKey')} help={t('environments.f.signingKeyHint')}>
                      <PasswordInput value={s.signing_key} autoComplete="new-password" onChange={(e) => setPart(p.id, { signing_key: e.target.value })}
                        placeholder={s.had_key ? t('environments.unchanged') : ''} />
                    </GridField>
                  )}
                </FieldGrid>
                {p.kind === 'server' && (
                  <div style={{ display: 'flex', gap: 22, flexWrap: 'wrap' }}>
                    <Checkbox checked={f.secure} onChange={(v) => setField(p.id, { secure: v })} label={t('environments.f.https')} />
                    <Checkbox checked={s.verify_ssl} onChange={(v) => setPart(p.id, { verify_ssl: v })} label={t('environments.f.verifySsl')} />
                  </div>
                )}
                <Hint style={{ fontFamily: 'var(--font-mono, monospace)' }}>{urlOf(f)}</Hint>
              </div>
            )
          })}
        </Frame>
    )
  }

  if (!data && !error) return <Centered />
  const form = cur && picked ? renderForm() : null
  if (formOnly) return form ?? (error ? <Banner $tone="error">{error}</Banner> : <Centered />)
  return (
    <NavSplit>
      <NavList groups={groups} value={picked && !picked.isNew ? keyOf(picked.app, picked.name) : null}
        onPick={(id) => { const [a, n] = id.split('|'); const ap = appOf(a); const e = ap?.environments.find((x) => x.name === n); if (ap && e) open(ap, e) }}
        empty={t('environments.none')} />
      {!cur || !picked ? (
        <Card style={{ flex: 1, padding: 24, alignSelf: 'stretch' }}>
          {error ? <Banner $tone="error">{error}</Banner> : <Hint>{t('environments.pick')}</Hint>}
        </Card>
      ) : (
        form
      )}
    </NavSplit>
  )
}
