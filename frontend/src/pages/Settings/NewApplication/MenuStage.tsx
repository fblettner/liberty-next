// New application → 5 · Menu: one entry per screen, in the order given here (up / down), each at the top or in a folder.
// The menu is named after the application.
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { ArrowDown, ArrowUp, Folder, FolderPlus, LayoutGrid, Trash2 } from 'lucide-react'
import { Button, Hint, Input, SearchSelect, SectionTitle, useModals, useOtherLanguages } from '../../../common'
import { folderId, menuOrder, moved, screenIdOf } from '../../../services/newApplication'
import type { DraftProblem, NewAppDraft } from '../../../types/newApplication'
import { colors, fontSize, fonts, radius } from '../../../theme'
import ProblemLines from './ProblemLines'
import { problemText } from './problems'

const Lines = styled.div`display: flex; flex-direction: column; gap: 4px; max-width: 980px;`
const Line = styled.div`
  display: grid; grid-template-columns: 22px minmax(160px, 1fr) minmax(180px, 260px) auto; gap: 8px; align-items: center;
  padding: 5px 8px; border: 1px solid ${colors.border}; border-radius: ${radius.md}; font-family: ${fonts.sans}; font-size: ${fontSize.sm};
  & .id { color: ${colors.text.muted}; font-family: ${fonts.mono}; margin-left: 8px; }
  & .moves { display: inline-flex; gap: 2px; }
`
const FolderLine = styled.div<{ $n: number }>`
  display: grid; grid-template-columns: 22px repeat(${(p) => p.$n}, minmax(150px, 240px)) auto; gap: 8px; align-items: center; max-width: 980px;
  color: ${colors.text.secondary};
`
const Root = styled.div`font-family: ${fonts.sans}; font-size: ${fontSize.md}; font-weight: 600; color: ${colors.text.primary};`

export default function MenuStage({ draft, update, problems }: {
  draft: NewAppDraft; update: (fn: (d: NewAppDraft) => NewAppDraft) => void; problems: DraftProblem[]
}) {
  const { t } = useTranslation()
  const modals = useModals()
  const others = useOtherLanguages()
  const entries = menuOrder(draft)
  const setMenu = (fn: (m: NewAppDraft['menu']) => NewAppDraft['menu']) => update((d) => ({ ...d, menu: fn(d.menu) }))
  const move = (id: string, delta: number) => setMenu((m) => ({ ...m, order: moved(entries.map((x) => x.id), id, delta) }))
  const addFolder = async () => {
    const label = (await modals.prompt({ title: t('newApp.menu.addFolder'), message: t('newApp.menu.folderPrompt') }))?.trim()
    if (!label) return
    const taken = [...entries.map(screenIdOf), ...draft.menu.folders.map((f) => f.id)]
    setMenu((m) => ({ ...m, folders: [...m.folders, { id: folderId(label, taken), label, l: {} }] }))
  }
  const setFolder = (id: string, patch: Partial<NewAppDraft['menu']['folders'][number]>) =>
    setMenu((m) => ({ ...m, folders: m.folders.map((f) => (f.id === id ? { ...f, ...patch } : f)) }))
  const removeFolder = (id: string) => setMenu((m) => ({
    ...m, folders: m.folders.filter((f) => f.id !== id),
    folderOf: Object.fromEntries(Object.entries(m.folderOf).filter(([, f]) => f !== id)),
  }))
  const folderOptions = [{ value: '', label: t('newApp.menu.atTop') }, ...draft.menu.folders.map((f) => ({ value: f.id, label: f.label || f.id, mono: f.id }))]
  const said = problems.filter((p) => p.stage === 'menu').map((p) => problemText(t, p))

  return (
    <>
      <Root><Folder size={15} style={{ verticalAlign: -2, marginRight: 6 }} />{draft.label.trim() || t('newApp.stage.noName')}</Root>
      {entries.length ? (
        <Lines data-new-app-menu>
          {entries.map((x, i) => (
            <Line key={x.id}>
              <LayoutGrid size={14} color={colors.text.muted} />
              <span>{x.label || x.name}<span className="id">{screenIdOf(x)}</span></span>
              <SearchSelect value={draft.menu.folderOf[x.id] ?? ''} options={folderOptions}
                onChange={(v) => setMenu((m) => ({ ...m, folderOf: { ...m.folderOf, [x.id]: v } }))} />
              <span className="moves">
                <Button $variant="ghost" $size="sm" disabled={i === 0} title={t('newApp.menu.up')} onClick={() => move(x.id, -1)}><ArrowUp size={13} /></Button>
                <Button $variant="ghost" $size="sm" disabled={i === entries.length - 1} title={t('newApp.menu.down')} onClick={() => move(x.id, 1)}><ArrowDown size={13} /></Button>
              </span>
            </Line>
          ))}
        </Lines>
      ) : <Hint>{t('newApp.menu.noScreen')}</Hint>}
      <SectionTitle tone="muted">{t('newApp.menu.foldersTitle')}</SectionTitle>
      {draft.menu.folders.map((f) => (
        <FolderLine key={f.id} $n={1 + others.length}>
          <Folder size={14} />
          <Input value={f.label} onChange={(e) => setFolder(f.id, { label: e.target.value })} />
          {others.map((lang) => (
            <Input key={lang} value={f.l[lang] ?? ''} placeholder={`${lang.toUpperCase()} · ${f.label}`} onChange={(e) => setFolder(f.id, { l: { ...f.l, [lang]: e.target.value } })} />
          ))}
          <Button $variant="ghost" $size="sm" title={t('common.remove')} onClick={() => removeFolder(f.id)}><Trash2 size={13} /></Button>
        </FolderLine>
      ))}
      <div><Button $variant="ghost" $size="sm" onClick={() => void addFolder()}><FolderPlus size={13} /> {t('newApp.menu.addFolder')}</Button></div>
      {said.length > 0 && <ProblemLines lines={said} />}
    </>
  )
}
