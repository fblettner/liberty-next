// The bell in the header: ONE list, newest first, of Liberty's own notifications and every application's notices
// (`[sources.<app>]` of notifications.toml — GET /api/notifications/sources), each row tagged with whose it is.
// The badge counts the unread of all: Liberty's from /api/notifications/unread_count (pushed by Socket.IO, polled
// every minute), each application's re-read every 30 s — in the environment picked for THAT application. A click
// marks the row read where it lives and opens its link; "Mark all read" marks Liberty's and each application's.
// The list logic is services/bell.ts.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Bell, RefreshCw } from 'lucide-react'
import { api } from '../api/client'
import { PortalPanel } from '../common'
import { useSio } from '../sio/SioContext'
import { useWorkspace } from '../workspace/WorkspaceContext'
import { colors, fonts, fontSize, radius, media } from '../theme'
import type { Notification, NoticeSource, SourceAnswer } from '../types/notifications'
import { LIBERTY, badgeText, libertyRow, markableSources, mergeRows, sourceRow, totalUnread, withRead, type BellRow } from '../services/bell'
import { relative } from '../pages/Nomaflow/util'

const POLL_MS = 60_000
const SOURCES_POLL_MS = 30_000
const PREVIEW_LIMIT = 8

const Wrap = styled.div`position: relative; display: inline-flex;`
const Badge = styled.span`
  position: absolute; top: -3px; right: -3px; min-width: 16px; height: 16px; padding: 0 4px;
  border-radius: 8px; background: ${colors.red.main}; color: ${colors.text.inverse};
  font-size: ${fontSize.micro}; font-weight: 700; font-family: ${fonts.sans};
  display: flex; align-items: center; justify-content: center; line-height: 1; pointer-events: none;
`
const Panel = styled.div`
  width: 380px; max-height: 520px; display: flex; flex-direction: column; min-height: 0;
  /* a phone narrower than the panel: the window's width, less the margins PortalPanel keeps */
  ${media.tablet} { width: min(380px, calc(100vw - 18px)); }
`
const PanelHeader = styled.div`
  display: flex; align-items: center; gap: 4px; padding: 10px 12px;
  border-bottom: 1px solid ${colors.border}; font-size: ${fontSize.sm}; font-weight: 600; color: ${colors.text.primary};
  & .title { flex: 1; }
`
const HeaderBtn = styled.button`
  display: inline-flex; align-items: center; background: none; border: none; color: ${colors.text.muted}; font-size: ${fontSize.micro};
  cursor: pointer; padding: 2px 6px; border-radius: ${radius.sm}; font-family: ${fonts.sans};
  &:hover { color: ${colors.text.primary}; background: var(--hover-subtle); }
`
const ListBody = styled.div`flex: 1; min-height: 0; overflow-y: auto;`
const Row = styled.button<{ $unread: boolean }>`
  display: flex; flex-direction: column; gap: 3px; width: 100%; text-align: left; padding: 10px 12px;
  border: none; border-bottom: 1px solid ${colors.border}; cursor: pointer;
  background: ${({ $unread }) => ($unread ? colors.blue.bg : 'transparent')};
  &:hover { background: var(--hover-subtle); }
`
const RowTop = styled.div`display: flex; align-items: center; gap: 6px; font-size: ${fontSize.sm}; color: ${colors.text.primary}; min-width: 0;`
const Dot = styled.span<{ $on: boolean }>`width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0; background: ${({ $on }) => ($on ? colors.blue.main : 'transparent')};`
const Subject = styled.span`flex: 1; min-width: 0; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-family: ${fonts.sans};`
const Whose = styled.span<{ $app: boolean }>`
  flex-shrink: 0; padding: 1px 7px; border-radius: ${radius.xl}; font-size: ${fontSize.micro}; font-family: ${fonts.sans};
  border: 1px solid ${({ $app }) => ($app ? colors.blue.border : colors.border)};
  color: ${({ $app }) => ($app ? colors.blue.main : colors.text.muted)};
`
const When = styled.span`font-size: ${fontSize.micro}; color: ${colors.text.muted}; font-family: ${fonts.mono}; flex-shrink: 0;`
const Line = styled.div`font-size: ${fontSize.micro}; color: ${colors.text.muted}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-family: ${fonts.sans};`
const Meta = styled.div`
  display: flex; gap: 8px; align-items: baseline; min-width: 0; font-size: ${fontSize.micro};
  & .facts { font-family: ${fonts.mono}; color: ${colors.text.secondary}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  & .red { color: ${colors.red.main}; font-family: ${fonts.sans}; flex-shrink: 0; }
  & .green { color: ${colors.green.main}; font-family: ${fonts.sans}; flex-shrink: 0; }
`
const Empty = styled.div`padding: 24px; text-align: center; color: ${colors.text.muted}; font-size: ${fontSize.sm}; font-family: ${fonts.sans};`
const PanelFooter = styled.div`display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; padding: 8px 12px; border-top: 1px solid ${colors.border};`
const FooterLink = styled.button`background: none; border: none; padding: 0; color: ${colors.blue.main}; font-size: ${fontSize.sm}; cursor: pointer; font-family: ${fonts.sans}; &:hover { text-decoration: underline; }`

type SourceState = { items: SourceAnswer['items']; unread: number }

export function NotificationBell({ className, children }: { className?: string; children: (open: boolean) => React.ReactNode }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { subscribeNotifications } = useSio()
  const { poolOf } = useWorkspace()
  const [ownUnread, setOwnUnread] = useState(0)
  const [open, setOpen] = useState(false)
  const [own, setOwn] = useState<Notification[] | null>(null)
  const [sources, setSources] = useState<NoticeSource[]>([])
  const [bySource, setBySource] = useState<Record<string, SourceState | undefined>>({})
  const triggerRef = useRef<HTMLDivElement | null>(null)

  const refreshCount = useCallback(async () => {
    try { setOwnUnread((await api.get<{ unread: number }>('/api/notifications/unread_count')).unread) } catch { /* the bell is best-effort */ }
  }, [])
  const loadOwn = useCallback(async () => {
    try { setOwn((await api.get<{ notifications: Notification[] }>(`/api/notifications?limit=${PREVIEW_LIMIT}`)).notifications) } catch { setOwn([]) }
  }, [])
  // each application's notices, read in the environment picked for IT; a source that fails keeps what it had
  const loadSources = useCallback(async (list: NoticeSource[]) => {
    await Promise.all(list.map(async (s) => {
      try {
        const a = await api.get<SourceAnswer>(`/api/notifications/sources/${encodeURIComponent(s.app)}?limit=${PREVIEW_LIMIT}`, { pool: poolOf(s.app) })
        setBySource((cur) => ({ ...cur, [s.app]: { items: a.items, unread: a.unread } }))
      } catch { /* that source is skipped; the others stay */ }
    }))
  }, [poolOf])

  useEffect(() => {
    let on = true
    api.get<{ sources: NoticeSource[] }>('/api/notifications/sources').then((r) => { if (on) setSources(r.sources) }).catch(() => undefined)
    return () => { on = false }
  }, [])
  useEffect(() => {
    void refreshCount()
    const h = window.setInterval(() => { void refreshCount() }, POLL_MS)
    return () => window.clearInterval(h)
  }, [refreshCount])
  useEffect(() => {
    if (!sources.length) return
    void loadSources(sources)
    const h = window.setInterval(() => { void loadSources(sources) }, SOURCES_POLL_MS)
    return () => window.clearInterval(h)
  }, [sources, loadSources])
  useEffect(() => subscribeNotifications((n) => {
    setOwnUnread((c) => c + 1)
    setOwn((cur) => (cur ? [n, ...cur].slice(0, PREVIEW_LIMIT) : cur))
  }), [subscribeNotifications])

  const labelOf = useMemo(() => Object.fromEntries(sources.map((s) => [s.app, s])), [sources])
  const rows = useMemo<BellRow[]>(() => mergeRows([
    (own ?? []).map((n) => libertyRow(n, t('notifications.liberty'))),
    ...sources.map((s) => (bySource[s.app]?.items ?? []).map((n) => sourceRow(s, n))),
  ], PREVIEW_LIMIT), [own, sources, bySource, t])
  const unread = totalUnread(ownUnread, bySource)

  const reload = () => { void loadOwn(); void refreshCount(); void loadSources(sources) }
  const toggle = () => { const next = !open; setOpen(next); if (next) reload() }
  const markAll = async () => {
    try { await api.post('/api/notifications/read', {}) } catch { /* ignore */ }
    setOwnUnread(0); setOwn((cur) => (cur ? withRead(cur, () => true) : cur))
    await Promise.all(markableSources(sources).map(async (s) => {
      try {
        await api.post(`/api/notifications/sources/${encodeURIComponent(s.app)}/read_all`, {}, { pool: poolOf(s.app) })
        setBySource((cur) => ({ ...cur, [s.app]: { items: withRead(cur[s.app]?.items ?? [], () => true), unread: 0 } }))
      } catch { /* that application keeps them unread */ }
    }))
  }
  const openOne = async (row: BellRow) => {
    if (!row.read) {
      if (row.origin === LIBERTY) {
        try { await api.post('/api/notifications/read', { ids: [row.id] }) } catch { /* ignore */ }
        setOwnUnread((c) => Math.max(0, c - 1)); setOwn((cur) => (cur ? withRead(cur, (x) => x.id === row.id) : cur))
      } else if (labelOf[row.origin]?.read) {
        try {
          await api.post(`/api/notifications/sources/${encodeURIComponent(row.origin)}/read`, { id: row.id }, { pool: poolOf(row.origin) })
          setBySource((cur) => {
            const s = cur[row.origin]
            return s ? { ...cur, [row.origin]: { items: withRead(s.items, (x) => x.id === row.id), unread: Math.max(0, s.unread - 1) } } : cur
          })
        } catch { /* the link still opens */ }
      }
    }
    setOpen(false)
    if (row.link) navigate(row.link)
  }
  const go = (path: string) => { setOpen(false); navigate(path) }
  const badge = badgeText(unread)

  return (
    <Wrap ref={triggerRef} className={className}>
      <span onClick={toggle} style={{ display: 'inline-flex', position: 'relative' }}>
        {children(open)}
        {badge && <Badge>{badge}</Badge>}
      </span>
      {open && (
        <PortalPanel triggerRef={triggerRef} maxWidth={380} minWidth={380} roomBelow={420} onDismiss={() => setOpen(false)}>
          <Panel>
            <PanelHeader>
              <span className="title">{t('notifications.title')}</span>
              {unread > 0 && <HeaderBtn type="button" onClick={() => void markAll()}>{t('notifications.markAllRead')}</HeaderBtn>}
              <HeaderBtn type="button" title={t('notifications.refresh')} aria-label={t('notifications.refresh')} onClick={reload}><RefreshCw size={12} /></HeaderBtn>
            </PanelHeader>
            <ListBody>
              {own === null ? <Empty>{t('common.loading')}</Empty>
                : rows.length === 0 ? <Empty>{t('notifications.empty')}</Empty>
                : rows.map((r) => (
                  <Row key={r.key} type="button" $unread={!r.read} onClick={() => void openOne(r)}>
                    <RowTop>
                      <Dot $on={!r.read} /><Subject>{r.subject}</Subject>
                      <Whose $app={r.origin !== LIBERTY}>{r.tag}</Whose><When>{relative(r.at)}</When>
                    </RowTop>
                    {r.line && <Line>{r.line}</Line>}
                    {(r.meta || r.actions) && (
                      <Meta>
                        {r.meta && <span className="facts">{r.meta}</span>}
                        {r.actions && (r.actions.failed > 0
                          ? <span className="red">{t('notifications.actionsFailed', { failed: r.actions.failed, count: r.actions.ran })}</span>
                          : <span className="green">{t('notifications.actionsRan', { count: r.actions.ran })}</span>)}
                      </Meta>
                    )}
                  </Row>
                ))}
            </ListBody>
            <PanelFooter>
              <FooterLink type="button" onClick={() => go('/notifications')}>{t('notifications.viewAll')}</FooterLink>
              {sources.filter((s) => s.inbox).map((s) => (
                <FooterLink key={s.app} type="button" onClick={() => go(s.inbox as string)}>{t('notifications.inboxOf', { label: s.label })}</FooterLink>
              ))}
            </PanelFooter>
          </Panel>
        </PortalPanel>
      )}
    </Wrap>
  )
}

export { Bell as BellIcon }
