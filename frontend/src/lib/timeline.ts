import type { TimelineStep } from './types'

const isUnfinished = (step: TimelineStep) => step.status === 'PENDING' || step.status === 'UNKNOWN'

/**
 * The `after` value for the next request. A step keeps its `seq` when its result arrives,
 * so we ask again from just before the first unfinished step instead of only for new ones.
 */
export function resumeAfter(steps: TimelineStep[]): number {
  const unfinished = steps.find(isUnfinished)
  return unfinished ? unfinished.seq - 1 : lastSeq(steps)
}

export const lastSeq = (steps: TimelineStep[]): number => steps.at(-1)?.seq ?? 0

export function mergeSteps(known: TimelineStep[], incoming: TimelineStep[]): TimelineStep[] {
  const bySeq = new Map([...known, ...incoming].map((step) => [step.seq, step]))
  return [...bySeq.values()].sort((a, b) => a.seq - b.seq)
}
