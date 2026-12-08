// Shared modal that opens a single query's editor from anywhere a query dropdown is rendered.
// Every place we ask the operator to *pick* a query (Screen Editor's read/update/insert/delete,
// the action `run_query` / `navigate` target, Menu item targets, Dictionary's Lookup / Sequence
// query field) used to leave the operator stuck if they
// realised the query needed tweaking — they had to leave the page, go to Liberty Next → Build → Connectors,
// find the connector + query, edit it, come back. This modal lets them edit the query in place.
//
// The modal:
//   1. Fetches ``/admin/config/connectors/parsed`` + ``/admin/config/schema``
//   2. Finds the matching query in the named connector
//   3. Renders the QueryDef SchemaForm (name / sql / writable / params / label / description)
//   4. On Save → PUT the whole connectors back + /admin/reload, then closes
//   5. On Cancel → discards local changes, closes
//
// NOT re-exported from common/index.ts — direct import keeps it in the Settings chunk.
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import {
  Banner, Centered, Mono, SchemaForm, SqlConnectorContext, useModals, type JsonSchema,
} from '../../common'
import { EditorModalShell } from '../../common/EditorModalShell'
import type { ConfigSchemas, ConnectorsDoc } from '../../types/config'
import { flattenConnectorSections } from './connectorTables'
import { colors, fontSize } from '../../theme'
import { useDirtyGuard } from '../../tabs/dirtyGuard'

export interface EditQueryModalProps {
  connector: string
  queryName: string
  onClose: () => void
  /** Fired after a successful Save + reload — gives the caller a chance to refresh its own
   *  state (e.g. re-fetch its config doc so any rename of the query propagates).
   *  Optional — when omitted the modal just closes after Save. */
  onSaved?: () => void
  /** Optional seed for CREATE mode — when supplied + ``queryName`` doesn't yet exist on
   *  the connector, the modal initialises the form from this dict (plus ``name = queryName``)
   *  and Save APPENDS the new query to the connector. Used by the Add / Clone query buttons:
   *
   *    Add   → ``seed = {type: 'custom', sql: ''}``
   *    Clone → ``seed = deepCopy(<existing query>)``
   *
   *  Omitted → the modal stays in EDIT mode (current behaviour: load the existing query
   *  matching ``queryName`` and surface a "not found" banner if there's no match). */
  seed?: Record<string, unknown>
  /** When true, render ONLY the ``sql`` field (the shared SqlEditor + Build-a-SELECT wizard) instead
   *  of the whole QueryDef form. Used by the Dictionary's Lookup / Sequence query editor, where the
   *  label / params already live on the dictionary record — the operator only needs the SQL. The
   *  query's other fields (name, params, …) are preserved untouched across the save. */
  sqlOnly?: boolean
}

type Connectors = ConnectorsDoc['connectors']
type Query = Record<string, unknown>

export function EditQueryModal({ connector, queryName, onClose, onSaved, seed, sqlOnly }: EditQueryModalProps) {
  const { t } = useTranslation()
  const modals = useModals()
  const [conns, setConns] = useState<Connectors | null>(null)
  const [queryDefSchema, setQueryDefSchema] = useState<JsonSchema | null>(null)
  const [allDefs, setAllDefs] = useState<Record<string, JsonSchema>>({})
  const [originalJson, setOriginalJson] = useState<string>('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let cancelled = false
    setError(null)
    Promise.all([
      api.get<ConfigSchemas>('/admin/config/schema'),
      api.get<ConnectorsDoc>('/admin/config/connectors/parsed'),
    ])
      .then(([s, d]) => {
        if (cancelled) return
        const sqlSchema = s.sql as JsonSchema | undefined
        const defs = (sqlSchema?.$defs ?? {}) as Record<string, JsonSchema>
        setQueryDefSchema((defs.QueryDef ?? null) as JsonSchema | null)
        setAllDefs(defs)
        // Flatten the sectioned connector shape into the flat `queries[]` the modal edits; the
        // PUT on save re-buckets it server-side (same contract as ConnectorsBuilder).
        const flatConns = flattenConnectorSections(d.connectors)
        let nextConns = flatConns
        // CREATE mode: seed provided + queryName isn't yet on the connector. Append a
        // fresh query entry built from ``seed`` so the SchemaForm renders against it; the
        // form's name field is editable so the operator can still rename before saving.
        const cur = (nextConns ?? {})[connector] ?? {}
        const arr = (Array.isArray(cur.queries) ? cur.queries : []) as Query[]
        const exists = arr.some((q) => q && q.name === queryName)
        if (seed && !exists) {
          const fresh = { ...seed, name: queryName }
          nextConns = { ...nextConns, [connector]: { ...cur, queries: [...arr, fresh] } }
        }
        setConns(nextConns)
        // Originals snapshot reflects the flattened on-disk state — when seeding a new query,
        // the dirty flag starts true (the seed itself is an unsaved insertion), so the Save
        // button is immediately active.
        setOriginalJson(JSON.stringify(flatConns))
      })
      .catch((e) => {
        if (cancelled) return
        setError(e instanceof ApiError ? e.message : String(e))
      })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- loaded once, with the query the dialog was opened on
  }, [])

  // The matching query (case-sensitive — Connector queries are dict-keyed by exact name).
  // ``null`` when the query has been renamed since the modal opened (rare); ``undefined`` while
  // we're still loading.
  const conn = conns ? conns[connector] : undefined
  const queries = (conn && Array.isArray(conn.queries) ? conn.queries : []) as Query[]
  const queryIdx = queries.findIndex((q) => q && q.name === queryName)
  const query = queryIdx >= 0 ? queries[queryIdx] : null

  const dirty = conns != null && JSON.stringify(conns) !== originalJson
  useDirtyGuard(dirty)          // the shell asks before a closed tab or a reload loses these edits

  // SQL-only mode reduces the QueryDef schema to just its ``sql`` property, so the SchemaForm renders
  // only the editor (+ wizard). ``set('sql', …)`` spreads ``{...value}`` so the query's other fields
  // (name, params, label, …) ride along untouched.
  const formSchema = sqlOnly && queryDefSchema
    ? ({ type: 'object', properties: { sql: (queryDefSchema.properties ?? {}).sql }, required: ['sql'] } as JsonSchema)
    : queryDefSchema

  const updateQuery = (next: Query) => {
    if (!conns) return
    const cur = conns[connector] ?? {}
    const arr = Array.isArray(cur.queries) ? (cur.queries as Query[]).slice() : []
    // Find the row we're editing. queryIdx (computed above) is the position when the
    // form first loaded; if the operator renamed the query, the name has drifted from
    // the original. Trust the index — the index is stable across renames within this
    // modal session because the array isn't reordered.
    if (queryIdx < 0) return
    arr[queryIdx] = next
    setConns({ ...conns, [connector]: { ...cur, queries: arr } })
  }

  const cancel = async () => {
    if (dirty) {
      const choice = await modals.choose({
        title: t('settings.editQuery.unsavedTitle'),
        message: t('settings.editQuery.unsavedMsg'),
        options: [
          { value: 'discard', label: t('settings.screens.designer.discard'), variant: 'danger' },
          { value: 'keep', label: t('settings.screens.designer.keepEditing'), variant: 'ghost', autoFocus: true },
        ],
        cancelValue: 'keep',
      })
      if (choice !== 'discard') return
    }
    onClose()
  }

  // Escape is handled by EditorModalShell (→ onClose → ``cancel`` → the dirty prompt).

  const save = async () => {
    if (!conns) return
    setBusy(true); setError(null)
    try {
      await api.put<{ saved: boolean }>('/admin/config/connectors/parsed', { connectors: conns })
      await api.post<{ connectors: string[] }>('/admin/reload')
      onSaved?.()
      onClose()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally { setBusy(false) }
  }

  // z-index 900 — this modal is frequently opened from INSIDE another modal (Screen Designer, the
  // shared-action designer, the screen's raised Action editor at 800), so it must sit above them
  // while staying below SearchSelect dropdowns (1000) and the global confirm overlay (2000).
  return (
    <EditorModalShell
      title={(
        <>
          {seed ? t('settings.editQuery.titleNew') : t('settings.editQuery.title')} ·{' '}
          <Mono style={{ display: 'inline', color: colors.text.muted, fontSize: fontSize.sm, fontWeight: 400 }}>
            {connector}.{queryName}
          </Mono>
        </>
      )}
      onClose={() => void cancel()}
      onSave={() => void save()}
      dirty={dirty}
      saveDisabled={!dirty || !query}
      busy={busy}
      overlayZIndex={900}
      frameStyle={{ width: 'min(820px, 95vw)', height: sqlOnly ? 'min(560px, 85vh)' : 'min(720px, 90vh)' }}
    >
      {error && <Banner $tone="error">{error}</Banner>}
      {conns == null || queryDefSchema == null || formSchema == null ? (
        <Centered />
      ) : query == null ? (
        <Banner $tone="info">
          {t('settings.editQuery.notFound', { q: queryName, c: connector })}
        </Banner>
      ) : (
        <SqlConnectorContext.Provider value={connector}>
          <SchemaForm schema={formSchema} defs={allDefs} value={query} onChange={(v: Query) => updateQuery(v)} />
        </SqlConnectorContext.Provider>
      )}
    </EditorModalShell>
  )
}
