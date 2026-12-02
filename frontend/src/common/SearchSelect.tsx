// A searchable single-select dropdown — a themed replacement for a native <select> when the option
// list is long (e.g. a dictionary LOOKUP that resolves to hundreds of rows, or one of the framework
// enums driving a builder field). Click the trigger to open; type to filter (matches the option
// *label*, the *value*, and the optional secondary *mono* column); click an item — or the optional
// "(any)" row — to pick. Closes on outside-click / Escape. Not virtualized (fine up to a few
// thousand rows); reuses the same visual language as the grid's filter pop-overs.
//
// Two extra modes the config builder needs:
//  · `mono` on an option → a secondary mono-font column (the code) shown beside the label/description
//    — so a "DICTIONARY_TYPE" pick reads `number  Number`, not just `Number`. The trigger shows the
//    mono code with the label muted next to it. Options without `mono` render single-column.
//  · `allowCustom` → in the search box, pressing Enter (with no matching option) commits the typed
//    text as the value. Free-text combobox semantics — for fields where v1 emitted aliases we don't
//    want to reject (`format`, `dialect`, …).
//  · `sort` → the options in alphabetical order of their label (locale-aware, numeric) for the
//    catalogue pickers — connectors, queries, screens, models, presets, roles — where the config
//    order is arbitrary and the operator looks for a name.
//  · `group` on an option → a header per group (the groups in the order met, sorted too with
//    `sort`; ungrouped options first) — the Explorer's models per application, a scope rule's
//    columns per connector.
//  · `clearable` → an × on the trigger resets the value to ''; `size="sm"` → a 28px trigger.
//  · a long list, or one with several columns, is also offered AS A TABLE in a dialog ("Open as a table", under
//    the list): the same search and filter chips with room to read — LookupDialog; `title` heads it.
import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { useVirtualizer } from '@tanstack/react-virtual'
import { ChevronDown, Check, Table2, X } from 'lucide-react'
import { SpinnerRing } from './Spinner'
import { browsable, facetColumns, filterOptions, orderOptions } from '../services/options'
import { LookupDialog } from './LookupDialog'
import { colors, radius, fontSize, fonts, shadow } from '../theme'

export interface SearchSelectOption {
  value: string
  label: string
  /** Optional leading visual (e.g. a lucide icon) rendered before the label in the trigger and each
   *  row — for icon pickers where the name alone isn't enough to recognise the choice. */
  icon?: ReactNode
  /** Optional secondary text rendered in a mono-font column beside `label` (typically the same as
   *  `value` for framework-enum dropdowns). When absent the option renders as a single column. */
  mono?: string
  /** Optional extra columns rendered after the label, as a row in a table (a LOOKUP's
   *  ``display_fields``). Each option in the list should carry the same number of cells so the
   *  columns line up. Also matched by the search box. */
  cells?: string[]
  /** Optional grouping key: the options of a group sit under its header (and ParamBindList's
   *  ``SourcePathInput`` overlay groups by it too). */
  group?: string
  /** Optional hierarchy depth — when set, the option's row is indented by this many levels so a
   *  flat list can convey a tree (e.g. a menu's parent picker). The trigger is unaffected. */
  depth?: number
}

// Everything inside the panel shares the same 12px left inset so the trigger label, the search
// input and the list items line up vertically.
const PAD_X = '12px'

const Wrap = styled.div`position: relative; flex: 1; min-width: 0;`
const Trigger = styled.button<{ $open: boolean; $placeholder: boolean; $sm?: boolean }>`
  display: flex; align-items: center; gap: 6px; width: 100%; height: ${({ $sm }) => ($sm ? '28px' : '32px')}; padding: 0 8px 0 ${PAD_X};
  border: 1px solid ${({ $open }) => ($open ? colors.blue.border : colors.border)};
  border-radius: ${radius.md}; background: ${colors.bg.input}; cursor: pointer;
  color: ${({ $placeholder }) => ($placeholder ? colors.text.muted : colors.text.primary)};
  font-size: ${fontSize.sm}; font-family: ${fonts.sans}; text-align: left;
  & .mono { font-family: ${fonts.mono}; }
  & .muted { color: ${colors.text.muted}; }
  & .lbl { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & svg { flex-shrink: 0; color: ${colors.text.muted}; }
  & .clear { display: inline-flex; padding: 2px; border-radius: ${radius.sm}; }
  & .clear:hover svg { color: ${colors.text.primary}; }
  &:hover:not(:disabled) { border-color: ${colors.blue.border}; }
  &:focus-visible { outline: none; border-color: ${colors.blue.main}; }
  &:disabled { opacity: 0.5; cursor: default; }
`
const GroupHead = styled.div`
  padding: 8px ${PAD_X} 4px; font-size: ${fontSize.micro}; font-weight: 600; letter-spacing: 0.04em; text-transform: uppercase;
  color: ${colors.text.muted}; font-family: ${fonts.sans};
`
// `position: fixed` + portaled to `document.body` so the dropdown escapes any `overflow: hidden`
// ancestor — most notably the Modal frame, which would otherwise clip the panel when the user
// opened a dropdown inside a nested ScreenDialog (the embedded "Activity Log" / "Audit Trail"
// row-edit case). Coords are computed from the trigger's getBoundingClientRect on open + on
// scroll / resize. z-index sits above every Modal Overlay (top-level: 400, nested: 500).
const Panel = styled.div`
  position: fixed; z-index: 1000;
  background: ${colors.bg.dropdown}; border: 1px solid ${colors.border}; border-radius: ${radius.lg};
  box-shadow: ${shadow.lg}; overflow: hidden; display: flex; flex-direction: column;
`
const SearchRow = styled.div`
  padding: 8px ${PAD_X}; border-bottom: 1px solid ${colors.border};
  & input {
    display: block; width: 100%; box-sizing: border-box; border: none; background: transparent; outline: none;
    color: ${colors.text.primary}; font-size: ${fontSize.sm}; font-family: ${fonts.sans};
    &::placeholder { color: ${colors.text.muted}; }
  }
`
// Facet-chip filter bar — one row per filterable cell column (a LOOKUP's filter_fields). Sits
// fixed between the search box and the (scrolling) list.
const FacetBar = styled.div`
  padding: 6px ${PAD_X}; border-bottom: 1px solid ${colors.border};
  display: flex; flex-direction: column; gap: 5px;
`
const FacetRow = styled.div`
  display: flex; flex-wrap: wrap; align-items: center; gap: 4px;
  & .flbl { color: ${colors.text.muted}; font-size: ${fontSize.micro}; font-family: ${fonts.sans}; margin-right: 2px; }
`
const Chip = styled.button<{ $active?: boolean }>`
  display: inline-flex; align-items: center; padding: 1px 8px; border-radius: 999px; cursor: pointer;
  border: 1px solid ${({ $active }) => ($active ? colors.blue.border : colors.border)};
  background: ${({ $active }) => ($active ? colors.blue.bg : 'transparent')};
  color: ${({ $active }) => ($active ? colors.blue.main : colors.text.secondary)};
  font-size: ${fontSize.micro}; font-family: ${fonts.mono}; line-height: 1.6;
  &:hover { border-color: ${colors.blue.border}; color: ${colors.text.primary}; }
`
// The List grows up to the Panel's available space (the Panel caps its own max-height
// against the viewport). ``min-height: 0`` is the flex-shrink unlock — without it the
// List would keep its content's full height and overflow the panel.
const List = styled.div`flex: 1 1 auto; min-height: 0; overflow-y: auto; padding: 4px 0;`
const Item = styled.button<{ $active?: boolean }>`
  display: flex; align-items: center; gap: 10px; width: 100%; padding: 6px ${PAD_X};
  border: none; cursor: pointer; text-align: left;
  background: ${({ $active }) => ($active ? colors.blue.bg : 'transparent')};
  color: ${({ $active }) => ($active ? colors.blue.main : colors.text.secondary)};
  font-size: ${fontSize.sm}; font-family: ${fonts.sans};
  /* The code column sizes to its content (a long id such as a model name is never cut short while
     the label has room), capped so a very long code still leaves the label a share of the row. */
  & .mono { font-family: ${fonts.mono}; flex: 0 1 auto; max-width: 60%; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: ${colors.text.primary}; }
  & .t { flex: 1 1 0; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  /* Extra LOOKUP display_fields columns — each its own equal-width cell so options read as a table. */
  & .cell { font-family: ${fonts.mono}; flex: 1 1 0; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: ${colors.text.muted}; }
  & svg { flex-shrink: 0; }
  &:hover { background: var(--hover-subtle); color: ${colors.text.primary}; }
`
const Empty = styled.div`padding: 10px ${PAD_X}; color: ${colors.text.muted}; font-size: ${fontSize.sm}; font-family: ${fonts.sans};`
const CreateRow = styled.button`
  display: flex; align-items: center; gap: 8px; width: 100%; padding: 8px ${PAD_X}; border: none;
  border-top: 1px solid ${colors.border}; background: transparent; cursor: pointer; text-align: left;
  color: ${colors.text.muted}; font-size: ${fontSize.sm}; font-family: ${fonts.sans};
  & .mono { font-family: ${fonts.mono}; color: ${colors.text.primary}; }
  &:hover { background: var(--hover-subtle); color: ${colors.text.primary}; }
`

/** The option a stored *value* shows as: exact match first, then trim-tolerant, so a JDE-padded
 *  lookup value (option ``"      01"``) still shows its label when the stored value reads back as
 *  ``"01"`` (or vice versa) — common after a UDC lookup moved to read JDE directly. Display only:
 *  the stored value is never rewritten, so save keeps its form. Shared with the read-only field. */
export function matchOption<T extends { value: string }>(options: readonly T[], value: string | null | undefined): T | undefined {
  return options.find((o) => o.value === value)
    ?? (value ? options.find((o) => o.value.trim() === String(value).trim()) : undefined)
}

export function SearchSelect({
  value, onChange, options: given, placeholder, anyLabel, loading, disabled, allowCustom, cellColumns, sort, clearable, size, title, panelHeight = 320,
}: {
  value: string
  /** the most the open list may take, in pixels (the window still limits it): a long, often-used list asks for more */
  panelHeight?: number
  onChange: (v: string) => void
  options: SearchSelectOption[]
  placeholder?: string
  /** Label for the "clear to the empty value" row at the top of the list — omit it for no such row. */
  anyLabel?: string
  loading?: boolean
  disabled?: boolean
  /** Combobox mode: pressing Enter in the search box commits the typed text as the value, even when
   *  it doesn't match any option. For fields with `examples`-suggested values (free-text). */
  allowCustom?: boolean
  /** Metadata for each option's `cells` columns (by index): the column label + whether it gets an
   *  in-dropdown facet-chip filter (a LOOKUP's display_fields / filter_fields). When a column is
   *  filterable, a row of toggle chips of its distinct values shows above the list and narrows it. */
  cellColumns?: { label: string; filterable?: boolean }[]
  /** Show the options in alphabetical order of their label (a catalogue: connectors, queries,
   *  screens, models…) instead of the order given — see ``sortOptions``. Lists whose order means
   *  something (statuses, steps, join types) leave it off. */
  sort?: boolean
  /** An × on the trigger (when a value is set) resets it to ''. */
  clearable?: boolean
  /** ``sm`` → a 28px trigger (toolbars, dense forms). */
  size?: 'sm' | 'md'
  /** What the list is, as the heading of its table dialog (a field's label). */
  title?: string
}) {
  const { t } = useTranslation()
  // with groups: ungrouped first, then each group in the order met (sorted too with ``sort``)
  const options = useMemo(() => orderOptions(given, !!sort), [given, sort])
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const [browsing, setBrowsing] = useState(false)
  // facet filters: cell-column index → the ONE selected value (single-select per column — pick a
  // value to see only its rows; click it again to clear). Across columns the selections AND.
  // Reset when the panel closes.
  const [facets, setFacets] = useState<Record<number, string>>({})
  const wrapRef = useRef<HTMLDivElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const panelRef = useRef<HTMLDivElement>(null)
  const searchRef = useRef<HTMLInputElement>(null)
  // The trigger's viewport coords — drive the portaled Panel's `position: fixed` offsets.
  // Recomputed on open + on scroll/resize so the dropdown follows the trigger as the user
  // scrolls inside a modal body. `null` = panel not positioned yet (first render frame).
  //
  // ``placement`` records whether the panel opens BELOW (default) or ABOVE the trigger
  // — when below would overflow the viewport, flip up. The panel's max-height is also
  // capped to the available space so the list never overflows the viewport edge (the
  // user's complaint: in a modal-edge SearchSelect the dropdown would render off-screen).
  const [panelPos, setPanelPos] = useState<
    { top: number; bottom: number; left: number; width: number; maxHeight: number; placement: 'below' | 'above' } | null
  >(null)

  useEffect(() => {
    if (!open) { setQ(''); setPanelPos(null); setFacets({}); return }
    const compute = () => {
      const el = triggerRef.current
      if (!el) return
      const r = el.getBoundingClientRect()
      const vh = window.innerHeight
      const GAP = 4
      const MIN_PANEL = 160         // never flip up if at least this much fits below
      const MAX_PANEL = panelHeight  // 320 by default: the list plus the search and footer rows
      const spaceBelow = vh - r.bottom - GAP
      const spaceAbove = r.top - GAP
      // Prefer below. Flip up only when below has *less* room AND above has more — keeps
      // the natural "open downward" feel for most cases, only flipping on a near-the-edge
      // trigger.
      const flipUp = spaceBelow < MIN_PANEL && spaceAbove > spaceBelow
      const maxHeight = Math.min(MAX_PANEL, Math.max(MIN_PANEL, flipUp ? spaceAbove : spaceBelow))
      // Above: anchored by its BOTTOM edge on the trigger's top — a short list (two options) then sits just above
      // its field, not where the tallest list would start (it floated far up the page).
      setPanelPos({ top: r.bottom + GAP, bottom: vh - r.top + GAP, left: r.left, width: r.width, maxHeight, placement: flipUp ? 'above' : 'below' })
    }
    compute()
    // Click outside (either the trigger or the portaled panel itself) closes the dropdown.
    const onDoc = (e: MouseEvent) => {
      const inWrap = wrapRef.current?.contains(e.target as Node)
      const inPanel = panelRef.current?.contains(e.target as Node)
      if (!inWrap && !inPanel) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', onDoc)
    document.addEventListener('keydown', onKey)
    // `capture: true` so we catch scroll on every ancestor (ModalBody, page) — bubbling scroll
    // events skip non-Window scrollers without it.
    window.addEventListener('resize', compute)
    window.addEventListener('scroll', compute, true)
    return () => {
      document.removeEventListener('mousedown', onDoc)
      document.removeEventListener('keydown', onKey)
      window.removeEventListener('resize', compute)
      window.removeEventListener('scroll', compute, true)
    }
  }, [open, panelHeight])

  // The search box takes the focus when the panel APPEARS, so the user types at once. The panel is
  // only rendered once its position is known (one render after ``open``): focusing on ``open``
  // itself found no input yet and the user had to click in the box first.
  const shown = open && panelPos !== null
  useEffect(() => { if (shown) searchRef.current?.focus() }, [shown])

  // Exact, then trim-tolerant (see matchOption) — the trigger label.
  const current = matchOption(options, value)
  // Filterable cell columns + their distinct values (the facet chips). Computed once per options set.
  const facetCols = useMemo(() => facetColumns(cellColumns, options), [cellColumns, options])
  const toggleFacet = (idx: number, v: string) => setFacets((prev) => {
    const next = { ...prev }
    if (next[idx] === v) delete next[idx]   // click the active chip → clear
    else next[idx] = v                      // single-select: replace any prior choice
    return next
  })
  const filtered = useMemo(() => filterOptions(options, q, facets), [q, options, facets])
  const canBrowse = useMemo(() => browsable(options), [options])

  const pick = (v: string) => { onChange(v); setOpen(false) }
  const commitCustom = () => {
    const typed = q.trim()
    if (!typed) return
    const match = options.find((o) => o.value.toLowerCase() === typed.toLowerCase() || o.label.toLowerCase() === typed.toLowerCase())
    pick(match ? match.value : typed)
  }
  const exactMatch = options.some((o) => o.value === q.trim())
  const showCreateRow = allowCustom && q.trim() !== '' && !exactMatch
  // Widen the panel when options carry extra columns (a LOOKUP's display_fields) so the table
  // columns have room — otherwise the 240px floor squeezes them to ellipsis.
  const maxCells = options.reduce((n, o) => Math.max(n, o.cells?.length ?? 0), 0)

  // Virtualize the option list — a lookup can resolve to thousands of rows, and rendering them all
  // makes opening the dropdown janky. Render only the visible window (+overscan). The optional
  // "(any)" clear row is index 0 of the virtual list so the offsets stay simple.
  const listRef = useRef<HTMLDivElement>(null)
  type Row = { kind: 'any' } | { kind: 'head'; label: string } | { kind: 'opt'; opt: SearchSelectOption }
  const rows = useMemo(() => {
    const arr: Row[] = []
    if (anyLabel !== undefined) arr.push({ kind: 'any' })
    let group: string | undefined
    for (const o of filtered) {
      if (o.group && o.group !== group) arr.push({ kind: 'head', label: o.group })
      group = o.group
      arr.push({ kind: 'opt', opt: o })
    }
    return arr
  }, [filtered, anyLabel])
  const virt = useVirtualizer({
    count: rows.length,
    getScrollElement: () => listRef.current,
    estimateSize: () => 30,
    overscan: 12,
  })

  // Render the trigger label. With `mono` (framework-enum dropdowns) we show "code  Description" so
  // the user sees both the stored value and its human meaning. Without it the regular label suffices.
  // A custom value (not in `options`) still surfaces in the trigger so the user knows what's stored.
  const triggerLabel = (() => {
    if (loading) return <span className="lbl">{t('common.loading')}</span>
    if (current) {
      const body = current.mono && current.mono !== current.label
        ? <span className="lbl"><span className="mono">{current.mono}</span> <span className="muted">{current.label}</span></span>
        : current.group
          ? <span className="lbl"><span className="muted">{current.group} · </span>{current.label}</span>
          : <span className="lbl">{current.label}</span>
      return current.icon ? <>{current.icon}{body}</> : body
    }
    if (value && allowCustom) return <span className="lbl"><span className="mono">{value}</span></span>
    return <span className="lbl">{placeholder ?? ''}</span>
  })()

  // Build the portaled Panel only when open *and* its position has been computed (one frame
  // after open). Rendering with `null` coords would flash the dropdown at top-left of the
  // viewport for a frame — `position: fixed; visibility: hidden` until ready is also fine but
  // a single useEffect compute is simpler here.
  const panel = open && panelPos ? (
    <Panel
      ref={panelRef}
      style={{
        ...(panelPos.placement === 'above' ? { bottom: panelPos.bottom } : { top: panelPos.top }),
        left: panelPos.left,
        minWidth: Math.max(240 + maxCells * 110, panelPos.width),
        maxHeight: panelPos.maxHeight,
      }}
    >
      <SearchRow>
        <input
          ref={searchRef}
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder={allowCustom ? t('common.searchOrType') : t('table.search')}
          onKeyDown={(e) => { if (e.key === 'Enter' && allowCustom) { e.preventDefault(); commitCustom() } }}
        />
      </SearchRow>
      {facetCols.length > 0 && (
        <FacetBar>
          {facetCols.map((fc) => (
            <FacetRow key={fc.index}>
              <span className="flbl">{fc.label}</span>
              {fc.values.map((v) => (
                <Chip key={v} type="button" $active={facets[fc.index] === v} onClick={() => toggleFacet(fc.index, v)}>{v}</Chip>
              ))}
            </FacetRow>
          ))}
        </FacetBar>
      )}
      <List ref={listRef}>
        <div style={{ height: virt.getTotalSize(), position: 'relative', width: '100%' }}>
          {virt.getVirtualItems().map((vi) => {
            const it = rows[vi.index]
            const style: CSSProperties = { position: 'absolute', top: 0, left: 0, width: '100%', transform: `translateY(${vi.start}px)` }
            if (it.kind === 'head') {
              return (
                <div key={`__head_${it.label}_${vi.index}`} data-index={vi.index} ref={virt.measureElement} style={style}>
                  <GroupHead role="presentation">{it.label}</GroupHead>
                </div>
              )
            }
            if (it.kind === 'any') {
              return (
                <div key="__any" data-index={vi.index} ref={virt.measureElement} style={style}>
                  <Item type="button" $active={value === ''} onClick={() => pick('')}>
                    <span className="t">{anyLabel}</span>
                    {value === '' && <Check size={12} />}
                  </Item>
                </div>
              )
            }
            const o = it.opt
            return (
              <div key={o.value} data-index={vi.index} ref={virt.measureElement} style={style}>
                <Item type="button" $active={o.value === value} onClick={() => pick(o.value)}>
                  {o.depth ? <span aria-hidden style={{ flexShrink: 0, width: o.depth * 16, borderLeft: `1px solid ${colors.border}`, alignSelf: 'stretch' }} /> : null}
                  {o.icon}
                  {o.mono && o.mono !== o.label && <span className="mono">{o.mono}</span>}
                  <span className="t">{o.label}</span>
                  {o.cells?.map((c, i) => <span key={i} className="cell">{c}</span>)}
                  {o.value === value && <Check size={12} />}
                </Item>
              </div>
            )
          })}
        </div>
        {/* opened before its list arrived: it is coming, not empty */}
        {filtered.length === 0 && (loading
          ? <Empty data-select-loading style={{ display: 'flex', alignItems: 'center', gap: 8 }}><SpinnerRing size={14} /> {t('common.loading')}</Empty>
          : <Empty>{t('table.noMatches')}</Empty>)}
      </List>
      {showCreateRow && (
        <CreateRow type="button" onClick={commitCustom}>
          {t('common.useCustom')} <span className="mono">{q.trim()}</span>
        </CreateRow>
      )}
      {canBrowse && (
        <CreateRow type="button" data-open-table onClick={() => { setOpen(false); setBrowsing(true) }}>
          <Table2 size={13} /> {t('lookupDialog.open')}
        </CreateRow>
      )}
    </Panel>
  ) : null

  return (
    <Wrap ref={wrapRef}>
      <Trigger ref={triggerRef} type="button" $sm={size === 'sm'} $open={open} $placeholder={!current && !(allowCustom && !!value)} disabled={disabled}
        onClick={() => !disabled && setOpen((o) => !o)}>
        {triggerLabel}
        {clearable && value && !disabled && (
          <span className="clear" role="button" tabIndex={0} aria-label={t('common.clear')} title={t('common.clear')}
            onClick={(e) => { e.stopPropagation(); onChange('') }}
            onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); onChange('') } }}><X size={13} /></span>
        )}
        {loading ? <SpinnerRing size={14} /> : <ChevronDown size={14} />}
      </Trigger>
      {panel && createPortal(panel, document.body)}
      {browsing && createPortal(
        <LookupDialog title={title} options={options} value={value} cellColumns={cellColumns}
          onPick={(v) => { setBrowsing(false); onChange(v) }} onClose={() => setBrowsing(false)} />, document.body)}
    </Wrap>
  )
}
