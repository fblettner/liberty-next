// New application → a table's columns, one line each: its name, its label in each language, what it holds and its size,
// key, required, and its list (another table of the application, or fixed values). A table read from the database keeps
// its names and types (the database has them): only its words, its key and its list are set here.
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Plus, Trash2 } from 'lucide-react'
import { Button, Checkbox, Input, SearchSelect } from '../../../common'
import { COLUMN_TYPES, type ColumnType } from '../../../services/tableStructure'
import { humanize } from '../../../services/newApplication'
import type { AppColumn, AppTable, ColumnLookup } from '../../../types/newApplication'
import { colors, fontSize, fonts } from '../../../theme'

const Scroll = styled.div`overflow-x: auto; min-width: 0;`
const Grid = styled.table`
  width: 100%; border-collapse: collapse; font-family: ${fonts.sans}; font-size: ${fontSize.sm};
  & th { text-align: left; padding: 4px 6px; font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.05em; color: ${colors.text.muted}; white-space: nowrap; font-weight: 600; }
  & td { padding: 3px 6px; vertical-align: top; }
  & td.c { width: 56px; text-align: center; padding-top: 9px; }
  & td.n { min-width: 150px; } & td.t { min-width: 120px; } & td.s { width: 96px; } & td.l { min-width: 170px; } & td.x { width: 36px; }
  & tbody tr { border-top: 1px solid ${colors.border}; }
`
const VALUES = '@values'

const sizeText = (c: AppColumn): string =>
  c.type === 'text' ? (c.size ? String(c.size) : '') : c.type === 'number' ? [c.precision, c.scale].filter((x) => x != null && x !== 0).join(',') : ''

/** "15,2" → precision and scale; "40" → a size. */
function withSize(c: AppColumn, text: string): AppColumn {
  const [a, b] = text.split(/[,.\s]+/).map((x) => (x.trim() ? Number(x) : NaN))
  const n = (x: number) => (Number.isFinite(x) && x > 0 ? Math.round(x) : null)
  if (c.type === 'text') return { ...c, size: n(a) == null ? null : Math.min(4000, n(a) as number) }
  if (c.type === 'number') return { ...c, precision: n(a) == null ? null : Math.min(38, n(a) as number), scale: Number.isFinite(b) && b >= 0 ? Math.min(38, Math.round(b)) : null }
  return c
}

export default function ColumnsTable({ table, tables, others, onChange }: {
  table: AppTable; tables: AppTable[]; others: string[]; onChange: (columns: AppColumn[]) => void
}) {
  const { t } = useTranslation()
  const read = table.source === 'database'
  const set = (i: number, c: AppColumn) => onChange(table.columns.map((x, j) => (j === i ? c : x)))
  const listOptions = [
    { value: '', label: t('newApp.cols.noList') },
    { value: VALUES, label: t('newApp.cols.values') },
    ...tables.filter((x) => x.id !== table.id && x.name).map((x) => ({ value: x.id, label: x.label || x.name, mono: x.name })),
  ]
  const listValue = (l: ColumnLookup | null | undefined) => (!l ? '' : l.kind === 'values' ? VALUES : l.table)
  const onList = (i: number, c: AppColumn, v: string) =>
    set(i, { ...c, lookup: !v ? null : v === VALUES ? { kind: 'values', values: c.lookup?.kind === 'values' ? c.lookup.values : [] } : { kind: 'table', table: v } })

  return (
    <Scroll>
      <Grid data-new-app-columns>
        <thead>
          <tr>
            <th>{t('newApp.cols.name')}</th><th>{t('newApp.cols.label')}</th>
            {others.map((lang) => <th key={lang}>{t('newApp.cols.labelIn', { lang: lang.toUpperCase() })}</th>)}
            <th>{t('newApp.cols.type')}</th><th>{t('newApp.cols.size')}</th><th>{t('newApp.cols.key')}</th><th>{t('newApp.cols.required')}</th>
            <th>{t('newApp.cols.list')}</th><th />
          </tr>
        </thead>
        <tbody>
          {table.columns.map((c, i) => (
            <tr key={i}>
              <td className="n"><Input value={c.name} disabled={read} style={{ fontFamily: fonts.mono }} onChange={(e) => set(i, { ...c, name: e.target.value.toLowerCase() })} /></td>
              <td className="n"><Input value={c.label} placeholder={humanize(c.name)} onChange={(e) => set(i, { ...c, label: e.target.value })} /></td>
              {others.map((lang) => (
                <td key={lang} className="n"><Input value={c.l[lang] ?? ''} placeholder={c.label} onChange={(e) => set(i, { ...c, l: { ...c.l, [lang]: e.target.value } })} /></td>
              ))}
              <td className="t">
                <SearchSelect value={c.type} disabled={read} options={COLUMN_TYPES.map((x) => ({ value: x, label: t(`settings.tables.structure.type.${x}`) }))}
                  onChange={(v) => { if (v) set(i, { ...c, type: v as ColumnType }) }} />
              </td>
              <td className="s">
                <Input value={sizeText(c)} disabled={read || (c.type !== 'text' && c.type !== 'number')} placeholder={c.type === 'text' ? '255' : c.type === 'number' ? '15,2' : ''}
                  onChange={(e) => set(i, withSize(c, e.target.value))} />
              </td>
              <td className="c"><Checkbox checked={!!c.key} onChange={(v) => set(i, { ...c, key: v, required: v ? false : c.required })} /></td>
              <td className="c"><Checkbox checked={!!c.required && !c.key} disabled={!!c.key || read} onChange={(v) => set(i, { ...c, required: v })} /></td>
              <td className="l">
                <SearchSelect value={listValue(c.lookup)} options={listOptions} onChange={(v) => onList(i, c, v)} />
                {c.lookup?.kind === 'values' && (
                  <Input style={{ marginTop: 4 }} value={c.lookup.values.join(', ')} placeholder={t('newApp.cols.valuesPlaceholder')}
                    onChange={(e) => set(i, { ...c, lookup: { kind: 'values', values: e.target.value.split(',').map((v) => v.trimStart()) } })} />
                )}
              </td>
              <td className="x">
                {!read && <Button $variant="ghost" $size="sm" title={t('common.remove')} onClick={() => onChange(table.columns.filter((_, j) => j !== i))}><Trash2 size={13} /></Button>}
              </td>
            </tr>
          ))}
        </tbody>
      </Grid>
      {!read && (
        <Button $variant="ghost" $size="sm" style={{ marginTop: 6 }} data-new-app-add-column
          onClick={() => onChange([...table.columns, { name: '', label: '', l: {}, type: 'text' }])}>
          <Plus size={13} /> {t('newApp.cols.add')}
        </Button>
      )}
    </Scroll>
  )
}
