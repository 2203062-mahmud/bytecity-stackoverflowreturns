<script setup lang="ts">
import { computed, ref } from 'vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import DataState from '@/components/DataState.vue'
import EmptyState from '@/components/EmptyState.vue'
import FormError from '@/components/FormError.vue'
import ListSkeleton from '@/components/ListSkeleton.vue'
import PageBand from '@/components/PageBand.vue'
import StatusText from '@/components/StatusText.vue'
import { useBankAccess } from '@/composables/useAdmin'
import { useToast } from '@/composables/useToast'
import { OFFICER_STATUS, PORTAL_STATUS } from '@/lib/domain'
import { count, dateTime } from '@/lib/format'
import type { BankAccess, Officer } from '@/lib/types'

const { banks, approve, reject, suspend, reinstate } = useBankAccess()
const { say } = useToast()
const busy = computed(() => [approve, reject, suspend, reinstate].some((action) => action.busy))
// A failed suspension is shown in its own window.
const failed = computed(() => [approve, reject, reinstate].find((action) => action.error)?.error)

const waiting = computed(() =>
  (banks.data?.items ?? []).flatMap((bank) => bank.officers.filter((one) => one.status === 'PENDING').map((officer) => ({ bank, officer }))),
)
const decidedOf = (bank: BankAccess) => bank.officers.filter((one) => one.status !== 'PENDING')

async function approveOfficer(officer: Officer, bank: BankAccess) {
  if (await approve.run(officer.officer_id)) say(`${officer.name} can now use ${bank.name}'s portal.`)
}
async function rejectOfficer(officer: Officer) {
  if (await reject.run(officer.officer_id)) say(`${officer.name}'s request was rejected.`)
}
async function reinstateBank(bank: BankAccess) {
  if (await reinstate.run(bank.bank)) say(`${bank.name}'s portal is open again.`)
}

const toSuspend = ref<BankAccess | null>(null)
const isAsking = ref(false)
function askToSuspend(bank: BankAccess) {
  suspend.clearError()
  toSuspend.value = bank
  isAsking.value = true
}
async function suspendBank() {
  const bank = toSuspend.value
  if (!bank || !(await suspend.run(bank.bank))) return
  isAsking.value = false
  say(`${bank.name}'s portal is suspended.`)
}
</script>

<template>
  <div>
    <PageBand title="Banks" note="Who may use each bank's portal. Cases are handled the same way, whether a portal is open or not." />
    <div v-if="failed" class="failed"><FormError>That didn't work. {{ failed.message }}</FormError></div>
    <DataState :resource="banks" edge :is-empty="(answer) => answer.items.length === 0">
      <template #loading><ListSkeleton :rows="5" /></template>
      <template #empty><EmptyState title="No banks yet" /></template>
      <template #default="{ data }">
        <section v-if="waiting.length" class="waiting">
          <h2>Waiting for your approval</h2>
          <ul>
            <li v-for="{ bank, officer } in waiting" :key="officer.officer_id">
              <div><strong>{{ officer.name }}</strong><p class="muted">{{ officer.email }}</p></div>
              <div>{{ bank.name }}<p class="muted">Asked {{ dateTime(officer.created_at_real) }}</p></div>
              <div class="buttons">
                <button type="button" :disabled="busy" @click="rejectOfficer(officer)">Reject</button>
                <button type="button" class="primary" :disabled="busy" @click="approveOfficer(officer, bank)">Approve</button>
              </div>
            </li>
          </ul>
        </section>

        <ul class="banks">
          <li v-for="bank in data.items" :key="bank.bank">
            <div class="bank">
              <div class="name"><h2>{{ bank.name }}</h2><StatusText :labels="PORTAL_STATUS" :value="bank.portal_status" /></div>
              <dl>
                <div><dt>Open cases</dt><dd>{{ count(bank.open_cases) }}</dd></div>
                <div><dt>Active freezes</dt><dd>{{ count(bank.active_freezes) }}</dd></div>
                <div><dt>Latest run</dt><dd>{{ bank.connected_in_latest_run ? 'Connected' : 'Not connected' }}</dd></div>
              </dl>
              <button v-if="bank.portal_status === 'SUSPENDED'" type="button" :disabled="busy" @click="reinstateBank(bank)">Open portal again</button>
              <button v-else type="button" class="danger" :disabled="busy" @click="askToSuspend(bank)">Suspend portal</button>
            </div>
            <details v-if="decidedOf(bank).length">
              <summary>{{ decidedOf(bank).length === 1 ? '1 officer' : `${decidedOf(bank).length} officers` }}</summary>
              <ul class="officers">
                <li v-for="officer in decidedOf(bank)" :key="officer.officer_id">
                  <div>{{ officer.name }}<p class="muted">{{ officer.email }}</p></div>
                  <StatusText :labels="OFFICER_STATUS" :value="officer.status" />
                  <button v-if="officer.status === 'REJECTED'" type="button" :disabled="busy" @click="approveOfficer(officer, bank)">Approve after all</button>
                </li>
              </ul>
            </details>
            <p v-else class="muted">No officer yet.</p>
          </li>
        </ul>
      </template>
    </DataState>

    <ConfirmDialog
      v-model:open="isAsking" :title="`Suspend ${toSuspend?.name}'s portal?`" confirm="Suspend portal" busy-text="Suspending…"
      :busy="suspend.busy" :error="suspend.error" @confirm="suspendBank"
    >
      <p>Its officers lose the portal at once, until you open it again.</p>
      <p class="muted">The AI keeps working on the bank's cases, and its freezes stay in place.</p>
    </ConfirmDialog>
  </div>
</template>

<style scoped>
.failed { padding: var(--space-16) var(--gutter); border-bottom: 1px solid var(--border); }
p, strong { overflow-wrap: anywhere; }
.waiting { padding-top: var(--space-24); background: var(--inset); border-bottom: 1px solid var(--border); }
.waiting > h2 { padding: 0 var(--gutter) var(--space-12); }
.waiting li { display: grid; grid-template-columns: 1fr 1fr auto; align-items: center; gap: var(--space-8) var(--space-32); padding: var(--space-16) var(--gutter); border-top: 1px solid var(--border); }
.buttons { display: flex; gap: var(--space-8); }

.banks > li { display: grid; gap: var(--space-12); padding: var(--space-24) var(--gutter); border-bottom: 1px solid var(--border); }
.bank { display: grid; grid-template-columns: minmax(12rem, 1fr) auto 10rem; align-items: center; gap: var(--space-12) var(--space-48); }
.bank > button { justify-self: end; }
h2 { font-size: var(--size-title); }
.waiting > h2 { font-size: var(--size-reading); }
dl { display: grid; grid-template-columns: repeat(3, 7rem); gap: var(--space-24); }
dt { color: var(--muted); font-size: var(--size-small); }
dd { font-size: var(--size-reading); font-weight: 600; }
.officers { margin-top: var(--space-8); max-width: 56rem; }
.officers li { display: grid; grid-template-columns: 1fr 9rem 10rem; align-items: center; gap: var(--space-8) var(--space-24); min-height: 3.5rem; padding-block: var(--space-8); border-top: 1px solid var(--border); }

@container page (max-width: 899px) {
  .bank { grid-template-columns: 1fr auto; }
  dl { grid-row: 2; grid-column: 1 / -1; grid-template-columns: repeat(3, auto); justify-content: start; }
  .officers li { grid-template-columns: 1fr auto; }
  .officers button { grid-column: 1 / -1; }
}
@container page (max-width: 639px) {
  .waiting li { grid-template-columns: 1fr; }
  .buttons { display: grid; grid-template-columns: 1fr 1fr; margin-top: var(--space-4); }
}
</style>
