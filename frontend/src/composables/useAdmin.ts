import { computed, ref, toValue, type MaybeRefOrGetter } from 'vue'
import { api, type FailureFilters } from '@/lib/api'
import type { BankId } from '@/lib/domain'
import { useAction } from './useAction'
import { POLL, useResource } from './useResource'
import { useSelectedRun } from './useRuns'

export function useOverview() {
  const { runId } = useSelectedRun()
  return useResource((signal) => api.admin.overview({ run_id: runId.value }, signal), {
    key: () => runId.value,
    pollMs: POLL.live,
  })
}

export function useCosts() {
  const { runId } = useSelectedRun()
  return useResource((signal) => api.admin.costs({ run_id: runId.value }, signal), {
    key: () => runId.value,
    pollMs: POLL.calm,
  })
}

export function useFailures(filters: MaybeRefOrGetter<FailureFilters>) {
  const { runId } = useSelectedRun()
  const query = () => ({ ...toValue(filters), run_id: runId.value })
  return useResource((signal) => api.admin.failures(query(), signal), {
    key: () => JSON.stringify(query()),
    pollMs: POLL.calm,
  })
}

// Goes up when this admin changes an officer or a bank, so that the count in the menu follows at once.
const accessChanges = ref(0)

/** How many officers wait for approval, over all banks. */
export function usePendingOfficers() {
  const banks = useResource((signal) => api.admin.banks(signal), { key: () => accessChanges.value, pollMs: POLL.calm })
  return computed(() => banks.data?.items.flatMap((bank) => bank.officers).filter((one) => one.status === 'PENDING').length ?? 0)
}

export function useBankAccess() {
  const banks = useResource((signal) => api.admin.banks(signal), { pollMs: POLL.calm })

  const thenRefresh = <Id>(change: (id: Id) => Promise<unknown>) =>
    useAction(async (id: Id) => {
      await change(id)
      accessChanges.value += 1
      await banks.refresh()
    })

  return {
    banks,
    approve: thenRefresh((officerId: string) => api.admin.approveOfficer(officerId)),
    reject: thenRefresh((officerId: string) => api.admin.rejectOfficer(officerId)),
    suspend: thenRefresh((bank: BankId) => api.admin.suspendBank(bank)),
    reinstate: thenRefresh((bank: BankId) => api.admin.reinstateBank(bank)),
  }
}
