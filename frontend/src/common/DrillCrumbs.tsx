// The bar above an in-place drill (a screen's or an application page's, opened over its opener inside the same
// tab): Back, the levels above (each one clickable, closing what is below it), the level on screen.
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { ArrowLeft, ChevronRight } from 'lucide-react'
import { colors, radius, fontSize, fonts } from '../theme'
import type { Crumb } from '../services/drill'

const Bar = styled.div`
  display: flex; align-items: center; gap: 6px; flex-wrap: wrap; flex-shrink: 0; padding: 6px 10px; margin-bottom: 8px;
  border: 1px solid ${colors.border}; border-radius: ${radius.md}; background: ${colors.bg.card};
  font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.muted};
  & button { display: inline-flex; align-items: center; gap: 4px; border: none; background: none; cursor: pointer; color: ${colors.text.secondary}; font: inherit; padding: 2px 6px; border-radius: ${radius.sm}; }
  & button:hover { color: ${colors.blue.main}; background: ${colors.blue.bg}; }
  & .here { color: ${colors.text.primary}; font-weight: 600; }
  & svg { color: ${colors.text.muted}; }
`

export function DrillCrumbs({ crumbs, here, onBack }: { crumbs: Crumb[]; here: string; onBack: () => void }) {
  const { t } = useTranslation()
  return (
    <Bar data-drill-crumbs>
      <button type="button" onClick={onBack} data-drill-back><ArrowLeft size={13} /> {t('table.drillBack')}</button>
      {crumbs.map((c, i) => (
        <span key={i} style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          <button type="button" onClick={c.onClick}>{c.label}</button>
          <ChevronRight size={12} />
        </span>
      ))}
      <span className="here">{here}</span>
    </Bar>
  )
}
