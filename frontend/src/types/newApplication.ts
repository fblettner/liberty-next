// Liberty → New application: what the page holds while an application is described, stage by stage
// (pages/Settings/NewApplication, logic in services/newApplication.ts).
import type { ColumnType } from '../services/tableStructure'
import type { Localized } from '../services/localized'

/** Where the application's data lives: a new PostgreSQL database, a pool that exists, a new pool on another database. */
export type DatabaseMode = 'new' | 'existing' | 'other'
/** How a table was started: typed, from a file's header, read from the database (kept as it is: never created). */
export type TableSource = 'new' | 'file' | 'database'

/** A column's list: the rows of another table of the application, or fixed values. */
export type ColumnLookup = { kind: 'table'; table: string } | { kind: 'values'; values: string[] }

export interface AppColumn {
  name: string
  label: string
  /** the label in the other languages: `{ fr: 'Commande' }` */
  l: Record<string, string>
  type: ColumnType
  size?: number | null
  precision?: number | null
  scale?: number | null
  key?: boolean
  required?: boolean
  lookup?: ColumnLookup | null
}

export interface AppTable {
  /** the page's own key for the table (its name may still be typed) */
  id: string
  name: string
  label: string
  l: Record<string, string>
  source: TableSource
  /** read from the database: the schema it is in (none: the connection's own) */
  schema?: string | null
  /** from a file: the file's name, and whether its rows are loaded once the table is made */
  fileName?: string
  loadRows?: boolean
  columns: AppColumn[]
}

export interface AppDatabase {
  mode: DatabaseMode
  /** new database / a missing one created: the PostgreSQL pool it is created through */
  adminPool: string
  database: string
  owner: string
  password: string
  reader: boolean
  readerName: string
  readerPassword: string
  /** a pool that exists: its name, and whether its database is created when missing (PostgreSQL) */
  pool: string
  createMissing: boolean
  /** another database: the new pool's name and settings (PoolConfig as the pool editor holds it) */
  poolName: string
  poolConfig: Record<string, unknown>
}

export interface AppMenuFolder { id: string; label: string; l: Record<string, string> }

export interface AppMenuPlan {
  /** the screens' tables, in the menu's order (table ids) */
  order: string[]
  folders: AppMenuFolder[]
  /** table id → the folder its entry goes in (none: at the top) */
  folderOf: Record<string, string>
}

export interface NewAppDraft {
  app: string
  label: string
  /** the name in the other languages, as common/LocalizedTexts holds it (`{ fr: { label } }`) */
  l?: Localized
  database: AppDatabase
  tables: AppTable[]
  /** table id → a screen is made for it */
  screens: Record<string, boolean>
  menu: AppMenuPlan
}

/** What the server already holds, for the names a new application must not take. */
export interface KnownNames {
  connectors: string[]
  menus: string[]
  pools: string[]
  /** the PostgreSQL pools a database can be created through */
  postgres: string[]
}

export type StageId = 'application' | 'database' | 'tables' | 'screens' | 'menu' | 'create'

/** A problem that stops Create — a translation key with its values, and the stage it is in. */
export interface DraftProblem { stage: StageId; key: string; values?: Record<string, string | number> }

export type StepKind = 'database' | 'poolDatabase' | 'base' | 'table' | 'load' | 'scaffold'

/** One call the Create stage makes, in order. */
export interface PlanStep {
  id: string
  kind: StepKind
  /** what the step does, said: a translation key with its values */
  text: { key: string; values?: Record<string, string | number> }
  /** the table it is about (table, load, scaffold) */
  table?: string
}

export type StepState = 'waiting' | 'running' | 'done' | 'failed'
