import type { Label } from './domain'
import type { Freeze } from './types'

const SOON_MINUTES = 10

/** How much city time a freeze has left, or `null` if nothing is running out. */
export function timeLeft({ status, expires_at }: Pick<Freeze, 'status' | 'expires_at'>, cityNow: string | null): Label | null {
  if (!cityNow || !expires_at || (status !== 'ACTIVE' && status !== 'UNDER_REVIEW')) return null
  const minutes = (Date.parse(expires_at) - Date.parse(cityNow)) / 60_000
  if (minutes <= 0) return { text: 'Time is up', tone: 'bad' }
  if (minutes < 1) return { text: 'Less than 1 min left', tone: 'soon' }
  return { text: `${Math.floor(minutes)} min left`, tone: minutes <= SOON_MINUTES ? 'soon' : 'muted' }
}

/** The freeze that runs out first. */
export const nextToEnd = (freezes: Freeze[], cityNow: string | null): Freeze | undefined =>
  freezes
    .filter((freeze) => timeLeft(freeze, cityNow))
    .sort((a, b) => Date.parse(a.expires_at!) - Date.parse(b.expires_at!))[0]

/** What runs out first comes first. Everything else keeps its place after that. */
export function endingFirst(freezes: Freeze[], cityNow: string | null): Freeze[] {
  const endOf = (freeze: Freeze) => (timeLeft(freeze, cityNow) ? Date.parse(freeze.expires_at!) : Infinity)
  return [...freezes].sort((a, b) => (endOf(a) === endOf(b) ? 0 : endOf(a) - endOf(b)))
}
