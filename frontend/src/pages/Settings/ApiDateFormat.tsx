// How an API connector writes the dates it sends (the Connection tab): its "Date format", or — left blank — the
// function that asks the server (`date_format_from`), with what it detects said under the blank field
// ("detected: MM/dd/yyyy", POST /admin/config/api/date-format on the saved connector). Blank and no function:
// said too — a date is then sent as given, which a server reading its own format (a JD Edwards form) refuses.
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { RefreshCw } from 'lucide-react'
import { api, ApiError } from '../../api/client'
import { CallableSelect, Input, Row } from '../../common'
import { colors } from '../../theme'
import { FieldRow, Hint } from './apiEditorAtoms'

type Detected = { detected?: string | null; problem?: string | null; from?: string | null }

export function ApiDateFormat({ connectorName, dateFormat, dateFormatFrom, onChange }: {
  connectorName: string
  dateFormat?: string | null
  dateFormatFrom?: string | null
  onChange: (p: { date_format?: string; date_format_from?: string }) => void
}) {
  const { t } = useTranslation()
  const blank = !(dateFormat ?? '').trim()
  const from = (dateFormatFrom ?? '').trim()
  const [state, setState] = useState<{ busy: boolean; answer: Detected | null; error: string | null }>({ busy: false, answer: null, error: null })

  const ask = async (refresh: boolean): Promise<void> => {
    setState({ busy: true, answer: null, error: null })
    try {
      const answer = await api.post<Detected>('/admin/config/api/date-format', { connector: connectorName, refresh })
      setState({ busy: false, answer, error: null })
    } catch (e) {
      setState({ busy: false, answer: null, error: e instanceof ApiError ? e.message : String(e) })
    }
  }
  // asked when the field is blank and a function detects it (the saved connector's: kept on the server once asked)
  useEffect(() => {
    if (!blank || !from || !connectorName) return
    void ask(false)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [blank, from, connectorName])

  // the saved function may differ from the one being edited: what the server answered is for the saved one
  const answered = state.answer && (state.answer.from ?? '') === from ? state.answer : null
  let note: string
  if (!blank) note = t('settings.api.connection.dateFormatHint')
  else if (!from) note = t('settings.api.connection.dateAsGiven')
  else if (state.busy) note = t('settings.api.connection.dateDetecting')
  else if (state.error) note = t('settings.api.connection.dateNotDetected', { p: state.error })
  else if (answered?.detected) note = t('settings.api.connection.dateDetected', { f: answered.detected })
  else if (answered) note = t('settings.api.connection.dateNotDetected', { p: answered.problem ?? '—' })
  else note = t('settings.api.connection.dateSaveFirst')
  const warn = blank && (!from || !!state.error || (answered != null && !answered.detected))

  return (
    <>
      <FieldRow>
        <label>{t('settings.api.connection.dateFormat')}</label>
        <div data-api-date-format>
          <Input
            value={dateFormat ?? ''}
            placeholder={answered?.detected ?? 'MM/dd/yyyy'}
            title={t('settings.api.connection.dateFormatHint')}
            onChange={(e) => onChange({ date_format: e.target.value.trim() ? e.target.value : undefined })}
          />
          <Row gap={6} wrap={false}>
            <Hint data-api-date-detected style={warn ? { color: colors.orange.main } : undefined}>{note}</Hint>
            {blank && from && !state.busy && (
              <RefreshCw size={12} role="button" style={{ color: colors.text.muted, cursor: 'pointer', flexShrink: 0 }}
                onClick={() => void ask(true)}><title>{t('settings.api.connection.dateDetectAgain')}</title></RefreshCw>
            )}
          </Row>
        </div>
      </FieldRow>
      <FieldRow>
        <label>{t('settings.api.connection.dateFormatFrom')}</label>
        <div data-api-date-format-from>
          <CallableSelect clearable
            value={dateFormatFrom ?? ''}
            onChange={(v) => onChange({ date_format_from: v || undefined })}
            placeholder={t('settings.api.connection.dateFormatFromNone')}
          />
          <Hint>{t('settings.api.connection.dateFormatFromHint')}</Hint>
        </div>
      </FieldRow>
    </>
  )
}
