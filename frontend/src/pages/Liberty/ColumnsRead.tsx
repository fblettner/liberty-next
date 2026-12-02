// Interfaces → a table source's "Columns read": the table's columns (and each joined table's), read from the database
// with their label in the dictionary, ticked in a list — All / None per table, a search, and the rare expression
// written by hand (`t.ABAN8 AS PARTY`). Nothing ticked = every column (SELECT *). Logic in services/interfaces.ts
// (pickedOf / expressionsOf / tickColumn / tickAll / findColumns), tested; the columns from GET /admin/interfaces/columns.
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Plus, Search, X } from 'lucide-react'
import { api, ApiError } from '../../api/client'
import { Button, Checkbox, FieldLabel, Hint, Input, useModals } from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'
import { expressionsOf, findColumns, pickedOf, splitLink, tickAll, tickColumn } from '../../services/interfaces'

interface Col { name: string; label?: string | null }
type Listing = { cols: Col[] } | { error: string } | { linked: true } | null

const Head = styled.div`display: flex; align-items: center; gap: 8px; flex-wrap: wrap;`
const Group = styled.div`display: flex; flex-direction: column; gap: 6px; padding: 8px 0 4px; border-top: 1px solid ${colors.border};
  &:first-of-type { border-top: none; padding-top: 2px; }`
const GroupHead = styled.div`display: flex; align-items: center; gap: 8px; font-size: ${fontSize.sm}; color: ${colors.text.secondary};
  & b { font-family: ${fonts.mono}; color: ${colors.text.primary}; font-weight: 600; } & .n { color: ${colors.text.muted}; font-size: ${fontSize.micro}; }
  & .sp { flex: 1; }`
const Cols = styled.div`display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 2px 16px;
  & .c { font-family: ${fonts.mono}; font-weight: 600; color: ${colors.text.primary}; }
  & .l { color: ${colors.text.muted}; margin-left: 6px; font-size: ${fontSize.sm}; }`
const Expr = styled.div`display: flex; align-items: center; gap: 4px; padding: 2px 4px 2px 8px; border: 1px solid ${colors.border}; border-radius: ${radius.md};
  background: ${colors.bg.input}; font-family: ${fonts.mono}; font-size: ${fontSize.sm}; color: ${colors.text.primary};`

export default function ColumnsRead({ pool, app, tables, columns, onChange }: {
  pool: string; app?: string | null
  /** the table read (`t`) and its joins, as written (a link suffix included) */
  tables: { alias: string; table: string }[]
  columns: string[] | undefined
  onChange: (columns: string[]) => void
}) {
  const { t } = useTranslation()
  const modals = useModals()
  const [lists, setLists] = useState<Record<string, Listing>>({})
  const [find, setFind] = useState('')
  const key = JSON.stringify([pool, app ?? '', tables])
  useEffect(() => {
    let live = true
    setLists(Object.fromEntries(tables.map((x) => [x.alias, null])))
    for (const x of tables) {
      const { table, link } = splitLink(x.table)
      // a table through a database link is not read here (its columns are the remote database's): written by hand
      if (link || !table || !pool) { setLists((l) => ({ ...l, [x.alias]: link ? { linked: true } : { cols: [] } })); continue }
      api.get<{ columns: Col[] }>(`/admin/interfaces/columns?pool=${encodeURIComponent(pool)}&table=${encodeURIComponent(table)}${app ? `&app=${encodeURIComponent(app)}` : ''}`)
        .then((r) => { if (live) setLists((l) => ({ ...l, [x.alias]: { cols: r.columns } })) })
        .catch((e) => { if (live) setLists((l) => ({ ...l, [x.alias]: { error: e instanceof ApiError ? e.message : String(e) } })) })
    }
    return () => { live = false }
  }, [key])   // eslint-disable-line react-hooks/exhaustive-deps

  const aliases = tables.map((x) => x.alias)
  const exprs = expressionsOf(columns, aliases)
  const total = tables.reduce((n, x) => { const l = lists[x.alias]; return n + (l && 'cols' in l ? l.cols.length : 0) }, 0)
  const ticked = tables.reduce((n, x) => n + pickedOf(columns, x.alias).length, 0)
  const addExpression = async () => {
    const e = (await modals.prompt({ title: t('interfaces.addExpression'), message: t('interfaces.expressionPrompt') }))?.trim()
    if (e) onChange([...(columns ?? []), e])
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }} data-iface-columns>
      <Head>
        <FieldLabel style={{ margin: 0 }}>{t('interfaces.columns')}{total ? ` · ${t('interfaces.picked', { n: ticked, total })}` : ''}</FieldLabel>
        <div style={{ position: 'relative', flex: '0 1 260px', marginLeft: 'auto' }}>
          <Search size={13} style={{ position: 'absolute', left: 9, top: '50%', transform: 'translateY(-50%)', color: colors.text.muted }} />
          <Input value={find} placeholder={t('interfaces.findColumn')} style={{ paddingLeft: 28 }} onChange={(e) => setFind(e.target.value)} />
        </div>
        <Button $size="sm" $variant="ghost" onClick={() => void addExpression()} data-iface-expr><Plus size={13} /> {t('interfaces.addExpression')}</Button>
      </Head>
      {tables.map((x) => {
        const l = lists[x.alias] ?? null              // not asked yet (the first draw) = being read
        const picked = pickedOf(columns, x.alias)
        const has = (n: string) => picked.some((p) => p.toUpperCase() === n.toUpperCase())
        const cols = l && 'cols' in l ? l.cols : []
        const shown = findColumns(cols, find)
        return (
          <Group key={x.alias} data-iface-columns-of={x.alias}>
            {(tables.length > 1 || cols.length > 0) && (
              <GroupHead>
                <b>{splitLink(x.table).table || '—'}</b><span className="n">{x.alias}{cols.length ? ` · ${t('interfaces.picked', { n: picked.length, total: cols.length })}` : ''}</span>
                <span className="sp" />
                {cols.length > 0 && <>
                  <Button $size="sm" $variant="ghost" onClick={() => onChange(tickAll(columns, x.alias, cols.map((c) => c.name), true))}>{t('interfaces.all')}</Button>
                  <Button $size="sm" $variant="ghost" disabled={!picked.length} onClick={() => onChange(tickAll(columns, x.alias, [], false))}>{t('interfaces.noColumn')}</Button>
                </>}
              </GroupHead>
            )}
            {l === null ? <Hint>{t('interfaces.columnsLoading')}</Hint>
              : 'linked' in l ? <Hint>{t('interfaces.columnsLinked')}</Hint>
              : 'error' in l ? <Hint>{t('interfaces.columnsUnread', { error: l.error })}</Hint>
              : (
                <Cols>
                  {shown.map((c) => (
                    <Checkbox key={c.name} checked={has(c.name)} onChange={(v) => onChange(tickColumn(columns, x.alias, c.name, v))} data-col={`${x.alias}.${c.name}`}
                      label={<span title={c.label ?? undefined}><span className="c">{c.name}</span>{c.label && <span className="l">{c.label}</span>}</span>} />
                  ))}
                </Cols>
              )}
          </Group>
        )
      })}
      {exprs.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          <FieldLabel>{t('interfaces.expressions')}</FieldLabel>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            {exprs.map((e, i) => (
              <Expr key={`${e}-${i}`}>{e}
                <Button $size="sm" $variant="ghost" aria-label={t('common.delete')} onClick={() => onChange((columns ?? []).filter((c) => c !== e))}><X size={12} /></Button>
              </Expr>
            ))}
          </div>
        </div>
      )}
      {!(columns ?? []).length && <Hint>{t('interfaces.everyColumn')}</Hint>}
    </div>
  )
}
