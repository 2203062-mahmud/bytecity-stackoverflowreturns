/** Joins a case's steps with its decisions, so that each decision is read where it was made. */
import type { Decision, TimelineStep } from './types'

export interface StoryEntry {
  /** One step, or several lookups in a row that are folded into one line. */
  steps: [TimelineStep, ...TimelineStep[]]
  decision: Decision | null
}

const FOLD_FROM = 3
const isPlainLookup = (step: TimelineStep) => step.type === 'LOOKUP' && step.status === 'DONE'

export function tellStory(steps: TimelineStep[], decisions: Decision[]): { entries: StoryEntry[]; unplaced: Decision[] } {
  const placed = new Map<TimelineStep, Decision>()
  const unplaced = decisions.filter((decision) => {
    const about = steps.filter((step) => step.decision_id === decision.decision_id && !placed.has(step))
    const step = about.find((one) => one.type === 'DECISION') ?? about[0]
    if (step) placed.set(step, decision)
    return !step
  })

  const entries: StoryEntry[] = []
  let lookups: TimelineStep[] = []
  const endLookups = () => {
    const [first, ...others] = lookups
    if (first && lookups.length >= FOLD_FROM) entries.push({ steps: [first, ...others], decision: null })
    else for (const step of lookups) entries.push({ steps: [step], decision: null })
    lookups = []
  }
  for (const step of steps) {
    const decision = placed.get(step) ?? null
    if (isPlainLookup(step) && !decision) lookups.push(step)
    else {
      endLookups()
      entries.push({ steps: [step], decision })
    }
  }
  endLookups()
  return { entries, unplaced }
}
