// Who this browser tab's workspace belongs to (no React): the open tabs and the page to go back to after
// a sign-in are the person's who opened them. Another person signing in on the same browser tab starts
// from nothing — their home page, no tab — and is never shown the previous person's pages (which would
// open, then say they may not read them).

const KEY = 'liberty.sessionOwner'

/** The user name the workspace of this browser tab belongs to, null when nobody signed in on it yet. */
export function sessionOwner(): string | null {
  try { return sessionStorage.getItem(KEY) } catch { return null }
}

export function setSessionOwner(username: string): void {
  try { sessionStorage.setItem(KEY, username) } catch { /* ignore — non-fatal */ }
}

/** Whether *username* is someone else than who the workspace belongs to (*owner*). Nobody before: the
 *  workspace is theirs (a first sign-in, or a session from before this was kept). */
export function isAnotherPerson(owner: string | null, username: string): boolean {
  return owner !== null && owner !== username
}

/** Where to go once *username* signed in: back where the session left off when it is the same person,
 *  their home page when it is another one. */
export function afterSignIn(owner: string | null, username: string, from: string): string {
  return isAnotherPerson(owner, username) ? '/' : from
}
