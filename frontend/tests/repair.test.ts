import { describe, expect, it } from 'vitest'
import { plainWords } from '@/lib/plainWords'
import { asPage, completeFreezes, completeMap, lacksFreezeFields } from '@/lib/repair'
import type { CaseDetail, Freeze, MoneyMap } from '@/lib/types'

describe("answers that lack something", () => {
  it('completes the freezes of a case, with or without the full list', () => {
    const detail = { case_id: 'c', freezes: [{ freeze_id: 'FZ-1', account: 'NB-4001', amount: 5 }] } as unknown as CaseDetail
    expect(lacksFreezeFields(detail)).toBe(true)
    expect(completeFreezes(detail, []).freezes).toMatchObject([{ bank: 'NEON', needs: [], expires_at: null, case_id: 'c' }])
    const full = { freeze_id: 'FZ-1', case_id: 'c', expires_at: 'then', needs: ['POLICE_REPORT'] } as Freeze
    expect(completeFreezes(detail, [full]).freezes).toMatchObject([{ expires_at: 'then', needs: ['POLICE_REPORT'], amount: 5 }])
  })

  it('counts a list that comes without a total', () => {
    expect(asPage({ items: [1, 2, 3] }, 2, 2)).toEqual({ items: [3], total: 3, limit: 2, offset: 2 })
    expect(asPage({ items: [] })).toMatchObject({ total: 0 })
  })

  it('adds the victim and the way to cash, and masks the victim for another bank', () => {
    const at = '2027-01-01T23:00:00+06:00'
    const map: MoneyMap = {
      nodes: [
        { id: 'NB-4001', label: 'NB-4001', bank: 'NEON', role: 'RECEIVER', stolen_left: 50, frozen: 50 },
        { id: 'cash', label: 'Cash', bank: null, role: 'CASH', stolen_left: 0, frozen: 0 },
      ],
      edges: [{ from: 'BC-1001', to: 'NB-4001', transfer: 'TX-1', at, amount: 90, stolen_part: 90 }],
      totals: { stolen: 85, frozen: 50, cashed_out: 35, at_merchants: 0, not_frozen: 0 },
    }
    const whole = completeMap(map, 'NEON')
    expect(whole.nodes[0]).toMatchObject({ label: 'BC-••01', bank: 'BCB', role: 'VICTIM' })
    expect(whole.edges.map((edge) => [edge.from, edge.to, edge.stolen_part])).toEqual([['BC-1001', 'NB-4001', 85], ['NB-4001', 'cash', 35]])
    expect(completeMap(map, null).nodes[0]!.label).toBe('BC-1001')
  })
})

it('turns codes into words, and leaves text and ids alone', () => {
  expect(plainWords('REQUEST_FREEZE')).toBe('Asked the bank for a freeze')
  expect(plainWords('REQUEST_FREEZE ended as FAILED')).toBe('request freeze ended as FAILED')
  expect(plainWords('ACCEPTED')).toBe('Accepted')
  expect(plainWords('Looked up TX-1001 at BCB')).toBe('Looked up TX-1001 at BCB')
})
