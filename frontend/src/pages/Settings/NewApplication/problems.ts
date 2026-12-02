// New application: a problem of the draft (services/newApplication.ts draftProblems), said in the page's language.
import type { DraftProblem } from '../../../types/newApplication'

type T = (key: string, opts?: Record<string, unknown>) => string

export const problemText = (t: T, p: Pick<DraftProblem, 'key' | 'values'>): string => t(p.key, p.values ?? {})
