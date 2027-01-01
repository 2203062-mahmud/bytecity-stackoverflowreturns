<script setup lang="ts">
import { computed, ref } from 'vue'
import AppCard from '@/components/AppCard.vue'
import AppIcon from '@/components/AppIcon.vue'
import BankMarks from '@/components/BankMarks.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import DataState from '@/components/DataState.vue'
import FormError from '@/components/FormError.vue'
import PageBand from '@/components/PageBand.vue'
import StatusText from '@/components/StatusText.vue'
import { useBankAccess } from '@/composables/useAdmin'
import { useToast } from '@/composables/useToast'
import { BANK_MARKS, OFFICER_STATUS, PORTAL_STATUS } from '@/lib/domain'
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
const openPortals = computed(() => banks.data?.items.filter((bank) => bank.portal_status === 'ACTIVE').length ?? 0)
const initialsOf = (name: string) => name.split(/\s+/).slice(0, 2).map((word) => word.charAt(0).toUpperCase()).join('')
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
  <div class="on-board">
    <PageBand title="Banks" note="Who may use each bank's portal. Cases are handled the same way, whether a portal is open or not." lap>
      <template v-if="banks.data" #actions>
        <p class="open"><strong>{{ openPortals }} of {{ banks.data.items.length }}</strong><span class="muted">portals open</span></p>
      </template>
    </PageBand>
    <div class="board">
      <div v-if="failed" class="failed"><FormError>That didn't work. {{ failed.message }}</FormError></div>
      <DataState :resource="banks" :is-empty="(answer) => answer.items.length === 0" empty="No banks yet.">
        <template #loading><div class="grid" aria-hidden="true"><i v-for="card in 5" :key="card" class="blank" /></div></template>
        <template #default="{ data }">
          <AppCard v-if="waiting.length" class="waiting" title="Waiting for your approval">
            <ul>
              <li v-for="{ bank, officer } in waiting" :key="officer.officer_id">
                <span class="initials" aria-hidden="true">{{ initialsOf(officer.name) }}</span>
                <div class="who"><strong>{{ officer.name }}</strong><p class="muted">{{ officer.email }}</p></div>
                <div class="from"><BankMarks :banks="[bank.bank]" /><p class="muted">Asked {{ dateTime(officer.created_at_real) }}</p></div>
                <div class="buttons">
                  <button type="button" :disabled="busy" @click="rejectOfficer(officer)">Reject</button>
                  <button type="button" class="primary" :disabled="busy" @click="approveOfficer(officer, bank)"><AppIcon name="check" />Approve</button>
                </div>
              </li>
            </ul>
          </AppCard>

          <ul class="grid banks">
            <li v-for="bank in data.items" :key="bank.bank" class="bank" :class="{ closed: bank.portal_status === 'SUSPENDED' }">
              <header>
                <span class="mark" aria-hidden="true">{{ BANK_MARKS[bank.bank] }}</span>
                <div>
                  <h2>{{ bank.name }}</h2>
                  <StatusText v-if="bank.connected_in_latest_run" :value="{ text: 'Connected to this run', tone: 'info' }" />
                  <span v-else class="muted">Not in the latest run</span>
                </div>
              </header>
              <div class="numbers">
                <RouterLink :to="`/admin/cases?bank=${bank.bank}&state=OPEN`"><AppIcon name="briefcase" :size="20" /><strong>{{ count(bank.open_cases) }}</strong><span class="muted">open {{ bank.open_cases === 1 ? 'case' : 'cases' }}</span></RouterLink>
                <p><AppIcon name="snowflake" :size="20" /><strong>{{ count(bank.active_freezes) }}</strong><span class="muted">active {{ bank.active_freezes === 1 ? 'freeze' : 'freezes' }}</span></p>
              </div>
              <div class="team">
                <p v-if="!decidedOf(bank).length" class="muted">No officer yet</p>
                <details v-else>
                  <summary>{{ decidedOf(bank).length === 1 ? '1 officer' : `${decidedOf(bank).length} officers` }}</summary>
                  <ul>
                    <li v-for="officer in decidedOf(bank)" :key="officer.officer_id">
                      <span class="initials" aria-hidden="true">{{ initialsOf(officer.name) }}</span>
                      <div class="who">{{ officer.name }}<p class="muted">{{ officer.email }}</p></div>
                      <button v-if="officer.status === 'REJECTED'" type="button" :disabled="busy" @click="approveOfficer(officer, bank)">Approve after all</button>
                      <StatusText v-else :labels="OFFICER_STATUS" :value="officer.status" />
                    </li>
                  </ul>
                </details>
                <StatusText class="state" chip :labels="PORTAL_STATUS" :value="bank.portal_status" />
              </div>
              <footer>
                <button v-if="bank.portal_status === 'SUSPENDED'" type="button" class="primary" :disabled="busy" @click="reinstateBank(bank)">Open portal again</button>
                <button v-else type="button" class="danger" :disabled="busy" @click="askToSuspend(bank)">Suspend portal</button>
              </footer>
            </li>
          </ul>
        </template>
      </DataState>
    </div>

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
.open { display: grid; text-align: right; }
.open strong { font-size: var(--size-statement); line-height: 1.2; }
.board { position: relative; margin-top: -2.5rem; padding: 0 1.25rem 1.25rem; }
.failed { margin-bottom: var(--space-16); padding: var(--space-12) 1.5rem; background: var(--surface); border: 1px solid var(--critical); border-radius: var(--radius-card); }
p, strong, h2 { overflow-wrap: anywhere; }
.who { flex: 1; }
.who .muted, .from .muted { font-size: var(--size-small); }
.initials { flex: none; display: grid; place-items: center; width: 2.5rem; height: 2.5rem; background: color-mix(in srgb, var(--primary) 13%, var(--surface)); border-radius: 50%; color: color-mix(in srgb, var(--primary) 75%, var(--text)); font-size: var(--size-small); font-weight: 600; }

.waiting { margin-bottom: 1.25rem; }
.waiting li { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-12) var(--space-16); padding: var(--space-16) 1.5rem; border-top: 1px solid var(--border); }
.from { flex: 1; }
.buttons { display: flex; gap: var(--space-8); }

.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 22rem), 1fr)); align-items: start; gap: 1.25rem; }
.bank { display: flex; flex-direction: column; overflow: clip; background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-card); transition: border-color var(--motion); }
.bank:hover { border-color: var(--primary); }
.bank > header { display: flex; align-items: center; gap: var(--space-12); padding: 1.25rem; background: var(--table-head); border-bottom: 1px solid var(--border); }
.bank > header > div { flex: 1; }
h2 { font-size: var(--size-reading); line-height: 1.3; }
header :is(.muted, .status.info) { font-size: var(--size-small); }
.mark { flex: none; display: grid; place-items: center; width: 3rem; height: 3rem; background: var(--primary); border-radius: var(--radius-card); color: var(--on-primary); font-weight: 600; }
.closed .mark { background: var(--outline); }
.closed .mark { color: var(--surface); }
.numbers { display: grid; grid-template-columns: 1fr 1fr; }
.numbers > * { display: grid; grid-template-columns: auto 1fr; align-items: center; gap: 0 var(--space-12); padding: 1.25rem; color: var(--text); text-decoration: none; transition: background-color var(--motion); }
.numbers > * + * { border-left: 1px solid var(--border); }
.numbers a:hover { background: var(--hover); }
.numbers .icon { grid-row: span 2; color: var(--primary); }
.numbers strong { font-size: var(--size-title); line-height: 1.2; font-variant-numeric: tabular-nums; }
.numbers .muted { font-size: var(--size-small); }
.team { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-12); padding: var(--space-12) 1.25rem; border-top: 1px solid var(--border); }
.team > details { flex: 1; }
.team li { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-8) var(--space-12); padding-block: var(--space-12); }
.team li + li { border-top: 1px solid var(--border); }
.bank > footer { padding: var(--space-12) 1.25rem 1.25rem; }
.bank > footer > button { width: 100%; }
.blank { display: block; height: 18rem; background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-card); }

@container page (max-width: 719px) {
  .board { padding: 0 var(--space-12) var(--space-12); }
  .open { text-align: left; }
  .from { flex-basis: 100%; }
  .buttons { display: grid; grid-template-columns: 1fr 1fr; width: 100%; }
}
</style>
