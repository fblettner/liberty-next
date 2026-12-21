// nomaflow Job editor (NOMAFLOW-UI.md §3.2). Increment 3: the job-level panel —
// id / description / schedule / timezone / enabled / tags / retry / alerts — plus the
// step list shown read-only. Increment 4 makes the steps editable.
//
// The whole jobs.toml is rewritten on save (PUT /admin/config/jobs/parsed replaces the
// [[jobs]] array), so the editor loads the full job list, edits one entry, and writes
// the merged list back — then POST /admin/jobs/reload to apply.
import { useCallback, useContext, useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate, useParams } from 'react-router-dom'
import styled from '@emotion/styled'
import { useTranslation } from 'react-i18next'
import { ArrowLeft, Save, Workflow, Layers, X, Plus, Check, CalendarClock, ShieldCheck } from 'lucide-react'
import { api, ApiError } from '../../api/client'
import {
  PageLayout, Button, Banner, Centered, Card, Input, Checkbox,
  LocalizedTexts, RecipientsField, SaveProblems, SearchSelect, SpinnerRing, Stack, TimezoneSelect, useModals, type SearchSelectOption,
} from '../../common'
import { failureOf, targetOf, type SaveFailure, type SaveProblem } from '../../services/saveProblems'
import { checkJob, type JobIssue } from '../../services/jobChecks'
import { UserParamsEditor } from './UserParamsEditor'
import { categoryChoices, isKnownCategory } from '../../services/jobGroups'
import type { Localized } from '../../services/localized'
import { cleanUserParams, forEachCandidates } from '../../services/jobParams'
import { colors, fontSize, fonts, radius, shadow } from '../../theme'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import StepEditor from './StepEditor'
import { KeyValueEditor, JOB_PARAM_CATALOG } from './stepFields'
import ScheduleJobModal from './ScheduleJobModal'
import { environmentChoices } from '../../services/jobSchedules'
import { describeCron } from '../../services/cronText'
import { LOG_LEVELS, PresetEditor } from './PresetEditor'
import { RETRY_DEFAULTS, type JobConfig, type JobPreset, type JobsParsedResponse } from './types'
import { TabIdContext, useDirtyGuard } from '../../tabs/dirtyGuard'
import { useAuth } from '../../auth/AuthContext'
import { ApprovalTag, useApproveJob } from './Approval'
import { isAwaiting, type JobApprovalState } from '../../services/jobApproval'
import { useTabs } from '../../tabs/TabsContext'

const Section = styled(Card)`display: flex; flex-direction: column; gap: 12px;`
// one schedule of the job: its name, when and with what it runs, whether it is active — a click opens it
const ScheduleLine = styled.button`
  display: grid; grid-template-columns: minmax(160px, 1fr) minmax(0, 2fr) auto; align-items: center; gap: 12px; width: 100%;
  padding: 8px 10px; border: 1px solid ${colors.border}; border-radius: ${radius.sm}; background: ${colors.bg.input}; cursor: pointer;
  font-family: ${fonts.sans}; font-size: ${fontSize.sm}; text-align: left; color: ${colors.text.secondary};
  &:hover { border-color: ${colors.blue.border}; }
  & .n { color: ${colors.text.primary}; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .w { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .a { color: ${colors.green.main}; } & .a.off { color: ${colors.text.muted}; }
`
const SectionTitle = styled.div`
  display: flex; align-items: center; gap: 7px;
  font-weight: 600; color: ${colors.text.primary}; font-size: ${fontSize.md};
`
const Grid = styled.div`
  display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px;
`
const FieldWrap = styled.label<{ $full?: boolean }>`
  display: flex; flex-direction: column; gap: 4px;
  grid-column: ${({ $full }) => ($full ? '1 / -1' : 'auto')};
`
const FieldLabel = styled.span`font-size: ${fontSize.micro}; font-weight: 600; text-transform: uppercase; letter-spacing: 0.08em; color: ${colors.text.muted};`
const FieldHint = styled.span`font-size: ${fontSize.sm}; color: ${colors.text.muted};`
const Toolbar = styled.div`display: flex; align-items: center; gap: 8px; margin-bottom: 14px; flex-wrap: wrap;`
const Spacer = styled.div`flex: 1;`
const StatusText = styled.span<{ $tone: 'muted' | 'ok' }>`
  font-size: ${fontSize.sm};
  color: ${({ $tone }) => ($tone === 'ok' ? colors.green.main : colors.text.muted)};
`

// ── chip-based tag editor ────────────────────────────────────────────────────────
// Comma-separated text input was a usability problem: operators typo'd tags
// (``securty`` instead of ``security`` → ghost tag in the JobsList filter), and
// duplicating jobs accumulated tag noise nobody could clean up without TOML edits.
// This editor lists current tags as removable chips + autocompletes new entries
// from every tag already in use across jobs.toml, so the operator picks an
// existing one (no typo) or types a new one knowingly.
const TagsBox = styled.div`
  display: flex; flex-wrap: wrap; align-items: center; gap: 6px;
  min-height: 32px; padding: 4px 6px;
  border: 1px solid ${colors.border}; border-radius: ${radius.sm};
  background: ${colors.bg.input};
  position: relative;
`
const TagPill = styled.span`
  display: inline-flex; align-items: center; gap: 4px;
  height: 22px; padding: 0 4px 0 8px;
  border: 1px solid ${colors.blue.border}; border-radius: ${radius.sm};
  background: ${colors.blue.bg}; color: ${colors.blue.main};
  font-family: ${fonts.mono}; font-size: ${fontSize.sm};
`
const TagPillX = styled.button`
  background: transparent; border: none; padding: 2px; cursor: pointer;
  display: inline-flex; align-items: center; color: ${colors.blue.main};
  &:hover { color: ${colors.text.primary}; }
`
const TagInputBare = styled.input`
  flex: 1; min-width: 100px; border: none; background: transparent; outline: none;
  color: ${colors.text.primary}; font-size: ${fontSize.sm}; font-family: ${fonts.sans};
  &::placeholder { color: ${colors.text.muted}; }
`
// Portal-rendered to ``document.body`` with ``position: fixed`` so it escapes the
// JobEditor's ``<Card>`` stacking context (otherwise the next form Section painted
// over it). Chrome matches SearchSelect's Panel — same radius, shadow, scroll
// behaviour — so the dropdown reads as the same control type the operator sees
// everywhere else in Liberty (the standard Pick-A-Thing dropdown).
const SuggestionList = styled.div`
  position: fixed; z-index: 1000;
  display: flex; flex-direction: column;
  background: ${colors.bg.dropdown}; border: 1px solid ${colors.border};
  border-radius: ${radius.lg}; box-shadow: ${shadow.lg};
  overflow: hidden;
  max-height: 280px;
`
const SuggestionScroll = styled.div`
  flex: 1 1 auto; min-height: 0; overflow-y: auto; padding: 4px 0;
`
// Active state = the keyboard-highlighted row (arrow keys); the hover state is
// distinct and uses the framework's hover-subtle var (matches SearchSelect Item).
const SuggestionItem = styled.button<{ $highlighted?: boolean }>`
  display: flex; align-items: center; gap: 8px; width: 100%; padding: 7px 12px;
  border: none; text-align: left; cursor: pointer;
  background: ${({ $highlighted }) => ($highlighted ? colors.blue.bg : 'transparent')};
  color: ${({ $highlighted }) => ($highlighted ? colors.blue.main : colors.text.secondary)};
  font-family: ${fonts.mono}; font-size: ${fontSize.sm};
  & .check { color: ${colors.blue.main}; flex-shrink: 0; opacity: 0; }
  &[data-highlighted="true"] .check { opacity: 1; }
  &:hover { background: var(--hover-subtle); color: ${colors.text.primary}; }
`
// "Create new tag" row pinned to the bottom of the dropdown when the typed value
// doesn't match any existing tag. Same shape as SearchSelect.CreateRow — makes
// the "I'm adding a NEW tag" path discoverable instead of operators having to
// guess that Enter commits a typed value.
const SuggestionCreateRow = styled.button`
  display: flex; align-items: center; gap: 8px; width: 100%; padding: 8px 12px;
  border: none; border-top: 1px solid ${colors.border};
  background: transparent; cursor: pointer; text-align: left;
  color: ${colors.text.muted}; font-size: ${fontSize.sm}; font-family: ${fonts.sans};
  & .mono { font-family: ${fonts.mono}; color: ${colors.text.primary}; }
  &:hover { background: var(--hover-subtle); color: ${colors.text.primary}; }
`
const SuggestionEmpty = styled.div`
  padding: 10px 12px; color: ${colors.text.muted};
  font-size: ${fontSize.sm}; font-family: ${fonts.sans};
`

function TagsField(
  { value, allTags, onChange, placeholder }: {
    value: string[]
    allTags: string[]
    onChange: (next: string[]) => void
    placeholder?: string
  },
) {
  const { t } = useTranslation()
  const [typed, setTyped] = useState('')
  const [open, setOpen] = useState(false)
  const [highlight, setHighlight] = useState(0)
  // Anchor + computed coords for the portaled SuggestionList. ``boxRef`` is on the
  // TagsBox (the visible trigger surface); the panel renders at ``position: fixed``
  // anchored under it, recomputed on scroll/resize so it follows the trigger as
  // the operator scrolls the long JobEditor form.
  const boxRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const [panelPos, setPanelPos] = useState<{ top: number; left: number; width: number } | null>(null)
  useEffect(() => {
    if (!open) { setPanelPos(null); return }
    const compute = () => {
      const r = boxRef.current?.getBoundingClientRect()
      if (!r) return
      // Open below the box with a 4px gap. The box-shadow + max-height (220px in
      // the styled component) keep it visible even near the viewport edge.
      setPanelPos({ top: r.bottom + 4, left: r.left, width: r.width })
    }
    compute()
    window.addEventListener('resize', compute)
    // capture:true catches scroll on every ancestor (the JobEditor form is inside
    // a scrolling container) — bubbling scroll skips non-Window scrollers.
    window.addEventListener('scroll', compute, true)
    return () => {
      window.removeEventListener('resize', compute)
      window.removeEventListener('scroll', compute, true)
    }
  }, [open])

  // Suggestions = all tags NOT already on this job, filtered by what the operator
  // is typing (case-insensitive substring). Sorted alphabetically. Empty input +
  // empty allTags = no dropdown shown.
  const suggestions = useMemo(() => {
    const used = new Set(value.map((t) => t.toLowerCase()))
    const needle = typed.trim().toLowerCase()
    return allTags
      .filter((tg) => !used.has(tg.toLowerCase()))
      .filter((tg) => !needle || tg.toLowerCase().includes(needle))
      .sort((a, b) => a.localeCompare(b))
  }, [value, allTags, typed])

  const addTag = (raw: string) => {
    const tg = raw.trim()
    if (!tg) return
    if (value.some((t) => t.toLowerCase() === tg.toLowerCase())) return  // de-dup
    onChange([...value, tg])
    setTyped('')
    setHighlight(0)
  }
  const removeTag = (tg: string) => onChange(value.filter((t) => t !== tg))
  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault()
      // Picking a suggestion while the dropdown is open beats committing what's
      // typed — operator likely arrowed-down to a match.
      if (open && suggestions[highlight]) addTag(suggestions[highlight])
      else addTag(typed)
    } else if (e.key === 'Backspace' && typed === '' && value.length > 0) {
      // Empty input + Backspace = pop the last chip (familiar tag-editor pattern).
      removeTag(value[value.length - 1])
    } else if (e.key === 'ArrowDown' && open) {
      e.preventDefault()
      setHighlight((h) => Math.min(h + 1, suggestions.length - 1))
    } else if (e.key === 'ArrowUp' && open) {
      e.preventDefault()
      setHighlight((h) => Math.max(h - 1, 0))
    } else if (e.key === 'Escape') {
      setOpen(false)
    }
  }

  return (
    <TagsBox
      ref={boxRef}
      onClick={(e) => {
        // Click anywhere in the box (not on a chip's X) focuses the input — feels
        // like one continuous field, matching macOS Mail / GitHub label inputs.
        if (e.target === e.currentTarget) inputRef.current?.focus()
      }}
    >
      {value.map((tg) => (
        <TagPill key={tg}>
          {tg}
          <TagPillX type="button" onClick={() => removeTag(tg)} aria-label={`Remove ${tg}`}>
            <X size={11} />
          </TagPillX>
        </TagPill>
      ))}
      <TagInputBare
        ref={inputRef}
        value={typed}
        onChange={(e) => { setTyped(e.target.value); setOpen(true); setHighlight(0) }}
        onFocus={() => setOpen(true)}
        onBlur={() => {
          // Slight delay so a click on a suggestion fires before we hide the list.
          setTimeout(() => setOpen(false), 120)
        }}
        onKeyDown={onKeyDown}
        placeholder={value.length === 0 ? placeholder : ''}
      />
      {open && panelPos && (() => {
        // Build the panel content: suggestions (if any), then a "create new tag"
        // row when the typed value isn't already in the suggestions or the
        // already-applied tags. Don't show the panel at all when there's nothing
        // useful to display (no suggestions + no typed value).
        const typedTrimmed = typed.trim()
        const alreadyApplied = value.some((t) => t.toLowerCase() === typedTrimmed.toLowerCase())
        const exactMatch = suggestions.some((tg) => tg.toLowerCase() === typedTrimmed.toLowerCase())
        const showCreate = !!typedTrimmed && !alreadyApplied && !exactMatch
        if (suggestions.length === 0 && !showCreate && !typedTrimmed) return null
        return createPortal(
          <SuggestionList
            style={{ top: panelPos.top, left: panelPos.left, minWidth: panelPos.width }}
          >
            <SuggestionScroll>
              {suggestions.length > 0 ? (
                suggestions.map((tg, i) => (
                  <SuggestionItem
                    key={tg}
                    type="button"
                    $highlighted={i === highlight}
                    data-highlighted={i === highlight}
                    onMouseDown={(e) => { e.preventDefault(); addTag(tg) }}
                    onMouseEnter={() => setHighlight(i)}
                  >
                    <Check size={12} className="check" />
                    <span>{tg}</span>
                  </SuggestionItem>
                ))
              ) : !showCreate ? (
                <SuggestionEmpty>{t('nomaflow.editor.tagsNoMatch')}</SuggestionEmpty>
              ) : null}
            </SuggestionScroll>
            {showCreate && (
              <SuggestionCreateRow
                type="button"
                onMouseDown={(e) => { e.preventDefault(); addTag(typedTrimmed) }}
              >
                <Plus size={13} />
                {t('nomaflow.editor.tagsCreate')}
                <span className="mono">{typedTrimmed}</span>
              </SuggestionCreateRow>
            )}
          </SuggestionList>,
          document.body,
        )
      })()}
    </TagsBox>
  )
}

const blankJob = (): JobConfig => ({ id: '', description: '', schedules: [], tags: [], steps: [] })

/** The job editor — a tab of its own (one per job edited): *jobId* is the job, ``''`` a new one. Outside the
 *  tab host (a direct route) the id comes from the address, as before. */
export default function JobEditor({ jobId }: { jobId?: string } = {}) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const modals = useModals()
  const { connectors } = useWorkspace()      // for the step forms' connector dropdowns
  const routed = useParams().id              // undefined on /nomaflow/jobs/new
  const id = jobId === undefined ? routed : (jobId || undefined)
  const isNew = id === undefined
  // leaving the editor (saved, or Back) closes its tab and returns to the list
  const tabId = useContext(TabIdContext)
  const { close } = useTabs()
  const leave = useCallback(() => { if (tabId) close(tabId); navigate('/nomaflow') }, [tabId, close, navigate])

  const [allJobs, setAllJobs] = useState<JobConfig[] | null>(null)
  const [job, setJob] = useState<JobConfig | null>(null)
  const [original, setOriginal] = useState('')        // JSON snapshot for the dirty check
  const [error, setError] = useState<string | null>(null)
  // what stops the save — found here before sending, or listed by the server — each opening its step
  const [failure, setFailure] = useState<SaveFailure | null>(null)
  const [stepPick, setStepPick] = useState<{ index: number | null; tick: number } | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [editingSchedule, setEditingSchedule] = useState<string | null>(null)      // a schedule opened ('' = a new one)
  // its steps that reach the server: approved, or awaiting a superuser's approval (who approves it from here)
  const [approval, setApproval] = useState<JobApprovalState | null>(null)
  const { user } = useAuth()
  const approveSteps = useApproveJob()

  useEffect(() => {
    setError(null)
    api.get<JobsParsedResponse>('/admin/config/jobs/parsed')
      .then((r) => {
        setAllJobs(r.jobs)
        setApproval((id && r.approvals?.[id]) || null)
        const found = isNew ? blankJob() : r.jobs.find((j) => j.id === id)
        if (!found) { setError(t('nomaflow.editor.notFound', { id })); return }
        const copy: JobConfig = JSON.parse(JSON.stringify(found))
        setJob(copy)
        setOriginal(JSON.stringify(copy))
      })
      .catch((e) => setError(e instanceof ApiError
        ? (e.status === 403 ? t('nomaflow.superuserRequired') : e.message)
        : String(e)))
  }, [id, isNew, t])

  const dirty = useMemo(() => job != null && JSON.stringify(job) !== original, [job, original])
  useDirtyGuard(dirty)          // the shell asks before a closed tab or a reload loses these edits
  const patch = useCallback((p: Partial<JobConfig>) => setJob((j) => (j ? { ...j, ...p } : j)), [])
  // Patch one preset in place (schedule / timezone editing). Presets themselves are
  // created from the Run-with-parameters modal (Save preset); here we only attach a cron.
  const patchPreset = useCallback((idx: number, p: Partial<JobPreset>) => setJob((j) => {
    if (!j?.presets) return j
    return { ...j, presets: j.presets.map((pr, i) => (i === idx ? { ...pr, ...p } : pr)) }
  }), [])

  // Tag catalog — every distinct tag in use across jobs.toml, drives the
  // autocomplete in the TagsField below. Recomputed when allJobs changes
  // (after a save / external edit).
  const allTagsCatalog = useMemo<string[]>(() => {
    if (!allJobs) return []
    const acc = new Set<string>()
    for (const j of allJobs) for (const tg of (j.tags ?? [])) acc.add(tg)
    return [...acc].sort((a, b) => a.localeCompare(b))
  }, [allJobs])
  // the categories a job may be listed under: the framework's by their name, then those the other jobs name
  const categoryOptions = useMemo<SearchSelectOption[]>(() => categoryChoices(allJobs ?? []).map((c) => ({
    value: c, label: isKnownCategory(c) ? t(`nomaflow.category.${c}`) : c,
  })), [allJobs, t])

  // the environments a job may be set on: the pools of the connectors that run on several databases or servers
  const environmentOptions = useMemo(() => environmentChoices(connectors).map((p) => ({ value: p, label: p })), [connectors])

  // the applications a job may belong to: the connectors loaded here, and those other jobs already name (an
  // application the licence does not cover is not among the connectors)
  const applicationNames = useMemo<string[]>(() => {
    const acc = new Set<string>((connectors ?? []).map((c) => c.name))
    for (const j of allJobs ?? []) for (const a of (j.applications ?? [])) acc.add(a)
    return [...acc].sort((a, b) => a.localeCompare(b))
  }, [allJobs, connectors])

  // Where this job sits in the list that is sent: a problem the server lists names it by that place.
  const jobIndex = allJobs ? (isNew ? allJobs.length : allJobs.findIndex((j) => j.id === id)) : -1
  // A check made here, as a problem the page shows like the server's.
  const issueProblem = (issue: JobIssue): SaveProblem => {
    const step = issue.step === undefined ? undefined : job?.steps[issue.step]
    const where = issue.schedule !== undefined ? t('nomaflow.editor.checks.schedule', { n: issue.schedule + 1 })
      : issue.preset !== undefined ? t('nomaflow.editor.checks.preset', { n: issue.preset + 1 })
      : issue.step === undefined ? t('nomaflow.editor.checks.job')
      : step?.name?.trim() ? t('nomaflow.editor.checks.step', { n: issue.step + 1, name: step.name.trim() })
      : t('nomaflow.editor.checks.stepUnnamed', { n: issue.step + 1 })
    const fields = (issue.fields ?? []).map((f) => t(`nomaflow.editor.checks.field.${f}`)).join(', ')
    return {
      path: issue.schedule !== undefined ? ['jobs', jobIndex, 'schedules', issue.schedule]
        : issue.preset !== undefined ? ['jobs', jobIndex, 'presets', issue.preset]
        : issue.step === undefined ? ['jobs', jobIndex, 'id'] : ['jobs', jobIndex, 'steps', issue.step],
      where, message: t(`nomaflow.editor.checks.${issue.code}`, { name: issue.name ?? '', fields }), code: 'check',
    }
  }
  // "Open" on a problem: the step it is on, or the job's own settings.
  const problemOpener = (p: SaveProblem): (() => void) | null => {
    const target = targetOf('jobs', p.path)
    if (!target || target.index !== jobIndex) return null          // another job of the file: named, not opened
    const [part, n] = target.inner
    const index = part === 'steps' && typeof n === 'number' ? n : null
    return () => setStepPick({ index, tick: Date.now() })
  }
  const removePreset = async (idx: number) => {
    const name = job?.presets?.[idx]?.name ?? ''
    // the schedules that run with it go with it: a schedule naming a preset the job no longer has is refused on save
    const using = (job?.schedules ?? []).filter((s) => s.preset === name).map((s) => s.name)
    const message = using.length
      ? t('nomaflow.editor.presetDeleteConfirmSchedules', { name, schedules: using.join(', ') })
      : t('nomaflow.editor.presetDeleteConfirm', { name })
    if (!(await modals.confirm({ title: t('nomaflow.editor.presetDelete'), message, variant: 'danger', confirmLabel: t('common.delete') }))) return
    setJob((j) => (j?.presets
      ? { ...j, presets: j.presets.filter((_, i) => i !== idx), schedules: (j.schedules ?? []).filter((s) => s.preset !== name) }
      : j))
  }
  const save = useCallback(async () => {
    if (!job || !allJobs) return
    setError(null); setStatus(null); setFailure(null)
    // The cheap checks first: what the server would refuse is said at once, on its step.
    const issues = checkJob(job, allJobs.filter((j) => isNew || j.id !== id).map((j) => j.id))
    if (issues.length) {
      const problems = issues.map(issueProblem)
      setFailure({ message: problems.map((p) => `${p.where} ${p.message}`).join('\n'), problems })
      return
    }
    setBusy(true)
    try {
      // Sanitise list-of-strings fields: drop empty/whitespace-only rows the operator may have
      // added but not filled in (StringListEditor keeps the blank row alive so they can type
      // into it — the cleanup only happens here, at save). Strip the field entirely when the
      // list is empty so the TOML stays free of empty arrays.
      const cleaned = job.steps.map((s) => {
        const sbc = (s as Record<string, unknown>).strip_both_columns
        if (!Array.isArray(sbc)) return s
        const kept = (sbc as unknown[]).map((x) => String(x ?? '').trim()).filter(Boolean)
        const next = { ...s } as Record<string, unknown>
        if (kept.length === 0) delete next.strip_both_columns
        else next.strip_both_columns = kept
        return next as typeof s
      })
      // the user's parameters as the file holds them: what is blank left out, none → no key at all
      const cleanedJob = { ...job, steps: cleaned, user_params: cleanUserParams(job.user_params), for_each: job.for_each?.trim() || undefined,
        install_step: job.install_step || undefined, override: job.override || undefined }
      // Merge the working copy into the full list: replace in place when editing,
      // append when new. `id` is immutable in edit mode (the field is read-only).
      const merged = isNew
        ? [...allJobs, cleanedJob]
        : allJobs.map((j) => (j.id === id ? cleanedJob : j))
      await api.put('/admin/config/jobs/parsed', { jobs: merged })
      await api.post('/admin/jobs/reload')   // the jobs part of the reload — open to nomaflow:edit
      leave()
    } catch (e) {
      setFailure(failureOf(e))
      setBusy(false)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- issueProblem reads the same job
  }, [job, allJobs, id, isNew, leave, t])

  const back = async () => {
    if (dirty && !(await modals.confirm({ title: t('tabs.unsavedTitle'), message: t('tabs.unsavedClose'), variant: 'danger', confirmLabel: t('tabs.unsavedDiscard'), cancelLabel: t('tabs.unsavedStay') }))) return
    leave()
  }

  return (
    <PageLayout
      icon={<Workflow size={18} />}
      title={isNew ? t('nomaflow.editor.newTitle') : t('nomaflow.editor.editTitle', { id })}
      description={t('nomaflow.editor.subtitle')}
    >
      <Toolbar>
        <Button $variant="ghost" $size="sm" onClick={() => void back()} disabled={busy}>
          <ArrowLeft size={14} /> {t('nomaflow.editor.backToJobs')}
        </Button>
        <ApprovalTag state={approval} />
        <Spacer />
        {user?.is_superuser && id && isAwaiting(approval) && (
          <Button $size="sm" data-job-approve={id} disabled={busy || dirty} title={t('nomaflow.approval.approveHint')} onClick={() => {
            approveSteps(id)
              .then((ok) => { if (ok) { setApproval((a) => (a ? { ...a, status: 'approved' } : a)); setStatus(t('nomaflow.approval.approved')) } })
              .catch((e) => setError(e instanceof Error ? e.message : String(e)))
          }}>
            <ShieldCheck size={13} /> {t('nomaflow.approval.approve')}
          </Button>
        )}
        {dirty && <StatusText $tone="muted">{t('nomaflow.editor.unsaved')}</StatusText>}
        {status && <StatusText $tone="ok">{status}</StatusText>}
        <Button $variant="primary" $size="sm" onClick={save} disabled={busy || !job || !dirty}>
          {busy ? <SpinnerRing size={13} thickness={2} /> : <Save size={13} />} {t('common.save')}
        </Button>
      </Toolbar>

      {error && <Banner $tone="error" style={{ marginBottom: 12 }}>{error}</Banner>}
      {failure && <div style={{ marginBottom: 12 }}><SaveProblems failure={failure} opener={problemOpener} /></div>}
      {!job && !error && <Centered />}

      {job && (
        <StepEditor
          pick={stepPick}
          steps={job.steps}
          onChange={(steps) => patch({ steps })}
          connectors={connectors}
          turnedOff={job.disabled_steps ?? []}
          onTurnedOff={(names) => patch({ disabled_steps: names.length ? names : undefined })}
          settings={(
        <Stack gap={14}>
          {/* ── job-level settings ─────────────────────────────────────────── */}
          <Section>
            <SectionTitle><Workflow size={15} /> {t('nomaflow.editor.jobSection')}</SectionTitle>
            <Grid>
              <FieldWrap>
                <FieldLabel>{t('nomaflow.editor.fieldId')}</FieldLabel>
                <Input
                  value={job.id}
                  readOnly={!isNew}
                  onChange={(e) => patch({ id: e.target.value })}
                  placeholder="nomajde-daily-sync"
                />
                {!isNew && <FieldHint>{t('nomaflow.editor.idImmutable')}</FieldHint>}
              </FieldWrap>
              <FieldWrap>
                <FieldLabel>{t('nomaflow.editor.fieldName')}</FieldLabel>
                <Input data-job-label value={job.label ?? ''} onChange={(e) => patch({ label: e.target.value || undefined })} />
                <FieldHint>{t('nomaflow.editor.fieldNameHint')}</FieldHint>
              </FieldWrap>
              <FieldWrap as="div">
                <FieldLabel>{t('nomaflow.editor.fieldCategory')}</FieldLabel>
                <div data-job-category>
                  <SearchSelect value={job.category ?? ''} onChange={(v) => patch({ category: v || undefined })} options={categoryOptions} allowCustom clearable />
                </div>
                <FieldHint>{t('nomaflow.editor.fieldCategoryHint')}</FieldHint>
              </FieldWrap>
              <FieldWrap $full as="div">
                <LocalizedTexts
                  value={Object.fromEntries(Object.entries(job.l ?? {}).map(([lang, v]) => [lang, { label: v }])) as Localized}
                  onChange={(l) => { const next = Object.fromEntries(Object.entries(l ?? {}).map(([lang, texts]) => [lang, String(texts.label ?? '')]).filter(([, v]) => v)); patch({ l: Object.keys(next).length ? next : undefined }) }}
                  fields={[{ key: 'label', label: t('nomaflow.editor.fieldName'), base: job.label || job.id }]} />
              </FieldWrap>
              <FieldWrap $full>
                <FieldLabel>{t('nomaflow.editor.fieldDescription')}</FieldLabel>
                <Input
                  value={job.description ?? ''}
                  onChange={(e) => patch({ description: e.target.value || null })}
                />
              </FieldWrap>
              <FieldWrap>
                <FieldLabel>{t('nomaflow.editor.fieldTimezone')}</FieldLabel>
                <div data-job-timezone><TimezoneSelect value={job.timezone ?? ''} onChange={(v) => patch({ timezone: v || null })} placeholder="Europe/Paris" /></div>
              </FieldWrap>
              <FieldWrap>
                <FieldLabel>{t('nomaflow.editor.fieldTags')}</FieldLabel>
                <TagsField
                  value={job.tags ?? []}
                  allTags={allTagsCatalog}
                  onChange={(next) => patch({ tags: next })}
                  placeholder={t('nomaflow.editor.tagsPlaceholder')}
                />
              </FieldWrap>
              <FieldWrap>
                <FieldLabel>{t('nomaflow.editor.fieldApplications')}</FieldLabel>
                <div data-job-applications>
                  <TagsField
                    value={job.applications ?? []}
                    allTags={applicationNames}
                    onChange={(next) => patch({ applications: next.length ? next : undefined })}
                    placeholder={t('nomaflow.editor.applicationsPlaceholder')}
                  />
                </div>
              </FieldWrap>
              {/* the application package that delivers it: shown when one is set, or when the job serves several applications */}
              {(!!job.package || (job.applications ?? []).length > 1) && (
                <FieldWrap>
                  <FieldLabel>{t('nomaflow.editor.fieldPackage')}</FieldLabel>
                  <div data-job-package>
                    <SearchSelect value={job.package ?? ''} onChange={(v) => patch({ package: v || undefined })}
                      options={applicationNames.map((a) => ({ value: a, label: a }))} anyLabel={t('nomaflow.editor.packageNone')} clearable allowCustom />
                  </div>
                  <FieldHint>{t('nomaflow.editor.fieldPackageHint')}</FieldHint>
                </FieldWrap>
              )}
              {(environmentOptions.length > 0 || !!job.pool) && (
                <FieldWrap>
                  <FieldLabel>{t('nomaflow.editor.fieldEnvironment')}</FieldLabel>
                  <div data-job-pool>
                    <SearchSelect value={job.pool ?? ''} onChange={(v) => patch({ pool: v || undefined })}
                      options={environmentOptions} anyLabel={t('nomaflow.editor.environmentAny')} clearable allowCustom />
                  </div>
                  <FieldHint>{t('nomaflow.editor.fieldEnvironmentHint')}</FieldHint>
                </FieldWrap>
              )}
              <FieldWrap>
                <FieldLabel>{t('nomaflow.editor.fieldTimeout')}</FieldLabel>
                <Input type="number" min={1} value={job.timeout_seconds ?? ''} placeholder="14400"
                  onChange={(e) => patch({ timeout_seconds: e.target.value ? Math.max(1, Number(e.target.value) || 1) : undefined })} />
                <FieldHint>{t('nomaflow.editor.fieldTimeoutHint')}</FieldHint>
              </FieldWrap>
              <FieldWrap data-job-log-level>
                <FieldLabel>{t('nomaflow.editor.fieldLogLevel')}</FieldLabel>
                <SearchSelect value={job.log_level ?? 'INFO'} onChange={(v) => patch({ log_level: v && v !== 'INFO' ? (v as JobConfig['log_level']) : undefined })}
                  options={LOG_LEVELS.map((l) => ({ value: l, label: t(`nomaflow.editor.logLevel.${l}`) }))} />
                <FieldHint>{t('nomaflow.editor.fieldLogLevelHint')}</FieldHint>
              </FieldWrap>
              {/* what an installation and an upgrade do with this job */}
              <FieldWrap>
                <FieldLabel>{t('nomaflow.editor.fieldInstallStep')}</FieldLabel>
                <Input type="number" min={1} value={job.install_step ?? ''} data-job-field="install_step"
                  onChange={(e) => patch({ install_step: e.target.value ? Math.max(1, Math.floor(Number(e.target.value)) || 1) : null })} />
                <FieldHint>{t('nomaflow.editor.fieldInstallStepHint')}</FieldHint>
              </FieldWrap>
              <FieldWrap>
                <Checkbox
                  checked={!!job.override}
                  onChange={(checked) => patch({ override: checked })}
                  label={t('nomaflow.editor.fieldOverride')}
                />
                <FieldHint>{t('nomaflow.editor.fieldOverrideHint')}</FieldHint>
              </FieldWrap>
            </Grid>
          </Section>

          {/* ── schedules: when the job runs, each by its name ───────────────── */}
          <Section data-job-schedules>
            <SectionTitle><CalendarClock size={15} /> {t('nomaflow.editor.schedulesSection')}</SectionTitle>
            <FieldHint>{t('nomaflow.scheduleJob.editorHint')}</FieldHint>
            {(job.schedules ?? []).map((s) => {
              const d = describeCron(s.schedule, i18n.language)
              return (
                <ScheduleLine key={s.name} type="button" data-job-schedule-line={s.name} onClick={() => setEditingSchedule(s.name)}>
                  <span className="n">{s.name}</span>
                  <span className="w">{d ? t(d.key, d.values) : s.schedule}{s.preset ? ` · ${s.preset}` : ''}{s.pool ? ` · ${s.pool}` : ''}</span>
                  <span className={`a${s.enabled === false ? ' off' : ''}`}>{s.enabled === false ? t('nomaflow.jobs.disabled') : t('nomaflow.scheduleJob.active')}</span>
                </ScheduleLine>
              )
            })}
            <div><Button $variant="ghost" $size="sm" data-job-schedule-add onClick={() => setEditingSchedule('')}><Plus size={13} /> {t('nomaflow.scheduleJob.add')}</Button></div>
            {editingSchedule != null && (
              <ScheduleJobModal initial={{ jobId: job.id, name: editingSchedule || null }} inEditor={{ job, onApply: (next) => patch({ schedules: next.schedules }) }}
                onClose={() => setEditingSchedule(null)} />
            )}
          </Section>

          {/* ── presets ────────────────────────────────────────────────────── */}
          <Section>
            <SectionTitle><Layers size={15} /> {t('nomaflow.editor.presetsSection')}</SectionTitle>
            {(job.presets?.length ?? 0) === 0 ? (
              <FieldHint>
                {t('nomaflow.editor.presetsEmpty')}
              </FieldHint>
            ) : (
              <>
                <FieldHint>
                  {t('nomaflow.editor.presetsHint')}
                </FieldHint>
                {/* a preset is renamed, changed and removed here (by its place: its name is being typed) */}
                {(job.presets ?? []).map((p, i) => (
                  <PresetEditor key={i} preset={p} steps={job.steps.map((s) => s.name).filter(Boolean)}
                    sqlConnectors={(connectors ?? []).filter((c) => c.type === 'sql')}
                    onChange={(patchOf) => patchPreset(i, patchOf)}
                    onDelete={() => void removePreset(i)} />
                ))}
              </>
            )}
          </Section>

          {/* ── retry policy ───────────────────────────────────────────────── */}
          <Section>
            <SectionTitle>{t('nomaflow.editor.retrySection')}</SectionTitle>
            <Checkbox
              checked={job.retry != null}
              onChange={(checked) => patch({
                retry: checked ? { ...RETRY_DEFAULTS } : null,
              })}
              label={t('nomaflow.editor.retryEnable')}
            />
            {job.retry && (
              <Grid>
                <FieldWrap>
                  <FieldLabel>{t('nomaflow.editor.retryAttempts')}</FieldLabel>
                  <Input
                    type="number" min={1}
                    value={job.retry.attempts ?? RETRY_DEFAULTS.attempts}
                    onChange={(e) => patch({ retry: { ...job.retry!, attempts: Number(e.target.value) || 1 } })}
                  />
                </FieldWrap>
                <FieldWrap>
                  <FieldLabel>{t('nomaflow.editor.retryBackoff')}</FieldLabel>
                  <SearchSelect
                    value={job.retry.backoff ?? RETRY_DEFAULTS.backoff}
                    onChange={(v) => patch({ retry: { ...job.retry!, backoff: (v || 'fixed') as 'fixed' | 'exponential' } })}
                    options={[{ value: 'fixed', label: 'fixed' }, { value: 'exponential', label: 'exponential' }]}
                  />
                </FieldWrap>
                <FieldWrap>
                  <FieldLabel>{t('nomaflow.editor.retryBaseSeconds')}</FieldLabel>
                  <Input
                    type="number" min={0}
                    value={job.retry.base_seconds ?? RETRY_DEFAULTS.base_seconds}
                    onChange={(e) => patch({ retry: { ...job.retry!, base_seconds: Number(e.target.value) || 0 } })}
                  />
                </FieldWrap>
              </Grid>
            )}
          </Section>

          {/* ── alerts ─────────────────────────────────────────────────────── */}
          <Section>
            <SectionTitle>{t('nomaflow.editor.alertsSection')}</SectionTitle>
            <Checkbox
              checked={job.alerts != null}
              onChange={(checked) => patch({
                alerts: checked
                  ? { on_failure: true, on_long_run_minutes: null, recipients: [] }
                  : null,
              })}
              label={t('nomaflow.editor.alertsEnable')}
            />
            {job.alerts && (
              <Grid>
                <FieldWrap $full>
                  <Checkbox
                    checked={job.alerts.on_failure}
                    onChange={(checked) => patch({ alerts: { ...job.alerts!, on_failure: checked } })}
                    label={t('nomaflow.editor.alertsOnFailure')}
                  />
                </FieldWrap>
                <FieldWrap>
                  <FieldLabel>{t('nomaflow.editor.alertsLongRun')}</FieldLabel>
                  <Input
                    type="number" min={1}
                    value={job.alerts.on_long_run_minutes ?? ''}
                    onChange={(e) => patch({
                      alerts: { ...job.alerts!, on_long_run_minutes: e.target.value ? Number(e.target.value) : null },
                    })}
                    placeholder={t('nomaflow.editor.alertsLongRunPlaceholder')}
                  />
                </FieldWrap>
                <FieldWrap>
                  <FieldLabel title={t('nomaflow.editor.alertsFinishByHint')}>{t('nomaflow.editor.alertsFinishBy')}</FieldLabel>
                  <Input
                    type="time"
                    value={job.alerts.finish_by ?? ''}
                    onChange={(e) => patch({ alerts: { ...job.alerts!, finish_by: e.target.value ? e.target.value.slice(0, 5) : null } })}
                  />
                </FieldWrap>
                <FieldWrap $full>
                  <FieldLabel>{t('nomaflow.editor.alertsRecipients')}</FieldLabel>
                  {/* a role, a user or an address, picked — a bare word typed here went nowhere */}
                  <RecipientsField value={job.alerts.recipients ?? []} onChange={(recipients) => patch({ alerts: { ...job.alerts!, recipients } })} />
                </FieldWrap>
              </Grid>
            )}
          </Section>

          {/* ── job-level params ────────────────────────────────────────────
              Kwargs merged UNDER every python step's op_kwargs (step wins on
              conflict). The "set once, inherit everywhere" knob — used by agent
              jobs (nomasx1-security, nomasx1-database, ...) that fire N module
              callables all sharing apps_id / source_connector / target_connector. */}
          <Section>
            <SectionTitle>{t('nomaflow.editor.paramsSection')}</SectionTitle>
            <div style={{ color: colors.text.muted, fontSize: fontSize.sm, marginBottom: 4 }}>
              {t('nomaflow.editor.paramsHint',
              )}
            </div>
            <KeyValueEditor
              value={(job.params ?? {}) as Record<string, unknown>}
              onChange={(v) => patch({ params: v })}
              // Catalog of well-known python-step kwargs (apps_id / source_connector /
              // target_connector / source_schema / target_schema). Picking one opens the
              // matching widget (connector dropdown / schema dropdown that follows a sibling /
              // text). Custom keys stay available via the picker's "Custom key…" row.
              schema={JOB_PARAM_CATALOG}
              sqlConnectors={(connectors ?? []).filter((c) => c.type === 'sql')}
            />
          </Section>

          {/* ── what a user may set when starting the job ───────────────────
              `user_params`: the parameters the job's menu page asks for (its label per language,
              its choices), and `for_each`: one run per picked value. */}
          <Section>
            <SectionTitle>{t('nomaflow.editor.userParamsSection')}</SectionTitle>
            <div style={{ color: colors.text.muted, fontSize: fontSize.sm, marginBottom: 4 }}>{t('nomaflow.editor.userParamsHint')}</div>
            <UserParamsEditor
              value={job.user_params ?? []}
              onChange={(user_params) => patch({ user_params })}
              steps={job.steps.map((s) => s.name).filter(Boolean)}
              connectors={connectors ?? []}
            />
            <Grid>
              <FieldWrap as="div">
                <FieldLabel>{t('nomaflow.editor.forEach')}</FieldLabel>
                <SearchSelect value={job.for_each ?? ''} onChange={(v) => patch({ for_each: v || null })}
                  anyLabel={t('nomaflow.editor.forEachNone')} placeholder={t('nomaflow.editor.forEachNone')}
                  options={forEachCandidates(job.params, job.user_params).map((n) => ({ value: n, label: n, mono: n }))} />
                <FieldHint>{t('nomaflow.editor.forEachHint')}</FieldHint>
              </FieldWrap>
            </Grid>
          </Section>

        </Stack>
          )}
        />
      )}
    </PageLayout>
  )
}
