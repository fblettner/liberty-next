// Shared "Find usages" modal — every Settings editor surfaces a button that opens this with
// {kind, name, scope?}. Hits POST /admin/find-usages, groups results by type, renders each
// usage as a clickable row that deep-links to the editor that owns the referencing config
// (the editor's Liberty Next page, `/liberty/<editor>?app=...&screen=...`, read by the editor on mount).
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import styled from '@emotion/styled'
import { ArrowUpRight, Search, AlertCircle } from 'lucide-react'
import { api, ApiError } from '../../api/client'
import { Banner, Button, Modal, ModalBody, ModalFooter, ModalHeader, Overlay, SpinnerRing, Mono } from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'
import { libertyPath, type LibertyPage } from '../../services/libertyMenu'

export interface Usage {
  type: string
  label: string
  deep_link: Record<string, unknown>
}

interface UsagesResponse {
  kind: string
  name: string
  scope: string | null
  usages: Usage[]
  count: number
}

export interface FindUsagesTarget {
  kind: string                 // e.g. 'dictionary_entry' | 'query' | 'connector' | 'screen' | 'menu_item' | 'pool' | 'chart' | 'lookup' | 'sequence' | 'enum' | 'api_endpoint'
  name: string
  scope?: string               // 'shared' for dictionary, <connector> for query / api_endpoint / chart, <app> for screen / menu_item; ignored otherwise
  /** What to call the entity in the modal title — defaults to ``<kind> <name>`` (e.g. ``dictionary entry USR_ID``). */
  label?: string
}

const Header = styled(ModalHeader)`
  display: flex; align-items: center; gap: 8px;
  & .count { color: ${colors.text.muted}; font-family: ${fonts.mono}; font-size: ${fontSize.sm}; }
`
const Body = styled(ModalBody)`max-height: min(70vh, 640px); overflow-y: auto;`
const Empty = styled.div`color: ${colors.text.muted}; padding: 16px; text-align: center;`
const Group = styled.div`margin-bottom: 14px; &:last-child { margin-bottom: 0; }`
const GroupHead = styled.div`
  font-size: ${fontSize.micro}; font-weight: 700; text-transform: uppercase; letter-spacing: 0.07em;
  color: ${colors.text.muted}; padding: 6px 4px;
`
const Row = styled.button`
  display: flex; align-items: center; gap: 10px; width: 100%;
  padding: 8px 10px; margin: 2px 0; border-radius: ${radius.md};
  border: 1px solid ${colors.border}; background: ${colors.bg.input};
  color: ${colors.text.secondary}; font-family: ${fonts.sans}; font-size: ${fontSize.sm};
  text-align: left; cursor: pointer;
  & .label { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & svg { flex-shrink: 0; opacity: 0.55; }
  &:hover { background: ${colors.blue.bg}; border-color: ${colors.blue.border}; color: ${colors.text.primary}; }
  &:hover svg { opacity: 1; color: ${colors.blue.main}; }
`

// Friendly group titles. Falls back to the raw type name (snake_case) when missing — better
// than dropping the row entirely if the backend grows a new usage type before this map.
const TYPE_TITLES: Record<string, string> = {
  screen_column_dd: 'Screen columns',
  connector_column_dd: 'Connector query columns',
  prompt_field_dd: 'Prompt fields',
  sequence_dd_id: 'Sequences (dd_id)',
  lookup_return_param: 'Lookup return params',
  entry_rules_values: 'Dictionary entries (rules_values)',
  screen_column_rules_values: 'Screen columns (rule override)',
  screen_column_rules_when: 'Screen columns (conditional rule)',
  screen_read_query: 'Screens (read query)',
  screen_update_query: 'Screens (update query)',
  screen_insert_query: 'Screens (insert query)',
  screen_delete_query: 'Screens (delete query)',
  column_group_update_query: 'Column groups (update query)',
  column_group_insert_query: 'Column groups (insert query)',
  column_group_delete_query: 'Column groups (delete query)',
  action_run_query: 'Actions (run_query)',
  action_navigate_to: 'Actions (navigate)',
  lookup_query: 'Lookups (query)',
  sequence_query: 'Sequences (query)',
  sequence_previous_query: 'Sequences (previous_query)',
  export_sheet_query: 'Excel export sheets',
  chart_query: 'Charts',
  dashboard_widget_query: 'Dashboard widgets',
  nomaflow_step_query: 'Jobs (a step)',
  nomaflow_param_choices: 'Jobs (a run parameter\'s choices)',
  explorer_entity_query: 'Explorer models (an entity)',
  notification_action_query: 'Notification rules (action)',
  ai_playbook_query: 'Assistant playbooks (named in the text)',
  dictionary_scan_query: 'Dictionary scan',
  code_query: 'Applications\' code (read by its name)',
  screen_connector: 'Screens',
  nested_tab_connector: 'Nested tabs',
  action_connector: 'Actions',
  lookup_connector: 'Lookups',
  sequence_connector: 'Sequences',
  menu_connector: 'Menu items',
  chart_connector: 'Charts',
  dashboard_widget_connector: 'Dashboard widgets',
  dashboard_connector: 'Dashboards',
  export_sheet_connector: 'Excel export sheets',
  nomaflow_step_connector: 'Jobs (a step)',
  explorer_entity_connector: 'Explorer models (an entity)',
  notification_action_connector: 'Notification rules (action)',
  ai_playbook_connector: 'Assistant playbooks (named in the text)',
  menu_target_screen: 'Menu items',
  nested_table_screen: 'Parent screens (nested_table)',
  action_navigate_screen: 'Actions (navigate)',
  action_api_call: 'Actions (call_api)',
  screen_read_endpoint: 'Screens (read)',
  screen_save_endpoint: 'Screens (save)',
  lookup_endpoint: 'Lookups',
  notification_action_endpoint: 'Notification rules (action)',
  ai_playbook_endpoint: 'Assistant playbooks (named in the text)',
  connector_pool: 'Connectors (pool)',
  connector_home: 'Connector home',
  screen_chart_id: 'Screens (chart_id)',
  dashboard_widget_chart: 'Dashboard widgets (chart ref)',
}

function groupUsages(usages: Usage[]): Array<{ type: string; title: string; rows: Usage[] }> {
  const buckets = new Map<string, Usage[]>()
  for (const u of usages) {
    if (!buckets.has(u.type)) buckets.set(u.type, [])
    buckets.get(u.type)!.push(u)
  }
  return [...buckets.entries()]
    .sort(([a], [b]) => (TYPE_TITLES[a] ?? a).localeCompare(TYPE_TITLES[b] ?? b))
    .map(([type, rows]) => ({ type, title: TYPE_TITLES[type] ?? type, rows }))
}

// Translate a deep_link payload into the editor's Liberty Next page URL the navigate hook can push. Mirrors the
// cross-link patterns the editors already understand (ScreensBuilder consumes ?app= + ?screen=,
// ConnectorsBuilder consumes ?connector= + ?query=, …). Returns null when we don't know how
// to route (the row falls back to a no-op click).
const editorUrl = (page: LibertyPage, qp: URLSearchParams): string => libertyPath(page) + (qp.toString() ? `?${qp.toString()}` : '')

export function deepLinkToUrl(link: Record<string, unknown>): string | null {
  const editor = String(link.editor || '')
  const qp = new URLSearchParams()
  if (editor === 'screens') {
    if (link.app) qp.set('app', String(link.app))
    if (link.screen) qp.set('screen', String(link.screen))
    return editorUrl('screens', qp)
  }
  if (editor === 'connectors') {
    if (link.connector) qp.set('connector', String(link.connector))
    if (link.query) qp.set('query', String(link.query))
    return editorUrl('connectors', qp)
  }
  if (editor === 'dictionary') {
    if (link.kind) qp.set('kind', String(link.kind))
    if (link.scope) qp.set('scope', String(link.scope))
    if (link.name) qp.set('name', String(link.name))
    return editorUrl('dictionary', qp)
  }
  if (editor === 'menus') {
    if (link.app) qp.set('app', String(link.app))
    if (link.item) qp.set('item', String(link.item))
    return editorUrl('menus', qp)
  }
  if (editor === 'charts') {
    if (link.scope) qp.set('scope', String(link.scope))
    if (link.chart) qp.set('chart', String(link.chart))
    return editorUrl('charts', qp)
  }
  if (editor === 'dashboards') {
    if (link.dashboard) qp.set('dashboard', String(link.dashboard))
    return editorUrl('dashboards', qp)
  }
  // Editors without a selection parameter (the Impact view's other kinds): the page itself.
  if (editor === 'code') return link.app ? `/liberty/applications/${encodeURIComponent(String(link.app))}` : null
  if (editor === 'jobs') return link.job ? `/nomaflow/jobs/${encodeURIComponent(String(link.job))}` : '/nomaflow'
  if (editor === 'pools' || editor === 'actions' || editor === 'explorer' || editor === 'notifications' || editor === 'ai') return editorUrl(editor, qp)
  return null
}

export function FindUsagesModal({
  target, onClose,
}: { target: FindUsagesTarget; onClose: () => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [response, setResponse] = useState<UsagesResponse | null>(null)

  useEffect(() => {
    let cancelled = false
    setLoading(true); setError(null); setResponse(null)
    api.post<UsagesResponse>('/admin/find-usages', { kind: target.kind, name: target.name, scope: target.scope })
      .then((r) => { if (!cancelled) setResponse(r) })
      .catch((e) => { if (!cancelled) setError(e instanceof ApiError ? e.message : String(e)) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [target.kind, target.name, target.scope])

  const groups = useMemo(() => groupUsages(response?.usages ?? []), [response])

  const titleEntity = target.label ?? `${target.kind} ${target.name}${target.scope && target.scope !== 'shared' ? ` (${target.scope})` : ''}`

  return (
    <Overlay onClick={onClose}>
      <Modal onClick={(e) => e.stopPropagation()} style={{ width: 'min(640px, 96vw)' }}>
        <Header>
          <Search size={16} />
          <span>{t('findUsages.title')}</span>
          <span className="count">· {titleEntity}</span>
          {response && (
            <span className="count" style={{ marginLeft: 'auto' }}>
              {t('findUsages.count', { count: response.count })}
            </span>
          )}
        </Header>
        <Body>
          {loading && <div style={{ padding: 20, textAlign: 'center' }}><SpinnerRing size={16} thickness={2} /></div>}
          {error && <Banner $tone="error"><AlertCircle size={14} style={{ marginRight: 6, verticalAlign: -2 }} />{error}</Banner>}
          {!loading && !error && response && response.usages.length === 0 && (
            <Empty>
              {t('findUsages.empty')}
              {' '}
              <span style={{ display: 'block', fontSize: fontSize.micro, marginTop: 8 }}>
                {t('findUsages.reloadHint')}
              </span>
            </Empty>
          )}
          {!loading && !error && response && response.usages.length > 0 && (
            <>
              {groups.map((g) => (
                <Group key={g.type}>
                  <GroupHead>{g.title} · {g.rows.length}</GroupHead>
                  {g.rows.map((u, i) => {
                    const url = deepLinkToUrl(u.deep_link)
                    const onClick = () => {
                      if (url) { navigate(url); onClose() }
                    }
                    return (
                      <Row key={`${u.type}-${i}`} onClick={onClick} title={url ?? ''}>
                        <Mono>{u.label}</Mono>
                        {url && <ArrowUpRight size={14} />}
                      </Row>
                    )
                  })}
                </Group>
              ))}
            </>
          )}
        </Body>
        <ModalFooter>
          <Button $size="sm" $variant="ghost" onClick={onClose}>{t('common.close')}</Button>
        </ModalFooter>
      </Modal>
    </Overlay>
  )
}

export default FindUsagesModal
