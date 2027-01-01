import { toValue, type MaybeRefOrGetter } from 'vue'
import { api, type CaseFilters, type FreezeFilters } from '@/lib/api'
import { completeFreezes, lacksFreezeFields } from '@/lib/repair'
import { lastSeq, mergeSteps } from '@/lib/timeline'
import type { CaseDetail, TimelineStep } from '@/lib/types'
import { useAction } from './useAction'
import { POLL, useResource } from './useResource'
import { useSelectedRun } from './useRuns'

export function useCases(filters: MaybeRefOrGetter<CaseFilters>) {
  const { runId } = useSelectedRun()
  const query = () => ({ ...toValue(filters), run_id: runId.value })
  return useResource((signal) => api.cases.list(query(), signal), {
    key: () => JSON.stringify(query()),
    pollMs: POLL.live,
  })
}

export function useFreezes(filters: MaybeRefOrGetter<FreezeFilters>) {
  const { runId } = useSelectedRun()
  const query = () => ({ ...toValue(filters), run_id: runId.value })
  return useResource((signal) => api.freezes.list(query(), signal), {
    key: () => JSON.stringify(query()),
    pollMs: POLL.live,
  })
}

/** Everything on one case's page. */
export function useCase(caseId: string) {
  const { runId } = useSelectedRun()
  const detail = useResource((signal) => loadCase(caseId, runId.value, signal), { pollMs: () => pace(POLL.live) })
  const timeline = useResource<TimelineStep[]>((signal) => loadSteps(caseId, signal), {
    pollMs: () => pace(POLL.live),
  })
  const moneyMap = useResource((signal) => api.cases.moneyMap(caseId, signal), { pollMs: () => pace(POLL.calm) })
  const links = useResource((signal) => api.cases.links(caseId, signal), { pollMs: () => pace(POLL.calm) })

  // A closed case can still change, because a new bank rule can put its freezes under review.
  function pace(whileOpen: number): number {
    return detail.data?.state === 'CLOSED' ? POLL.rare : whileOpen
  }

  return { detail, timeline, moneyMap, links }
}

async function loadCase(caseId: string, runId: string | null, signal: AbortSignal): Promise<CaseDetail> {
  const detail = await api.cases.get(caseId, signal)
  if (!lacksFreezeFields(detail)) return detail
  const known = await api.freezes.list({ run_id: runId, limit: 100 }, signal).catch(() => null)
  return completeFreezes(detail, known?.items ?? [])
}

/** All steps, from the first one: the backend numbers them again whenever one is added in the middle. */
async function loadSteps(caseId: string, signal: AbortSignal): Promise<TimelineStep[]> {
  let steps: TimelineStep[] = []
  for (;;) {
    const after = lastSeq(steps)
    const { items } = await api.cases.timeline(caseId, after, signal)
    steps = mergeSteps(steps, items)
    if (lastSeq(steps) === after) return steps
  }
}

export const useCorrection = (caseId: string) =>
  useAction((decisionId: string, verdict: Parameters<typeof api.cases.correct>[1]['correct_verdict'], reason: string) =>
    api.cases.correct(caseId, { decision_id: decisionId, correct_verdict: verdict, reason }),
  )
