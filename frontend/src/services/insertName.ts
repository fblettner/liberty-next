// A name inserted in braces where the cursor is (a message's {doc}): no React here (tested).

/** *text* with ``{name}`` put between *start* and *end* (the selection it replaces), and where the cursor goes after. */
export function insertName(text: string, name: string, start?: number | null, end?: number | null): { text: string; cursor: number } {
  const at = Math.max(0, Math.min(start ?? text.length, text.length))
  const to = Math.max(at, Math.min(end ?? at, text.length))
  const piece = `{${name.replace(/^\{|\}$/g, '')}}`
  return { text: text.slice(0, at) + piece + text.slice(to), cursor: at + piece.length }
}
