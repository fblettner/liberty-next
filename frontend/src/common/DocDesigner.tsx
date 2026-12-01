// A document designer's frame — a document made of ordered sections (a PDF template, a report): the settings of the
// whole document in a strip on top, its sections in order on the left (picked, dragged to another place, removed,
// added from a palette), what it gives in the middle (a preview, often a PdfView), the picked section's settings on
// the right. It knows nothing of what a section is: the page hands it the sections and draws the rest.
import styled from '@emotion/styled'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { GripVertical, Trash2 } from 'lucide-react'
import { colors, fonts, fontSize, radius } from '../theme'

export interface DesignerSection {
  id: string
  title: ReactNode
  /** what it holds, in a few words */
  sub?: ReactNode
  /** may be removed (a section the document cannot lack: false) */
  removable?: boolean
  /** marked: a problem in it */
  bad?: boolean
}
export interface DesignerPaletteItem { id: string; label: ReactNode; hint?: string }

const Frame = styled.div`display: flex; flex-direction: column; gap: 12px; flex: 1; min-height: 0; font-family: ${fonts.sans};`
const Strip = styled.div`display: flex; flex-wrap: wrap; align-items: center; gap: 10px 22px; padding: 9px 16px; border: 1px solid ${colors.border};
  border-radius: ${radius.lg}; background: ${colors.bg.card}; font-size: ${fontSize.sm}; color: ${colors.text.secondary};`
const Cols = styled.div`display: flex; gap: 12px; flex: 1; min-height: 0; align-items: stretch;`
const Side = styled.div<{ $w: number }>`width: ${(p) => p.$w}px; flex: none; display: flex; flex-direction: column; min-height: 0; border: 1px solid ${colors.border};
  border-radius: ${radius.lg}; background: ${colors.bg.card}; overflow: hidden;`
const Head = styled.div`padding: 11px 14px; border-bottom: 1px solid ${colors.border}; display: flex; align-items: baseline; gap: 10px;
  & .k { font-size: 11px; font-weight: 700; letter-spacing: .07em; text-transform: uppercase; color: ${colors.blue.main}; }
  & .s { font-size: 12px; color: ${colors.text.muted}; }`
const List = styled.div`display: flex; flex-direction: column; gap: 6px; padding: 10px; overflow: auto; min-height: 0;`
const Sec = styled.div<{ $on: boolean; $over: boolean; $bad?: boolean }>`display: flex; align-items: center; gap: 8px; padding: 8px 8px 8px 6px; border-radius: 10px; cursor: pointer;
  border: 1px solid ${(p) => (p.$on ? colors.blue.main : p.$bad ? colors.red.border : colors.border)};
  background: ${(p) => (p.$on ? colors.blue.bg : 'var(--hover-subtle)')};
  ${(p) => (p.$over ? `box-shadow: 0 -3px 0 0 ${colors.blue.main};` : '')}
  & .g { color: ${colors.text.muted}; cursor: grab; display: grid; } & .t { flex: 1; min-width: 0; }
  & .t b { display: block; font-size: 12.8px; font-weight: 600; color: ${colors.text.primary}; }
  & .t small { display: block; font-size: 11.3px; color: ${colors.text.muted}; margin-top: 2px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  & .x { border: 0; background: transparent; color: ${colors.text.muted}; cursor: pointer; display: grid; padding: 3px; border-radius: 6px; }
  & .x:hover { color: ${colors.red.main}; background: ${colors.red.bg}; }`
const Sub = styled.div`font-size: 10.5px; font-weight: 700; letter-spacing: .07em; text-transform: uppercase; color: ${colors.text.muted}; margin: 10px 4px 2px;`
const Pal = styled.div`display: grid; grid-template-columns: 1fr 1fr; gap: 6px;
  & button { border: 1px dashed ${colors.border}; border-radius: 8px; padding: 6px 8px; font: inherit; font-size: 11.8px; text-align: left; background: transparent;
    color: ${colors.text.secondary}; cursor: pointer; } & button:hover { border-color: ${colors.blue.border}; color: ${colors.blue.main}; }`
const Mid = styled.div`flex: 1; min-width: 0; display: flex; flex-direction: column; min-height: 0; border: 1px solid ${colors.border}; border-radius: ${radius.lg};
  background: ${colors.bg.card}; overflow: hidden;`
const Empty = styled.div`padding: 40px 16px; text-align: center; color: ${colors.text.muted}; font-size: 13px;`

export interface DocDesignerProps {
  /** the whole document's settings, in a strip above (style, colours, numbers…) */
  strip?: ReactNode
  sections: DesignerSection[]
  /** the section picked (its id); none on arrival */
  picked: string | null
  onPick: (id: string) => void
  /** a section dragged from *from* to *to* (indexes) */
  onMove?: (from: number, to: number) => void
  onRemove?: (id: string) => void
  /** the sections that may be added */
  palette?: DesignerPaletteItem[]
  onAdd?: (id: string) => void
  /** the middle: what the document gives (a PdfView) and its own bar */
  preview: ReactNode
  /** the picked section's settings; *inspectorTitle* / *inspectorSub* head them */
  inspector?: ReactNode
  inspectorTitle?: ReactNode
  inspectorSub?: ReactNode
  /** the sections' list width and the settings' width */
  listWidth?: number
  inspectorWidth?: number
}

export function DocDesigner({ strip, sections, picked, onPick, onMove, onRemove, palette, onAdd, preview, inspector, inspectorTitle, inspectorSub,
  listWidth = 280, inspectorWidth = 400 }: DocDesignerProps) {
  const { t } = useTranslation()
  const [drag, setDrag] = useState<number | null>(null)
  const [over, setOver] = useState<number | null>(null)
  const drop = (to: number) => {
    if (drag != null && onMove && drag !== to) onMove(drag, to > drag ? to - 1 : to)
    setDrag(null); setOver(null)
  }
  return (
    <Frame data-doc-designer>
      {strip && <Strip data-designer-strip>{strip}</Strip>}
      <Cols>
        <Side $w={listWidth}>
          <List onDragOver={(e) => { if (drag != null) e.preventDefault() }} onDrop={() => drop(sections.length)}>
            <Sub style={{ marginTop: 0 }}>{t('docDesigner.sections')}</Sub>
            {sections.map((s, i) => (
              <Sec key={s.id} $on={picked === s.id} $over={over === i && drag !== i} $bad={s.bad} onClick={() => onPick(s.id)} data-section={s.id}
                draggable={!!onMove} onDragStart={(e) => { setDrag(i); e.dataTransfer.effectAllowed = 'move' }} onDragEnd={() => { setDrag(null); setOver(null) }}
                onDragOver={(e) => { if (drag != null) { e.preventDefault(); e.stopPropagation(); setOver(i) } }} onDrop={(e) => { e.stopPropagation(); drop(i) }}>
                {onMove && <span className="g" title={t('docDesigner.drag')}><GripVertical size={14} /></span>}
                <span className="t"><b>{s.title}</b>{s.sub && <small>{s.sub}</small>}</span>
                {onRemove && s.removable !== false && (
                  <button type="button" className="x" title={t('docDesigner.remove')} aria-label={t('docDesigner.remove')}
                    onClick={(e) => { e.stopPropagation(); onRemove(s.id) }}><Trash2 size={13} /></button>)}
              </Sec>))}
            {palette && palette.length > 0 && onAdd && (
              <>
                <Sub>{t('docDesigner.add')}</Sub>
                <Pal>{palette.map((p) => <button key={p.id} type="button" title={p.hint} onClick={() => onAdd(p.id)} data-add-section={p.id}>+ {p.label}</button>)}</Pal>
              </>)}
          </List>
        </Side>
        <Mid>{preview}</Mid>
        <Side $w={inspectorWidth}>
          {inspector ? (
            <>
              {(inspectorTitle || inspectorSub) && <Head><span className="k">{inspectorTitle}</span>{inspectorSub && <span className="s">{inspectorSub}</span>}</Head>}
              <div style={{ overflow: 'auto', minHeight: 0, flex: 1 }}>{inspector}</div>
            </>
          ) : <Empty>{t('docDesigner.pick')}</Empty>}
        </Side>
      </Cols>
    </Frame>
  )
}
