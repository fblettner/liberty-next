// A place files are dropped on — as every file tool does: drag files or whole folders from the computer onto it, a
// clear frame says "drop here", and each file comes with its folders ("invoices/2026/a.pdf"). `pickFiles` opens the
// computer's own picker for the same (the button beside it). Shared by the pages (sdk.ui.DropZone, page contract 20).
//
//   <DropZone onFiles={(items) => upload(items)} label="Drop files here to put them in Outbound">…the list…</DropZone>
import styled from '@emotion/styled'
import { useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { colors, fontSize, fonts, radius } from '../theme'
import type { UploadItem } from '../api/client'

const Area = styled.div<{ $over: boolean }>`position: relative; min-height: 0; display: flex; flex-direction: column;
  outline: ${(p) => (p.$over ? `2px dashed ${colors.blue.main}` : 'none')}; outline-offset: -4px; border-radius: ${radius.lg};`
const Over = styled.div`position: absolute; inset: 0; z-index: 5; display: grid; place-items: center; pointer-events: none;
  background: ${colors.blue.bg}; border-radius: ${radius.lg}; backdrop-filter: blur(2px);
  & .b { display: flex; flex-direction: column; align-items: center; gap: 8px; font-family: ${fonts.sans}; color: ${colors.blue.main}; }
  & .b b { font-size: ${fontSize.lg}; } & .b span { font-size: ${fontSize.sm}; color: ${colors.text.secondary}; }
  & .arrow { width: 46px; height: 46px; border-radius: 50%; display: grid; place-items: center; border: 2px solid ${colors.blue.main};
    font-size: 24px; animation: dz-bob 1s ease-in-out infinite alternate; }
  @keyframes dz-bob { from { transform: translateY(-3px); } to { transform: translateY(3px); } }
  @media (prefers-reduced-motion: reduce) { & .arrow { animation: none; } }`

type Entry = { isFile: boolean; isDirectory: boolean; fullPath: string; file?: (ok: (f: File) => void, ko: (e: unknown) => void) => void;
  createReader?: () => { readEntries: (ok: (e: Entry[]) => void, ko: (e: unknown) => void) => void } }

/** every file under a dropped entry, with its path from the drop ("folder/sub/a.pdf") */
async function filesOf(entry: Entry): Promise<UploadItem[]> {
  if (entry.isFile && entry.file) {
    const file = await new Promise<File>((ok, ko) => entry.file!(ok, ko))
    return [{ file, path: entry.fullPath.replace(/^\/+/, '') || file.name }]
  }
  if (!entry.isDirectory || !entry.createReader) return []
  const reader = entry.createReader()
  const all: Entry[] = []
  // readEntries answers by batches (100 in Chrome): read until it answers none
  for (;;) {
    const batch = await new Promise<Entry[]>((ok, ko) => reader.readEntries(ok, ko))
    if (!batch.length) break
    all.push(...batch)
  }
  return (await Promise.all(all.map(filesOf))).flat()
}

/** the files a drop holds — folders walked — with their paths */
export async function droppedFiles(data: DataTransfer): Promise<UploadItem[]> {
  const items = Array.from(data.items ?? [])
  const entries = items.map((i) => (i.kind === 'file' && 'webkitGetAsEntry' in i ? (i as unknown as { webkitGetAsEntry: () => Entry | null }).webkitGetAsEntry() : null))
  if (entries.some(Boolean)) return (await Promise.all(entries.filter((e): e is Entry => !!e).map(filesOf))).flat()
  return Array.from(data.files ?? []).map((file) => ({ file, path: file.name }))
}

/** the computer's own picker: files (several), or a folder with what it holds */
export function pickFiles(opts: { folder?: boolean; accept?: string } = {}): Promise<UploadItem[]> {
  return new Promise((resolve) => {
    const input = document.createElement('input')
    input.type = 'file'
    input.multiple = true
    if (opts.accept) input.accept = opts.accept
    if (opts.folder) input.setAttribute('webkitdirectory', '')
    input.onchange = () => resolve(Array.from(input.files ?? []).map((file) => ({ file, path: (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name })))
    input.click()
  })
}

export interface DropZoneProps {
  /** what was dropped, folders walked; nothing when *disabled* */
  onFiles: (items: UploadItem[]) => void
  /** the words of the frame shown while files are dragged over it ("Drop to put them in Outbound") */
  label: ReactNode
  /** a line under it (what happens to a file of the same name…) */
  hint?: ReactNode
  disabled?: boolean
  children?: ReactNode
  style?: CSSProperties
}

export function DropZone({ onFiles, label, hint, disabled, children, style }: DropZoneProps) {
  const [over, setOver] = useState(false)
  // dragenter / dragleave fire on every child crossed: count them, the frame goes when the last one is left
  const depth = useRef(0)
  const isFiles = (e: React.DragEvent) => Array.from(e.dataTransfer?.types ?? []).includes('Files')
  return (
    <Area $over={over && !disabled} style={style} data-drop-zone
      onDragEnter={(e) => { if (!isFiles(e) || disabled) return; e.preventDefault(); depth.current += 1; setOver(true) }}
      onDragOver={(e) => { if (!isFiles(e) || disabled) return; e.preventDefault(); e.dataTransfer.dropEffect = 'copy' }}
      onDragLeave={(e) => { if (!isFiles(e) || disabled) return; depth.current = Math.max(0, depth.current - 1); if (!depth.current) setOver(false) }}
      onDrop={(e) => {
        if (!isFiles(e) || disabled) return
        e.preventDefault(); depth.current = 0; setOver(false)
        void droppedFiles(e.dataTransfer).then((items) => { if (items.length) onFiles(items) })
      }}>
      {children}
      {over && !disabled && <Over><div className="b"><div className="arrow">↓</div><b>{label}</b>{hint && <span>{hint}</span>}</div></Over>}
    </Area>
  )
}
