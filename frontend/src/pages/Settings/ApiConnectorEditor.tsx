// Dedicated editor for a single API connector — replaces the SchemaNavigator path for
// ``[connectors.<name>]`` where ``type = "api"``. Five top-level tabs:
//
//   * **Connection** — base URL, timeout, SSL verify, default headers.
//   * **Authentication** — method picker + only the fields that method actually uses (OAuth2's
//     token endpoint section appears only when method is OAuth2 / JWT, etc.).
//   * **Environments** — the pool this server serves + one server per other pool (AIS per JDE
//     environment; ApiEnvironmentsTab).
//   * **Endpoints** — collapsible list, one editor per endpoint (method / path / headers /
//     body / query params / response field / response mappings / parameters table).
//   * **Webhooks** — placeholder for the inbound-webhook slice (Phase 9 follow-up).
//   * **Test** — pick an endpoint, fill the {{placeholder}} values, hit Run, see the result
//     (status / URL / body / extracted / mapped). Runs the *in-progress* config — does not
//     save first — through ``POST /admin/config/api/test``.
//
// Why not SchemaForm: the form for ApiConnectorConfig has 20+ fields, most of them only
// relevant for one auth method or one content type; SchemaForm renders them all flat in
// per-x_group tabs. nomaubl's editor scopes the fields per method + groups them
// semantically (Connection / Authentication / Endpoints) so the operator sees only what's
// useful. The Test tab here mirrors nomaubl's — pick the endpoint, parameters appear
// automatically with each declared name/label/default, click Run.
import { ParamLookupFields } from './ParamLookupFields'
import { Fragment, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import { FlowCanvas, FlowRows } from './flowKit'
import { Activity, ChevronDown, ChevronRight, Plus, RefreshCw, Trash2, Wand2, Tag, LogIn, LogOut, Send, Globe, KeyRound, Server, Layers, Bell, Play, Maximize2, FileDown } from 'lucide-react'
import { EditorModalShell } from '../../common/EditorModalShell'
import StageStrip from '../../common/StageStrip'
import { apiFigures } from '../../services/connectorFigures'
import { api, ApiError } from '../../api/client'
import {
  Banner, Button, CallableSelect, Checkbox, FrameworkEnumsContext, Input, Row, SearchSelect, SearchSelectMulti, SpinnerRing, Stack, StringMapEditor, useModals, PasswordInput,
  type SearchSelectOption,
} from '../../common'
import { StringListEditor } from '../../common/SchemaForm'
import { EndpointGeneratorModal, type EndpointGeneratorDef } from './EndpointGeneratorModal'
import { EndpointExportModal, type EndpointExportDef } from './EndpointExportModal'
import { mergeGenerated, type GeneratedEndpoint, mergeModified, rowKeys } from '../../services/endpointRefresh'
import { colors, fontSize, fonts, radius } from '../../theme'
import { EndpointBody, EndpointCard, EndpointHead, FieldRow, Hint, SectionHead } from './apiEditorAtoms'
import ApiEnvironmentsTab from './ApiEnvironmentsTab'
import { useServerPools } from './serverPools'
import type { ApiTarget, SqlPools } from '../../services/apiTargets'
import { actingValue, endpointActs } from '../../services/actingUser'
import { datesSentAsGiven } from '../../services/apiDates'
import { ApiDateFormat } from './ApiDateFormat'
import { keptFromText } from '../../services/apiSession'

// ── shape of a parsed [connectors.<name>] dict for type=api ────────────────────────────────
//
// Matches what ``ApiConnectorConfig`` in :mod:`liberty.connectors.config` emits with default
// keys dropped. Every field is optional at the editor surface — newly-added connectors start
// with just ``type`` + ``base_url``.

export type Endpoint = {
  name: string
  label?: string | null
  description?: string | null
  group?: string | null
  method?: string
  path?: string
  headers?: Record<string, string>
  query_params?: Record<string, string>
  body?: string | null
  content_type?: string
  /** The endpoint changes something on the server: the assistant calls it only through its write tool. */
  writable?: boolean
  /** Seconds this endpoint's call may take, in place of the connector's timeout (blank: the connector's). */
  timeout?: number | null
  /** The largest answer this endpoint takes, in MB: a larger one fails the call (blank: no limit). */
  max_answer_mb?: number | null
  /** Set by "Create from…": what the endpoint was built from, for "Refresh from the server". */
  source?: { generator: string; candidate: string; options?: Record<string, unknown> } | null
  response_field?: string | null
  /** Where the server puts its errors when it answers 200 all the same: something there = the call failed. */
  /** A screen can read the endpoint: where its rows are, how their keys become columns, the titles, the "more" flag. */
  rows_field?: string | null
  row_map?: Record<string, string> | null
  labels_field?: string | null
  more_field?: string | null
  /** The server's refusals that mean "no rows" (part of its error, or its HTTP status). */
  empty_on?: string[] | null
  limit_param?: string | null
  /** What the server can do with a list: say its total, sort, take a filter's operator. */
  total_field?: string | null
  page_param?: string | null
  sort_param?: string | null
  sort_dir_param?: string | null
  sort_asc?: string
  sort_desc?: string
  sort_map?: Record<string, string> | null
  filter_op_suffix?: string | null
  filter_ops?: Record<string, string> | null
  skip_blank_query?: boolean
  /** The call names the signed-in user in the connector's acting-user header: yes / no, or (absent) as the connector says. */
  acting_user?: boolean | null
  callable?: string | null
  action?: string | null
  error_fields?: string[] | null
  /** Where the server puts its warnings: reported with the answer, the call stands. */
  warning_fields?: string[] | null
  /** Where the server says in words what it did: shown after a screen's save. */
  message_field?: string | null
  response_map?: Record<string, string>
  params?: Array<{ name: string; label?: string | null; default?: string | null; help?: string | null; example?: string | null; choices?: string[] | null; type?: 'text' | 'date' | 'rows' | null; required?: boolean; lookup?: string | null; lookup_connector?: string | null; lookup_binds?: Record<string, string> | null }>
}

export type ApiConnector = {
  type: 'api'
  licensed?: boolean
  applications?: string[]
  licensed_with?: string[]
  /** The application package that delivers it (``plugins/<app>``): it travels with that application. */
  package?: string | null
  show_in_switcher?: boolean
  home?: string | null
  /** A different home page for the users of a role: {role: menu entry}. */
  home_by_role?: Record<string, string>
  /** The HTTP server pool the connector names: its address, account and secrets are then the pool's. */
  server?: string | null
  base_url?: string
  timeout?: number                                          // seconds (Pydantic side)
  /** A boolean, or an environment reference (``${JDE_AIS_VERIFY_SSL:-true}``) resolved by the server. */
  verify_ssl?: boolean | string
  /** How the server reads a date (MM/dd/yyyy…): the variables of type date are written so. */
  date_format?: string | null
  /** Blank date format: the application's function that asks the server how it reads a date. */
  date_format_from?: string | null
  default_headers?: Record<string, string>
  auth_type?: 'none' | 'basic' | 'bearer' | 'api_key' | 'oauth2' | 'user_jwt'
  auth_username?: string | null
  auth_password?: string | null
  auth_token?: string | null
  auth_api_key_header?: string
  auth_token_endpoint?: string | null
  auth_token_field?: string | null
  auth_token_body?: string | null
  auth_token_content_type?: string
  auth_token_headers?: Record<string, string>
  auth_token_ttl?: number                                   // seconds (Pydantic side)
  /** The header the token is sent in, the token alone (JD Edwards AIS: jde-AIS-Auth); blank = Authorization: Bearer. */
  auth_token_header?: string | null
  /** The answers that mean the token has ended: signed in again, the call made once more (AIS: 444). */
  auth_token_refresh_on?: number[]
  // user_jwt: each call made as the signed-in user, with a token the connector signs
  auth_jwt_key?: string | null
  auth_jwt_certificate?: string | null
  auth_jwt_algorithm?: 'RS256' | 'RS384' | 'RS512'
  auth_jwt_user_attribute?: string
  auth_jwt_uppercase?: boolean
  auth_jwt_claim?: string
  auth_jwt_issuer?: string | null
  auth_jwt_audience?: string | null
  auth_jwt_ttl?: number                                     // seconds
  auth_jwt_fallback?: 'refuse' | 'service'
  // the acting user: a header naming the signed-in user, beside the connector's own sign-in
  acting_user_header?: string | null
  acting_user_key?: string | null
  acting_user_algorithm?: 'HS256' | 'HS384' | 'HS512' | 'RS256' | 'RS384' | 'RS512'
  acting_user_attribute?: string
  acting_user_claim?: string
  acting_user_uppercase?: boolean
  acting_user_ttl?: number                                  // seconds
  /** Every call names the signed-in user, not only the endpoints marked (an endpoint may say no). */
  acting_user_all?: boolean
  /** Liberty roles never named to the server: their holders' calls go as the connector's own account, on every endpoint. */
  acting_user_skip_roles?: string[]
  /** Liberty superusers never named either. */
  acting_user_skip_superusers?: boolean
  /** A session on the server (``{{session}}`` in an endpoint): the endpoint that starts it, where its answer gives it,
   *  the endpoint that ends it — one session per run of a shared action, ended when the run ends. */
  session_start?: string | null
  session_field?: string | null
  session_end?: string | null
  /** What the session keeps from each answer for the next call: {name: dot-path}, read as {{session.<name>}}. */
  session_keep?: Record<string, string>
  endpoints?: Endpoint[]
  /** Ways to create an endpoint from what the server describes — the Endpoints tab's "Create from…". */
  generators?: EndpointGeneratorDef[]
  /** Ways to write an endpoint as files another tool imports — an endpoint's "Export…". */
  exports?: EndpointExportDef[]
  /** The pool (environment) this server serves; ``targets`` = one server per other pool. */
  pool?: string | null
  targets?: Record<string, ApiTarget>
}

interface ApiConnectorEditorProps {
  name: string
  value: ApiConnector
  /** Does this connector have a menu in menus.toml? An API connector only appears in the app
   *  switcher when (a) ``show_in_switcher`` isn't false AND (b) it has a menu — without a menu
   *  the workspace can't render anything when it's picked, so the runtime filters it out. The
   *  editor uses this to flag the misleading "enabled but invisible" state. */
  hasMenu?: boolean
  /** The framework itself requires a licence for this connector: the box is ticked and cannot be changed. */
  licenceLocked?: boolean
  /** Every SQL connector's pools — the Environments tab lists the environments without a server. */
  sqlConnectors?: SqlPools[]
  onChange: (next: ApiConnector) => void
  /** A link asked for "Create from…" (services/deepLinks.ts): the endpoints open, the dialog on this generator
   *  and text; `n` changes with each ask. */
  openGenerator?: { generator?: string; query?: string; n: number } | null
  /** A link asked for one endpoint (the Dictionary's "edit" on a lookup read from an endpoint): the endpoints
   *  open on it; `n` changes with each ask. */
  openEndpoint?: { name: string; n: number } | null
}

// ── small styled atoms (matches the screenshot's borderless look) ──────────────────────────
// A wider control area used for textareas — drops the label-aligned center for top-align.
const FieldRowTop = FieldRow
const Textarea = styled.textarea`
  width: 100%; min-height: 80px; padding: 8px 10px; border: 1px solid ${colors.border};
  background: ${colors.bg.input}; color: ${colors.text.primary}; border-radius: ${radius.sm};
  font-family: ${fonts.mono}; font-size: ${fontSize.sm}; resize: vertical;
  &:focus { outline: none; border-color: ${colors.blue.border}; }
`
const MethodPill = styled.span<{ $tone: string }>`
  display: inline-block; padding: 2px 8px; border-radius: ${radius.sm};
  background: ${colors.bg.card}; color: ${colors.blue.main};
  font-size: ${fontSize.micro}; font-weight: 600; min-width: 44px; text-align: center;
  margin-right: 8px;
`
const ParamHelp = styled.div`
  grid-column: 1 / -1; color: ${colors.text.muted}; font-size: ${fontSize.micro}; padding: 0 2px 6px; white-space: pre-wrap; word-break: break-word;
`
const GroupHead = styled.button`
  display: flex; align-items: center; gap: 8px; width: 100%; margin-top: 6px; padding: 4px 2px;
  background: none; border: none; border-bottom: 1px solid ${colors.border}; cursor: pointer; text-align: left;
  font-family: ${fonts.sans}; font-size: ${fontSize.sm}; font-weight: 600; color: ${colors.text.secondary};
  & .count { font-weight: 400; color: ${colors.text.muted}; }
`
const WritesTag = styled.span`
  font-family: ${fonts.sans}; font-size: ${fontSize.micro}; color: ${colors.orange.main};
  border: 1px solid ${colors.orange.main}; border-radius: 999px; padding: 0 7px; margin-left: 4px;
`
const GeneratorRow = styled.div`
  display: grid; grid-template-columns: 1fr 1.4fr 2fr 2fr auto; gap: 10px; padding: 2px 0;
`
const MapRow = styled.div`
  display: grid; grid-template-columns: 1fr 2fr auto; gap: 10px; padding: 4px 0;
`
const TestParamRow = styled.div`
  display: grid; grid-template-columns: 1fr 2fr; gap: 16px; padding: 4px 0;
`
const ResultBox = styled.pre`
  background: ${colors.bg.input}; border: 1px solid ${colors.border}; border-radius: ${radius.sm};
  padding: 12px; font-family: ${fonts.mono}; font-size: ${fontSize.sm}; color: ${colors.text.primary};
  white-space: pre-wrap; word-break: break-word; max-height: 360px; overflow-y: auto;
  margin: 0;
`

// ── headers / query-params helpers ────────────────────────────────────────────────────────
// nomaubl-style display: ``Key:Value;Key:Value`` for headers, ``key=val&key=val`` for query
// params. Pydantic side stores plain dicts — we convert at the editing surface so the
// operator types the compact form they're used to.
const headersToString = (h: Record<string, string> | undefined): string =>
  Object.entries(h ?? {}).map(([k, v]) => `${k}:${v}`).join(';')
const headersFromString = (s: string): Record<string, string> => {
  const out: Record<string, string> = {}
  for (const part of (s || '').split(';')) {
    const trimmed = part.trim()
    if (!trimmed) continue
    const colon = trimmed.indexOf(':')
    if (colon < 0) continue                                  // skip malformed pairs (operator's still typing)
    const k = trimmed.slice(0, colon).trim()
    const v = trimmed.slice(colon + 1).trim()
    if (k) out[k] = v
  }
  return out
}
const queryToString = (q: Record<string, string> | undefined): string =>
  Object.entries(q ?? {}).map(([k, v]) => `${k}=${v}`).join('&')
const queryFromString = (s: string): Record<string, string> => {
  const out: Record<string, string> = {}
  for (const part of (s || '').split('&')) {
    const trimmed = part.trim()
    if (!trimmed) continue
    const eq = trimmed.indexOf('=')
    if (eq < 0) { out[trimmed] = ''; continue }
    const k = trimmed.slice(0, eq).trim()
    const v = trimmed.slice(eq + 1)
    if (k) out[k] = v
  }
  return out
}

// ── main component ─────────────────────────────────────────────────────────────────────────
type TabKey = 'connection' | 'auth' | 'environments' | 'endpoints' | 'webhooks' | 'test'

export default function ApiConnectorEditor({ name, value, hasMenu, licenceLocked, sqlConnectors, onChange, openGenerator, openEndpoint }: ApiConnectorEditorProps) {
  const { t } = useTranslation()
  const [tab, setTab] = useState<TabKey>('connection')
  const fig = apiFigures(value as unknown as Record<string, unknown>)
  // Reset to the Connection tab when the operator switches connectors — otherwise they may
  // be left looking at the Test tab of a different connector's data.
  const askedN = openGenerator?.n ?? openEndpoint?.n
  // eslint-disable-next-line react-hooks/exhaustive-deps -- on another connector; a link's ask is the effect below
  useEffect(() => { setTab(askedN ? 'endpoints' : 'connection') }, [name])
  useEffect(() => { if (askedN) setTab('endpoints') }, [askedN])

  // Generic per-field patch — preserves every other field on the connector. Drops the key
  // when the new value is null/undefined/empty so the saved TOML stays terse (matches the
  // /admin/config/connectors/parsed PUT's exclude-defaults convention).
  const patch = (p: Partial<ApiConnector>): void => {
    const next: Record<string, unknown> = { ...value }
    for (const [k, v] of Object.entries(p)) {
      if (v === undefined || v === null || v === '') delete next[k]
      else next[k] = v
    }
    onChange(next as ApiConnector)
  }

  return (
    <Stack gap={0}>
      {/* the connector as its stages, like a pool or a table: each card says what it holds, in orange what it lacks */}
      <StageStrip compact dense={tab === 'endpoints' || tab === 'test'} current={tab} onPick={(k) => setTab(k as TabKey)} stages={[
        { id: 'connection', tone: 'blue', icon: <Globe size={15} />, title: t('settings.api.tab.connection'),
          what: fig.host || t('settings.api.stage.noAddress'), warn: !fig.host },
        { id: 'auth', tone: 'purple', icon: <KeyRound size={15} />, title: t('settings.api.tab.authentication'),
          what: t(`settings.api.stage.auth.${fig.auth}`), more: fig.authMissing ? t(`settings.api.stage.missing.${fig.authMissing}`) : (value.auth_username ?? ''), warn: !!fig.authMissing },
        { id: 'environments', tone: 'green', icon: <Server size={15} />, title: t('settings.api.tab.environments'),
          what: fig.pool || t('settings.api.stage.anyEnvironment'), more: fig.targets ? t('settings.api.stage.targets', { n: fig.targets }) : '' },
        { id: 'endpoints', tone: 'green', icon: <Layers size={15} />, title: t('settings.api.tab.endpoints'),
          what: t('settings.connectors.fig.endpoints', { n: fig.endpoints }), more: fig.writable ? t('settings.api.stage.writable', { n: fig.writable }) : '' },
        { id: 'webhooks', tone: 'orange', icon: <Bell size={15} />, title: t('settings.api.tab.webhooks'), what: t('settings.api.stage.notYet') },
        { id: 'test', tone: 'orange', icon: <Play size={15} />, title: t('settings.api.tab.test'), what: t('settings.api.stage.tryIt') },
      ]} />
      {tab === 'connection' && <ConnectionTab connectorName={name} value={value} patch={patch} hasMenu={hasMenu} licenceLocked={licenceLocked} />}
      {tab === 'auth' && <AuthTab value={value} patch={patch} />}
      {tab === 'environments' && <ApiEnvironmentsTab value={value} patch={patch} sqlConnectors={sqlConnectors ?? []} />}
      {tab === 'endpoints' && <EndpointsTab connectorName={name} value={value} patch={patch} openGenerator={openGenerator} openEndpoint={openEndpoint} />}
      {tab === 'webhooks' && <WebhooksTab />}
      {tab === 'test' && <TestTab connectorName={name} value={value} />}
    </Stack>
  )
}

// ── Connection tab ─────────────────────────────────────────────────────────────────────────
function ConnectionTab({
  connectorName, value, patch, hasMenu, licenceLocked,
}: { connectorName: string; value: ApiConnector; patch: (p: Partial<ApiConnector>) => void; hasMenu?: boolean; licenceLocked?: boolean }) {
  const { t } = useTranslation()
  // Timeout displayed in milliseconds (nomaubl convention) — Pydantic stores seconds. Round
  // on display so a fractional second doesn't surprise the operator.
  const timeoutMs = value.timeout != null ? Math.round((value.timeout as number) * 1000) : 30000
  const servers = useServerPools()
  const [headersText, setHeadersText] = useState(headersToString(value.default_headers))
  // Re-sync the display string when the parent value changes (e.g. switching connectors).
  useEffect(() => { setHeadersText(headersToString(value.default_headers)) }, [value.default_headers])
  // App-level settings (show_in_switcher / home) — same as SQL connectors. Home options come
  // from the surrounding FrameworkEnumsContext (ConnectorsBuilder augments MENU_HOME_ITEMS for
  // the currently-selected connector).
  const enums = useContext(FrameworkEnumsContext)
  const homeOpts = ((enums?.MENU_HOME_ITEMS?.values ?? []) as Array<{ value: string; label: string; mono?: string }>)
  return (
    <Stack gap={4}>
      <SectionHead>{t('settings.api.app.section')}</SectionHead>
      <FieldRow>
        <label>{t('settings.api.app.showInSwitcher')}</label>
        {/* Effective state, not stored state. A connector only shows in the switcher when it has
            BOTH show_in_switcher != false AND a menu in menus.toml. Without a menu the runtime
            filters it out regardless, so the checkbox would lie if it reflected the stored flag
            alone. When there's no menu we show unchecked + disabled — operator can't toggle a
            no-op. The stored value is preserved (we never patch on the disabled click). */}
        <Checkbox
          checked={value.show_in_switcher !== false && hasMenu !== false}
          disabled={hasMenu === false}
          onChange={(v: boolean) => patch({ show_in_switcher: v ? undefined : false })}
          label={hasMenu === false
            ? 'disabled (no menu)'
            : value.show_in_switcher !== false ? 'enabled' : 'disabled'}
        />
      </FieldRow>
      <FieldRow>
        <label>{t('settings.api.app.home')}</label>
        <SearchSelect
          value={value.home ?? ''}
          options={homeOpts}
          onChange={(v) => patch({ home: v || null })}
          placeholder={t('common.pick')}
        />
      </FieldRow>
      {/* a different home page for the users of a role: the role and the menu entry are both picked */}
      <FieldRow>
        <label>{t('settings.api.app.homeByRole')}</label>
        <div data-api-home-by-role>
          <StringMapEditor
            keyEnum={enums?.ROLE_NAMES ?? { label: t('settings.api.app.role'), values: [] }}
            valueEnum={{ label: t('settings.api.app.home'), values: homeOpts }}
            value={value.home_by_role ?? {}}
            onChange={(v) => patch({ home_by_role: Object.keys(v).length ? v : undefined })}
          />
          <Hint>{t('settings.api.app.homeByRoleHint')}</Hint>
        </div>
      </FieldRow>
      <FieldRow>
        <label>{t('settings.api.app.licensed')}</label>
        <div data-api-licensed>
          <Checkbox
            checked={licenceLocked || value.licensed === true}
            disabled={licenceLocked}
            onChange={(v: boolean) => patch({ licensed: v ? true : undefined })}
            label={licenceLocked ? t('settings.api.app.licensedAlways') : t('settings.api.app.licensedLabel')}
          />
          <Hint>{t('settings.api.app.licensedHint')}</Hint>
        </div>
      </FieldRow>
      {/* the licensed applications this connector serves: it follows their licence */}
      <FieldRow>
        <label>{t('settings.api.app.applications')}</label>
        <div data-api-applications>
          <StringListEditor
            value={value.applications ?? []}
            options={(enums?.CONNECTOR_NAMES?.values ?? []) as Array<{ value: string; label: string; mono?: string }>}
            onChange={(v) => patch({ applications: v.length ? v : undefined })}
          />
          <Hint>{t('settings.api.app.applicationsHint')}</Hint>
        </div>
      </FieldRow>
      {/* the licensed applications this one is sold with: their licence unlocks it too */}
      {!licenceLocked && (
        <FieldRow>
          <label>{t('settings.api.app.licensedWith')}</label>
          <div data-api-licensed-with>
            <StringListEditor
              value={value.licensed_with ?? []}
              options={(enums?.CONNECTOR_NAMES?.values ?? []) as Array<{ value: string; label: string; mono?: string }>}
              onChange={(v) => patch({ licensed_with: v.length ? v : undefined })}
            />
            <Hint>{t('settings.api.app.licensedWithHint')}</Hint>
          </div>
        </FieldRow>
      )}
      {/* the application package that delivers it (a shared connection several applications read is given one) */}
      <FieldRow>
        <label>{t('settings.api.app.package')}</label>
        <div data-api-package>
          <SearchSelect sort allowCustom clearable value={value.package ?? ''}
            options={(enums?.CONNECTOR_NAMES?.values ?? []) as Array<{ value: string; label: string }>}
            anyLabel={t('settings.api.app.packageNone')} placeholder={t('settings.api.app.packageNone')}
            onChange={(v) => patch({ package: v || undefined })} />
          <Hint>{t('settings.api.app.packageHint')}</Hint>
        </div>
      </FieldRow>
      <SectionHead>{t('settings.api.connection.section')}</SectionHead>
      {/* the server: a pool (Liberty → Pools, kind HTTP server) that holds the address, the account and the
          secrets — or, for a connector that names none, the address written here */}
      <FieldRow>
        <label>{t('settings.api.connection.server')}</label>
        <div data-api-server>
          <SearchSelect sort allowCustom value={value.server ?? ''} options={servers} anyLabel={t('settings.api.connection.serverNone')} placeholder={t('settings.api.connection.serverNone')}
            onChange={(v) => patch({ server: v || undefined })} />
          <Hint>{value.server ? t('settings.api.connection.serverSetHint') : t('settings.api.connection.serverHint')}</Hint>
        </div>
      </FieldRow>
      {!value.server && (
      <FieldRow>
        <label>{t('settings.api.connection.baseUrl')}</label>
        <Input
          value={value.base_url ?? ''}
          onChange={(e) => patch({ base_url: e.target.value || undefined })}
          placeholder="https://api.example.com"
        />
      </FieldRow>
      )}
      <FieldRow>
        <label>{t('settings.api.connection.timeout')}</label>
        <Input
          type="number"
          value={String(timeoutMs)}
          onChange={(e) => {
            const ms = Number(e.target.value)
            patch({ timeout: Number.isFinite(ms) && ms > 0 ? ms / 1000 : undefined })
          }}
        />
      </FieldRow>
      {/* the date format, or the function detecting it (what it detects said under the blank field) */}
      <ApiDateFormat connectorName={connectorName} dateFormat={value.date_format} dateFormatFrom={value.date_format_from} onChange={patch} />
      {!value.server && (
      <FieldRow>
        <label>{t('settings.api.connection.sslVerify')}</label>
        {/* On / off, or an environment reference typed in (``${VAR:-true}``) — a per-install
            choice the shipped config leaves to the deployment; the reference is kept as written. */}
        <SearchSelect
          allowCustom
          value={typeof value.verify_ssl === 'string' ? value.verify_ssl : value.verify_ssl === false ? 'false' : 'true'}
          options={[
            { value: 'true', label: t('settings.api.connection.sslOn') },
            { value: 'false', label: t('settings.api.connection.sslOff') },
            ...(typeof value.verify_ssl === 'string' ? [{ value: value.verify_ssl, label: value.verify_ssl, mono: value.verify_ssl }] : []),
          ]}
          onChange={(v) => patch({ verify_ssl: v === 'false' ? false : v === 'true' || v === '' ? undefined : v })}
        />
      </FieldRow>
      )}
      <SectionHead>{t('settings.api.connection.defaultHeaders')}</SectionHead>
      <FieldRowTop>
        <label>{t('settings.api.connection.headers')}</label>
        <div>
          <Textarea
            value={headersText}
            onChange={(e) => {
              setHeadersText(e.target.value)
              patch({ default_headers: headersFromString(e.target.value) })
            }}
            placeholder="Content-Type:application/json"
          />
          <Hint>{t('settings.api.connection.headersHint')}</Hint>
        </div>
      </FieldRowTop>
    </Stack>
  )
}

// ── Authentication tab ─────────────────────────────────────────────────────────────────────
function AuthTab({
  value, patch,
}: { value: ApiConnector; patch: (p: Partial<ApiConnector>) => void }) {
  const { t } = useTranslation()
  const authType = value.auth_type ?? 'none'
  // Token TTL displayed in minutes (matches the screenshot's nomaubl convention). Pydantic
  // stores seconds. Convert on read + write.
  const ttlMin = value.auth_token_ttl != null ? Math.round((value.auth_token_ttl as number) / 60) : 55
  const [tokenHeadersText, setTokenHeadersText] = useState(headersToString(value.auth_token_headers))
  useEffect(() => { setTokenHeadersText(headersToString(value.auth_token_headers)) }, [value.auth_token_headers])
  const [refreshText, setRefreshText] = useState((value.auth_token_refresh_on ?? [401]).join(', '))
  useEffect(() => { setRefreshText((value.auth_token_refresh_on ?? [401]).join(', ')) }, [value.auth_token_refresh_on])
  const showUserJwt = authType === 'user_jwt'
  // the account, the password or token, the signing key and its certificate belong to the installation: when the
  // connector names a server pool they are the pool's, and only HOW it authenticates is set here
  const pooled = !!value.server
  // with a token per user, the account is the one used when no user can be named — shown when that is the choice
  const showCredentials = !pooled && (authType === 'basic' || authType === 'oauth2' || (showUserJwt && value.auth_jwt_fallback === 'service'))
  const showToken = !pooled && (authType === 'bearer' || authType === 'api_key')
  const showApiKeyHeader = authType === 'api_key'
  const showTokenEndpoint = authType === 'oauth2'
  // the roles of the auth store, for "never named": the surrounding builder's list, else asked here (typed when unreadable)
  const enums = useContext(FrameworkEnumsContext)
  const knownRoles = enums?.ROLE_NAMES?.values
  const [roleNames, setRoleNames] = useState<string[]>([])
  const acting = !!value.acting_user_header
  useEffect(() => {
    if (!acting || knownRoles?.length) return
    let on = true
    api.get<{ roles: { name: string }[] }>('/admin/access/roles').then((r) => { if (on) setRoleNames(r.roles.map((x) => x.name)) }).catch(() => undefined)
    return () => { on = false }
  }, [acting, knownRoles?.length])
  const roleOptions: SearchSelectOption[] = knownRoles?.length ? knownRoles.map((r) => ({ value: r.value, label: r.label }))
    : roleNames.map((r) => ({ value: r, label: r }))
  // what the session keeps from each answer, typed as ``name = path`` lines (kept as typed while editing)
  const [keepText, setKeepText] = useState(() => Object.entries(value.session_keep ?? {}).map(([k, v]) => `${k} = ${v}`).join('\n'))
  // the session's start / end: endpoints of this connector, by name
  const endpointOptions: SearchSelectOption[] = (value.endpoints ?? []).map((e) => e.name).filter(Boolean).sort()
    .map((n) => ({ value: n, label: n }))
  return (
    <Stack gap={4}>
      <SectionHead>{t('settings.api.auth.section')}</SectionHead>
      {pooled && authType !== 'none' && <Hint data-api-pooled>{t('settings.api.auth.pooledHint', { pool: value.server })}</Hint>}
      <FieldRow>
        <label>{t('settings.api.auth.method')}</label>
        <SearchSelect
          value={authType}
          options={[
            { value: 'none', label: t('settings.api.auth.methodNone') },
            { value: 'basic', label: t('settings.api.auth.methodBasic') },
            { value: 'bearer', label: t('settings.api.auth.methodBearer') },
            { value: 'api_key', label: t('settings.api.auth.methodApiKey') },
            { value: 'oauth2', label: t('settings.api.auth.methodOauth2') },
            { value: 'user_jwt', label: t('settings.api.auth.methodUserJwt') },
          ]}
          onChange={(v) => patch({ auth_type: (v as ApiConnector['auth_type']) ?? 'none' })}
        />
      </FieldRow>

      {showUserJwt && (
        <>
          <SectionHead>{t('settings.api.auth.userJwtSection')}</SectionHead>
          <Hint>{t('settings.api.auth.userJwtHint')}</Hint>
          {!pooled && (<>
          <FieldRowTop>
            <label>{t('settings.api.auth.jwtKey')}</label>
            <div>
              <PasswordInput value={value.auth_jwt_key ?? ''} onChange={(e) => patch({ auth_jwt_key: e.target.value || undefined })} placeholder="/etc/liberty/liberty-jde.key" />
              <Hint>{t('settings.api.auth.jwtKeyHint')}</Hint>
            </div>
          </FieldRowTop>
          <FieldRowTop>
            <label>{t('settings.api.auth.jwtCertificate')}</label>
            <div>
              <Input value={value.auth_jwt_certificate ?? ''} onChange={(e) => patch({ auth_jwt_certificate: e.target.value || undefined })} placeholder="/etc/liberty/liberty-jde.cer" />
              <Hint>{t('settings.api.auth.jwtCertificateHint')}</Hint>
            </div>
          </FieldRowTop>
          </>)}
          <FieldRowTop>
            <label>{t('settings.api.auth.jwtUserAttribute')}</label>
            <div>
              <Input value={value.auth_jwt_user_attribute ?? 'jde_user'} onChange={(e) => patch({ auth_jwt_user_attribute: e.target.value })} placeholder="jde_user" />
              <Hint>{t('settings.api.auth.jwtUserAttributeHint')}</Hint>
            </div>
          </FieldRowTop>
          <FieldRow>
            <label>{t('settings.api.auth.jwtUppercase')}</label>
            <SearchSelect value={value.auth_jwt_uppercase === false ? 'no' : 'yes'} onChange={(v) => patch({ auth_jwt_uppercase: v !== 'no' })}
              options={[{ value: 'yes', label: t('settings.api.auth.jwtUpper') }, { value: 'no', label: t('settings.api.auth.jwtAsWritten') }]} />
          </FieldRow>
          <FieldRowTop>
            <label>{t('settings.api.auth.jwtFallback')}</label>
            <div>
              <SearchSelect value={value.auth_jwt_fallback ?? 'refuse'} onChange={(v) => patch({ auth_jwt_fallback: (v as 'refuse' | 'service') || 'refuse' })}
                options={[{ value: 'refuse', label: t('settings.api.auth.jwtFallbackRefuse') }, { value: 'service', label: t('settings.api.auth.jwtFallbackService') }]} />
              <Hint>{t('settings.api.auth.jwtFallbackHint')}</Hint>
            </div>
          </FieldRowTop>
          <SectionHead>{t('settings.api.auth.jwtTokenSection')}</SectionHead>
          <FieldRow>
            <label>{t('settings.api.auth.jwtClaim')}</label>
            <Input value={value.auth_jwt_claim ?? 'sub'} onChange={(e) => patch({ auth_jwt_claim: e.target.value || 'sub' })} placeholder="sub" />
          </FieldRow>
          <FieldRow>
            <label>{t('settings.api.auth.jwtAlgorithm')}</label>
            <SearchSelect value={value.auth_jwt_algorithm ?? 'RS256'} onChange={(v) => patch({ auth_jwt_algorithm: (v as 'RS256' | 'RS384' | 'RS512') || 'RS256' })}
              options={['RS256', 'RS384', 'RS512'].map((a) => ({ value: a, label: a }))} />
          </FieldRow>
          <FieldRow>
            <label>{t('settings.api.auth.jwtIssuer')}</label>
            <Input value={value.auth_jwt_issuer ?? ''} onChange={(e) => patch({ auth_jwt_issuer: e.target.value || undefined })} />
          </FieldRow>
          <FieldRow>
            <label>{t('settings.api.auth.jwtAudience')}</label>
            <Input value={value.auth_jwt_audience ?? ''} onChange={(e) => patch({ auth_jwt_audience: e.target.value || undefined })} />
          </FieldRow>
          <FieldRow>
            <label>{t('settings.api.auth.jwtTtl')}</label>
            <Input type="number" min={30} max={3600} value={String(value.auth_jwt_ttl ?? 300)}
              onChange={(e) => { const n = Number(e.target.value); patch({ auth_jwt_ttl: Number.isFinite(n) && n >= 30 ? Math.min(n, 3600) : undefined }) }} />
          </FieldRow>
        </>
      )}

      {showCredentials && (
        <>
          <SectionHead>{t('settings.api.auth.credentials')}</SectionHead>
          <FieldRow>
            <label>{t('settings.api.auth.username')}</label>
            <Input
              value={value.auth_username ?? ''}
              onChange={(e) => patch({ auth_username: e.target.value || undefined })}
              placeholder={t('settings.api.auth.usernamePlaceholder')}
            />
          </FieldRow>
          <FieldRow>
            <label>{t('settings.api.auth.password')}</label>
            <PasswordInput
              value={value.auth_password ?? ''}
              onChange={(e) => patch({ auth_password: e.target.value || undefined })}
              placeholder={t('settings.api.auth.passwordPlaceholder')}
            />
          </FieldRow>
        </>
      )}

      {showToken && (
        <>
          <SectionHead>{t('settings.api.auth.token')}</SectionHead>
          <FieldRow>
            <label>{t('settings.api.auth.tokenLabel')}</label>
            <PasswordInput
              value={value.auth_token ?? ''}
              onChange={(e) => patch({ auth_token: e.target.value || undefined })}
              placeholder={t('settings.api.auth.tokenPlaceholder')}
            />
          </FieldRow>
        </>
      )}

      {showApiKeyHeader && (
        <FieldRow>
          <label>{t('settings.api.auth.apiKeyHeader')}</label>
          <Input
            value={value.auth_api_key_header ?? 'X-Api-Key'}
            onChange={(e) => patch({ auth_api_key_header: e.target.value || undefined })}
            placeholder="X-Api-Key"
          />
        </FieldRow>
      )}

      {showTokenEndpoint && (
        <>
          <SectionHead>{t('settings.api.auth.tokenEndpointSection')}</SectionHead>
          <FieldRow>
            <label>{t('settings.api.auth.tokenEndpoint')}</label>
            <Input
              value={value.auth_token_endpoint ?? ''}
              onChange={(e) => patch({ auth_token_endpoint: e.target.value || undefined })}
              placeholder="/v2/tokenrequest"
            />
          </FieldRow>
          <FieldRowTop>
            <label>{t('settings.api.auth.tokenField')}</label>
            <div>
              <Input
                value={value.auth_token_field ?? ''}
                onChange={(e) => patch({ auth_token_field: e.target.value || undefined })}
                placeholder="access_token"
              />
              <Hint>{t('settings.api.auth.tokenFieldHint')}</Hint>
            </div>
          </FieldRowTop>
          <FieldRowTop>
            <label>{t('settings.api.auth.tokenTtl')}</label>
            <div>
              <Input
                type="number"
                value={String(ttlMin)}
                onChange={(e) => {
                  const m = Number(e.target.value)
                  patch({ auth_token_ttl: Number.isFinite(m) && m > 0 ? m * 60 : undefined })
                }}
              />
              <Hint>{t('settings.api.auth.tokenTtlHint')}</Hint>
            </div>
          </FieldRowTop>
          <FieldRow>
            <label>{t('settings.api.auth.tokenContentType')}</label>
            <SearchSelect
              value={value.auth_token_content_type ?? 'application/json'}
              options={[
                { value: 'application/json', label: 'application/json' },
                { value: 'application/x-www-form-urlencoded', label: 'application/x-www-form-urlencoded' },
              ]}
              allowCustom
              onChange={(v) => patch({ auth_token_content_type: v || undefined })}
            />
          </FieldRow>
          <FieldRowTop>
            <label>{t('settings.api.auth.tokenBody')}</label>
            <div>
              <Textarea
                value={value.auth_token_body ?? ''}
                onChange={(e) => patch({ auth_token_body: e.target.value || undefined })}
                placeholder='{"deviceName":"ais"}'
              />
              <Hint>{t('settings.api.auth.tokenBodyHint')}</Hint>
            </div>
          </FieldRowTop>
          <FieldRowTop>
            <label>{t('settings.api.auth.tokenHeaders')}</label>
            <div>
              <Textarea
                value={tokenHeadersText}
                onChange={(e) => {
                  setTokenHeadersText(e.target.value)
                  patch({ auth_token_headers: headersFromString(e.target.value) })
                }}
                placeholder="customer-id:CUST123;X-Tenant:acme"
              />
              <Hint>{t('settings.api.auth.tokenHeadersHint')}</Hint>
            </div>
          </FieldRowTop>
          <FieldRowTop>
            <label>{t('settings.api.auth.tokenHeader')}</label>
            <div>
              <Input
                value={value.auth_token_header ?? ''}
                onChange={(e) => patch({ auth_token_header: e.target.value.trim() || undefined })}
                placeholder="Authorization: Bearer"
              />
              <Hint>{t('settings.api.auth.tokenHeaderHint')}</Hint>
            </div>
          </FieldRowTop>
          <FieldRowTop>
            <label>{t('settings.api.auth.tokenRefreshOn')}</label>
            <div>
              <Input
                value={refreshText}
                onChange={(e) => {
                  setRefreshText(e.target.value)
                  const codes = e.target.value.split(/[\s,;]+/).map(Number).filter((n) => Number.isInteger(n) && n >= 100 && n <= 999)
                  patch({ auth_token_refresh_on: codes.length ? codes : undefined })
                }}
                placeholder="401"
              />
              <Hint>{t('settings.api.auth.tokenRefreshOnHint')}</Hint>
            </div>
          </FieldRowTop>
        </>
      )}

      <SectionHead>{t('settings.api.auth.actingSection')}</SectionHead>
      <Hint>{t('settings.api.auth.actingHint')}</Hint>
      <FieldRowTop>
        <label>{t('settings.api.auth.actingHeader')}</label>
        <div>
          <Input value={value.acting_user_header ?? ''} onChange={(e) => patch({ acting_user_header: e.target.value || undefined })} placeholder="X-Acting-User" data-acting-header />
          <Hint>{t('settings.api.auth.actingHeaderHint')}</Hint>
        </div>
      </FieldRowTop>
      {!!value.acting_user_header && (<>
        <FieldRowTop>
          <label>{t('settings.api.auth.actingAll')}</label>
          <div>
            <SearchSelect value={value.acting_user_all ? 'all' : 'marked'} onChange={(v) => patch({ acting_user_all: v === 'all' ? true : undefined })} data-acting-all
              options={[{ value: 'marked', label: t('settings.api.auth.actingMarked') }, { value: 'all', label: t('settings.api.auth.actingEvery') }]} />
            <Hint>{t('settings.api.auth.actingAllHint')}</Hint>
          </div>
        </FieldRowTop>
        <FieldRowTop>
          <label>{t('settings.api.auth.actingSkipRoles')}</label>
          <div data-acting-skip-roles>
            <SearchSelectMulti sort allowCustom value={value.acting_user_skip_roles ?? []} options={roleOptions} placeholder={t('common.pick')}
              onChange={(v) => patch({ acting_user_skip_roles: v.length ? v : undefined })} />
            <Hint>{t('settings.api.auth.actingSkipRolesHint')}</Hint>
          </div>
        </FieldRowTop>
        <FieldRowTop>
          <label>{t('settings.api.auth.actingSkipSuperusers')}</label>
          <div>
            <SearchSelect value={value.acting_user_skip_superusers ? 'skip' : 'named'} onChange={(v) => patch({ acting_user_skip_superusers: v === 'skip' ? true : undefined })} data-acting-skip-superusers
              options={[{ value: 'named', label: t('settings.api.auth.actingSuperusersNamed') }, { value: 'skip', label: t('settings.api.auth.actingSuperusersSkipped') }]} />
            <Hint>{t('settings.api.auth.actingSkipSuperusersHint')}</Hint>
          </div>
        </FieldRowTop>
        {!pooled && (
          <FieldRowTop>
            <label>{t('settings.api.auth.actingKey')}</label>
            <div>
              <PasswordInput value={value.acting_user_key ?? ''} onChange={(e) => patch({ acting_user_key: e.target.value || undefined })} />
              <Hint>{t('settings.api.auth.actingKeyHint')}</Hint>
            </div>
          </FieldRowTop>
        )}
        <FieldRow>
          <label>{t('settings.api.auth.jwtAlgorithm')}</label>
          <SearchSelect value={value.acting_user_algorithm ?? 'HS256'} onChange={(v) => patch({ acting_user_algorithm: (v as ApiConnector['acting_user_algorithm']) || 'HS256' })}
            options={['HS256', 'HS384', 'HS512', 'RS256', 'RS384', 'RS512'].map((a) => ({ value: a, label: a }))} />
        </FieldRow>
        <FieldRowTop>
          <label>{t('settings.api.auth.jwtUserAttribute')}</label>
          <div>
            <Input value={value.acting_user_attribute ?? ''} onChange={(e) => patch({ acting_user_attribute: e.target.value })} />
            <Hint>{t('settings.api.auth.actingAttributeHint')}</Hint>
          </div>
        </FieldRowTop>
        <FieldRow>
          <label>{t('settings.api.auth.jwtUppercase')}</label>
          <SearchSelect value={value.acting_user_uppercase ? 'yes' : 'no'} onChange={(v) => patch({ acting_user_uppercase: v === 'yes' })}
            options={[{ value: 'no', label: t('settings.api.auth.jwtAsWritten') }, { value: 'yes', label: t('settings.api.auth.jwtUpper') }]} />
        </FieldRow>
        <FieldRow>
          <label>{t('settings.api.auth.jwtClaim')}</label>
          <Input value={value.acting_user_claim ?? 'sub'} onChange={(e) => patch({ acting_user_claim: e.target.value || 'sub' })} placeholder="sub" />
        </FieldRow>
        <FieldRow>
          <label>{t('settings.api.auth.jwtTtl')}</label>
          <Input type="number" min={30} max={3600} value={String(value.acting_user_ttl ?? 300)}
            onChange={(e) => { const n = Number(e.target.value); patch({ acting_user_ttl: Number.isFinite(n) && n >= 30 ? Math.min(n, 3600) : undefined }) }} />
        </FieldRow>
      </>)}

      <SectionHead>{t('settings.api.auth.sessionSection')}</SectionHead>
      <Hint>{t('settings.api.auth.sessionHint')}</Hint>
      <FieldRowTop>
        <label>{t('settings.api.auth.sessionStart')}</label>
        <div data-session-start>
          <SearchSelect value={value.session_start ?? ''} options={endpointOptions} placeholder={t('settings.api.auth.sessionNone')}
            onChange={(v) => patch({ session_start: v || undefined })} />
          <Hint>{t('settings.api.auth.sessionStartHint')}</Hint>
        </div>
      </FieldRowTop>
      {!!value.session_start && (<>
        <FieldRowTop>
          <label>{t('settings.api.auth.sessionField')}</label>
          <div>
            <Input value={value.session_field ?? ''} onChange={(e) => patch({ session_field: e.target.value || undefined })} placeholder="userInfo.token" data-session-field />
            <Hint>{t('settings.api.auth.sessionFieldHint')}</Hint>
          </div>
        </FieldRowTop>
        <FieldRowTop>
          <label>{t('settings.api.auth.sessionKeep')}</label>
          <div>
            <Textarea value={keepText} placeholder={'stackId = stackId\nstateId = stateId'} data-session-keep
              onChange={(e) => { setKeepText(e.target.value); const kept = keptFromText(e.target.value); patch({ session_keep: Object.keys(kept).length ? kept : undefined }) }} />
            <Hint>{t('settings.api.auth.sessionKeepHint')}</Hint>
          </div>
        </FieldRowTop>
        <FieldRowTop>
          <label>{t('settings.api.auth.sessionEnd')}</label>
          <div data-session-end>
            <SearchSelect value={value.session_end ?? ''} options={endpointOptions} placeholder={t('settings.api.auth.sessionNone')}
              onChange={(v) => patch({ session_end: v || undefined })} />
            <Hint>{t('settings.api.auth.sessionEndHint')}</Hint>
          </div>
        </FieldRowTop>
      </>)}
    </Stack>
  )
}

// ── Endpoints tab ──────────────────────────────────────────────────────────────────────────
// The functions of an application's plugin the connector declares — its generators ("Create from…") and its
// exports ("Export…"): an id, what it does, the module:function, a sentence; added and removed by hand.
// `more` = what one kind adds under each row (an export's experimental import into the other tool).
function DeclaredFunctions<T extends { id: string; label: string; callable: string; description?: string | null }>({
  items, onChange, hint, labelPlaceholder, addLabel, more,
}: {
  items: T[]; onChange: (next: T[]) => void; hint: string; labelPlaceholder: string; addLabel: string
  more?: (item: T, edit: (p: Partial<T>) => void) => ReactNode
}) {
  const { t } = useTranslation()
  const edit = (i: number, p: Partial<T>) => onChange(items.map((x, j) => (j === i ? { ...x, ...p } : x)))
  return (
    <Stack gap={4}>
      <Hint>{hint}</Hint>
      {items.map((g, i) => (
        <GeneratorRow key={i}>
          <Input value={g.id} placeholder={t('settings.api.generate.id')} onChange={(e) => edit(i, { id: e.target.value } as Partial<T>)} />
          <Input value={g.label} placeholder={labelPlaceholder} onChange={(e) => edit(i, { label: e.target.value } as Partial<T>)} />
          <Input value={g.callable} placeholder="app.module:j_function" onChange={(e) => edit(i, { callable: e.target.value } as Partial<T>)} />
          <Input value={g.description ?? ''} placeholder={t('settings.api.generate.description')}
            onChange={(e) => edit(i, { description: e.target.value || undefined } as Partial<T>)} />
          <Button $variant="ghost" $size="sm" onClick={() => onChange(items.filter((_, j) => j !== i))} title={t('common.remove')}>
            <Trash2 size={13} />
          </Button>
          {more && <div style={{ gridColumn: '1 / -1' }}>{more(g, (p) => edit(i, p))}</div>}
        </GeneratorRow>
      ))}
      <Button $variant="ghost" $size="sm" style={{ alignSelf: 'flex-start' }}
        onClick={() => onChange([...items, { id: '', label: '', callable: '' } as T])}>
        <Plus size={13} /> {addLabel}
      </Button>
    </Stack>
  )
}

function EndpointsTab({
  connectorName, value, patch, openGenerator, openEndpoint,
}: { connectorName: string; value: ApiConnector; patch: (p: Partial<ApiConnector>) => void; openGenerator?: { generator?: string; query?: string; n: number } | null; openEndpoint?: { name: string; n: number } | null }) {
  const { t } = useTranslation()
  const modals = useModals()
  const endpoints = useMemo(() => value.endpoints ?? [], [value.endpoints])
  const actingAll = !!value.acting_user_header && value.acting_user_all === true
  const setEndpoints = (next: Endpoint[]) => patch({ endpoints: next.length ? next : undefined })
  // Collapsed by default — large lists are easier to scan when only headers show. The operator
  // clicks a card to expand it; adding a new endpoint expands that one (see `addEndpoint`).
  const [openIdx, setOpenIdx] = useState<number | null>(null)
  // one endpoint edited over the whole window (many steps, a long body): the same editor on the same draft
  const [wideIdx, setWideIdx] = useState<number | null>(null)
  const openRef = useRef<HTMLDivElement | null>(null)
  useEffect(() => { openRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) }, [openIdx])
  // a link asked for one endpoint: it is opened (its group unfolded, the search cleared so it is listed)
  const askedEndpoint = openEndpoint?.name, askedEndpointN = openEndpoint?.n
  useEffect(() => {
    if (!askedEndpoint) return
    const i = endpoints.findIndex((e) => e.name === askedEndpoint)
    if (i < 0) return
    setSearch(''); setFolded(new Set()); setOpenIdx(i)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per ask, not on each edit of the list
  }, [askedEndpoint, askedEndpointN])
  // Shown under their group's heading (the ungrouped ones first), in alphabetical order, narrowed by
  // the search box; each row keeps its place in the saved list (`i`), which is what the edits address.
  const [search, setSearch] = useState('')
  const [folded, setFolded] = useState<Set<string>>(new Set())
  const shown = useMemo(() => {
    const q = search.trim().toLowerCase()
    const by = (a: string, b: string) => a.localeCompare(b, undefined, { numeric: true, sensitivity: 'base' })
    return endpoints
      .map((ep, i) => ({ ep, i, group: (ep.group ?? '').trim() }))
      .filter(({ ep }) => !q || [ep.name, ep.label, ep.path, ep.method, ep.description, ep.group].some((x) => (x ?? '').toLowerCase().includes(q)))
      .sort((a, b) => by(a.group, b.group) || by(a.ep.name, b.ep.name))
  }, [endpoints, search])
  const groupSizes = useMemo(() => {
    const sizes = new Map<string, number>()
    for (const s of shown) sizes.set(s.group, (sizes.get(s.group) ?? 0) + 1)
    return sizes
  }, [shown])
  const toggleGroup = (group: string) => setFolded((was) => {
    const next = new Set(was)
    if (next.has(group)) next.delete(group); else next.add(group)
    return next
  })

  const addEndpoint = async () => {
    const name = (await modals.prompt({
      title: t('settings.api.endpoint.add'),
      message: t('settings.api.endpoint.namePrompt'),
      validate: (v) => {
        if (!v) return null
        if (endpoints.some((e) => e.name === v)) return t('settings.api.endpoint.nameExists', { name: v })
        if (!/^[a-zA-Z_][a-zA-Z0-9_]*$/.test(v)) return t('settings.api.endpoint.invalidName')
        return null
      },
    }))?.trim()
    if (!name) return
    setEndpoints([...endpoints, { name, method: 'GET', path: '', content_type: 'application/json' }])
    setSearch('')                      // the new one must not be hidden by a search
    setOpenIdx(endpoints.length)
  }
  const removeEndpoint = async (idx: number) => {
    const ep = endpoints[idx]
    const ok = await modals.confirm({
      title: t('settings.api.endpoint.delete'),
      message: t('settings.api.endpoint.confirmDelete', { name: ep.name }),
      variant: 'danger',
    })
    if (!ok) return
    setEndpoints(endpoints.filter((_, i) => i !== idx))
    setOpenIdx(null)
  }
  const updateEndpoint = (idx: number, ep: Endpoint) => {
    const next = endpoints.slice()
    next[idx] = ep
    setEndpoints(next)
  }
  // "Create from…": an endpoint a generator of the connector built from the server's own
  // description. Added unsaved and opened, under a free name, for the operator to review.
  const generators = value.generators ?? []
  const [generating, setGenerating] = useState(!!openGenerator)
  const askedN = openGenerator?.n
  useEffect(() => { if (askedN) setGenerating(true) }, [askedN])
  const [showGenerators, setShowGenerators] = useState(false)
  const addGenerated = (raws: Record<string, unknown>[], saved: boolean, replaced = false) => {
    const next = [...endpoints]
    for (const raw of raws) {
      const ep = raw as unknown as Endpoint
      let name = ep.name || 'endpoint'
      // a screen's endpoints were saved with it under their own names: one the list already shows is
      // that one — kept as it was, or written again when the operator chose to replace it
      const at = saved ? next.findIndex((e) => e.name === name) : -1
      if (at >= 0) { if (replaced) next[at] = ep; continue }
      for (let n = 2; next.some((e) => e.name === name); n++) name = `${ep.name}_${n}`
      next.push({ ...ep, name })
    }
    setEndpoints(next)
    setSearch('')
    setOpenIdx(next.length > endpoints.length ? endpoints.length : null)
    setGenerating(false)
  }
  const setGenerators = (next: EndpointGeneratorDef[]) => patch({ generators: next.length ? next : undefined })
  // "Export…": an endpoint written as files another tool imports, by a function the connector declares
  const exports = value.exports ?? []
  const setExports = (next: EndpointExportDef[]) => patch({ exports: next.length ? next : undefined })
  const [showExports, setShowExports] = useState(false)
  const [exporting, setExporting] = useState<number | null>(null)
  // "Refresh from the server": a generated endpoint is built again from what it was created from
  // and merged into the operator's (services/endpointRefresh). Nothing is saved: the list changes,
  // the builder's Save writes it.
  const [checking, setChecking] = useState(false)
  const rebuild = async (ep: Endpoint): Promise<GeneratedEndpoint> => {
    const r = await api.post<{ endpoint: GeneratedEndpoint }>('/admin/config/api/generate', {
      connector: connectorName, generator: ep.source?.generator, step: 'build', candidate: ep.source?.candidate, options: ep.source?.options ?? {},
    })
    return r.endpoint
  }
  const changeList = (changes: string[]) => <ul style={{ margin: '8px 0 0', paddingLeft: 18 }}>{changes.map((c) => <li key={c}>{c}</li>)}</ul>
  const refreshEndpoint = async (idx: number) => {
    const ep = endpoints[idx]
    if (!ep?.source) return
    setChecking(true)
    try {
      const { next, changes } = mergeGenerated(ep as unknown as GeneratedEndpoint, await rebuild(ep))
      if (!changes.length) {
        await modals.alert({ title: t('settings.api.refresh.title', { name: ep.name }), message: t('settings.api.refresh.upToDate') })
        return
      }
      const ok = await modals.confirm({
        title: t('settings.api.refresh.title', { name: ep.name }),
        message: <>{t('settings.api.refresh.changes')}{changeList(changes)}</>,
        confirmLabel: t('settings.api.refresh.apply'),
      })
      if (ok) updateEndpoint(idx, next as unknown as Endpoint)
    } catch (e) {
      await modals.alert({ title: t('settings.api.refresh.title', { name: ep.name }), message: e instanceof ApiError ? e.message : String(e), variant: 'danger' })
    } finally {
      setChecking(false)
    }
  }
  // "Modify…": the dialog reopened on what a generated endpoint was built from; what it builds with the new
  // choices is merged into the endpoints of the same origin (services/endpointRefresh.mergeModified), the
  // differences shown first. Nothing is saved: the builder's Save writes it.
  const [modifying, setModifying] = useState<number | null>(null)
  const applyModified = async (idx: number, built: Record<string, unknown>[]) => {
    const name = endpoints[idx]?.name ?? ''
    const merged = mergeModified(endpoints as unknown as GeneratedEndpoint[], idx, built as unknown as GeneratedEndpoint[])
    setModifying(null)
    if (merged.lines.length === 0) {
      // nothing to apply: the list is left as it is (not even marked unsaved)
      await modals.alert({ title: t('settings.api.modify.title', { name }), message: t('settings.api.modify.nothing') })
      return
    }
    const ok = await modals.confirm({
      title: t('settings.api.modify.title', { name }),
      message: <>{t('settings.api.modify.changes')}
        <ul style={{ margin: '8px 0 0', paddingLeft: 18 }}>{merged.lines.map((l) => <li key={l.name}><b>{l.name}</b> — {l.added ? t('settings.api.modify.added') : l.changes.join(' · ')}</li>)}</ul></>,
      confirmLabel: t('settings.api.refresh.apply'),
    })
    if (ok) setEndpoints(merged.endpoints as unknown as Endpoint[])
  }
  // one call of an endpoint as the page has it (unsaved), for "the columns from an answer": its parameters
  // take their example, else their default
  const tryEndpoint = async (ep: Endpoint): Promise<unknown> => {
    const params = Object.fromEntries((ep.params ?? []).map((p) => [p.name, p.example ?? p.default ?? '']).filter(([, v]) => v !== ''))
    const r = await api.post<{ success?: boolean; error?: string | null; body?: unknown }>('/admin/config/api/test', { config: value, name: connectorName, test_endpoint: ep.name, params })
    if (r.success === false) throw new Error(r.error || 'the call failed')
    return r.body
  }
  const generated = endpoints.filter((e) => e.source)
  const checkGenerated = async () => {
    setChecking(true)
    const lines: { name: string; text: string }[] = []
    try {
      for (const ep of generated) {
        try {
          const { changes } = mergeGenerated(ep as unknown as GeneratedEndpoint, await rebuild(ep))
          if (changes.length) lines.push({ name: ep.name, text: changes.join(' · ') })
        } catch (e) {
          lines.push({ name: ep.name, text: e instanceof ApiError ? e.message : String(e) })
        }
      }
    } finally {
      setChecking(false)
    }
    await modals.alert({
      title: t('settings.api.refresh.checkTitle'),
      message: lines.length === 0
        ? t('settings.api.refresh.allUpToDate', { count: generated.length })
        : <>{t('settings.api.refresh.someChanged', { count: lines.length })}
            <ul style={{ margin: '8px 0 0', paddingLeft: 18 }}>{lines.map((l) => <li key={l.name}><b>{l.name}</b> — {l.text}</li>)}</ul></>,
    })
  }
  return (
    <Stack gap={6}>
      {endpoints.length === 0 && (
        <Hint>{t('settings.api.endpoint.empty')}</Hint>
      )}
      <Row gap={8}>
        <Button $variant="ghost" $size="sm" onClick={addEndpoint}>
          <Plus size={13} /> {t('settings.api.endpoint.add')}
        </Button>
        {generators.length > 0 && (
          <Button $variant="ghost" $size="sm" onClick={() => setGenerating(true)} title={t('settings.api.generate.hint')}>
            <Wand2 size={13} /> {t('settings.api.generate.button')}
          </Button>
        )}
        {generated.length > 0 && (
          <Button $variant="ghost" $size="sm" onClick={() => void checkGenerated()} disabled={checking} title={t('settings.api.refresh.checkHint')}>
            <RefreshCw size={13} /> {t('settings.api.refresh.check', { count: generated.length })}
          </Button>
        )}
        <Button $variant="ghost" $size="sm" onClick={() => setShowGenerators((v) => !v)}>
          {showGenerators ? <ChevronDown size={13} /> : <ChevronRight size={13} />} {t('settings.api.generate.declared', { count: generators.length })}
        </Button>
        <Button $variant="ghost" $size="sm" onClick={() => setShowExports((v) => !v)}>
          {showExports ? <ChevronDown size={13} /> : <ChevronRight size={13} />} {t('settings.api.export.declared', { count: exports.length })}
        </Button>
      </Row>
      {showGenerators && (
        <DeclaredFunctions items={generators} onChange={setGenerators} hint={t('settings.api.generate.declaredHint')}
          labelPlaceholder={t('settings.api.generate.label')} addLabel={t('settings.api.generate.add')} />
      )}
      {showExports && (
        <DeclaredFunctions items={exports} onChange={setExports} hint={t('settings.api.export.declaredHint')}
          labelPlaceholder={t('settings.api.export.label')} addLabel={t('settings.api.export.add')}
          more={(x, edit) => (
            <Row style={{ gap: 10, alignItems: 'center' }}>
              <Checkbox checked={x.deliver === true} onChange={(v: boolean) => edit({ deliver: v || undefined })}
                label={t('settings.api.export.deliverSwitch')} />
              <Hint>{t('settings.api.export.deliverHint')}</Hint>
            </Row>
          )} />
      )}
      {endpoints.length > 5 && (
        <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder={t('table.search')} />
      )}
      {endpoints.length > 0 && shown.length === 0 && <Hint>{t('settings.api.endpoint.noMatch')}</Hint>}
      {shown.map(({ ep, i, group }, at) => {
        const open = openIdx === i
        // a heading before the first endpoint of each group; a search opens every group
        const heading = group && (at === 0 || shown[at - 1].group !== group)
        const hidden = group !== '' && folded.has(group) && !search.trim() && !open
        return (
          <Fragment key={`${ep.name}-${i}`}>
          {heading && (
            <GroupHead type="button" onClick={() => toggleGroup(group)}>
              {folded.has(group) && !search.trim() ? <ChevronRight size={13} /> : <ChevronDown size={13} />}
              <span>{group}</span>
              <span className="count">{groupSizes.get(group)}</span>
            </GroupHead>
          )}
          {!hidden && (
          <EndpointCard ref={open ? openRef : undefined}>
            <EndpointHead $open={open} onClick={() => setOpenIdx(open ? null : i)} type="button">
              {open ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
              {/* served by a plugin function: no HTTP method */}
              <MethodPill $tone={ep.callable || ep.action ? 'POST' : (ep.method ?? 'GET')}>{ep.action ? 'ACT' : ep.callable ? 'FN' : (ep.method ?? 'GET')}</MethodPill>
              <span className="name">{ep.name || '(unnamed)'}</span>
              {ep.label && <span style={{ color: colors.text.muted, fontFamily: fonts.sans }}>· {ep.label}</span>}
              {ep.writable && <WritesTag title={t('settings.api.endpoint.writableHint')}>{t('settings.api.endpoint.writableTag')}</WritesTag>}
              <span className="grow" />
              <Maximize2 size={13} data-endpoint-wide={ep.name} style={{ color: colors.text.muted }} onClick={(e) => { e.stopPropagation(); setWideIdx(i) }}><title>{t('settings.api.endpoint.wide')}</title></Maximize2>
              <Trash2 size={13} style={{ color: colors.text.muted }} onClick={(e) => { e.stopPropagation(); void removeEndpoint(i) }} />
            </EndpointHead>
            {open && wideIdx !== i && (
              <EndpointBody>
                <EndpointEditor
                  value={ep} onChange={(v) => updateEndpoint(i, v)}
                  sourceLabel={ep.source ? `${generators.find((g) => g.id === ep.source?.generator)?.label ?? ep.source.generator} — ${ep.source.candidate}` : undefined}
                  onRefresh={ep.source ? () => void refreshEndpoint(i) : undefined}
                  onModify={ep.source ? () => setModifying(i) : undefined}
                  onTry={() => tryEndpoint(ep)}
                  onExport={exports.length ? () => setExporting(i) : undefined}
                  refreshing={checking}
                  actingAll={actingAll}
                  dates={value}
                />
              </EndpointBody>
            )}
          </EndpointCard>
          )}
          </Fragment>
        )
      })}
      {wideIdx !== null && endpoints[wideIdx] && (() => {
        const ep = endpoints[wideIdx]
        const close = () => setWideIdx(null)
        return (
          <EditorModalShell variant="visual" defaultFullscreen onClose={close}
            title={<>{t('studio.endpoint')} · <span style={{ fontFamily: fonts.mono, color: colors.text.muted, fontSize: fontSize.sm, fontWeight: 400 }}>{connectorName}.{ep.name}</span></>}
            footer={<><span style={{ flex: 1, color: colors.text.muted, fontSize: fontSize.sm }}>{t('settings.api.endpoint.wideNote')}</span><Button $size="sm" $variant="primary" onClick={close}>{t('common.close')}</Button></>}>
            <EndpointEditor
              value={ep} onChange={(v) => updateEndpoint(wideIdx, v)}
              sourceLabel={ep.source ? `${generators.find((g) => g.id === ep.source?.generator)?.label ?? ep.source.generator} — ${ep.source.candidate}` : undefined}
              onRefresh={ep.source ? () => void refreshEndpoint(wideIdx) : undefined}
              onModify={ep.source ? () => setModifying(wideIdx) : undefined}
              onTry={() => tryEndpoint(ep)}
              onExport={exports.length ? () => setExporting(wideIdx) : undefined}
              refreshing={checking}
              actingAll={actingAll}
              dates={value}
            />
          </EditorModalShell>
        )
      })()}
      {modifying !== null && endpoints[modifying]?.source && (
        <EndpointGeneratorModal key={`modify-${modifying}`} connector={connectorName} generators={generators} onCreate={() => undefined} onClose={() => setModifying(null)}
          modify={{ generator: endpoints[modifying].source!.generator, candidate: endpoints[modifying].source!.candidate, options: endpoints[modifying].source!.options ?? {}, name: endpoints[modifying].name }}
          onModify={(built) => void applyModified(modifying, built)} />
      )}
      {exporting !== null && endpoints[exporting] && (
        <EndpointExportModal key={`export-${exporting}`} connector={connectorName} exports={exports}
          endpoint={endpoints[exporting] as unknown as Record<string, unknown>} onClose={() => setExporting(null)} />
      )}
      {generating && (
        <EndpointGeneratorModal key={askedN ?? 0} connector={connectorName} generators={generators} existingNames={endpoints.map((e) => e.name)} onCreate={addGenerated} onClose={() => setGenerating(false)}
          initial={openGenerator ?? undefined} />
      )}
    </Stack>
  )
}

// ── per-endpoint editor ────────────────────────────────────────────────────────────────────
// The column → record key map of an endpoint a screen reads, as a list: one line per column (its name, the key
// of a row it is read from), added and removed by hand — or picked from an answer: the endpoint is called once
// (its parameters' examples) and the keys of its first row are offered, those already mapped left out.
const MapGrid = styled.div`display: grid; grid-template-columns: 1fr 1fr auto; gap: 6px; align-items: center; width: 100%;`
const KeyChip = styled.button`
  border: 1px solid ${colors.border}; border-radius: ${radius.md}; background: transparent; color: ${colors.text.secondary};
  font-family: ${fonts.mono}; font-size: ${fontSize.sm}; padding: 3px 8px; cursor: pointer;
  &:hover { border-color: ${colors.blue.border}; color: ${colors.text.primary}; }
`
function RowMapEditor({ value, onChange, rowsField, onTry, heads }: {
  value?: Record<string, string>; onChange: (m: Record<string, string> | undefined) => void; rowsField: string; onTry?: () => Promise<unknown>
  /** The two fields' own placeholders, for another name → name map (no hint, no reading of the answer). */
  heads?: [string, string]
}) {
  const { t } = useTranslation()
  // kept as lines while they are typed (a half-written line must not vanish); the map follows every change
  const toLines = (m?: Record<string, string>) => Object.entries(m ?? {}).map(([name, key]) => ({ name, key }))
  const [lines, setLines] = useState(toLines(value))
  const shown = JSON.stringify(value ?? {})
  const mapOf = (ls: { name: string; key: string }[]) => Object.fromEntries(ls.filter((l) => l.name.trim() && l.key.trim()).map((l) => [l.name.trim(), l.key.trim()]))
  useEffect(() => { setLines((cur) => (JSON.stringify(mapOf(cur)) === shown ? cur : toLines(JSON.parse(shown) as Record<string, string>))) }, [shown])
  const put = (next: { name: string; key: string }[]) => { setLines(next); const m = mapOf(next); onChange(Object.keys(m).length ? m : undefined) }
  const [offered, setOffered] = useState<string[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const read = async () => {
    if (!onTry) return
    setBusy(true); setProblem(null); setOffered(null)
    try {
      const keys = rowKeys(await onTry(), rowsField)
      if (keys.length === 0) setProblem(t('settings.api.endpoint.rowMapNoRow', { where: rowsField }))
      else setOffered(keys)
    } catch (e) { setProblem(e instanceof ApiError ? e.message : e instanceof Error ? e.message : String(e)) } finally { setBusy(false) }
  }
  const mapped = new Set(lines.map((l) => l.key.trim()))
  const free = (offered ?? []).filter((k) => !mapped.has(k))
  return (
    <Stack gap={6} style={{ width: '100%' }} data-row-map>
      {lines.length > 0 && (
        <MapGrid>
          {lines.map((l, i) => (
            <Fragment key={i}>
              <Input value={l.name} placeholder={heads?.[0] ?? t('settings.api.endpoint.rowMapColumn')} onChange={(e) => put(lines.map((x, k) => (k === i ? { ...x, name: e.target.value } : x)))} />
              <Input value={l.key} placeholder={heads?.[1] ?? t('settings.api.endpoint.rowMapKey')} style={{ fontFamily: fonts.mono }} onChange={(e) => put(lines.map((x, k) => (k === i ? { ...x, key: e.target.value } : x)))} />
              <Button $variant="ghost" $size="sm" title={t('common.delete')} onClick={() => put(lines.filter((_x, k) => k !== i))}><Trash2 size={13} /></Button>
            </Fragment>
          ))}
        </MapGrid>
      )}
      <Row gap={8} style={{ flexWrap: 'wrap' }}>
        <Button $variant="ghost" $size="sm" onClick={() => setLines([...lines, { name: '', key: '' }])}><Plus size={13} /> {t('settings.api.endpoint.rowMapAdd')}</Button>
        {onTry && (
          <Button $variant="ghost" $size="sm" onClick={() => void read()} disabled={busy} title={t('settings.api.endpoint.rowMapReadHint')} data-row-map-read>
            {busy ? <SpinnerRing size={13} thickness={2} /> : <Wand2 size={13} />} {t('settings.api.endpoint.rowMapRead')}
          </Button>
        )}
      </Row>
      {problem && <Hint style={{ color: colors.orange.main }}>{problem}</Hint>}
      {offered && (
        <Hint>
          {free.length ? t('settings.api.endpoint.rowMapPick') : t('settings.api.endpoint.rowMapAllMapped')}
          <span style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 6 }}>
            {free.map((k) => <KeyChip key={k} type="button" data-row-key={k} onClick={() => put([...lines.filter((l) => l.name.trim() || l.key.trim()), { name: k, key: k }])}>{k}</KeyChip>)}
          </span>
        </Hint>
      )}
      {lines.length === 0 && !offered && !heads && <Hint>{t('settings.api.endpoint.rowMapHint')}</Hint>}
    </Stack>
  )
}

type Stage = 'general' | 'inputs' | 'call' | 'answer'
// a parameter: a line that says what it is, opened to edit its labelled fields
const ParamCard = styled.div<{ $open: boolean }>`
  border: 1px solid ${(p) => (p.$open ? colors.blue.border : colors.border)}; border-radius: ${radius.md}; margin-bottom: 6px; background: var(--bg-modal);
`
const ParamHead = styled.button`
  display: flex; align-items: center; gap: 10px; width: 100%; padding: 8px 10px; background: transparent; border: none; cursor: pointer; text-align: left;
  color: ${colors.text.muted}; font-family: ${fonts.sans}; font-size: ${fontSize.sm};
  & .name { font-family: ${fonts.mono}; font-weight: 600; color: ${colors.text.primary}; }
  & .label { color: ${colors.text.secondary}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .grow { flex: 1; }
  & .meta { font-family: ${fonts.mono}; font-size: ${fontSize.micro}; }
  & .req { font-size: ${fontSize.micro}; font-weight: 600; color: ${colors.orange.main}; background: ${colors.orange.bg}; border: 1px solid ${colors.orange.border}; border-radius: 999px; padding: 1px 8px; }
  & .del { display: inline-flex; padding: 2px; }
  & .del:hover { color: ${colors.red.main}; }
`
const ParamBody = styled.div`display: grid; grid-template-columns: 1fr 1fr; gap: 2px 12px; padding: 4px 12px 12px; border-top: 1px solid ${colors.border};`
const Part = styled.div<{ $on: boolean }>`display: ${(p) => (p.$on ? 'flex' : 'none')}; flex-direction: column; gap: 4px;`
// the endpoint as a workspace, like a service: its flow on the left, the picked stage's fields beside it
const EpSplit = styled.div`display: flex; gap: 14px; height: min(700px, 74vh); min-height: 460px;`
const EpSide = styled.div`
  flex: 0 0 min(640px, 58%); min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 4px; padding: 14px 16px;
  border: 1px solid ${colors.border}; border-radius: ${radius.lg};
`
const StageWire = styled.div`
  flex: 0 0 26px; align-self: center; height: 2px; background: ${colors.border}; position: relative;
  &::after { content: ''; position: absolute; right: 0; top: -3px; border-left: 6px solid ${colors.border}; border-top: 4px solid transparent; border-bottom: 4px solid transparent; }
`
const StageCard = styled.button<{ $tone: 'blue' | 'purple' | 'orange' | 'green'; $on: boolean }>`
  flex: 0 0 auto; width: 210px; text-align: left; cursor: pointer; padding: 9px 11px; display: flex; flex-direction: column; gap: 4px;
  font-family: ${fonts.sans}; background: ${(p) => (p.$on ? colors[p.$tone].bg : 'var(--bg-modal)')}; border-radius: ${radius.lg};
  border: 1px solid ${(p) => (p.$on ? colors[p.$tone].main : colors.border)}; transition: border-color 0.15s;
  &:hover { border-color: ${(p) => colors[p.$tone].border}; }
  & .kind { display: flex; align-items: center; gap: 6px; font-size: ${fontSize.micro}; font-weight: 600; letter-spacing: 0.04em; text-transform: uppercase; color: ${(p) => colors[p.$tone].main}; }
  & .chip { display: inline-flex; align-items: center; justify-content: center; width: 24px; height: 24px; border-radius: ${radius.md}; background: ${(p) => colors[p.$tone].bg}; border: 1px solid ${(p) => colors[p.$tone].border}; }
  & .what { font-size: ${fontSize.sm}; font-family: ${fonts.mono}; color: ${colors.text.secondary}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .item { font-size: ${fontSize.micro}; color: ${colors.text.muted}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
`

export function EndpointEditor({ value, onChange, sourceLabel, onRefresh, onModify, onTry, onExport, refreshing, actingAll = false, dates }: {
  value: Endpoint
  onChange: (v: Endpoint) => void
  /** How the connector writes a date (its format, or the function detecting it): an endpoint with date variables on a
   *  connector that does neither is warned — its dates are sent as given. */
  dates?: { date_format?: string | null; date_format_from?: string | null }
  /** The connector names the signed-in user on every call (``acting_user_all``, with a header): the box then says "no" for this one. */
  actingAll?: boolean
  /** A generated endpoint: what it was created from, and the refresh from the server. */
  sourceLabel?: string
  onRefresh?: () => void
  /** "Modify…": reopen what the endpoint was built from, with other choices. */
  onModify?: () => void
  /** One call of the endpoint as it is edited (its parameters' examples): its answer — for "the columns from an answer". */
  onTry?: () => Promise<unknown>
  /** "Export…": the endpoint written as files another tool imports (the connector's exports). */
  onExport?: () => void
  refreshing?: boolean
}) {
  const { t } = useTranslation()
  const set = (p: Partial<Endpoint>): void => {
    const next: Record<string, unknown> = { ...value }
    for (const [k, v] of Object.entries(p)) {
      if (v === undefined || v === null || v === '') delete next[k]
      else next[k] = v
    }
    onChange(next as Endpoint)
  }
  const [headersText, setHeadersText] = useState(headersToString(value.headers))
  const [queryText, setQueryText] = useState(queryToString(value.query_params))
  const { sharedActions } = useWorkspace()
  const actionIds = useMemo(() => Object.keys(sharedActions ?? {}).sort(), [sharedActions])
  useEffect(() => { setHeadersText(headersToString(value.headers)) }, [value.headers])
  useEffect(() => { setQueryText(queryToString(value.query_params)) }, [value.query_params])

  const formatBody = () => {
    if (!value.body) return
    try {
      const obj = JSON.parse(value.body)
      set({ body: JSON.stringify(obj, null, 2) })
    } catch {
      // Not JSON or invalid — leave untouched. (We could show a tiny banner, but the
      // operator usually notices: the button just didn't reformat anything.)
    }
  }
  const params = value.params ?? []
  const [stage, setStage] = useState<Stage>('general')
  const [openParam, setOpenParam] = useState<number | null>(null)
  const setParams = (next: NonNullable<Endpoint['params']>) =>
    set({ params: next.length ? next : undefined })
  const respMap = value.response_map ?? {}
  const respMapEntries = Object.entries(respMap)

  // the endpoint as a small flow: what it is → what it is given → the call → what comes back. A stage's
  // fields show when it is picked; each stage says in a line what it holds.
  const served = value.action ? t('settings.api.stage.byAction', { name: value.action }) : value.callable ? t('settings.api.stage.byFunction', { name: value.callable.split(':').pop() })
    : `${value.method ?? 'GET'} ${value.path ?? ''}`
  const columns = Object.keys(value.row_map ?? {}).length
  const answers = value.rows_field
    ? t('settings.api.stage.rows', { where: value.rows_field }) + (columns ? ` · ${t('settings.api.stage.columns', { n: columns })}` : '')
    : value.response_field ? value.response_field : t('settings.api.stage.whole')
  const stages: { id: Stage; tone: 'blue' | 'purple' | 'orange' | 'green'; icon: ReactNode; what: string }[] = [
    { id: 'general', tone: 'blue', icon: <Tag size={15} />, what: value.label || value.name || '' },
    { id: 'inputs', tone: 'purple', icon: <LogIn size={15} />, what: t('settings.api.stage.params', { n: params.length }) },
    { id: 'call', tone: 'orange', icon: <Send size={15} />, what: served },
    { id: 'answer', tone: 'green', icon: <LogOut size={15} />, what: answers },
  ]

  return (
    <EpSplit>
      <FlowCanvas zoomKey="endpoint">
        <FlowRows>
          {stages.map((st, i) => (
            <Fragment key={st.id}>
              {i > 0 && <StageWire />}
              <StageCard type="button" $tone={st.tone} $on={stage === st.id} onClick={() => setStage(st.id)}>
                <span className="kind"><span className="chip">{st.icon}</span>{t(`settings.api.stage.${st.id}`)}</span>
                <span className="what">{st.what}</span>
              </StageCard>
            </Fragment>
          ))}
        </FlowRows>
      </FlowCanvas>
      <EpSide>
      <Part $on={stage === 'general'}>
      {sourceLabel && (
        <FieldRow>
          <label>{t('settings.api.refresh.source')}</label>
          <Row gap={10}>
            <span style={{ color: colors.text.secondary, fontSize: fontSize.sm }}>{sourceLabel}</span>
            {onModify && (
              <Button $variant="ghost" $size="sm" onClick={onModify} disabled={refreshing} title={t('settings.api.modify.hint')} data-endpoint-modify={value.name}>
                <Wand2 size={13} /> {t('settings.api.modify.button')}
              </Button>
            )}
            <Button $variant="ghost" $size="sm" onClick={onRefresh} disabled={refreshing} title={t('settings.api.refresh.hint')}>
              <RefreshCw size={13} /> {t('settings.api.refresh.button')}
            </Button>
          </Row>
        </FieldRow>
      )}
      <FieldRow>
        <label>{t('settings.api.endpoint.name')}</label>
        <Row gap={10}>
          <Input value={value.name} onChange={(e) => set({ name: e.target.value })} />
          <span style={{ color: colors.text.muted, fontSize: fontSize.sm }}>{t('settings.api.endpoint.label')}</span>
          <Input
            value={value.label ?? ''}
            onChange={(e) => set({ label: e.target.value || undefined })}
            placeholder={t('settings.api.endpoint.labelPlaceholder')}
          />
        </Row>
      </FieldRow>
      {onExport && (
        <FieldRow>
          <label>{t('settings.api.export.field')}</label>
          <Row gap={10}>
            <Button $variant="ghost" $size="sm" onClick={onExport} title={t('settings.api.export.hint')} data-endpoint-export={value.name}>
              <FileDown size={13} /> {t('settings.api.export.button')}
            </Button>
          </Row>
        </FieldRow>
      )}
      </Part>
      <Part $on={stage === 'call'}>
      <FieldRow>
        <label>{t('settings.api.endpoint.method')}</label>
        <Row gap={10}>
          <div style={{ width: 160 }}>
            <SearchSelect
              value={value.method ?? 'GET'}
              options={['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS'].map((m) => ({ value: m, label: m }))}
              onChange={(v) => set({ method: v ?? 'GET' })}
            />
          </div>
          <span style={{ color: colors.text.muted, fontSize: fontSize.sm }}>{t('settings.api.endpoint.urlPath')}</span>
          <div style={{ flex: 1 }}>
            <Input
              value={value.path ?? ''}
              onChange={(e) => set({ path: e.target.value })}
              placeholder="/v2/report/execute"
            />
          </div>
        </Row>
      </FieldRow>
      <FieldRow>
        <label title={t('settings.api.endpoint.callableHint')}>{t('settings.api.endpoint.callable')}</label>
        <CallableSelect clearable
          value={value.callable ?? ''}
          onChange={(v) => set({ callable: v || undefined })}
          placeholder={t('settings.api.endpoint.callableNone')}
        />
      </FieldRow>
      {value.callable && <Banner $tone="info">{t('settings.api.endpoint.callableHint')}</Banner>}
      {/* …or by a shared action: steps composed in the action designer, exposed as this endpoint */}
      {!value.callable && (
        <FieldRow>
          <label title={t('settings.api.endpoint.actionHint')}>{t('settings.api.endpoint.action')}</label>
          <SearchSelect
            value={value.action ?? ''}
            onChange={(v) => set({ action: v || undefined })}
            options={[{ value: '', label: t('settings.api.endpoint.callableNone') },
              ...actionIds.map((id) => ({ value: id, label: sharedActions?.[id]?.label ? `${id} — ${sharedActions[id].label}` : id })),
              ...(value.action && !actionIds.includes(value.action) ? [{ value: value.action, label: value.action }] : [])]}
          />
        </FieldRow>
      )}
      {value.action && <Banner $tone="info">{t('settings.api.endpoint.actionHint')}</Banner>}
      <FieldRow>
        <label>{t('settings.api.endpoint.headers')}</label>
        <Input
          value={headersText}
          onChange={(e) => {
            setHeadersText(e.target.value)
            set({ headers: headersFromString(e.target.value) })
          }}
          placeholder="X-Custom:value;Authorization:Bearer {{token}}"
        />
      </FieldRow>
      </Part>
      <Part $on={stage === 'general'}>
      <FieldRow>
        <label>{t('settings.api.endpoint.writable')}</label>
        <Checkbox
          checked={value.writable === true}
          onChange={(v: boolean) => set({ writable: v ? true : undefined })}
          label={t('settings.api.endpoint.writableHint')}
        />
      </FieldRow>
      </Part>
      <Part $on={stage === 'call'}>
      <FieldRow>
        <label>{t('settings.api.endpoint.contentType')}</label>
        <SearchSelect
          value={value.content_type ?? 'application/json'}
          options={[
            { value: 'application/json', label: 'application/json' },
            { value: 'application/x-www-form-urlencoded', label: 'application/x-www-form-urlencoded' },
            { value: 'multipart/form-data', label: 'multipart/form-data' },
            { value: 'text/plain', label: 'text/plain' },
            { value: 'application/xml', label: 'application/xml' },
          ]}
          allowCustom
          onChange={(v) => set({ content_type: v || undefined })}
        />
      </FieldRow>
      <FieldRowTop>
        <label>{t('settings.api.endpoint.body')}</label>
        <div>
          <Textarea
            style={{ minHeight: 160 }}
            value={value.body ?? ''}
            onChange={(e) => set({ body: e.target.value || undefined })}
            placeholder='{"reportName":"{{reportName}}"}'
          />
          <Row gap={10} style={{ marginTop: 4 }}>
            <Button $variant="ghost" $size="sm" onClick={formatBody}>{t('settings.api.endpoint.formatJson')}</Button>
            <Hint>{t('settings.api.endpoint.bodyHint')}</Hint>
          </Row>
        </div>
      </FieldRowTop>
      <FieldRow>
        <label>{t('settings.api.endpoint.queryParams')}</label>
        <Input
          value={queryText}
          onChange={(e) => {
            setQueryText(e.target.value)
            set({ query_params: queryFromString(e.target.value) })
          }}
          placeholder="pageSize={{pageSize}}&page={{page}}"
        />
      </FieldRow>
      {Object.keys(value.query_params ?? {}).length > 0 && (
        <FieldRow>
          <span />
          <Checkbox
            checked={value.skip_blank_query === true}
            onChange={(v: boolean) => set({ skip_blank_query: v ? true : undefined })}
            label={t('settings.api.endpoint.skipBlankQuery')}
          />
        </FieldRow>
      )}
      <FieldRow>
        <span />
        <Checkbox
          checked={endpointActs(value.acting_user, actingAll)}
          onChange={(v: boolean) => set({ acting_user: actingValue(v, actingAll) })}
          label={t(actingAll ? 'settings.api.endpoint.actingUserAll' : 'settings.api.endpoint.actingUser')}
        />
      </FieldRow>
      {/* a call the server answers only when its work is done (a processing run) may wait longer than the connector's */}
      <FieldRow>
        <label title={t('settings.api.endpoint.timeoutHint')}>{t('settings.api.endpoint.timeout')}</label>
        <Input type="number" min={1} step="any" value={value.timeout ?? ''} placeholder={t('settings.api.endpoint.timeoutConnector')} data-endpoint-timeout
          onChange={(e) => { const n = Number(e.target.value); set({ timeout: e.target.value && Number.isFinite(n) && n > 0 ? n : undefined }) }} />
      </FieldRow>
      {/* an answer handed on whole (a file a page shows) is refused beyond this size */}
      <FieldRow>
        <label title={t('settings.api.endpoint.maxAnswerHint')}>{t('settings.api.endpoint.maxAnswer')}</label>
        <Input type="number" min={0} step="any" value={value.max_answer_mb ?? ''} placeholder={t('settings.api.endpoint.maxAnswerNone')} data-endpoint-max-answer
          title={t('settings.api.endpoint.maxAnswerHint')}
          onChange={(e) => { const n = Number(e.target.value); set({ max_answer_mb: e.target.value && Number.isFinite(n) && n > 0 ? n : undefined }) }} />
      </FieldRow>
      </Part>
      <Part $on={stage === 'answer'}>
      <FieldRow>
        <label title={t('settings.api.endpoint.rowsFieldHint')}>{t('settings.api.endpoint.rowsField')}</label>
        <Input
          value={value.rows_field ?? ''}
          onChange={(e) => set({ rows_field: e.target.value || undefined })}
          placeholder="data.items"
          title={t('settings.api.endpoint.rowsFieldHint')}
        />
      </FieldRow>
      {value.rows_field && (
        <>
          <FieldRow>
            <label title={t('settings.api.endpoint.rowMapHint')}>{t('settings.api.endpoint.rowMap')}</label>
            <RowMapEditor value={value.row_map ?? undefined} onChange={(m) => set({ row_map: m })} rowsField={value.rows_field} onTry={onTry} />
          </FieldRow>
          <FieldRow>
            <label title={t('settings.api.endpoint.labelsFieldHint')}>{t('settings.api.endpoint.labelsField')}</label>
            <Input
              value={value.labels_field ?? ''}
              onChange={(e) => set({ labels_field: e.target.value || undefined })}
              placeholder="data.columns"
              title={t('settings.api.endpoint.labelsFieldHint')}
            />
          </FieldRow>
          <FieldRow>
            <label title={t('settings.api.endpoint.limitParamHint')}>{t('settings.api.endpoint.limitParam')}</label>
            <SearchSelect
              value={value.limit_param ?? ''}
              onChange={(v) => set({ limit_param: v || undefined })}
              options={[{ value: '', label: t('settings.api.endpoint.limitParamNone') }, ...(value.params ?? []).map((p) => ({ value: p.name, label: p.label ? `${p.name} — ${p.label}` : p.name }))]}
            />
          </FieldRow>
          <FieldRow>
            <label title={t('settings.api.endpoint.moreFieldHint')}>{t('settings.api.endpoint.moreField')}</label>
            <Input
              value={value.more_field ?? ''}
              onChange={(e) => set({ more_field: e.target.value || undefined })}
              placeholder="data.hasMore"
              title={t('settings.api.endpoint.moreFieldHint')}
            />
          </FieldRow>
          <FieldRow>
            <label title={t('settings.api.endpoint.totalFieldHint')}>{t('settings.api.endpoint.totalField')}</label>
            <Input
              value={value.total_field ?? ''}
              onChange={(e) => set({ total_field: e.target.value || undefined })}
              placeholder="data.total"
              title={t('settings.api.endpoint.totalFieldHint')}
            />
          </FieldRow>
          <FieldRow>
            <label title={t('settings.api.endpoint.pageParamHint')}>{t('settings.api.endpoint.pageParam')}</label>
            <SearchSelect
              value={value.page_param ?? ''}
              onChange={(v) => set({ page_param: v || undefined })}
              options={[{ value: '', label: t('settings.api.endpoint.limitParamNone') }, ...(value.params ?? []).map((p) => ({ value: p.name, label: p.label ? `${p.name} — ${p.label}` : p.name }))]}
            />
          </FieldRow>
          <FieldRow>
            <label title={t('settings.api.endpoint.sortParamHint')}>{t('settings.api.endpoint.sortParam')}</label>
            <SearchSelect
              value={value.sort_param ?? ''}
              onChange={(v) => set(v ? { sort_param: v } : { sort_param: undefined, sort_dir_param: undefined, sort_map: undefined })}
              options={[{ value: '', label: t('settings.api.endpoint.limitParamNone') }, ...(value.params ?? []).map((p) => ({ value: p.name, label: p.label ? `${p.name} — ${p.label}` : p.name }))]}
            />
          </FieldRow>
          {value.sort_param && (
            <>
              <FieldRow>
                <label title={t('settings.api.endpoint.sortDirParamHint')}>{t('settings.api.endpoint.sortDirParam')}</label>
                <SearchSelect
                  value={value.sort_dir_param ?? ''}
                  onChange={(v) => set({ sort_dir_param: v || undefined })}
                  options={[{ value: '', label: t('settings.api.endpoint.limitParamNone') }, ...(value.params ?? []).map((p) => ({ value: p.name, label: p.label ? `${p.name} — ${p.label}` : p.name }))]}
                />
              </FieldRow>
              {value.sort_dir_param && (
                <FieldRow>
                  <label title={t('settings.api.endpoint.sortWordsHint')}>{t('settings.api.endpoint.sortWords')}</label>
                  <Row gap={8} style={{ width: '100%' }}>
                    <Input value={value.sort_asc ?? 'asc'} onChange={(e) => set({ sort_asc: e.target.value || undefined })} placeholder="asc" title={t('settings.api.endpoint.sortWordsHint')} />
                    <Input value={value.sort_desc ?? 'desc'} onChange={(e) => set({ sort_desc: e.target.value || undefined })} placeholder="desc" title={t('settings.api.endpoint.sortWordsHint')} />
                  </Row>
                </FieldRow>
              )}
              <FieldRow>
                <label title={t('settings.api.endpoint.sortMapHint')}>{t('settings.api.endpoint.sortMap')}</label>
                <RowMapEditor value={value.sort_map ?? undefined} onChange={(m) => set({ sort_map: m })} rowsField="" heads={[t('settings.api.endpoint.rowMapColumn'), t('settings.api.endpoint.sortMapName')]} />
              </FieldRow>
            </>
          )}
          <FieldRow>
            <label title={t('settings.api.endpoint.opSuffixHint')}>{t('settings.api.endpoint.opSuffix')}</label>
            <Input
              value={value.filter_op_suffix ?? ''}
              onChange={(e) => set(e.target.value ? { filter_op_suffix: e.target.value } : { filter_op_suffix: undefined, filter_ops: undefined })}
              placeholder="__op"
              style={{ fontFamily: fonts.mono }}
              title={t('settings.api.endpoint.opSuffixHint')}
            />
          </FieldRow>
          {value.filter_op_suffix && (
            <FieldRow>
              <label title={t('settings.api.endpoint.opWordsHint')}>{t('settings.api.endpoint.opWords')}</label>
              <RowMapEditor value={value.filter_ops ?? undefined} onChange={(m) => set({ filter_ops: m })} rowsField="" heads={['notEquals', 'ne']} />
            </FieldRow>
          )}
          <FieldRow>
            <label title={t('settings.api.endpoint.emptyOnHint')}>{t('settings.api.endpoint.emptyOn')}</label>
            <Input
              value={(value.empty_on ?? []).join(', ')}
              onChange={(e) => {
                const list = e.target.value.split(',').map((x) => x.trimStart())
                set({ empty_on: list.some((x) => x.trim()) ? list.filter((x, k) => x.trim() || k === list.length - 1) : undefined })
              }}
              onBlur={() => {
                const clean = (value.empty_on ?? []).map((x) => x.trim()).filter((x) => x)
                set({ empty_on: clean.length ? clean : undefined })
              }}
              placeholder="404, no active users"
              title={t('settings.api.endpoint.emptyOnHint')}
            />
          </FieldRow>
        </>
      )}
      <FieldRow>
        <label title={t('settings.api.endpoint.errorFieldsHint')}>{t('settings.api.endpoint.errorFields')}</label>
        <Input
          value={(value.error_fields ?? []).join(', ')}
          onChange={(e) => {
            const list = e.target.value.split(',').map((x) => x.trim())
            set({ error_fields: list.some((x) => x) ? list.filter((x, k) => x || k === list.length - 1) : undefined })
          }}
          onBlur={() => {
            const clean = (value.error_fields ?? []).filter((x) => x)
            if (clean.length !== (value.error_fields ?? []).length) set({ error_fields: clean.length ? clean : undefined })
          }}
          placeholder="errors, result.messages"
          title={t('settings.api.endpoint.errorFieldsHint')}
        />
      </FieldRow>
      <FieldRow>
        <label title={t('settings.api.endpoint.messageFieldHint')}>{t('settings.api.endpoint.messageField')}</label>
        <Input
          value={value.message_field ?? ''}
          onChange={(e) => set({ message_field: e.target.value || undefined })}
          placeholder="statusMessage"
          title={t('settings.api.endpoint.messageFieldHint')}
        />
      </FieldRow>
      <FieldRow>
        <label title={t('settings.api.endpoint.warningFieldsHint')}>{t('settings.api.endpoint.warningFields')}</label>
        <Input
          value={(value.warning_fields ?? []).join(', ')}
          onChange={(e) => {
            const list = e.target.value.split(',').map((x) => x.trim())
            set({ warning_fields: list.some((x) => x) ? list.filter((x, k) => x || k === list.length - 1) : undefined })
          }}
          onBlur={() => {
            const clean = (value.warning_fields ?? []).filter((x) => x)
            if (clean.length !== (value.warning_fields ?? []).length) set({ warning_fields: clean.length ? clean : undefined })
          }}
          placeholder="warnings, result.errors[errorLevel=2]"
          title={t('settings.api.endpoint.warningFieldsHint')}
        />
      </FieldRow>
      <FieldRow>
        <label>{t('settings.api.endpoint.responseField')}</label>
        <Input
          value={value.response_field ?? ''}
          onChange={(e) => set({ response_field: e.target.value || undefined })}
          placeholder="data.items"
        />
      </FieldRow>
      </Part>
      <Part $on={stage === 'general'}>
      <FieldRow>
        <label>{t('settings.api.endpoint.description')}</label>
        <Input
          value={value.description ?? ''}
          onChange={(e) => set({ description: e.target.value || undefined })}
          placeholder={t('settings.api.endpoint.descriptionPlaceholder')}
        />
      </FieldRow>
      <FieldRow>
        <label title={t('settings.api.endpoint.groupHint')}>{t('settings.api.endpoint.group')}</label>
        <Input
          value={value.group ?? ''}
          onChange={(e) => set({ group: e.target.value || undefined })}
          placeholder={t('settings.api.endpoint.groupPlaceholder')}
          title={t('settings.api.endpoint.groupHint')}
        />
      </FieldRow>

      </Part>
      <Part $on={stage === 'answer'}>
      <SectionHead>
        {t('settings.api.endpoint.responseMappings')}
        {' — '}
        <span style={{ textTransform: 'none', letterSpacing: 0 }}>
          {t('settings.api.endpoint.responseMappingsHint')}
        </span>
      </SectionHead>
      {respMapEntries.length === 0 && (
        <Hint>{t('settings.api.endpoint.responseMappingsEmpty')}</Hint>
      )}
      {respMapEntries.map(([key, val], i) => (
        <MapRow key={`${key}-${i}`}>
          <Input
            value={key}
            onChange={(e) => {
              const nk = e.target.value
              const copy = { ...respMap }
              delete copy[key]
              if (nk) copy[nk] = val
              set({ response_map: Object.keys(copy).length ? copy : undefined })
            }}
            placeholder="logical_name"
          />
          <Input
            value={val}
            onChange={(e) => set({ response_map: { ...respMap, [key]: e.target.value } })}
            placeholder="data.0.field"
          />
          <Button
            $variant="ghost" $size="sm"
            onClick={() => {
              const copy = { ...respMap }
              delete copy[key]
              set({ response_map: Object.keys(copy).length ? copy : undefined })
            }}
            title={t('common.remove')}
          >
            <Trash2 size={13} />
          </Button>
        </MapRow>
      ))}
      <Button
        $variant="ghost" $size="sm" style={{ alignSelf: 'flex-start' }}
        onClick={() => {
          // Find a fresh placeholder key.
          let k = 'new_mapping'; let n = 1
          while (k in respMap) { n += 1; k = `new_mapping_${n}` }
          set({ response_map: { ...respMap, [k]: '' } })
        }}
      >
        <Plus size={13} /> {t('settings.api.endpoint.addMapping')}
      </Button>

      </Part>
      <Part $on={stage === 'inputs'}>
      <SectionHead>
        {t('settings.api.endpoint.parameters')}
        {' — '}
        <span style={{ textTransform: 'none', letterSpacing: 0 }}>
          {t('settings.api.endpoint.parametersHint')}
        </span>
      </SectionHead>
      {params.length === 0 && (
        <Hint>{t('settings.api.endpoint.parametersEmpty')}</Hint>
      )}
      {dates && datesSentAsGiven(dates, params).length > 0 && (
        <Banner $tone="warning" data-endpoint-dates-as-given>{t('settings.api.endpoint.datesAsGiven', { names: datesSentAsGiven(dates, params).join(', ') })}</Banner>
      )}
      {params.map((p, i) => {
        const open = openParam === i
        const change = (q: Partial<typeof p>) => { const next = params.slice(); next[i] = { ...p, ...q }; setParams(next) }
        return (
          <ParamCard key={i} $open={open}>
            <ParamHead type="button" onClick={() => setOpenParam(open ? null : i)}>
              {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
              <span className="name">{p.name || '—'}</span>
              {p.label && <span className="label">{p.label}</span>}
              <span className="grow" />
              {p.default != null && p.default !== '' && <span className="meta">= {p.default}</span>}
              {p.required && <span className="req">{t('settings.api.endpoint.paramRequired')}</span>}
              <span className="del" role="button" tabIndex={-1} title={t('common.remove')}
                onKeyDown={(e) => { if (e.key === 'Enter') { e.stopPropagation(); setParams(params.filter((_, k) => k !== i)); setOpenParam(null) } }}
                onClick={(e) => { e.stopPropagation(); setParams(params.filter((_, k) => k !== i)); setOpenParam(null) }}><Trash2 size={13} /></span>
            </ParamHead>
            {open && (
              <ParamBody>
                <FieldRow><label>{t('settings.api.endpoint.paramName')}</label>
                  <Input value={p.name} placeholder="reportName" onChange={(e) => change({ name: e.target.value })} /></FieldRow>
                <FieldRow><label>{t('settings.api.endpoint.paramLabel')}</label>
                  <Input value={p.label ?? ''} placeholder="Report Name" onChange={(e) => change({ label: e.target.value || undefined })} /></FieldRow>
                <FieldRow><label>{t('settings.api.endpoint.paramDefault')}</label>
                  <Input value={p.default ?? ''} onChange={(e) => change({ default: e.target.value || undefined })} /></FieldRow>
                <FieldRow><label>{t('settings.api.endpoint.paramExample')}</label>
                  <Input value={p.example ?? ''} onChange={(e) => change({ example: e.target.value || undefined })} /></FieldRow>
                <FieldRow style={{ gridColumn: '1 / -1' }}><label>{t('settings.api.endpoint.paramHelp')}</label>
                  <Input value={p.help ?? ''} onChange={(e) => change({ help: e.target.value || undefined })} /></FieldRow>
                <FieldRow style={{ gridColumn: '1 / -1' }}><label>{t('settings.api.endpoint.paramChoices')}</label>
                  <Input
                    value={(p.choices ?? []).join(', ')}
                    onChange={(e) => {
                      const list = e.target.value.split(',').map((x) => x.trim())
                      // keep a trailing blank while the operator is typing the next value; saved without it
                      change({ choices: list.some((x) => x) ? list.filter((x, k) => x || k === list.length - 1) : undefined })
                    }}
                    onBlur={() => {
                      const clean = (p.choices ?? []).filter((x) => x)
                      if (clean.length !== (p.choices ?? []).length) change({ choices: clean.length ? clean : undefined })
                    }}
                  /></FieldRow>
                <ParamLookupFields Row={FieldRow} value={{ lookup: p.lookup, lookup_connector: p.lookup_connector, lookup_binds: p.lookup_binds }} onChange={(next) => change(next)} />
                <Checkbox checked={p.required === true} onChange={(v: boolean) => change({ required: v ? true : undefined })} label={t('settings.api.endpoint.paramRequired')} />
                <Checkbox checked={p.type === 'date'} onChange={(v: boolean) => change({ type: v ? 'date' : undefined })}
                  label={<span title={t('settings.api.endpoint.paramDateHint')}>{t('settings.api.endpoint.paramDate')}</span>} />
                {/* a list of rows the body repeats: {{#NAME}}…{{/NAME}} (a JD Edwards form's grid rows) */}
                <Checkbox checked={p.type === 'rows'} onChange={(v: boolean) => change({ type: v ? 'rows' : undefined })}
                  label={<span title={t('settings.api.endpoint.paramRowsHint')}>{t('settings.api.endpoint.paramRows')}</span>} />
              </ParamBody>
            )}
          </ParamCard>
        )
      })}
      <Button
        $variant="ghost" $size="sm" style={{ alignSelf: 'flex-start' }}
        onClick={() => setParams([...params, { name: '' }])}
      >
        <Plus size={13} /> {t('settings.api.endpoint.addParam')}
      </Button>
      </Part>
      </EpSide>
    </EpSplit>
  )
}

// ── Webhooks tab — placeholder for the inbound-webhook slice ──────────────────────────────
function WebhooksTab() {
  const { t } = useTranslation()
  return (
    <Stack gap={10}>
      <Hint>{t('settings.api.webhooks.coming')}</Hint>
    </Stack>
  )
}

// ── Test tab ───────────────────────────────────────────────────────────────────────────────
function TestTab({ connectorName, value }: { connectorName: string; value: ApiConnector }) {
  const { t } = useTranslation()
  const endpoints = useMemo(() => value.endpoints ?? [], [value.endpoints])
  const [selEndpoint, setSelEndpoint] = useState<string>(endpoints[0]?.name ?? '')
  const ep = useMemo(() => endpoints.find((e) => e.name === selEndpoint), [endpoints, selEndpoint])
  // The parameter values the operator overrides for this run. Initialised from each
  // parameter's ``default`` so the operator only has to change what they want to vary.
  const [paramValues, setParamValues] = useState<Record<string, string>>({})
  // When the endpoint changes, re-seed the inputs from its declared parameters.
  useEffect(() => {
    if (!ep) { setParamValues({}); return }
    const seeded: Record<string, string> = {}
    for (const p of ep.params ?? []) seeded[p.name] = p.default ?? ''
    setParamValues(seeded)
  }, [ep])
  const [extraParams, setExtraParams] = useState<Array<{ name: string; value: string }>>([])
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<unknown>(null)
  const [error, setError] = useState<string | null>(null)

  const run = async () => {
    if (!ep) return
    setBusy(true); setError(null); setResult(null)
    try {
      const params: Record<string, string> = { ...paramValues }
      for (const x of extraParams) if (x.name) params[x.name] = x.value
      const r = await api.post<unknown>('/admin/config/api/test', {
        config: value,
        name: connectorName,
        test_endpoint: ep.name,
        params,
      })
      setResult(r)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  // Connector-only test (no endpoint): just validate the config + try OAuth2 token fetch.
  const runConnectorOnly = async () => {
    setBusy(true); setError(null); setResult(null)
    try {
      const r = await api.post<unknown>('/admin/config/api/test', { config: value })
      setResult(r)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Stack gap={4}>
      <SectionHead>{t('settings.api.test.section')}</SectionHead>
      {endpoints.length === 0 ? (
        <>
          <Hint>{t('settings.api.test.noEndpoints')}</Hint>
          <Row gap={10} style={{ marginTop: 8 }}>
            <Button $variant="primary" $size="sm" disabled={busy} onClick={runConnectorOnly}>
              <Activity size={13} /> {t('settings.api.test.runConnector')}
            </Button>
            {busy && <Hint>{t('common.loading')}</Hint>}
          </Row>
        </>
      ) : (
        <>
          <FieldRow>
            <label>{t('settings.api.test.endpoint')}</label>
            <SearchSelect
              value={selEndpoint}
              options={[...endpoints].sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: 'base' })).map((e) => ({
                value: e.name,
                label: e.label ?? e.name,
                mono: e.name,
              }))}
              onChange={(v) => setSelEndpoint(v ?? '')}
            />
          </FieldRow>
          <SectionHead>{t('settings.api.test.parameters')}</SectionHead>
          <Hint>{t('settings.api.test.paramsHint')}</Hint>
          {(ep?.params ?? []).map((p) => (
            <TestParamRow key={p.name}>
              <Input value={p.name} readOnly />
              {p.choices?.length ? (
                <SearchSelect
                  value={paramValues[p.name] ?? ''}
                  options={p.choices.map((c) => ({ value: c, label: c }))}
                  onChange={(v) => setParamValues((prev) => ({ ...prev, [p.name]: v ?? '' }))}
                  placeholder={p.default ?? ''}
                  clearable
                />
              ) : (
                <Input
                  value={paramValues[p.name] ?? ''}
                  onChange={(e) => setParamValues((prev) => ({ ...prev, [p.name]: e.target.value }))}
                  placeholder={p.default ?? p.example ?? ''}
                />
              )}
              {(p.help || p.example) && (
                <ParamHelp>
                  {p.help}{p.help && p.example ? ' — ' : ''}{p.example ? t('settings.api.endpoint.paramExampleIs', { v: p.example }) : ''}
                </ParamHelp>
              )}
            </TestParamRow>
          ))}
          {extraParams.map((x, i) => (
            <TestParamRow key={`extra-${i}`}>
              <Input
                value={x.name}
                onChange={(e) => {
                  const next = extraParams.slice()
                  next[i] = { ...x, name: e.target.value }
                  setExtraParams(next)
                }}
                placeholder="param name"
              />
              <Row gap={6}>
                <Input
                  value={x.value}
                  onChange={(e) => {
                    const next = extraParams.slice()
                    next[i] = { ...x, value: e.target.value }
                    setExtraParams(next)
                  }}
                  placeholder="value"
                />
                <Button $variant="ghost" $size="sm" onClick={() => setExtraParams(extraParams.filter((_, j) => j !== i))}>
                  <Trash2 size={13} />
                </Button>
              </Row>
            </TestParamRow>
          ))}
          <Button
            $variant="ghost" $size="sm" style={{ alignSelf: 'flex-start' }}
            onClick={() => setExtraParams([...extraParams, { name: '', value: '' }])}
          >
            <Plus size={13} /> {t('settings.api.test.addParam')}
          </Button>
          <SectionHead>{t('settings.api.test.result')}</SectionHead>
          <Row gap={10}>
            <Button $variant="primary" $size="sm" disabled={busy || !ep} onClick={run}>
              <Activity size={13} /> {t('settings.api.test.run')}
            </Button>
            {busy && <Hint>{t('common.loading')}</Hint>}
          </Row>
        </>
      )}
      {error && <Banner $tone="error">{error}</Banner>}
      {result != null && (
        <ResultBox>{JSON.stringify(result, null, 2)}</ResultBox>
      )}
      {/* Use `connectorName` so it isn't an unused prop; surfaces in the panel header. */}
      <Hint style={{ marginTop: 12 }}>{t('settings.api.test.runsAgainst', { name: connectorName })}</Hint>
    </Stack>
  )
}
