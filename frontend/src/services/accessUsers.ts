// The users of Administer → Access (pages/Settings/AccessBuilder): which are shown, who may be disabled or
// removed (the server's own refusals: yourself, the last enabled superuser — liberty/web/access.py), what a
// duplicate copies and the body it is created with (POST /admin/access/users/{username}/duplicate).

/** What these helpers read of a user (`GET /admin/access/users`). */
export interface AccessUserLike {
  username: string
  is_active: boolean
  is_superuser: boolean
  roles: string[]
  attributes?: Record<string, string | string[]> | null
}

/** Why an account cannot be disabled or removed — null: it can. */
export type UserBlock = 'self' | 'lastSuperuser' | null

/** Whether *target* may be disabled / removed by *me*: never your own account, never the only enabled superuser. */
export function userBlock(target: AccessUserLike, users: AccessUserLike[], me: string | null | undefined): UserBlock {
  if (me && target.username === me) return 'self'
  if (target.is_superuser && target.is_active && !users.some((u) => u.username !== target.username && u.is_superuser && u.is_active)) return 'lastSuperuser'
  return null
}

/** The users listed: every one, or the enabled ones only. */
export function shownUsers<T extends AccessUserLike>(users: T[], showDisabled: boolean): T[] {
  return showDisabled ? users : users.filter((u) => u.is_active)
}

/** How many accounts are disabled. */
export function disabledCount(users: AccessUserLike[]): number {
  return users.filter((u) => !u.is_active).length
}

/** What a duplicate of *source* holds: its roles, its data-scope attributes (by name), its superuser flag. */
export function copiedParts(source: AccessUserLike): { roles: string[]; attributes: string[]; superuser: boolean } {
  return {
    roles: [...source.roles].sort(),
    attributes: Object.keys(source.attributes ?? {}).sort(),
    superuser: source.is_superuser,
  }
}

/** The form of a duplicate, as typed. */
export interface DuplicateForm { username: string; fullName: string; email: string; password: string; mustChange: boolean }

/** The body of the duplicate route, or what is wrong: a name is needed; a password is optional (none: the
 *  account signs in through single sign-on, as one added without) but, given, it has 8 characters at least;
 *  "change at the next sign-in" means something only with a password. */
export function duplicateBody(form: DuplicateForm):
  | { error: 'username' | 'passwordShort' }
  | { body: { username: string; password: string | null; email: string | null; full_name: string | null; must_change_password: boolean } } {
  const username = form.username.trim()
  if (!username) return { error: 'username' }
  if (form.password && form.password.length < 8) return { error: 'passwordShort' }
  return {
    body: {
      username, password: form.password || null, email: form.email.trim() || null, full_name: form.fullName.trim() || null,
      must_change_password: !!form.password && form.mustChange,
    },
  }
}
