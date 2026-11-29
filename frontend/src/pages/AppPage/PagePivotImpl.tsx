// sdk.Pivot's drawing (PagePivot.tsx loads this chunk): the group-by chips and the measure switch, then the Data
// Explorer's PivotView on the page's rows, presented as an aggregate result (the picked dimensions, the column
// dimension, the measure summed).
import { useMemo, useState } from 'react'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { Check } from 'lucide-react'
import { PivotView } from '../Explorer/PivotView'
import { colors, fontSize, fonts, radius } from '../../theme'
import type { AggregateResult, ResultColumn } from '../../types/explorer'
import type { PagePivotProps } from './PagePivot'

const Bar = styled.div`display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 8px; font-family: ${fonts.sans};
  & .l { font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.06em; color: ${colors.text.muted}; font-weight: 700; }`
const Seg = styled.div`display: inline-flex; border: 1px solid ${colors.border}; border-radius: ${radius.md}; overflow: hidden;`
const SegBtn = styled.button<{ $on: boolean }>`display: inline-flex; align-items: center; gap: 6px; border: 0; padding: 6px 12px; cursor: pointer;
  font-family: ${fonts.sans}; font-size: ${fontSize.sm}; background: ${(p) => (p.$on ? colors.blue.bg : 'transparent')};
  color: ${(p) => (p.$on ? colors.text.primary : colors.text.muted)}; & + & { border-left: 1px solid ${colors.border}; }`
const Fill = styled.div`display: flex; flex-direction: column; min-height: 0; flex: 1;`

const column = (key: string, label: string, kind: 'dimension' | 'measure'): ResultColumn =>
  ({ key, label, kind, field: null, entity: 'page', type: kind === 'measure' ? 'number' : 'string', ...(kind === 'measure' ? { aggregate: 'sum' } : {}) } as ResultColumn)

export default function PagePivotImpl({ rows, dimensions, column: across, measures, percent = 'parent', exportName }: PagePivotProps) {
  const { t, i18n } = useTranslation()
  const [picked, setPicked] = useState<Set<string>>(() => new Set(dimensions.map((d) => d.key)))
  const [measure, setMeasure] = useState(measures[0]?.key ?? '')
  const flip = (key: string) => setPicked((s) => {
    const n = new Set(s)
    if (n.has(key)) { if (n.size > 1) n.delete(key) } else n.add(key)       // at least one dimension groups the rows
    return n
  })
  const result = useMemo<AggregateResult>(() => {
    const dims = dimensions.filter((d) => picked.has(d.key))
    const m = measures.find((x) => x.key === measure) ?? measures[0]
    return {
      mode: 'aggregate', entity: 'page', groups: rows.length, scanned: rows.length, truncated: false, scan_truncated: false, rows,
      columns: [...dims.map((d) => column(d.key, d.label, 'dimension')), ...(across ? [column(across.key, across.label, 'dimension')] : []),
                ...(m ? [column(m.key, m.label, 'measure')] : [])],
    }
  }, [rows, dimensions, picked, measures, measure, across])
  return (
    <Fill>
      <Bar>
        <span className="l">{t('pagePivot.groupBy')}</span>
        <Seg>
          {dimensions.map((d) => (
            <SegBtn key={d.key} type="button" $on={picked.has(d.key)} onClick={() => flip(d.key)} data-pivot-dim={d.key}>
              {picked.has(d.key) && <Check size={13} />}{d.label}
            </SegBtn>
          ))}
        </Seg>
        {measures.length > 1 && (
          <>
            <span className="l">{t('pagePivot.measure')}</span>
            <Seg>
              {measures.map((m) => (
                <SegBtn key={m.key} type="button" $on={measure === m.key} onClick={() => setMeasure(m.key)} data-pivot-measure={m.key}>{m.label}</SegBtn>
              ))}
            </Seg>
          </>
        )}
      </Bar>
      <PivotView result={result} measureKey={measure} pivotKey={across?.key ?? null} percent={percent} lang={i18n.language || 'en'} exportName={exportName} blankEnds />
    </Fill>
  )
}
