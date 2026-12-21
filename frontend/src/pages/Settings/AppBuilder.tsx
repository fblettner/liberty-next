// Liberty Next → Administer → App — the master settings file (``config/app.toml``). Edits a curated subset of
// AppSettings + AISettings + LicenseSettings + OIDCSettings. Sensitive fields (license.key,
// ai.api_key, oidc.client_secret) round-trip masked: GET returns them empty with a
// ``<field>_set: bool`` indicator; PUT encrypts new plaintext with the install master key
// (``ENC:…`` on disk). The other secrets (jwt_secret, master_key) stay env-only. Saving
// rewrites only the edited tables on disk; other sections are preserved verbatim. Changes
// don't take effect live — app.toml is loaded once at startup — so a restart banner is shown.
// The sections are a list on the left, in the order an installation is set up (services/appSections.ts), each
// line saying its state; the picked one's fields are beside.
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import {
  Save, Undo2, Settings as SettingsIcon, Sparkles, AlertTriangle, X,
  KeyRound, ShieldCheck, FileText, RefreshCw, Bell, ScrollText, Workflow, GitCompare, Lock, Plus,
  Monitor, ExternalLink, Package,
} from 'lucide-react'
import { api, ApiError } from '../../api/client'
import { failureOf, type SaveFailure } from '../../services/saveProblems'
import {
  Banner, Button, HeaderActions, Checkbox, Hint, Input, PasswordInput, SaveProblems, SearchSelect, SpinnerRing, Tag, Textarea, FieldGrid, GridField,
} from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'
import { AiStartersEditor, ModelsPicker } from './AiStartersEditor'
import { groupedSections, pickedSection, splitLabel, type AppSectionKey } from '../../services/appSections'
import { NavList, NavPanel, NavSplit } from '../../common/NavList'
import { useDirtyGuard } from '../../tabs/dirtyGuard'
import type { LicenseInfo } from '../../types/license'
import { keysOf, type LicenseFields } from '../../services/licenseKeys'
import { LicenseKeys } from './LicenseKeys'
import { PackageSources, type PackageSource } from './PackageSources'

interface AppSection {
  name: string
  environment: string
  host: string
  port: number
  log_level: string
  hot_reload: boolean
  default_language: string
  oracle_thick: boolean
  default_period: string
  default_page_size: number
  dashboard_cache_seconds: number
  tabs_multi: boolean
  tabs_close_on_app_switch: boolean
  tabs_max: number
  drill_inline: boolean
  /** ``NAME → address`` — what ``#URL.NAME#`` becomes in an ``open_url`` / a ``url`` menu item. */
  external_urls: Record<string, string>
  log_format: string
  /** null = the default file; '' = off. */
  log_file: string | null
  log_file_max_mb: number
  upload_max_mb: number
  log_file_backups: number
  base_path: string
  /** The address users reach the server at — what a password-reset mail links to. */
  public_url: string
}
interface AiSection {
  enabled: boolean
  model: string
  max_tokens: number
  max_iterations: number
  system_prompt: string
  thinking: boolean
  effort: string
  request_timeout: number
  connector_tools: boolean
  sql_max_rows: number
  usage_retention_days: number
  api_tool: boolean
  scaffold_tools: boolean
  ops_tools: boolean
  write_tools: boolean
  hide_sensitive: boolean
  mcp_changes: boolean
  explorer_tools: boolean
  app_tools: boolean
  mcp_enabled: boolean
  mcp_token_max_days: number
  attachment_max_mb: number
  allowed_connectors: string[]
  web_fetch_domains: string[]
  web_fetch_max_uses: number
  allowed_models: string[]
  starters: Record<string, string[]>
  /** Plaintext or ``ENC:…`` ciphertext. GET returns the on-disk value verbatim;
   *  PUT round-trips ``ENC:`` unchanged (encrypt() is idempotent), encrypts a
   *  plaintext edit, and writes empty as empty (operator clear). Same pattern
   *  pools / API connectors use for their password / auth_token fields. */
  api_key: string
}
type LicenseSection = LicenseFields
interface OidcSection {
  enabled: boolean
  discovery_url: string
  client_id: string
  client_secret: string
  scopes: string
  username_claim: string
  email_claim: string
  name_claim: string
  redirect_url: string
  frontend_redirect: string
  attribute_claims: Record<string, string>
  session_secret: string
  // accounts and roles from the identity provider (liberty/auth/oidc_roles.py)
  auto_create: boolean
  default_roles: string[]
  allowed_domains: string[]
  roles_claim: string
  role_map: Record<string, string[]>
  match_role_names: boolean
}
interface NotifySection {
  enabled: boolean
  pool: string
  smtp_host: string
  smtp_port: number
  smtp_user: string
  smtp_password: string
  smtp_from: string
  smtp_tls: boolean
  smtp_ssl: boolean
  smtp_timeout: number
  retention_days: number
}
interface AuthSection {
  backend: string
  pool: string
  jwt_issuer: string
  access_token_ttl: number
  refresh_token_ttl: number
  refresh_reuse_grace: number
  login_max_failures: number
  login_window_seconds: number
  api_token_max_days: number
}
interface JobsSection { enabled: boolean; pool: string; run_log_max_lines: number; files_dir: string | null; max_upload_mb: number; shutdown_wait: number }
interface ChangesetsSection { enabled: boolean; pool: string; retention_days: number }
interface ReadonlyRow { key: string; value: string; reason: string }
interface ModelChoice { id: string; label: string }
interface Choices {
  log_levels: string[]
  effort_levels: string[]
  connectors: string[]
  models: ModelChoice[]
  pools?: string[]
  roles?: string[]
}
interface AppParsed {
  path: string
  app: AppSection
  ai: AiSection
  license: LicenseSection
  oidc: OidcSection
  notify?: NotifySection
  auth?: AuthSection
  jobs?: JobsSection
  changesets?: ChangesetsSection
  packages?: { sources: PackageSource[] }
  readonly?: ReadonlyRow[]
  choices: Choices
}
// PDF branding (``[reports.branding]`` in app.toml) — applied to every report
// rendered through the framework. Layered precedence at render time:
//   framework defaults  <  this section  <  per-report pdf_options
// Lives next to the rest of the app settings (it's in the same file), surfaced
// as its own collapsible panel below.
interface BrandingFields {
  author: string
  primary_color: string
  primary_color_light: string
  cover_eyebrow: string
  cover_ref: string
  footer_left: string
}
interface BrandingResponse {
  path: string
  branding: BrandingFields
  defaults: BrandingFields
}

const Shell = styled.div`display: flex; flex-direction: column; gap: 12px; flex: 1; min-height: 0;`
const Chips = styled.div`display: flex; flex-wrap: wrap; gap: 6px; align-items: center; min-height: 32px;`
const RowFlex = styled.div`display: flex; gap: 10px; align-items: center; flex-wrap: wrap;`
// The fields of a section sit on one grid: the same columns in every row, and — in each row — three lines shared
// by its fields: the labels, the controls, the explanations. So the controls line up from one field to the next
// whatever a label or an explanation takes, and from one section to the next.
/** A field of the page: its label above (short — what it carried in parentheses is the line under the control). */
function Field({ label, wide, children }: { label: string; wide?: boolean; children: ReactNode }) {
  const { label: short, help } = splitLabel(label)
  return <GridField label={short} help={help} wide={wide}>{children}</GridField>
}
const ColorRow = styled.div`display: flex; align-items: center; gap: 8px;`
const ColorSwatch = styled.span<{ $color: string }>`
  width: 28px; height: 28px; border-radius: ${radius.sm};
  border: 1px solid ${colors.border};
  background: ${({ $color }) => $color || 'transparent'};
  flex-shrink: 0;
`
const InlineActions = styled.div`display: flex; align-items: center; gap: 6px;`
const ReadonlyGrid = styled.div`
  display: grid; grid-template-columns: minmax(200px, auto) minmax(160px, 1fr) minmax(0, 1.4fr); gap: 6px 14px; font-size: ${fontSize.sm};
  & .k { font-family: ${fonts.mono}; color: ${colors.text.primary}; }
  & .v { font-family: ${fonts.mono}; color: ${colors.text.secondary}; overflow-wrap: anywhere; }
  & .why { color: ${colors.text.muted}; }
`

const PERIOD_PRESETS = ['thisMonth', 'lastMonth', 'thisQuarter', 'thisYear', 'lastYear', 'last12', 'last30', 'last7', 'today', 'yesterday', 'all']

const DEFAULTS: {
  app: AppSection; ai: AiSection; license: LicenseSection; oidc: OidcSection; notify: NotifySection; branding: BrandingFields;
  auth: AuthSection; jobs: JobsSection; changesets: ChangesetsSection; packages: { sources: PackageSource[] };
} = {
  app: { name: 'Liberty Next', environment: '', host: '0.0.0.0', port: 8000, log_level: 'info', hot_reload: false, default_language: 'en', oracle_thick: false, default_period: 'thisMonth', default_page_size: 50, dashboard_cache_seconds: 60, tabs_multi: true, tabs_close_on_app_switch: false, tabs_max: 5, drill_inline: false, log_format: 'text', log_file: null, log_file_max_mb: 10, log_file_backups: 5, upload_max_mb: 1024, base_path: '', public_url: '', external_urls: {} },
  ai: {
    enabled: true, model: 'claude-opus-5-5', max_tokens: 8192, max_iterations: 15, system_prompt: '',
    thinking: false, effort: '', request_timeout: 120,
    connector_tools: true, sql_max_rows: 200, usage_retention_days: 90, api_tool: false, scaffold_tools: false, ops_tools: false, write_tools: false, hide_sensitive: false, explorer_tools: true, app_tools: true, mcp_enabled: false, mcp_changes: false, mcp_token_max_days: 366, attachment_max_mb: 10, allowed_connectors: [],
    web_fetch_domains: [], web_fetch_max_uses: 5, allowed_models: [], starters: {}, api_key: '',
  },
  license: { key: '', keys: [], usage_url: 'https://nomalms.nomana-it.fr/api/usage', usage_verify_tls: true },
  oidc: {
    enabled: false, discovery_url: '', client_id: '', client_secret: '',
    scopes: 'openid email profile', username_claim: 'preferred_username',
    email_claim: 'email', name_claim: 'name', redirect_url: '', frontend_redirect: '', attribute_claims: {}, session_secret: '',
    auto_create: true, default_roles: [], allowed_domains: [], roles_claim: '', role_map: {}, match_role_names: false,
  },
  notify: {
    enabled: true, pool: 'default', smtp_host: '', smtp_port: 587, smtp_user: '', smtp_password: '', smtp_from: '',
    smtp_tls: true, smtp_ssl: false, smtp_timeout: 20, retention_days: 90,
  },
  branding: {
    author: '', primary_color: '', primary_color_light: '',
    cover_eyebrow: '', cover_ref: '', footer_left: '',
  },
  auth: { backend: 'toml', pool: 'default', jwt_issuer: 'liberty-next', access_token_ttl: 3600, refresh_token_ttl: 1209600, refresh_reuse_grace: 60, login_max_failures: 10, login_window_seconds: 300, api_token_max_days: 366 },
  jobs: { enabled: true, pool: 'default', run_log_max_lines: 5000, files_dir: null, max_upload_mb: 200, shutdown_wait: 30 },
  changesets: { enabled: true, pool: 'default', retention_days: 0 },
  packages: { sources: [{ name: 'nomana', kind: 'nomalms', through: 'nomalms' }] },
}

type SectionKey = AppSectionKey
const PICKED_STORAGE_KEY = 'liberty:appbuilder:picked'
const rememberedSection = (): string | null => { try { return localStorage.getItem(PICKED_STORAGE_KEY) } catch { return null } }

export default function AppBuilder() {
  const { t } = useTranslation()
  const [app, setApp] = useState<AppSection>(DEFAULTS.app)
  const [ai, setAi] = useState<AiSection>(DEFAULTS.ai)
  const [license, setLicense] = useState<LicenseSection>(DEFAULTS.license)
  // what the server says of each key (GET /api/license) at the last load
  const [licenseInfo, setLicenseInfo] = useState<LicenseInfo | null>(null)
  const [oidc, setOidc] = useState<OidcSection>(DEFAULTS.oidc)
  const [notify, setNotify] = useState<NotifySection>(DEFAULTS.notify)
  const [auth, setAuth] = useState<AuthSection>(DEFAULTS.auth)
  const [jobs, setJobs] = useState<JobsSection>(DEFAULTS.jobs)
  const [changesets, setChangesets] = useState<ChangesetsSection>(DEFAULTS.changesets)
  const [packages, setPackages] = useState<{ sources: PackageSource[] }>(DEFAULTS.packages)
  const [readonly, setReadonly] = useState<ReadonlyRow[]>([])
  const [branding, setBranding] = useState<BrandingFields>(DEFAULTS.branding)
  // The framework's hard-coded defaults — used as input placeholders + by the
  // "Reset to defaults" button. Loaded alongside the current values so the UI
  // knows what "empty" actually means.
  const [brandingDefaults, setBrandingDefaults] = useState<BrandingFields>(DEFAULTS.branding)
  const [choices, setChoices] = useState<Choices>({ log_levels: [], effort_levels: [], connectors: [], models: [] })
  const [path, setPath] = useState('')
  // a save the server refused: each problem names the section and the field it is in
  const [failure, setFailure] = useState<SaveFailure | null>(null)
  const [original, setOriginal] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const [restartHint, setRestartHint] = useState(false)
  const [remembered, setRemembered] = useState<string | null>(rememberedSection)
  const pick = (k: SectionKey) => {
    setRemembered(k)
    try { localStorage.setItem(PICKED_STORAGE_KEY, k) } catch { /* ignore */ }
  }

  const load = useCallback(async () => {
    setLoading(true); setError(null); setStatus(null); setRestartHint(false)
    try {
      // app/parsed + branding live in the same file (app.toml) but are exposed
      // by separate endpoints — fetch them concurrently, populate state once
      // both resolve. A branding fetch failure isn't fatal: the rest of the
      // App tab still works; we just seed branding from defaults and surface
      // the error.
      const [r, b, lic] = await Promise.all([
        api.get<AppParsed>('/admin/config/app/parsed'),
        api.get<BrandingResponse>('/admin/config/reports/branding').catch(() => null),
        api.get<LicenseInfo>('/api/license').catch(() => null),
      ])
      setLicenseInfo(lic)
      setPath(r.path)
      setApp(r.app)
      setAi(r.ai)
      setLicense({ ...r.license, keys: r.license.keys ?? [] })
      setOidc(r.oidc)
      setNotify({ ...DEFAULTS.notify, ...(r.notify ?? {}) })
      const loadedAuth = { ...DEFAULTS.auth, ...(r.auth ?? {}) }
      const loadedJobs = { ...DEFAULTS.jobs, ...(r.jobs ?? {}) }
      const loadedCs = { ...DEFAULTS.changesets, ...(r.changesets ?? {}) }
      const loadedPackages = r.packages ?? DEFAULTS.packages
      setAuth(loadedAuth); setJobs(loadedJobs); setChangesets(loadedCs); setPackages(loadedPackages); setReadonly(r.readonly ?? [])
      setChoices(r.choices)
      const loadedBranding = b?.branding ?? DEFAULTS.branding
      setBranding(loadedBranding)
      setBrandingDefaults(b?.defaults ?? DEFAULTS.branding)
      setOriginal(JSON.stringify({
        app: r.app, ai: r.ai, license: { ...r.license, keys: r.license.keys ?? [] }, oidc: r.oidc, notify: { ...DEFAULTS.notify, ...(r.notify ?? {}) }, branding: loadedBranding,
        auth: loadedAuth, jobs: loadedJobs, changesets: loadedCs, packages: loadedPackages,
      }))
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { void load() }, [load])

  const dirty = useMemo(
    // Same key order as `original` (set in load), so an untouched form compares equal.
    () => JSON.stringify({ app, ai, license, oidc, notify, branding, auth, jobs, changesets, packages }) !== original,
    [app, ai, license, oidc, notify, branding, auth, jobs, changesets, packages, original],
  )
  useDirtyGuard(dirty)          // the shell asks before a closed tab or a reload loses these edits

  const discard = () => {
    if (!original) return
    try {
      const seed = JSON.parse(original) as {
        app: AppSection; ai: AiSection; license: LicenseSection; oidc: OidcSection; notify: NotifySection; branding: BrandingFields;
        auth: AuthSection; jobs: JobsSection; changesets: ChangesetsSection; packages: { sources: PackageSource[] };
      }
      setApp(seed.app); setAi(seed.ai); setLicense(seed.license); setOidc(seed.oidc); setNotify(seed.notify); setBranding(seed.branding)
      setAuth(seed.auth); setJobs(seed.jobs); setChangesets(seed.changesets); setPackages(seed.packages ?? DEFAULTS.packages)
      setStatus(null); setError(null); setRestartHint(false)
    } catch { /* ignore */ }
  }

  const resetBrandingToDefaults = () => {
    setBranding({ ...brandingDefaults })
  }

  const save = async () => {
    setBusy(true); setError(null); setStatus(null); setFailure(null)
    try {
      // Sensitive fields (ai.api_key, license.key, oidc.client_secret) round-trip
      // their on-disk value naturally: when the operator hasn't touched the field,
      // the ENC: ciphertext from GET sits in state and gets sent back verbatim;
      // backend's encrypt() is idempotent on ENC: values so it stays as-is. A new
      // plaintext gets encrypted on write. An empty input clears the on-disk value.
      // Same pattern as PoolsBuilder / ConnectorsBuilder.
      const r = await api.put<{ saved: boolean; requires_restart?: boolean }>(
        '/admin/config/app/parsed',
        { app, ai, license, oidc, notify, auth, jobs, changesets, packages },
      )
      // Branding lives in the same file but has its own endpoint — second PUT,
      // so a typo here doesn't poison the app/ai/license/oidc save above.
      // Live-applies: next /api/reports/.../run picks the new values up.
      await api.put<{ saved: boolean; path: string }>(
        '/admin/config/reports/branding',
        { branding },
      )
      // Reload — refreshes the _set flags from disk so the masked rows update from "not
      // configured" to dots immediately after a first-time Set.
      await load()
      setStatus(t('settings.app.saved', { path }))
      if (r?.requires_restart) setRestartHint(true)
    } catch (e) {
      setFailure(failureOf(e))
    } finally { setBusy(false) }
  }

  if (loading) return <SpinnerRing size={16} thickness={2} />

  // a section: its title, its icon, what it says of its state, and its fields — listed on the left in the
  // order an installation is set up (services/appSections.ts), the picked one beside
  const renderSection = (
    key: SectionKey, title: string, icon: ReactNode, badge: string, body: ReactNode,
  ): AppSectionView => ({ key, title, icon, badge, body })

  return (
    <Shell>
      {/* Save / Discard sit in the page header, before Reload config (in a row here when there is no header) */}
      <HeaderActions>
        {dirty && <span style={{ color: colors.text.muted, fontSize: fontSize.sm }}>{t('settings.unsaved')}</span>}
        <Button $variant="ghost" $size="sm" onClick={discard} disabled={busy || !dirty}>
          <Undo2 size={13} /> {t('common.discard')}
        </Button>
        <Button $variant="primary" $size="sm" onClick={() => void save()} disabled={busy || !dirty}>
          {busy ? <SpinnerRing size={13} thickness={2} /> : <Save size={13} />} {t('common.save')}
        </Button>
      </HeaderActions>

      <Hint>
        {t('settings.app.intro')}
        {path && <> · <span style={{ fontFamily: fonts.mono }}>{path}</span></>}
      </Hint>
      {status && !restartHint && <Banner $tone="ok">{status}</Banner>}
      {error && <Banner $tone="error">{error}</Banner>}
      <SaveProblems failure={failure} />
      {restartHint && (
        <Banner $tone="info">
          <AlertTriangle size={14} style={{ marginRight: 6, verticalAlign: -2 }} />
          {t('settings.app.restart')}
        </Banner>
      )}

      <SectionsSplit sections={[
        renderSection(
          'app',
          t('settings.app.serverSection'),
          <SettingsIcon size={14} />,
          `${app.name} · :${app.port} · ${app.log_level}`,
          <>
            <FieldGrid>
              <Field label={t('settings.app.name')}>
                <Input value={app.name} onChange={(e) => setApp({ ...app, name: e.target.value })} />
              </Field>
              <Field label={t('settings.app.environment')}>
                <Input value={app.environment ?? ''} onChange={(e) => setApp({ ...app, environment: e.target.value })} placeholder="production" />
              </Field>
            </FieldGrid>
            <FieldGrid>
              <Field label={t('settings.app.host')}>
                <Input value={app.host} onChange={(e) => setApp({ ...app, host: e.target.value })} />
              </Field>
              <Field label={t('settings.app.port')}>
                <Input type="number" min={1} max={65535} value={app.port}
                  onChange={(e) => setApp({ ...app, port: Number(e.target.value) || 0 })} />
              </Field>
            </FieldGrid>
            <FieldGrid>
              <Field label={t('settings.app.logLevel')}>
                <div>
                  <SearchSelect value={app.log_level} options={choices.log_levels.map((l) => ({ value: l, label: l }))} onChange={(v) => setApp({ ...app, log_level: v })} />
                </div>
              </Field>
            </FieldGrid>
            <Checkbox label={t('settings.app.hotReload')}
              checked={app.hot_reload} onChange={(c) => setApp({ ...app, hot_reload: c })} />
            <Checkbox label={t('settings.app.oracleThick')}
              checked={app.oracle_thick} onChange={(c) => setApp({ ...app, oracle_thick: c })} />
            <FieldGrid>
              <Field label={t('settings.app.basePath')}>
                <Input value={app.base_path} onChange={(e) => setApp({ ...app, base_path: e.target.value })}
                  placeholder="/liberty" style={{ fontFamily: fonts.mono }} />
              </Field>
              <Field wide label={t('settings.app.publicUrl')}>
                <Input value={app.public_url ?? ''} onChange={(e) => setApp({ ...app, public_url: e.target.value })}
                  placeholder="https://liberty.example.com" style={{ fontFamily: fonts.mono }} />
              </Field>
            </FieldGrid>
          </>,
        ),

        renderSection(
          'display',
          t('settings.app.displaySection'),
          <Monitor size={14} />,
          `${app.default_language} · ${t(`period.${app.default_period}`)} · ${app.default_page_size}`,
          <>
            <FieldGrid>
              <Field label={t('settings.app.defaultLanguage')}>
                <Input value={app.default_language}
                  onChange={(e) => setApp({ ...app, default_language: e.target.value })} />
              </Field>
            </FieldGrid>
            <FieldGrid>
              <Field label={t('settings.app.defaultPeriod')}>
                <div>
                  <SearchSelect value={app.default_period} onChange={(v) => setApp({ ...app, default_period: v })}
                    options={PERIOD_PRESETS.map((k) => ({ value: k, label: t(`period.${k}`) }))} />
                </div>
              </Field>
              <Field label={t('settings.app.defaultPageSize')}>
                <Input type="number" min={10} max={10000} value={app.default_page_size}
                  onChange={(e) => setApp({ ...app, default_page_size: Number(e.target.value) || 50 })} />
              </Field>
              <Field label={t('settings.app.dashboardCache')}>
                <Input type="number" min={0} max={3600} value={app.dashboard_cache_seconds}
                  onChange={(e) => setApp({ ...app, dashboard_cache_seconds: Math.max(0, Number(e.target.value) || 0) })} />
              </Field>
              <Field label={t('settings.app.uploadMaxMb')}>
                <Input type="number" min={1} max={102400} value={app.upload_max_mb ?? 1024}
                  onChange={(e) => setApp({ ...app, upload_max_mb: Math.max(1, Number(e.target.value) || 1024) })} />
              </Field>
            </FieldGrid>
            <Checkbox label={t('settings.app.tabsMulti')}
              checked={app.tabs_multi} onChange={(c) => setApp({ ...app, tabs_multi: c })} />
            <Checkbox label={t('settings.app.tabsCloseOnSwitch')}
              checked={app.tabs_close_on_app_switch} onChange={(c) => setApp({ ...app, tabs_close_on_app_switch: c })} />
            <FieldGrid>
              <Field label={t('settings.app.tabsMax')}>
                <Input type="number" min={1} max={50} value={app.tabs_max} disabled={!app.tabs_multi}
                  onChange={(e) => setApp({ ...app, tabs_max: Math.min(50, Math.max(1, Number(e.target.value) || 5)) })} />
              </Field>
            </FieldGrid>
            <Checkbox label={t('settings.app.drillInline')}
              checked={app.drill_inline} onChange={(c) => setApp({ ...app, drill_inline: c })} />
          </>,
        ),

        renderSection(
          'links',
          t('settings.app.externalUrls'),
          <ExternalLink size={14} />,
          Object.keys(app.external_urls ?? {}).join(' · ') || '—',
          <>
            <Hint style={{ marginBottom: 6 }}>{t('settings.app.externalUrlsHint')}</Hint>
            <ClaimsEditor value={app.external_urls ?? {}} onChange={(v) => setApp({ ...app, external_urls: v })}
              addLabel={t('settings.app.externalUrlsAdd')} keyPlaceholder="JDE_WEB" valuePlaceholder="https://jde.example.com:8080/jde" arrow="=" valueWidth={340} />
          </>,
        ),

        renderSection(
          'log',
          t('settings.app.logSection'),
          <ScrollText size={14} />,
          `${app.log_format} · ${app.log_file === '' ? '—' : `${app.log_file_max_mb} MB × ${app.log_file_backups}`} · ${t('settings.app.restartSection')}`,
          <>
            <FieldGrid>
              <Field label={t('settings.app.logFormat')}>
                <div>
                  <SearchSelect value={app.log_format} onChange={(v) => setApp({ ...app, log_format: v || 'text' })}
                    options={[{ value: 'text', label: 'text' }, { value: 'json', label: 'json' }]} />
                </div>
              </Field>
            </FieldGrid>
            <Checkbox label={t('settings.app.logKeep')} checked={app.log_file !== ''}
              onChange={(c) => setApp({ ...app, log_file: c ? null : '' })} />
            {app.log_file !== '' && (
              <>
                <Field label={t('settings.app.logFile')}>
                  <Input value={app.log_file ?? ''} onChange={(e) => setApp({ ...app, log_file: e.target.value || null })}
                    style={{ fontFamily: fonts.mono }} />
                </Field>
                <FieldGrid>
                  <Field label={t('settings.app.logMaxMb')}>
                    <Input type="number" min={1} max={1024} value={app.log_file_max_mb}
                      onChange={(e) => setApp({ ...app, log_file_max_mb: Math.max(1, Number(e.target.value) || 10) })} />
                  </Field>
                  <Field label={t('settings.app.logBackups')}>
                    <Input type="number" min={0} max={100} value={app.log_file_backups}
                      onChange={(e) => setApp({ ...app, log_file_backups: Math.max(0, Number(e.target.value) || 0) })} />
                  </Field>
                </FieldGrid>
              </>
            )}
          </>,
        ),

        renderSection(
          'auth',
          t('settings.app.authSection'),
          <ShieldCheck size={14} />,
          `${auth.backend === 'db' ? t('settings.app.authBackendDb') : t('settings.app.authBackendToml')} · ${t('settings.app.restartSection')}`,
          <>
            <FieldGrid>
              <Field label={t('settings.app.authBackend')}>
                <div>
                  <SearchSelect value={auth.backend} onChange={(v) => setAuth({ ...auth, backend: v || 'toml' })}
                    options={[{ value: 'toml', label: t('settings.app.authBackendToml') }, { value: 'db', label: t('settings.app.authBackendDb') }]} />
                </div>
              </Field>
              {auth.backend === 'db' && (
                <Field label={t('settings.app.authPool')}>
                  <PoolSelect value={auth.pool} pools={choices.pools} onChange={(v) => setAuth({ ...auth, pool: v })} />
                </Field>
              )}
            </FieldGrid>
            <Hint>{t('settings.app.authBackendHint')}</Hint>
            <FieldGrid>
              <Field label={t('settings.app.authIssuer')}>
                <Input value={auth.jwt_issuer} onChange={(e) => setAuth({ ...auth, jwt_issuer: e.target.value })} />
              </Field>
              <NumField label={t('settings.app.authAccessTtl')} value={auth.access_token_ttl} min={60} onChange={(v) => setAuth({ ...auth, access_token_ttl: v })} />
              <NumField label={t('settings.app.authRefreshTtl')} value={auth.refresh_token_ttl} min={300} onChange={(v) => setAuth({ ...auth, refresh_token_ttl: v })} />
              <NumField label={t('settings.app.authGrace')} value={auth.refresh_reuse_grace} min={0} onChange={(v) => setAuth({ ...auth, refresh_reuse_grace: v })} />
            </FieldGrid>
            <FieldGrid>
              <NumField label={t('settings.app.authMaxFailures')} value={auth.login_max_failures} min={1} onChange={(v) => setAuth({ ...auth, login_max_failures: v })} />
              <NumField label={t('settings.app.authWindow')} value={auth.login_window_seconds} min={10} onChange={(v) => setAuth({ ...auth, login_window_seconds: v })} />
              <NumField label={t('settings.app.apiTokenDays')} value={auth.api_token_max_days ?? 366} min={1} onChange={(v) => setAuth({ ...auth, api_token_max_days: v })} />
            </FieldGrid>
          </>,
        ),

        renderSection(
          'jobs',
          t('settings.app.jobsSection'),
          <Workflow size={14} />,
          `${jobs.enabled ? jobs.pool : t('settings.app.oidcDisabled')} · ${t('settings.app.restartSection')}`,
          <>
            <Checkbox label={t('settings.app.jobsEnabled')} checked={jobs.enabled} onChange={(c) => setJobs({ ...jobs, enabled: c })} />
            <FieldGrid>
              <Field label={t('settings.app.jobsPool')}>
                <PoolSelect value={jobs.pool} pools={choices.pools} onChange={(v) => setJobs({ ...jobs, pool: v })} />
              </Field>
              <NumField label={t('settings.app.jobsLogLines')} value={jobs.run_log_max_lines} min={100} onChange={(v) => setJobs({ ...jobs, run_log_max_lines: v })} />
              <NumField label={t('settings.app.jobsMaxUpload')} value={jobs.max_upload_mb} min={1} onChange={(v) => setJobs({ ...jobs, max_upload_mb: v })} />
              <NumField label={t('settings.app.jobsShutdownWait')} value={jobs.shutdown_wait} min={0} onChange={(v) => setJobs({ ...jobs, shutdown_wait: v })} />
            </FieldGrid>
            <Field label={t('settings.app.jobsFilesDir')}>
              <Input value={jobs.files_dir ?? ''} onChange={(e) => setJobs({ ...jobs, files_dir: e.target.value || null })} style={{ fontFamily: fonts.mono }} />
            </Field>
          </>,
        ),

        renderSection(
          'changesets',
          t('settings.app.changesetsSection'),
          <GitCompare size={14} />,
          `${changesets.enabled ? changesets.pool : t('settings.app.oidcDisabled')} · ${t('settings.app.restartSection')}`,
          <>
            <Checkbox label={t('settings.app.changesetsEnabled')} checked={changesets.enabled} onChange={(c) => setChangesets({ ...changesets, enabled: c })} />
            <FieldGrid>
              <Field label={t('settings.app.changesetsPool')}>
                <PoolSelect value={changesets.pool} pools={choices.pools} onChange={(v) => setChangesets({ ...changesets, pool: v })} />
              </Field>
              <NumField label={t('settings.app.changesetsRetention')} value={changesets.retention_days} min={0} onChange={(v) => setChangesets({ ...changesets, retention_days: v })} />
            </FieldGrid>
          </>,
        ),

        renderSection(
          'license',
          t('settings.app.licenseSection'),
          <ShieldCheck size={14} />,
          keysOf(license).length
            ? t('settings.app.licenseConfiguredN', { count: keysOf(license).length })
            : t('settings.app.licenseNotSet'),
          <>
            <Hint>{t('settings.app.licenseHint')}</Hint>
            <Hint>{t('settings.app.licenseKeysHint')}</Hint>
            <Field label={t('settings.app.licenseKeys')}>
              {/* remounted at each load: its rows follow what was saved */}
              <LicenseKeys key={original} value={license} onChange={setLicense} info={licenseInfo} />
            </Field>
            <Hint>{t('settings.app.usageHint')}</Hint>
            <Field label={t('settings.app.usageUrl')}>
              <Input value={license.usage_url ?? ''} onChange={(e) => setLicense({ ...license, usage_url: e.target.value })}
                style={{ fontFamily: fonts.mono }} />
            </Field>
            <Checkbox label={t('settings.app.usageVerifyTls')}
              checked={license.usage_verify_tls ?? true} onChange={(c) => setLicense({ ...license, usage_verify_tls: c })} />
            <Hint>{t('settings.app.usageVerifyTlsHint')}</Hint>
          </>,
        ),

        renderSection(
          'packages',
          t('settings.app.packagesSection'),
          <Package size={14} />,
          t('settings.app.sourcesN', { count: packages.sources.length }),
          <>
            <Hint>{t('settings.app.packagesHint')}</Hint>
            <PackageSources value={packages.sources} onChange={(v) => setPackages({ sources: v })} />
          </>,
        ),

        renderSection(
          'ai',
          t('settings.app.aiSection'),
          <Sparkles size={14} />,
          ai.enabled
            ? `${ai.model}${ai.api_key ? '' : ' · ' + t('settings.app.aiNoKey')}`
            : t('settings.app.aiDisabled'),
          <>
            <Checkbox label={t('settings.app.aiEnabled')}
              checked={ai.enabled} onChange={(c) => setAi({ ...ai, enabled: c })} />

            <Field label={t('settings.app.aiApiKey')}>
              <PasswordInput value={ai.api_key}
                onChange={(e) => setAi({ ...ai, api_key: e.target.value })}
                placeholder="sk-ant-…"
                style={{ fontFamily: fonts.mono }} />
            </Field>

            <FieldGrid>
              <Field label={t('settings.app.aiModel')}>
                {/* The dropdown always includes the saved value, even when it isn't in the
                    canonical list — useful for experimental / legacy ids the operator may
                    have pinned in app.toml. The label tells them when they're off-list. */}
                {(() => {
                  const known = choices.models.some((m) => m.id === ai.model)
                  const options: ModelChoice[] = known
                    ? choices.models
                    : [{ id: ai.model, label: `${ai.model} (custom)` }, ...choices.models]
                  return (
                    <div>
                      <SearchSelect value={ai.model} options={options.map((m) => ({ value: m.id, label: m.label, mono: m.id }))} allowCustom
                        onChange={(v) => { if (v) setAi({ ...ai, model: v }) }} />
                    </div>
                  )
                })()}
              </Field>
              <Field label={t('settings.app.aiEffort')}>
                <div>
                  <SearchSelect value={ai.effort} options={choices.effort_levels.filter(Boolean).map((l) => ({ value: l, label: l }))}
                    anyLabel={t('settings.app.aiEffortDefault')} onChange={(v) => setAi({ ...ai, effort: v })} />
                </div>
              </Field>
            </FieldGrid>
            <FieldGrid>
              <Field label={t('settings.app.aiMaxTokens')}>
                <Input type="number" min={1} value={ai.max_tokens}
                  onChange={(e) => setAi({ ...ai, max_tokens: Number(e.target.value) || 0 })} />
              </Field>
              <Field label={t('settings.app.aiMaxIter')}>
                <Input type="number" min={1} value={ai.max_iterations}
                  onChange={(e) => setAi({ ...ai, max_iterations: Number(e.target.value) || 0 })} />
              </Field>
              <Field label={t('settings.app.aiTimeout')}>
                <Input type="number" min={1} value={ai.request_timeout}
                  onChange={(e) => setAi({ ...ai, request_timeout: Number(e.target.value) || 0 })} />
              </Field>
            </FieldGrid>
            <Checkbox label={t('settings.app.aiThinking')}
              checked={ai.thinking} onChange={(c) => setAi({ ...ai, thinking: c })} />
            <Field label={t('settings.app.aiSystemPrompt')}>
              <Textarea rows={5} value={ai.system_prompt}
                onChange={(e) => setAi({ ...ai, system_prompt: e.target.value })} />
            </Field>

            <Hint>{t('settings.app.aiTools')}</Hint>
            <Checkbox label={t('settings.app.aiConnectorTools')}
              checked={ai.connector_tools} onChange={(c) => setAi({ ...ai, connector_tools: c })} />
            <FieldGrid>
              <Field label={t('settings.app.aiSqlMaxRows')}>
                <Input type="number" min={1} max={10000} value={ai.sql_max_rows}
                  onChange={(e) => setAi({ ...ai, sql_max_rows: Number(e.target.value) || 200 })} />
              </Field>
              <Field label={t('settings.app.aiAttachmentMaxMb')}>
                <Input type="number" min={0} max={30} value={ai.attachment_max_mb}
                  onChange={(e) => setAi({ ...ai, attachment_max_mb: Math.max(0, Math.min(30, Number(e.target.value) || 0)) })} />
              </Field>
              <Field label={t('settings.app.aiUsageRetention')}>
                <Input type="number" min={0} value={ai.usage_retention_days}
                  onChange={(e) => setAi({ ...ai, usage_retention_days: Math.max(0, Number(e.target.value) || 0) })} />
              </Field>
            </FieldGrid>
            <Checkbox label={t('settings.app.aiApiTool')}
              checked={ai.api_tool} onChange={(c) => setAi({ ...ai, api_tool: c })} />
            <Checkbox label={t('settings.app.aiScaffoldTools')}
              checked={ai.scaffold_tools} onChange={(c) => setAi({ ...ai, scaffold_tools: c })} />
            <Checkbox label={t('settings.app.aiOpsTools')}
              checked={ai.ops_tools} onChange={(c) => setAi({ ...ai, ops_tools: c })} />
            <Checkbox label={t('settings.app.aiWriteTools')}
              checked={ai.write_tools} onChange={(c) => setAi({ ...ai, write_tools: c })} />
            <Checkbox label={t('settings.app.aiHideSensitive')}
              checked={ai.hide_sensitive} onChange={(c) => setAi({ ...ai, hide_sensitive: c })} />
            <Checkbox label={t('settings.app.aiExplorerTools')}
              checked={ai.explorer_tools} onChange={(c) => setAi({ ...ai, explorer_tools: c })} />
            <Checkbox label={t('settings.app.aiAppTools')}
              checked={ai.app_tools} onChange={(c) => setAi({ ...ai, app_tools: c })} />

            <Hint>{t('settings.app.aiMcpHint')}</Hint>
            <Checkbox label={t('settings.app.aiMcpEnabled')}
              checked={ai.mcp_enabled} onChange={(c) => setAi({ ...ai, mcp_enabled: c })} />
            <Checkbox label={t('settings.app.aiMcpChanges')}
              checked={ai.mcp_changes} onChange={(c) => setAi({ ...ai, mcp_changes: c })} />
            <FieldGrid>
              <Field label={t('settings.app.aiMcpTokenDays')}>
                <Input type="number" min={1} value={ai.mcp_token_max_days}
                  onChange={(e) => setAi({ ...ai, mcp_token_max_days: Math.max(1, Number(e.target.value) || 1) })} />
              </Field>
            </FieldGrid>

            <Field label={t('settings.app.aiAllowedConnectors')}>
              <ConnectorPicker
                value={ai.allowed_connectors}
                options={choices.connectors}
                onChange={(next) => setAi({ ...ai, allowed_connectors: next })}
              />
            </Field>

            <Hint>{t('settings.app.aiChatHint')}</Hint>
            <Field label={t('settings.app.aiAllowedModels')}>
              <ModelsPicker value={ai.allowed_models} models={choices.models} onChange={(next) => setAi({ ...ai, allowed_models: next })} />
            </Field>
            <Field label={t('settings.app.aiStarters')}>
              <AiStartersEditor value={ai.starters} apps={choices.connectors} onChange={(next) => setAi({ ...ai, starters: next })} />
            </Field>

            <Hint>{t('settings.app.aiWebFetch')}</Hint>
            <Field label={t('settings.app.aiWebDomains')}>
              <ChipsInput
                value={ai.web_fetch_domains}
                onChange={(next) => setAi({ ...ai, web_fetch_domains: next })}
                placeholder="example.com"
              />
            </Field>
            <FieldGrid>
              <Field label={t('settings.app.aiWebMaxUses')}>
                <Input type="number" min={1} value={ai.web_fetch_max_uses}
                  onChange={(e) => setAi({ ...ai, web_fetch_max_uses: Number(e.target.value) || 0 })} />
              </Field>
            </FieldGrid>
          </>,
        ),

        renderSection(
          'notify',
          t('settings.app.notifySection'),
          <Bell size={14} />,
          !notify.enabled ? t('settings.app.oidcDisabled') : notify.smtp_host ? `${notify.smtp_host}:${notify.smtp_port}` : t('settings.app.notifyNoSmtp'),
          <>
            <Checkbox label={t('settings.app.notifyEnabled')} checked={notify.enabled} onChange={(c) => setNotify({ ...notify, enabled: c })} />
            <Hint>{t('settings.app.smtpServer')}</Hint>
            <FieldGrid>
              <Field label={t('settings.app.smtpHost')}>
                <Input value={notify.smtp_host} onChange={(e) => setNotify({ ...notify, smtp_host: e.target.value })} placeholder="smtp.example.com" />
              </Field>
              <Field label={t('settings.app.smtpPort')}>
                <Input type="number" min={1} max={65535} value={notify.smtp_port} onChange={(e) => setNotify({ ...notify, smtp_port: Number(e.target.value) || 587 })} />
              </Field>
              <Field label={t('settings.app.smtpEncryption')}>
                <div>
                  <SearchSelect
                    value={notify.smtp_ssl ? 'ssl' : notify.smtp_tls ? 'starttls' : 'none'}
                    onChange={(v) => setNotify({ ...notify, smtp_tls: v === 'starttls', smtp_ssl: v === 'ssl', smtp_port: v === 'ssl' && notify.smtp_port === 587 ? 465 : v === 'starttls' && notify.smtp_port === 465 ? 587 : notify.smtp_port })}
                    options={[
                      { value: 'starttls', label: t('settings.app.smtpStartTls') },
                      { value: 'ssl', label: t('settings.app.smtpImplicitTls') },
                      { value: 'none', label: t('settings.app.smtpNoTls') },
                    ]} />
                </div>
              </Field>
              <Field label={t('settings.app.smtpTimeout')}>
                <Input type="number" min={1} value={notify.smtp_timeout} onChange={(e) => setNotify({ ...notify, smtp_timeout: Number(e.target.value) || 20 })} />
              </Field>
            </FieldGrid>
            <Hint>{t('settings.app.smtpAccount')}</Hint>
            <FieldGrid>
              <Field label={t('settings.app.smtpUser')}>
                <Input value={notify.smtp_user} onChange={(e) => setNotify({ ...notify, smtp_user: e.target.value })} />
              </Field>
              <Field label={t('settings.app.smtpPassword')}>
                <PasswordInput value={notify.smtp_password} onChange={(e) => setNotify({ ...notify, smtp_password: e.target.value })} placeholder="…" style={{ fontFamily: fonts.mono }} />
              </Field>
            </FieldGrid>
            <Hint>{t('settings.app.smtpSending')}</Hint>
            <FieldGrid>
              <Field label={t('settings.app.smtpFrom')}>
                <Input value={notify.smtp_from} onChange={(e) => setNotify({ ...notify, smtp_from: e.target.value })} placeholder="liberty@example.com" />
              </Field>
              <Field label={t('settings.app.notifyRetention')}>
                <Input type="number" min={0} value={notify.retention_days} onChange={(e) => setNotify({ ...notify, retention_days: Math.max(0, Number(e.target.value) || 0) })} />
              </Field>
              <Field label={t('settings.app.notifyPool')}>
                <PoolSelect value={notify.pool} pools={choices.pools} onChange={(v) => setNotify({ ...notify, pool: v })} />
              </Field>
            </FieldGrid>
          </>,
        ),

        renderSection(
          'oidc',
          t('settings.app.oidcSection'),
          <KeyRound size={14} />,
          oidc.enabled
            ? (oidc.discovery_url || t('settings.app.oidcNoDiscovery'))
            : t('settings.app.oidcDisabled'),
          <>
            <Hint>
              {t('settings.app.oidcHint',
              )}
            </Hint>
            <Checkbox label={t('settings.app.oidcEnabled')}
              checked={oidc.enabled} onChange={(c) => setOidc({ ...oidc, enabled: c })} />
            <Field label={t('settings.app.oidcDiscoveryUrl')}>
              <Input value={oidc.discovery_url}
                onChange={(e) => setOidc({ ...oidc, discovery_url: e.target.value })}
                placeholder="https://keycloak.example/realms/liberty/.well-known/openid-configuration" />
            </Field>
            <FieldGrid>
              <Field label={t('settings.app.oidcClientId')}>
                <Input value={oidc.client_id}
                  onChange={(e) => setOidc({ ...oidc, client_id: e.target.value })} />
              </Field>
              <Field label={t('settings.app.oidcScopes')}>
                <Input value={oidc.scopes}
                  onChange={(e) => setOidc({ ...oidc, scopes: e.target.value })} />
              </Field>
            </FieldGrid>
            <Field label={t('settings.app.oidcClientSecret')}>
              <PasswordInput value={oidc.client_secret}
                onChange={(e) => setOidc({ ...oidc, client_secret: e.target.value })}
                placeholder="…"
                style={{ fontFamily: fonts.mono }} />
            </Field>

            <Hint>{t('settings.app.oidcClaims')}</Hint>
            <FieldGrid>
              <Field label={t('settings.app.oidcUsernameClaim')}>
                <Input value={oidc.username_claim}
                  onChange={(e) => setOidc({ ...oidc, username_claim: e.target.value })} />
              </Field>
              <Field label={t('settings.app.oidcEmailClaim')}>
                <Input value={oidc.email_claim}
                  onChange={(e) => setOidc({ ...oidc, email_claim: e.target.value })} />
              </Field>
              <Field label={t('settings.app.oidcNameClaim')}>
                <Input value={oidc.name_claim}
                  onChange={(e) => setOidc({ ...oidc, name_claim: e.target.value })} />
              </Field>
            </FieldGrid>

            <Hint>{t('settings.app.oidcRedirects')}</Hint>
            <Field label={t('settings.app.oidcRedirectUrl')}>
              <Input value={oidc.redirect_url}
                onChange={(e) => setOidc({ ...oidc, redirect_url: e.target.value })}
                placeholder="https://liberty.example.com/auth/oidc/callback" />
            </Field>
            <Field label={t('settings.app.oidcFrontendRedirect')}>
              <Input value={oidc.frontend_redirect}
                onChange={(e) => setOidc({ ...oidc, frontend_redirect: e.target.value })}
                placeholder="https://liberty.example.com/" />
            </Field>
            <Field label={t('settings.app.oidcAttributeClaims')}>
              <ClaimsEditor value={oidc.attribute_claims ?? {}} onChange={(v) => setOidc({ ...oidc, attribute_claims: v })} addLabel={t('settings.app.oidcClaimsAdd')} />
            </Field>
            <Field label={t('settings.app.oidcSessionSecret')}>
              <PasswordInput value={oidc.session_secret ?? ''} onChange={(e) => setOidc({ ...oidc, session_secret: e.target.value })}
                style={{ fontFamily: fonts.mono }} />
            </Field>

            <Hint>{t('settings.app.oidcAccounts')}</Hint>
            <Checkbox label={t('settings.app.oidcAutoCreate')}
              checked={!!oidc.auto_create} onChange={(c) => setOidc({ ...oidc, auto_create: c })} />
            <Field label={t('settings.app.oidcDefaultRoles')}>
              <RolesPicker value={oidc.default_roles ?? []} roles={choices.roles ?? []} placeholder={t('settings.app.oidcRoleMapRole')}
                onChange={(v) => setOidc({ ...oidc, default_roles: v })} />
            </Field>
            <Field label={t('settings.app.oidcAllowedDomains')}>
              <ChipsInput value={oidc.allowed_domains ?? []} onChange={(v) => setOidc({ ...oidc, allowed_domains: v })} placeholder="corp.com" />
            </Field>
            <Field label={t('settings.app.oidcRolesClaim')}>
              <Input value={oidc.roles_claim ?? ''} onChange={(e) => setOidc({ ...oidc, roles_claim: e.target.value })}
                placeholder="groups" style={{ fontFamily: fonts.mono }} />
            </Field>
            <Checkbox label={t('settings.app.oidcMatchRoleNames')}
              checked={!!oidc.match_role_names} onChange={(c) => setOidc({ ...oidc, match_role_names: c })} />
            <Field label={t('settings.app.oidcRoleMap')}>
              <RoleMapEditor value={oidc.role_map ?? {}} roles={choices.roles ?? []} onChange={(v) => setOidc({ ...oidc, role_map: v })}
                addLabel={t('settings.app.oidcRoleMapAdd')} rolePlaceholder={t('settings.app.oidcRoleMapRole')} />
            </Field>
          </>,
        ),

        renderSection(
          'branding',
          t('settings.app.brandingSection'),
          <FileText size={14} />,
          branding.author || t('settings.app.brandingDefaults'),
          <>
            <Hint>
              {t('settings.app.brandingHint',
              )}
            </Hint>
            <InlineActions>
              <Button $size="sm" $variant="ghost" onClick={resetBrandingToDefaults} disabled={busy} type="button">
                <RefreshCw size={13} /> {t('settings.reports.resetDefaults')}
              </Button>
            </InlineActions>
            <FieldGrid>
              <Field label={t('settings.reports.fields.author')}>
                <Input value={branding.author}
                  onChange={(e) => setBranding({ ...branding, author: e.target.value })}
                  placeholder={brandingDefaults.author || 'NOMANA-IT'} />
              </Field>
              <Field label={t('settings.reports.fields.coverEyebrow')}>
                <Input value={branding.cover_eyebrow}
                  onChange={(e) => setBranding({ ...branding, cover_eyebrow: e.target.value })}
                  placeholder={brandingDefaults.cover_eyebrow} />
              </Field>
            </FieldGrid>
            <FieldGrid>
              <Field label={t('settings.reports.fields.primaryColor')}>
                <ColorRow>
                  <Input value={branding.primary_color}
                    onChange={(e) => setBranding({ ...branding, primary_color: e.target.value })}
                    placeholder={brandingDefaults.primary_color}
                    style={{ fontFamily: fonts.mono }} />
                  <ColorSwatch $color={branding.primary_color} />
                </ColorRow>
              </Field>
              <Field label={t('settings.reports.fields.primaryColorLight')}>
                <ColorRow>
                  <Input value={branding.primary_color_light}
                    onChange={(e) => setBranding({ ...branding, primary_color_light: e.target.value })}
                    placeholder={brandingDefaults.primary_color_light}
                    style={{ fontFamily: fonts.mono }} />
                  <ColorSwatch $color={branding.primary_color_light} />
                </ColorRow>
              </Field>
            </FieldGrid>
            <FieldGrid>
              <Field label={t('settings.reports.fields.coverRef')}>
                <Input value={branding.cover_ref}
                  onChange={(e) => setBranding({ ...branding, cover_ref: e.target.value })}
                  placeholder={brandingDefaults.cover_ref} />
              </Field>
              <Field label={t('settings.reports.fields.footerLeft')}>
                <Input value={branding.footer_left}
                  onChange={(e) => setBranding({ ...branding, footer_left: e.target.value })}
                  placeholder={brandingDefaults.footer_left} />
              </Field>
            </FieldGrid>
          </>,
        ),

        readonly.length > 0 && renderSection(
          'readonly',
          t('settings.app.readonlySection'),
          <Lock size={14} />,
          String(readonly.length),
          <>
            <Hint>{t('settings.app.readonlyHint')}</Hint>
            <ReadonlyGrid>
              {readonly.map((r) => (
                <div key={r.key} style={{ display: 'contents' }}>
                  <span className="k">{r.key}</span>
                  <span className="v">{r.value || '—'}</span>
                  <span className="why">{r.reason}</span>
                </div>
              ))}
            </ReadonlyGrid>
          </>,
        ),
        ].filter((x): x is AppSectionView => !!x)} remembered={remembered} onPick={pick} />
    </Shell>
  )
}

// ── the sections: a list, the picked one beside ──────────────────────────────────────────

interface AppSectionView { key: SectionKey; title: string; icon: ReactNode; badge: string; body: ReactNode }

function SectionsSplit({ sections, remembered, onPick }: { sections: AppSectionView[]; remembered: string | null; onPick: (k: SectionKey) => void }) {
  const { t } = useTranslation()
  const picked = pickedSection(sections, remembered)
  const current = sections.find((x) => x.key === picked)
  return (
    <NavSplit>
      <NavList value={picked} onPick={(k) => onPick(k as SectionKey)}
        groups={groupedSections(sections).map((g) => ({ id: g.id, title: t(`settings.app.group.${g.id}`),
          items: g.sections.map((x) => ({ id: x.key, title: x.title, sub: x.badge, icon: x.icon })) }))} />
      {current && <NavPanel icon={current.icon} title={current.title} badge={current.badge} wide={current.key === 'readonly'}>{current.body}</NavPanel>}
    </NavSplit>
  )
}

// ── multi-select chips ────────────────────────────────────────────────────────────────────

const RemoveBtn = styled.button`
  display: inline-flex; align-items: center; justify-content: center;
  border: 0; background: transparent; color: ${colors.text.muted};
  cursor: pointer; padding: 0 0 0 4px; margin: 0;
  &:hover { color: ${colors.red.main}; }
`

function Chip({ label, onRemove }: { label: string; onRemove: () => void }) {
  return (
    <Tag>
      {label}
      <RemoveBtn onClick={onRemove} aria-label="Remove">
        <X size={11} />
      </RemoveBtn>
    </Tag>
  )
}

function ConnectorPicker({ value, options, onChange }: { value: string[]; options: string[]; onChange: (next: string[]) => void }) {
  const [pick, setPick] = useState('')
  const remaining = options.filter((o) => !value.includes(o))
  const add = (name: string) => { if (name && !value.includes(name)) onChange([...value, name]); setPick('') }
  const remove = (name: string) => onChange(value.filter((v) => v !== name))
  return (
    <Chips>
      {value.map((v) => <Chip key={v} label={v} onRemove={() => remove(v)} />)}
      {remaining.length > 0 && (
        <div style={{ minWidth: 180 }}>
          <SearchSelect value={pick} options={remaining.map((o) => ({ value: o, label: o }))} placeholder="+ add…" onChange={(v) => add(v)} />
        </div>
      )}
    </Chips>
  )
}

function ChipsInput({ value, onChange, placeholder }: { value: string[]; onChange: (next: string[]) => void; placeholder?: string }) {
  const [draft, setDraft] = useState('')
  const commit = () => {
    const t = draft.trim()
    if (t && !value.includes(t)) onChange([...value, t])
    setDraft('')
  }
  const remove = (name: string) => onChange(value.filter((v) => v !== name))
  return (
    <Chips>
      {value.map((v) => <Chip key={v} label={v} onRemove={() => remove(v)} />)}
      <Input
        value={draft}
        placeholder={placeholder}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); commit() }
        }}
        onBlur={commit}
        style={{ width: 220 }}
      />
    </Chips>
  )
}

// ── small editors used by the new sections ───────────────────────────────────────────────

function NumField({ label, value, min, onChange }: { label: string; value: number; min: number; onChange: (v: number) => void }) {
  return (
    <Field label={label}>
      <Input type="number" min={min} value={value} onChange={(e) => onChange(Math.max(min, Number(e.target.value) || min))} />
    </Field>
  )
}

function PoolSelect({ value, pools, onChange }: { value: string; pools?: string[]; onChange: (v: string) => void }) {
  const names = [...new Set([...(pools ?? []), value].filter(Boolean))]
  return (
    <div>
      <SearchSelect value={value} onChange={(v) => onChange(v || 'default')} options={names.map((n) => ({ value: n, label: n, mono: n }))} />
    </div>
  )
}

/** ``key → value`` rows — ``[oidc] attribute_claims`` (the data-scope attributes read from the token,
 *  the defaults below) and ``[app] external_urls`` (named addresses). */
function ClaimsEditor({ value, onChange, addLabel, keyPlaceholder = 'company', valuePlaceholder = 'org_id', arrow = '←', valueWidth = 220 }: {
  value: Record<string, string>; onChange: (v: Record<string, string>) => void; addLabel: string
  keyPlaceholder?: string; valuePlaceholder?: string; arrow?: string; valueWidth?: number
}) {
  const rows = Object.entries(value)
  const setRow = (i: number, k: string, c: string) => onChange(Object.fromEntries(rows.map(([rk, rc], j) => (j === i ? [k, c] : [rk, rc]))))
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      {rows.map(([k, c], i) => (
        <RowFlex key={i}>
          <Input value={k} onChange={(e) => setRow(i, e.target.value, c)} placeholder={keyPlaceholder} style={{ width: 180, fontFamily: fonts.mono }} />
          <span style={{ color: colors.text.muted }}>{arrow}</span>
          <Input value={c} onChange={(e) => setRow(i, k, e.target.value)} placeholder={valuePlaceholder} style={{ width: valueWidth, fontFamily: fonts.mono }} />
          <Button $variant="ghost" $size="sm" onClick={() => onChange(Object.fromEntries(rows.filter((_, j) => j !== i)))}><X size={13} /></Button>
        </RowFlex>
      ))}
      <div><Button $variant="ghost" $size="sm" onClick={() => onChange({ ...value, '': '' })} disabled={'' in value}><Plus size={13} /> {addLabel}</Button></div>
    </div>
  )
}

/** Liberty roles picked among those defined (``[oidc] default_roles`` / a ``role_map`` entry): chips plus a
 *  SearchSelect of the others; typed when the roles could not be listed. */
function RolesPicker({ value, roles, onChange, placeholder }: { value: string[]; roles: string[]; onChange: (v: string[]) => void; placeholder: string }) {
  if (roles.length === 0) return <ChipsInput value={value} onChange={onChange} placeholder={placeholder} />
  const remaining = roles.filter((r) => !value.includes(r))
  return (
    <Chips>
      {value.map((v) => <Chip key={v} label={v} onRemove={() => onChange(value.filter((x) => x !== v))} />)}
      {remaining.length > 0 && (
        <div style={{ minWidth: 160 }}>
          <SearchSelect sort value="" placeholder={placeholder} options={remaining.map((r) => ({ value: r, label: r, mono: r }))}
            onChange={(r) => { if (r && !value.includes(r)) onChange([...value, r]) }} />
        </div>
      )}
    </Chips>
  )
}

/** ``[oidc] role_map`` — a value the identity provider sends (a group id, a role name) → the Liberty roles it gives. */
function RoleMapEditor({ value, roles, onChange, addLabel, rolePlaceholder }: {
  value: Record<string, string[]>; roles: string[]; onChange: (v: Record<string, string[]>) => void; addLabel: string; rolePlaceholder: string
}) {
  const rows = Object.entries(value)
  const setRow = (i: number, k: string, r: string[]) => onChange(Object.fromEntries(rows.map(([rk, rr], j) => (j === i ? [k, r] : [rk, rr]))))
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      {rows.map(([k, r], i) => (
        <RowFlex key={i}>
          <Input value={k} onChange={(e) => setRow(i, e.target.value, r)} placeholder="Liberty-Admins" style={{ width: 220, fontFamily: fonts.mono }} />
          <span style={{ color: colors.text.muted }}>→</span>
          <div style={{ flex: 1, minWidth: 200 }}>
            <RolesPicker value={r} roles={roles} placeholder={rolePlaceholder} onChange={(next) => setRow(i, k, next)} />
          </div>
          <Button $variant="ghost" $size="sm" onClick={() => onChange(Object.fromEntries(rows.filter((_, j) => j !== i)))}><X size={13} /></Button>
        </RowFlex>
      ))}
      <div><Button $variant="ghost" $size="sm" onClick={() => onChange({ ...value, '': [] })} disabled={'' in value}><Plus size={13} /> {addLabel}</Button></div>
    </div>
  )
}
