// How full something is, as a thin bar (sdk.ui.Meter): seats used against those subscribed, a tablespace, a disk.
import styled from '@emotion/styled'
import { colors } from '../theme'

const Track = styled.div<{ $w?: string }>`height: 6px; border-radius: 3px; background: ${colors.border}; min-width: ${(p) => p.$w ?? '90px'}; position: relative; overflow: hidden; flex: 1;`
const Fill = styled.div<{ $pct: number; $tone: string }>`position: absolute; inset: 0 auto 0 0; width: ${(p) => p.$pct}%; background: ${(p) => p.$tone};`

/** *value* in percent (clamped to 0–100); *warn* orange, *alarm* red (else blue). */
export function Meter({ value, warn, alarm, title, minWidth }: { value: number; warn?: boolean; alarm?: boolean; title?: string; minWidth?: string }) {
  const pct = Math.max(0, Math.min(100, Number.isFinite(value) ? value : 0))
  return <Track $w={minWidth} title={title} role="meter" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}><Fill $pct={pct} $tone={alarm ? colors.red.main : warn ? colors.orange.main : colors.blue.main} /></Track>
}
