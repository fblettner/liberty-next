// The server-filter panel for TableView: one field per result column flagged `filter` in the
// query config (v1's col_filter). Each field has an operator picker (contains / equals / … —
// like the grid's per-column filter) and an input; the value + operator are sent to the query
// as `:<col>` + `:<col>_op` binds on Run, so the SQL pre-filters server-side *before* the grid
// loads (the in-grid TanStack filters then refine the loaded page). A date column filters by a
// period instead — the shared DateRangeFilter (presets + calendar), sent as `<col>_from` / `<col>_to`
// like a dashboard's period (services/serverFilters). Collapsible — open by default when the query
// doesn't auto-load (you set filters first), collapsed when it does.
import { useMemo, useState } from 'react'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { ChevronDown, ChevronRight, Filter, FilterX } from 'lucide-react'
import type { Column } from '../../types/connectors'
import { DateRangeFilter, Input, SearchSelect, Field, Row, type SearchSelectOption } from '../../common'
import { FilterOp, filterOpNeedsValue } from '../../common/FilterOp'
import { lookupKey, useLookupTables, lookupOptions, lookupCellColumns, type LookupSpec } from '../../services/lookups'
import { colors, radius, fontSize, fonts, media } from '../../theme'
import { isActiveFilter, isDateColumn, type ServerFilter } from '../../services/serverFilters'

type LookupRule = Extract<NonNullable<Column['rule']>, { kind: 'lookup' }>

export type { ServerFilter }

const NUM_FORMATS = new Set(['number', 'integer', 'int', 'decimal', 'numeric', 'float', 'double', 'real', 'money', 'currency'])
function inputTypeFor(c: Column): 'text' | 'number' {
  const f = (c.format ?? '').toLowerCase()
  const t = (c.type ?? '').toLowerCase()
  if (NUM_FORMATS.has(f) || /int|numeric|decimal|float|double|real/.test(t)) return 'number'
  return 'text'
}

const Wrap = styled.div`
  border: 1px solid ${colors.border}; border-radius: ${radius.md}; background: ${colors.bg.input};
`
// Header bar = a flex row of [toggle button (chevron + "Filters (n)") , clear-all button].
// Two sibling <button>s rather than nesting (a button can't contain a button).
const HeadBar = styled.div<{ $open?: boolean }>`
  display: flex; align-items: center; border-bottom: 1px solid ${({ $open }) => ($open ? colors.border : 'transparent')};
`
const HeadToggle = styled.button`
  display: flex; align-items: center; gap: 6px; flex: 1; padding: 7px 10px;
  border: none; background: transparent; cursor: pointer; text-align: left;
  color: ${colors.text.secondary}; font-size: ${fontSize.sm}; font-family: ${fonts.sans}; font-weight: 600;
  & svg { color: ${colors.text.muted}; }
  &:hover { color: ${colors.text.primary}; }
  & .count { color: ${colors.blue.main}; }
`
const ClearBtn = styled.button`
  display: inline-flex; align-items: center; gap: 5px; margin-right: 8px; padding: 3px 8px; border-radius: ${radius.sm};
  border: 1px solid ${colors.border}; background: transparent; cursor: pointer;
  color: ${colors.text.muted}; font-size: ${fontSize.micro}; font-family: ${fonts.sans};
  &:hover { color: ${colors.red.main}; border-color: ${colors.red.border}; }
`
const Body = styled.div`padding: 10px;`
const FieldRow = styled.div`display: flex; gap: 4px; align-items: stretch;`
// One filter: a fixed minimum on a wide window (they sit side by side), the whole line on a phone.
const FilterCell = styled.div`
  min-width: 210px;
  ${media.tablet} { flex: 1 0 100%; min-width: 0; }
`

export function FilterPanel({ cols, values, onChange, onClearAll, autoLoad, bare }: {
  /** Only the filters' fields, with no panel around them: the filters a screen shows at the top (`top_bar`). */
  bare?: boolean
  cols: Column[]
  values: Record<string, ServerFilter>
  onChange: (name: string, next: ServerFilter) => void
  onClearAll: () => void
  autoLoad: boolean
}) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(!autoLoad)  // open by default unless the query auto-loads its result
  // lookup-backed filter columns resolve to a {value, label, …rows} table (fetched once per
  // session) so the field is a dropdown of *labels* — the user picks "Customer Service" not "01" —
  // and so a cascading filter (filter_from) can narrow the options to the rows matching a parent.
  const lookupSpecs = useMemo<LookupSpec[]>(
    () => cols.filter((c) => c.rule?.kind === 'lookup').map((c) => {
      const r = c.rule as LookupRule
      return { connector: r.connector, query: r.query, value: r.value, label: r.label, params: r.params, sources: r.sources }
    }),
    [cols],
  )
  const lookupTables = useLookupTables(lookupSpecs)

  // Cascading: when a column's value changes, clear any column that filters *from* it (its options
  // just changed under it). One level deep — matches v1; a longer chain re-clears on the next change.
  const handleChange = (name: string, next: ServerFilter) => {
    onChange(name, next)
    for (const c of cols) {
      if (c.name !== name && c.filter_from?.some((d) => d.source === name) && (values[c.name]?.val ?? '') !== '') {
        onChange(c.name, { op: 'equals', val: '' })
      }
    }
  }

  if (cols.length === 0) return null

  const activeCount = cols.filter((c) => isActiveFilter(values[c.name])).length
  // lookup options: the SHARED ``lookupOptions`` builder — same {value, label(code), mono(code),
  // cells(display_fields)} shape every other picker uses, so the dropdown renders the identical
  // table. If the column has a cascading dep (filter_from) whose source filter is set, narrow to
  // the lookup rows whose `column` matches it.
  const lookupOptionsFor = (c: Column): SearchSelectOption[] | undefined => {
    if (c.rule?.kind !== 'lookup') return undefined
    const data = lookupTables.get(lookupKey({ connector: c.rule.connector, query: c.rule.query, value: c.rule.value, label: c.rule.label, params: c.rule.params, sources: c.rule.sources }))
    if (!data) return undefined
    const dep = c.filter_from?.find((d) => (values[d.source]?.val ?? '') !== '')
    return lookupOptions(data, dep ? { column: dep.column, value: values[dep.source]!.val } : undefined, c.rule.display_fields, c.rule.hide_value)
  }
  const fields = (
          <Row align="flex-end">
            {cols.map((c) => {
              const isEnum = c.rule?.kind === 'enum'
              const isLookup = c.rule?.kind === 'lookup'
              const isChoice = isEnum || isLookup  // a value-list dropdown: its values included or excluded
              const isPeriod = !isChoice && isDateColumn(c)
              const cur = values[c.name] ?? { op: isChoice ? 'equals' : 'contains', val: '' }
              const opts = isEnum && c.rule?.kind === 'enum' ? c.rule.values.map((v) => ({ value: v.value, label: v.label, mono: v.value }))
                : isLookup ? lookupOptionsFor(c) : undefined
              return (
                <FilterCell key={c.name}>
                  <Field label={c.label ?? c.name}>
                    <FieldRow>
                      {!isPeriod && <FilterOp list={isChoice} value={cur.op} onChange={(op) => handleChange(c.name, { ...cur, op, val: filterOpNeedsValue(op) ? cur.val : '' })} />}
                      {!isPeriod && !filterOpNeedsValue(cur.op) ? null : isPeriod ? (
                        // A period: a drill's single date (op ``equals``) shows as that one day.
                        <DateRangeFilter
                          block
                          preset={cur.op === 'period' ? (cur.preset ?? 'custom') : (cur.val ? 'custom' : 'all')}
                          range={{ dateFrom: cur.val, dateTo: cur.op === 'period' ? (cur.to ?? '') : cur.val }}
                          onChange={(preset, r) => handleChange(c.name, { op: 'period', val: r.dateFrom, to: r.dateTo, preset })}
                        />
                      ) : isChoice ? (
                        <SearchSelect
                          value={cur.val}
                          onChange={(val) => handleChange(c.name, { op: cur.op === 'notEquals' ? 'notEquals' : 'equals', val })}
                          options={opts ?? []}
                          cellColumns={c.rule?.kind === 'lookup' ? lookupCellColumns(c.rule) : undefined}
                          anyLabel={t('table.filterAny')}
                          loading={isLookup && !opts}  /* lookup table still resolving */
                          disabled={isLookup && !opts}
                        />
                      ) : (
                        <Input
                          type={inputTypeFor(c)}
                          placeholder={t('table.serverFilterHint')}
                          value={cur.val}
                          onChange={(e) => handleChange(c.name, { ...cur, val: e.target.value })}
                          style={{ flex: 1, minWidth: 0 }}
                        />
                      )}
                    </FieldRow>
                  </Field>
                </FilterCell>
              )
            })}
          </Row>
  )
  if (bare) return fields
  return (
    <Wrap>
      <HeadBar $open={open}>
        <HeadToggle type="button" onClick={() => setOpen((o) => !o)}>
          {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          <Filter size={13} />
          {t('table.advancedFilters')}{activeCount ? <span className="count"> ({activeCount})</span> : null}
        </HeadToggle>
        {activeCount > 0 && (
          <ClearBtn type="button" onClick={onClearAll} title={t('table.clearFilters')}>
            <FilterX size={11} /> {t('table.clearFilters')}
          </ClearBtn>
        )}
      </HeadBar>
      {open && (
        <Body>
          {fields}
        </Body>
      )}
    </Wrap>
  )
}
