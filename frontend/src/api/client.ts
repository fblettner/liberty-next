// Thin fetch wrapper: attaches the Bearer token + the UI language, parses JSON, and
// surfaces a typed error. On 401 it calls the registered onUnauthorized hook
// (auth/AuthContext wires it to "log out"). SSE is exposed separately via `streamSSE`. Every
// absolute path goes through ``resolveApiPath`` (a deployment under a sub-path, ``[app] base_path``).
import i18n from "../i18n";
import { basePathOf, joinBase } from "../services/basePath";

let accessToken: string | null = null;
let onUnauthorized: (() => void) | null = null;
// Returns the new access token on success, or null if refresh failed. Wired by AuthContext to
// POST /auth/refresh. When set, a 401 triggers one silent refresh + retry before giving up.
let tokenRefresher: (() => Promise<string | null>) | null = null;
let refreshInFlight: Promise<string | null> | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function setUnauthorizedHandler(fn: () => void): void {
  onUnauthorized = fn;
}

export function setTokenRefresher(fn: (() => Promise<string | null>) | null): void {
  tokenRefresher = fn;
}

// Current pool for the active app (multi-environment). Sent as ``X-Liberty-Pool`` on every
// request; the server applies it only to connectors that actually have that pool (a broadcast
// hint from the app switcher — see WorkspaceContext.setCurrentPool). null ⇒ each connector's
// default pool. Module-level (not React state) so the plain ``request()`` path can read it,
// same pattern as the i18n language header.
let currentPool: string | null = null;
export function setCurrentPool(pool: string | null): void {
  currentPool = pool && pool.trim() ? pool : null;
}
/** The environment (pool) picked for the application: '' = none, the connectors' main database. */
export function getCurrentPool(): string {
  return currentPool ?? '';
}

// The environment a screen runs on, for messages (``#POOL#`` in a confirm) — display only, the
// header above is what the server follows. Per connector: the picked pool when the connector has
// it, else the connector's own pool (the server applies the header the same way).
let connectorPools: Record<string, { pool?: string | null; pools?: string[] }> = {};
export function setConnectorPools(map: Record<string, { pool?: string | null; pools?: string[] }>): void {
  connectorPools = map;
}
export function environmentOf(connector: string | null | undefined): string | null {
  const c = connector ? connectorPools[connector] : undefined;
  if (!c) return currentPool;
  if (currentPool && (c.pools ?? []).includes(currentPool)) return currentPool;
  return c.pool ?? null;
}

// Single-flight: concurrent 401s share ONE refresh attempt instead of stampeding /auth/refresh.
function refreshOnce(): Promise<string | null> {
  if (!tokenRefresher) return Promise.resolve(null);
  refreshInFlight ??= tokenRefresher().finally(() => { refreshInFlight = null; });
  return refreshInFlight;
}

// Don't try to refresh the refresh/login calls themselves (would recurse / is meaningless).
function canRefresh(path: string): boolean {
  return !!tokenRefresher && !path.startsWith("/auth/refresh") && !path.startsWith("/auth/login");
}

// Read once: the server writes the prefix into index.html's <base href>; no <base> (tests) = the root.
const BASE = typeof document !== "undefined" && document.querySelector("base") ? basePathOf(document.baseURI) : "/";

/** The prefix the app is served under (``/`` or ``/liberty/``). */
export function basePath(): string {
  return BASE;
}

/** ``/api/foo`` → the same path under the deployment's prefix. Relative / full URLs pass through. */
export function resolveApiPath(path: string): string {
  return joinBase(BASE, path);
}

/** One thing wrong in a configuration that a save route refused (liberty/web/save_errors.py):
 *  where it is in what was sent, said with the labels of what holds it, and what is wrong. */
export interface SaveProblem {
  path: (string | number)[];
  where: string;
  message: string;
  code: string;
}

export class ApiError extends Error {
  /** The problems of a refused configuration save, one by one — empty for any other error. */
  public problems: SaveProblem[] = [];
  constructor(public status: number, message: string, public detail?: unknown) {
    super(message);
    this.name = "ApiError";
  }
}

/** Standard Bearer + ``X-Liberty-Lang`` headers used by every request. Exported so callers
 *  that need to hit ``fetch()`` directly (file downloads via blob — the ``api.*`` JSON
 *  helpers don't fit) can reuse the same auth shape. */
export function authHeaders(extra?: Record<string, string>, options?: RequestOptions): Record<string, string> {
  const h: Record<string, string> = { ...(extra ?? {}) };
  if (accessToken) h["Authorization"] = `Bearer ${accessToken}`;
  // The server resolves query-result column labels in this language (the shared dictionary).
  const lang = (i18n.language || "").split("-")[0];
  if (lang) h["X-Liberty-Lang"] = lang;
  // Multi-environment: the picked pool for the current app (or the one a request names). Applied
  // server-side only to connectors that have it; ignored by single-pool connectors.
  const pool = options?.pool !== undefined ? (options.pool ?? "").trim() : currentPool;
  if (pool) h["X-Liberty-Pool"] = pool;
  return h;
}

/** What one request says for itself, over what every request sends. */
export interface RequestOptions {
  /** The environment (pool) this request runs in — another application's than the one on screen (the bell
   *  reading each application's notices): '' or null = none, each connector's main database. Left out = the
   *  pool picked for the current application. */
  pool?: string | null;
}

async function parseError(res: Response): Promise<ApiError> {
  let detail: unknown;
  let message = `HTTP ${res.status}`;
  let problems: SaveProblem[] = [];
  try {
    const body = await res.json();
    detail = body?.detail ?? body;
    if (typeof detail === "string") message = detail;
    else if (Array.isArray(detail))
      message = detail
        .map((d: unknown) => (d && typeof d === "object" && "msg" in d ? String((d as { msg: unknown }).msg) : JSON.stringify(d)))
        .join("; ");
    if (Array.isArray(body?.errors)) problems = body.errors as SaveProblem[];
  } catch {
    /* non-JSON body */
  }
  const error = new ApiError(res.status, message, detail);
  error.problems = problems;
  return error;
}

async function request<T>(method: string, path: string, body?: unknown, asText = false, options?: RequestOptions): Promise<T> {
  // Rebuilt per attempt so the retry picks up the refreshed Bearer (authHeaders reads the latest token).
  const build = (): RequestInit => {
    const init: RequestInit = { method, headers: authHeaders(undefined, options) };
    if (body !== undefined) {
      if (typeof body === "string") {
        init.body = body;
        (init.headers as Record<string, string>)["Content-Type"] = "text/plain";
      } else {
        init.body = JSON.stringify(body);
        (init.headers as Record<string, string>)["Content-Type"] = "application/json";
      }
    }
    return init;
  };
  let res = await fetch(resolveApiPath(path), build());
  if (res.status === 401 && canRefresh(path) && (await refreshOnce())) {
    res = await fetch(resolveApiPath(path), build());   // one silent retry with the refreshed token
  }
  if (res.status === 401) {
    onUnauthorized?.();
    throw await parseError(res);
  }
  if (!res.ok) throw await parseError(res);
  if (method !== "GET") wroteTo(path);
  if (res.status === 204) return undefined as T;
  return (asText ? await res.text() : await res.json()) as T;
}

// A write through a SQL connector's query (a screen's save, an import, an action's run_query): what was kept from that
// connector's reads — the lookup lists — is told, so the next check or pick reads it again.
const writeListeners = new Set<(connector: string) => void>();

/** Called with the connector's name after each successful write through `/api/sql/<connector>/<query>`. */
export function onSqlWrite(fn: (connector: string) => void): () => void {
  writeListeners.add(fn);
  return () => { writeListeners.delete(fn); };
}

/** The connector a request path writes through, or null (`_schema` / `_import` and other paths are no query). */
export function sqlWriteConnector(path: string): string | null {
  const m = /^\/api\/sql\/([^/?]+)\/([^/?]+)/.exec(path);
  if (!m || m[2].startsWith("_")) return null;
  try { return decodeURIComponent(m[1]); } catch { return m[1]; }
}

function wroteTo(path: string): void {
  const connector = sqlWriteConnector(path);
  if (connector) for (const fn of writeListeners) fn(connector);
}

export const api = {
  get: <T>(path: string, options?: RequestOptions) => request<T>("GET", path, undefined, false, options),
  getText: (path: string) => request<string>("GET", path, undefined, true),
  post: <T>(path: string, body?: unknown, options?: RequestOptions) => request<T>("POST", path, body, false, options),
  put: <T>(path: string, body?: unknown) => request<T>("PUT", path, body),
  patch: <T>(path: string, body?: unknown) => request<T>("PATCH", path, body),
  del: <T>(path: string) => request<T>("DELETE", path),
};

/**
 * A raw request for what the JSON helpers don't fit (multipart uploads, file answers): the auth
 * headers merged under *init*'s, the prefix applied, one silent refresh + retry on a 401. Returns
 * the Response — the caller checks ``ok`` (``apiError`` turns a failed one into an ApiError).
 */
export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const build = () => fetch(resolveApiPath(path), { ...init, headers: authHeaders(init.headers as Record<string, string> | undefined) });
  let res = await build();
  if (res.status === 401 && canRefresh(path) && (await refreshOnce())) res = await build();
  if (res.status === 401) onUnauthorized?.();
  return res;
}

/** A failed Response as an ApiError (the server's ``detail`` as the message). */
export function apiError(res: Response): Promise<ApiError> {
  return parseError(res);
}

/** Hand *blob* to the browser as a download named *name*. */
export function saveBlob(blob: Blob, name: string): void {
  const href = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = href;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  // Deferred so the browser has started the download before the URL goes.
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}

/**
 * Fetch a file answer and save it: GET by default, or *init* (a POST with a JSON body: pass
 * ``json``). The name comes from Content-Disposition, else *fallback*. Throws an ApiError on a
 * failed answer.
 */
export async function apiDownload(
  path: string,
  fallback: string,
  init: RequestInit & { json?: unknown } = {},
): Promise<void> {
  const { json, ...rest } = init;
  const req: RequestInit = json === undefined ? rest : {
    method: "POST", ...rest, body: JSON.stringify(json),
    headers: { "Content-Type": "application/json", ...(rest.headers as Record<string, string> | undefined) },
  };
  const res = await apiFetch(path, req);
  if (!res.ok) throw await parseError(res);
  saveBlob(await res.blob(), fileNameOf(res) ?? fallback);
}

/** POST *file* as multipart (form field *field*) and return the JSON answer; an ApiError when it fails. */
export async function apiUpload<T>(path: string, file: File, field = "file", fields: Record<string, string> = {}): Promise<T> {
  const form = new FormData();
  for (const [k, v] of Object.entries(fields)) form.append(k, v);
  form.append(field, file);
  const res = await apiFetch(path, { method: "POST", body: form });
  if (!res.ok) throw await parseError(res);
  return (await res.json()) as T;
}

/** One file of an upload, with its folders when a folder was dropped ("docs/a.pdf"). */
export interface UploadItem { file: File; path?: string }

/**
 * POST *items* as multipart to *path* (`files`, one `paths` JSON list beside, the *fields*), telling *onProgress* how
 * many bytes are sent of how many; one silent refresh + retry on a 401. The JSON answer, or an ApiError.
 */
export function apiUploadFiles<T>(path: string, items: UploadItem[], fields: Record<string, string> = {},
  onProgress?: (sent: number, total: number) => void, signal?: AbortSignal): Promise<T> {
  const send = (): Promise<{ status: number; text: string }> => new Promise((resolve, reject) => {
    const form = new FormData()
    for (const [k, v] of Object.entries(fields)) form.append(k, v)
    form.append('paths', JSON.stringify(items.map((i) => i.path ?? i.file.name)))
    for (const i of items) form.append('files', i.file, i.file.name)
    const xhr = new XMLHttpRequest()
    xhr.open('POST', resolveApiPath(path))
    for (const [k, v] of Object.entries(authHeaders())) xhr.setRequestHeader(k, v)
    if (onProgress) xhr.upload.onprogress = (e) => onProgress(e.loaded, e.lengthComputable ? e.total : 0)
    xhr.onload = () => resolve({ status: xhr.status, text: xhr.responseText })
    xhr.onerror = () => reject(new ApiError(0, 'the upload could not reach the server'))
    xhr.onabort = () => reject(new ApiError(0, 'the upload was stopped'))
    signal?.addEventListener('abort', () => xhr.abort())
    xhr.send(form)
  })
  const asError = (r: { status: number; text: string }) => {
    let detail = r.text
    try { const j = JSON.parse(r.text); detail = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail ?? j) } catch { /* the text as it is */ }
    return new ApiError(r.status, detail || `HTTP ${r.status}`)
  }
  return (async () => {
    let r = await send()
    if (r.status === 401 && canRefresh(path) && (await refreshOnce())) r = await send()
    if (r.status === 401) onUnauthorized?.()
    if (r.status < 200 || r.status >= 300) throw asError(r)
    return JSON.parse(r.text || 'null') as T
  })()
}

/** POST *json* to *path* and take the file it answers as a Blob, with the name the server gives it (else *fallback*)
 *  and its type — to show it in the page (a PDF, an image, a text) rather than save it. An ApiError when it fails. */
export async function apiBlob(path: string, json: unknown, fallback = 'file'): Promise<{ blob: Blob; name: string; type: string }> {
  const res = await apiFetch(path, { method: 'POST', body: JSON.stringify(json), headers: { 'Content-Type': 'application/json' } })
  if (!res.ok) throw await parseError(res)
  const blob = await res.blob()
  return { blob, name: fileNameOf(res) ?? fallback, type: res.headers.get('content-type') ?? blob.type }
}

/** The file name a Content-Disposition header carries (``filename*=UTF-8''…`` or ``filename="…"``). */
function fileNameOf(res: Response): string | null {
  const cd = res.headers.get("content-disposition") ?? "";
  const star = /filename\*=UTF-8''([^;]+)/i.exec(cd);
  if (star) {
    try { return decodeURIComponent(star[1]); } catch { /* fall through */ }
  }
  return /filename="?([^";]+)"?/i.exec(cd)?.[1] ?? null;
}

/**
 * POST `path` with a JSON body and consume the Server-Sent-Events response,
 * invoking `onEvent` for each parsed `data:` JSON object. Returns when the
 * stream ends. Throws ApiError on a non-OK response (e.g. 401/403).
 */
export async function streamSSE(
  path: string,
  body: unknown,
  onEvent: (data: unknown) => void,
  signal?: AbortSignal,
): Promise<void> {
  const build = () => fetch(resolveApiPath(path), {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json", Accept: "text/event-stream" }),
    body: JSON.stringify(body),
    signal,
  });
  let res = await build();
  if (res.status === 401 && canRefresh(path) && (await refreshOnce())) res = await build();
  if (res.status === 401) {
    onUnauthorized?.();
    throw await parseError(res);
  }
  if (!res.ok || !res.body) throw await parseError(res);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let nl: number;
    // SSE frames are separated by a blank line; here each frame is a single `data:` line.
    while ((nl = buffer.indexOf("\n")) !== -1) {
      const line = buffer.slice(0, nl).trimEnd();
      buffer = buffer.slice(nl + 1);
      if (!line.startsWith("data: ")) continue;
      const payload = line.slice(6);
      if (payload === "[DONE]") return;
      try {
        onEvent(JSON.parse(payload));
      } catch {
        /* ignore a malformed frame */
      }
    }
  }
}

/**
 * GET / POST `path` and consume an NDJSON (`application/x-ndjson`) response — one
 * JSON object per line, terminated by `\n`. Invokes `onEvent` for each parsed line.
 * Returns when the stream ends.
 *
 * Used by the SQL streaming endpoint (`/api/sql/{c}/{q}?_stream=1`) — the server
 * emits `{kind:"meta", ...}`, `{kind:"rows", ...}` repeatedly, then `{kind:"done", ...}`
 * (or a terminal `{kind:"error", detail:...}` if the query fails mid-stream).
 *
 * `signal` cancels the fetch; passing it lets the caller abort an in-flight load when
 * the user navigates away or kicks off a new query. The reader's `cancel()` releases
 * the underlying server-side cursor at the same time.
 *
 * Throws `ApiError` if the *initial* response is non-OK (e.g. 401/403/404/405). A
 * mid-stream failure does **not** throw — the server emits `{kind:"error", ...}` as
 * the last line, which `onEvent` sees like any other event.
 */
export async function streamNDJSON(
  path: string,
  init: { method?: "GET" | "POST"; body?: unknown; signal?: AbortSignal },
  onEvent: (data: unknown) => void,
): Promise<void> {
  const method = init.method ?? "GET";
  const build = () => fetch(resolveApiPath(path), {
    method,
    headers: authHeaders({
      Accept: "application/x-ndjson",
      ...(init.body !== undefined ? { "Content-Type": "application/json" } : {}),
    }),
    body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
    signal: init.signal,
  });
  let res = await build();
  if (res.status === 401 && canRefresh(path) && (await refreshOnce())) res = await build();
  if (res.status === 401) {
    onUnauthorized?.();
    throw await parseError(res);
  }
  if (!res.ok || !res.body) throw await parseError(res);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let nl: number;
      while ((nl = buffer.indexOf("\n")) !== -1) {
        const line = buffer.slice(0, nl).trim();
        buffer = buffer.slice(nl + 1);
        if (!line) continue;
        try {
          onEvent(JSON.parse(line));
        } catch {
          /* ignore a malformed line */
        }
      }
    }
    // Final flush — the last chunk may not be `\n`-terminated.
    const tail = buffer.trim();
    if (tail) {
      try {
        onEvent(JSON.parse(tail));
      } catch {
        /* malformed terminal line */
      }
    }
  } finally {
    // Releases the server-side cursor + the fetch reader regardless of how we exit
    // (normal end, AbortSignal cancellation, parse error in the consumer's onEvent).
    reader.releaseLock();
  }
}
