// User profile + preferences — opened from the utility pill's username button. Two tabs:
//   • Profile  — avatar + name + role chip; username (read-only), full name + email (editable
//                for local accounts), role, settings access. Save → PATCH /auth/profile.
//   • Security — change password (current / new / confirm). Save → POST /auth/change-password.
//   • Access tokens — for who holds `mcp:use`: a personal access token for an external client
//                (Claude, through the /mcp endpoint); for who holds `token:api`: one for another system
//                calling /api (never as a superuser). POST /auth/tokens; shown once.
// OIDC accounts are read-only here (their profile + password live at the identity provider).
// Reads the *live* record from GET /auth/profile so edits show immediately (the JWT claims only
// refresh on next login).
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { User, Shield, KeyRound, Copy, Download, X } from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { api, apiDownload, ApiError, resolveApiPath } from '../api/client'
import { can } from '../services/permissions'
import { Overlay, Modal, ModalBody, ModalFooter, Button, Tag, FieldLabel, Input, PasswordInput, Banner } from '../common'
import { Segmented, Segment } from '../common/Segmented'
import { colors, fontSize, fonts, radius } from '../theme'
import { attributeToText, describeScope, type ScopeRule, type RuleWords } from '../pages/Settings/Access/scopeRules'

interface Profile {
  username: string
  full_name: string | null
  email: string | null
  roles: string[]
  is_superuser: boolean
  settings_access: boolean
  provider: string
  attributes?: Record<string, string | string[]> | null
  /** The resolved data scope: groups OR together, rules AND within; null = every row. */
  scope?: ScopeRule[][] | null
}

const Box = styled(Modal)`
  width: 520px;
  max-width: 95vw;
`
const Header = styled.div`
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 18px 20px;
  border-bottom: 1px solid ${colors.border};
  flex-shrink: 0;
`
const Avatar = styled.div`
  width: 56px; height: 56px; flex-shrink: 0;
  border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  background: ${colors.blue.bg};
  border: 2px solid ${colors.blue.border};
  color: ${colors.blue.main};
  font-size: ${fontSize['2xl']}; font-weight: 700; font-family: ${fonts.sans};
`
const HeadText = styled.div`
  display: flex; align-items: center; gap: 10px; min-width: 0; flex: 1;
  & .name { font-size: ${fontSize.xl}; font-weight: 700; color: ${colors.text.primary}; font-family: ${fonts.sans};
            overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
`
const CloseBtn = styled.button`
  display: inline-flex; align-items: center; justify-content: center; width: 34px; height: 34px;
  border-radius: ${radius.md}; border: 1px solid ${colors.border}; background: transparent;
  color: ${colors.text.muted}; cursor: pointer; flex-shrink: 0;
  &:hover { background: var(--hover-subtle); color: ${colors.text.primary}; }
`
const Tabs = styled.div`
  display: flex; gap: 4px; padding: 0 20px; border-bottom: 1px solid ${colors.border}; flex-shrink: 0;
`
const TabBtn = styled.button<{ $active?: boolean }>`
  display: inline-flex; align-items: center; gap: 7px; padding: 12px 6px; margin-bottom: -1px;
  border: none; background: transparent; cursor: pointer;
  font-size: ${fontSize.md}; font-weight: 600; font-family: ${fonts.sans};
  color: ${({ $active }) => ($active ? colors.text.primary : colors.text.muted)};
  border-bottom: 2px solid ${({ $active }) => ($active ? colors.blue.main : 'transparent')};
  & + & { margin-left: 16px; }
  &:hover { color: ${colors.text.primary}; }
`
const Field = styled.div`display: flex; flex-direction: column; gap: 5px;`
const ReadRow = styled.div`
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  & .k { font-size: ${fontSize.md}; color: ${colors.text.muted}; font-family: ${fonts.sans}; }
  & .v { font-size: ${fontSize.md}; color: ${colors.text.primary}; font-family: ${fonts.mono}; }
`
const Note = styled.div`
  font-size: ${fontSize.base}; color: ${colors.text.muted}; font-family: ${fonts.sans};
  background: ${colors.bg.input}; border: 1px solid ${colors.border}; border-radius: ${radius.md}; padding: 10px 12px;
`

export function ProfileModal({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const { user } = useAuth()
  const [tab, setTab] = useState<'profile' | 'security' | 'tokens'>('profile')
  const [days, setDays] = useState(90)
  const [token, setToken] = useState<{ token: string; expires_at: number; days: number } | null>(null)
  const [profile, setProfile] = useState<Profile | null>(null)
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  // Security tab
  const [curPw, setCurPw] = useState('')
  const [newPw, setNewPw] = useState('')
  const [confirmPw, setConfirmPw] = useState('')

  const load = useCallback(async () => {
    try {
      const p = await api.get<Profile>('/auth/profile')
      setProfile(p)
      setFullName(p.full_name ?? '')
      setEmail(p.email ?? '')
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    }
  }, [])
  useEffect(() => { void load() }, [load])

  const isLocal = (profile?.provider ?? user?.provider) === 'local'
  const displayName = (profile?.full_name || profile?.username || user?.username || '').trim()
  const initial = (displayName || '?').charAt(0).toUpperCase()
  const roleChip = profile?.roles?.[0] ?? (profile?.is_superuser ? t('profile.superuser') : null)

  const switchTab = (next: 'profile' | 'security' | 'tokens') => { setTab(next); setError(null); setStatus(null) }
  // a personal access token: for an MCP client (Claude) with `mcp:use`, for another system calling /api with
  // `token:api` (the server checks both again)
  const mayMcp = can(user, 'mcp:use')
  const mayApi = can(user, 'token:api')
  const mayToken = mayMcp || mayApi
  const [use, setUse] = useState<'mcp' | 'api'>(mayMcp ? 'mcp' : 'api')
  const mcpUrl = new URL(resolveApiPath('/mcp'), window.location.origin).href
  const apiUrl = new URL(resolveApiPath('/api'), window.location.origin).href

  // The clients connected through the sign-in (Claude by OAuth): listed so one can be ended
  // without changing the password, which would end them all.
  const [grants, setGrants] = useState<{ id: string; client_name: string; last_used_at: number | null; created_at: number }[]>([])
  const loadGrants = useCallback(() => {
    api.get<{ grants: { id: string; client_name: string; last_used_at: number | null; created_at: number }[] }>('/oauth/grants')
      .then((r) => setGrants(r.grants ?? []))
      .catch(() => setGrants([]))          // the MCP endpoint is off, or the list is not kept: nothing to show
  }, [])
  useEffect(() => { if (mayMcp) loadGrants() }, [mayMcp, loadGrants])
  const endGrant = async (id: string) => {
    setError(null)
    try {
      await api.del(`/oauth/grants/${encodeURIComponent(id)}`)
      loadGrants()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    }
  }

  const downloadExtension = async () => {
    setError(null)
    try {
      await apiDownload(`/auth/mcp/extension?url=${encodeURIComponent(mcpUrl)}`, `liberty-${window.location.hostname.replace(/[^A-Za-z0-9.-]/g, '')}.mcpb`)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    }
  }

  const createToken = async () => {
    setBusy(true); setError(null); setStatus(null)
    try {
      setToken(await api.post<{ token: string; expires_at: number; days: number }>('/auth/tokens', { days, use }))
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally { setBusy(false) }
  }
  const copy = (text: string) => { void navigator.clipboard?.writeText(text).then(() => setStatus(t('profile.copied'))).catch(() => undefined) }

  const saveProfile = async () => {
    setBusy(true); setError(null); setStatus(null)
    try {
      const p = await api.patch<Profile>('/auth/profile', { full_name: fullName, email })
      setProfile(p); setFullName(p.full_name ?? ''); setEmail(p.email ?? '')
      setStatus(t('profile.profileSaved'))
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally { setBusy(false) }
  }

  const changePassword = async () => {
    setError(null); setStatus(null)
    if (newPw.length < 8) { setError(t('profile.passwordTooShort')); return }
    if (newPw !== confirmPw) { setError(t('profile.passwordMismatch')); return }
    setBusy(true)
    try {
      await api.post('/auth/change-password', { current_password: curPw, new_password: newPw })
      setCurPw(''); setNewPw(''); setConfirmPw('')
      setStatus(t('profile.passwordChanged'))
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally { setBusy(false) }
  }

  const canSave = tab === 'profile'
    ? isLocal && !busy
    : isLocal && !busy && curPw.length > 0 && newPw.length > 0 && confirmPw.length > 0
  const onSave = () => { void (tab === 'profile' ? saveProfile() : changePassword()) }

  return (
    <Overlay onClick={onClose}>
      <Box onClick={(e) => e.stopPropagation()}>
        <Header>
          <Avatar>{initial}</Avatar>
          <HeadText>
            <span className="name">{displayName || user?.username}</span>
            {roleChip && <Tag $tone="blue">{roleChip}</Tag>}
          </HeadText>
          <CloseBtn onClick={onClose} title={t('common.close')} aria-label={t('common.close')}><X size={16} /></CloseBtn>
        </Header>

        <Tabs>
          <TabBtn $active={tab === 'profile'} onClick={() => switchTab('profile')}>
            <User size={15} /> {t('profile.tabProfile')}
          </TabBtn>
          {/* an SSO session has no local password: no Security tab (the profile tab says where it lives) */}
          {isLocal && (
            <TabBtn $active={tab === 'security'} onClick={() => switchTab('security')}>
              <Shield size={15} /> {t('profile.tabSecurity')}
            </TabBtn>
          )}
          {mayToken && (
            <TabBtn $active={tab === 'tokens'} onClick={() => switchTab('tokens')}>
              <KeyRound size={15} /> {t('profile.tabTokens')}
            </TabBtn>
          )}
        </Tabs>

        <ModalBody>
          {error && <Banner $tone="error">{error}</Banner>}
          {status && <Banner $tone="ok">{status}</Banner>}

          {tab === 'tokens' ? (
            <>
              {mayMcp && mayApi && (
                <Segmented>{(['mcp', 'api'] as const).map((u) => (
                  <Segment key={u} on={use === u} onClick={() => { setUse(u); setToken(null) }}>{u === 'mcp' ? t('profile.tokenForMcp') : t('profile.tokenForApi')}</Segment>))}</Segmented>
              )}
              <Note>{use === 'api' ? t('profile.apiTokenIntro') : t('profile.tokenIntro')}</Note>
              <ReadRow><span className="k">{use === 'api' ? t('profile.apiTokenUrl') : t('profile.tokenUrl')}</span><span className="v" style={{ fontFamily: fonts.mono }}>{use === 'api' ? apiUrl : mcpUrl}</span></ReadRow>
              {use === 'api' && <Note>{t('profile.apiTokenHow')}</Note>}
              {token ? (
                <>
                  <Field>
                    <FieldLabel>{t('profile.tokenValue')}</FieldLabel>
                    <Input readOnly value={token.token} style={{ fontFamily: fonts.mono }} onFocus={(e) => e.currentTarget.select()} />
                  </Field>
                  <Note>{t('profile.tokenOnce', { date: new Date(token.expires_at * 1000).toLocaleDateString() })}</Note>
                  <div><Button $size="sm" $variant="ghost" onClick={() => copy(token.token)}><Copy size={13} /> {t('profile.copy')}</Button></div>
                </>
              ) : (
                <Field>
                  <FieldLabel>{t('profile.tokenDays')}</FieldLabel>
                  <Input type="number" min={1} value={days} style={{ width: 130 }} onChange={(e) => setDays(Math.max(1, Number(e.target.value) || 1))} />
                </Field>
              )}
              <Note>{t('profile.tokenEnds')}</Note>
              {use === 'mcp' && grants.length > 0 && (
                <Field>
                  <FieldLabel>{t('profile.clientsTitle')}</FieldLabel>
                  {grants.map((g) => (
                    <ReadRow key={g.id}>
                      <span className="k">{g.client_name} · {t('profile.clientLastUsed', { date: new Date((g.last_used_at ?? g.created_at) * 1000).toLocaleDateString() })}</span>
                      <span className="v"><Button $size="sm" $variant="ghost" onClick={() => void endGrant(g.id)}>{t('profile.clientRevoke')}</Button></span>
                    </ReadRow>
                  ))}
                </Field>
              )}
              {/* Claude Desktop from this machine, for a server that is not on the internet: the file holds
                  this address and no secret; the token is pasted in the extension's settings. */}
              {use === 'mcp' && (
                <div>
                  <Button $size="sm" $variant="ghost" disabled={busy} title={t('profile.extensionHint')} onClick={() => void downloadExtension()}>
                    <Download size={13} /> {t('profile.extensionDownload')}
                  </Button>
                </div>
              )}
            </>
          ) : tab === 'profile' ? (
            <>
              <ReadRow><span className="k">{t('login.username')}</span><span className="v">{profile?.username ?? user?.username}</span></ReadRow>
              <Field>
                <FieldLabel>{t('profile.fullName')}</FieldLabel>
                <Input value={fullName} disabled={!isLocal} placeholder={t('profile.fullName')}
                  onChange={(e) => { setFullName(e.target.value); setStatus(null) }} />
              </Field>
              <Field>
                <FieldLabel>{t('profile.email')}</FieldLabel>
                <Input value={email} disabled={!isLocal} placeholder="user@example.com" type="email"
                  onChange={(e) => { setEmail(e.target.value); setStatus(null) }} />
              </Field>
              <ReadRow><span className="k">{t('profile.role')}</span><span className="v">{(profile?.roles ?? []).join(', ') || '—'}</span></ReadRow>
              <ReadRow><span className="k">{t('profile.settingsAccess')}</span><span className="v">{profile?.settings_access ? t('profile.yes') : t('profile.no')}</span></ReadRow>
              {Object.keys(profile?.attributes ?? {}).length > 0 && (
                <ReadRow><span className="k">{t('profile.attributes')}</span><span className="v" style={{ fontFamily: fonts.mono }}>{Object.entries(profile?.attributes ?? {}).map(([k, v]) => `${k} = ${attributeToText(v)}`).join(' · ')}</span></ReadRow>
              )}
              <ReadRow><span className="k">{t('profile.dataScope')}</span><span className="v" style={{ fontFamily: fonts.mono }}>
                {profile?.is_superuser || !profile?.scope?.length ? t('profile.unrestricted') : describeScope(profile.scope, {}, t('profile.scopeWords', { returnObjects: true }) as RuleWords).join(`  ${t('profile.or')}  `)}
              </span></ReadRow>
              {!isLocal && <Note>{t('profile.passwordOidc')}</Note>}
            </>
          ) : (
            <>
              {isLocal ? (
                <>
                  <Field>
                    <FieldLabel>{t('profile.currentPassword')}</FieldLabel>
                    <PasswordInput value={curPw} autoComplete="current-password" onChange={(e) => { setCurPw(e.target.value); setStatus(null) }} />
                  </Field>
                  <Field>
                    <FieldLabel>{t('profile.newPassword')}</FieldLabel>
                    <PasswordInput value={newPw} autoComplete="new-password" onChange={(e) => { setNewPw(e.target.value); setStatus(null) }} />
                  </Field>
                  <Field>
                    <FieldLabel>{t('profile.confirmPassword')}</FieldLabel>
                    <PasswordInput value={confirmPw} autoComplete="new-password"
                      onChange={(e) => { setConfirmPw(e.target.value); setStatus(null) }}
                      onKeyDown={(e) => { if (e.key === 'Enter' && canSave) onSave() }} />
                  </Field>
                </>
              ) : (
                <Note>{t('profile.passwordOidc')}</Note>
              )}
            </>
          )}
        </ModalBody>

        <ModalFooter>
          <Button $size="sm" $variant="ghost" onClick={onClose}>{t('common.close')}</Button>
          {tab === 'tokens'
            ? !token && <Button $size="sm" $variant="primary" disabled={busy} onClick={() => void createToken()}>{t('profile.tokenCreate')}</Button>
            : isLocal && <Button $size="sm" $variant="primary" disabled={!canSave} onClick={onSave}>{busy ? t('profile.saving') : t('common.save')}</Button>}
        </ModalFooter>
      </Box>
    </Overlay>
  )
}

export default ProfileModal
