// Liberty Next → Administer → Pools → a saved PostgreSQL pool → "Create its database…": the database and the account the
// pool's URL names, with the password the pool holds, created on the server of an admin pool (the same server) — and a
// read-only account when one is wanted (POST /admin/config/pools/{pool}/create-database). What exists is kept and said;
// the pool itself is not changed.
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import { Banner, Button, Checkbox, Field, Input, Modal, ModalBody, ModalFooter, ModalHeader, Overlay, SearchSelect } from '../../common'
import { databaseNameProblem, newPassword } from '../../services/newDatabase'
import { urlParts } from '../../services/poolUrl'

export default function PoolDatabaseModal({ pool, url, adminPools, onClose }: {
  /** the saved pool whose database is created, and its URL (what it names) */
  pool: string; url: string
  /** the PostgreSQL pools it can be created through (the pool itself left out) */
  adminPools: string[]
  onClose: () => void
}) {
  const { t } = useTranslation()
  const parts = urlParts(url)
  const database = parts?.database ?? ''
  const [admin, setAdmin] = useState(adminPools.includes('default') ? 'default' : adminPools[0] ?? '')
  const [withReader, setWithReader] = useState(false)
  const [reader, setReader] = useState('')
  const [readerPassword, setReaderPassword] = useState(() => newPassword())
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [steps, setSteps] = useState<string[] | null>(null)
  const readerName = reader.trim() || `${database}_read`
  const problem = withReader ? databaseNameProblem(readerName, []) : null

  const create = async () => {
    setBusy(true); setError(null)
    try {
      const r = await api.post<{ steps: string[] }>(`/admin/config/pools/${encodeURIComponent(pool)}/create-database`, {
        admin_pool: admin, ...(withReader ? { readonly: readerName, readonly_password: readerPassword } : {}),
      })
      setSteps(r.steps)
    } catch (e) { setError(e instanceof ApiError ? e.message : String(e)) } finally { setBusy(false) }
  }

  return (
    <Overlay>
      <Modal onClick={(e) => e.stopPropagation()} style={{ width: 'min(560px, 94vw)' }} data-pool-database>
        <ModalHeader>{t('settings.pools.poolDatabase.title', { pool })}</ModalHeader>
        <ModalBody style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {adminPools.length === 0 ? <Banner $tone="info">{t('settings.pools.newDatabase.noAdmin')}</Banner> : steps ? (
            <Banner $tone="ok" data-pool-database-done>
              <div>{t('settings.pools.poolDatabase.done', { name: database })}</div>
              <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>{steps.map((s) => <li key={s}>{s}</li>)}</ul>
            </Banner>
          ) : (
            <>
              <div>{t('settings.pools.poolDatabase.intro', { database: database || '?', account: parts?.user || '?' })}</div>
              <Field label={t('settings.pools.newDatabase.admin')}>
                <SearchSelect value={admin} onChange={setAdmin} options={adminPools.map((p) => ({ value: p, label: p, mono: p }))} />
              </Field>
              <Checkbox checked={withReader} onChange={setWithReader} label={t('settings.pools.newDatabase.reader')} />
              {withReader && (
                <>
                  <Field label={t('settings.pools.newDatabase.readerName')}>
                    <Input value={reader} onChange={(e) => setReader(e.target.value.toLowerCase())} placeholder={`${database || 'myapp'}_read`} />
                  </Field>
                  <Field label={t('settings.pools.newDatabase.password')}><Input value={readerPassword} onChange={(e) => setReaderPassword(e.target.value)} /></Field>
                  {problem && <Banner $tone="warning">{t(problem)}</Banner>}
                </>
              )}
            </>
          )}
          {error && <Banner $tone="error">{error}</Banner>}
        </ModalBody>
        <ModalFooter>
          <Button $size="sm" $variant="ghost" onClick={onClose}>{steps ? t('common.close') : t('common.cancel')}</Button>
          {!steps && adminPools.length > 0 && (
            <Button $size="sm" $variant="primary" disabled={busy || !admin || !database || !!problem} onClick={() => void create()} data-pool-database-create>
              {t('settings.pools.newDatabase.create')}
            </Button>
          )}
        </ModalFooter>
      </Modal>
    </Overlay>
  )
}
