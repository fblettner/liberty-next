// The role editor panel (Liberty Next → Administer → Access → Roles): the role's name and description,
// then four tabs — Menus (the baseline and the menu tree: ticking an entry is enough for it to work),
// Other access (what menus do not express), Data scope, People (who holds it). A predefined role says
// it comes from the delivery and follows each upgrade; one added before roles followed the delivery
// offers to follow it, saying what that adds and takes away. It edits `RoleModel` and writes
// `buildPermissions(model)`.
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Ban, Check, Copy, Trash2, Shield } from 'lucide-react'
import { api, ApiError } from '../../../api/client'
import { Banner, Button, Field, HeaderActions, Hint, Input, SpinnerRing, Segment, Segmented, Tag, useModals } from '../../../common'
import { useDirtyGuard } from '../../../tabs/dirtyGuard'
import { colors, fontSize, fonts, radius } from '../../../theme'
import type { DictionaryDoc } from '../../../types/config'
import MenuTree from './MenuTree'
import OtherAccess, { PermChip } from './OtherAccess'
import ScopeRulesEditor from './ScopeRulesEditor'
import { asWritten, buildPermissions, nodeEffects, parsePermissions, type MenuForest, type NodeState, type RoleModel } from './permissions'
import type { RoleDelivery } from './roleGroups'
import { cleanRule, type ScopeRule } from './scopeRules'

export interface AppRole { name: string; permissions: string[]; description: string | null; scope?: ScopeRule[] | null; delivery?: RoleDelivery }
/** What a NEW role starts from: a copy of an existing role (Duplicate), or a predefined role the
 *  applications ship (its name and description are then proposed as they are). */
export interface RoleSeed { kind: 'copy' | 'template'; role: AppRole; title?: string }

const Panel = styled.div`
  flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column;
  border: 1px solid ${colors.border}; border-radius: ${radius.lg}; background: ${colors.bg.card}; overflow: hidden;
`
const Head = styled.div`
  display: flex; flex-direction: column; gap: 10px; padding: 12px 16px; border-bottom: 1px solid ${colors.border}; flex-shrink: 0;
  & .line { display: flex; align-items: center; gap: 10px; min-width: 0; }
  & .title { font-size: ${fontSize.lg}; font-weight: 700; color: ${colors.text.primary}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  & .id { font-family: ${fonts.mono}; font-size: ${fontSize.sm}; color: ${colors.text.muted}; }
`
const Body = styled.div`flex: 1; min-height: 0; overflow-y: auto; padding: 14px 16px; display: flex; flex-direction: column; gap: 14px;`
const Tabs = styled.div`display: flex; align-items: center; gap: 14px; padding: 0 16px; border-bottom: 1px solid ${colors.border}; flex-shrink: 0;`
const TabBtn = styled.button<{ $active?: boolean }>`
  display: inline-flex; align-items: center; gap: 6px; padding: 9px 2px; margin-bottom: -1px; border: none; background: transparent; cursor: pointer;
  font-size: ${fontSize.sm}; font-weight: 600; font-family: ${fonts.sans};
  color: ${({ $active }) => ($active ? colors.text.primary : colors.text.muted)};
  border-bottom: 2px solid ${({ $active }) => ($active ? colors.blue.main : 'transparent')};
  &:hover { color: ${colors.text.primary}; }
  & .n { font-weight: 500; color: ${colors.text.muted}; }
`
const TabHint = styled.span`
  margin-left: auto; font-size: ${fontSize.sm}; color: ${colors.text.muted};
  & button { border: 0; background: transparent; padding: 0 0 0 4px; color: ${colors.text.secondary}; text-decoration: underline; cursor: pointer; font-size: inherit; font-family: inherit; }
`
const Line = styled.div`display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: ${fontSize.sm}; color: ${colors.text.muted};`
const LinkBtn = styled.button`border: 0; background: transparent; padding: 0; color: ${colors.text.secondary}; text-decoration: underline; cursor: pointer; font-size: ${fontSize.sm}; font-family: ${fonts.sans};`
const Chips = styled.div`display: flex; flex-wrap: wrap; gap: 5px;`
const People = styled.div`
  display: flex; flex-direction: column; gap: 4px;
  & .p { padding: 7px 10px; border: 1px solid ${colors.border}; border-radius: ${radius.md}; background: ${colors.bg.input}; font-family: ${fonts.mono}; font-size: ${fontSize.base}; color: ${colors.text.primary}; }
`

type Tab = 'menus' | 'other' | 'scope' | 'people'

interface Props {
  initial: AppRole | null
  /** A new role that starts from this (its rights, description and data scope). */
  seed?: RoleSeed | null
  /** The delivery's version of this role (a predefined role): what "Follow the delivery" makes it. */
  template?: { label: string; permissions: string[] } | null
  /** Who holds the role (user names). */
  holders: string[]
  /** The application the role is made for (a predefined role's): its menu comes first. */
  firstApp?: string | null
  /** Asked from an existing role: open a new one that starts as its copy. */
  onDuplicate?: () => void
  takenNames: string[]
  forest: MenuForest
  dashboardIds: string[]
  dictionary: DictionaryDoc | null
  attributeNames: string[]
  /** connector → result column names seen on its screens (for rules on columns without a dictionary item). */
  columnNames: Record<string, string[]>
  onSaved: (name: string) => void
  onDeleted: () => void
  onCancel: () => void
  /** Told whenever the panel starts or stops holding changes that are not saved: the list asks before another role is opened. */
  onDirtyChange?: (dirty: boolean) => void
}

export default function RoleEditor({ initial, seed, template, holders, firstApp, onDuplicate, takenNames, forest, dashboardIds, dictionary, attributeNames, columnNames, onSaved, onDeleted, onCancel, onDirtyChange }: Props) {
  const { t } = useTranslation()
  const modals = useModals()
  const isNew = initial == null
  const from = initial ?? seed?.role ?? null              // what the fields start from: the role, or the one it is made from
  const fromDelivery = seed?.kind === 'template'
  const [name, setName] = useState(initial?.name ?? (fromDelivery ? seed!.role.name : ''))
  const [description, setDescription] = useState(initial?.description ?? (
    !seed ? '' : fromDelivery ? (seed.role.description ?? '') : t('settings.access.copyOf', { name: seed.role.description || seed.role.name })))
  const [model, setModel] = useState<RoleModel>(() => parsePermissions(from?.permissions ?? [], forest))
  const [scope, setScope] = useState<ScopeRule[]>(() => (from?.scope ?? []).map(cleanRule))
  const [tab, setTab] = useState<Tab>('menus')
  const [more, setMore] = useState(false)
  const [showPerms, setShowPerms] = useState(false)
  const [showDelta, setShowDelta] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const permissions = useMemo(() => buildPermissions(model, forest), [model, forest])
  const effects = useMemo(() => nodeEffects(model, forest), [model, forest])
  const scopeDirty = JSON.stringify(scope) !== JSON.stringify((initial?.scope ?? []).map(cleanRule))
  // compared with the role as the editor would write it, not as stored: a role opened is not "changed" by being read
  const saved = useMemo(() => asWritten(initial?.permissions ?? [], forest), [initial, forest])
  const dirty = isNew || description !== (initial?.description ?? '') || JSON.stringify(permissions) !== JSON.stringify(saved) || scopeDirty

  // What would be lost by leaving: an existing role's changes; a new role once something is in it.
  const changed = isNew ? (name.trim() !== '' || description !== '' || permissions.length > 0 || scope.length > 0) : dirty
  useDirtyGuard(changed)                                  // the shell asks before the tab is closed
  useEffect(() => { onDirtyChange?.(changed); return () => onDirtyChange?.(false) }, [changed, onDirtyChange])

  const delivery = initial?.delivery
  const follows = fromDelivery || !!delivery?.follows
  const legacy = !!delivery && !delivery.follows

  const setState = (key: string, state: NodeState | null) => setModel((m) => {
    const states = { ...m.states }
    if (state == null) delete states[key]; else states[key] = state
    return { ...m, states }
  })

  const put = (n: string, body: Record<string, unknown>) => api.put(`/admin/access/roles/${encodeURIComponent(n)}`, body)

  const save = async () => {
    const n = name.trim()
    if (!n) { setError(t('settings.access.errName')); return }
    if (isNew && takenNames.includes(n)) { setError(t('settings.access.errNameTaken')); return }
    setBusy(true); setError(null)
    try {
      // a predefined role added from the delivery follows it from now on (an existing one keeps what it does)
      await put(n, { permissions, description: description.trim() || null, scope, ...(isNew && fromDelivery ? { follow_delivery: true } : {}) })
      onSaved(n)
    } catch (e) { setError(e instanceof ApiError ? e.message : String(e)) } finally { setBusy(false) }
  }

  // a role added before roles followed the delivery: made the delivery's, and following it from now on
  const followDelivery = async () => {
    if (!initial || !template) return
    if (!(await modals.confirm({
      title: t('settings.access.followTitle'), message: t('settings.access.followConfirm', { label: template.label }),
      confirmLabel: t('settings.access.follow'), cancelLabel: t('common.cancel'),
    }))) return
    setBusy(true); setError(null)
    try {
      await put(initial.name, { permissions: template.permissions, description: description.trim() || null, scope, follow_delivery: true })
      onSaved(initial.name)
    } catch (e) { setError(e instanceof ApiError ? e.message : String(e)) } finally { setBusy(false) }
  }

  const remove = async () => {
    if (!initial) return
    if (!(await modals.confirm({
      title: t('settings.access.deleteTitle'), message: t('settings.access.deleteConfirm', { name: initial.name }), variant: 'danger',
      confirmLabel: t('common.delete'), cancelLabel: t('common.cancel'),
    }))) return
    setBusy(true); setError(null)
    try {
      await api.del(`/admin/access/roles/${encodeURIComponent(initial.name)}`)
      onDeleted()
    } catch (e) {
      const held = e instanceof ApiError && e.status === 409 ? ((e.detail as { holders?: string[] } | undefined)?.holders ?? []) : null
      setError(held ? t('settings.access.deleteHeld', { names: held.join(', ') }) : e instanceof ApiError ? e.message : String(e))
    } finally { setBusy(false) }
  }

  const title = !isNew ? (delivery?.label || initial!.name) : !seed ? t('settings.access.addRole') : fromDelivery ? (seed.title || seed.role.name) : t('settings.access.copyOf', { name: seed.role.name })

  return (
    <Panel>
      <Head>
        <div className="line">
          <Shield size={16} color={colors.blue.main} style={{ flexShrink: 0 }} />
          <span className="title">{title}</span>
          {!isNew && delivery?.label && <span className="id">{initial!.name}</span>}
          {follows && <Tag $tone="purple" $sans data-role-delivery title={t('settings.access.fromDeliveryTitle')}>{t('settings.access.fromDelivery')}</Tag>}
          <span style={{ flex: 1 }} />
          {!isNew && onDuplicate && (
            <Button $size="sm" $variant="ghost" data-role-duplicate onClick={onDuplicate} disabled={dirty || busy}
              title={dirty ? t('settings.access.unsaved') : t('settings.access.duplicateTitle')}><Copy size={13} /> {t('settings.access.duplicate')}</Button>
          )}
          {!isNew && (
            <Button $size="sm" $variant="ghost" data-role-delete onClick={() => void remove()} disabled={busy}
              title={holders.length ? t('settings.access.deleteHeld', { names: holders.join(', ') }) : undefined}><Trash2 size={13} /> {t('common.delete')}</Button>
          )}
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: isNew ? 'minmax(160px, 1fr) 2fr' : '1fr', gap: 12 }}>
          {isNew && (
            <Field label={t('settings.access.roleName')}>
              <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="reader" />
            </Field>
          )}
          <Field label={t('settings.access.description')}>
            <Input data-role-description value={description} onChange={(e) => setDescription(e.target.value)} />
          </Field>
        </div>
        {legacy && template && (
          <Banner $tone="info" data-role-legacy>
            <Line>
              <span>{t('settings.access.legacy', { adds: delivery!.adds?.length ?? 0, withdraws: delivery!.withdraws?.length ?? 0 })}</span>
              {!!((delivery!.adds?.length ?? 0) + (delivery!.withdraws?.length ?? 0)) && <LinkBtn onClick={() => setShowDelta((v) => !v)}>{showDelta ? t('settings.access.less') : t('settings.access.more')}</LinkBtn>}
              <Button $size="sm" $variant="primary" disabled={busy || dirty} onClick={() => void followDelivery()}
                title={dirty ? t('settings.access.unsaved') : undefined}>{t('settings.access.follow')}</Button>
            </Line>
            {showDelta && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 8 }}>
                {!!delivery!.adds?.length && <Chips>{delivery!.adds.map((p) => <PermChip key={p}>{p}</PermChip>)}</Chips>}
                {!!delivery!.withdraws?.length && <Chips>{delivery!.withdraws.map((p) => <PermChip key={p} $deny>{p}</PermChip>)}</Chips>}
              </div>
            )}
          </Banner>
        )}
      </Head>
      <Tabs>
        <TabBtn $active={tab === 'menus'} onClick={() => setTab('menus')}>{t('settings.access.menus')}</TabBtn>
        <TabBtn $active={tab === 'other'} onClick={() => setTab('other')}>{t('settings.access.tabOther')} <span className="n">{model.other.length ? `· ${model.other.length}` : ''}</span></TabBtn>
        <TabBtn $active={tab === 'scope'} onClick={() => setTab('scope')}>{t('settings.access.tabScope')} <span className="n">{scope.length ? `· ${scope.length}` : ''}</span></TabBtn>
        {!isNew && <TabBtn $active={tab === 'people'} onClick={() => setTab('people')}>{t('settings.access.tabPeople')} <span className="n">· {holders.length}</span></TabBtn>}
        {tab === 'menus' && <TabHint>{t('settings.access.menusShort')}<button type="button" onClick={() => setMore((v) => !v)}>{more ? t('settings.access.less') : t('settings.access.more')}</button></TabHint>}
      </Tabs>
      <Body>
        {error && <Banner $tone="error">{error}</Banner>}
        {tab === 'scope' && <ScopeRulesEditor value={scope} onChange={setScope} dictionary={dictionary} attributeNames={attributeNames} columnNames={columnNames} />}
        {tab === 'other' && (
          <>
            <Hint>{t('settings.access.otherHint')}</Hint>
            <OtherAccess value={model.other} onChange={(other) => setModel((m) => ({ ...m, other }))} dashboardIds={dashboardIds} />
          </>
        )}
        {tab === 'people' && (
          <>
            <Hint>{t('settings.access.peopleHint')}</Hint>
            {holders.length === 0 ? <Hint>{t('settings.access.nobody')}</Hint> : <People>{holders.map((u) => <span key={u} className="p">{u}</span>)}</People>}
          </>
        )}
        {tab === 'menus' && (
          <>
            {more && <Hint>{t('settings.access.menusHint')}</Hint>}
            <Line>
              {t('settings.access.baseline')}
              <Segmented>
                <Segment on={!model.full} tone="red" onClick={() => setModel((m) => ({ ...m, full: false }))} icon={<Ban size={13} />}>{t('settings.access.noAccess')}</Segment>
                <Segment on={model.full} tone="green" onClick={() => setModel((m) => ({ ...m, full: true }))} icon={<Check size={13} />}>{t('settings.access.fullAccess')}</Segment>
              </Segmented>
              <span>{model.full ? t('settings.access.fullLevels') : t('settings.access.noneHint')}</span>
            </Line>
            <MenuTree forest={forest} effects={effects} onSetState={setState} firstApp={firstApp} />
            <Line>
              <LinkBtn data-role-permissions onClick={() => setShowPerms((v) => !v)}>{showPerms ? t('settings.access.hidePermissions') : t('settings.access.showPermissions', { n: permissions.length })}</LinkBtn>
            </Line>
            {showPerms && <Chips>{permissions.map((p) => <PermChip key={p} $deny={p.startsWith('!')}>{p.replace(/^!/, '')}</PermChip>)}</Chips>}
          </>
        )}
      </Body>
      {/* Save and Discard are in the page header, as in every editor — not at the bottom of the panel */}
      <HeaderActions>
        {changed && <span data-role-unsaved style={{ color: colors.text.muted, fontSize: fontSize.sm }}>{t('settings.unsaved')}</span>}
        <Button $size="sm" $variant="ghost" onClick={onCancel} disabled={busy}>{t('common.discard')}</Button>
        <Button $size="sm" $variant="primary" data-role-save onClick={() => void save()} disabled={busy || (!dirty && !isNew)}>{busy ? <SpinnerRing size={13} thickness={2} /> : t('common.save')}</Button>
      </HeaderActions>
    </Panel>
  )
}
