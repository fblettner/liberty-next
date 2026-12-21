// Liberty Next → Applications → Start in VS Code: a workspace to build a NEW application outside this installation — a working
// starter application (a table, a screen, a menu with a page, a Python function, a role), the kit for Claude Code
// (CLAUDE.md, skills), the page contract's types and a README (GET /admin/application-workspace). Nothing is written
// here: the application comes back as a package (Import an application, or a package source).
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Code2 } from 'lucide-react'
import { apiDownload, ApiError } from '../../../api/client'
import { Banner, Button, Input, Modal, ModalBody, ModalFooter, ModalHeader, Overlay } from '../../../common'
import { colors, fontSize, fonts } from '../../../theme'
import { workspaceName } from '../../../services/applications'

const Body = styled.div`
  display: flex;
  flex-direction: column;
  gap: 10px;
  .lead { color: ${colors.text.secondary}; font-size: ${fontSize.sm}; line-height: 1.5; }
  label { display: flex; flex-direction: column; gap: 4px; font-size: ${fontSize.sm}; color: ${colors.text.muted}; }
  ol { margin: 0; padding-left: 18px; color: ${colors.text.secondary}; font-size: ${fontSize.sm}; line-height: 1.6; }
  code { font-family: ${fonts.mono}; }
`

export default function NewWorkspaceModal({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const [app, setApp] = useState('')
  const [label, setLabel] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const name = workspaceName(app)

  const download = async () => {
    setBusy(true); setError(null)
    try {
      const q = new URLSearchParams({ app: name.app, label: label.trim() })
      await apiDownload(`/admin/application-workspace?${q.toString()}`, `${name.app}-workspace.zip`)
      onClose()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally { setBusy(false) }
  }

  return (
    <Overlay>
      <Modal onClick={(e) => e.stopPropagation()} style={{ width: 'min(600px, 96vw)' }} data-new-workspace>
        <ModalHeader><Code2 size={16} /> {t('appPackage.workspaceTitle')}</ModalHeader>
        <ModalBody>
          <Body>
            <div className="lead">{t('appPackage.workspaceLead')}</div>
            <label>{t('appPackage.workspaceApp')}
              <Input value={app} onChange={(e) => setApp(e.target.value)} placeholder="shop" style={{ fontFamily: fonts.mono }} autoFocus />
            </label>
            {app && !name.ok && <Banner $tone="warning">{t('appPackage.workspaceBadName')}</Banner>}
            <label>{t('appPackage.workspaceLabel')}
              <Input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Shop" />
            </label>
            <ol>
              <li>{t('appPackage.workspaceStep1')}</li>
              <li>{t('appPackage.workspaceStep2')}</li>
              <li>{t('appPackage.workspaceStep3')}</li>
            </ol>
            {error && <Banner $tone="error">{error}</Banner>}
          </Body>
        </ModalBody>
        <ModalFooter>
          <Button $size="sm" $variant="ghost" onClick={onClose}>{t('common.cancel')}</Button>
          <Button $size="sm" $variant="primary" disabled={!name.ok || busy} onClick={() => void download()} data-new-workspace-go>
            {t('appPackage.workspaceDownload')}
          </Button>
        </ModalFooter>
      </Modal>
    </Overlay>
  )
}
