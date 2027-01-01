<script setup lang="ts">
import { computed } from 'vue'
import MoneyLine from './MoneyLine.vue'
import StatusText from './StatusText.vue'
import { nextToEnd, timeLeft } from '@/lib/countdown'
import { ATTENTION, BANK_NAMES, CASE_KIND, CASE_STATE, OUTCOME, humanise, labelOf } from '@/lib/domain'
import { taka, timeOnly } from '@/lib/format'
import { moneyStatement } from '@/lib/moneyLine'
import type { CaseDetail, MoneyMap } from '@/lib/types'

/** What matters first: how much of the money is held, and how long it stays held. */
const props = defineProps<{ detail: CaseDetail; totals: MoneyMap['totals'] | null }>()

const hasMoney = computed(() => props.detail.amount_stolen > 0)
// The sentence and the line below it must never disagree, so both come from the map once it's here.
const statement = computed(() => {
  const { amount_stolen: stolen, amount_frozen: frozen, state } = props.detail
  return moneyStatement(props.totals?.stolen ? props.totals : { stolen, frozen }, state === 'CLOSED').replace(' Tk', '\u00a0Tk')
})
const urgent = computed(() => nextToEnd(props.detail.freezes, props.detail.city_now))
const left = computed(() => (urgent.value ? timeLeft(urgent.value, props.detail.city_now) : null))
</script>

<template>
  <header>
    <div class="title">
      <h1>Case {{ detail.city_case_id }}</h1>
      <span>{{ labelOf(CASE_KIND, detail.kind).text }}</span>
      <StatusText :labels="CASE_STATE" :value="detail.state" />
      <StatusText v-if="detail.outcome" :labels="OUTCOME" :value="detail.outcome" />
    </div>
    <div v-if="detail.attention.length || detail.attention_reason" class="attention">
      <StatusText v-for="flag in detail.attention" :key="flag" class="flag" :labels="ATTENTION" :value="flag" />
      <span v-if="detail.attention_reason">{{ detail.attention_reason }}</span>
    </div>

    <div class="money" :class="{ none: !hasMoney }">
      <p class="statement">{{ statement }}</p>
      <div v-if="urgent && left" class="deadline" :class="left.tone">
        <p class="left">{{ left.text }}</p>
        <p>
          {{ taka(urgent.amount) }} freeze at {{ BANK_NAMES[urgent.bank] }} ends at {{ timeOnly(urgent.expires_at) }}.
          <template v-if="urgent.needs.length">Still needed: {{ urgent.needs.map(humanise).join(', ').toLowerCase() }}.</template>
        </p>
      </div>
      <MoneyLine v-if="hasMoney && totals?.stolen" class="line" :totals="totals" />
    </div>

    <p v-if="detail.view === 'TRAIL_BANK'" class="muted reading">
      Your bank holds an account on this money's trail. The caller's details and other banks' full account numbers are
      hidden, because they belong to another bank's customers.
    </p>
  </header>
</template>

<style scoped>
header { display: grid; gap: var(--space-8); }
.title { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 var(--space-16); }
h1 { font-size: var(--size-title); letter-spacing: 0; }
.attention { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 var(--space-12); font-size: var(--size-reading); }
.flag { font-weight: 600; }

.money { display: grid; grid-template-columns: 1fr minmax(16rem, 22rem); align-items: end; gap: var(--space-16) var(--space-48); margin-block: var(--space-16) var(--space-8); }
.statement { grid-column: 1; font-size: var(--size-display); font-weight: 600; letter-spacing: -0.02em; line-height: 1.1; text-wrap: balance; }
.none .statement { color: var(--muted); font-size: var(--size-title); font-weight: 400; letter-spacing: 0; }
.line { grid-column: 1 / -1; }
.left { font-size: var(--size-title); font-weight: 600; line-height: 1.3; font-variant-numeric: tabular-nums; }
.soon .left { color: var(--accent); }
.bad .left { color: var(--critical); }

@media (max-width: 899px) {
  .money { grid-template-columns: 1fr; }
  .line { grid-row: 2; }
  .statement { font-size: var(--size-statement); }
}
</style>
