// A page's refresh (sdk.ui.Refresh): an icon at the end of its filter bar with when its data was read ("Updated 10:11"),
// not a button on a line of its own. The time follows the page's data: the page hands what it read.
import { useEffect, useState } from 'react'
import styled from '@emotion/styled'
import { RefreshCw } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { colors, fontSize, fonts, radius } from '../theme'

const Wrap = styled.div`margin-left: auto; display: inline-flex; align-items: center; gap: 8px; font-size: ${fontSize.sm}; color: ${colors.text.muted}; font-family: ${fonts.sans};`
const Btn = styled.button`width: 32px; height: 32px; display: inline-flex; align-items: center; justify-content: center; border-radius: ${radius.md};
  border: 1px solid ${colors.border}; background: transparent; color: ${colors.text.secondary}; cursor: pointer;
  &:hover { color: ${colors.text.primary}; border-color: ${colors.blue.border}; }
  &:disabled { opacity: 0.5; cursor: default; }`

/** The refresh icon and the time *data* was read (it changes when the page reads again). */
export function Refresh({ onClick, data, busy }: { onClick: () => void; data: unknown; busy?: boolean }) {
  const { t, i18n } = useTranslation()
  const [at, setAt] = useState<Date | null>(null)
  useEffect(() => { if (data) setAt(new Date()) }, [data])
  return (
    <Wrap data-refresh>
      <Btn type="button" title={t('common.refresh')} onClick={onClick} disabled={busy}><RefreshCw size={15} /></Btn>
      {at && <span>{t('common.updatedAt', { time: at.toLocaleTimeString(i18n.language, { hour: '2-digit', minute: '2-digit' }) })}</span>}
    </Wrap>
  )
}
