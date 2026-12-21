// The package sources as Liberty Next → Applications shows them (GET /admin/applications/sources, liberty/app_sources.py): what
// each source offers that this installation does not have yet. No React here.

export interface SourcePackage {
  app: string; version: string; kind: 'zip' | 'folder'; path: string; repository: string; label: string; size: number
  /** against this installation: not installed here, a newer / older version than the installed one, that one */
  state: 'new' | 'newer' | 'older' | 'installed' | 'unknown'
  installed_version: string | null
  /** that version is in the library already */
  kept: boolean
  /** false: a licensed application the licence does not cover; null: not known before it is taken */
  covered: boolean | null
}
export interface SourceListing {
  source: string; kind: 'github' | 'nomalms'; repositories: string[]; error: string | null; note: string | null
  packages: SourcePackage[]
}

/** What is worth offering: per source and application, its highest version — when it is not installed here or newer
 *  than the installed one, and not in the library already (the library's sections offer that one). */
export function sourceOffers(sources: SourceListing[]): { source: string; pkg: SourcePackage }[] {
  const out: { source: string; pkg: SourcePackage }[] = []
  for (const s of sources) {
    const best = new Map<string, SourcePackage>()
    for (const p of s.packages) {
      const had = best.get(p.app)
      if (!had || compare(p.version, had.version) > 0) best.set(p.app, p)
    }
    for (const p of [...best.values()].sort((a, b) => a.app.localeCompare(b.app))) {
      if ((p.state === 'new' || p.state === 'newer') && !p.kept) out.push({ source: s.source, pkg: p })
    }
  }
  return out
}

/** Versions compared number by number (``1.10.0`` after ``1.9.2``). */
export function compare(a: string, b: string): number {
  const pa = a.split('.').map((x) => parseInt(x, 10) || 0)
  const pb = b.split('.').map((x) => parseInt(x, 10) || 0)
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    const d = (pa[i] ?? 0) - (pb[i] ?? 0)
    if (d) return d
  }
  return 0
}
