// Settings → App → License: the installation's licence keys, one row each (one key per application sold apart — a
// key that ends switches off only what it covers). Each saved row says what its key is: valid / expired / not valid,
// whose, the applications it covers, until when (GET /api/license ``keys``). A renewal added beside the key it renews
// replaces it at the save (the server keeps the one that ends last). Logic: services/licenseKeys.ts.
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Plus, X } from 'lucide-react'
import { Button, PasswordInput, Tag } from '../../common'
import { colors, fontSize, fonts } from '../../theme'
import type { LicenseInfo } from '../../types/license'
import { endDate, keyState, keysOf, statesFor, withKeys, type LicenseFields } from '../../services/licenseKeys'

const Rows = styled.div`
  display: flex;
  flex-direction: column;
  gap: 8px;
`
const Row = styled.div`
  display: flex;
  align-items: center;
  gap: 6px;
`
const About = styled.div`
  font-size: ${fontSize.sm};
  color: ${colors.text.muted};
  margin: 2px 0 0 2px;
  display: flex;
  gap: 6px;
  align-items: center;
  flex-wrap: wrap;
`

const TONE = { valid: 'green', expired: 'orange', invalid: 'red' } as const

export function LicenseKeys({ value, onChange, info }: {
  value: LicenseFields
  onChange: (v: LicenseFields) => void
  /** the licence in force as the server read it at the last load (null: not known) */
  info: LicenseInfo | null
}) {
  const { t } = useTranslation()
  // the rows, a blank one included while it is being filled (the section itself never holds a blank key)
  const [rows, setRows] = useState<string[]>(() => {
    const k = keysOf(value)
    return k.length ? k : ['']
  })
  const states = statesFor(rows, info)
  const put = (next: string[]) => { setRows(next); onChange(withKeys(value, next)) }
  return (
    <Rows>
      {rows.map((k, i) => {
        const s = states[i]
        return (
          <div key={i}>
            <Row>
              <PasswordInput value={k} onChange={(e) => put(rows.map((r, j) => (j === i ? e.target.value : r)))}
                placeholder="eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9…" style={{ fontFamily: fonts.mono, flex: 1 }} />
              <Button $variant="ghost" $size="sm" type="button" title={t('settings.app.licenseRemove')}
                onClick={() => put(rows.length > 1 ? rows.filter((_, j) => j !== i) : [''])}><X size={13} /></Button>
            </Row>
            {s && (
              <About>
                <Tag $tone={TONE[keyState(s)]} $sans>{t(`settings.app.licenseState.${keyState(s)}`)}</Tag>
                {s.customer && <span>{s.customer}</span>}
                <span>· {s.apps ? s.apps.join(', ') : t('settings.app.licenseAllApps')}</span>
                {s.expires_at ? <span>· {t(keyState(s) === 'expired' ? 'settings.app.licenseEnded' : 'settings.app.licenseUntil', { date: endDate(s.expires_at) })}</span> : null}
                {keyState(s) === 'invalid' && s.error ? <span>· {s.error}</span> : null}
              </About>
            )}
          </div>
        )
      })}
      <div>
        <Button $variant="ghost" $size="sm" type="button" onClick={() => setRows([...rows, ''])} disabled={rows.some((r) => !r.trim())}>
          <Plus size={13} /> {t('settings.app.licenseAdd')}
        </Button>
      </div>
    </Rows>
  )
}
