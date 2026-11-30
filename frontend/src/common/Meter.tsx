// How full something is, as a thin bar (sdk.ui.Meter): seats used against those subscribed, a tablespace, a disk.
import type { ReactNode } from 'react'
import styled from '@emotion/styled'
import { colors, fontSize, fonts } from '../theme'

const Track = styled.div<{ $w?: string }>`height: 6px; border-radius: 3px; background: ${colors.border}; min-width: ${(p) => p.$w ?? '90px'}; position: relative; overflow: hidden; flex: 1;`
const Fill = styled.div<{ $pct: number; $tone: string }>`position: absolute; inset: 0 auto 0 0; width: ${(p) => p.$pct}%; background: ${(p) => p.$tone};`

/** *value* in percent (clamped to 0–100); *warn* orange, *alarm* red, or any *tone* (else blue). */
export function Meter({ value, warn, alarm, tone, title, minWidth }: { value: number; warn?: boolean; alarm?: boolean; tone?: MeterTone; title?: string; minWidth?: string }) {
  const pct = Math.max(0, Math.min(100, Number.isFinite(value) ? value : 0))
  return <Track $w={minWidth} title={title} role="meter" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}><Fill $pct={pct} $tone={tone ? colourOf(tone) : alarm ? colors.red.main : warn ? colors.orange.main : colors.blue.main} /></Track>
}

export type MeterTone = 'blue' | 'green' | 'orange' | 'red' | 'purple' | 'neutral'
export interface MeterPart { value: number; tone: MeterTone; label?: ReactNode; onClick?: () => void }

const Stack = styled.div<{ $h: number }>`display: flex; height: ${(p) => p.$h}px; border-radius: ${(p) => p.$h / 2}px; overflow: hidden; background: ${colors.border};`
const Part = styled.div<{ $c: string; $click?: boolean }>`background: ${(p) => p.$c}; min-width: 2px; cursor: ${(p) => (p.$click ? 'pointer' : 'default')};`
const Legend = styled.div`display: flex; flex-wrap: wrap; gap: 6px 16px; margin-top: 8px; font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.secondary};
  & span { display: inline-flex; align-items: center; gap: 6px; } & i { width: 9px; height: 9px; border-radius: 2px; display: inline-block; }`
const colourOf = (t: MeterTone) => (t === 'neutral' ? colors.text.muted : colors[t].main)

/** Parts of a whole on one bar (done / left / dropped, the stages of the invoices), each its share of their sum; with
 *  *legend*, each part's label under the bar. */
export function StackedMeter({ parts, legend, height = 10 }: { parts: MeterPart[]; legend?: boolean; height?: number }) {
  const total = parts.reduce((a, x) => a + Math.max(0, x.value || 0), 0)
  return (
    <div>
      <Stack $h={height} role="img">
        {total > 0 && parts.filter((x) => x.value > 0).map((x, i) => (
          <Part key={i} $c={colourOf(x.tone)} $click={!!x.onClick} style={{ width: `${(100 * x.value) / total}%` }} onClick={x.onClick}
            title={typeof x.label === 'string' ? x.label : undefined} />
        ))}
      </Stack>
      {legend && <Legend>{parts.map((x, i) => <span key={i}><i style={{ background: colourOf(x.tone) }} />{x.label}</span>)}</Legend>}
    </div>
  )
}
