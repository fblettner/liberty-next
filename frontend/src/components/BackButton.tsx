// Drill-back button — rendered above the content area when the operator got here via a
// row_click_route (the source page passes ``location.state = { from, fromTabId }`` when
// navigating). One click navigates back to the source AND closes the drill tab that the
// destination URL auto-opened — together that's the "same tab" feel the operator wants
// without re-architecting URL ↔ tab coupling (the URL drives rendering, the tab strip
// follows the URL; an open-then-close pair simulates an in-place drill).
//
// Renders nothing when there's no drill source (e.g. operator typed the URL directly or
// opened the tab from the menu), so the button is invisible whenever it would be useless.
import { useCallback, useRef } from 'react'
import { useLocation, useNavigate, useNavigationType } from 'react-router-dom'
import { openers, TAB_SWITCH } from '../services/opener'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { ArrowLeft } from 'lucide-react'
import { colors, fontSize, fonts, radius } from '../theme'
import { useTabs } from '../tabs/TabsContext'

const Bar = styled.div`
  display: flex; align-items: center; gap: 8px; padding: 6px 16px 0; flex-shrink: 0;
`
const BackBtn = styled.button`
  display: inline-flex; align-items: center; gap: 5px; height: 26px; padding: 0 10px 0 6px;
  font-family: ${fonts.sans}; font-size: ${fontSize.sm};
  background: transparent; border: 1px solid ${colors.border}; border-radius: ${radius.md};
  color: ${colors.text.secondary}; cursor: pointer;
  transition: background 0.12s, color 0.12s, border-color 0.12s;
  &:hover { color: ${colors.blue.main}; border-color: ${colors.blue.border}; background: ${colors.blue.bg}; }
`

export default function BackButton() {
  const { t } = useTranslation()
  const location = useLocation()
  const navigate = useNavigate()
  const { close, activeId } = useTabs()
  // The source page sets these on navigate(); when absent, this is a direct hit (typed URL,
  // bookmark, menu click) and there's nothing to go "back" to from a UX standpoint.
  const state = location.state as { from?: string; fromTabId?: string } | null
  // every navigation noted as it happens (services/opener): a page reached from another one keeps it as its opener,
  // so Back shows there too — not only where the source passed `from` itself; one opened from the menu has none
  const type = useNavigationType()
  const here = `${location.pathname}${location.search}`
  const seen = useRef<{ key: string; path: string; tabId: string | null } | null>(null)
  if (seen.current?.key !== location.key) {
    openers.note(seen.current, { path: here, state: location.state, type })
    seen.current = { key: location.key, path: here, tabId: activeId ?? null }
  } else if (seen.current.tabId !== (activeId ?? null)) seen.current.tabId = activeId ?? null   // the tab follows the URL a render later
  const from = state?.from ?? openers.of(here)?.from
  const onClick = useCallback(() => {
    if (!from) return
    // Order matters — close the DRILL tab (the one currently active, opened auto-magically
    // by the destination URL's TabRoute) BEFORE navigating, otherwise activeId trails the
    // URL by one render and the tab strip flickers.
    if (activeId) close(activeId)
    navigate(from, { replace: true, state: TAB_SWITCH })
  }, [from, activeId, close, navigate])
  if (!from) return null
  return (
    <Bar>
      <BackBtn type="button" onClick={onClick} title={t('common.back')}>
        <ArrowLeft size={13} />
        {t('common.back')}
      </BackBtn>
    </Bar>
  )
}
