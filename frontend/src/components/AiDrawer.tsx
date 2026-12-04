// The AI assistant beside the work, where the operator wants it (services/aiWindow):
//
// * docked — a column on the right, in the shell's flow: the page makes room (no backdrop), the column's left
//   edge is dragged to widen it; the utility pill moves left of it (--ai-dock-width);
// * floating — a window over the page, moved by the chat's header, resized by its corner, minimized to a pill
//   that says when the assistant works (the chat stays mounted: the answer goes on);
// * page — a tab of its own (pages/Chat/AssistantPage.tsx): nothing here.
//
// On a phone (compact) it is the full-width drawer over the page, as before. The same frame element holds the
// chat in every mode here, so switching between docked and floating keeps the conversation running.
import { lazy, Suspense, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { Sparkles } from 'lucide-react'
import { colors, fontSize, fonts, glass, radius, shadow } from '../theme'
import { Centered, SpinnerRing } from '../common'
import {
  clampRect, clampWidth, loadRect, loadWidth, moved, resized, saveRect, saveWidth, type AiMode, type Rect,
} from '../services/aiWindow'

// Lazy-load the Chat page — keeps the drawer's bundle out of the main chunk so the
// sessions that never open the assistant don't pay for it.
const Chat = lazy(() => import('../pages/Chat'))

type Kind = 'docked' | 'floating' | 'overlay'

const Backdrop = styled.div<{ $open: boolean }>`
  position: fixed; inset: 0; z-index: 998;
  background: ${({ $open }) => ($open ? 'rgba(0, 0, 0, 0.18)' : 'transparent')};
  pointer-events: ${({ $open }) => ($open ? 'auto' : 'none')};
  transition: background 0.18s ease;
`

const Frame = styled.aside<{ $kind: Kind; $open: boolean }>`
  background: var(--bg-modal, ${colors.bg.card});
  ${glass.surface}
  display: flex; flex-direction: column;
  ${({ $kind, $open }) => $kind === 'overlay' ? `
    position: fixed; top: 0; right: 0; bottom: 0; z-index: 999; width: min(420px, 100vw);
    border-left: 1px solid ${colors.border}; box-shadow: ${shadow.lg};
    transform: translateX(${$open ? '0' : '100%'});
    transition: transform 0.22s cubic-bezier(0.22, 0.61, 0.36, 1);
  ` : $kind === 'docked' ? `
    position: relative; flex: 0 0 auto; height: 100%; min-height: 0; z-index: 50;
    border-left: 1px solid ${colors.border};
  ` : `
    position: fixed; z-index: 999; border: 1px solid ${colors.border}; border-radius: ${radius.lg};
    box-shadow: ${shadow.lg}; overflow: hidden;
  `}
`

const Body = styled.div`
  flex: 1; min-height: 0; display: flex; flex-direction: column; overflow: hidden;
`

// The docked column's left edge, dragged to widen it.
const EdgeGrip = styled.div`
  position: absolute; top: 0; bottom: 0; left: -3px; width: 6px; cursor: col-resize; z-index: 1;
  &:hover, &[data-active='true'] { background: ${colors.blue.border}; }
`
// The floating window's corner, dragged to resize it.
const CornerGrip = styled.div`
  position: absolute; right: 0; bottom: 0; width: 16px; height: 16px; cursor: nwse-resize; z-index: 1;
  background: linear-gradient(135deg, transparent 50%, ${colors.border} 50%, ${colors.border} 60%, transparent 60%, transparent 75%, ${colors.border} 75%, ${colors.border} 85%, transparent 85%);
`

// The minimized window: a pill at the bottom right that brings it back, and says when it works.
const Pill = styled.button`
  all: unset; cursor: pointer; position: fixed; right: 24px; bottom: 24px; z-index: 999;
  display: inline-flex; align-items: center; gap: 8px; padding: 8px 14px; border-radius: ${radius.xl};
  border: 1px solid ${colors.blue.border}; background: var(--bg-modal, ${colors.bg.card}); ${glass.surface}
  box-shadow: ${shadow.lg}; color: ${colors.text.primary}; font-family: ${fonts.sans}; font-size: ${fontSize.sm};
  & .busy { color: ${colors.text.muted}; display: inline-flex; align-items: center; gap: 6px; }
  &:hover { border-color: ${colors.blue.main}; }
`

export interface AiDrawerProps {
  open: boolean
  onClose: () => void
  mode: AiMode
  onMode: (mode: AiMode) => void
  /** A phone-width window: the drawer over the page, whatever the mode. */
  compact: boolean
  minimized: boolean
  onMinimized: (minimized: boolean) => void
}

/** Follow the pointer from *e* until it is released: *move* gets the distance from the start, *end* runs once. */
function follow(e: ReactPointerEvent, move: (dx: number, dy: number) => void, end: () => void) {
  e.preventDefault()
  const x0 = e.clientX, y0 = e.clientY
  const onMove = (ev: PointerEvent) => move(ev.clientX - x0, ev.clientY - y0)
  const onUp = () => {
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', onUp)
    document.body.style.userSelect = ''
    end()
  }
  document.body.style.userSelect = 'none'
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
}

export default function AiDrawer({ open, onClose, mode, onMode, compact, minimized, onMinimized }: AiDrawerProps) {
  const { t } = useTranslation()
  const kind: Kind = compact ? 'overlay' : mode === 'floating' ? 'floating' : 'docked'
  const shown = open && (compact || mode !== 'page')
  const [width, setWidth] = useState(() => loadWidth(window.innerWidth))
  const [rect, setRect] = useState<Rect>(() => loadRect(window.innerWidth, window.innerHeight))
  const [busy, setBusy] = useState(false)
  const [sizing, setSizing] = useState(false)
  const last = useRef<{ width: number; rect: Rect }>({ width, rect })
  useEffect(() => { last.current = { width, rect } }, [width, rect])

  // a docked column: the utility pill (fixed over the top right) moves left of it
  useEffect(() => {
    const root = document.documentElement.style
    root.setProperty('--ai-dock-width', `${shown && kind === 'docked' ? width : 0}px`)
    return () => root.setProperty('--ai-dock-width', '0px')
  }, [shown, kind, width])

  // the browser window resized: the column leaves the page room, the window stays on screen
  useEffect(() => {
    const fit = () => {
      setWidth((w) => clampWidth(w, window.innerWidth))
      setRect((r) => clampRect(r, window.innerWidth, window.innerHeight))
    }
    window.addEventListener('resize', fit)
    return () => window.removeEventListener('resize', fit)
  }, [])

  const widen = (e: ReactPointerEvent) => {
    const start = width
    setSizing(true)
    follow(e, (dx) => setWidth(clampWidth(start - dx, window.innerWidth)), () => { setSizing(false); saveWidth(last.current.width) })
  }
  const drag = (e: ReactPointerEvent) => {
    const start = rect
    follow(e, (dx, dy) => setRect(moved(start, dx, dy, window.innerWidth, window.innerHeight)), () => saveRect(last.current.rect))
  }
  const stretch = (e: ReactPointerEvent) => {
    const start = rect
    follow(e, (dx, dy) => setRect(resized(start, dx, dy, window.innerWidth, window.innerHeight)), () => saveRect(last.current.rect))
  }

  const floating = kind === 'floating'
  const style = !shown && kind !== 'overlay' ? { display: 'none' }
    : kind === 'docked' ? { width }
    : floating ? { left: rect.x, top: rect.y, width: rect.w, height: rect.h, display: minimized ? 'none' : undefined }
    : undefined
  return (
    <>
      {kind === 'overlay' && <Backdrop $open={shown} onClick={onClose} />}
      <Frame $kind={kind} $open={shown} aria-hidden={!shown} style={style}>
        {kind === 'docked' && shown && <EdgeGrip data-active={sizing} onPointerDown={widen} title={t('chat.mode.resize')} />}
        <Body>
          {/* The Chat owns the header (title, model, modes, new conversation, close). It mounts only while
              the assistant is shown here (a minimized window included: its answer goes on); the conversation is
              kept by the Chat, so closing and reopening resumes it. */}
          {shown && (
            <Suspense fallback={<Centered />}>
              <Chat onClose={onClose} mode={compact ? undefined : mode} onMode={compact ? undefined : onMode}
                onMinimize={floating ? () => onMinimized(true) : undefined} onDragStart={floating ? drag : undefined} onBusy={setBusy} />
            </Suspense>
          )}
        </Body>
        {floating && shown && <CornerGrip onPointerDown={stretch} title={t('chat.mode.resize')} />}
      </Frame>
      {floating && shown && minimized && (
        <Pill type="button" onClick={() => onMinimized(false)} title={t('chat.mode.open')}>
          <Sparkles size={14} /> {t('chat.title')}
          {busy && <span className="busy"><SpinnerRing size={11} thickness={2} /> {t('chat.mode.busy')}</span>}
        </Pill>
      )}
    </>
  )
}
