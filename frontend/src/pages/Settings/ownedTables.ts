// The tables an application owns on a connector's database: its models (plugins/<app>/db), read by the server
// (GET /admin/config/tables/owned — liberty/app_schemas.py). Shown read-only in a table's Structure stage: the
// application's upgrade changes them. Fetched once per connector for the page's life.
import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { ColumnDef, TableStructure } from '../../services/tableStructure'

/** A model's table: its columns also say their type as the model writes it (JSONB, ARRAY…). */
export type ModelTable = Omit<TableStructure, 'columns'> & { columns: (ColumnDef & { model_type?: string })[] }
export interface OwnedTables { app: string | null; tables: Record<string, ModelTable> }

const cache = new Map<string, Promise<OwnedTables>>()

export function useOwnedTables(connector: string): OwnedTables | null {
  const [owned, setOwned] = useState<OwnedTables | null>(null)
  useEffect(() => {
    if (!connector) return
    let live = true
    if (!cache.has(connector)) {
      const p = api.get<OwnedTables>(`/admin/config/tables/owned?connector=${encodeURIComponent(connector)}`)
      p.catch(() => cache.delete(connector))
      cache.set(connector, p)
    }
    cache.get(connector)!.then((r) => { if (live) setOwned(r) }).catch(() => { if (live) setOwned({ app: null, tables: {} }) })
    return () => { live = false }
  }, [connector])
  return owned
}
