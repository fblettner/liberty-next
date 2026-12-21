// Framework "page" routes that open as workspace TABS (not as an <Outlet/> view that replaces the
// active tab). These are the targets of menus.toml ``type = "page"`` items — the nomaflow area + the
// reports list. Keeping the set in one place keeps App (the routes), Layout (the Outlet-vs-TabHost
// decision) and TabHost (the path → component registry) in agreement. The job editor
// (/nomaflow/jobs/:id) is a page tab too (JOB_EDITOR_PATH below); run detail (/nomaflow/runs/:id — the list /nomaflow/runs
// is here) is its own ``nomaflow_run`` tab kind.
import { libertyPageOf } from '../services/libertyMenu'

// The Liberty Next workspace's pages (`/liberty/<page>`, services/libertyMenu.ts) are page tabs too.
export const PAGE_TAB_PATHS = [
  '/nomaflow',
  '/nomaflow/schedule',
  '/nomaflow/runs',
  '/reports',
  '/notifications',
  '/explorer',
  '/developer',
  '/assistant',
] as const

/** The Explorer opened on one model: ``/explorer/<app>/<model>`` (a menu link per model) — and, published in a
 *  menu, on one saved analysis (``…/a/<id>``) or dashboard (``…/d/<id>``). */
export const EXPLORER_MODEL_PATH = /^\/explorer\/([^/]+)\/([^/]+)(?:\/([ad])\/([^/]+))?$/

/** A page an application ships: ``/app/<app>/<page>`` (liberty/web/app_pages.py — the same names as its `ROUTE`). */
export const APP_PAGE_PATH = /^\/app\/([a-z0-9][a-z0-9_]*)\/([a-z0-9][a-z0-9_]*)$/
/** An application's page with the values its link carries (``?doc=9012&dct=II``): a tab's target. */
const APP_PAGE_TARGET = /^\/app\/([a-z0-9][a-z0-9_]*)\/([a-z0-9][a-z0-9_]*)(?:\?(.*))?$/

/** An application's cutover plans: ``/cutover/<app>`` (liberty/web/cutover.py). */
export const CUTOVER_PATH = /^\/cutover\/([a-z0-9][a-z0-9_]*)$/

/** The application of a cutover path, else null. */
export function cutoverAppOf(pathname: string): string | null {
  const m = CUTOVER_PATH.exec(pathname)
  return m ? m[1] : null
}

/** An application's page on Liberty Next → Applications: ``/liberty/applications/<app>`` (one tab per application). */
export const APPLICATION_PATH = /^\/liberty\/applications\/([a-z0-9][a-z0-9_]*)$/

/** The application of an application's page path, else null. */
export function applicationPageOf(pathname: string): string | null {
  const m = APPLICATION_PATH.exec(pathname)
  return m ? m[1] : null
}

/** A page of several screens as tabs: ``/screens/<app>/<entry>`` (a menu entry naming its ``screens``). */
export const SCREENS_PATH = /^\/screens\/([a-z0-9][a-z0-9_]*)\/([A-Za-z0-9_.-]+)$/

/** The application and the menu entry of a page of screens as tabs, else null. */
export function screensPageOf(pathname: string): { app: string; entry: string } | null {
  const m = SCREENS_PATH.exec(pathname)
  return m ? { app: m[1], entry: m[2] } : null
}

/** The job editor: ``/nomaflow/jobs/<id>`` — or ``/nomaflow/jobs/new`` for a job being created. A tab of its own,
 *  so its unsaved edits are kept when the user goes elsewhere, like every other editor's. */
export const JOB_EDITOR_PATH = /^\/nomaflow\/jobs\/([^/]+)$/

/** The job a path edits: its id, ``''`` for a new job; null when the path is not the editor's. */
export function jobEditorOf(pathname: string): string | null {
  const m = JOB_EDITOR_PATH.exec(pathname)
  if (!m) return null
  try { return m[1] === 'new' ? '' : decodeURIComponent(m[1]) } catch { return m[1] }
}

export function isPageTabPath(pathname: string): boolean {
  return (PAGE_TAB_PATHS as readonly string[]).includes(pathname) || EXPLORER_MODEL_PATH.test(pathname) || APP_PAGE_PATH.test(pathname) || CUTOVER_PATH.test(pathname) || SCREENS_PATH.test(pathname) || JOB_EDITOR_PATH.test(pathname) || APPLICATION_PATH.test(pathname) || libertyPageOf(pathname) !== null
}

/** The ``{app, page, params}`` of an application's page — its path, or a tab's target with the values its link
 *  carries (``/app/nomaubl/invoice?doc=9012``: ``params = {doc: '9012'}``) — else null. */
export function appPageOf(target: string): { app: string; page: string; params: Record<string, string> } | null {
  const m = APP_PAGE_TARGET.exec(target)
  return m ? { app: m[1], page: m[2], params: Object.fromEntries(new URLSearchParams(m[3] ?? '')) } : null
}

/** A tab's target for a page at *pathname* opened with *search*: an application's page keeps the values of its link
 *  (one tab per invoice, per object…); any other page is its path alone. */
export function pageTabTarget(pathname: string, search: string): string {
  return APP_PAGE_PATH.test(pathname) && search && search !== '?' ? `${pathname}${search.startsWith('?') ? search : `?${search}`}` : pathname
}

/** The title of an application's page tab opened on values (no menu entry names it): the values, in order. */
export function appPageTitle(target: string): string | null {
  const values = Object.values(appPageOf(target)?.params ?? {}).filter((v) => v !== '')
  return values.length ? values.join(' · ') : null
}

/** The function a page asks for, as the server names it: ``module:function`` is the application's own
 *  (``<app>.module:function``); a reference that already names its package (a dot before the colon) is kept. */
export function callableRef(app: string, fn: string): string {
  const [mod = '', name = ''] = fn.split(':')
  return mod.includes('.') ? `${mod}:${name}` : `${app}.${mod}:${name}`
}

/** The ``{app, model}`` of an Explorer model path — with the saved ``analysis`` or ``dashboard`` it opens on —
 *  else null. */
export function explorerModelOf(pathname: string): { app: string; model: string; analysis?: string; dashboard?: string } | null {
  const m = EXPLORER_MODEL_PATH.exec(pathname)
  if (!m) return null
  const on = m[3] ? { [m[3] === 'a' ? 'analysis' : 'dashboard']: decodeURIComponent(m[4]) } : {}
  return { app: decodeURIComponent(m[1]), model: decodeURIComponent(m[2]), ...on }
}
