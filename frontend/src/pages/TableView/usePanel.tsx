// An action's answer read in a panel (a ``notify`` step marked ``panel``): the shared alert dialog, its text laid out
// as Markdown (loaded when first needed). Handed to the action runner as ``showPanel`` by the places that run actions.
import { lazy, Suspense, useCallback } from 'react'
import { useTranslation } from 'react-i18next'
import { SpinnerRing, useModals } from '../../common'

const Markdown = lazy(() => import('../../common/Markdown'))

export function usePanel(): (title: string, text: string) => Promise<void> {
  const modals = useModals()
  const { t } = useTranslation()
  return useCallback((title: string, text: string) => modals.alert({
    title: title || t('table.panelTitle'),
    message: <div style={{ maxHeight: '60vh', overflow: 'auto' }}><Suspense fallback={<SpinnerRing size={14} thickness={2} />}><Markdown>{text}</Markdown></Suspense></div>,
  }), [modals, t])
}
