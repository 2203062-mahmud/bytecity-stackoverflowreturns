<script setup lang="ts">
import { computed } from 'vue'
import DataState from '@/components/DataState.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { useBankAccess } from '@/composables/useAdmin'
import { OFFICER_STATUS, PORTAL_STATUS } from '@/lib/domain'
import { count, dateTime } from '@/lib/format'
import type { BankAccess } from '@/lib/types'

const { banks, approve, reject, suspend, reinstate } = useBankAccess()
const actions = [approve, reject, suspend, reinstate]
const busy = computed(() => actions.some((action) => action.busy))
const failed = computed(() => actions.find((action) => action.error)?.error)

function confirmSuspend({ bank, name }: BankAccess) {
  const question = `Suspend ${name}? Its officers lose the portal at once. The AI keeps working on its cases.`
  if (window.confirm(question)) void suspend.run(bank)
}
</script>

<template>
  <div class="stack">
    <h1>Banks</h1>
    <p class="soft">Suspending a bank only closes its portal. Cases are still handled.</p>
    <p v-if="failed" class="error" role="alert">{{ failed.message }}</p>
    <DataState v-slot="{ data }" :resource="banks" :is-empty="(answer) => answer.items.length === 0">
      <section v-for="bank in data.items" :key="bank.bank" class="box stack">
        <div class="row spread">
          <div class="row">
            <h2>{{ bank.name }}</h2>
            <StatusBadge :labels="PORTAL_STATUS" :value="bank.portal_status" />
            <span class="soft">
              {{ bank.connected_in_latest_run ? 'Connected in the latest run' : 'Not connected in the latest run' }},
              {{ count(bank.open_cases) }} open cases, {{ count(bank.active_freezes) }} active freezes
            </span>
          </div>
          <button v-if="bank.portal_status === 'SUSPENDED'" type="button" :disabled="busy" @click="reinstate.run(bank.bank)">
            Reinstate
          </button>
          <button v-else type="button" class="danger" :disabled="busy" @click="confirmSuspend(bank)">Suspend</button>
        </div>
        <p v-if="!bank.officers.length" class="soft">Nobody from this bank has asked for access.</p>
        <div v-else class="scroll">
          <table>
            <thead><tr><th>Officer</th><th>Email</th><th>Asked</th><th>Status</th><th></th></tr></thead>
            <tbody>
              <tr v-for="officer in bank.officers" :key="officer.officer_id">
                <td>{{ officer.name }}</td>
                <td>{{ officer.email }}</td>
                <td>{{ dateTime(officer.created_at_real) }}</td>
                <td><StatusBadge :labels="OFFICER_STATUS" :value="officer.status" /></td>
                <td>
                  <span class="row">
                    <button v-if="officer.status !== 'APPROVED'" type="button" :disabled="busy" @click="approve.run(officer.officer_id)">
                      Approve
                    </button>
                    <button v-if="officer.status === 'PENDING'" type="button" class="danger" :disabled="busy" @click="reject.run(officer.officer_id)">
                      Reject
                    </button>
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </DataState>
  </div>
</template>
