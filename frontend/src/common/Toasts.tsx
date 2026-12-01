// Notices shown over the page once something is done and its window is closed: a save's answer (what the
// server said it did, what it warned about), an action's message. A plain one goes by itself; one with
// warnings stays until closed. `useToasts().show(...)` from anywhere under the provider.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import styled from '@emotion/styled'
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { pushToast, stayMs, type Toast, type ToastTone } from '../services/toasts'
import { colors, fontSize, radius, shadow } from '../theme'

const toneOf = (tone: ToastTone) => (tone === 'error' ? colors.red : tone === 'warning' ? colors.orange : tone === 'ok' ? colors.green : colors.blue)

const Stack = styled.div`
  position: fixed; right: 20px; bottom: 20px; z-index: 1900; display: flex; flex-direction: column; gap: 10px;
  width: min(440px, calc(100vw - 40px)); pointer-events: none;
`
const Card = styled.div<{ $tone: ToastTone }>`
  pointer-events: auto; display: flex; gap: 10px; align-items: flex-start; padding: 12px 12px 12px 14px;
  background: var(--bg-modal); border: 1px solid ${colors.border}; border-left: 3px solid ${({ $tone }) => toneOf($tone).main};
  border-radius: ${radius.md}; box-shadow: ${shadow.lg}; backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
  animation: toast-in 160ms ease-out;
  @keyframes toast-in { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
  @media (prefers-reduced-motion: reduce) { animation: none; }
`
const Mark = styled.span<{ $tone: ToastTone }>`color: ${({ $tone }) => toneOf($tone).main}; display: inline-flex; margin-top: 1px; flex: none;`
const Body = styled.div`flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px;`
const Title = styled.div`font-size: ${fontSize.base}; font-weight: 600; color: ${colors.text.primary}; overflow-wrap: anywhere;`
const Said = styled.div`font-size: ${fontSize.sm}; color: ${colors.text.secondary}; overflow-wrap: anywhere; white-space: pre-line; max-height: 140px; overflow: auto;`
const Lines = styled.ul`
  margin: 4px 0 0; padding: 0 0 0 16px; max-height: 220px; overflow: auto; font-size: ${fontSize.sm}; color: ${colors.text.secondary};
  & li { margin: 2px 0; overflow-wrap: anywhere; white-space: pre-line; }
`
const Close = styled.button`
  flex: none; display: inline-flex; padding: 2px; border: none; background: transparent; color: ${colors.text.muted}; cursor: pointer; border-radius: ${radius.sm};
  &:hover { color: ${colors.text.primary}; background: var(--hover-subtle); }
`

type Show = (toast: Omit<Toast, 'id'>) => void
const Ctx = createContext<{ show: Show }>({ show: () => {} })

/** `show(notice)` — safe outside the provider (it then does nothing). */
export function useToasts(): { show: Show } {
  return useContext(Ctx)
}

const ICON: Record<ToastTone, ReactNode> = {
  ok: <CheckCircle2 size={16} />, info: <Info size={16} />, warning: <AlertTriangle size={16} />, error: <XCircle size={16} />,
}

export function ToastsProvider({ children }: { children: ReactNode }) {
  const { t } = useTranslation()
  const [list, setList] = useState<Toast[]>([])
  const seq = useRef(0)
  const timers = useRef(new Map<number, number>())
  const close = useCallback((id: number) => {
    window.clearTimeout(timers.current.get(id)); timers.current.delete(id)
    setList((cur) => cur.filter((x) => x.id !== id))
  }, [])
  const show = useCallback<Show>((toast) => {
    const id = ++seq.current
    setList((cur) => pushToast(cur, { ...toast, id }))
    if (!toast.sticky) timers.current.set(id, window.setTimeout(() => close(id), stayMs(toast)))
  }, [close])
  useEffect(() => {
    const held = timers.current
    return () => { for (const h of held.values()) window.clearTimeout(h) }
  }, [])
  const value = useMemo(() => ({ show }), [show])
  return (
    <Ctx.Provider value={value}>
      {children}
      {list.length > 0 && createPortal(
        <Stack role="region" aria-label={t('common.notices')}>
          {list.map((toast) => (
            <Card key={toast.id} $tone={toast.tone} role={toast.tone === 'error' || toast.tone === 'warning' ? 'alert' : 'status'} data-toast={toast.tone}>
              <Mark $tone={toast.tone}>{ICON[toast.tone]}</Mark>
              <Body>
                <Title>{toast.title}</Title>
                {toast.message && <Said>{toast.message}</Said>}
                {toast.lines && <Lines>{toast.lines.map((line, i) => <li key={i}>{line}</li>)}</Lines>}
              </Body>
              <Close type="button" onClick={() => close(toast.id)} title={t('common.close')} aria-label={t('common.close')}><X size={14} /></Close>
            </Card>
          ))}
        </Stack>,
        document.body,
      )}
    </Ctx.Provider>
  )
}
