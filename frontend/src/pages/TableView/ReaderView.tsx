// A screen's reader view (`Screen.reader`): the rows READ rather than scanned — chips with counts at the top, the
// rows as cards on the left (grouped, each with a coloured badge), the picked one on the right as a page: its tags,
// the row actions offered on it as buttons, its short values as tiles, each text under its heading, a note last,
// then the record form's lists of related rows. Drawn by the shared grid (DataTable `renderRows`): its search,
// filters and toolbar stay above. A pick may run a row action without a word (`on_pick`: a message marked read).
// Built on the shared NavList / NavPanel / Chips / Section; the shaping is services/reader.ts (tested). What a coded
// value says and its colour come from the column's own rule (enum, lookup with a tone column, yes / no), as in the grid.
import { Fragment, useMemo, useState } from 'react'
import { Sparkles } from 'lucide-react'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { Banner, Button, Chip, Chips, Facts, NavList, NavPanel, NavSplit, Section, Tag, type ChipTone, type NavGroup } from '../../common'
import type { Tone } from '../../common/Tag'
import type { Column } from '../../types/connectors'
import type { Action, ScreenDetail } from '../../types/screens'
import { iconFor } from '../../components/SidebarMenu'
import { offeredOn } from './dialogHelpers'
import { toneOf } from '../../services/tones'
import { cell, fillText, inChip, pickedRow, readerChips, readerGroups, textBlocks, type Row } from '../../services/reader'
import { useDescribe } from './useDescribe'
import { NestedTableView } from './NestedTab'
import { colors, fontSize, fonts } from '../../theme'

const Frame = styled.div`display: flex; flex-direction: column; gap: 12px; flex: 1; min-height: 0; font-family: ${fonts.sans};`
const Read = styled.div`display: flex; flex-direction: column; gap: 16px; font-size: ${fontSize.base}; color: ${colors.text.primary}; line-height: 1.55;
  & p { margin: 0; white-space: pre-wrap; } & ul { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 3px; }
  & .pairs { display: grid; grid-template-columns: auto 1fr; gap: 8px 12px; align-items: baseline; }`
const Code = styled(Tag)`padding: 0 6px; min-width: 38px; justify-content: center;`
const Empty = styled.div`color: ${colors.text.muted}; padding: 24px; border: 1px dashed ${colors.border}; border-radius: 10px;`

// a nested list read under the record: its own height (a short one as tall as its rows, a long one a box), its grid scrolling inside
const Nested = styled.div`display: flex; flex-direction: column; min-height: 0;`

const chipTone = (t: Tone | undefined): ChipTone | undefined => (t === 'yellow' ? 'orange' : t)

export function ReaderView({ rows, columns, screen, connector, rowMenu, onAction }: {
  rows: Row[]
  columns: Column[]
  screen: ScreenDetail
  connector: string
  /** the screen's row actions: offered on the picked record as buttons (those with an icon show it) */
  rowMenu: Action[]
  onAction: (a: Action, row: Row) => void
}) {
  const { t } = useTranslation()
  const reader = screen.reader!
  const { describe, colOf, labelOf } = useDescribe(columns)
  const yesOf = (name: string) => { const r = colOf(name)?.rule; return r?.kind === 'boolean' ? r.true_value : null }
  const keyCols = screen.key_columns?.length ? screen.key_columns : [columns[0]?.name ?? '']
  const keyOf = (r: Row) => keyCols.map((k) => String(cell(r, k) ?? '')).join('\u0001')

  const chips = useMemo(() => readerChips(rows, reader.chips ?? [], describe, yesOf, labelOf),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [rows, reader.chips, describe])
  const [chipId, setChipId] = useState<string | null>(null)
  const [picked, setPicked] = useState<string | null>(null)
  const chip = chips.find((c) => c.id === chipId) ?? null
  const shown = useMemo(() => rows.filter((r) => inChip(r, chip)), [rows, chip])
  const cur = pickedRow(shown, picked, keyOf)
  // a record picked by the reader runs the screen's `on_pick` action when it is offered on it (a message marked read)
  const pick = (key: string) => {
    setPicked(key)
    const row = shown.find((r) => keyOf(r) === key)
    const action = reader.on_pick ? rowMenu.find((a) => a.id === reader.on_pick) : undefined
    if (row && action && offeredOn([action], row).length) onAction(action, row)
  }
  const buttons = (r: Row) => {
    const offered = offeredOn(rowMenu.filter((a) => a.id !== reader.on_pick), r)
    if (!offered.length) return null
    return offered.map((a) => {
      // asking the assistant shows its mark (the chat's sparkles) when the action names no icon of its own
      const Icon = a.icon ? iconFor(a.icon) : a.type === 'ask_assistant' ? Sparkles : undefined
      return (
        <Button key={a.id} type="button" $size="sm" $variant="ghost" onClick={() => onAction(a, r)} data-row-action={a.id}>
          {Icon && <Icon size={13} />}{a.label || a.id}
        </Button>
      )
    })
  }

  const badgeOf = (r: Row) => {
    if (!reader.badge) return undefined
    const d = describe(reader.badge, cell(r, reader.badge))
    if (!d.text) return undefined
    return <Code $tone={toneOf(reader.tone ? cell(r, reader.tone) : undefined) ?? d.tone ?? 'neutral'}>{d.text}</Code>
  }
  const groups: NavGroup[] = readerGroups(shown, reader.group_by, describe).map((g) => ({
    id: g.id || '_', title: reader.group_by ? g.title : undefined, count: reader.group_by ? g.rows.length : undefined,
    items: g.rows.map((r) => ({ id: keyOf(r), title: fillText(reader.title, r, describe), sub: fillText(reader.subtitle, r, describe), icon: badgeOf(r) })),
  }))

  const tagsOf = (r: Row) => (reader.tags ?? []).map((name) => {
    const v = cell(r, name)
    const yes = yesOf(name)
    if (yes !== null) return String(v ?? '') === yes ? <Tag key={name} $tone="blue">{labelOf(name)}</Tag> : null
    const d = describe(name, v)
    return d.text ? <Tag key={name} $tone={d.tone ?? 'neutral'}>{d.text}</Tag> : null
  })
  // the short values, as tiles: what each says (a coded one its label, a yes / no one yes or no)
  const factsOf = (r: Row) => (reader.facts ?? []).map((name) => {
    const d = describe(name, cell(r, name))
    return d.text ? { label: labelOf(name), value: d.text } : null
  }).filter((f): f is { label: string; value: string } => f !== null)
  const body = (r: Row) => (reader.sections ?? []).map((name) => {
    const col = colOf(name)
    const v = cell(r, name)
    const coded = col?.rule?.kind === 'enum' || col?.rule?.kind === 'lookup' || col?.rule?.kind === 'boolean'
    const blocks = coded ? [{ kind: 'p' as const, text: describe(name, v).text }] : textBlocks(v, col?.format)
    if (!blocks.length || (blocks.length === 1 && blocks[0].kind === 'p' && !blocks[0].text)) return null
    return (
      <Section key={name} title={labelOf(name)}>
        {blocks.map((b, i) => b.kind === 'p' ? <p key={i}>{b.text}</p>
          : b.kind === 'list' ? <ul key={i}>{b.items.map((x, j) => <li key={j}>{x}</li>)}</ul>
          : <div key={i} className="pairs">{b.items.map((x, j) => <Fragment key={j}>{x.name ? <Tag $tone="blue">{x.name}</Tag> : <span />}<span>{x.text}</span></Fragment>)}</div>)}
      </Section>
    )
  })
  const note = cur && reader.note ? String(cell(cur, reader.note) ?? '').trim() : ''
  // the record form's lists of related rows (its ``nested_table`` tabs), read under the record as in the form
  const nestedTabs = (screen.dialog?.tabs ?? []).filter((tab) => tab.type === 'nested_table')

  return (
    <Frame data-reader-view>
      <Chips>
        <Chip on={!chip} onClick={() => setChipId(null)} count={rows.length}>{t('table.reader.all')}</Chip>
        {chips.map((c) => (
          <Chip key={c.id} on={chip?.id === c.id} tone={chipTone(c.tone)} count={c.count} onClick={() => setChipId(chip?.id === c.id ? null : c.id)} data-reader-chip={c.id}>
            {c.label}
          </Chip>
        ))}
      </Chips>
      <NavSplit>
        <NavList groups={groups} value={cur ? keyOf(cur) : null} onPick={pick} empty={t('table.reader.none')} />
        {cur ? (
          <NavPanel title={fillText(reader.title, cur, describe)} badge={<>{tagsOf(cur)}</>} toolbar={buttons(cur)} fill>
            <Read>
              {factsOf(cur).length > 0 && <Facts layout="tiles" items={factsOf(cur)} />}
              {body(cur)}
              {note && <Banner $tone="info" style={{ whiteSpace: 'pre-wrap' }}>{note}</Banner>}
              {nestedTabs.map((tab) => tab.type === 'nested_table' && (
                <Section key={`${tab.id}|${keyOf(cur)}`} title={tab.label || tab.id}>
                  <Nested><NestedTableView tab={tab} parentFormValues={cur} parentConnector={connector} app={screen.app} parentReadOnly compact /></Nested>
                </Section>
              ))}
            </Read>
          </NavPanel>
        ) : <Empty>{t('table.reader.pick')}</Empty>}
      </NavSplit>
    </Frame>
  )
}
