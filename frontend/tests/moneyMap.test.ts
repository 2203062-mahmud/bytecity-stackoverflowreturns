import { describe, expect, it } from 'vitest'
import { timeLeft } from '@/lib/countdown'
import { CARD, drawMoneyMap, type MoneyDrawing } from '@/lib/moneyMap'
import type { MoneyMap } from '@/lib/types'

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
})

describe('time left on a freeze', () => {
  const left = (now: string | null, status = 'ACTIVE' as const) =>
    timeLeft({ status, expires_at: '2027-01-01T23:48:00+06:00' }, now && `2027-01-01T${now}+06:00`)

  it.each([
    ['23:24:00', '24 min left', 'warn'],
    ['23:38:30', '9 min left', 'bad'],
    ['23:47:30', 'Less than 1 min left', 'bad'],
    ['23:48:00', 'Time is up', 'bad'],
  ])('at %s', (now, text, tone) => expect(left(now)).toEqual({ text, tone }))

  it('says nothing when nothing is running out', () => {
    expect(left(null)).toBeNull()
    expect(left('23:40:00', 'RELEASED' as never)).toBeNull()
    expect(timeLeft({ status: 'ACTIVE', expires_at: null }, '2027-01-01T23:40:00+06:00')).toBeNull()
  })
})
