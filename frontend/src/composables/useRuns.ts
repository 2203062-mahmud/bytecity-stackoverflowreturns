import { computed, readonly, ref } from 'vue'
import { api } from '@/lib/api'
import { POLL, useResource } from './useResource'

// Shared by all pages, so the chosen run stays chosen while moving around. `null` is the latest run.
const selectedRunId = ref<string | null>(null)

export function useSelectedRun() {
  return {
    runId: readonly(selectedRunId),
    selectRun: (runId: string | null) => {
      selectedRunId.value = runId
    },
  }
}

export function useRuns() {
  return useResource((signal) => api.runs.list({ limit: 100 }, signal), { pollMs: POLL.calm })
}

/** The chosen run's city time, or `null` when its clock isn't running. */
export function useCityNow() {
  const runs = useRuns()
  return computed(() => {
    const { value: chosen } = selectedRunId
    const run = runs.data?.items.find((one) => chosen === null || one.run_id === chosen)
    return run?.status === 'RUNNING' ? run.city_now : null
  })
}
