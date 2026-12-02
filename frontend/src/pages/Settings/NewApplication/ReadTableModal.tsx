// New application → Tables → "From the database…": a table of the picked pool (its schema, then the table — the
// Interfaces' own picker), read as a declaration (POST /admin/config/tables/read on the pool: the application's
// connector is not there yet) and added as a table the application reads, kept as the database has it.
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../../api/client'
import { Banner, Button, FieldGrid, GridField, Modal, ModalBody, ModalFooter, ModalHeader, Overlay, SpinnerRing } from '../../../common'
import TablePicker from '../../Liberty/TablePicker'
import { columnsFromRead, humanize } from '../../../services/newApplication'
import { splitTable } from '../../../services/interfaces'
import type { ColumnDef } from '../../../services/tableStructure'
import type { AppTable } from '../../../types/newApplication'

const Cell = ({ label, children }: { label: string; children: ReactNode }) => <GridField label={label}>{children}</GridField>

export default function ReadTableModal({ pool, taken, onRead, onClose }: {
  pool: string; taken: string[]; onRead: (t: Omit<AppTable, 'id'>) => void; onClose: () => void
}) {
  const { t } = useTranslation()
  const [value, setValue] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { schema, name } = splitTable(value)
  const twice = !!name && taken.includes(name.toLowerCase())

  const read = async () => {
    setBusy(true); setError(null)
    try {
      const r = await api.post<{ columns: ColumnDef[] }>('/admin/config/tables/read', { pool, name, ...(schema ? { schema } : {}) })
      onRead({ name, label: humanize(name), l: {}, source: 'database', schema: schema || null, columns: columnsFromRead(r) })
    } catch (e) { setError(e instanceof ApiError ? e.message : String(e)) } finally { setBusy(false) }
  }

  return (
    <Overlay>
      <Modal onClick={(e) => e.stopPropagation()} style={{ width: 'min(680px, 94vw)' }} data-new-app-read>
        <ModalHeader>{t('newApp.tables.fromDatabaseTitle', { pool })}</ModalHeader>
        <ModalBody style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <FieldGrid><TablePicker pool={pool} value={value} onChange={setValue} Field={Cell} /></FieldGrid>
          {twice && <Banner $tone="warning">{t('newApp.problem.nameTaken')}</Banner>}
          {error && <Banner $tone="error">{error}</Banner>}
        </ModalBody>
        <ModalFooter>
          <Button $size="sm" $variant="ghost" onClick={onClose}>{t('common.cancel')}</Button>
          <Button $size="sm" $variant="primary" disabled={busy || !name || twice} onClick={() => void read()}>
            {busy && <SpinnerRing size={13} thickness={2} />} {t('newApp.tables.readButton')}
          </Button>
        </ModalFooter>
      </Modal>
    </Overlay>
  )
}
