// The config dashboards' plain logic: the export (what the page shows, as a file).
import type { DateRange } from './period'
import { postDownload } from './download'

export interface DashboardExportBody {
  format: 'xlsx' | 'pdf'
  /** The filter bar's picks by filter id (blank = all). */
  filters?: Record<string, string>
  /** The period control, when the dashboard has one (an empty range = all dates). */
  period?: { from?: string; to?: string; basis?: string }
}

export function exportPeriod(range: DateRange, basis: string): DashboardExportBody['period'] {
  return { ...(range.dateFrom ? { from: range.dateFrom } : {}), ...(range.dateTo ? { to: range.dateTo } : {}), ...(basis ? { basis } : {}) }
}

/** Download a dashboard as xlsx or pdf, run server-side with the same filters and period. */
export function downloadDashboardExport(dashboardId: string, body: DashboardExportBody): Promise<void> {
  return postDownload(`/api/dashboards/${encodeURIComponent(dashboardId)}/export`, body, `dashboard.${body.format}`)
}

/** A dashboard filter's fixed choices written as lines — `value = label` — for its editor. */
export function choicesText(choices: { value: string; label: string }[] | undefined): string {
  return (choices ?? []).map((c) => (c.label && c.label !== c.value ? `${c.value} = ${c.label}` : c.value)).join('\n')
}

/** The `value = label` lines of a filter's editor as its choices (a line without `=` is its own label), blanks left out. */
export function parseChoices(text: string): { value: string; label: string }[] {
  return text.split('\n').map((l) => l.trim()).filter(Boolean).map((l) => {
    const at = l.indexOf('=')
    const value = (at > 0 ? l.slice(0, at) : l).trim()
    const label = (at > 0 ? l.slice(at + 1) : '').trim()
    return { value, label: label || value }
  }).filter((c) => c.value)
}
