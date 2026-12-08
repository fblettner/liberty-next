// Bundle Monaco with the app — no runtime CDN fetch. Imported for its side
// effects from the Settings page only, so monaco-editor lands in that page's
// lazy chunk (not the entry bundle). We pull in just the editor API (Monaco 0.56+: its supported entry points
// under `monaco-editor/…` — `editor/editor.api`, `languages/definitions/<language>/register`) + the `ini`
// basic language (the RawEditor's mode), `sql` (the per-query SQL editor in
// the connector builder, Phase 7), and `markdown` (the custom-report template
// body editor, Phase 4b) — every other basic language / JSON-CSS-HTML-TS mode
// is left out. Vite turns `?worker` into a separate worker bundle; only the
// core editor worker is needed.
import * as monaco from 'monaco-editor/editor/editor.api'
import 'monaco-editor/languages/definitions/ini/register'
import 'monaco-editor/languages/definitions/sql/register'
import 'monaco-editor/languages/definitions/markdown/register'
import 'monaco-editor/languages/definitions/xml/register'   // a record's XML field (format xml)
import { loader } from '@monaco-editor/react'
import EditorWorker from 'monaco-editor/editor/editor.worker?worker'

self.MonacoEnvironment = {
  getWorker: () => new EditorWorker(),
}

loader.config({ monaco })
