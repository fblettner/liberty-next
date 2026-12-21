// Settings → App → Package sources: where Liberty Next → Applications finds application packages (``[packages] sources``,
// liberty/app_sources.py). One card per source: a GitHub repository read with its own token (none: public), or the
// repositories the licence keys open through the licence tool (nomalms). Each one's packages: ``<app>-<version>.zip``
// and application folders (``<app>/manifest.toml``) under its folder.
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Plus, X } from 'lucide-react'
import { Button, Hint, Input, PasswordInput, SearchSelect } from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'

export interface PackageSource {
  name: string
  kind: 'github' | 'nomalms'
  repository?: string
  branch?: string
  path?: string
  token?: string
  url?: string
  /** nomalms: everything through NomaLMS (the default), or read from GitHub directly */
  through?: 'github' | 'nomalms'
}

const Box = styled.div`
  border: 1px solid ${colors.border};
  border-radius: ${radius.md};
  padding: 10px 12px;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 8px 12px;
  align-items: end;
`
const Small = styled.label`
  display: flex;
  flex-direction: column;
  gap: 3px;
  font-size: ${fontSize.sm};
  color: ${colors.text.muted};
`

export function PackageSources({ value, onChange }: { value: PackageSource[]; onChange: (v: PackageSource[]) => void }) {
  const { t } = useTranslation()
  const set = (i: number, patch: Partial<PackageSource>) => onChange(value.map((s, j) => (j === i ? { ...s, ...patch } : s)))
  const throughs = [
    { value: 'github', label: t('settings.app.sourceThrough.github') },
    { value: 'nomalms', label: t('settings.app.sourceThrough.nomalms') },
  ]
  const kinds = [
    { value: 'nomalms', label: t('settings.app.sourceKind.nomalms') },
    { value: 'github', label: t('settings.app.sourceKind.github') },
  ]
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      {value.map((s, i) => (
        <Box key={i} data-package-source={s.name}>
          <Small>{t('settings.app.sourceName')}
            <Input value={s.name} onChange={(e) => set(i, { name: e.target.value })} style={{ fontFamily: fonts.mono }} />
          </Small>
          <Small>{t('settings.app.sourceKindLabel')}
            <SearchSelect value={s.kind} options={kinds} onChange={(v) => set(i, { kind: (v || 'github') as PackageSource['kind'] })} />
          </Small>
          <Small>{t('settings.app.sourceRepository')}
            <Input value={s.repository ?? ''} placeholder={s.kind === 'nomalms' ? t('settings.app.sourceRepositoryAny') : 'owner/name'}
              onChange={(e) => set(i, { repository: e.target.value })} style={{ fontFamily: fonts.mono }} />
          </Small>
          <Small>{t('settings.app.sourceBranch')}
            <Input value={s.branch ?? ''} placeholder={t('settings.app.sourceBranchDefault')} onChange={(e) => set(i, { branch: e.target.value })}
              style={{ fontFamily: fonts.mono }} />
          </Small>
          <Small>{t('settings.app.sourcePath')}
            <Input value={s.path ?? ''} placeholder={s.kind === 'nomalms' ? 'apps' : t('settings.app.sourcePathRoot')}
              onChange={(e) => set(i, { path: e.target.value })} style={{ fontFamily: fonts.mono }} />
          </Small>
          {s.kind === 'github'
            ? (
              <Small>{t('settings.app.sourceToken')}
                <PasswordInput value={s.token ?? ''} placeholder={t('settings.app.sourceTokenNone')} onChange={(e) => set(i, { token: e.target.value })}
                  style={{ fontFamily: fonts.mono }} />
              </Small>
            )
            : (
              <>
                <Small>{t('settings.app.sourceUrl')}
                  <Input value={s.url ?? ''} placeholder={t('settings.app.sourceUrlDefault')} onChange={(e) => set(i, { url: e.target.value })}
                    style={{ fontFamily: fonts.mono }} />
                </Small>
                <Small>{t('settings.app.sourceThroughLabel')}
                  <SearchSelect value={s.through ?? 'nomalms'} options={throughs}
                    onChange={(v) => set(i, { through: (v || 'nomalms') as PackageSource['through'] })} />
                </Small>
                {(s.through ?? 'nomalms') === 'nomalms' && (
                  <Small>{t('settings.app.sourceServerToken')}
                    <PasswordInput value={s.token ?? ''} placeholder={t('settings.app.sourceServerTokenDefault')}
                      onChange={(e) => set(i, { token: e.target.value })} style={{ fontFamily: fonts.mono }} />
                  </Small>
                )}
              </>
            )}
          <div>
            <Button $variant="ghost" $size="sm" type="button" title={t('settings.app.sourceRemove')}
              onClick={() => onChange(value.filter((_, j) => j !== i))}><X size={13} /></Button>
          </div>
        </Box>
      ))}
      {value.length === 0 && <Hint>{t('settings.app.sourcesNone')}</Hint>}
      <div>
        <Button $variant="ghost" $size="sm" type="button"
          onClick={() => onChange([...value, { name: `source${value.length + 1}`, kind: 'github', repository: '' }])}>
          <Plus size={13} /> {t('settings.app.sourceAdd')}
        </Button>
      </div>
    </div>
  )
}
