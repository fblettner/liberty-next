// New application → 2 · Database: where its data lives — a new PostgreSQL database created on the server of an admin
// pool (its account, and a read-only one when wanted: POST /admin/config/pools/create-database), a pool that exists (its
// database created when missing: POST /admin/config/pools/{pool}/create-database), or another database (Oracle, SQL
// Server, Db2…: a new pool, edited with the Pools page's own editor and its Test connection).
import { useTranslation } from 'react-i18next'
import { Checkbox, FieldGrid, GridField, Input, PickCards, PoolEditor, SearchSelect, type FrameworkEnums, type JsonSchema } from '../../../common'
import { ownerOf, readerOf } from '../../../services/newApplication'
import { poolFigures } from '../../../services/poolUrl'
import type { AppDatabase, DatabaseMode, DraftProblem, KnownNames, NewAppDraft } from '../../../types/newApplication'
import { fonts } from '../../../theme'
import { problemText } from './problems'
import ProblemLines from './ProblemLines'

export default function DatabaseStage({ draft, update, known, pools, schema, enums, problems }: {
  draft: NewAppDraft; update: (fn: (d: NewAppDraft) => NewAppDraft) => void; known: KnownNames
  pools: Record<string, Record<string, unknown>>; schema: JsonSchema; enums: FrameworkEnums; problems: DraftProblem[]
}) {
  const { t } = useTranslation()
  const db = draft.database
  const set = (patch: Partial<AppDatabase>) => update((d) => ({ ...d, database: { ...d.database, ...patch } }))
  const said = problems.filter((p) => p.stage === 'database').map((p) => problemText(t, p))
  const adminOptions = known.postgres.map((p) => ({ value: p, label: poolFigures(pools[p] ?? {}).where || p, mono: p }))
  const poolOptions = known.pools.map((p) => {
    const f = poolFigures(pools[p] ?? {})
    return { value: p, label: f.where ? `${f.dialect} · ${f.where}` : p, mono: p }
  }).sort((a, b) => a.value.localeCompare(b.value))
  const isPostgres = db.mode === 'existing' && known.postgres.includes(db.pool)
  const mono = { fontFamily: fonts.mono }

  const reader = (
    <>
      <GridField label={t('newApp.db.reader')}>
        <Checkbox checked={db.reader} onChange={(v) => set({ reader: v })} label={readerOf(db)} />
      </GridField>
      {db.reader && (
        <>
          <GridField label={t('newApp.db.readerName')}><Input value={db.readerName} style={mono} placeholder={readerOf(db)} onChange={(e) => set({ readerName: e.target.value.toLowerCase() })} /></GridField>
          <GridField label={t('newApp.db.readerPassword')}><Input value={db.readerPassword} style={mono} onChange={(e) => set({ readerPassword: e.target.value })} /></GridField>
        </>
      )}
    </>
  )

  return (
    <>
      <PickCards value={db.mode} onPick={(id) => set({ mode: id as DatabaseMode })} min="260px" items={[
        { id: 'new', title: t('newApp.db.new'), sub: t('newApp.db.newSub') },
        { id: 'existing', title: t('newApp.db.existing'), sub: t('newApp.db.existingSub') },
        { id: 'other', title: t('newApp.db.other'), sub: t('newApp.db.otherSub') },
      ]} />
      {db.mode === 'new' && (
        <FieldGrid>
          <GridField label={t('newApp.db.admin')} help={known.postgres.length ? undefined : t('settings.pools.newDatabase.noAdmin')}>
            <SearchSelect value={db.adminPool} onChange={(v) => set({ adminPool: v })} options={adminOptions} />
          </GridField>
          <GridField label={t('newApp.db.database')}><Input value={db.database} style={mono} data-new-app-database onChange={(e) => set({ database: e.target.value.toLowerCase() })} /></GridField>
          <GridField label={t('newApp.db.account')}><Input value={db.owner} style={mono} placeholder={ownerOf(db)} onChange={(e) => set({ owner: e.target.value.toLowerCase() })} /></GridField>
          <GridField label={t('newApp.db.password')}><Input value={db.password} style={mono} onChange={(e) => set({ password: e.target.value })} /></GridField>
          {reader}
        </FieldGrid>
      )}
      {db.mode === 'existing' && (
        <FieldGrid>
          <GridField label={t('newApp.db.pool')}>
            <SearchSelect value={db.pool} onChange={(v) => set({ pool: v, createMissing: false })} options={poolOptions} placeholder={t('common.pick')} />
          </GridField>
          {isPostgres && (
            <GridField label={t('newApp.db.createMissing')} help={t('newApp.db.createMissingHelp')}>
              <Checkbox checked={db.createMissing} onChange={(v) => set({ createMissing: v })} label={t('newApp.db.createMissingBox')} />
            </GridField>
          )}
          {isPostgres && db.createMissing && (
            <>
              <GridField label={t('newApp.db.admin')}><SearchSelect value={db.adminPool} onChange={(v) => set({ adminPool: v })} options={adminOptions.filter((o) => o.value !== db.pool)} /></GridField>
              {reader}
            </>
          )}
        </FieldGrid>
      )}
      {db.mode === 'other' && (
        <>
          <FieldGrid>
            <GridField label={t('newApp.db.poolName')}><Input value={db.poolName} style={mono} onChange={(e) => set({ poolName: e.target.value.toLowerCase() })} /></GridField>
          </FieldGrid>
          <PoolEditor name={db.poolName || draft.app || 'pool'} value={db.poolConfig} onChange={(v) => set({ poolConfig: v })} schema={schema} enums={enums} />
        </>
      )}
      {said.length > 0 && (draft.app || db.database || db.pool || db.poolName) ? <ProblemLines lines={said} /> : null}
    </>
  )
}
