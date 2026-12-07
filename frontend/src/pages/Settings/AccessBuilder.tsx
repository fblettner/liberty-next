// Liberty Next → Administer → Access — RBAC management (users + roles), superuser-only. The framework enforces
// permissions (Principal.has_permission, allow/deny, deny-wins); this is the management UI.
//
// Roles are edited in a full-height panel next to the roles list (pages/Settings/Access/
// RoleEditor): a baseline (`*` or nothing), the menu tree with inherit / allow / deny per node,
// the rules beyond menus, and the resulting permission strings. The strings written are the
// same `menu:<app>:<id>` / `sql:…` / `!…` the chip editor wrote, so nothing changes server-side.
import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Users, Shield, Plus, Search, UserCheck, X, Copy, Ban, Check, Trash2 } from 'lucide-react'
import { api, ApiError } from '../../api/client'
import { Banner, Button, Card, Centered, Checkbox, Field, Hint, Input, Overlay, Modal, ModalBody, ModalFooter, PasswordInput, SearchSelect, SpinnerRing, Tag, ViewCards, useModals, type SearchSelectOption } from '../../common'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import { useAuth } from '../../auth/AuthContext'
import { colors, fontSize, fonts, radius } from '../../theme'
import RoleEditor, { type AppRole, type RoleSeed } from './Access/RoleEditor'
import CheckUser from './Access/CheckUser'
import DuplicateUser from './Access/DuplicateUser'
import { LIBERTY_GROUP, groupRoles, roleTitle } from './Access/roleGroups'
import { PermChip } from './Access/OtherAccess'
import { buildMenuForest, type MenuRules, type MenusCatalog } from './Access/permissions'
import { attributeFromText, attributeKeys, attributeToText, screenColumnNames } from './Access/scopeRules'
import type { DictionaryDoc, ScreensDoc } from '../../types/config'
import { BuilderShell as Shell } from '../../common/builderShell'
import { disabledCount, shownUsers, userBlock, type UserBlock } from '../../services/accessUsers'

/** A predefined role an application ships (`GET /admin/access/role-templates`), in the user's language. */
interface RoleTemplate { id: string; app: string | null; label: string; description: string | null; permissions: string[]; scope: AppRole['scope']; exists: boolean }
interface AppUser { username: string; email: string | null; full_name: string | null; is_active: boolean; is_superuser: boolean; roles: string[]; attributes?: Record<string, string | string[]> | null; provider?: string; must_change_password?: boolean; idp_roles?: string[] }

const Bar = styled.div`display: flex; align-items: center; gap: 10px; flex-shrink: 0;`
const List = styled(Card)`flex: 1; min-height: 0; overflow-y: auto; padding: 8px; display: flex; flex-direction: column; gap: 6px;`
const Split = styled.div`display: flex; gap: 12px; flex: 1; min-height: 0;`
const Side = styled.div`width: 340px; flex-shrink: 0; display: flex; flex-direction: column; gap: 10px; min-height: 0;`
const Item = styled.div<{ $selected?: boolean }>`
  display: flex; align-items: center; gap: 10px; padding: 9px 11px; border-radius: ${radius.md}; cursor: pointer;
  border: 1px solid ${({ $selected }) => ($selected ? colors.blue.border : colors.border)};
  background: ${({ $selected }) => ($selected ? colors.blue.bg : colors.bg.input)}; min-width: 0;
  &:hover { border-color: ${colors.blue.border}; background: ${colors.blue.bg}; }
  & .text { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  & .name { font-family: ${fonts.mono}; font-size: ${fontSize.base}; color: ${colors.text.primary}; }
  & .title { font-size: ${fontSize.base}; font-weight: 600; color: ${colors.text.primary}; }
  & .people { font-size: ${fontSize.micro}; color: ${colors.text.muted}; white-space: nowrap; flex-shrink: 0; }
  & .line { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  & .sub { font-size: ${fontSize.micro}; color: ${colors.text.muted}; display: flex; gap: 5px; flex-wrap: wrap; align-items: center; }
  &[data-disabled] .name { color: ${colors.text.muted}; }
`
const Chips = styled.div`display: flex; flex-wrap: wrap; gap: 5px; align-items: center;`
const Box = styled(Modal)`width: min(620px, 96vw);`
const Header = styled.div`display: flex; align-items: center; gap: 10px; padding: 14px 18px; border-bottom: 1px solid ${colors.border}; flex-shrink: 0; & .title { font-size: ${fontSize.lg}; font-weight: 700; color: ${colors.text.primary}; }`
const GroupHead = styled.div`
  display: flex; justify-content: space-between; padding: 8px 4px 2px; font-size: ${fontSize.micro}; font-weight: 600;
  letter-spacing: 0.05em; text-transform: uppercase; color: ${colors.text.muted};
`
const SearchBox = styled.div`position: relative; flex: 1; & svg { position: absolute; left: 9px; top: 50%; transform: translateY(-50%); color: ${colors.text.muted}; } & input { padding-left: 28px; }`
const Placeholder = styled(Card)`flex: 1; display: flex; align-items: center; justify-content: center; color: ${colors.text.muted}; font-size: ${fontSize.sm};`

// ── user editor ─────────────────────────────────────────────────────────────────────────
/** an account a user may have on the server an application calls (GET /admin/access/user-accounts) */
interface UserAccount { attribute: string; label: string; connectors: string[]; fallback: 'username' | 'none' }

function UserModal({ initial, roleNames, attributeNames, accounts, block, onDuplicate, onSaved, onClose }: {
  initial: AppUser | null; roleNames: string[]; attributeNames: string[]; accounts: UserAccount[]
  /** why this account cannot be disabled or removed (yourself, the last enabled superuser) */
  block: UserBlock
  onDuplicate: (u: AppUser) => void; onSaved: () => void; onClose: () => void
}) {
  const { t } = useTranslation()
  const modals = useModals()
  const isNew = initial == null
  const [username, setUsername] = useState(initial?.username ?? '')
  const [fullName, setFullName] = useState(initial?.full_name ?? '')
  const [email, setEmail] = useState(initial?.email ?? '')
  const [roles, setRoles] = useState<string[]>(initial?.roles ?? [])
  const [isActive, setIsActive] = useState(initial?.is_active ?? true)
  const [isSuperuser, setIsSuperuser] = useState(initial?.is_superuser ?? false)
  const [password, setPassword] = useState('')
  // A temporary password: a new one is asked at the next sign-in — on by default for a new account
  // (as in nomaubl). Local accounts only: an SSO account has no password here.
  const isLocal = (initial?.provider ?? 'local') === 'local'
  const [mustChange, setMustChange] = useState(initial ? !!initial.must_change_password : true)
  // a new account signing in through the SSO (OIDC) only: no local password — linked at its first sign-in
  const [sso, setSso] = useState(false)
  // The user's account on each application's server: an attribute of its own, shown by the application's name;
  // empty = his Liberty user name there (or nobody, for a token per user).
  const accountKeys = new Set(accounts.map((a) => a.attribute))
  const [account, setAccount] = useState<Record<string, string>>(() => Object.fromEntries(accounts.map((a) => [a.attribute, attributeToText(initial?.attributes?.[a.attribute] ?? '')])))
  // Data-scope attributes as editable rows (key + "a, b" text); an empty value drops the key on save.
  const [attrs, setAttrs] = useState<{ key: string; text: string }[]>(() => Object.entries(initial?.attributes ?? {}).filter(([key]) => !accountKeys.has(key)).map(([key, v]) => ({ key, text: attributeToText(v) })))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const roleOpts: SearchSelectOption[] = roleNames.map((r) => ({ value: r, label: r, mono: r }))
  const addRole = (r: string) => { if (r && !roles.includes(r)) setRoles([...roles, r]) }
  const attrOpts: SearchSelectOption[] = attributeNames.filter((a) => !accountKeys.has(a) && !attrs.some((x) => x.key === a)).map((a) => ({ value: a, label: a, mono: `#USER.${a}#` }))
  const attributes = {
    ...Object.fromEntries(attrs.filter((a) => a.key.trim() && a.text.trim()).map((a) => [a.key.trim(), attributeFromText(a.text)])),
    ...Object.fromEntries(Object.entries(account).filter(([, v]) => v.trim()).map(([k, v]) => [k, v.trim()])),
  }

  const save = async () => {
    const u = username.trim()
    if (!u) { setError(t('settings.access.errUsername')); return }
    if (isNew && !sso && password.length < 8) { setError(t('profile.passwordTooShort')); return }
    setBusy(true); setError(null)
    try {
      if (isNew) {
        await api.post('/admin/access/users', { username: u, password: sso ? null : password, email: email.trim() || null, full_name: fullName.trim() || null, roles, is_superuser: isSuperuser, is_active: isActive, attributes, must_change_password: sso ? false : mustChange })
      } else {
        await api.patch(`/admin/access/users/${encodeURIComponent(u)}`, { email: email.trim() || null, full_name: fullName.trim() || null, roles, is_active: isActive, is_superuser: isSuperuser, attributes, ...(isLocal ? { must_change_password: mustChange } : {}) })
        if (password) await api.post(`/admin/access/users/${encodeURIComponent(u)}/password`, { password, must_change: mustChange })
      }
      onSaved()
    } catch (e) { setError(e instanceof ApiError ? e.message : String(e)) } finally { setBusy(false) }
  }

  // Disable / enable: applied at once (the form's other changes are not saved by it)
  const setActive = async (active: boolean) => {
    if (!initial) return
    setBusy(true); setError(null)
    try {
      await api.patch(`/admin/access/users/${encodeURIComponent(initial.username)}`, { is_active: active })
      onSaved()
    } catch (e) { setError(e instanceof ApiError ? e.message : String(e)) } finally { setBusy(false) }
  }

  const remove = async () => {
    if (!initial) return
    if (!(await modals.confirm({
      title: t('settings.access.removeTitle'), message: t('settings.access.removeConfirm', { name: initial.username }), variant: 'danger',
      confirmLabel: t('settings.access.remove'), cancelLabel: t('common.cancel'),
    }))) return
    setBusy(true); setError(null)
    try {
      await api.del(`/admin/access/users/${encodeURIComponent(initial.username)}`)
      onSaved()
    } catch (e) { setError(e instanceof ApiError ? e.message : String(e)) } finally { setBusy(false) }
  }

  const blocked = block === 'self' ? t('settings.access.blockSelf') : block === 'lastSuperuser' ? t('settings.access.blockLastSuperuser') : undefined

  return (
    <Overlay onClick={onClose}>
      <Box onClick={(e) => e.stopPropagation()}>
        <Header>
          <Users size={16} color={colors.blue.main} /><span className="title">{isNew ? t('settings.access.addUser') : initial?.username}</span>
          {initial && !initial.is_active && <Tag $sans>{t('settings.access.disabled')}</Tag>}
          <span style={{ flex: 1 }} />
          {initial && (
            <>
              <Button $size="sm" $variant="ghost" data-user-duplicate-open onClick={() => onDuplicate(initial)} disabled={busy}
                title={t('settings.access.duplicateUserTitle')}><Copy size={13} /> {t('settings.access.duplicate')}</Button>
              {initial.is_active ? (
                <Button $size="sm" $variant="ghost" data-user-disable onClick={() => void setActive(false)} disabled={busy || block !== null}
                  title={blocked ?? t('settings.access.disableTitle')}><Ban size={13} /> {t('settings.access.disable')}</Button>
              ) : (
                <Button $size="sm" $variant="ghost" data-user-enable onClick={() => void setActive(true)} disabled={busy}
                  title={t('settings.access.enableTitle')}><Check size={13} /> {t('settings.access.enable')}</Button>
              )}
              <Button $size="sm" $variant="ghost" data-user-remove onClick={() => void remove()} disabled={busy || block !== null}
                title={blocked}><Trash2 size={13} /> {t('settings.access.remove')}</Button>
            </>
          )}
        </Header>
        <ModalBody>
          {error && <Banner $tone="error">{error}</Banner>}
          <Field label={t('login.username')}>
            <Input value={username} disabled={!isNew} onChange={(e) => setUsername(e.target.value)} placeholder="jdoe" />
          </Field>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
            <Field label={t('profile.fullName')}><Input value={fullName} onChange={(e) => setFullName(e.target.value)} /></Field>
            <Field label={t('profile.email')}><Input value={email} type="email" onChange={(e) => setEmail(e.target.value)} /></Field>
          </div>
          <Field label={t('profile.roles')}>
            <Chips>
              {roles.map((r) => <PermChip key={r}>{r}<button type="button" onClick={() => setRoles(roles.filter((x) => x !== r))}><X size={11} /></button></PermChip>)}
              <div style={{ minWidth: 200 }}>
                <SearchSelect sort value="" onChange={addRole} options={roleOpts.filter((o) => !roles.includes(o.value))} placeholder={t('settings.access.addRole')} />
              </div>
            </Chips>
          </Field>
          {accounts.length > 0 && (
            <Field label={t('settings.access.accounts')}>
              <div style={{ display: 'grid', gridTemplateColumns: 'minmax(140px, auto) 1fr', gap: '6px 10px', alignItems: 'center' }} data-user-accounts>
                {accounts.map((a) => (
                  <Fragment key={a.attribute}>
                    <span title={a.attribute} style={{ fontSize: fontSize.sm, color: colors.text.secondary }}>{a.label}</span>
                    <Input value={account[a.attribute] ?? ''} data-account={a.attribute}
                      onChange={(e) => setAccount({ ...account, [a.attribute]: e.target.value })}
                      placeholder={a.fallback === 'username' ? (username.trim() || t('settings.access.accountSame')) : t('settings.access.accountNone')} />
                  </Fragment>
                ))}
              </div>
              <Hint>{t('settings.access.accountsHint')}</Hint>
            </Field>
          )}
          <Field label={t('settings.access.attributes')}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {attrs.map((a, i) => (
                <div key={i} style={{ display: 'grid', gridTemplateColumns: '1fr 2fr auto', gap: 8, alignItems: 'center' }}>
                  <Input value={a.key} placeholder="company" onChange={(e) => setAttrs(attrs.map((x, j) => (j === i ? { ...x, key: e.target.value } : x)))} />
                  <Input value={a.text} placeholder="00001, 00050" onChange={(e) => setAttrs(attrs.map((x, j) => (j === i ? { ...x, text: e.target.value } : x)))} />
                  <Button $size="sm" $variant="ghost" onClick={() => setAttrs(attrs.filter((_, j) => j !== i))} title={t('common.delete')}><X size={13} /></Button>
                </div>
              ))}
              <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                <div style={{ minWidth: 220 }}>
                  <SearchSelect sort value="" onChange={(k) => { if (k.trim()) setAttrs([...attrs, { key: k.trim(), text: '' }]) }} options={attrOpts} allowCustom placeholder={t('settings.access.addAttribute')} />
                </div>
              </div>
            </div>
          </Field>
          <div style={{ display: 'flex', gap: 20 }}>
            <Checkbox checked={isActive} onChange={setIsActive} label={t('settings.access.active')} />
            <Checkbox checked={isSuperuser} onChange={setIsSuperuser} label={t('profile.superuser')} />
          </div>
          {isNew && <div title={t('settings.access.ssoOnlyHint')}><Checkbox checked={sso} onChange={setSso} label={t('settings.access.ssoOnly')} /></div>}
          {!(isNew && sso) && <Field label={isNew ? t('login.password') : t('profile.newPassword') + ' (' + t('settings.access.optional') + ')'}>
            <PasswordInput value={password} autoComplete="new-password" onChange={(e) => setPassword(e.target.value)}
              placeholder={isNew ? '' : t('settings.access.leaveBlankKeep')} />
          </Field>}
          {isLocal && !(isNew && sso) && <Checkbox checked={mustChange} onChange={setMustChange} label={t('settings.access.mustChange')} />}
        </ModalBody>
        <ModalFooter>
          <Button $size="sm" $variant="ghost" onClick={onClose}>{t('common.cancel')}</Button>
          <Button $size="sm" $variant="primary" onClick={() => void save()} disabled={busy}>{busy ? <SpinnerRing size={13} thickness={2} /> : t('common.save')}</Button>
        </ModalFooter>
      </Box>
    </Overlay>
  )
}

export default function AccessBuilder() {
  const { t } = useTranslation()
  const { screens } = useWorkspace()
  const { user: me } = useAuth()
  const [tab, setTab] = useState<'users' | 'roles' | 'check'>('users')
  const [roleQuery, setRoleQuery] = useState('')
  const [users, setUsers] = useState<AppUser[] | null>(null)
  const [roles, setRoles] = useState<AppRole[] | null>(null)
  const [menus, setMenus] = useState<MenusCatalog>({})
  const [dashboardIds, setDashboardIds] = useState<string[]>([])
  const [menuRules, setMenuRules] = useState<MenuRules | undefined>(undefined)
  const [dictionary, setDictionary] = useState<DictionaryDoc | null>(null)
  const [columnNames, setColumnNames] = useState<Record<string, string[]>>({})
  const [error, setError] = useState<string | null>(null)
  const [userEdit, setUserEdit] = useState<AppUser | null | undefined>(undefined)
  // the user a new account is copied from (Duplicate), else null
  const [userCopy, setUserCopy] = useState<AppUser | null>(null)
  // the disabled accounts listed too (on by default: the list is the whole store)
  const [showDisabled, setShowDisabled] = useState(true)
  // undefined = nothing open; null = a new role; a name = that role (keyed so the editor remounts on switch)
  const [roleEdit, setRoleEdit] = useState<string | null | undefined>(undefined)
  // a new role that starts as a copy of this one (Duplicate), else null
  const [roleSeed, setRoleSeed] = useState<RoleSeed | null>(null)
  // The role panel says when it holds changes that are not saved: leaving it — another role, a new
  // one, the users — then asks first. (It used to lose them without a word.)
  const modals = useModals()
  const roleDirty = useRef(false)
  const onRoleDirty = useCallback((dirty: boolean) => { roleDirty.current = dirty }, [])
  const leaveRole = async (go: () => void) => {
    if (roleDirty.current && !(await modals.confirm({
      title: t('tabs.unsavedTitle'), message: t('settings.access.unsavedRole'), variant: 'danger',
      confirmLabel: t('tabs.unsavedDiscard'), cancelLabel: t('tabs.unsavedStay'),
    }))) return
    roleDirty.current = false
    go()
  }
  // the predefined roles the applications ship (GET /admin/access/role-templates)
  const [templates, setTemplates] = useState<RoleTemplate[]>([])
  // the accounts a user may have on the applications' servers (GET /admin/access/user-accounts)
  const [accounts, setAccounts] = useState<UserAccount[]>([])

  const load = useCallback(() => {
    setError(null)
    Promise.all([
      api.get<{ users: AppUser[] }>('/admin/access/users'),
      api.get<{ roles: AppRole[] }>('/admin/access/roles'),
      api.get<{ menus: MenusCatalog }>('/admin/config/menus/parsed').catch(() => ({ menus: {} as MenusCatalog })),
      api.get<{ dashboards: Record<string, unknown> }>('/admin/config/dashboards/parsed').catch(() => ({ dashboards: {} })),
      api.get<DictionaryDoc>('/admin/config/dictionary/parsed').catch((): DictionaryDoc | null => null),
      api.get<ScreensDoc>('/admin/config/screens/parsed').catch((): ScreensDoc | null => null),
      api.get<MenuRules>('/admin/access/menu-rules').catch((): MenuRules | undefined => undefined),
      api.get<{ templates: RoleTemplate[] }>('/admin/access/role-templates').catch(() => ({ templates: [] as RoleTemplate[] })),
      api.get<{ accounts: UserAccount[] }>('/admin/access/user-accounts').catch(() => ({ accounts: [] as UserAccount[] })),
    ])
      .then(([u, r, m, d, dict, scr, rules, tpl, acc]) => {
        setMenuRules(rules); setTemplates(tpl.templates ?? []); setAccounts(acc.accounts ?? [])
        setUsers(u.users); setRoles(r.roles); setMenus(m.menus ?? {}); setDashboardIds(Object.keys(d.dashboards ?? {})); setDictionary(dict); setColumnNames(screenColumnNames(scr))
      })
      .catch((e) => setError(e instanceof ApiError ? (e.status === 403 ? t('settings.superuserRequired') : e.message) : String(e)))
  }, [t])
  useEffect(load, [load])

  const roleNames = useMemo(() => (roles ?? []).map((r) => r.name), [roles])
  const attributeNames = useMemo(() => attributeKeys(roles ?? [], users ?? []), [roles, users])
  // The superuser's screen catalog resolves `screen` leaves to their read query (a superuser sees every screen).
  const forest = useMemo(() => buildMenuForest(menus, screens ?? {}, menuRules), [menus, screens, menuRules])

  if (error && !users) return <Banner $tone="error">{error}</Banner>
  if (!users || !roles) return <Centered />

  const groups = groupRoles(roles, users, roleQuery)
  const titleOf = (name: string) => { const r = roles.find((x) => x.name === name); return r ? roleTitle(r) : name }
  const appLabel = (app: string) => {
    if (app === LIBERTY_GROUP) return 'Liberty Next'
    if (app === '') return t('settings.access.ownRoles')
    const label = (menus[app] as { label?: string } | undefined)?.label
    return label && label.toLowerCase() !== app.toLowerCase() ? `${app} · ${label}` : app
  }
  const openRole = (name: string) => void leaveRole(() => { setTab('roles'); setRoleSeed(null); setRoleEdit(name) })
  const editing = roleEdit === null ? null : roleEdit !== undefined ? roles.find((r) => r.name === roleEdit) ?? null : undefined

  return (
    <Shell>
      <ViewCards compact value={tab} onChange={(next) => void leaveRole(() => setTab(next))} items={[
        { id: 'users', label: t('settings.access.users'), desc: t('settings.access.usersDesc'), icon: <Users size={15} />, color: colors.blue.main },
        { id: 'roles', label: t('settings.access.roles'), desc: t('settings.access.rolesDesc'), icon: <Shield size={15} />, color: colors.purple.main },
        { id: 'check', label: t('settings.access.checkTab'), desc: t('settings.access.checkDesc'), icon: <UserCheck size={15} />, color: colors.green.main },
      ]} />
      {error && <Banner $tone="error">{error}</Banner>}

      {tab === 'check' ? (
        <CheckUser users={users} roleTitle={titleOf} onOpenRole={openRole}
          apps={Object.keys(menus).sort().map((id) => ({ id, label: (menus[id] as { label?: string }).label || id }))} />
      ) : tab === 'users' ? (
        <>
          <Bar>
            {disabledCount(users) > 0 && (
              <Checkbox checked={showDisabled} onChange={setShowDisabled} label={t('settings.access.showDisabled', { count: disabledCount(users) })} />
            )}
            <div style={{ flex: 1 }} />
            <Button $size="sm" $variant="primary" onClick={() => setUserEdit(null)}><Plus size={13} /> {t('settings.access.addUser')}</Button>
          </Bar>
          <List>
            {shownUsers(users, showDisabled).map((u) => (
              <Item key={u.username} data-user={u.username} data-disabled={u.is_active ? undefined : ''} onClick={() => setUserEdit(u)}>
                <Users size={15} color={colors.text.muted} />
                <span className="text">
                  <span className="name">{u.username}{u.full_name ? ` — ${u.full_name}` : ''}</span>
                  <span className="sub">
                    {!u.is_active && <Tag $sans>{t('settings.access.disabled')}</Tag>}
                    {u.is_superuser && <Tag $tone="orange">{t('profile.superuser')}</Tag>}
                    {u.provider === 'oidc' && <Tag $sans>{t('settings.access.sso')}</Tag>}
                    {/* a role the identity provider gave is reviewed at each sign-in (liberty/auth/oidc_roles.py) */}
                    {u.roles.map((r) => u.idp_roles?.includes(r)
                      ? <Tag key={r} $tone="purple" title={t('settings.access.fromIdp')}>{r} · {t('settings.access.sso')}</Tag>
                      : <Tag key={r} $tone="blue">{r}</Tag>)}
                    {u.roles.length === 0 && !u.is_superuser && <span>{t('profile.noRoles')}</span>}
                    {Object.entries(u.attributes ?? {}).map(([k, v]) => <span key={k} style={{ fontFamily: fonts.mono }}>{k}={attributeToText(v)}</span>)}
                  </span>
                </span>
              </Item>
            ))}
          </List>
        </>
      ) : (
        <Split>
          <Side>
            <Bar>
              <SearchBox><Search size={13} /><Input data-role-search value={roleQuery} onChange={(e) => setRoleQuery(e.target.value)} placeholder={t('settings.access.searchRole')} /></SearchBox>
              <Button $size="sm" $variant="primary" onClick={() => void leaveRole(() => { setRoleSeed(null); setRoleEdit(null) })}><Plus size={13} /> {t('settings.access.addRole')}</Button>
            </Bar>
            {/* the roles the applications ship and not added yet: picked, a role opens ready to save */}
            {templates.some((x) => !x.exists) && (
              <div data-role-templates>
                <SearchSelect value="" placeholder={t('settings.access.addPredefined')}
                  options={templates.filter((x) => !x.exists).map((x) => ({ value: x.id, label: x.label, mono: x.id, group: x.app || undefined }))}
                  onChange={(id) => {
                    const x = templates.find((y) => y.id === id)
                    if (!x) return
                    void leaveRole(() => {
                      setRoleSeed({ kind: 'template', title: x.label, role: { name: x.id, permissions: x.permissions, description: x.description, scope: x.scope } })
                      setRoleEdit(null)
                    })
                  }} />
              </div>
            )}
            <List data-role-list>
              {groups.map((g) => (
                <Fragment key={g.app || '-'}>
                  <GroupHead><span>{appLabel(g.app)}</span><span>{g.roles.length}</span></GroupHead>
                  {g.roles.map(({ role: r, title, people }) => (
                    <Item key={r.name} data-role={r.name} $selected={roleEdit === r.name} onClick={() => { if (roleEdit !== r.name) void leaveRole(() => setRoleEdit(r.name)) }}>
                      <span className="text">
                        <span className="title">{title}</span>
                        <span className="sub line" title={r.description ?? undefined}>
                          {r.permissions.includes('*') && !(r.description ?? '').includes(t('settings.access.fullAccess')) ? `${t('settings.access.fullAccess')} · ` : ''}
                          {r.description || (r.delivery ? r.name : '')}
                        </span>
                      </span>
                      <span className="people">{people ? t('settings.access.peopleCount', { count: people }) : '—'}</span>
                    </Item>
                  ))}
                </Fragment>
              ))}
              {groups.length === 0 && <Hint>{t('settings.access.noRoleFound')}</Hint>}
            </List>
          </Side>
          {editing !== undefined ? (
            <RoleEditor key={roleEdit ?? `__new__${roleSeed?.kind ?? ''}:${roleSeed?.role.name ?? ''}`} initial={editing} seed={roleEdit === null ? roleSeed : null}
              template={editing ? (() => { const x = templates.find((y) => y.id === editing.name); return x ? { label: x.label, permissions: x.permissions } : null })() : null}
              firstApp={editing?.delivery?.app ?? (roleSeed?.kind === 'template' ? templates.find((x) => x.id === roleSeed.role.name)?.app ?? null : null)}
              holders={editing ? users.filter((u) => u.roles.includes(editing.name)).map((u) => u.username).sort() : []}
              onDeleted={() => { roleDirty.current = false; setRoleEdit(undefined); load() }}
              onDuplicate={editing ? () => { setRoleSeed({ kind: 'copy', role: editing }); setRoleEdit(null) } : undefined} takenNames={roleNames} forest={forest} dashboardIds={dashboardIds} dictionary={dictionary} attributeNames={attributeNames} columnNames={columnNames}
              onDirtyChange={onRoleDirty}
              onCancel={() => void leaveRole(() => setRoleEdit(undefined))} onSaved={(name) => { roleDirty.current = false; setRoleEdit(name); load() }} />
          ) : (
            <Placeholder>{t('settings.access.pickRole')}</Placeholder>
          )}
        </Split>
      )}

      {userEdit !== undefined && (
        <UserModal initial={userEdit} roleNames={roleNames} attributeNames={attributeNames} accounts={accounts}
          block={userEdit ? userBlock(userEdit, users, me?.username) : null}
          onDuplicate={(u) => { setUserEdit(undefined); setUserCopy(u) }}
          onClose={() => setUserEdit(undefined)} onSaved={() => { setUserEdit(undefined); load() }} />
      )}
      {userCopy && <DuplicateUser source={userCopy} onClose={() => setUserCopy(null)} onDone={() => { setUserCopy(null); load() }} />}
    </Shell>
  )
}
