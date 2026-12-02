// Interfaces → the COLUMNS step of a table source (between the source and the transform): two lists — the table's
// columns not read on the left, those read on the right; a click moves one across (All → / ← All per table). Each
// column with its label in the dictionary; a joined table's columns under its own heading; a search over both lists;
// the rare expression written by hand (`t.ABAN8 AS PARTY`) listed with the columns read. Nothing read = every column
// (SELECT *). No order: the transform takes the columns by name. Logic in services/interfaces.ts (pickedOf /
// expressionsOf / tickColumn / tickAll / findColumns), tested; the columns from GET /admin/interfaces/columns.
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { ArrowLeft, ArrowRight, Plus, Search, X } from 'lucide-react'
import { api, ApiError } from '../../api/client'
import { Button, Input, useModals } from '../../common'
import { colors, fontSize, fonts, radius } from '../../theme'
import { expressionsOf, findColumns, pickedOf, splitLink, tickAll, tickColumn } from '../../services/interfaces'

interface Col { name: string; label?: string | null }
type Listing = { cols: Col[] } | { error: string } | { linked: true } | null

const Head = styled.div`display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  & .t { font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.06em; color: ${colors.text.muted}; font-weight: 600; font-family: ${fonts.sans}; }
  & .t b { color: ${colors.text.primary}; }`
const Two = styled.div`display: grid; grid-template-columns: 1fr 1fr; gap: 14px; min-height: 0; @media (max-width: 900px) { grid-template-columns: 1fr; }`
const Pane = styled.div`display: flex; flex-direction: column; min-height: 0; border: 1px solid ${colors.border}; border-radius: ${radius.lg}; overflow: hidden; background: ${colors.bg.input};`
const PaneHead = styled.div`display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 8px 12px; border-bottom: 1px solid ${colors.border};
  font-size: ${fontSize.sm}; color: ${colors.text.secondary}; font-family: ${fonts.sans}; & b { color: ${colors.text.primary}; }`
const Scroll = styled.div`max-height: 52vh; overflow-y: auto;`
const Group = styled.div`display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 6px 12px; position: sticky; top: 0; z-index: 1;
  background: ${colors.bg.dropdown}; border-bottom: 1px solid ${colors.border}; font-size: ${fontSize.micro}; color: ${colors.text.muted}; font-family: ${fonts.sans};
  & b { font-family: ${fonts.mono}; color: ${colors.text.secondary}; font-weight: 600; }`
const Line = styled.button<{ $tone: 'add' | 'drop' }>`
  display: flex; align-items: baseline; gap: 10px; width: 100%; padding: 6px 12px; border: none; border-bottom: 1px solid ${colors.border};
  background: transparent; cursor: pointer; text-align: left; font-family: ${fonts.sans}; color: ${colors.text.secondary};
  & .c { font-family: ${fonts.mono}; font-size: ${fontSize.sm}; font-weight: 600; color: ${colors.text.primary}; min-width: 90px; }
  & .l { flex: 1; min-width: 0; font-size: ${fontSize.sm}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .a { color: ${(p) => (p.$tone === 'add' ? colors.blue.main : colors.text.muted)}; display: inline-flex; opacity: 0.55; }
  &:hover { background: var(--hover-subtle); } &:hover .a { opacity: 1; color: ${(p) => (p.$tone === 'add' ? colors.blue.main : colors.red.main)}; }
  &:last-child { border-bottom: none; }`
const Empty = styled.div`padding: 12px; font-size: ${fontSize.sm}; color: ${colors.text.muted}; font-family: ${fonts.sans};`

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
  const colsOf = (alias: string): Col[] => { const l = lists[alias]; return l && 'cols' in l ? l.cols : [] }
  const total = tables.reduce((n, x) => n + colsOf(x.alias).length, 0)
  const read = tables.reduce((n, x) => n + pickedOf(columns, x.alias).length, 0)
  const addExpression = async () => {
    const e = (await modals.prompt({ title: t('interfaces.addExpression'), message: t('interfaces.expressionPrompt') }))?.trim()
    if (e) onChange([...(columns ?? []), e])
  }
  const same = (a: string, b: string) => a.toUpperCase() === b.toUpperCase()

  // one table's lines on one side: those read (right) or not (left), found by the search; a column read that the
  // table does not have (renamed, dropped) stays on the right, said as such
  const side = (alias: string, reading: boolean) => {
    const picked = pickedOf(columns, alias)
    const cols = colsOf(alias)
    const here = cols.filter((c) => picked.some((p) => same(p, c.name)) === reading)
    const gone: Col[] = reading ? picked.filter((p) => !cols.some((c) => same(c.name, p))).map((p) => ({ name: p, label: cols.length ? t('interfaces.notInTable') : null })) : []
    return findColumns([...here, ...gone], find)
  }
  const pane = (reading: boolean) => (
    <Pane data-iface-columns-side={reading ? 'read' : 'table'}>
      <PaneHead>
        <span>{reading ? <>{t('interfaces.readSide')} · <b>{read + exprs.length}</b></> : <>{t('interfaces.tableSide')} · <b>{Math.max(total - read, 0)}</b></>}</span>
        {tables.length === 1 && colsOf(tables[0].alias).length > 0 && (
          <Button $size="sm" $variant="ghost" disabled={reading ? !read : read >= total}
            onClick={() => onChange(tickAll(columns, tables[0].alias, colsOf(tables[0].alias).map((c) => c.name), !reading))}>
            {reading ? <><ArrowLeft size={12} /> {t('interfaces.dropAll')}</> : <>{t('interfaces.takeAll')} <ArrowRight size={12} /></>}
          </Button>
        )}
      </PaneHead>
      <Scroll>
        {tables.map((x) => {
          const l = lists[x.alias] ?? null              // not asked yet (the first draw) = being read
          const lines = side(x.alias, reading)
          return (
            <div key={x.alias}>
              {tables.length > 1 && (
                <Group>
                  <span><b>{splitLink(x.table).table || '—'}</b> {x.alias}</span>
                  {colsOf(x.alias).length > 0 && (
                    <Button $size="sm" $variant="ghost" onClick={() => onChange(tickAll(columns, x.alias, colsOf(x.alias).map((c) => c.name), !reading))}>
                      {reading ? t('interfaces.dropAll') : t('interfaces.takeAll')}</Button>
                  )}
                </Group>
              )}
              {l === null ? (!reading && <Empty>{t('interfaces.columnsLoading')}</Empty>)
                : 'linked' in l ? (!reading && <Empty>{t('interfaces.columnsLinked')}</Empty>)
                : 'error' in l ? (!reading && <Empty>{t('interfaces.columnsUnread', { error: l.error })}</Empty>)
                : lines.map((c) => (
                  <Line key={c.name} type="button" $tone={reading ? 'drop' : 'add'} data-col={`${x.alias}.${c.name}`} title={c.label ?? undefined}
                    onClick={() => onChange(tickColumn(columns, x.alias, c.name, !reading))}>
                    <span className="c">{c.name}</span><span className="l">{c.label ?? ''}</span>
                    <span className="a">{reading ? <X size={13} /> : <ArrowRight size={13} />}</span>
                  </Line>
                ))}
            </div>
          )
        })}
        {reading && exprs.filter((e) => !find.trim() || e.toLowerCase().includes(find.trim().toLowerCase())).map((e, i) => (
          <Line key={`expr-${i}`} type="button" $tone="drop" onClick={() => onChange((columns ?? []).filter((c) => c !== e))} title={t('interfaces.expressions')}>
            <span className="c">{e}</span><span className="l">{t('interfaces.expressions')}</span><span className="a"><X size={13} /></span>
          </Line>
        ))}
        {reading && !(columns ?? []).length && <Empty>{t('interfaces.everyColumn')}</Empty>}
      </Scroll>
    </Pane>
  )

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10, minHeight: 0 }} data-iface-columns>
      <Head>
        <span className="t">{t('interfaces.columns')}{total ? <> · <b>{read}</b> / {total}</> : ''}</span>
        <div style={{ position: 'relative', flex: '0 1 280px', marginLeft: 'auto' }}>
          <Search size={13} style={{ position: 'absolute', left: 9, top: '50%', transform: 'translateY(-50%)', color: colors.text.muted }} />
          <Input value={find} placeholder={t('interfaces.findColumn')} style={{ paddingLeft: 28 }} onChange={(e) => setFind(e.target.value)} />
        </div>
        <Button $size="sm" $variant="ghost" onClick={() => void addExpression()} data-iface-expr><Plus size={13} /> {t('interfaces.addExpression')}</Button>
      </Head>
      <Two>{pane(false)}{pane(true)}</Two>
    </div>
  )
}
