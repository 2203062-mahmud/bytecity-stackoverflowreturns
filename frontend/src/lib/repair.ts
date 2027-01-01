/**
 * Fills what the backend leaves out of some answers, compared with docs/api.md. Each part does nothing once the
 * backend sends the field itself.
 */
import { BANK_IDS, type BankId } from './domain'
import type { CaseDetail, Freeze, MoneyMap, MoneyNode, Page } from './types'

const BANK_OF_PREFIX: Record<string, BankId> = { BC: 'BCB', DW: 'DOEL', NB: 'NEON', OH: 'OHB', SK: 'SKY' }
export const bankOfAccount = (account: string): BankId => BANK_OF_PREFIX[account.slice(0, 2)] ?? BANK_IDS[0]

export const lacksFreezeFields = ({ freezes }: CaseDetail): boolean => freezes.some((freeze) => freeze.needs === undefined)

/** Completes a case's freezes with the same freezes from the list of all freezes, which has every field. */
export function completeFreezes(detail: CaseDetail, known: Freeze[]): CaseDetail {
  const freezes = detail.freezes.map((freeze): Freeze => {
    const full = known.find((one) => one.freeze_id === freeze.freeze_id && one.case_id === detail.case_id)
    return { ...full, ...freeze, case_id: detail.case_id, bank: freeze.bank ?? full?.bank ?? bankOfAccount(freeze.account), expires_at: freeze.expires_at ?? full?.expires_at ?? null, needs: freeze.needs ?? full?.needs ?? [] }
  })
  return { ...detail, freezes }
}

/** A list that comes whole, without a count. */
export function asPage<T>(answer: Pick<Page<T>, 'items'> & Partial<Page<T>>, limit = 20, offset = 0): Page<T> {
  if (answer.total !== undefined) return answer as Page<T>
  return { items: answer.items.slice(offset, offset + limit), total: answer.items.length, limit, offset }
}

const mask = (account: string) => (account.length > 5 ? `${account.slice(0, 3)}••${account.slice(-2)}` : '••')

/**
 * Adds the account that the money was stolen from, and the way to cash, when the map has neither. Both follow from
 * the amounts that it does have. `viewer` is the officer's bank, or `null` for an admin, who may see whole numbers.
 */
export function completeMap(map: MoneyMap, viewer: BankId | null): MoneyMap {
  const known = new Set(map.nodes.map((node) => node.id))
  const payers = [...new Set(map.edges.map((edge) => edge.from))].filter((id) => !known.has(id))
  const victims = payers.map((id): MoneyNode => {
    const bank = bankOfAccount(id)
    return { id, label: viewer === null || viewer === bank ? id : mask(id), bank, role: 'VICTIM', stolen_left: 0, frozen: 0 }
  })
  const edges = map.edges.map((edge) => ({ ...edge, stolen_part: Math.min(edge.stolen_part, map.totals.stolen || edge.stolen_part) }))

  const cash = map.nodes.find((node) => node.role === 'CASH')
  if (cash && !edges.some((edge) => edge.to === cash.id)) {
    let rest = map.totals.cashed_out
    const total = (ends: typeof edges) => ends.reduce((sum, edge) => sum + edge.stolen_part, 0)
    for (const node of map.nodes.filter((one) => one.role !== 'CASH')) {
      const arrivals = map.edges.length ? edges.filter((edge) => edge.to === node.id && edge.from !== cash.id) : []
      const gone = Math.min(rest, total(arrivals) - node.stolen_left - total(edges.filter((edge) => edge.from === node.id)))
      if (gone <= 0) continue
      rest -= gone
      edges.push({ from: node.id, to: cash.id, transfer: `cash ${node.id}`, at: arrivals.at(-1)!.at, amount: gone, stolen_part: gone })
    }
  }
  return { ...map, nodes: [...victims, ...map.nodes], edges }
}
