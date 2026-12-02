// New application → 1 · Application: its id (what its connector, its menu and its permissions are named by) and its name,
// in the configuration's language and the others. The id follows the name until it is typed.
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { FieldGrid, GridField, Input, LocalizedTexts } from '../../../common'
import { slugName, withAppId } from '../../../services/newApplication'
import type { DraftProblem, KnownNames, NewAppDraft } from '../../../types/newApplication'
import { fonts } from '../../../theme'
import { problemText } from './problems'

export default function ApplicationStage({ draft, update, problems }: {
  draft: NewAppDraft; update: (fn: (d: NewAppDraft) => NewAppDraft) => void; known: KnownNames; problems: DraftProblem[]
}) {
  const { t } = useTranslation()
  const [idTyped, setIdTyped] = useState(!!draft.app)
  const idProblem = problems.find((p) => p.stage === 'application' && p.key !== 'newApp.problem.noName')
  return (
    <>
      <FieldGrid>
        <GridField label={t('newApp.app.name')}>
          <Input value={draft.label} data-new-app-label placeholder={t('newApp.app.namePlaceholder')}
            onChange={(e) => { const label = e.target.value; update((d) => ({ ...(idTyped ? d : withAppId(d, slugName(label, ''))), label })) }} />
        </GridField>
        <GridField label={t('newApp.app.id')} help={draft.app && idProblem ? problemText(t, idProblem) : t('newApp.app.idHelp')}>
          <Input value={draft.app} style={{ fontFamily: fonts.mono }} data-new-app-id
            onChange={(e) => { setIdTyped(true); const id = e.target.value.toLowerCase(); update((d) => withAppId(d, id)) }} />
        </GridField>
      </FieldGrid>
      <LocalizedTexts value={draft.l} onChange={(l) => update((d) => ({ ...d, l }))} fields={[{ key: 'label', label: t('newApp.app.name'), base: draft.label }]} />
    </>
  )
}
