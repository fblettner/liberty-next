// Administer → Access → a user → Duplicate: a new account holding what makes the security of the original — its
// roles, its data-scope attributes, its superuser flag (POST /admin/access/users/{username}/duplicate). Its name,
// e-mail and password are its own; the dialog says what is copied and what is not.
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Copy } from 'lucide-react'
import { api, ApiError } from '../../../api/client'
import { Banner, Button, Checkbox, Field, Hint, Input, Modal, ModalBody, ModalFooter, Overlay, PasswordInput, SpinnerRing, Tag } from '../../../common'
import { colors, fontSize, radius } from '../../../theme'
import { copiedParts, duplicateBody, type AccessUserLike } from '../../../services/accessUsers'

const Box = styled(Modal)`width: min(560px, 96vw);`
const Header = styled.div`display: flex; align-items: center; gap: 10px; padding: 14px 18px; border-bottom: 1px solid ${colors.border}; flex-shrink: 0; & .title { font-size: ${fontSize.lg}; font-weight: 700; color: ${colors.text.primary}; }`
const Copied = styled.div`
  display: flex; flex-direction: column; gap: 6px; padding: 10px 12px; border-radius: ${radius.md};
  border: 1px solid ${colors.border}; background: ${colors.bg.input}; font-size: ${fontSize.sm}; color: ${colors.text.secondary};
  & .line { display: flex; flex-wrap: wrap; gap: 5px; align-items: center; }
  & .muted { color: ${colors.text.muted}; }
`

export default function DuplicateUser({ source, onDone, onClose }: { source: AccessUserLike; onDone: () => void; onClose: () => void }) {
  const { t } = useTranslation()
  const [username, setUsername] = useState('')
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [mustChange, setMustChange] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const parts = copiedParts(source)

  const save = async () => {
    const out = duplicateBody({ username, fullName, email, password, mustChange })
    if ('error' in out) { setError(out.error === 'username' ? t('settings.access.errUsername') : t('profile.passwordTooShort')); return }
    setBusy(true); setError(null)
    try {
      await api.post(`/admin/access/users/${encodeURIComponent(source.username)}/duplicate`, out.body)
      onDone()
    } catch (e) { setError(e instanceof ApiError ? e.message : String(e)) } finally { setBusy(false) }
  }

  return (
    <Overlay onClick={onClose}>
      <Box onClick={(e) => e.stopPropagation()} data-user-duplicate>
        <Header><Copy size={16} color={colors.blue.main} /><span className="title">{t('settings.access.duplicateOf', { name: source.username })}</span></Header>
        <ModalBody>
          {error && <Banner $tone="error">{error}</Banner>}
          <Copied>
            <span>{t('settings.access.copiedFrom', { name: source.username })}</span>
            <span className="line">
              {t('profile.roles')}:
              {parts.roles.length ? parts.roles.map((r) => <Tag key={r} $tone="blue">{r}</Tag>) : <span className="muted">{t('profile.noRoles')}</span>}
            </span>
            <span className="line">
              {t('settings.access.attributes')}:
              {parts.attributes.length ? parts.attributes.map((a) => <Tag key={a}>{a}</Tag>) : <span className="muted">—</span>}
            </span>
            {parts.superuser && <span className="line"><Tag $tone="orange">{t('profile.superuser')}</Tag></span>}
            <span className="muted">{t('settings.access.notCopied')}</span>
          </Copied>
          <Field label={t('login.username')}>
            <Input value={username} onChange={(e) => setUsername(e.target.value)} placeholder="jdoe" />
          </Field>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
            <Field label={t('profile.fullName')}><Input value={fullName} onChange={(e) => setFullName(e.target.value)} /></Field>
            <Field label={t('profile.email')}><Input value={email} type="email" onChange={(e) => setEmail(e.target.value)} /></Field>
          </div>
          <Field label={`${t('login.password')} (${t('settings.access.optional')})`}>
            <PasswordInput value={password} autoComplete="new-password" onChange={(e) => setPassword(e.target.value)} />
          </Field>
          <Hint>{t('settings.access.noPasswordHint')}</Hint>
          {password && <Checkbox checked={mustChange} onChange={setMustChange} label={t('settings.access.mustChange')} />}
        </ModalBody>
        <ModalFooter>
          <Button $size="sm" $variant="ghost" onClick={onClose}>{t('common.cancel')}</Button>
          <Button $size="sm" $variant="primary" onClick={() => void save()} disabled={busy}>{busy ? <SpinnerRing size={13} thickness={2} /> : t('settings.access.duplicate')}</Button>
        </ModalFooter>
      </Box>
    </Overlay>
  )
}
