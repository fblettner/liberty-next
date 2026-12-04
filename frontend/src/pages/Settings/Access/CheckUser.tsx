// Access → Check a user: pick a person and an application, see their menu as they will — each entry
// says whether it works (in read, or read and change), what is missing in words when something is,
// and which of their roles gives it. The answer is the server's (GET /admin/access/check): the same
// menu and the same permission checks as when they sign in. A picked entry is explained beside, with
// the roles to open to give more.
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Check, AlertTriangle, X } from 'lucide-react'
import { api, ApiError } from '../../../api/client'
import { Banner, Card, Centered, Hint, SearchSelect, Tag, type SearchSelectOption } from '../../../common'
import { colors, fontSize, fonts, radius } from '../../../theme'
import { givenBy, layOut, verdict, type CheckAnswer, type CheckEntry, type Verdict } from './checkRows'

const Bar = styled.div`
  display: flex; align-items: center; gap: 10px; flex-wrap: wrap; flex-shrink: 0; font-size: ${fontSize.sm}; color: ${colors.text.muted};
`
const Split = styled.div`display: flex; gap: 12px; flex: 1; min-height: 0;`
const Table = styled(Card)`flex: 1; min-width: 0; min-height: 0; overflow-y: auto; padding: 0;`
const HeadRow = styled.div`
  display: grid; grid-template-columns: minmax(200px, 2fr) minmax(180px, 1.4fr) minmax(140px, 1fr); gap: 10px; padding: 8px 14px;
  border-bottom: 1px solid ${colors.border}; font-size: ${fontSize.micro}; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; color: ${colors.text.muted};
  position: sticky; top: 0; background: ${colors.bg.card};
`
const Row = styled.div<{ $depth: number; $picked?: boolean; $folder?: boolean }>`
  display: grid; grid-template-columns: minmax(200px, 2fr) minmax(180px, 1.4fr) minmax(140px, 1fr); gap: 10px; align-items: center;
  padding: 6px 14px; border-bottom: 1px solid ${colors.border}; cursor: ${({ $folder }) => ($folder ? 'default' : 'pointer')};
  background: ${({ $picked }) => ($picked ? colors.blue.bg : 'transparent')};
  &:hover { background: ${colors.blue.bg}; }
  & .label { padding-left: ${({ $depth }) => $depth * 20}px; font-size: ${fontSize.base}; font-weight: ${({ $folder }) => ($folder ? 600 : 400)}; color: ${colors.text.primary}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  & .by { font-size: ${fontSize.sm}; color: ${colors.text.secondary}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
`
const HiddenLine = styled.div`
  display: flex; align-items: center; gap: 10px; padding: 8px 14px; font-size: ${fontSize.sm}; color: ${colors.text.muted};
  & .names { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
`
const Side = styled(Card)`
  width: 360px; flex-shrink: 0; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 10px;
  & .t { font-size: ${fontSize.lg}; font-weight: 700; color: ${colors.text.primary}; }
  & .k { font-family: ${fonts.mono}; font-size: ${fontSize.sm}; color: ${colors.text.muted}; }
`
const Items = styled.div`
  display: flex; flex-direction: column; gap: 4px; font-size: ${fontSize.sm};
  & .i { display: flex; gap: 6px; align-items: flex-start; }
  & .ok { color: ${colors.green.main}; } & .no { color: ${colors.orange.main}; } & .bad { color: ${colors.red.main}; }
`
const RoleLink = styled.button`
  border: 0; background: transparent; padding: 0; color: ${colors.text.secondary}; text-decoration: underline; cursor: pointer;
  font-size: ${fontSize.sm}; font-family: ${fonts.sans};
`
const Box = styled.div`border-top: 1px solid ${colors.border}; padding-top: 10px; font-size: ${fontSize.sm}; color: ${colors.text.secondary}; line-height: 1.5; border-radius: ${radius.sm};`

interface Props {
  users: { username: string; full_name: string | null }[]
  /** application id → its menu's label */
  apps: { id: string; label: string }[]
  /** a role's title in the list (a predefined role's label) */
  roleTitle: (name: string) => string
  onOpenRole: (name: string) => void
}

export default function CheckUser({ users, apps, roleTitle, onOpenRole }: Props) {
  const { t } = useTranslation()
  const [user, setUser] = useState('')
  const [app, setApp] = useState('')
  const [answer, setAnswer] = useState<CheckAnswer | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [picked, setPicked] = useState<string | null>(null)

  useEffect(() => {
    setAnswer(null); setPicked(null); setError(null)
    if (!user || !app) return
    let alive = true
    setBusy(true)
    api.get<CheckAnswer>(`/admin/access/check?user=${encodeURIComponent(user)}&app=${encodeURIComponent(app)}`)
      .then((r) => { if (alive) setAnswer(r) })
      .catch((e) => { if (alive) setError(e instanceof ApiError ? e.message : String(e)) })
      .finally(() => { if (alive) setBusy(false) })
    return () => { alive = false }
  }, [user, app])

  const layout = useMemo(() => (answer ? layOut(answer) : null), [answer])
  const userOpts: SearchSelectOption[] = users.map((u) => ({ value: u.username, label: u.full_name || u.username, mono: u.username }))
  const appOpts: SearchSelectOption[] = apps.map((a) => ({ value: a.id, label: a.label, mono: a.id }))
  const who = answer?.user?.full_name || answer?.user?.username || user

  const badge = (v: Verdict, e: CheckEntry) => {
    if (v === 'none') return null
    if (v === 'partial') return <Tag $tone="orange" $sans><AlertTriangle size={11} /> {t('settings.access.checkPartial', { what: (e.cannot_read ?? [])[0] ?? '' })}</Tag>
    if (v === 'read-not-change') return <Tag $tone="green" $sans><Check size={11} /> {t('settings.access.checkReadNotChange')}</Tag>
    return <Tag $tone="green" $sans><Check size={11} /> {v === 'works-change' ? t('settings.access.checkWorksChange') : t('settings.access.checkWorksRead')}</Tag>
  }
  const pickedEntry = answer?.entries.find((e) => e.id === picked) ?? null
  const pickedRow = layout?.rows.find((r) => r.entry.id === picked) ?? null

  return (
    <>
      <Bar>
        {t('settings.access.checkUser')}
        <div style={{ minWidth: 260 }}><SearchSelect sort value={user} onChange={setUser} options={userOpts} placeholder={t('settings.access.checkPickUser')} /></div>
        {answer?.user && (answer.user.roles.length
          ? answer.user.roles.map((r) => <Tag key={r} $tone="purple" $sans style={{ cursor: 'pointer' }} onClick={() => onOpenRole(r)} title={r}>{roleTitle(r)}</Tag>)
          : <span>{t('profile.noRoles')}</span>)}
        {answer?.user && !answer.user.active && <Tag $tone="red">{t('settings.access.inactive')}</Tag>}
        <span style={{ flex: 1 }} />
        {t('settings.access.checkApp')}
        <div style={{ minWidth: 220 }}><SearchSelect sort value={app} onChange={setApp} options={appOpts} placeholder={t('settings.access.checkPickApp')} /></div>
      </Bar>
      {error && <Banner $tone="error">{error}</Banner>}
      {answer?.superuser && <Banner $tone="info">{t('settings.access.checkSuperuser')}</Banner>}
      {!user || !app ? <Hint>{t('settings.access.checkHint')}</Hint> : busy || !layout ? <Centered /> : (
        <Split>
          <Table data-check-table>
            <HeadRow>
              <span>{t('settings.access.checkSees', { who, app: apps.find((a) => a.id === app)?.label ?? app })}</span>
              <span>{t('settings.access.checkCan')}</span>
              <span>{t('settings.access.checkGivenBy')}</span>
            </HeadRow>
            {layout.rows.map(({ entry, depth, folder }) => (
              <Row key={entry.id} $depth={depth} $folder={folder} $picked={picked === entry.id} data-check={entry.id} data-state={entry.state}
                onClick={() => { if (verdict(entry, folder) !== 'none') setPicked(picked === entry.id ? null : entry.id) }}>
                <span className="label">{entry.label}</span>
                <span>{badge(verdict(entry, folder), entry)}</span>
                <span className="by">{givenBy(entry).map(roleTitle).join(', ')}</span>
              </Row>
            ))}
            {layout.hidden.length > 0 && (
              <HiddenLine data-check-hidden>
                <span className="names">{layout.hidden.map((e) => e.label).join(' · ')}</span>
                <Tag $sans>{t('settings.access.checkNotInMenu')}</Tag>
              </HiddenLine>
            )}
            {layout.rows.length === 0 && layout.hidden.length === 0 && <HiddenLine>{t('settings.access.noMenus')}</HiddenLine>}
          </Table>
          {pickedEntry && pickedRow && (
            <Side data-check-detail>
              <span className="t">{pickedEntry.label}</span>
              <span className="k">{pickedEntry.type} · {pickedEntry.id}</span>
              {badge(verdict(pickedEntry, pickedRow.folder), pickedEntry)}
              <Items>
                {pickedEntry.state === 'works' && pickedEntry.level && <span className="i ok"><Check size={13} /> {t('settings.access.checkOpens')}</span>}
                {(pickedEntry.can_change ?? []).map((x) => <span key={`c${x}`} className="i ok"><Check size={13} /> {x}</span>)}
                {(pickedEntry.cannot_read ?? []).map((x) => <span key={`r${x}`} className="i bad"><X size={13} /> {x}</span>)}
                {(pickedEntry.cannot_change ?? []).map((x) => <span key={`w${x}`} className="i no"><X size={13} /> {x}</span>)}
              </Items>
              {(pickedEntry.cannot_change?.length || pickedEntry.cannot_read?.length) ? (
                <Box>
                  {t('settings.access.checkGiveMore')}{' '}
                  {(givenBy(pickedEntry).length ? givenBy(pickedEntry) : answer?.user?.roles ?? []).map((r, i) => (
                    <span key={r}>{i > 0 && ', '}<RoleLink onClick={() => onOpenRole(r)}>{roleTitle(r)}</RoleLink></span>
                  ))}
                </Box>
              ) : null}
            </Side>
          )}
        </Split>
      )}
    </>
  )
}
