// The studio's graphical view of a service (a shared action), read top to bottom: start (the inputs), the service's
// own steps numbered one under the other, the answer at the end. An endpoint step's checks — called again while a
// warning holds the form, what it expects — are lines under its card, in words. A group (a condition, a loop, a group of
// steps) is folded to one line saying what it holds; unfolded (a click), its flow is drawn under it, left to right — a
// condition forking into its True / False lanes, each step a card. The layout follows the action's structure, so
// nothing is placed by hand: the picture is always the action. Click a card or a line to edit the step in the side
// panel; a "+" on every link inserts a step there.
import { useEffect, useMemo, useRef, useState, type MouseEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import {
  Activity, Bell, Boxes, CornerDownLeft, Database, Download, ExternalLink, FileText, Flag, GitBranch, Globe, LayoutList, Link2, MessageSquare,
  PenLine, Play, Plus, RefreshCw, Repeat, Sparkles, Trash2, OctagonX, ChevronDown, ChevronRight,
} from 'lucide-react'
import { colors, fontSize, fonts, radius, shadow } from '../../theme'
import { Input, PortalPanel, SearchSelect, type SearchSelectOption } from '../../common'
import { useWorkspace } from '../../workspace/WorkspaceContext'
import { api } from '../../api/client'
import ParamBindList, { type ParamBind } from './ParamBindList'
import { targetParamOptions } from './actionCandidates'
import { type ActionType, blankActionOfType } from './actionKinds'
import { FlowCanvas } from './flowKit'
import {
  CONDITION_OPERATORS, answerNames, checkKinds, isGroup, shortSource, sourceName, stepChecks, stepsInside, takesValue,
} from '../../services/serviceFlow'
import { type ActionPath, pathEquals, removeAtPath, resolveAtPath, updateAtPath } from './actionPath'

type Row = Record<string, unknown>
type Field = 'steps' | 'then_steps' | 'else_steps'
type Tone = 'blue' | 'green' | 'red' | 'orange' | 'purple' | 'yellow'

/** What a step kind looks like: its colour family and icon. */
const LOOK: Record<string, { tone: Tone; icon: ReactNode }> = {
  run_query: { tone: 'blue', icon: <Database size={15} /> },
  call_api: { tone: 'green', icon: <Globe size={15} /> },
  call_plugin: { tone: 'purple', icon: <Boxes size={15} /> },
  call_action: { tone: 'yellow', icon: <Link2 size={15} /> },
  if: { tone: 'orange', icon: <GitBranch size={15} /> },
  loop: { tone: 'orange', icon: <Repeat size={15} /> },
  chain: { tone: 'blue', icon: <LayoutList size={15} /> },
  return: { tone: 'green', icon: <Flag size={15} /> },
  set_field: { tone: 'green', icon: <PenLine size={15} /> },
  notify: { tone: 'yellow', icon: <MessageSquare size={15} /> },
  send_notification: { tone: 'yellow', icon: <Bell size={15} /> },
  confirm: { tone: 'yellow', icon: <MessageSquare size={15} /> },
  navigate: { tone: 'purple', icon: <CornerDownLeft size={15} /> },
  open_url: { tone: 'purple', icon: <ExternalLink size={15} /> },
  download: { tone: 'purple', icon: <Download size={15} /> },
  refresh: { tone: 'blue', icon: <RefreshCw size={15} /> },
  follow: { tone: 'blue', icon: <Activity size={15} /> },
  ask_assistant: { tone: 'purple', icon: <Sparkles size={15} /> },
  fail: { tone: 'red', icon: <OctagonX size={15} /> },
}
/** The kinds a "+" offers, in the order a service is usually built — what only a screen does (navigate, confirm…) is left out. */
const OFFERED: ActionType[] = ['run_query', 'call_api', 'call_plugin', 'call_action', 'if', 'loop', 'notify', 'send_notification', 'return', 'fail']

const Line = styled.div`display: flex; align-items: center; width: max-content;`
const Card = styled.button<{ $tone: Tone; $on: boolean }>`
  position: relative; flex: 0 0 auto; width: 200px; text-align: left; cursor: pointer; padding: 10px 12px;
  display: flex; flex-direction: column; gap: 4px; font-family: ${fonts.sans};
  background: var(--bg-modal); border-radius: ${radius.lg};
  border: 1px solid ${(p) => (p.$on ? colors.blue.main : colors.border)};
  box-shadow: ${(p) => (p.$on ? shadow.focus : 'none')};
  transition: border-color 0.15s, transform 0.15s;
  &:hover { border-color: ${(p) => (p.$on ? colors.blue.main : colors[p.$tone].border)}; transform: translateY(-1px); }
  & .kind { display: flex; align-items: center; gap: 6px; font-size: ${fontSize.micro}; font-weight: 600; letter-spacing: 0.04em; text-transform: uppercase; color: ${(p) => colors[p.$tone].main}; }
  & .chip { display: inline-flex; align-items: center; justify-content: center; width: 26px; height: 26px; border-radius: ${radius.md}; background: ${(p) => colors[p.$tone].bg}; border: 1px solid ${(p) => colors[p.$tone].border}; }
  & .name { font-size: ${fontSize.sm}; font-weight: 600; color: ${colors.text.primary}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .what { font-size: ${fontSize.micro}; font-family: ${fonts.mono}; color: ${colors.text.muted}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-height: 1.2em; }
  & .gone { position: absolute; top: 6px; right: 6px; display: none; color: ${colors.text.muted}; background: transparent; border: none; cursor: pointer; padding: 2px; }
  &:hover .gone { display: inline-flex; }
  & .gone:hover { color: ${colors.red.main}; }
`
const End = styled.button<{ $on?: boolean }>`
  flex: 0 0 auto; display: flex; align-items: center; gap: 8px; padding: 9px 14px; cursor: pointer; font-family: ${fonts.sans};
  border-radius: 999px; background: ${colors.blue.bg}; color: ${colors.text.primary}; font-size: ${fontSize.sm}; font-weight: 600;
  border: 1px solid ${(p) => (p.$on ? colors.blue.main : colors.blue.border)};
  & small { font-weight: 400; color: ${colors.text.muted}; font-family: ${fonts.mono}; font-size: ${fontSize.micro}; }
`
const LinkWrap = styled.div`position: relative; flex: 0 0 auto; width: 44px; height: 26px; display: flex; align-items: center;`
const Wire = styled.div`
  width: 100%; height: 2px; background: ${colors.border}; position: relative;
  &::after { content: ''; position: absolute; right: 0; top: -3px; border-left: 6px solid ${colors.border}; border-top: 4px solid transparent; border-bottom: 4px solid transparent; }
`
const AddBtn = styled.button`
  position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%); width: 20px; height: 20px; padding: 0; cursor: pointer;
  display: inline-flex; align-items: center; justify-content: center; border-radius: 999px;
  background: var(--bg-modal); color: ${colors.text.muted}; border: 1px solid ${colors.border};
  &:hover { color: ${colors.blue.main}; border-color: ${colors.blue.main}; background: ${colors.blue.bg}; }
`
const Menu = styled.div`
  position: absolute; left: 50%; top: 26px; transform: translateX(-50%); z-index: 5; min-width: 190px; padding: 6px;
  background: var(--bg-modal); border: 1px solid ${colors.border}; border-radius: ${radius.md}; box-shadow: ${shadow.modal};
  display: flex; flex-direction: column; gap: 2px;
  & button { display: flex; align-items: center; gap: 8px; padding: 6px 8px; background: transparent; border: none; cursor: pointer; text-align: left;
    color: ${colors.text.primary}; font-size: ${fontSize.sm}; font-family: ${fonts.sans}; border-radius: ${radius.sm}; }
  & button:hover { background: var(--hover-subtle); }
`
const Fork = styled.div`display: flex; flex-direction: column; gap: 10px; padding: 4px 0 4px 14px; margin-left: 4px; border-left: 2px solid ${colors.border}; border-radius: ${radius.md};`
const Lane = styled.div`display: flex; align-items: center;`
const Pill = styled.span<{ $tone: Tone }>`
  flex: 0 0 auto; padding: 2px 9px; border-radius: 999px; font-size: ${fontSize.micro}; font-weight: 600;
  color: ${(p) => colors[p.$tone].main}; background: ${(p) => colors[p.$tone].bg}; border: 1px solid ${(p) => colors[p.$tone].border};
`
const Frame = styled.div`
  flex: 0 0 auto; display: flex; flex-direction: column; gap: 8px; padding: 10px 12px 12px;
  border: 1px dashed ${colors.orange.border}; border-radius: ${radius.lg}; background: ${colors.orange.bg};
`

// ── top to bottom: the service's own steps ──
const Column = styled.div`display: flex; flex-direction: column; align-items: stretch; width: max-content; min-width: 760px;`
const VLink = styled.div`
  position: relative; height: 30px; margin-left: 30px; width: 2px; background: ${colors.border};
  & > button { left: 1px; }
`
const Block = styled.div<{ $on: boolean }>`
  background: var(--bg-modal); border-radius: ${radius.lg}; overflow: hidden;
  border: 1px solid ${(p) => (p.$on ? colors.blue.main : colors.border)}; box-shadow: ${(p) => (p.$on ? shadow.focus : 'none')};
`
const Head = styled.button<{ $tone: Tone }>`
  position: relative; display: flex; align-items: center; gap: 12px; width: 100%; padding: 11px 14px; cursor: pointer;
  background: transparent; border: none; text-align: left; font-family: ${fonts.sans}; color: ${colors.text.primary};
  &:hover { background: var(--hover-subtle); }
  & .num { flex: 0 0 auto; width: 22px; height: 22px; border-radius: 999px; display: inline-flex; align-items: center; justify-content: center;
    font-size: ${fontSize.micro}; color: ${colors.text.muted}; background: var(--hover-subtle); }
  & .chip { flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; width: 28px; height: 28px; border-radius: ${radius.md};
    color: ${(p) => colors[p.$tone].main}; background: ${(p) => colors[p.$tone].bg}; border: 1px solid ${(p) => colors[p.$tone].border}; }
  & .body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  & .name { font-size: ${fontSize.sm}; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .what { font-size: ${fontSize.micro}; font-family: ${fonts.mono}; color: ${colors.text.muted}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .gone { display: none; color: ${colors.text.muted}; padding: 2px; }
  &:hover .gone { display: inline-flex; }
  & .gone:hover { color: ${colors.red.main}; }
`
const Lines = styled.div`
  display: flex; flex-direction: column; gap: 6px; padding: 9px 14px 10px 64px;
  border-top: 1px solid ${colors.border}; background: var(--hover-subtle);
`
const CheckLine = styled.button`
  display: flex; gap: 10px; align-items: baseline; padding: 0; background: transparent; border: none; cursor: pointer; text-align: left;
  font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.muted};
  & .tag { flex: 0 0 72px; font-size: ${fontSize.micro}; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; }
  & .tag.again { color: ${colors.orange.main}; } & .tag.expect { color: ${colors.green.main}; } & .tag.group { color: ${colors.orange.main}; }
  & b { color: ${colors.text.primary}; font-weight: 500; }
  & code { font-family: ${fonts.mono}; font-size: ${fontSize.micro}; }
  &:hover b { color: ${colors.blue.main}; }
`
const Unfold = styled.span`
  flex: 0 0 auto; display: inline-flex; align-items: center; gap: 4px; padding: 2px 9px; border-radius: 999px; font-size: ${fontSize.micro};
  color: ${colors.text.muted}; border: 1px solid ${colors.border};
  &:hover { color: ${colors.blue.main}; border-color: ${colors.blue.main}; }
`
const Inner = styled.div`
  border-top: 1px solid ${colors.border}; padding: 14px; overflow-x: auto;
  background-image: radial-gradient(var(--hover-subtle) 1px, transparent 1px); background-size: 16px 16px;
`
const EndRow = styled.div`display: flex;`
// a step unfolded: its call and its checks as boxes on lanes
const Graph = styled.div`display: flex; flex-direction: column; align-items: flex-start;`
const Stub = styled.span`flex: 0 0 auto; width: 22px; height: 2px; background: ${colors.border};`
const NodeBox = styled.button<{ $tone: Tone; $on?: boolean }>`
  flex: 0 0 auto; width: 210px; display: flex; flex-direction: column; gap: 3px; padding: 8px 10px; text-align: left; cursor: pointer;
  font-family: ${fonts.sans}; background: var(--bg-modal); border-radius: ${radius.md}; color: ${colors.text.primary};
  border: 1px solid ${(p) => (p.$on ? colors.blue.main : colors[p.$tone].border)}; box-shadow: ${(p) => (p.$on ? shadow.focus : 'none')};
  & .k { display: inline-flex; align-items: center; gap: 5px; font-size: ${fontSize.micro}; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: ${(p) => colors[p.$tone].main}; }
  & .v { font-size: ${fontSize.sm}; overflow: hidden; text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
  & .m { font-size: ${fontSize.micro}; color: ${colors.text.muted}; }
`
const TestBox = styled.button<{ $on?: boolean }>`
  flex: 0 0 auto; display: inline-flex; align-items: center; gap: 8px; max-width: 300px; padding: 7px 11px; cursor: pointer; text-align: left;
  font-family: ${fonts.sans}; font-size: ${fontSize.sm}; color: ${colors.text.muted}; background: ${colors.orange.bg}; border-radius: ${radius.md};
  border: 1px solid ${(p) => (p.$on ? colors.blue.main : colors.orange.border)}; box-shadow: ${(p) => (p.$on ? shadow.focus : 'none')};
  & i { flex: 0 0 auto; width: 10px; height: 10px; transform: rotate(45deg); border: 2px solid ${colors.orange.main}; }
  & b { color: ${colors.text.primary}; font-weight: 600; }
`
const EndPill = styled.span`
  flex: 0 0 auto; padding: 3px 10px; border-radius: 999px; font-size: ${fontSize.micro}; color: ${colors.text.muted}; border: 1px dashed ${colors.border};
`
const AddCheck = styled.button`
  flex: 0 0 auto; display: inline-flex; align-items: center; gap: 5px; padding: 4px 11px; border-radius: 999px; cursor: pointer;
  font-family: ${fonts.sans}; font-size: ${fontSize.micro}; color: ${colors.text.muted}; background: transparent; border: 1px dashed ${colors.border};
  &:hover { color: ${colors.blue.main}; border-color: ${colors.blue.main}; }
`
const PopBox = styled.div`
  width: 380px; padding: 12px 14px; display: flex; flex-direction: column; gap: 8px; font-family: ${fonts.sans}; font-size: ${fontSize.sm};
  & .poplbl { font-size: ${fontSize.micro}; text-transform: uppercase; letter-spacing: 0.05em; color: ${colors.text.muted}; }
  & .row { display: flex; gap: 8px; }
  & .foot { display: flex; justify-content: space-between; margin-top: 4px; }
  & .foot button { background: transparent; border: none; cursor: pointer; font-size: ${fontSize.sm}; font-family: ${fonts.sans}; padding: 2px 0; }
  & .foot .gone { color: ${colors.text.muted}; } & .foot .gone:hover { color: ${colors.red.main}; }
  & .foot .done { color: ${colors.blue.main}; font-weight: 600; }
`

function text(v: unknown): string { return typeof v === 'string' ? v : v == null ? '' : String(v) }

/** What a step does, in one short line — its target, its condition, what it returns. */
export function stepSummary(a: Row): string {
  switch (a.type) {
    case 'run_query': return [text(a.connector), text(a.query)].filter(Boolean).join('.')
    case 'call_api': return [text(a.connector), text(a.endpoint)].filter(Boolean).join('.')
    case 'call_plugin': return text(a.callable)
    case 'call_action': return text(a.ref)
    case 'if': { const c = (a.condition ?? {}) as Row; return [text(c.source), text(c.operator), text(c.value)].filter(Boolean).join(' ') }
    case 'loop': return text(a.source)
    case 'return': return Object.keys((a.bindings ?? {}) as Row).join(', ')
    case 'set_field': return text(a.target)
    case 'notify': case 'confirm': case 'fail': return text(a.message)
    case 'send_notification': return text(a.rule)
    case 'navigate': return text(a.screen) || text(a.to)
    case 'open_url': return text(a.url)
    case 'download': return text(a.filename)
    default: return ''
  }
}

/** *root* with *action* inserted at *index* of the list *field* of the step at *parent* (the root list when empty). */
export function insertStep(root: Row[], parent: ActionPath, field: Field | null, index: number, action: Row): Row[] {
  if (parent.length === 0 || field == null) { const next = root.slice(); next.splice(index, 0, action); return next }
  const owner = resolveAtPath(root, parent)
  if (!owner) return root
  const list = Array.isArray(owner[field]) ? (owner[field] as Row[]).slice() : []
  list.splice(index, 0, action)
  return updateAtPath(root, parent, { [field]: list })
}

/** An id no step of *root* has yet: ``<kind>_<n>``. */
export function freshStepId(root: Row[], kind: string): string {
  const taken = new Set<string>()
  const walk = (list: unknown) => { for (const a of Array.isArray(list) ? (list as Row[]) : []) { taken.add(text(a.id)); walk(a.steps); walk(a.then_steps); walk(a.else_steps) } }
  walk(root)
  const base = kind.replace(/^(run|call)_/, '')
  for (let n = 1; ; n++) if (!taken.has(`${base}_${n}`)) return `${base}_${n}`
}

type PopNode = 'again' | 'againCall' | 'expect' | 'stop' | 'condition' | 'fail'

export default function ActionFlow({ actions, inputs, onChange, path, onPathChange, onOpenService }: {
  actions: Row[]
  /** Opens a service a step calls (its own designer). */
  onOpenService?: (id: string) => void
  /** The names of the service's inputs, shown on the start. */
  inputs: string[]
  onChange: (next: Row[]) => void
  path: ActionPath | null
  onPathChange: (next: ActionPath | null) => void
}) {
  const { t } = useTranslation()
  const [adding, setAdding] = useState<string | null>(null)       // the link whose "+" menu is open
  const [unfolded, setUnfolded] = useState<Set<string>>(() => new Set())   // the groups drawn open (none at first)
  useEffect(() => {
    if (!adding) return
    const close = () => setAdding(null)
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [adding])
  const returned = useMemo(() => {
    const names: string[] = []
    const walk = (list: unknown) => { for (const a of Array.isArray(list) ? (list as Row[]) : []) { if (a.type === 'return') names.push(...Object.keys((a.bindings ?? {}) as Row)); walk(a.steps); walk(a.then_steps); walk(a.else_steps) } }
    walk(actions)
    return [...new Set(names)]
  }, [actions])

  const add = (parent: ActionPath, field: Field | null, index: number, kind: ActionType) => {
    const next = insertStep(actions, parent, field, index, blankActionOfType(kind, freshStepId(actions, kind)))
    setAdding(null)
    onChange(next)
    onPathChange(field == null ? [{ field: null, i: index }] : [...parent, { field, i: index }])
  }
  const remove = (at: ActionPath) => { onChange(removeAtPath(actions, at)); onPathChange(null) }
  const link = (parent: ActionPath, field: Field | null, index: number): ReactNode => {
    const key = `${JSON.stringify(parent)}/${field}/${index}`
    return (
      <LinkWrap key={`l-${key}`}>
        <Wire />
        <AddBtn type="button" title={t('settings.studio.addStep')} aria-label={t('settings.studio.addStep')}
          onMouseDown={(e) => e.stopPropagation()} onClick={() => setAdding(adding === key ? null : key)}><Plus size={12} /></AddBtn>
        {adding === key && (
          <Menu onMouseDown={(e) => e.stopPropagation()}>
            {OFFERED.map((kind) => (
              <button type="button" key={kind} onClick={() => add(parent, field, index, kind)}>
                <span style={{ color: colors[LOOK[kind].tone].main, display: 'inline-flex' }}>{LOOK[kind].icon}</span>{t(`settings.studio.kind.${kind}`)}
              </button>
            ))}
          </Menu>
        )}
      </LinkWrap>
    )
  }
  // the "+" between two of the service's own steps (drawn down)
  const vlink = (index: number): ReactNode => {
    const key = `v/${index}`
    return (
      <VLink key={`vl-${index}`}>
        <AddBtn type="button" title={t('settings.studio.addStep')} aria-label={t('settings.studio.addStep')}
          onMouseDown={(e) => e.stopPropagation()} onClick={() => setAdding(adding === key ? null : key)}><Plus size={12} /></AddBtn>
        {adding === key && (
          <Menu style={{ left: 16, top: 20, transform: 'none' }} onMouseDown={(e) => e.stopPropagation()}>
            {OFFERED.map((kind) => (
              <button type="button" key={kind} onClick={() => add([], null, index, kind)}>
                <span style={{ color: colors[LOOK[kind].tone].main, display: 'inline-flex' }}>{LOOK[kind].icon}</span>{t(`settings.studio.kind.${kind}`)}
              </button>
            ))}
          </Menu>
        )}
      </VLink>
    )
  }
  // ── what follows a step's call, drawn and set in place ─────────────────────────────────────
  const { connectors: wsConnectors } = useWorkspace()
  const [pop, setPop] = useState<{ at: ActionPath; node: PopNode } | null>(null)
  const anchor = useRef<HTMLElement | null>(null)
  const openPop = (e: MouseEvent<HTMLElement>, at: ActionPath, node: PopNode) => {
    e.stopPropagation()
    anchor.current = e.currentTarget
    setPop({ at, node })
  }
  const update = (at: ActionPath, patch: Row) => onChange(updateAtPath(actions, at, patch))
  const endpointOf = (a: Row) => {
    if (a.type !== 'call_api') return null
    const meta = (wsConnectors ?? []).find((c) => c.name === text(a.connector))
    return meta && meta.type === 'api' ? meta.endpoints.find((e) => e.name === text(a.endpoint)) ?? null : null
  }
  const namesOf = (a: Row) => endpointOf(a)?.response_map ?? null
  const words = (source: string, operator: string, value: string, a?: Row): ReactNode => (
    <><b>{(a ? sourceName(source, namesOf(a)) : shortSource(source)) || '…'}</b> {t(`settings.studio.op.${operator}`, { defaultValue: operator })}{value && takesValue(operator) ? <> <b>{value}</b></> : null}</>
  )
  // the services the steps call (a called service unfolds read-only): read once
  const [shared, setShared] = useState<Record<string, Row> | null>(null)
  const needShared = actions.some((x) => x.type === 'call_action')
  useEffect(() => {
    if (!needShared || shared) return
    let on = true
    api.get<{ actions: Row[] }>('/api/actions').then((r) => { if (on) setShared(Object.fromEntries(r.actions.map((x) => [text(x.id), x]))) }).catch(() => undefined)
    return () => { on = false }
  }, [needShared, shared])

  // one of the service's own steps: its card, its checks in words (folded) or drawn (unfolded), a group folded or unfolded
  const block = (a: Row, i: number): ReactNode => {
    const at: ActionPath = [{ field: null, i }]
    const kind = text(a.type)
    const look = LOOK[kind] ?? { tone: 'blue' as Tone, icon: <FileText size={15} /> }
    const key = `${i}:${text(a.id)}`
    const open = unfolded.has(key)
    const toggle = () => setUnfolded((was) => { const next = new Set(was); if (next.has(key)) next.delete(key); else next.add(key); return next })
    const checks = stepChecks(a)
    const group = isGroup(a)
    const can = checkKinds(a.type)
    const unfoldable = group || can.expect || a.type === 'call_action'
    return (
      <Block $on={pathEquals(path, at)} data-step={text(a.id)}>
        <Head type="button" $tone={look.tone} onClick={() => onPathChange(at)}>
          <span className="num">{i + 1}</span>
          <span className="chip">{look.icon}</span>
          <span className="body">
            <span className="name">{text(a.label) || text(a.id)}</span>
            <span className="what">{t(`settings.studio.kind.${kind}`, { defaultValue: kind })}{stepSummary(a) ? ` · ${stepSummary(a)}` : ''}</span>
          </span>
          {unfoldable && (
            <Unfold role="button" tabIndex={0} data-unfold onClick={(e) => { e.stopPropagation(); toggle() }}
              onKeyDown={(e) => { if (e.key === 'Enter') { e.stopPropagation(); toggle() } }}>
              {open ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
              {open ? t('settings.studio.fold') : group ? t('settings.studio.unfold', { n: stepsInside(a) }) : t('settings.studio.unfoldStep')}
            </Unfold>
          )}
          <span className="gone" role="button" tabIndex={-1} title={t('common.delete')}
            onKeyDown={(e) => { if (e.key === 'Enter') { e.stopPropagation(); remove(at) } }}
            onClick={(e) => { e.stopPropagation(); remove(at) }}><Trash2 size={13} /></span>
        </Head>
        {!open && checks.length > 0 && (
          <Lines>
            {checks.map((c) => (
              <CheckLine type="button" key={c.kind} onClick={toggle}>
                <span className={`tag ${c.kind}`}>{t(`settings.studio.check.${c.kind}`)}</span>
                {c.kind === 'again'
                  ? <span>{words(c.source, c.operator, c.value, a)} → {t('settings.studio.check.calledAgain')} <code>{a.type === 'call_api' ? (c.detail || text(a.endpoint)) : text(a.callable)}</code></span>
                  : <span>{words(c.source, c.operator, c.value, a)} — {t('settings.studio.check.elseStop')}{c.detail ? <> <i>{c.detail}</i></> : null}</span>}
              </CheckLine>
            ))}
          </Lines>
        )}
        {group && !open && a.type === 'if' && (
          <Lines>
            <CheckLine type="button" onClick={toggle}>
              <span className="tag group">{t('settings.studio.kind.if')}</span>
              <span>{words(text(((a.condition ?? {}) as Row).source), text(((a.condition ?? {}) as Row).operator) || 'truthy', text(((a.condition ?? {}) as Row).value))}
                {' — '}{t('settings.studio.whenTrue')}: {stepsInside({ then_steps: a.then_steps })} · {t('settings.studio.whenFalse')}: {stepsInside({ else_steps: a.else_steps })}</span>
            </CheckLine>
          </Lines>
        )}
        {open && (
          <Inner>
            {group ? (a.type === 'if' ? (
              <Line>
                <TestBox type="button" $on={popAt(at, 'condition')} onClick={(e) => openPop(e, at, 'condition')}>
                  <i />{words(text(((a.condition ?? {}) as Row).source), text(((a.condition ?? {}) as Row).operator) || 'truthy', text(((a.condition ?? {}) as Row).value))}?
                </TestBox>
                <Stub />
                <Fork>
                  <Lane><Pill $tone="green">{t('settings.studio.whenTrue')}</Pill>{sequence(list(a.then_steps), at, 'then_steps')}</Lane>
                  <Lane><Pill $tone="red">{t('settings.studio.whenFalse')}</Pill>{sequence(list(a.else_steps), at, 'else_steps')}</Lane>
                </Fork>
              </Line>
            ) : sequence(list(a.steps), at, 'steps'))
              : a.type === 'call_action' ? calledService(a)
              : afterCall(a, at, i)}
          </Inner>
        )}
      </Block>
    )
  }
  const popAt = (at: ActionPath, node: PopNode) => !!pop && pop.node === node && pathEquals(pop.at, at)

  // a step unfolded: its call, then each check a box on its lanes — called again (Yes: the call again; No: on), then
  // what it expects (Yes: the next step; No: the stop and its words); a check not set is a "+" that adds it
  const afterCall = (a: Row, at: ActionPath, i: number): ReactNode => {
    const can = checkKinds(a.type)
    const again = a.again_when as Row | null | undefined
    const exp = a.expect as Row | null | undefined
    const next = actions[i + 1]
    const nextName = next ? `${i + 2} · ${text(next.label) || text(next.id)}` : t('settings.studio.answer')
    const add = (key: 'again_when' | 'expect') => (e: MouseEvent<HTMLElement>) => {
      const source = a.type === 'run_query' ? 'this.rows' : (answerNames(namesOf(a))[0]?.value ?? 'this.first_row.')
      update(at, { [key]: { source, operator: a.type === 'run_query' ? 'has_rows' : 'contains', value: '' } })
      openPop(e, at, key === 'again_when' ? 'again' : 'expect')
    }
    const look = LOOK[text(a.type)] ?? { tone: 'blue' as Tone, icon: <FileText size={15} /> }
    return (
      <Graph>
        <Line>
          <NodeBox type="button" $tone={look.tone} onClick={() => onPathChange(at)}>
            <span className="k">{look.icon}{t('settings.studio.node.call')}</span>
            <span className="v">{text(a.label) || stepSummary(a)}</span>
          </NodeBox>
          <Stub />
          {can.again && (again ? (
            <>
              <TestBox type="button" $on={popAt(at, 'again')} onClick={(e) => openPop(e, at, 'again')} data-node="again">
                <i />{words(text(again.source), text(again.operator) || 'truthy', text(again.value), a)}?
              </TestBox>
              <Stub />
              <Fork>
                <Lane><Pill $tone="green">{t('settings.studio.yes')}</Pill><Stub />
                  <NodeBox type="button" $tone="orange" $on={popAt(at, 'againCall')} onClick={(e) => (a.type === 'call_api' ? openPop(e, at, 'againCall') : onPathChange(at))} data-node="againCall">
                    <span className="k"><RefreshCw size={12} />{t('settings.studio.node.again')}</span>
                    <span className="v">{a.type === 'call_api' ? `${text(a.again_endpoint) || text(a.endpoint)}${list(a.again_binds).map((b) => ` · ${text(b.param)} ${text(b.value ?? b.source)}`).join('')}` : t('settings.studio.node.same')}</span>
                  </NodeBox>
                  <Stub /><EndPill>{exp ? t('settings.studio.node.thenExpect') : t('settings.studio.node.thenOn')}</EndPill>
                </Lane>
                <Lane><Pill $tone="red">{t('settings.studio.no')}</Pill><Stub /><EndPill>{exp ? t('settings.studio.node.thenExpect') : t('settings.studio.node.thenOn')}</EndPill></Lane>
              </Fork>
            </>
          ) : <AddCheck type="button" onClick={add('again_when')} data-add="again"><Plus size={11} />{t('settings.studio.node.addAgain')}</AddCheck>)}
        </Line>
        <Line style={{ marginTop: 18, marginLeft: 60 }}>
          {can.expect && (exp ? (
            <>
              <TestBox type="button" $on={popAt(at, 'expect')} onClick={(e) => openPop(e, at, 'expect')} data-node="expect">
                <i />{t('settings.studio.check.expect')}: {words(text(exp.source), text(exp.operator) || 'truthy', text(exp.value), a)}
              </TestBox>
              <Stub />
              <Fork>
                <Lane><Pill $tone="green">{t('settings.studio.yes')}</Pill><Stub /><EndPill>↓ {nextName}</EndPill></Lane>
                <Lane><Pill $tone="red">{t('settings.studio.no')}</Pill><Stub />
                  <NodeBox type="button" $tone="red" $on={popAt(at, 'stop')} onClick={(e) => openPop(e, at, 'stop')} data-node="stop">
                    <span className="k"><OctagonX size={12} />{t('settings.studio.node.stop')}</span>
                    <span className="v">{text(a.expect_message) || t('settings.studio.node.stopDefault')}</span>
                  </NodeBox>
                </Lane>
              </Fork>
            </>
          ) : <AddCheck type="button" onClick={add('expect')} data-add="expect"><Plus size={11} />{t('settings.studio.node.addExpect')}</AddCheck>)}
        </Line>
      </Graph>
    )
  }

  // a service called from this one: its steps drawn read-only, and the way to open it
  const calledService = (a: Row): ReactNode => {
    const sh = shared?.[text(a.ref)]
    if (!sh) return <EndPill>{shared ? t('settings.studio.node.noService', { id: text(a.ref) }) : '…'}</EndPill>
    const ro = (steps: Row[]): ReactNode => (
      <Line>
        {steps.map((x, k) => {
          const look = LOOK[text(x.type)] ?? { tone: 'blue' as Tone, icon: <FileText size={15} /> }
          return (
            <Line key={`${text(x.id)}-${k}`}>
              <Stub />
              {x.type === 'if' ? (
                <Line>
                  <TestBox as="div"><i />{words(text(((x.condition ?? {}) as Row).source), text(((x.condition ?? {}) as Row).operator) || 'truthy', text(((x.condition ?? {}) as Row).value))}?</TestBox>
                  <Stub />
                  <Fork>
                    <Lane><Pill $tone="green">{t('settings.studio.whenTrue')}</Pill>{ro(list(x.then_steps))}</Lane>
                    <Lane><Pill $tone="red">{t('settings.studio.whenFalse')}</Pill>{ro(list(x.else_steps))}</Lane>
                  </Fork>
                </Line>
              ) : (
                <NodeBox as="div" $tone={look.tone}>
                  <span className="k">{look.icon}{t(`settings.studio.kind.${text(x.type)}`, { defaultValue: text(x.type) })}</span>
                  <span className="v">{text(x.label) || text(x.id)}</span>
                  {stepChecks(x).length > 0 && <span className="m">{stepChecks(x).map((c) => t(`settings.studio.check.${c.kind}`)).join(' · ')}</span>}
                </NodeBox>
              )}
            </Line>
          )
        })}
      </Line>
    )
    return (
      <Graph>
        <Line style={{ marginBottom: 12, gap: 10 }}>
          <EndPill>{t('settings.studio.node.readOnly', { id: text(a.ref) })}</EndPill>
          {onOpenService && <AddCheck type="button" onClick={() => onOpenService(text(a.ref))} data-open-service>{t('settings.studio.node.openService')}</AddCheck>}
        </Line>
        {ro(list(sh.steps))}
      </Graph>
    )
  }

  // the small panel beside the box clicked: just its own fields
  const popBody = (): ReactNode => {
    if (!pop) return null
    const a = resolveAtPath(actions, pop.at)
    if (!a) return null
    const close = () => setPop(null)
    const sourceOpts = (): SearchSelectOption[] => [
      ...answerNames(namesOf(a)).map((n) => ({ value: n.value, label: n.label, mono: n.path })),
      ...(a.type === 'call_api' ? [{ value: 'this.warnings', label: t('settings.screens.afterCall.thisWarnings'), mono: 'this.warnings' }] : []),
      ...(a.type !== 'call_api' ? [{ value: 'this.rows', label: t('settings.studio.node.itsRows'), mono: 'this.rows' }] : []),
      { value: 'this.first_row.', label: t('settings.screens.afterCall.thisRow'), mono: 'this.first_row.…' },
    ]
    const cond = (key: 'again_when' | 'expect' | 'condition', title: string, removable: Row | null) => {
      const c = (a[key] && typeof a[key] === 'object' ? a[key] : { source: '', operator: 'truthy' }) as Row
      const set = (patch: Row) => update(pop.at, { [key]: { ...c, ...patch } })
      const op = text(c.operator) || 'truthy'
      return (
        <PopBox data-pop={key}>
          <b>{title}</b>
          <span className="poplbl">{t('settings.studio.node.field')}</span>
          <SearchSelect value={text(c.source)} options={key === 'condition' ? [] : sourceOpts()} allowCustom onChange={(v) => set({ source: v ?? '' })}
            placeholder={key === 'condition' ? 'INPUT.<name> / <step>.first_row.<col>' : 'this.first_row.…'} />
          <div className="row">
            <div style={{ flex: 1 }}>
              <SearchSelect value={op} options={CONDITION_OPERATORS.map((o) => ({ value: o, label: t(`settings.studio.op.${o}`) }))} onChange={(v) => set({ operator: v || 'truthy' })} />
            </div>
            {takesValue(op) && <div style={{ flex: 1 }}><Input value={text(c.value)} onChange={(e) => set({ value: e.target.value })} placeholder={t('settings.studio.node.value')} /></div>}
          </div>
          <div className="foot">
            {removable ? <button type="button" className="gone" onClick={() => { update(pop.at, removable); close() }}>{t('settings.studio.node.remove')}</button> : <span />}
            <button type="button" className="done" onClick={close}>{t('settings.studio.node.done')}</button>
          </div>
        </PopBox>
      )
    }
    if (pop.node === 'again') return cond('again_when', t('settings.screens.afterCall.againHeading'), { again_when: null, again_endpoint: null, again_binds: null })
    if (pop.node === 'expect') return cond('expect', t('settings.screens.afterCall.expectHeading'), { expect: null, expect_message: null })
    if (pop.node === 'condition') return cond('condition', t('settings.studio.kind.if'), null)
    if (pop.node === 'stop' || pop.node === 'fail') {
      const key = pop.node === 'stop' ? 'expect_message' : 'message'
      return (
        <PopBox data-pop={pop.node}>
          <b>{t('settings.screens.afterCall.elseStop')}</b>
          <span className="poplbl">{t('settings.studio.node.stopHint')}</span>
          <Input value={text(a[key])} onChange={(e) => update(pop.at, { [key]: e.target.value || null })} placeholder={t('settings.screens.afterCall.elseStopPlaceholder')} />
          <div className="foot"><span /><button type="button" className="done" onClick={close}>{t('settings.studio.node.done')}</button></div>
        </PopBox>
      )
    }
    // called again: the endpoint of the same connector and its values
    const meta = (wsConnectors ?? []).find((c) => c.name === text(a.connector))
    const endpoints: SearchSelectOption[] = meta && meta.type === 'api' ? meta.endpoints.map((e) => ({ value: e.name, label: e.label || e.name, mono: e.name })) : []
    const againEndpoint = text(a.again_endpoint)
    return (
      <PopBox data-pop="againCall" style={{ width: 460 }}>
        <b>{t('settings.screens.afterCall.againEndpoint')}</b>
        <SearchSelect sort value={againEndpoint} options={endpoints} anyLabel={t('settings.screens.afterCall.sameEndpoint')}
          onChange={(v) => update(pop.at, { again_endpoint: v || null, ...(v ? {} : { again_binds: null }) })} />
        {againEndpoint && (
          <ParamBindList value={list(a.again_binds) as unknown as ParamBind[]} onChange={(nx) => update(pop.at, { again_binds: nx.length ? nx : null })}
            sourceOptions={[]} paramOptions={targetParamOptions({ type: 'call_api', connector: text(a.connector), endpoint: againEndpoint }, wsConnectors, text(a.connector))} />
        )}
        <div className="foot"><span /><button type="button" className="done" onClick={close}>{t('settings.studio.node.done')}</button></div>
      </PopBox>
    )
  }

  const card = (a: Row, at: ActionPath): ReactNode => {
    const kind = text(a.type)
    const look = LOOK[kind] ?? { tone: 'blue' as Tone, icon: <FileText size={15} /> }
    return (
      <Card type="button" $tone={look.tone} $on={pathEquals(path, at)}
        onClick={(e) => { onPathChange(at); if (a.type === 'if') openPop(e, at, 'condition'); else if (a.type === 'fail') openPop(e, at, 'fail') }}>
        <span className="kind"><span className="chip">{look.icon}</span>{t(`settings.studio.kind.${kind}`, { defaultValue: kind })}</span>
        <span className="name">{text(a.label) || text(a.id)}</span>
        <span className="what">{stepSummary(a)}{stepChecks(a).map((c) => ` · ${t(`settings.studio.check.${c.kind}`)}`).join('')}</span>
        <span className="gone" role="button" tabIndex={-1} title={t('common.delete')}
          onKeyDown={(e) => { if (e.key === 'Enter') { e.stopPropagation(); remove(at) } }}
          onClick={(e) => { e.stopPropagation(); remove(at) }}><Trash2 size={13} /></span>
      </Card>
    )
  }
  // a list of steps: link, step, link, step… and a last link (where the next one goes)
  const sequence = (steps: Row[], parent: ActionPath, field: Field | null): ReactNode => (
    <Line>
      {steps.map((a, i) => {
        const at: ActionPath = field == null ? [{ field: null, i }] : [...parent, { field, i }]
        return <Line key={`${text(a.id)}-${i}`}>{link(parent, field, i)}{step(a, at)}</Line>
      })}
      {link(parent, field, steps.length)}
    </Line>
  )
  const list = (v: unknown): Row[] => (Array.isArray(v) ? (v as Row[]) : [])
  const step = (a: Row, at: ActionPath): ReactNode => {
    if (a.type === 'if') {
      return (
        <Line>
          {card(a, at)}
          <Fork>
            <Lane><Pill $tone="green">{t('settings.studio.whenTrue')}</Pill>{sequence(list(a.then_steps), at, 'then_steps')}</Lane>
            <Lane><Pill $tone="red">{t('settings.studio.whenFalse')}</Pill>{sequence(list(a.else_steps), at, 'else_steps')}</Lane>
          </Fork>
        </Line>
      )
    }
    if (a.type === 'loop' || a.type === 'chain') {
      return <Frame>{card(a, at)}{sequence(list(a.steps), at, 'steps')}</Frame>
    }
    return card(a, at)
  }

  return (
    <FlowCanvas zoomKey="service">
      {/* the service's own steps one under the other; what is nested (a branch, a loop) unfolds under its step */}
      <Column>
        <EndRow>
          <End type="button" $on={!path || path.length === 0} onClick={() => onPathChange(null)} style={{ borderRadius: radius.lg, flexWrap: 'wrap' }}>
            <Play size={15} /> {t('settings.studio.start')}{inputs.length > 0 && <small>{inputs.join(', ')}</small>}
          </End>
        </EndRow>
        {actions.map((a, i) => <div key={`${text(a.id)}-${i}`}>{vlink(i)}{block(a, i)}</div>)}
        {vlink(actions.length)}
        <EndRow>
          <End type="button" as="div" style={{ cursor: 'default', background: colors.green.bg, borderColor: colors.green.border, borderRadius: radius.lg }}>
            <Flag size={15} /> {t('settings.studio.answer')}{returned.length > 0 && <small>{returned.join(', ')}</small>}
          </End>
        </EndRow>
      </Column>
      {pop && <PortalPanel triggerRef={anchor} onDismiss={() => setPop(null)} minWidth={320} maxWidth={520} roomBelow={260}>{popBody()}</PortalPanel>}
    </FlowCanvas>
  )
}
