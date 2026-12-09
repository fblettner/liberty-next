// A session on an API connector's server (``session_keep``): what the session keeps from each answer, typed in the
// connector editor as ``name = path`` lines. No React here.

/** ``name = path`` lines → ``{name: path}`` (a line without both is left out). */
export function keptFromText(text: string): Record<string, string> {
  const out: Record<string, string> = {}
  for (const line of text.split('\n')) {
    const at = line.indexOf('=')
    const name = at > 0 ? line.slice(0, at).trim() : ''
    const path = at > 0 ? line.slice(at + 1).trim() : ''
    if (/^[A-Za-z_][A-Za-z0-9_]*$/.test(name) && path) out[name] = path
  }
  return out
}
