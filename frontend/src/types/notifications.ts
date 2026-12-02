// Wire shapes of /api/notifications (liberty/web/notifications.py) and notifications.toml
// (liberty/notify/rules.py) as the Settings editor sees it.

export interface Notification {
  id: string
  username: string
  rule: string | null
  subject: string
  body: string | null
  /** A frontend route the row opens (e.g. /screen/nomajde/period_status), or null. */
  link: string | null
  payload: Record<string, unknown>
  created_at: string | null
  read: boolean
  read_at: string | null
}

export type NotificationChannel = 'portal' | 'email' | 'action'
export type ScreenEvent = 'insert' | 'update' | 'delete'
export type JobEvent = 'failure' | 'succeeded' | 'canceled' | 'missed' | 'long_run' | 'late'

export interface RuleWhen { field: string; value: string | string[] }

export type RuleTrigger =
  | { kind: 'screen'; app: string; screen: string; events?: ScreenEvent[]; when?: RuleWhen[] }
  | { kind: 'job'; events?: JobEvent[]; jobs?: string[]; long_run_minutes?: number | null }
  | { kind: 'action' }

export interface RuleActionTarget {
  connector: string
  query?: string | null
  endpoint?: string | null
  params?: Record<string, unknown>
}

export interface NotificationRule {
  label?: string | null
  enabled?: boolean
  trigger: RuleTrigger
  channels?: NotificationChannel[]
  recipients?: string[]
  subject: string
  body?: string | null
  link?: string | null
  action?: RuleActionTarget | null
  override?: boolean
}

export interface DispatchReportWire {
  portal_users: string[]
  emails: string[]
  action_ran: boolean
  errors: Record<string, string>
}

/** `[sources.<app>]` of notifications.toml: an application whose own notices the bell lists beside Liberty's. */
export interface NoticeSourceConfig {
  label?: string | null
  /** the label per language */
  l?: Record<string, string>
  enabled?: boolean
  /** `module:function` listing the user's notices (limit, before, lang) */
  list: string
  read?: string | null
  read_all?: string | null
  /** the route of the application's own inbox */
  inbox?: string | null
  override?: boolean
}

/** One source the bell may read (GET /api/notifications/sources). */
export interface NoticeSource {
  app: string
  label: string
  inbox: string | null
  /** whether one notice / every notice can be marked read */
  read: boolean
  read_all: boolean
}

/** One notice of an application (GET /api/notifications/sources/{app}). */
export interface SourceNotice {
  id: string
  subject: string
  body: string
  /** ISO 8601 */
  at: string
  read: boolean
  link: string | null
  meta: string[]
  failed: number
  ran: number
}

export interface SourceAnswer {
  app: string
  items: SourceNotice[]
  unread: number
  next_before: string
}
