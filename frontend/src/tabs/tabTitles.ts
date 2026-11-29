// A page's own name for its tab. A page an application ships may say what it shows (`sdk.useTitle('Invoice F-1')`):
// its tab is titled so, rather than by its menu entry or the values of its link. Plain module state, like the
// unsaved-changes registry (dirtyGuard.ts): the tab strip follows it.
import { useContext, useEffect, useSyncExternalStore } from 'react'
import { TabIdContext } from './dirtyGuard'

const titles = new Map<string, string>()
const watchers = new Set<() => void>()
let stamp = ''

function sync(): void {
  const now = JSON.stringify([...titles.entries()].sort())
  if (now !== stamp) { stamp = now; for (const fn of watchers) fn() }
}

/** A tab's title, as its page says it; a blank title gives the tab its usual one back. */
export function setTabTitle(tabId: string, title: string | null | undefined): void {
  const text = (title ?? '').trim()
  if (text) titles.set(tabId, text)
  else titles.delete(tabId)
  sync()
}

/** The title a page gave its tab, if it gave one. */
export const tabTitle = (tabId: string): string | undefined => titles.get(tabId)

function watch(fn: () => void): () => void {
  watchers.add(fn)
  return () => { watchers.delete(fn) }
}

/** hook: the titles pages gave their tabs, followed live (the tab strip). */
export function useTabTitles(): Map<string, string> {
  const now = useSyncExternalStore(watch, () => stamp, () => '')
  return new Map(now ? (JSON.parse(now) as [string, string][]) : [])
}

/** hook: the page names its tab *title* while it is drawn (its usual title back when it goes). */
export function useTabTitle(title: string | null | undefined): void {
  const tabId = useContext(TabIdContext)
  useEffect(() => {
    if (!tabId) return
    setTabTitle(tabId, title)
    return () => setTabTitle(tabId, null)
  }, [tabId, title])
}
