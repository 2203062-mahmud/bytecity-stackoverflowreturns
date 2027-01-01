import { describe, expect, it } from 'vitest'
import { endingFirst, nextToEnd, timeLeft } from '@/lib/countdown'
import { moneyStatement, partsOfTotals, sharesOf } from '@/lib/moneyLine'
import { CARD, drawMoneyMap, partsOfStop, type MoneyDrawing } from '@/lib/moneyMap'
import { clockOf } from '@/lib/runClock'
import type { Freeze, MoneyMap } from '@/lib/types'

const totals = { stolen: 0, frozen: 0, cashed_out: 0, at_merchants: 0, not_frozen: 0 }

/** 'a>b 50' is 50 Tk from a to b. Each transfer happens one minute after the one before it. */
function draw(...transfers: string[]): MoneyDrawing {
  const edges: MoneyMap['edges'] = transfers.map((text, minute) => {
    const [from, to, amount] = text.split(/[> ]/)
    return { from: from!, to: to!, transfer: `TX-${minute}`, at: new Date(minute * 60_000).toISOString(), amount: 999, stolen_part: Number(amount) }
  })
  const ids = [...new Set(edges.flatMap((edge) => [edge.from, edge.to]))]
  return drawMoneyMap({
    nodes: ids.map((id) => ({ id, label: id, bank: 'BCB', role: 'RECEIVER', stolen_left: 0, frozen: 0 })),
    edges,
    totals,
  })
}
const columns = ({ nodes }: MoneyDrawing) =>
  [...new Set(nodes.map((node) => node.x))].sort((a, b) => a - b).map((x) => nodes.filter((node) => node.x === x).map((node) => node.id).join(''))

describe('money map', () => {
  it('puts each account to the right of everyone who paid it', () => {
    expect(columns(draw('a>b 9', 'b>c 9', 'c>d 9'))).toEqual(['a', 'b', 'c', 'd'])
    expect(columns(draw('a>b 9', 'a>c 9', 'b>d 9', 'c>d 9', 'b>c 9'))).toEqual(['a', 'b', 'c', 'd'])
    expect(columns(draw('a>b 9', 'a>c 9', 'a>d 9'))).toEqual(['a', 'bcd'])
  })

  it('never lets cards overlap or leave the drawing', () => {
    const { nodes, width, height } = draw('a>b 9', 'a>c 9', 'b>d 9', 'b>e 9', 'c>f 9', 'c>g 9', 'd>h 9', 'e>h 9', 'f>h 9', 'g>h 9')
    for (const node of nodes) {
      expect(node.x).toBeGreaterThanOrEqual(0)
      expect(node.y).toBeGreaterThanOrEqual(0)
      expect(node.x + CARD.width).toBeLessThanOrEqual(width)
      expect(node.y + CARD.height).toBeLessThanOrEqual(height)
      for (const other of nodes) {
        if (other !== node && other.x === node.x) expect(Math.abs(other.y - node.y)).toBeGreaterThanOrEqual(CARD.height)
      }
    }
  })

  it('leads an arrow past the accounts that it skips', () => {
    const { nodes, links } = draw('a>b 9', 'b>c 9', 'b>cash 9', 'c>cash 9')
    const c = nodes.find((node) => node.id === 'c')!
    const passing = links.find((link) => link.from === 'b' && link.to === 'cash')!
    const laneY = Number(/ L \S+ (\S+)/.exec(passing.path)![1])
    expect(laneY < c.y || laneY > c.y + CARD.height).toBe(true)
  })

  it('never covers one amount with another', () => {
    const { links } = draw('a>b 9', 'a>c 9', 'a>cash 9', 'b>d 9', 'b>s 9', 'b>cash 9', 'c>d 9', 'c>cash 9', 'd>cash 9')
    for (const { label } of links) {
      const near = links.filter((other) => Math.abs(other.label.x - label.x) < 90 && Math.abs(other.label.y - label.y) < 18)
      expect(near).toHaveLength(1)
    }
  })

  it('draws money that goes round in a circle', () => {
    const drawing = draw('a>b 9', 'b>c 9', 'c>a 9', 'c>b 9')
    expect(columns(drawing)).toEqual(['a', 'b', 'c'])
    expect(drawing.links).toHaveLength(4)
    expect(drawing.height).toBeGreaterThan(CARD.height)
  })

  it('adds up several transfers between the same accounts, counting stolen money only', () => {
    expect(draw('a>b 50', 'a>b 30').links).toMatchObject([{ from: 'a', to: 'b', amount: 80 }])
    expect(draw('a>b 50', 'a>b 30').nodes).toMatchObject([{ sent: 80 }, { received: 80 }])
  })

  it('draws an account alone, and ignores a transfer to an unknown one', () => {
    const node = { id: 'a', label: 'a', bank: null, role: 'VICTIM' as const, stolen_left: 0, frozen: 0 }
    const edges = ['gone', 'a'].map((to) => ({ from: 'a', to, transfer: 'TX-1', at: '2027-01-01T23:00:00+06:00', amount: 1, stolen_part: 1 }))
    expect(drawMoneyMap({ nodes: [node], edges, totals })).toMatchObject({ width: CARD.width, height: CARD.height, links: [] })
  })

  it('spreads over the room it gets, but never squeezes the amounts', () => {
    const map: MoneyMap = {
      nodes: ['a', 'b', 'c'].map((id) => ({ id, label: id, bank: 'BCB', role: 'RECEIVER', stolen_left: 0, frozen: 0 })),
      edges: [['a', 'b'], ['b', 'c']].map(([from, to]) => ({ from: from!, to: to!, transfer: 'TX', at: '2027-01-01T23:00:00+06:00', amount: 1, stolen_part: 1 })),
      totals,
    }
    expect(drawMoneyMap(map, 1000).width).toBe(1000)
    expect(drawMoneyMap(map, 100).width).toBe(3 * CARD.width + 2 * 72)
    expect(drawMoneyMap(map, 5000).width).toBe(3 * CARD.width + 2 * 420)
  })

  it('splits what reached an account into held, loose and sent on', () => {
    const stop = { id: 'a', label: 'a', bank: 'NEON' as const, x: 0, y: 0, received: 90, sent: 30, stolen_left: 60, frozen: 50 }
    expect(partsOfStop({ ...stop, role: 'RECEIVER' }).map(({ fate, amount }) => [fate, amount])).toEqual([['frozen', 50], ['loose', 10], ['moved', 30]])
    expect(partsOfStop({ ...stop, role: 'CASH' })).toMatchObject([{ fate: 'cash', amount: 90 }])
  })
})

describe('money line', () => {
  it('keeps one order, leaves out what is zero, and says what nobody has traced', () => {
    const parts = partsOfTotals({ stolen: 100, frozen: 50, cashed_out: 20, at_merchants: 0, not_frozen: 10 })
    expect(parts.map(({ text, amount }) => [text, amount])).toEqual([['Frozen', 50], ['Not frozen', 10], ['Cashed out', 20], ['Not traced yet', 20]])
  })

  it('gives shares that add up to 100', () => {
    expect(sharesOf([50000, 15000, 20000])).toEqual([59, 18, 23])
    expect(sharesOf([1, 1, 1])).toEqual([34, 33, 33])
    expect(sharesOf([0, 0])).toEqual([0, 0])
  })

  it.each([
    [{ stolen: 85000, frozen: 50000 }, false, '50,000 of 85,000 Tk is frozen'],
    [{ stolen: 85000, frozen: 85000 }, true, 'All 85,000 Tk is frozen'],
    [{ stolen: 85000, frozen: 0 }, false, 'None of 85,000 Tk is frozen'],
    [{ stolen: 0, frozen: 0 }, false, 'No stolen money found so far'],
    [{ stolen: 0, frozen: 0 }, true, 'No stolen money was found'],
  ])('%o', (money, isClosed, text) => expect(moneyStatement(money, isClosed)).toBe(text))
})

describe('the clock of a run', () => {
  const run = { starts_at: '2027-01-01T23:00:00+06:00', ends_at: '2027-01-02T00:00:00+06:00', status: 'RUNNING' as const }
  it('counts down, and copes with the empty times of a run that has not started', () => {
    expect(clockOf(run, '2027-01-01T23:45:00+06:00')).toEqual({ state: 'running', progress: 0.75, minutesLeft: 15 })
    expect(clockOf({ starts_at: null, ends_at: null, status: 'JOINING' }, null)).toEqual({ state: 'before', progress: 0, minutesLeft: 0 })
    expect(clockOf({ ...run, status: 'ENDED' }, null).state).toBe('over')
  })
})

describe('time left on a freeze', () => {
  const left = (now: string | null, status = 'ACTIVE' as const) =>
    timeLeft({ status, expires_at: '2027-01-01T23:48:00+06:00' }, now && `2027-01-01T${now}+06:00`)

  it.each([
    ['23:24:00', '24 min left', 'muted'],
    ['23:38:30', '9 min left', 'soon'],
    ['23:47:30', 'Less than 1 min left', 'soon'],
    ['23:48:00', 'Time is up', 'bad'],
  ])('at %s', (now, text, tone) => expect(left(now)).toEqual({ text, tone }))

  it('finds the freeze that ends first', () => {
    const freezes = [['late', '23:50'], ['first', '23:45'], ['released', '23:41']].map(([freeze_id, time]) => ({
      freeze_id, status: freeze_id === 'released' ? 'RELEASED' : 'ACTIVE', expires_at: `2027-01-01T${time}:00+06:00`,
    })) as Freeze[]
    expect(nextToEnd(freezes, '2027-01-01T23:40:00+06:00')?.freeze_id).toBe('first')
    expect(endingFirst(freezes, '2027-01-01T23:40:00+06:00').map((one) => one.freeze_id)).toEqual(['first', 'late', 'released'])
    expect(endingFirst(freezes, null).map((one) => one.freeze_id)).toEqual(['late', 'first', 'released'])
  })

  it('says nothing when nothing is running out', () => {
    expect(left(null)).toBeNull()
    expect(left('23:40:00', 'RELEASED' as never)).toBeNull()
    expect(timeLeft({ status: 'ACTIVE', expires_at: null }, '2027-01-01T23:40:00+06:00')).toBeNull()
  })
})
