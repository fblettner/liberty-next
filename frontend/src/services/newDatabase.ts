// Administer → Pools → "New database…": the names the server accepts (liberty/connectors/provision.py checks them again)
// and a password offered for a new account. No React here.

const NAME = /^[a-z_][a-z0-9_]{0,62}$/

/** Why *name* cannot be a new database / account — a translation key —, or null. */
export function databaseNameProblem(name: string, existingPools: readonly string[]): string | null {
  const n = name.trim()
  if (!NAME.test(n)) return 'settings.pools.newDatabase.badName'
  if (existingPools.includes(n)) return 'settings.pools.newDatabase.taken'
  return null
}

const ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'

/** A password for a new account: *length* characters drawn by the browser's random source (no look-alike letters). */
export function newPassword(length = 20, random: (n: number) => Uint32Array = (n) => crypto.getRandomValues(new Uint32Array(n))): string {
  return Array.from(random(length), (x) => ALPHABET[x % ALPHABET.length]).join('')
}

/** The pools a database can be created through: the PostgreSQL ones (their dialect, or a postgresql URL). */
export function postgresPools(pools: Record<string, Record<string, unknown>>): string[] {
  return Object.entries(pools)
    .filter(([, p]) => String(p.dialect ?? '').toLowerCase() === 'postgresql' || /^postgres(ql)?(\+\w+)?:\/\//i.test(String(p.url ?? '')))
    .map(([name]) => name)
    .sort((a, b) => a.localeCompare(b))
}
