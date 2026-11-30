// One pool edited as its stages — the database (its kind, host, port, database or service; the driver, options and URL
// folded), the account (user, password; a server's signing key, certificate, TLS check), the schemas, the database
// links, the tuning — each stage saying what it holds; "Test connection" at the end of the stages (one connection with
// the pool as it is on the screen, saved or not: POST /admin/config/pools/test). The Pools editor's body, shared: an
// application's environments edit each of their pools with it (common/EnvironmentsEditor). The URL is shown part by part
// only when putting the parts back gives the same text (services/poolUrl.ts, tested); the other settings are the pool
// schema's own form, one group per stage.
import { useState, type ReactNode } from 'react'
import styled from '@emotion/styled'
import { ChevronDown, ChevronRight, Database, KeyRound, Layers, Link2, PlugZap, SlidersHorizontal } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../api/client'
import {
  DIALECTS, DIALECT_LABELS, NOT_A_DATABASE, accountInUrl, accountShown, composeUrl, driversFor, kindOf, optionOf, plainPassword, poolFigures, targetField, urlParts, withDialect, withOption, type UrlParts,
} from '../services/poolUrl'
import { colors, fontSize, fonts } from '../theme'
import { Banner } from './Banner'
import { Button } from './Button'
import { FieldGrid, GridField } from './FieldGrid'
import { FieldLabel, Input } from './Input'
import { SchemaForm, FrameworkEnumsContext, type FrameworkEnums, type JsonSchema } from './SchemaForm'
import { SearchSelect } from './SearchSelect'
import { SpinnerRing } from './Spinner'
import StageStrip, { type StageView } from './StageStrip'
import { Hint } from './Text'

export type PoolStage = 'database' | 'account' | 'schemas' | 'dblinks' | 'tuning'
interface TestResult { ok: boolean; dialect: string; duration_ms: number; version?: string; error?: string }

// a kind of database picked on an empty pool starts its URL from the kind's template (also the ones the page
// offered before — a URL still equal to one of them is a template nobody filled in)
const URL_TEMPLATES: Record<string, string> = Object.fromEntries(Object.entries(DIALECTS).map(([k, d]) => [k, d.template]))
const TEMPLATE_SET = new Set([
  ...Object.values(URL_TEMPLATES),
  'postgresql+asyncpg://user:password@host:5432/dbname', 'oracle+oracledb://user@host:1521/?service_name=ORCL',
  'mysql+aiomysql://user:password@host:3306/dbname', 'mariadb+asyncmy://user:password@host:3306/dbname',
  'mssql+aioodbc://user:password@host:1433/dbname?driver=ODBC+Driver+18+for+SQL+Server', 'sqlite+aiosqlite:///./database.db',
  'mssql+aioodbc://user@host:1433/dbname?driver=ODBC+Driver+18+for+SQL+Server',
])
// the schema's groups (a Pydantic field's x_group; none = General) and the stage that shows each
const GROUP_OF: Record<'schemas' | 'dblinks' | 'tuning', string> = { schemas: 'Schemas', dblinks: 'DB Links', tuning: 'Pool' }

const StageBody = styled.div`display: flex; flex-direction: column; gap: 12px; max-width: 1120px;`
const Fold = styled.button`
  display: inline-flex; align-items: center; gap: 6px; align-self: flex-start; padding: 2px 0; border: none; background: transparent; cursor: pointer;
  color: ${colors.text.muted}; font-size: ${fontSize.sm}; font-family: ${fonts.sans};
  &:hover { color: ${colors.text.primary}; }
`

function Part({ label, help, wide, children }: { label: string; help?: string; wide?: boolean; children: ReactNode }) {
  return <GridField label={label} help={help} wide={wide}>{children}</GridField>
}

/** One pool's stages. *value* is the pool as edited (its secrets as stored: an ENC: value sent back unchanged is kept);
 *  *schema* the pool's JSON schema (GET /admin/config/schema → pool), *enums* the framework's lists. *testable*: the
 *  Test connection button at the end of the stages (narrow cards: the five stay seen beside it, in a panel beside a list). */
export function PoolEditor({ name, value, onChange, schema, enums, testable = true, stage: given, onStage }: {
  name: string; value: Record<string, unknown>; onChange: (v: Record<string, unknown>) => void; schema: JsonSchema; enums?: FrameworkEnums | null
  testable?: boolean; stage?: PoolStage; onStage?: (s: PoolStage) => void
}) {
  const { t } = useTranslation()
  const [own, setOwn] = useState<PoolStage>('database')
  const stage = given ?? own
  const setStage = (s: PoolStage) => { setOwn(s); onStage?.(s) }
  const [advanced, setAdvanced] = useState(false)
  const [test, setTest] = useState<TestResult | 'running' | null>(null)
  const pools: Record<string, Record<string, unknown>> = { [name]: value }
  const update = (_n: string, v: Record<string, unknown>) => { setTest(null); onChange(v) }
  // When the operator changes the Dialect, seed the URL with that dialect's template — unless they've
  // already typed a real URL (we only overwrite an empty field or a still-untouched template).
  const onFormChange = (name: string, v: Record<string, unknown>) => {
    const prevDialect = typeof pools?.[name]?.dialect === 'string' ? (pools[name].dialect as string) : ''
    const nextDialect = typeof v.dialect === 'string' ? v.dialect : ''
    const url = typeof v.url === 'string' ? v.url.trim() : ''
    if (nextDialect && nextDialect !== prevDialect) {
      // another kind of database: an empty pool starts from the kind's template; one already filled keeps its
      // host, account and database and takes the kind's driver (and port, when it had the usual one)
      const seeded = URL_TEMPLATES[nextDialect] && (!url || TEMPLATE_SET.has(url))
      update(name, { ...v, url: seeded ? URL_TEMPLATES[nextDialect] : withDialect(url, nextDialect) })
      return
    }
    update(name, v)
  }
  // the schema's fields by group, to show one group — or one field — of the schema's own form
  const allFields = Object.keys(schema.properties ?? {})
  const groupOf = (k: string): string => schema.properties?.[k]?.x_group ?? 'General'
  const allGroups = [...new Set(allFields.map(groupOf))]
  const formOf = (name: string, group: string, only?: string[]) => (
    <SchemaForm
      key={`${name}:${group}:${(only ?? []).join()}`}
      schema={schema} value={pools[name]} onChange={(v) => onFormChange(name, v)}
      hiddenGroups={allGroups.filter((g) => g !== group)}
      hiddenFields={only ? allFields.filter((k) => !only.includes(k)) : undefined}
    />
  )


  const testPool = async () => {
    setTest('running')
    try { setTest(await api.post<TestResult>('/admin/config/pools/test', { pool: value })) }
    catch (e) { setTest({ ok: false, dialect: '', duration_ms: 0, error: e instanceof ApiError ? e.message : String(e) }) }
  }

  const body = (name: string, value: Record<string, unknown>): ReactNode => {
    const url = typeof value.url === 'string' ? value.url : ''
    const parts = urlParts(url)
    const kind = parts ? kindOf(parts.scheme) : ''
    const look = DIALECTS[kind]
    const setParts = (patch: Partial<UrlParts>) => { if (parts) update(name, { ...value, url: composeUrl({ ...parts, ...patch }) }) }
    if (stage === 'database') {
      // the kind of database: the pool's own setting, else the one its URL says
      const picked = (typeof value.dialect === 'string' && value.dialect) || kind
      const kinds = [...new Set([...Object.keys(DIALECTS), ...(picked ? [picked] : [])])]
      const target = parts ? targetField(parts) : 'database'
      return (
        <StageBody>
          {/* only what this kind of database needs: its address, and the one name that tells which database */}
          <FieldGrid>
            <Part label={t('settings.pools.kind')}>
              <div data-part="dialect">
                <SearchSelect value={picked} onChange={(d) => { if (d) onFormChange(name, { ...value, dialect: d }) }}
                  options={kinds.map((k) => ({ value: k, label: t(`settings.pools.kinds.${k}`, { defaultValue: DIALECT_LABELS[k] ?? k }) }))} />
              </div>
            </Part>
            {parts && target !== 'file' && (
              <>
                <Part label={t('settings.pools.host')}><Input value={parts.host} data-part="host" onChange={(e) => setParts({ host: e.target.value })} /></Part>
                <Part label={t('settings.pools.port')}><Input value={parts.port} data-part="port" placeholder={look?.port} onChange={(e) => setParts({ port: e.target.value })} /></Part>
              </>
            )}
            {parts && target === 'service' && (
              <Part label={t('settings.pools.serviceName')}>
                <Input value={optionOf(parts.options, 'service_name')} data-part="service_name" style={{ fontFamily: fonts.mono }}
                  onChange={(e) => setParts({ options: withOption(parts.options, 'service_name', e.target.value), database: '' })} />
              </Part>
            )}
            {parts && target !== 'service' && (
              <Part label={t(`settings.pools.${target}`)}>
                <Input value={parts.database ?? ''} data-part="database" onChange={(e) => setParts({ database: e.target.value })} style={{ fontFamily: fonts.mono }} />
              </Part>
            )}
          </FieldGrid>
          {!parts && url && <Banner $tone="info">{t('settings.pools.urlAsIs')}</Banner>}
          {!parts && !url && <Hint>{t('settings.pools.urlEmptyHelp')}</Hint>}
          {/* the rest is rarely touched: folded, unless the URL is one the page shows as it is */}
          <Fold type="button" data-part="advanced" onClick={() => setAdvanced((v) => !v)}>
            {advanced || (!parts && !!url) ? <ChevronDown size={13} /> : <ChevronRight size={13} />} {t('settings.pools.advanced')}
          </Fold>
          {(advanced || (!parts && !!url)) && (
            <>
              {parts && (
                <FieldGrid>
                  <Part label={t('settings.pools.driver')}>
                    <div data-part="scheme">
                      <SearchSelect value={parts.scheme} allowCustom onChange={(d) => { if (d) setParts({ scheme: d.trim() }) }}
                        options={driversFor(parts.scheme).map((d) => ({ value: d, label: d, mono: d }))} />
                    </div>
                  </Part>
                  <Part label={t('settings.pools.options')} help={t('settings.pools.optionsHelp')} wide>
                    <Input value={parts.options ?? ''} data-part="options" onChange={(e) => setParts({ options: e.target.value === '' ? null : e.target.value })} style={{ fontFamily: fonts.mono }} />
                  </Part>
                </FieldGrid>
              )}
              <div>
                <FieldLabel>{t('settings.pools.url')}</FieldLabel>
                <Input value={url} data-part="url" onChange={(e) => update(name, { ...value, url: e.target.value })} style={{ fontFamily: fonts.mono }} />
                {parts && <Hint style={{ marginTop: 4 }}>{t('settings.pools.urlHelp')}</Hint>}
              </div>
            </>
          )}
        </StageBody>
      )
    }
    if (stage === 'account') return (
      <StageBody>
        {parts && kind !== 'sqlite' && (
          <FieldGrid>
            {kind === 'http'
              // a server's account, typed as it is; none when the server takes a token (the password field holds it)
              ? <Part label={t('settings.pools.serverUser')} help={t('settings.pools.serverUserHelp')} wide><Input value={accountShown(parts.user)} data-part="user" onChange={(e) => setParts({ user: accountInUrl(e.target.value) })} /></Part>
              : kind === 'ldap'
              // a directory's account is a bind DN or `user@domain`: typed as it is, escaped in the URL
              ? <Part label={t('settings.pools.bindUser')} wide><Input value={accountShown(parts.user)} data-part="user" placeholder="cn=liberty,ou=services,dc=example,dc=com" onChange={(e) => setParts({ user: accountInUrl(e.target.value) })} /></Part>
              : <Part label={t('settings.pools.user')}><Input value={parts.user} data-part="user" onChange={(e) => setParts({ user: e.target.value })} /></Part>}
          </FieldGrid>
        )}
        {parts?.password != null && (
          <Banner $tone="warning">
            {t('settings.pools.passwordInUrl')}{' '}
            <Button $variant="ghost" $size="sm" style={{ marginLeft: 8 }}
              onClick={() => update(name, { ...value, password: plainPassword(parts.password ?? ''), url: composeUrl({ ...parts, password: null }) })}>
              <KeyRound size={13} /> {t('settings.pools.movePassword')}
            </Button>
          </Banner>
        )}
        {formOf(name, 'General', ['password'])}
        {/* an HTTP server: what else belongs to the installation — the key that signs a token per user, its certificate, the TLS check */}
        {kind === 'http' && formOf(name, 'Server', ['signing_key', 'certificate', 'verify_ssl'])}
      </StageBody>
    )
    return <StageBody>{formOf(name, GROUP_OF[stage])}</StageBody>
  }

  const stagesOf = (value: Record<string, unknown>): StageView[] => {
    const f = poolFigures(value)
    return [
      { id: 'database', tone: 'blue', icon: <Database size={15} />, title: t(f.dialect === 'http' ? 'settings.pools.stage.server' : 'settings.pools.stage.database'),
        what: f.where ? `${f.dialect} · ${f.where}` : t('settings.pools.noUrl'), more: f.scheme, warn: !value.url },
      { id: 'account', tone: 'blue', icon: <KeyRound size={15} />, title: t('settings.pools.stage.account'),
        what: f.user || (f.dialect === 'sqlite' ? t('settings.pools.noAccount') : t('settings.pools.noUser')),
        // an HTTP server without a user takes a token: the password field holds it
        more: f.passwordInUrl ? t('settings.pools.passwordInUrlShort') : f.dialect === 'http' && !f.user ? t(f.passwordSet ? 'settings.pools.tokenSet' : 'settings.pools.noToken')
          : f.passwordSet ? t('settings.pools.passwordSet') : t('settings.pools.noPassword'), warn: f.passwordInUrl },
      // a directory runs no SQL: it has no schema, no database link and no connections to tune
      ...(NOT_A_DATABASE.includes(f.dialect) ? [] : [
      { id: 'schemas', tone: 'green' as const, icon: <Layers size={15} />, title: t('settings.pools.stage.schemas'),
        what: t('settings.pools.schemasCount', { n: f.schemas.length }), more: f.schemas.slice(0, 6).join(' · ') },
      { id: 'dblinks', tone: 'green' as const, icon: <Link2 size={15} />, title: t('settings.pools.stage.dblinks'),
        what: t('settings.pools.dblinksCount', { n: f.dblinks.length }), more: f.dblinks.slice(0, 6).join(' · ') },
      { id: 'tuning', tone: 'purple' as const, icon: <SlidersHorizontal size={15} />, title: t('settings.pools.stage.tuning'),
        what: t('settings.pools.connections', { size: f.size, overflow: f.overflow }), more: f.flags.join(' · ') },
      ]),
    ]
  }

  return (
    <FrameworkEnumsContext.Provider value={enums ?? null}>
      {test && test !== 'running' && (
        <Banner $tone={test.ok ? 'ok' : 'error'} data-test={test.ok ? 'ok' : 'failed'}>
          {test.ok
            ? t('settings.pools.testOk', { ms: Math.round(test.duration_ms), what: [test.dialect, test.version].filter(Boolean).join(' ') })
            : t('settings.pools.testFailed', { error: test.error ?? '' })}
          {/* an HTTP server: the test says it answers — any status is an answer; the account is checked where the scheme is known */}
          {test.ok && test.dialect === 'http' ? ` ${t('settings.pools.testServerNote')}` : ''}
        </Banner>
      )}
      <StageStrip stages={stagesOf(value)} current={stage} onPick={(id) => setStage(id as PoolStage)} compact
        end={testable ? (
          <Button $variant="primary" $size="sm" data-action="test" onClick={() => void testPool()} disabled={test === 'running' || !value.url}>
            {test === 'running' ? <SpinnerRing size={13} thickness={2} /> : <PlugZap size={13} />} {t('settings.pools.test')}
          </Button>
        ) : undefined} />
      <div data-pool-body={stage}>{body(name, value)}</div>
    </FrameworkEnumsContext.Provider>
  )
}
