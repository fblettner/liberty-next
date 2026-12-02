// The bar above an in-place drill (a screen's or an application page's, opened over its opener inside the same
// tab): Back, the levels above (each one clickable, closing what is below it), the level on screen — and, opened from
// one of a grid's rows, its place among them ("3 / 50") with previous / next, the arrow keys too.
import styled from '@emotion/styled'
import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { ArrowLeft, ChevronLeft, ChevronRight } from 'lucide-react'
import { colors, radius, fontSize, fonts } from '../theme'
import type { Crumb, DrillStep } from '../services/drill'

const Bar = styled.div`
  display: flex; align-items: center; gap: 6px; flex-wrap: wrap; flex-shrink: 0; padding: 6px 10px; margin-bottom: 8px;
  border: 1px solid ${colors.border}; border-radius: ${radius.md}; background: ${colors.bg.card};
  font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.muted};
  & button { display: inline-flex; align-items: center; gap: 4px; border: none; background: none; cursor: pointer; color: ${colors.text.secondary}; font: inherit; padding: 2px 6px; border-radius: ${radius.sm}; }
  & button:hover { color: ${colors.blue.main}; background: ${colors.blue.bg}; }
  & .here { color: ${colors.text.primary}; font-weight: 600; }
  & .step { margin-left: 8px; display: inline-flex; align-items: center; gap: 2px; padding: 1px 3px; border-radius: 999px;
    border: 1px solid ${colors.blue.border}; background: ${colors.blue.bg}; }
  & .step .n { font-variant-numeric: tabular-nums; color: ${colors.text.primary}; font-weight: 600; padding: 0 4px; }
  & .step button { color: ${colors.text.primary}; }
  & button:disabled { opacity: .35; cursor: default; background: none; }
  & svg { color: ${colors.text.muted}; }
`

/** Whether a key goes to what the user types in (a field, an editor) rather than to the page. */
export function typingIn(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null
  return !!el && (/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable || !!el.closest?.('.monaco-editor, [role="dialog"], [data-modal]'))
}

export function DrillCrumbs({ crumbs, here, onBack, step, active = true }: { crumbs: Crumb[]; here: string; onBack: () => void
  /** opened from a grid's row: where it stands among the rows, previous / next */
  step?: DrillStep
  /** the tab is on screen: the arrow keys step only then */
  active?: boolean }) {
  const { t } = useTranslation()
  useEffect(() => {
    if (!step || !active) return
    const onKey = (e: KeyboardEvent) => {
      if (e.altKey || e.ctrlKey || e.metaKey || typingIn(e.target)) return
      if (e.key === 'ArrowLeft' && step.at > 0) { e.preventDefault(); step.go(step.at - 1) }
      else if (e.key === 'ArrowRight' && step.at < step.count - 1) { e.preventDefault(); step.go(step.at + 1) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [step, active])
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
      {step && (
        <span className="step" data-drill-step>
          <button type="button" disabled={step.at <= 0} onClick={() => step.go(step.at - 1)} title={t('table.drillPrev')} aria-label={t('table.drillPrev')}><ChevronLeft size={14} /></button>
          <span className="n">{t('table.drillAt', { at: step.at + 1, count: step.count })}</span>
          <button type="button" disabled={step.at >= step.count - 1} onClick={() => step.go(step.at + 1)} title={t('table.drillNext')} aria-label={t('table.drillNext')}><ChevronRight size={14} /></button>
        </span>)}
    </Bar>
  )
}
