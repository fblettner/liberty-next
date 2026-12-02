// Liberty Next → Administer → Pools → "New database…": the account and the database an application will own,
// created on the PostgreSQL server of an admin pool — and a read-only account when one is wanted
// (POST /admin/config/pools/create-database, liberty/connectors/provision.py). What was done is said step by step;
// the pool that reaches the new database is then added to the page, to be saved (and tested) like any pool.
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import {
  Banner, Button, Checkbox, Field, Input, Modal, ModalBody, ModalFooter, ModalHeader, Overlay, SearchSelect, type SearchSelectOption,
} from '../../common'
import { databaseNameProblem, newPassword } from '../../services/newDatabase'

export interface CreatedPool { name: string; pool: Record<string, unknown> }

export function NewDatabaseModal({ adminPools, existing, onCreated, onClose }: {
  /** the PostgreSQL pools a database can be created through (the first one, `default` when there is one, picked) */
  adminPools: string[]
  /** the pools already there: the new one must not take one of their names */
  existing: string[]
  onCreated: (created: CreatedPool) => void
  onClose: () => void
}) {
  const { t } = useTranslation()
  const [admin, setAdmin] = useState(adminPools.includes('default') ? 'default' : adminPools[0] ?? '')
  const [database, setDatabase] = useState('')
  const [owner, setOwner] = useState('')
  const [password, setPassword] = useState(() => newPassword())
  const [withReader, setWithReader] = useState(false)
  const [reader, setReader] = useState('')
  const [readerPassword, setReaderPassword] = useState(() => newPassword())
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [steps, setSteps] = useState<string[] | null>(null)
  const account = owner.trim() || database.trim()
  const problem = databaseNameProblem(database, existing) ?? (owner.trim() ? databaseNameProblem(owner, []) : null)
    ?? (withReader ? databaseNameProblem(reader || `${database}_read`, []) : null)
  const options: SearchSelectOption[] = adminPools.map((p) => ({ value: p, label: p, mono: p }))

  const create = async () => {
    setBusy(true); setError(null)
    try {
      const r = await api.post<{ steps: string[]; pool: Record<string, unknown> }>('/admin/config/pools/create-database', {
        admin_pool: admin, database: database.trim(), owner: account, password,
        ...(withReader ? { readonly: (reader.trim() || `${database.trim()}_read`), readonly_password: readerPassword } : {}),
      })
      setSteps(r.steps)
      onCreated({ name: database.trim(), pool: r.pool })
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally { setBusy(false) }
  }

  return (
    <Overlay>
      <Modal onClick={(e) => e.stopPropagation()} style={{ width: 'min(560px, 94vw)' }} data-new-database>
        <ModalHeader>{t('settings.pools.newDatabase.title')}</ModalHeader>
        <ModalBody style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {adminPools.length === 0 ? <Banner $tone="info">{t('settings.pools.newDatabase.noAdmin')}</Banner> : steps ? (
            <Banner $tone="ok" data-new-database-done>
              <div>{t('settings.pools.newDatabase.done', { name: database.trim() })}</div>
              <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>{steps.map((s) => <li key={s}>{s}</li>)}</ul>
            </Banner>
          ) : (
            <>
              <div>{t('settings.pools.newDatabase.intro')}</div>
              <Field label={t('settings.pools.newDatabase.admin')}><SearchSelect value={admin} onChange={setAdmin} options={options} /></Field>
              <Field label={t('settings.pools.newDatabase.database')}>
                <Input value={database} onChange={(e) => setDatabase(e.target.value.toLowerCase())} placeholder="myapp" data-new-database-name />
              </Field>
              <Field label={t('settings.pools.newDatabase.owner')}>
                <Input value={owner} onChange={(e) => setOwner(e.target.value.toLowerCase())} placeholder={database || 'myapp'} />
              </Field>
              <Field label={t('settings.pools.newDatabase.password')}><Input value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
              <Checkbox checked={withReader} onChange={setWithReader} label={t('settings.pools.newDatabase.reader')} />
              {withReader && (
                <>
                  <Field label={t('settings.pools.newDatabase.readerName')}>
                    <Input value={reader} onChange={(e) => setReader(e.target.value.toLowerCase())} placeholder={`${database || 'myapp'}_read`} />
                  </Field>
                  <Field label={t('settings.pools.newDatabase.password')}><Input value={readerPassword} onChange={(e) => setReaderPassword(e.target.value)} /></Field>
                </>
              )}
              {/* a pool of that name exists: its own "Create its database…" makes the database it names */}
              {database && problem && <Banner $tone="warning">{t(problem === 'settings.pools.newDatabase.taken' ? 'settings.pools.newDatabase.takenUseIts' : problem)}</Banner>}
            </>
          )}
          {error && <Banner $tone="error">{error}</Banner>}
        </ModalBody>
        <ModalFooter>
          <Button $size="sm" $variant="ghost" onClick={onClose}>{steps ? t('common.close') : t('common.cancel')}</Button>
          {!steps && (
            <Button $size="sm" $variant="primary" disabled={busy || !admin || !database || !!problem || !password} onClick={() => void create()} data-new-database-create>
              {t('settings.pools.newDatabase.create')}
            </Button>
          )}
        </ModalFooter>
      </Modal>
    </Overlay>
  )
}

export default NewDatabaseModal
