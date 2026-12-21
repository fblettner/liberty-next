// Liberty Next → Applications → Upgrade all: every installed application a newer package is kept for in the library, from →
// to, upgraded one after the other by the framework's job liberty-app-upgrade-all (what an application requires
// first; each checked, imported as an upgrade, its migrations run; the run's log — Nomaflow → Runs — says each step).
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { ArrowUpCircle } from 'lucide-react'
import { Button, Checkbox, Modal, ModalBody, ModalFooter, ModalHeader, Overlay, Tag } from '../../../common'
import { colors, fontSize, fonts } from '../../../theme'
import type { LibraryEntry } from '../../../services/applications'
import { useUpgradeAll } from '../OverviewApps'

const Body = styled.div`
  display: flex;
  flex-direction: column;
  gap: 10px;
  .lead { color: ${colors.text.secondary}; font-size: ${fontSize.sm}; line-height: 1.5; }
  .hint { color: ${colors.text.muted}; font-size: ${fontSize.sm}; }
`
const Rows = styled.div`
  display: flex;
  flex-direction: column;
  & > div { display: flex; align-items: center; gap: 10px; padding: 6px 0; border-bottom: 1px solid ${colors.border}; font-size: ${fontSize.sm}; }
  .app { font-family: ${fonts.mono}; font-weight: 600; min-width: 120px; }
  .v { color: ${colors.text.secondary}; font-variant-numeric: tabular-nums; }
`

export default function UpgradeAllModal({ upgrades, onClose }: { upgrades: LibraryEntry[]; onClose: () => void }) {
  const { t } = useTranslation()
  const [trusted, setTrusted] = useState(false)
  const upgradeAll = useUpgradeAll()
  return (
    <Overlay>
      <Modal onClick={(e) => e.stopPropagation()} style={{ width: 'min(560px, 96vw)' }} data-upgrade-all>
        <ModalHeader><ArrowUpCircle size={16} /> {t('appPackage.upgradeAllTitle', { count: upgrades.length })}</ModalHeader>
        <ModalBody>
          <Body>
            <div className="lead">{t('appPackage.upgradeAllLead')}</div>
            <Rows>
              {upgrades.map((u) => (
                <div key={u.file}>
                  <span className="app">{u.label || u.app}</span>
                  <span className="v">{u.installed_version ?? '?'} → {u.version}</span>
                  {u.covered === false && <Tag $tone="orange" $sans>{t('appStore.notInLicence')}</Tag>}
                </div>
              ))}
            </Rows>
            <Checkbox label={t('appPackage.upgradeAllTrust')} checked={trusted} onChange={setTrusted} />
            <div className="hint">{t('appPackage.upgradeAllTrustHint')}</div>
          </Body>
        </ModalBody>
        <ModalFooter>
          <Button $size="sm" $variant="ghost" onClick={onClose}>{t('common.cancel')}</Button>
          <Button $size="sm" $variant="primary" data-upgrade-all-go
            onClick={() => { onClose(); void upgradeAll(trusted) }}>
            {t('appPackage.upgradeAllGo', { count: upgrades.length })}
          </Button>
        </ModalFooter>
      </Modal>
    </Overlay>
  )
}
