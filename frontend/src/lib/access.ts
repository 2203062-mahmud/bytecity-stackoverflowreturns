/** Where a user may go. The server enforces access too; this only picks the right page. */
import type { User } from './types'

export type Access = 'guest' | 'waiting' | 'admin' | 'bank'

export const LOGIN = '/login'
const WAITING = '/status'

export function homeOf(user: User | null): string {
  if (!user) return LOGIN
  if (user.role === 'ADMIN') return '/admin'
  return user.status === 'APPROVED' && !user.bank_suspended ? '/bank' : WAITING
}

/** The page to show instead, or `null` to stay. `next` is where the user wanted to go before signing in. */
export function redirectFor(access: Access | undefined, user: User | null, next?: unknown): string | null {
  if (!access) return null
  const home = homeOf(user)
  if (access === 'guest') {
    if (!user) return null
    // Only paths inside the user's own panel, so a crafted link can't send them anywhere else.
    return typeof next === 'string' && next.startsWith(`${home}/`) ? next : home
  }
  const allowedHome = { waiting: WAITING, admin: '/admin', bank: '/bank' }[access]
  return home === allowedHome ? null : home
}
