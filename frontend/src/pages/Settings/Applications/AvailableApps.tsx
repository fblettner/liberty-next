// Liberty → Overview, "Available applications": a card per application of the delivery not installed here — its
// cover, its name, its state (ready to install, or not in the licence), its pitch and its size, as its catalogue and
// the delivery say (GET /admin/applications). A click opens its page (ApplicationPage.tsx), Back returns here.
import { useTranslation } from 'react-i18next'
import styled from '@emotion/styled'
import { Tag } from '../../../common'
import { figureLines, libraryText, stateTone, type AppLine, type LibraryEntry } from '../../../services/applications'
import { colors, fontSize, fonts, radius } from '../../../theme'
import { AppCover } from './AppCover'

export const Cards = styled.div`display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 14px;`
export const Card = styled.button`
  display: flex; flex-direction: column; text-align: left; cursor: pointer; padding: 0; overflow: hidden; font-family: ${fonts.sans};
  border-radius: ${radius.lg}; border: 1px solid ${colors.border}; background: var(--bg-modal); transition: border-color 0.15s, transform 0.15s;
  &:hover { border-color: ${colors.blue.border}; transform: translateY(-1px); }
  &:focus-visible { outline: 2px solid ${colors.blue.border}; outline-offset: 2px; }
  & .body { display: flex; flex-direction: column; gap: 8px; padding: 12px 14px 14px; flex: 1; }
  & .name { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; font-size: ${fontSize.md}; font-weight: 600; color: ${colors.text.primary}; }
  & .pitch { font-size: ${fontSize.sm}; color: ${colors.text.secondary}; line-height: 1.45; flex: 1; }
  & .size { align-self: flex-start; font-size: ${fontSize.micro}; color: ${colors.text.muted}; padding: 2px 8px; border-radius: 999px;
    border: 1px solid ${colors.border}; font-variant-numeric: tabular-nums; }
`

/** The size of an application in a few words: its first figures (``12 screens · 3 jobs``). */
export function useSizeLine() {
  const { t } = useTranslation()
  return (figures: Record<string, number>, max = 3) =>
    figureLines(figures, max).map((f) => t(`appStore.count.${f.key}`, { count: f.n })).join(' · ')
}

export function AvailableApps({ lines, onOpen }: { lines: AppLine[]; onOpen: (app: string) => void }) {
  const { t } = useTranslation()
  const size = useSizeLine()
  return (
    <Cards>
      {lines.map((line) => {
        const said = size(line.figures)
        return (
          <Card key={line.app} type="button" onClick={() => onOpen(line.app)} data-app-available={line.app}>
            <AppCover app={line.app} file={line.catalog?.cover} alt={line.label} />
            <div className="body">
              <div className="name">{line.label}<Tag $tone={stateTone(line.state)} $sans>{t(`appStore.state.${line.state}`)}</Tag></div>
              <div className="pitch">{line.catalog?.pitch || t('appStore.noPitch')}</div>
              {said && <span className="size">{said}</span>}
            </div>
          </Card>
        )
      })}
    </Cards>
  )
}

/** The library's applications not installed here (packages kept in <config>/../packages): a card each, its version and
 *  who makes it; a click checks it for an import (ImportAppModal). */
export function LibraryApps({ entries, onPick }: { entries: LibraryEntry[]; onPick: (file: string) => void }) {
  const { t, i18n } = useTranslation()
  const size = useSizeLine()
  return (
    <Cards>
      {entries.map((e) => {
        const text = libraryText(e, i18n.language)
        const said = size(e.figures)
        return (
          <Card key={e.file} type="button" onClick={() => onPick(e.file)} data-app-library={e.app}>
            <AppCover app={e.app} file={null} alt={text.label} />
            <div className="body">
              <div className="name">{text.label}<Tag $tone="purple" $sans>{t('appPackage.packageTag', { version: e.version || '—' })}</Tag></div>
              <div className="pitch">{text.pitch || t('appStore.noPitch')}{e.author ? ` — ${e.author}` : ''}</div>
              {said && <span className="size">{said}</span>}
            </div>
          </Card>
        )
      })}
    </Cards>
  )
}
