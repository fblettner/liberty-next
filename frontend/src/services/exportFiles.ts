// The files an API connector's export wrote (POST /admin/config/api/export, the assistant's "files" card):
// a path that may name folders, text or base64 content — handed to the browser one download each.
import { saveBlob } from '../api/client'

export interface ExportFile {
  path: string
  content: string
  encoding?: 'text' | 'base64'
}

/** The name the browser saves a file under: the last part of its path (a download has no folder). */
export function fileName(path: string): string {
  const parts = path.split('/').filter(Boolean)
  return parts[parts.length - 1] ?? path
}

/** A file's bytes: its text as it is, base64 decoded. */
export function fileBytes(file: ExportFile): string | Uint8Array<ArrayBuffer> {
  if (file.encoding !== 'base64') return file.content
  const raw = atob(file.content)
  const out = new Uint8Array(raw.length)
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i)
  return out
}

/** The type a file is saved with, from its extension. */
export function fileType(path: string): string {
  const ext = fileName(path).split('.').pop()?.toLowerCase()
  return ext === 'xml' ? 'application/xml' : ext === 'json' ? 'application/json' : ext === 'zip' ? 'application/zip'
    : ext === 'txt' ? 'text/plain' : 'application/octet-stream'
}

/** Hand *files* to the browser, one download each. */
export function downloadFiles(files: ExportFile[]): void {
  for (const f of files) saveBlob(new Blob([fileBytes(f)], { type: fileType(f.path) }), fileName(f.path))
}
