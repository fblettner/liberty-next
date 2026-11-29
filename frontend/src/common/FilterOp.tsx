// The operator of a filter field: a glyph button opening the list of operators. A text is matched (contains,
// equals…); a list of values is included or excluded; either may ask whether the column holds a value at all
// (is empty / is not empty — no value then). Used by the data screen's filter panel and handed to the applications'
// pages (sdk.ui.FilterOp), so a page filtering through its own API offers the same choice.
import { useEffect, useRef, useState } from 'react'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { Check } from 'lucide-react'
import { colors, radius, fontSize, fonts, shadow } from '../theme'

/** A text's operators: what the data screens' server filter understands. */
export const TEXT_FILTER_OPS = ['contains', 'equals', 'notEquals', 'startsWith', 'endsWith', 'empty', 'notEmpty'] as const
/** A value list's operators: the values picked included, or excluded (a row with no value then kept). */
export const LIST_FILTER_OPS = ['equals', 'notEquals', 'empty', 'notEmpty'] as const

const GLYPH: Record<string, string> = { contains: '~', equals: '=', notEquals: '≠', startsWith: '^', endsWith: '$', empty: '∅', notEmpty: '≠∅' }

/** An operator that tests the column alone: no value goes with it. */
export const filterOpNeedsValue = (op: string): boolean => op !== 'empty' && op !== 'notEmpty'

const Wrap = styled.div`position: relative; flex-shrink: 0;`
const Btn = styled.button<{ $open?: boolean; $set?: boolean }>`
  display: inline-flex; align-items: center; justify-content: center; min-width: 30px; height: 32px; padding: 0 6px;
  border: 1px solid ${({ $open, $set }) => ($open || $set ? colors.blue.border : colors.border)}; border-radius: ${radius.sm};
  background: ${({ $open }) => ($open ? colors.blue.bg : colors.bg.card)};
  color: ${({ $open, $set }) => ($open || $set ? colors.blue.main : colors.text.secondary)};
  font-size: ${fontSize.base}; font-family: ${fonts.sans}; cursor: pointer; line-height: 1;
  &:hover { border-color: ${colors.blue.border}; color: ${colors.text.primary}; }
`
const Drop = styled.div`
  position: absolute; top: calc(100% + 4px); left: 0; z-index: 200; min-width: 168px;
  background: ${colors.bg.dropdown}; border: 1px solid ${colors.border}; border-radius: ${radius.lg};
  padding: 4px; box-shadow: ${shadow.lg};
`
const Item = styled.button<{ $active?: boolean }>`
  display: flex; align-items: center; gap: 8px; width: 100%; padding: 5px 8px;
  border: none; border-radius: ${radius.md}; cursor: pointer; text-align: left;
  background: ${({ $active }) => ($active ? colors.blue.bg : 'transparent')};
  color: ${({ $active }) => ($active ? colors.blue.main : colors.text.secondary)};
  font-size: ${fontSize.sm}; font-family: ${fonts.sans};
  &:hover { background: var(--hover-subtle); color: ${colors.text.primary}; }
  & .g { width: 18px; text-align: center; flex-shrink: 0; color: ${colors.text.muted}; }
  & .n { flex: 1; }
  & svg { flex-shrink: 0; }
`

/** The operator picker. *list*: the operators of a value list (include / exclude / empty / not empty), else a
 *  text's; *ops* narrows them to what the reader of the filter understands. */
export function FilterOp({ value, onChange, list = false, ops }: {
  value: string
  onChange: (op: string) => void
  list?: boolean
  ops?: readonly string[]
}) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const away = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false) }
    document.addEventListener('mousedown', away)
    return () => document.removeEventListener('mousedown', away)
  }, [open])
  const choices = ops ?? (list ? LIST_FILTER_OPS : TEXT_FILTER_OPS)
  const name = (op: string) => (list && (op === 'equals' || op === 'notEquals') ? t(`table.listOp_${op}`) : t(`table.op_${op}`))
  const usual = list ? 'equals' : 'contains'
  return (
    <Wrap ref={ref}>
      <Btn type="button" $open={open} $set={value !== usual} onClick={() => setOpen((v) => !v)} title={`${t('table.filterOp')}: ${name(value)}`} data-filter-op={value}>
        {GLYPH[value] ?? '~'}
      </Btn>
      {open && (
        <Drop>
          {choices.map((op) => (
            <Item key={op} type="button" $active={op === value} onClick={() => { onChange(op); setOpen(false) }}>
              <span className="g">{GLYPH[op]}</span>
              <span className="n">{name(op)}</span>
              {op === value && <Check size={12} />}
            </Item>
          ))}
        </Drop>
      )}
    </Wrap>
  )
}
