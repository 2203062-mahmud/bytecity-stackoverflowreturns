/** Works out where to draw each account and arrow of a money map. Money moves from left to right. */
import type { MoneyPart } from './moneyLine'
import type { MoneyMap, MoneyNode } from './types'

export const CARD = { width: 168, height: 100 }
/** Each account starts with a bar, and the arrows join those bars into one line. */
export const BAR = 8
const COLUMN_GAP = { min: 88, max: 420 }
const ROW_GAP = 20
/** Room kept free between cards for an arrow that passes a column without stopping there. */
const LANE_HEIGHT = 28
/** Room under the cards for arrows that go back to an earlier account. */
const RETURN_HEIGHT = 72
export const ARROW_HEAD = 10
const LABEL_RISE = 16
const LABEL_HEIGHT = 20

export interface PlacedNode extends MoneyNode {
  x: number
  y: number
  received: number
  sent: number
}
export interface PlacedLink {
  from: string
  to: string
  /** Stolen money only, added up over all transfers between these two accounts. */
  amount: number
  thickness: number
  path: string
  label: Point
}
export interface MoneyDrawing {
  width: number
  height: number
  nodes: PlacedNode[]
  links: PlacedLink[]
}

interface Point {
  x: number
  y: number
}
type Link = Pick<PlacedLink, 'from' | 'to' | 'amount'>

/** Fills `width` as far as it can, and is wider only when the trail is too long for it. */
export function drawMoneyMap(map: MoneyMap, width = 0): MoneyDrawing {
  const links = joinTransfers(map)
  const column = findColumns(map.nodes, links)
  const routes = links.map((link) => routeOf(link, column))
  const centre = placeRows(map.nodes, column, routes)
  const columnCount = Math.max(0, ...column.values()) + 1
  const roomy = (width - columnCount * CARD.width) / (columnCount - 1 || 1)
  const stride = CARD.width + Math.min(COLUMN_GAP.max, Math.max(COLUMN_GAP.min, Math.floor(roomy)))
  const leftOf = (at: number) => at * stride
  /** Where an arrow touches a stop: the bar of an account, or the middle of a free lane. */
  const levelOf = (stop: string) => centre.get(stop)! - (column.has(stop) ? (CARD.height - BAR) / 2 : 0)

  const nodes = map.nodes.map((node) => ({
    ...node,
    x: leftOf(column.get(node.id)!),
    y: centre.get(node.id)! - CARD.height / 2,
    received: sum(links.filter((link) => link.to === node.id)),
    sent: sum(links.filter((link) => link.from === node.id)),
  }))
  const bottom = Math.max(0, ...nodes.map((node) => node.y + CARD.height))
  const largest = Math.max(1, ...links.map((link) => link.amount))

  return {
    width: Math.max(0, ...nodes.map((node) => node.x + CARD.width)),
    height: bottom + (routes.some((route) => !route) ? RETURN_HEIGHT : 0),
    nodes,
    links: separateLabels(stride, links.map((link, index) => {
      const route = routes[index]
      const points = route?.map((stop, step) => ({ x: leftOf(column.get(link.from)! + step), y: levelOf(stop) }))
      const place = (id: string): Point => ({ x: leftOf(column.get(id)!), y: centre.get(id)! + CARD.height / 2 })
      return {
        ...link,
        thickness: 2 + (6 * link.amount) / largest,
        ...(points ? forwardLine(points) : returnLine(place(link.from), place(link.to), bottom)),
      }
    })),
  }
}

/** Moves amounts down where one would cover another, as when several accounts pay out to cash. */
function separateLabels(stride: number, links: PlacedLink[]): PlacedLink[] {
  const lowest = new Map<number, number>()
  const moved = new Map<PlacedLink, Point>()
  for (const link of [...links].sort((a, b) => a.label.y - b.label.y)) {
    const gap = Math.floor(link.label.x / stride)
    const y = Math.max(link.label.y, (lowest.get(gap) ?? -Infinity) + LABEL_HEIGHT)
    lowest.set(gap, y)
    moved.set(link, { ...link.label, y })
  }
  return links.map((link) => ({ ...link, label: moved.get(link)! }))
}

const sum = (links: Link[]) => links.reduce((total, link) => total + link.amount, 0)

/** What became of the stolen money that reached this account. Money it sent on comes last, next to the arrow. */
export function partsOfStop({ role, received, sent, frozen, stolen_left }: PlacedNode): MoneyPart[] {
  const parts: MoneyPart[] =
    role === 'CASH' ? [{ fate: 'cash', text: 'taken out', amount: received }]
    : role === 'VICTIM' ? [{ fate: 'moved', text: 'stolen', amount: sent }]
    : role === 'MERCHANT' ? [{ fate: 'shop', text: 'at a shop', amount: received }]
    : [
        { fate: 'frozen', text: 'frozen', amount: frozen },
        { fate: 'loose', text: 'not frozen', amount: stolen_left - frozen },
        { fate: 'moved', text: 'sent on', amount: sent },
      ]
  return parts.filter((part) => part.amount > 0)
}

/** One arrow for each pair of accounts, oldest first. */
function joinTransfers({ nodes, edges }: MoneyMap): Link[] {
  const known = new Set(nodes.map((node) => node.id))
  const links = new Map<string, Link>()
  for (const { from, to, stolen_part } of [...edges].sort((a, b) => Date.parse(a.at) - Date.parse(b.at))) {
    if (from === to || !known.has(from) || !known.has(to)) continue
    const key = `${from} ${to}`
    links.set(key, { from, to, amount: (links.get(key)?.amount ?? 0) + stolen_part })
  }
  return [...links.values()]
}

/** Puts every account to the right of all the accounts that paid it. */
function findColumns(nodes: MoneyNode[], links: Link[]): Map<string, number> {
  const column = new Map<string, number>()
  const waiting = new Set(nodes.map((node) => node.id))
  while (waiting.size) {
    let ready = [...waiting].filter((id) => !links.some((link) => link.to === id && waiting.has(link.from)))
    // Money went round in a circle. Start it at the account that sent first.
    if (!ready.length) ready = [links.find((link) => waiting.has(link.from))!.from]
    for (const id of ready) {
      const payers = links.filter((link) => link.to === id && column.has(link.from))
      column.set(id, Math.max(0, ...payers.map((link) => column.get(link.from)! + 1)))
      waiting.delete(id)
    }
  }
  return column
}

/** The stops of an arrow, one for each column it touches, or `null` if it goes back to an earlier column. */
function routeOf({ from, to }: Link, column: Map<string, number>): string[] | null {
  const steps = column.get(to)! - column.get(from)!
  if (steps < 1) return null
  return [from, ...Array.from({ length: steps - 1 }, (_, step) => `${from} ${to} ${step}`), to]
}

/** The middle height of every stop. Each one sits near the stops before it, so that fewer arrows cross. */
function placeRows(nodes: MoneyNode[], column: Map<string, number>, routes: (string[] | null)[]): Map<string, number> {
  const columns: { id: string; height: number }[][] = []
  const add = (at: number, id: string, height: number) => (columns[at] ??= []).push({ id, height })
  const before = new Map<string, string[]>()

  for (const node of nodes) add(column.get(node.id)!, node.id, CARD.height)
  for (const route of routes) {
    route?.forEach((stop, step) => {
      if (step === 0) return
      before.set(stop, [...(before.get(stop) ?? []), route[step - 1]!])
      if (step < route.length - 1) add(column.get(route[0]!)! + step, stop, LANE_HEIGHT)
    })
  }

  const centre = new Map<string, number>()
  const wanted = (id: string) => {
    const heights = (before.get(id) ?? []).map((stop) => centre.get(stop)!)
    return heights.length ? heights.reduce((total, height) => total + height, 0) / heights.length : 0
  }
  for (const stops of columns) {
    const sorted = stops.map((stop) => ({ ...stop, wanted: wanted(stop.id) })).sort((a, b) => a.wanted - b.wanted)
    const total = sorted.reduce((height, stop) => height + stop.height + ROW_GAP, -ROW_GAP)
    let top = -total / 2
    for (const { id, height } of sorted) {
      centre.set(id, top + height / 2)
      top += height + ROW_GAP
    }
  }
  const highest = Math.min(0, ...nodes.map((node) => centre.get(node.id)! - CARD.height / 2))
  return new Map([...centre].map(([id, y]) => [id, y - highest]))
}

function forwardLine(points: Point[]): Pick<PlacedLink, 'path' | 'label'> {
  let start = { x: points[0]!.x + CARD.width, y: points[0]!.y }
  let path = `M ${start.x} ${start.y}`
  let label = start
  points.slice(1).forEach((point, index) => {
    const isLast = index === points.length - 2
    const end = { x: point.x - (isLast ? ARROW_HEAD : 0), y: point.y }
    const middle = (start.x + end.x) / 2
    path += ` C ${middle} ${start.y} ${middle} ${end.y} ${end.x} ${end.y}`
    // Above a straight arrow. On a curve, past its middle, so that the amounts of two crossing arrows don't meet.
    label =
      start.y === end.y
        ? { x: middle, y: end.y - LABEL_RISE }
        : { x: start.x + (end.x - start.x) * 0.58, y: start.y + (end.y - start.y) * 0.72 }
    if (!isLast) path += ` L ${end.x + CARD.width} ${end.y}`
    start = { x: end.x + CARD.width, y: end.y }
  })
  return { path, label }
}

function returnLine(from: Point, to: Point, bottom: number): Pick<PlacedLink, 'path' | 'label'> {
  const start = from.x + CARD.width * 0.7
  const end = to.x + CARD.width * 0.3
  const low = bottom + RETURN_HEIGHT
  return {
    path: `M ${start} ${from.y} C ${start} ${low} ${end} ${low} ${end} ${to.y + ARROW_HEAD}`,
    label: { x: (start + end) / 2, y: (from.y + to.y) / 8 + low * 0.75 },
  }
}
