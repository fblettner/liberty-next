import { beforeEach, describe, expect, it } from 'vitest'
import {
  clampRect, clampWidth, defaultRect, DOCK_MIN, loadMode, loadRect, loadWidth, moved, resized, saveRect, saveWidth, setMode,
  subscribeMode, WINDOW_MIN,
} from './aiWindow'

const store = new Map<string, string>()
beforeEach(() => {
  store.clear()
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => store.set(k, v), removeItem: (k: string) => store.delete(k) },
  })
})

describe('aiWindow', () => {
  it('opens docked unless another mode was picked, and tells the layout', () => {
    expect(loadMode()).toBe('docked')
    const seen: string[] = []
    const off = subscribeMode((m) => seen.push(m))
    setMode('floating')
    off()
    setMode('page')
    expect(seen).toEqual(['floating'])
    expect(loadMode()).toBe('page')
    store.set('liberty.ai.mode', 'sideways')
    expect(loadMode()).toBe('docked')
  })

  it('keeps a docked width that leaves the page room', () => {
    expect(clampWidth(500, 1600)).toBe(500)
    expect(clampWidth(100, 1600)).toBe(DOCK_MIN)
    expect(clampWidth(1400, 1600)).toBe(960)
    expect(clampWidth(800, 1000)).toBe(520)          // the page keeps 480
    expect(clampWidth(800, 600)).toBe(DOCK_MIN)       // a small window: the narrowest assistant
    expect(loadWidth(1600)).toBe(420)
    saveWidth(612.4)
    expect(loadWidth(1600)).toBe(612)
  })

  it('places the window on the right first, then where it was left', () => {
    expect(defaultRect(1600, 900)).toEqual({ x: 1116, y: 64, w: 460, h: 640 })
    expect(loadRect(1600, 900)).toEqual(defaultRect(1600, 900))
    saveRect({ x: 200, y: 100, w: 500, h: 500 })
    expect(loadRect(1600, 900)).toEqual({ x: 200, y: 100, w: 500, h: 500 })
    store.set('liberty.ai.window', '{"x":"a"}')
    expect(loadRect(1600, 900)).toEqual(defaultRect(1600, 900))
  })

  it('never loses the title off screen, never shrinks below the least size', () => {
    expect(clampRect({ x: -2000, y: -50, w: 10, h: 10 }, 1600, 900)).toEqual({ x: 120 - WINDOW_MIN.w, y: 0, w: WINDOW_MIN.w, h: WINDOW_MIN.h })
    expect(clampRect({ x: 5000, y: 5000, w: 3000, h: 3000 }, 1600, 900)).toEqual({ x: 1480, y: 860, w: 1584, h: 884 })
  })

  it('moves by the title and resizes by the corner', () => {
    const start = { x: 100, y: 100, w: 400, h: 400 }
    expect(moved(start, 50, -30, 1600, 900)).toEqual({ x: 150, y: 70, w: 400, h: 400 })
    expect(resized(start, 120, 80, 1600, 900)).toEqual({ x: 100, y: 100, w: 520, h: 480 })
    expect(resized(start, 5000, 5000, 1600, 900)).toEqual({ x: 100, y: 100, w: 1500, h: 800 })   // stops at the screen's edge
  })
})
