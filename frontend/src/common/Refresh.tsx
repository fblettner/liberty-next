// A page's refresh (sdk.ui.Refresh): an icon at the end of its filter bar with when its data was read ("Updated 10:11"),
// not a button on a line of its own. The time follows the page's data: the page hands what it read. While the page
// reads (`busy`), the icon turns and the text says so — the answer shown is still the one before.
import { useEffect, useState } from 'react'
import { keyframes } from '@emotion/react'
import styled from '@emotion/styled'
import { RefreshCw } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { colors, fontSize, fonts, radius } from '../theme'

const Wrap = styled.div`margin-left: auto; display: inline-flex; align-items: center; gap: 8px; font-size: ${fontSize.sm}; color: ${colors.text.muted}; font-family: ${fonts.sans};`
const Btn = styled.button`width: 32px; height: 32px; display: inline-flex; align-items: center; justify-content: center; border-radius: ${radius.md};
  border: 1px solid ${colors.border}; background: transparent; color: ${colors.text.secondary}; cursor: pointer;
  &:hover { color: ${colors.text.primary}; border-color: ${colors.blue.border}; }
  &:disabled { opacity: 0.5; cursor: default; }
  &[data-busy] { opacity: 1; color: ${colors.blue.main}; border-color: ${colors.blue.border}; }
  &[data-busy] svg { animation: ${keyframes`from { transform: rotate(0deg) } to { transform: rotate(360deg) }`} 1s linear infinite; }`

/** The refresh icon and the time *data* was read (it changes when the page reads again) — or *at*, the time the server
 *  worked the answer out (a kept answer read at 06:00: the time said is the server's, not the browser's). */
export function Refresh({ onClick, data, busy, at: given, ...attrs }: {
  onClick: () => void; data?: unknown; busy?: boolean; at?: string | Date | null
} & Record<`data-${string}`, string | undefined>) {
  const { t, i18n } = useTranslation()
  const [seen, setSeen] = useState<Date | null>(null)
  useEffect(() => { if (data) setSeen(new Date()) }, [data])
  const parsed = given ? new Date(given) : null
  const at = parsed && !isNaN(parsed.getTime()) ? parsed : given === undefined ? seen : null
  const today = at ? at.toDateString() === new Date().toDateString() : true
  return (
    <Wrap data-refresh {...attrs}>
      <Btn type="button" title={busy ? t('common.readingNow') : t('common.refresh')} onClick={onClick} disabled={busy} data-busy={busy ? '' : undefined}>
        <RefreshCw size={15} /></Btn>
      {(busy || at) && <span aria-live="polite">
        {busy && t('common.readingNow')}{busy && at ? ' · ' : ''}
        {at && t('common.updatedAt', { time: today ? at.toLocaleTimeString(i18n.language, { hour: '2-digit', minute: '2-digit' })
          : at.toLocaleString(i18n.language, { dateStyle: 'medium', timeStyle: 'short' }) })}</span>}
    </Wrap>
  )
}
