// Dashboard card editor → what a card does on what it counts: a stat card's `actions` (buttons under the figure) or a
// list card's `row_actions` (each line's menu). The screens' actions, edited as in the screen designer — the same list
// (ActionTreeView) and the same editor of one action (ActionEditorModal), with the card's connector and the columns of
// its query (its preview's) as what a step may bind. The action types come from the screens' schema ($defs).
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../../api/client'
import { Field, type JsonSchema } from '../../common'
import ActionTreeView from './ActionTreeView'
import ActionEditorModal from './ActionEditorModal'
import type { ActionPath } from './actionPath'

type RowDict = Record<string, unknown>

/** The screens' schema definitions (the action types), read once for every card editor opened. */
let defsOnce: Promise<Record<string, JsonSchema>> | null = null
function screenDefs(): Promise<Record<string, JsonSchema>> {
  defsOnce ??= api.get<{ screens: JsonSchema }>('/admin/config/schema')
    .then((r) => ((r.screens?.$defs ?? {}) as Record<string, JsonSchema>))
    .catch((e) => { defsOnce = null; throw e })
  return defsOnce
}

export default function CardActions({ label, hint, actions, onChange, connector, columns }: {
  label: string
  hint: string
  actions: RowDict[]
  onChange: (next: RowDict[]) => void
  /** the card's connector: the actions' default one */
  connector: string
  /** the columns of the card's query (a step binds them: the card's row is its context) */
  columns: string[]
}) {
  const { t } = useTranslation()
  const [defs, setDefs] = useState<Record<string, JsonSchema> | null>(null)
  const [path, setPath] = useState<ActionPath | null>(null)
  useEffect(() => { let live = true; screenDefs().then((d) => { if (live) setDefs(d) }).catch(() => { if (live) setDefs({}) }); return () => { live = false } }, [])
  if (!defs) return null
  const readColumns = columns.map((name) => ({ name }))
  return (
    <Field label={label}>
      <ActionTreeView actions={actions} onChange={onChange} path={null} onPathChange={(p) => p && p.length > 0 && setPath(p)}
        selectedPath={path} defs={defs} effectiveConnector={connector} onEditQuery={() => undefined}
        rootLabel={label} hint={hint} emptyMessage={t('settings.dash.actionsNone')} screenReadColumns={readColumns} showBreadcrumb={false} />
      {path && (
        <ActionEditorModal actions={actions} onChange={onChange} path={path} onPathChange={(p) => setPath(p && p.length > 0 ? p : null)}
          defs={defs} effectiveConnector={connector} onEditQuery={() => undefined} rootLabel={label} screenReadColumns={readColumns}
          onClose={() => setPath(null)} />
      )}
    </Field>
  )
}
