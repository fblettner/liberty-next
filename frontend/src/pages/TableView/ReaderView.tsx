// A screen's reader view (`Screen.reader`): the rows READ rather than scanned — chips with counts and a search at the
// top, the rows as cards on the left (grouped, each with a coloured badge), the picked one on the right as a page:
// its tags, its short values as tiles, each text under its heading, a note last, then the record form's lists of related rows. Built on the shared NavList / NavPanel / Chips / Section; the
// shaping is services/reader.ts (tested). What a coded value says and its colour come from the column's own rule
// (enum, lookup with a tone column, yes / no), as in the grid.
import { Fragment, useMemo, useState } from 'react'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { Banner, Chip, Chips, Facts, Input, NavList, NavPanel, NavSplit, Section, Tag, type ChipTone, type NavGroup } from '../../common'
import type { Tone } from '../../common/Tag'
import type { Column, QueryResult } from '../../types/connectors'
import type { ScreenDetail } from '../../types/screens'
import { lookupKey, useLookupTables, type LookupSpec } from '../../services/lookups'
import { enumTones, lookupTones, toneOf } from '../../services/tones'
import { cell, fillText, found, inChip, pickedRow, readerChips, readerGroups, textBlocks, type Describe, type Described, type Row } from '../../services/reader'
import { specForRule } from './importRules'
import { NestedTableView } from './NestedTab'
import { colors, fontSize, fonts } from '../../theme'

const Frame = styled.div`display: flex; flex-direction: column; gap: 12px; flex: 1; min-height: 0; font-family: ${fonts.sans};`
const Read = styled.div`display: flex; flex-direction: column; gap: 16px; font-size: ${fontSize.base}; color: ${colors.text.primary}; line-height: 1.55;
  & p { margin: 0; white-space: pre-wrap; } & ul { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 3px; }
  & .pairs { display: grid; grid-template-columns: auto 1fr; gap: 8px 12px; align-items: baseline; }`
const Code = styled(Tag)`padding: 0 6px; min-width: 38px; justify-content: center;`

// a nested list read under the record: a height of its own, its grid scrolling inside
const Nested = styled.div`display: flex; flex-direction: column; height: 440px; min-height: 0;`

const chipTone = (t: Tone | undefined): ChipTone | undefined => (t === 'yellow' ? 'orange' : t)

export function ReaderView({ result, screen, connector }: { result: QueryResult; screen: ScreenDetail; connector: string }) {
  const { t } = useTranslation()
  const reader = screen.reader!
  const rows = result.rows as Row[]
  const byName = useMemo(() => new Map(result.columns.map((c) => [c.name.toLowerCase(), c])), [result.columns])
  const colOf = (name: string): Column | undefined => byName.get(name.toLowerCase())

  // the lists the coded columns read their labels and colours from (fetched once, shared with the grid's cache)
  const specs = useMemo(() => {
    const out: LookupSpec[] = []
    for (const c of result.columns) { const s = specForRule(c.rule, undefined, {}); if (s && !out.some((o) => lookupKey(o) === lookupKey(s))) out.push(s) }
    return out
  }, [result.columns])
  const tables = useLookupTables(specs)

  const describe: Describe = useMemo(() => {
    const kept = new Map<string, Described>()
    return (name: string, value: unknown): Described => {
      if (value === null || value === undefined || value === '') return { text: '' }
      const col = colOf(name)
      const raw = String(value).trim()
      const key = `${name}\u0000${raw}`
      const hit = kept.get(key)
      if (hit) return hit
      let d: Described = { text: raw }
      const rule = col?.rule
      if (rule?.kind === 'enum') {
        d = { text: rule.values.find((v) => String(v.value) === raw)?.label || raw, tone: enumTones(rule.values).get(raw) }
      } else if (rule?.kind === 'lookup') {
        const s = specForRule(rule, undefined, {})
        const data = s ? tables.get(lookupKey(s)) : undefined
        const toneKey = rule.tone ? (data?.byColLower.get(rule.tone.toLowerCase()) ?? rule.tone) : undefined
        d = { text: data?.map.get(raw) || raw, tone: lookupTones(data?.rows, data?.vKey ?? rule.value, toneKey).get(raw) }
      } else if (rule?.kind === 'boolean') {
        d = { text: raw === rule.true_value ? t('common.yes') : t('common.no') }
      }
      kept.set(key, d)
      return d
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [byName, tables, t])
  const labelOf = (name: string) => colOf(name)?.label || name
  const yesOf = (name: string) => { const r = colOf(name)?.rule; return r?.kind === 'boolean' ? r.true_value : null }
  const keyCols = screen.key_columns?.length ? screen.key_columns : [result.columns[0]?.name ?? '']
  const keyOf = (r: Row) => keyCols.map((k) => String(cell(r, k) ?? '')).join('\u0001')

  const chips = useMemo(() => readerChips(rows, reader.chips ?? [], describe, yesOf, labelOf),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [rows, reader.chips, describe])
  const [chipId, setChipId] = useState<string | null>(null)
  const [needle, setNeedle] = useState('')
  const [picked, setPicked] = useState<string | null>(null)
  const chip = chips.find((c) => c.id === chipId) ?? null
  const shown = useMemo(() => rows.filter((r) => inChip(r, chip) && found(r, needle, describe)), [rows, chip, needle, describe])
  const cur = pickedRow(shown, picked, keyOf)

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
        <Input value={needle} onChange={(e) => setNeedle(e.target.value)} placeholder={t('table.reader.search')} style={{ width: 240 }} aria-label={t('table.reader.search')} />
      </Chips>
      <NavSplit>
        <NavList groups={groups} value={cur ? keyOf(cur) : null} onPick={setPicked} empty={t('table.reader.none')} />
        {cur && (
          <NavPanel title={fillText(reader.title, cur, describe)} badge={<>{tagsOf(cur)}</>} fill>
            <Read>
              {factsOf(cur).length > 0 && <Facts layout="tiles" items={factsOf(cur)} />}
              {body(cur)}
              {note && <Banner $tone="info" style={{ whiteSpace: 'pre-wrap' }}>{note}</Banner>}
              {nestedTabs.map((tab) => tab.type === 'nested_table' && (
                <Section key={`${tab.id}|${keyOf(cur)}`} title={tab.label || tab.id}>
                  <Nested><NestedTableView tab={tab} parentFormValues={cur} parentConnector={connector} app={screen.app} parentReadOnly /></Nested>
                </Section>
              ))}
            </Read>
          </NavPanel>
        )}
      </NavSplit>
    </Frame>
  )
}
