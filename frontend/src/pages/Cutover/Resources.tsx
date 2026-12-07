// The plan's resources — the project's people: searched, filtered by organisation, how each is told when a task of
// theirs may start; the picked one changed beside (ResourcePanel). The names the tasks hold become resources in one
// click, each linked to the Liberty user it is.
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Banner, Button, Input, SearchSelect } from '../../common'
import { colors, fontSize } from '../../theme'
import { filterResources, orgRole, type CutoverApi, type Person, type Resource, type Task } from '../../services/cutover'
import { Box, errorOf, Line, Table, Tag, ToldMark } from './parts'
import ResourcePanel from './ResourcePanel'

const Split = styled.div<{ $editing: boolean }>`display: grid; grid-template-columns: minmax(0, 1fr) ${(p) => (p.$editing ? 'minmax(440px, 560px)' : '360px')}; gap: 12px; min-height: 0; flex: 1;
  @media (max-width: 1200px) { grid-template-columns: 1fr; }`
const Toolbar = styled.div`display: flex; gap: 8px; align-items: center; flex-wrap: wrap; padding: 8px 14px; border-bottom: 1px solid ${colors.border}; & > .f { min-width: 190px; } & > .s { flex: 1; min-width: 200px; }`

/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Resources({ api, d, fr, people, mayChange, reload, onTask }: {
  api: CutoverApi; d: any; fr: boolean; people: Person[]; mayChange: boolean; reload: () => void; onTask: (x: Task) => void
}) {
  const { t } = useTranslation()
  const planId = d.plan.id as number
  const [list, setList] = useState<Resource[]>([])
  const [fromTasks, setFromTasks] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [picked, setPicked] = useState<Resource | null>(null)
  const [busy, setBusy] = useState(false)
  const [q, setQ] = useState('')
  const [org, setOrg] = useState('')
  // the list read again (the plan changed: a rename, a task saved); the picked one kept by its id — or *keep*, just saved
  const load = useCallback((keep?: number) => {
    api.resources(planId).then((x) => {
      setList(x.resources)
      setFromTasks(x.from_tasks)
      setPicked((p) => {
        const id = keep ?? p?.id
        return id != null ? x.resources.find((r) => r.id === id) ?? null : p
      })
      setError(null)
    }).catch((e) => setError(errorOf(e)))
  }, [api, planId])
  useEffect(() => { load() }, [load, d])
  const organisations = [...new Set(list.map((r) => (r.organisation ?? '').trim()).filter(Boolean))].sort((a, b) => a.localeCompare(b, undefined, { sensitivity: 'base' }))
  const shown = filterResources(list, { q, organisation: org })
  const take = () => {
    setBusy(true)
    setNotice(null)
    api.fromTasks(planId).then((r) => { setNotice(t('cutover.res.fromTasksDone', { n: r.created, linked: r.linked })); reload(); load() })
      .catch((e) => setError(errorOf(e))).finally(() => setBusy(false))
  }
  const editing = !!picked
  const userName = (u: string | null | undefined) => people.find((x) => x.username === u)?.name || ''
  return (
    <Split $editing={editing} data-co-resources={list.length}>
      <Box>
        <Toolbar data-co-res-filters>
          <div className="s"><Input value={q} placeholder={t('cutover.res.search')} onChange={(e) => setQ(e.target.value)} /></div>
          {(organisations.length > 0 || org) && <div className="f" data-co-filter="organisation"><SearchSelect value={org} clearable placeholder={t('cutover.res.allOrgs')} options={organisations.map((x) => ({ value: x, label: x }))} onChange={(v) => setOrg(v ?? '')} /></div>}
          <span style={{ color: colors.text.muted, fontSize: fontSize.sm }}>{shown.length}</span>
          {mayChange && <Button $size="sm" $variant="ghost" data-co-res-add onClick={() => setPicked({ name: '' })}>{t('cutover.res.add')}</Button>}
          {mayChange && fromTasks > 0 && <Button $size="sm" $variant="ghost" disabled={busy} title={t('cutover.res.fromTasksHint')} onClick={take} data-co-res-take>{t('cutover.res.fromTasks', { n: fromTasks })}</Button>}
        </Toolbar>
        {error && <div style={{ padding: '8px 14px 0' }}><Banner $tone="error">{error}</Banner></div>}
        {notice && <div style={{ padding: '8px 14px 0' }}><Banner $tone="ok" data-co-res-notice>{notice}</Banner></div>}
        <div style={{ overflow: 'auto', minHeight: 0, flex: 1 }}>
          {list.length === 0 ? <div style={{ padding: 14 }}><Line>{t('cutover.res.none')}</Line></div> : (
            <Table data-co-res-list><thead><tr><th>{t('cutover.res.col.name')}</th>{!editing && <><th>{t('cutover.res.col.org')}</th><th>{t('cutover.res.col.email')}</th></>}
              <th>{t('cutover.res.col.user')}</th><th className="num">{t('cutover.res.col.tasks')}</th><th>{t('cutover.res.col.told')}</th></tr></thead>
              <tbody>{shown.map((r) => (
                <tr key={r.id} className={`row${picked?.id === r.id ? ' pick' : ''}`} onClick={() => setPicked(r)} data-co-res={r.name}>
                  <td style={{ fontWeight: 600 }}>{r.name}
                    {editing && orgRole(r) && <div className="muted" style={{ fontSize: fontSize.micro, fontWeight: 400, marginTop: 2 }}>{orgRole(r)}</div>}</td>
                  {!editing && <><td className="muted">{orgRole(r)}</td><td className="muted">{r.email ?? ''}</td></>}
                  <td>{r.username ? <Tag $tone="blue" title={userName(r.username)}>{r.username}</Tag> : <span className="muted">{t('cutover.res.notLinked')}</span>}</td>
                  <td className="num" title={`${t('cutover.res.uses.owner')} · ${t('cutover.res.uses.referent')} · ${t('cutover.res.uses.contributor')}`}>
                    {r.uses ? `${r.uses.owner} · ${r.uses.referent} · ${r.uses.contributor}` : ''}</td>
                  <td>{r.told && <ToldMark told={r.told} label={t(`cutover.res.told.${r.told}`)} />}</td>
                </tr>))}</tbody></Table>)}
        </div>
      </Box>
      {picked ? <ResourcePanel api={api} d={d} fr={fr} people={people} organisations={organisations} resource={picked} mayChange={mayChange} onTask={onTask}
        onSaved={(id, renamed) => { setNotice(renamed ? t('cutover.res.renamed', { n: renamed }) : null); reload(); load(id) }}
        onRemoved={() => { setPicked(null); reload(); load() }} onClose={() => setPicked(null)} />
        : <Box><div style={{ padding: 14 }}><Line>{t('cutover.res.pick')}</Line></div></Box>}
    </Split>
  )
}
