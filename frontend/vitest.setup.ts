// Node 25+ has a Web Storage of its own on the global object (`localStorage` / `sessionStorage`, unusable without
// --localstorage-file), and Vitest's jsdom environment does not replace a global that already exists: the tests would
// see Node's instead of the browser's. jsdom's are put back from the jsdom instance Vitest exposes (`jsdom`) — on every
// Node version (no command-line flag: Node 20 would refuse one it does not know).
const dom = (globalThis as { jsdom?: { window: Window } }).jsdom
for (const key of ['localStorage', 'sessionStorage'] as const) {
  const fromJsdom = dom?.window[key]
  if (fromJsdom && (globalThis as Record<string, unknown>)[key] !== fromJsdom) {
    Object.defineProperty(globalThis, key, { value: fromJsdom, configurable: true, writable: true })
  }
}
