import type { Label } from './domain'
import type { Freeze } from './types'

const SOON_MINUTES = 10

/** How much city time a freeze has left, or `null` if nothing is running out. */
export function timeLeft({ status, expires_at }: Pick<Freeze, 'status' | 'expires_at'>, cityNow: string | null): Label | null {
  if (!cityNow || !expires_at || (status !== 'ACTIVE' && status !== 'UNDER_REVIEW')) return null
  const minutes = (Date.parse(expires_at) - Date.parse(cityNow)) / 60_000
  if (minutes <= 0) return { text: 'Time is up', tone: 'bad' }
  if (minutes < 1) return { text: 'Less than 1 min left', tone: 'bad' }
  return { text: `${Math.floor(minutes)} min left`, tone: minutes <= SOON_MINUTES ? 'bad' : 'warn' }
}
