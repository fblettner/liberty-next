// The applications' environments, set up from one form (sdk.ui.EnvironmentsEditor; GET / PUT / DELETE /admin/environments):
// each application that ships what one of its environments is made of lists the environments set up; the picked one —
// or a new one — shows its parts (its database, the servers it calls) as stages, and the picked part's pool whole, in
// the Pools editor's own form (common/PoolEditor: database, account, schemas, database links, tuning, Test
// connection). A new environment starts as a copy of the first one's pools — their schemas, links, tuning, options —
// without their secrets: what differs is changed (the address, the schema names), the password typed.
// Saving writes the pools (secrets encrypted on the server) and binds them to the application's connectors; removing
// unbinds them (and deletes the pools when asked). Superusers only: the server refuses anyone else.
import { Fragment, useCallback, useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Database, Layers, Plus, Server } from 'lucide-react'
import { api, ApiError } from '../api/client'
import { poolFigures } from '../services/poolUrl'
import type { ConfigSchemas, PoolsDoc } from '../types/config'
import { Banner } from './Banner'
import { HeaderActions } from './HeaderActions'
import { useDirtyGuard } from '../tabs/dirtyGuard'
import { Button } from './Button'
import { FieldGrid, GridField } from './FieldGrid'
import { Input } from './Input'
import { PoolEditor } from './PoolEditor'
import type { FrameworkEnums, JsonSchema } from './SchemaForm'
import { NavList, NavPanel, NavSplit, Panel } from './NavList'
import StageStrip, { type StageView } from './StageStrip'
import { Centered } from './Spinner'
import { Hint } from './Text'
import { useModals } from './Modals'
import { Card } from './Card'

interface EnvPart { id: string; kind: 'database' | 'server'; label: string; help: string; pool: string; main: boolean; account: 'user' | 'token' | 'none'; signing_key: boolean; dialects: string[]; missing: string[] }
interface PoolView { pool: string; url?: string; user?: string | null; has_password?: boolean; has_key?: boolean; verify_ssl?: boolean; missing?: boolean }
interface EnvView { name: string; main_pool: string; parts: Record<string, PoolView> }
interface AppEnvs { app: string; label: string; single?: boolean; parts: EnvPart[]; environments: EnvView[] }
type PoolValue = Record<string, unknown>

/** What a page may open the form on: an application's new environment, its name and its parts' addresses filled in
 *  (nomahub's "Attach": a hub environment's address). */
export interface EnvironmentsPrefill { app: string; name?: string; parts?: Record<string, { url?: string }> }

const keyOf = (app: string, name: string) => `${app}|${name}`

/** *formOnly*: just the form of *prefill*'s environment (a page attaching one in place), no list; *onSaved* is told
 *  the environment saved, *onCancel* that the form is left (its Cancel). The buttons follow the framework's rule: the
 *  editor as a page has Discard / Save in the page header (HeaderActions); the form shown inside another page has
 *  Cancel / Save of its own. */
export function EnvironmentsEditor({ app: only, prefill, formOnly, onSaved, onCancel }: {
  app?: string; prefill?: EnvironmentsPrefill | null; formOnly?: boolean; onSaved?: (app: string, name: string) => void; onCancel?: () => void
}) {
  const { t } = useTranslation()
  const modals = useModals()
  const [data, setData] = useState<AppEnvs[] | null>(null)
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  const [picked, setPicked] = useState<{ app: string; name: string; isNew: boolean } | null>(null)
  const [name, setName] = useState('')
  // each part's pool as edited, whole (its secrets as stored: sent back unchanged, they are kept)
  const [parts, setParts] = useState<Record<string, PoolValue>>({})
  // the pools as saved, the pool schema and the framework's lists — what the Pools editor's form needs
  const [pools, setPools] = useState<Record<string, PoolValue>>({})
  const [schema, setSchema] = useState<JsonSchema | null>(null)
  const [enums, setEnums] = useState<FrameworkEnums | null>(null)
  const [busy, setBusy] = useState(false)
  // what the form held when opened: Discard puts it back, its difference is the unsaved change
  const [opened, setOpened] = useState('')
  // the part shown: one at a time, the others as stages above it
  const [stage, setStage] = useState('')

  const load = useCallback(() => {
    Promise.all([api.get<{ applications: AppEnvs[] }>('/admin/environments'), api.get<PoolsDoc>('/admin/config/pools'), api.get<ConfigSchemas>('/admin/config/schema')])
      .then(([r, pl, sc]) => {
        setPools(pl.pools as Record<string, PoolValue>); setSchema(sc.pool); setEnums(sc.framework_enums)
        setData(r.applications.filter((a) => !only || a.app === only)); setError('')
      })
      .catch((e) => setError(e instanceof ApiError && e.status === 403 ? t('environments.superuser') : String(e instanceof Error ? e.message : e)))
  }, [only, t])
  useEffect(load, [load])

  const appOf = (a: string) => data?.find((x) => x.app === a)
  const open = useCallback((a: AppEnvs, env: EnvView | null, fill?: EnvironmentsPrefill) => {
    const next: Record<string, PoolValue> = {}
    for (const p of a.parts) {
      const own = env?.parts[p.id]?.pool
      // a part set up: its pool as saved; else (a new environment, a part it lacks) the first environment's, without
      // its secrets — the schemas, links, tuning and options kept, the address and the password to change
      const saved = own ? pools[own] : undefined
      const base: PoolValue = JSON.parse(JSON.stringify(saved ?? pools[p.pool] ?? { url: '' }))
      if (!saved) { delete base.password; delete base.signing_key }
      const url = fill?.parts?.[p.id]?.url
      if (url) base.url = url
      next[p.id] = base
    }
    setParts(next)
    setOpened(JSON.stringify([next, fill?.name ?? env?.name ?? '']))
    setName(fill?.name ?? env?.name ?? '')
    setPicked({ app: a.app, name: env?.name ?? '', isNew: !env })
    setStage((a.parts.find((p) => p.main) ?? a.parts[0])?.id ?? '')
    setNote('')
  }, [pools])
  // one environment in all (an application's own database): opened at once
  useEffect(() => {
    if (!data || prefill || picked) return
    if (data.length === 1 && data[0].environments.length === 1) open(data[0], data[0].environments[0])
  }, [data, prefill, picked, open])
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
    after: a.single ? null : <Button $size="sm" $variant="ghost" style={{ alignSelf: 'flex-start', margin: '2px 0 6px' }} onClick={() => open(a, null)} data-env-add={a.app}>
      <Plus size={13} /> {t('environments.add')}
    </Button>,
  })), [data, open, t])

  const cur = picked ? appOf(picked.app) : undefined
  const missing = cur ? cur.parts.filter((p) => parts[p.id] && !String(parts[p.id].url ?? '').trim()).map((p) => p.label) : []
  const nameOk = !picked?.isNew || /^[a-z0-9][a-z0-9_]{0,30}$/.test(name) || (name === '' && !(cur?.environments.length))

  const save = async () => {
    if (!cur || !picked) return
    setBusy(true); setError(''); setNote('')
    try {
      const body = { name: picked.isNew ? name.trim() : picked.name, parts: Object.fromEntries(cur.parts.map((p) => [p.id, { pool: parts[p.id] }])) }
      await api.put(`/admin/environments/${encodeURIComponent(cur.app)}`, body)
      setNote(t('environments.saved'))
      const pl = await api.get<PoolsDoc>('/admin/config/pools')
      setPools(pl.pools as Record<string, PoolValue>)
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

  const dirty = !!picked && (picked.isNew || JSON.stringify([parts, name]) !== opened)
  useDirtyGuard(dirty && !formOnly)
  const discard = () => {
    if (picked?.isNew) { setPicked(null); setNote(''); setError(''); return }      // a new one: dropped
    if (!opened) return
    const [p, n] = JSON.parse(opened)
    setParts(p); setName(n); setNote(''); setError('')
  }

  function renderForm() {
    if (!cur || !picked) return null
    // beside the list: the list's panel; alone (formOnly, inside a page's panel): a panel of its own height
    const Frame = formOnly ? Panel : NavPanel
    return (
        <Frame icon={<Layers size={15} />} wide fill={!formOnly}
          title={picked.isNew ? t('environments.newOf', { app: cur.label }) : `${cur.label} · ${picked.name || t('environments.first')}`}
          badge={<Fragment>
            {!picked.isNew && picked.name && !cur.single && <Button $size="sm" $variant="ghost" disabled={busy} onClick={remove} data-env-remove>{t('environments.remove')}</Button>}
            {formOnly && <Fragment>
              {onCancel && <Button $size="sm" $variant="ghost" disabled={busy} onClick={onCancel}>{t('common.cancel')}</Button>}
              <Button $size="sm" $variant="primary" disabled={busy || !nameOk || missing.length > 0} onClick={save} data-env-save>{t('common.save')}</Button>
            </Fragment>}
          </Fragment>}>
          {!formOnly && (
            <HeaderActions>
              <Button $size="sm" $variant="ghost" disabled={busy || !dirty} onClick={discard}>{t('common.discard')}</Button>
              <Button $size="sm" $variant="primary" disabled={busy || !dirty || !nameOk || missing.length > 0} onClick={save} data-env-save>{t('common.save')}</Button>
            </HeaderActions>
          )}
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
            const f = poolFigures(parts[p.id] ?? {})
            return { id: p.id, tone: p.kind === 'database' ? 'blue' : 'green', icon: p.kind === 'database' ? <Database size={15} /> : <Server size={15} />,
              title: p.label, what: f.where || t('environments.noAddress'), more: f.user || (f.passwordSet ? t('environments.secretSet') : ''),
              warn: !String(parts[p.id]?.url ?? '').trim() }
          })} />}
          {schema && cur.parts.filter((p) => p.id === stage).map((p) => {
            const n = picked.isNew ? name : picked.name
            const pool = n ? `${p.pool}_${n}` : p.pool        // where the server writes it (environments.pool_name)
            return (
              <div key={`${p.id}:${pool}`} style={{ display: 'flex', flexDirection: 'column', gap: 12 }} data-env-part={p.id}>
                <Hint>{p.help} · <code>{pool}</code></Hint>
                {p.missing.length > 0 && <Banner $tone="warning">{t('environments.noConnector', { names: p.missing.join(', ') })}</Banner>}
                <PoolEditor name={pool} value={parts[p.id] ?? { url: '' }} onChange={(v) => setParts((x) => ({ ...x, [p.id]: v }))} schema={schema} enums={enums} />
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
