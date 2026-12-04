/** Where the assistant opens — docked beside the page, a floating window, a full page (a tab) — and its
 *  size, kept on this browser. The mode is shared through a tiny store: the layout follows it, the chat's
 *  header switches it. No React here (components/AiDrawer.tsx draws it). */

export type AiMode = 'docked' | 'floating' | 'page'
export const AI_MODES: readonly AiMode[] = ['docked', 'floating', 'page']
/** The full-page assistant's route (a page tab). */
export const ASSISTANT_PATH = '/assistant'

const MODE_KEY = 'liberty.ai.mode'
const WIDTH_KEY = 'liberty.ai.width'
const RECT_KEY = 'liberty.ai.window'

export const DOCK_DEFAULT = 420
export const DOCK_MIN = 340
const DOCK_MAX = 960
/** What the page keeps beside a docked assistant at least. */
const PAGE_MIN = 480
export const WINDOW_MIN = { w: 340, h: 320 }
/** What stays on screen of a floating window pushed to an edge: enough of its title to take it back. */
const GRIP = 120

export interface Rect { x: number; y: number; w: number; h: number }

function read(key: string): string | null {
  try { return localStorage.getItem(key) } catch { return null }
}
function write(key: string, value: string | null): void {
  try { if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value) } catch { /* private mode: not kept */ }
}

export function loadMode(): AiMode {
  const v = read(MODE_KEY)
  return (AI_MODES as readonly string[]).includes(v ?? '') ? (v as AiMode) : 'docked'
}

const listeners = new Set<(m: AiMode) => void>()
/** The mode picked: kept, and said to every listener (the layout). */
export function setMode(mode: AiMode): void {
  write(MODE_KEY, mode)
  for (const fn of listeners) fn(mode)
}
export function subscribeMode(fn: (m: AiMode) => void): () => void {
  listeners.add(fn)
  return () => { listeners.delete(fn) }
}

/** A docked width that leaves the page room: between DOCK_MIN and the window's width less PAGE_MIN. */
export function clampWidth(w: number, viewport: number): number {
  const max = Math.max(DOCK_MIN, Math.min(DOCK_MAX, viewport - PAGE_MIN))
  return Math.round(Math.min(max, Math.max(DOCK_MIN, Number.isFinite(w) ? w : DOCK_DEFAULT)))
}
export function loadWidth(viewport: number): number {
  const v = Number(read(WIDTH_KEY))
  return clampWidth(v > 0 ? v : DOCK_DEFAULT, viewport)
}
export function saveWidth(w: number): void { write(WIDTH_KEY, String(Math.round(w))) }

/** The floating window's first place: on the right, under the top bar. */
export function defaultRect(vw: number, vh: number): Rect {
  const w = Math.min(460, Math.max(WINDOW_MIN.w, vw - 32))
  const h = Math.min(640, Math.max(WINDOW_MIN.h, vh - 96))
  return clampRect({ x: vw - w - 24, y: 64, w, h }, vw, vh)
}

/** A window that fits the screen and whose title can always be reached. */
export function clampRect(r: Rect, vw: number, vh: number): Rect {
  const w = Math.min(Math.max(WINDOW_MIN.w, r.w), Math.max(WINDOW_MIN.w, vw - 16))
  const h = Math.min(Math.max(WINDOW_MIN.h, r.h), Math.max(WINDOW_MIN.h, vh - 16))
  const x = Math.min(Math.max(r.x, GRIP - w), vw - GRIP)
  const y = Math.min(Math.max(r.y, 0), vh - 40)
  return { x: Math.round(x), y: Math.round(y), w: Math.round(w), h: Math.round(h) }
}

export function loadRect(vw: number, vh: number): Rect {
  try {
    const v = JSON.parse(read(RECT_KEY) ?? 'null') as Partial<Rect> | null
    if (v && [v.x, v.y, v.w, v.h].every((n) => typeof n === 'number' && Number.isFinite(n))) return clampRect(v as Rect, vw, vh)
  } catch { /* a broken value: the default place */ }
  return defaultRect(vw, vh)
}
export function saveRect(r: Rect): void { write(RECT_KEY, JSON.stringify(r)) }

/** The window moved by (dx, dy) from where the drag began. */
export function moved(start: Rect, dx: number, dy: number, vw: number, vh: number): Rect {
  return clampRect({ ...start, x: start.x + dx, y: start.y + dy }, vw, vh)
}
/** The window resized by its bottom-right corner. */
export function resized(start: Rect, dx: number, dy: number, vw: number, vh: number): Rect {
  return clampRect({ ...start, w: Math.min(start.w + dx, vw - start.x), h: Math.min(start.h + dy, vh - start.y) }, vw, vh)
}
