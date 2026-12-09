// How an API connector writes the dates it sends: its `date_format`, else the format its `date_format_from`
// function detects, else as given (the ISO date a date field and the assistant give — which a server reading
// its own format only, a JD Edwards form, refuses). The editor warns on an endpoint in that last case, as the
// integrity check does (liberty/web/integrity.py `_check_api_dates`). No React here.

type DatedParam = { name: string; type?: 'text' | 'date' | 'rows' | null }

/** The names of the endpoint's variables of type date. */
export function datedParams(params: readonly DatedParam[] | null | undefined): string[] {
  return (params ?? []).filter((p) => p.type === 'date' && p.name).map((p) => p.name)
}

/** Whether the connector says how its server reads a date: a format written, or a function asking it. */
export function datesKnown(connector: { date_format?: string | null; date_format_from?: string | null } | null | undefined): boolean {
  return !!(connector?.date_format?.trim() || connector?.date_format_from?.trim())
}

/** The endpoint's date variables sent as given (the connector neither writes nor detects a format): the ones to warn
 *  about — empty when there is nothing to say. */
export function datesSentAsGiven(
  connector: { date_format?: string | null; date_format_from?: string | null } | null | undefined,
  params: readonly DatedParam[] | null | undefined,
): string[] {
  return datesKnown(connector) ? [] : datedParams(params)
}
