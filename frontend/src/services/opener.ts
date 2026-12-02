// Where a page was opened from — so EVERY page reached from another one shows the Back button, not only those whose
// source passed `location.state = { from, fromTabId }` itself. Each navigation is noted as it happens (components/
// BackButton): a page reached from another one keeps that one as its opener; one opened from the shell (the sidebar
// menu, a typed address, the browser's own back / forward) has none. The shell marks its own navigations with
// `state: SHELL` (the menu: no Back) or `state: TAB_SWITCH` (the tab strip: the tab keeps the opener it had).
// No React here; kept in memory (a reload forgets it, as it forgets the tabs' history).

export type Opener = { from: string; fromTabId?: string }

/** `state` of a navigation the shell makes on the user's behalf (a menu entry): the page opened has no opener. */
export const SHELL = { shell: true } as const
/** `state` of a tab strip's switch (or of Back itself): nothing is noted, the tab keeps its opener. */
export const TAB_SWITCH = { tabSwitch: true } as const

type Nav = { path: string; state: unknown; type: 'POP' | 'PUSH' | 'REPLACE' }
type Here = { path: string; tabId?: string | null }

const pathnameOf = (path: string) => path.split(/[?#]/)[0]

/** What a navigation means for the opener of the page reached: `set` it, `clear` it, or `keep` what is known. */
export function openerChange(prev: Here | null, next: Nav): { kind: 'set'; opener: Opener } | { kind: 'clear' } | { kind: 'keep' } {
  const st = (next.state ?? {}) as Record<string, unknown>
  if (next.type === 'POP') return { kind: 'keep' }                      // the browser's back / forward
  if (typeof st.from === 'string') return { kind: 'keep' }              // the source said it itself
  if (st.tabSwitch) return { kind: 'keep' }
  if (st.shell) return { kind: 'clear' }
  if (!prev || pathnameOf(prev.path) === pathnameOf(next.path)) return { kind: 'keep' }   // a filter, a view of the same page
  return { kind: 'set', opener: { from: prev.path, fromTabId: prev.tabId ?? undefined } }
}

export function createOpeners() {
  const byPath = new Map<string, Opener>()
  return {
    note(prev: Here | null, next: Nav) {
      const c = openerChange(prev, next)
      if (c.kind === 'set') byPath.set(next.path, c.opener)
      else if (c.kind === 'clear') byPath.delete(next.path)
    },
    of: (path: string): Opener | undefined => byPath.get(path),
  }
}

/** The application's openers (one per browser tab). */
export const openers = createOpeners()
