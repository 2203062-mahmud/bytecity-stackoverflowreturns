import { describe, expect, it } from 'vitest'
import { tellStory } from '@/lib/caseStory'
import type { Decision, TimelineStep } from '@/lib/types'

const step = (seq: number, type: TimelineStep['type'], more: Partial<TimelineStep> = {}) =>
  ({ seq, type, status: 'DONE', decision_id: null, ...more }) as TimelineStep
const decision = (decision_id: string) => ({ decision_id }) as Decision
const shape = (steps: TimelineStep[], decisions: Decision[] = []) =>
  tellStory(steps, decisions).entries.map((entry) => entry.steps.map((one) => one.seq).join('+') + (entry.decision ? `:${entry.decision.decision_id}` : ''))

describe('the story of a case', () => {
  it('folds three or more lookups in a row, and never loses a step', () => {
    const steps = ['MESSAGE', 'LOOKUP', 'LOOKUP', 'LOOKUP', 'LLM', 'LOOKUP', 'LOOKUP'].map((type, at) => step(at + 1, type as never))
    expect(shape(steps)).toEqual(['1', '2+3+4', '5', '6', '7'])
  })

  it('keeps a lookup that failed or has no answer yet in the open', () => {
    const steps = [step(1, 'LOOKUP'), step(2, 'LOOKUP'), step(3, 'LOOKUP', { status: 'UNKNOWN' }), step(4, 'LOOKUP')]
    expect(shape(steps)).toEqual(['1', '2', '3', '4'])
  })

  it('puts each decision once, at the step that made it', () => {
    const steps = [step(1, 'ACTION', { decision_id: 'a' }), step(2, 'DECISION', { decision_id: 'a' }), step(3, 'ACTION', { decision_id: 'b' }), step(4, 'ACTION', { decision_id: 'b' })]
    expect(shape(steps, [decision('a'), decision('b')])).toEqual(['1', '2:a', '3:b', '4'])
  })

  it('gives back a decision that no step mentions', () => {
    expect(tellStory([step(1, 'MESSAGE')], [decision('lost')]).unplaced).toEqual([decision('lost')])
  })
})
