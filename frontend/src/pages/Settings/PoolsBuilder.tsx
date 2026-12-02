// Liberty Next → Administer → Pools — the databases the installation connects to (superuser).
//
// A list of the pools on the left, each line saying what it connects to; the picked pool beside it, drawn as
// its stages — the database, the account, the schemas, the database links, the tuning — each card saying what
// it holds. The database's address is typed as what an operator knows (host, port, database or service), the
// SQLAlchemy URL composed from it and still there to edit; a URL the page cannot read part by part is shown
// alone and never rewritten (services/poolUrl.ts, tested). "Test connection" opens one connection with the
// pool as it is on the page, saved or not (POST /admin/config/pools/test). The other settings are the schema's
// own form, one group per stage.
import { useEffect, useMemo, useState } from 'react'
import styled from '@emotion/styled'
import { Save, RefreshCw, Plus, Trash2, Database, Edit3, Undo2, GitBranch } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import { failureOf, targetOf, type SaveFailure, type SaveProblem } from '../../services/saveProblems'
import { Button, Banner, Centered, Card, HeaderActions, NavList, NavPanel, NavSplit, SaveProblems, SpinnerRing, FrameworkEnumsContext, useModals, type FrameworkEnums, type JsonSchema } from '../../common'
import { PoolEditor, type PoolStage } from '../../common/PoolEditor'
import type { ConfigSchemas, PoolsDoc } from '../../types/config'
import { renameKey } from '../../services/keyRename'
import { validateId } from '../../services/idValidator'
import { poolFigures } from '../../services/poolUrl'
import { FindUsagesModal, type FindUsagesTarget } from './FindUsagesModal'
import NewDatabaseModal from './NewDatabaseModal'
import PoolDatabaseModal from './PoolDatabaseModal'
import { postgresPools } from '../../services/newDatabase'
import { colors, fontSize, fonts } from '../../theme'
import { BuilderShell as Shell } from '../../common/builderShell'
import { useDirtyGuard } from '../../tabs/dirtyGuard'

type Pools = Record<string, Record<string, unknown>>

// the picked pool's name as written (the panel's heading is uppercase), its actions wrapping when the panel is narrow
const PoolName = styled.span`font-family: ${fonts.mono}; text-transform: none; letter-spacing: 0;`
const PoolActions = styled.span`display: flex; align-items: center; justify-content: flex-end; gap: 6px; flex-wrap: wrap;`
const Empty = styled.div`color: ${colors.text.muted}; font-size: ${fontSize.sm}; padding: 24px 4px; text-align: center;`

export default function PoolsBuilder() {
  const { t } = useTranslation()
  const modals = useModals()
  const [schema, setSchema] = useState<JsonSchema | null>(null)
  const [enums, setEnums] = useState<FrameworkEnums | null>(null)
  const [pools, setPools] = useState<Pools | null>(null)
  const [original, setOriginal] = useState<string>('')   // JSON of the last-loaded pools, for the dirty check
  const [sel, setSel] = useState<string | null>(null)
  const [usagesTarget, setUsagesTarget] = useState<FindUsagesTarget | null>(null)
  const [error, setError] = useState<string | null>(null)
  // a save the server refused: its problems one by one, each opening the pool it is in
  const [failure, setFailure] = useState<SaveFailure | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [stage, setStage] = useState<PoolStage>('database')
  const [newDatabase, setNewDatabase] = useState(false)
  const [poolDatabase, setPoolDatabase] = useState<string | null>(null)   // a saved pool whose database is created

  const load = () => {
    setError(null); setStatus(null)
    Promise.all([api.get<ConfigSchemas>('/admin/config/schema'), api.get<PoolsDoc>('/admin/config/pools')])
      .then(([s, d]) => {
        setSchema(s.pool); setEnums(s.framework_enums); setPools(d.pools); setOriginal(JSON.stringify(d.pools))
        setSel((cur) => (cur && d.pools[cur] ? cur : Object.keys(d.pools)[0] ?? null))
      })
      .catch((e) => setError(e instanceof ApiError ? (e.status === 403 ? t('settings.superuserRequired') : e.message) : String(e)))
  }
  useEffect(load, [t])

  const dirty = useMemo(() => pools != null && JSON.stringify(pools) !== original, [pools, original])
  useDirtyGuard(dirty)          // the shell asks before a closed tab or a reload loses these edits

  const update = (name: string, v: Record<string, unknown>) => {
    setPools((p) => ({ ...(p ?? {}), [name]: v }))
    setStatus(null)
  }
  const addPool = async () => {
    const existing = pools ? Object.keys(pools) : []
    const name = (await modals.prompt({
      title: t('settings.pools.add'),
      message: t('settings.pools.namePrompt'),
      placeholder: t('settings.pools.namePlaceholder'),
      validate: (v) => validateId({ kind: 'pool', proposed: v, existing, mode: 'add' }),
    }))?.trim()
    if (!name) return
    if (pools && name in pools) { setSel(name); return }
    setPools((p) => ({ ...(p ?? {}), [name]: { url: '' } }))
    setSel(name); setStatus(null)
  }
  // Delete persists immediately (write + reload), not as a pending edit a discard/reload would
  // silently drop — same fix as the dictionary delete. Commits the current doc minus the pool;
  // a failure surfaces inline instead of the pool quietly reappearing.
  const removePool = async (name: string) => {
    const ok = await modals.confirm({
      title: t('settings.pools.delete'),
      message: t('settings.pools.confirmDelete', { name }),
      variant: 'danger',
      confirmLabel: t('common.delete'),
    })
    if (!ok) return
    const next = { ...(pools ?? {}) }; delete next[name]
    setBusy(true); setError(null); setStatus(null)
    try {
      await api.put<{ saved: boolean }>('/admin/config/pools', { pools: next })
      const r = await api.post<{ pools: string[] }>('/admin/reload')
      setSel((s) => (s === name ? null : s))
      setStatus(t('settings.pools.saved', { pools: r.pools.join(', ') || `(${t('common.none')})` }))
      load()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally { setBusy(false) }
  }
  // Discard local edits — revert to the last-loaded state (client-side, no network).
  const discard = () => {
    if (!original) return
    const orig = JSON.parse(original) as Pools
    setPools(orig)
    setSel((s) => (s && orig[s] ? s : Object.keys(orig)[0] ?? null))
    setStatus(null); setError(null); setFailure(null)
  }
  // Rename the selected pool's dict key. Order-preserving (the renamed item stays in place in the
  // left nav). Validation: non-empty, not colliding with another existing pool — handled by the
  // modal's ``validate`` callback so errors render under the input instead of as separate alerts.
  // Cross-file refs (`[connectors.<X>] pool = "<old>"` in connectors.toml) are **not** auto-updated
  // — that's a separate file, owned by a different PUT endpoint; doing a multi-document write
  // here would need partial-failure handling. A hint at the bottom of the builder reminds.
  const renamePool = async (oldName: string) => {
    if (!pools) return
    const existing = Object.keys(pools).filter((k) => k !== oldName)
    const next = (await modals.prompt({
      title: t('settings.rename.button'),
      message: t('settings.pools.renamePrompt', { name: oldName }),
      defaultValue: oldName,
      submitLabel: t('settings.rename.button'),
      validate: (v) => validateId({ kind: 'pool', proposed: v, existing, mode: 'rename', currentName: oldName }),
    }))?.trim()
    if (!next || next === oldName) return
    setPools((p) => renameKey(p ?? {}, oldName, next))
    setSel(next); setStatus(null)
  }

  async function save() {
    if (!pools) return
    setBusy(true); setError(null); setStatus(null); setFailure(null)
    try {
      await api.put<{ saved: boolean }>('/admin/config/pools', { pools })
      const r = await api.post<{ pools: string[] }>('/admin/reload')
      setStatus(t('settings.pools.saved', { pools: r.pools.join(', ') || `(${t('common.none')})` }))
      load()  // re-fetch the normalised file (defaults dropped) so the form reflects what's on disk
    } catch (e) {
      setFailure(failureOf(e))
    } finally { setBusy(false) }
  }
  // "Open" on a problem of a refused save: the pool it is in.
  const problemOpener = (p: SaveProblem): (() => void) | null => {
    const id = targetOf('pools', p.path)?.id
    return id && pools?.[id] && id !== sel ? () => setSel(id) : null
  }

  if (error && !pools) return <Banner $tone="error">{error}</Banner>
  if (!pools || !schema) return <Centered />
  const names = Object.keys(pools).sort((a, b) => a.localeCompare(b))
  const pool = sel ? pools[sel] : undefined
  // "Create its database": a PostgreSQL pool as it is saved (the server reads its account and password from the file)
  const saved: Pools = JSON.parse(original || '{}')
  const savedPostgres = postgresPools(saved)
  const canCreateIts = !!sel && savedPostgres.includes(sel)
  const unsavedSel = !!sel && JSON.stringify(saved[sel]) !== JSON.stringify(pools[sel])




  return (
    <FrameworkEnumsContext.Provider value={enums}>
    <Shell>
      {/* Add / Discard / Save are in the page header, before Reload config */}
      <HeaderActions>
        {dirty && <span style={{ color: colors.text.muted, fontSize: fontSize.sm }}>{t('settings.unsaved')}</span>}
        <Button $variant="ghost" $size="sm" onClick={addPool} disabled={busy}>
          <Plus size={13} /> {t('settings.pools.add')}
        </Button>
        <Button $variant="ghost" $size="sm" onClick={() => setNewDatabase(true)} disabled={busy || !pools} data-new-database-open>
          <Database size={13} /> {t('settings.pools.newDatabase.button')}
        </Button>
        <Button $variant="ghost" $size="sm" onClick={discard} disabled={busy || !dirty}>
          <Undo2 size={13} /> {t('common.discard')}
        </Button>
        <Button $variant="primary" $size="sm" onClick={save} disabled={busy || !dirty}>
          {busy ? <SpinnerRing size={13} thickness={2} /> : <Save size={13} />} {t('common.save')}
        </Button>
      </HeaderActions>
      {newDatabase && pools && (
        <NewDatabaseModal adminPools={postgresPools(JSON.parse(original || '{}'))} existing={Object.keys(pools)}
          onCreated={({ name, pool }) => { setPools((p) => ({ ...(p ?? {}), [name]: pool })); setSel(name); setStatus(null) }}
          onClose={() => setNewDatabase(false)} />
      )}
      {status && <Banner $tone="ok">{status}</Banner>}
      {error && <Banner $tone="error">{error}</Banner>}
      <SaveProblems failure={failure} opener={problemOpener} />
      <NavSplit>
        <NavList value={sel} onPick={(n) => { setSel(n); setStatus(null) }} empty={t('settings.pools.empty')}
          groups={[{ id: 'pools', title: t('settings.tabs.pools'), items: names.map((n) => {
            const f = poolFigures(pools[n])
            return { id: n, title: n, mono: true, icon: <Database size={14} />, sub: f.where ? `${f.dialect} · ${f.where}` : t('settings.pools.noUrl'), data: { 'data-pool': n } }
          }) }]} />
        {sel && pool ? (
          <NavPanel icon={<Database size={14} />} title={<PoolName>{sel}</PoolName>} badge={
            <PoolActions>
              {canCreateIts && (
                <Button $variant="ghost" $size="sm" onClick={() => setPoolDatabase(sel)} disabled={busy || unsavedSel}
                  title={unsavedSel ? t('settings.pools.poolDatabase.saveFirst') : t('settings.pools.poolDatabase.hint')} data-pool-database-open>
                  <Database size={13} /> {t('settings.pools.poolDatabase.button')}
                </Button>
              )}
              <Button $variant="ghost" $size="sm" onClick={() => setUsagesTarget({ kind: 'pool', name: sel, label: `pool ${sel}` })} disabled={busy}>
                <GitBranch size={13} /> {t('findUsages.button')}
              </Button>
              <Button $variant="ghost" $size="sm" onClick={() => renamePool(sel)} disabled={busy}>
                <Edit3 size={13} /> {t('settings.rename.button')}
              </Button>
              <Button $variant="ghost" $size="sm" onClick={load} disabled={busy} title={t('settings.pools.reloadFromDisk')}>
                <RefreshCw size={13} /> {t('settings.pools.reloadFromDisk')}
              </Button>
              <Button $variant="danger" $size="sm" onClick={() => removePool(sel)} disabled={busy} title={t('settings.pools.deleteOne', { name: sel })}>
                <Trash2 size={13} /> {t('common.delete')}
              </Button>
            </PoolActions>
          }>
            <PoolEditor key={sel} name={sel} value={pool} onChange={(v) => update(sel, v)} schema={schema} enums={enums} stage={stage} onStage={setStage} />
          </NavPanel>
        ) : (
          <Card style={{ flex: 1 }}><Empty>{names.length ? t('settings.pools.pickOne') : t('settings.pools.empty')}</Empty></Card>
        )}
      </NavSplit>
      {usagesTarget && <FindUsagesModal target={usagesTarget} onClose={() => setUsagesTarget(null)} />}
      {poolDatabase && (
        <PoolDatabaseModal pool={poolDatabase} url={String(saved[poolDatabase]?.url ?? '')} adminPools={savedPostgres.filter((p) => p !== poolDatabase)}
          onClose={() => setPoolDatabase(null)} />
      )}
    </Shell>
    </FrameworkEnumsContext.Provider>
  )
}
