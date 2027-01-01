/** Stolen money is always shown as one line, with its parts in the same order: held, loose, spent, gone. */
import { count, taka } from './format'
import type { MoneyMap } from './types'

export type MoneyFate = 'frozen' | 'loose' | 'shop' | 'cash' | 'untraced' | 'moved'
export interface MoneyPart {
  fate: MoneyFate
  text: string
  amount: number
}

export function partsOfTotals(totals: MoneyMap['totals']): MoneyPart[] {
  const parts: MoneyPart[] = [
    { fate: 'frozen', text: 'Frozen', amount: totals.frozen },
    { fate: 'loose', text: 'Not frozen', amount: totals.not_frozen },
    { fate: 'shop', text: 'At honest shops', amount: totals.at_merchants },
    { fate: 'cash', text: 'Cashed out', amount: totals.cashed_out },
  ]
  const found = parts.reduce((total, part) => total + part.amount, 0)
  parts.push({ fate: 'untraced', text: 'Not traced yet', amount: totals.stolen - found })
  return parts.filter((part) => part.amount > 0)
}

/** For lists, which know only how much is frozen. The rest of the line stays neutral. */
export const frozenShare = ({ amount_stolen, amount_frozen }: { amount_stolen: number; amount_frozen: number }): MoneyPart[] =>
  ([
    { fate: 'frozen', text: 'Frozen', amount: amount_frozen },
    { fate: 'moved', text: 'Not frozen', amount: amount_stolen - amount_frozen },
  ] satisfies MoneyPart[]).filter((part) => part.amount > 0)

/** Whole percentages that always add up to 100: the parts that rounding cut the most get the rest. */
export function sharesOf(amounts: number[]): number[] {
  const total = amounts.reduce((sum, amount) => sum + amount, 0)
  const exact = amounts.map((amount) => (total ? (100 * amount) / total : 0))
  const shares = exact.map(Math.floor)
  const missing = total ? 100 - shares.reduce((sum, share) => sum + share, 0) : 0
  const mostCut = exact.map((share, index) => ({ index, cut: share % 1 })).sort((a, b) => b.cut - a.cut)
  for (const { index } of mostCut.slice(0, missing)) shares[index]! += 1
  return shares
}

export function moneyStatement({ stolen, frozen }: { stolen: number; frozen: number }, isClosed: boolean): string {
  if (stolen <= 0) return isClosed ? 'No stolen money was found' : 'No stolen money found so far'
  if (frozen <= 0) return `None of ${taka(stolen)} is frozen`
  return frozen >= stolen ? `All ${taka(stolen)} is frozen` : `${count(frozen)} of ${taka(stolen)} is frozen`
}
