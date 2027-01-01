<script setup lang="ts">
import { computed } from 'vue'
import DataState from '@/components/DataState.vue'
import EmptyState from '@/components/EmptyState.vue'
import FilterTabs from '@/components/FilterTabs.vue'
import ListPager from '@/components/ListPager.vue'
import ListSkeleton from '@/components/ListSkeleton.vue'
import PageBand from '@/components/PageBand.vue'
import StatusText from '@/components/StatusText.vue'
import { useFreezes } from '@/composables/useCases'
import { useListQuery } from '@/composables/useListQuery'
import { usePanel } from '@/composables/usePanel'
import { useCityNow } from '@/composables/useRuns'
import type { FreezeFilters } from '@/lib/api'
import { endingFirst, nextToEnd, timeLeft } from '@/lib/countdown'
import { BANK_NAMES, FREEZE_KIND, FREEZE_STATUS, humanise, labelOf } from '@/lib/domain'
import { NONE, count, taka, timeOnly } from '@/lib/format'

const { filters, params, setFilter, setOffset } = useListQuery<FreezeFilters>(['status'])
const freezes = useFreezes(params)
const cityNow = useCityNow()
const { casePath, documentPath } = usePanel()

const items = computed(() => endingFirst(freezes.data?.items ?? [], cityNow.value))
const next = computed(() => nextToEnd(items.value, cityNow.value))
const nextLeft = computed(() => (next.value ? timeLeft(next.value, cityNow.value) : null))
const note = computed(() => {
  const total = freezes.data?.total
  return total === undefined ? '\u00a0' : `${count(total)} ${total === 1 ? 'freeze' : 'freezes'} ${filters.value.status ? 'match' : 'in this run'}`
})
</script>

<template>
  <div>
    <PageBand title="Freezes" :note="note">
      <div v-if="next && nextLeft" class="next">
        <p class="hero" :class="nextLeft.tone">{{ nextLeft.text }}</p>
        <p>
          The {{ taka(next.amount) }} freeze at {{ BANK_NAMES[next.bank] }} ends first, at {{ timeOnly(next.expires_at) }} city time.
          <template v-if="next.needs?.length">Still needed: {{ next.needs.map(humanise).join(', ').toLowerCase() }}.</template>
        </p>
      </div>
      <template #tools>
        <FilterTabs name="Status" :options="FREEZE_STATUS" :value="filters.status" @change="setFilter('status', $event)" />
      </template>
    </PageBand>
    <DataState :resource="freezes" edge :is-empty="(page) => page.total === 0">
      <template #loading><ListSkeleton /></template>
      <template #empty>
        <EmptyState v-if="filters.status" title="No freeze has this status">
          <button type="button" @click="setFilter('status', '')">Show all freezes</button>
        </EmptyState>
        <EmptyState v-else title="No freezes yet" text="A freeze appears here when the AI asks a bank to hold stolen money." />
      </template>
      <template #default="{ data }">
        <table class="sheet" role="table">
          <thead role="rowgroup">
            <tr role="row">
              <th role="columnheader">Time left</th><th role="columnheader" class="number">Amount</th><th role="columnheader">Account</th>
              <th role="columnheader">Status</th><th role="columnheader">Still needed</th><th role="columnheader">Rule</th><th role="columnheader">Case</th>
            </tr>
          </thead>
          <tbody role="rowgroup">
            <tr v-for="freeze in items" :key="`${freeze.case_id} ${freeze.freeze_id}`" role="row">
              <td role="cell" class="left">
                <StatusText v-if="timeLeft(freeze, cityNow)" :value="timeLeft(freeze, cityNow)!" />
                <span v-else-if="!freeze.expires_at" class="muted">No end</span>
                <p v-if="freeze.expires_at" class="muted">{{ timeLeft(freeze, cityNow) ? 'Ends' : 'End was' }} {{ timeOnly(freeze.expires_at) }}</p>
              </td>
              <td role="cell" class="number amount"><strong>{{ taka(freeze.amount) }}</strong></td>
              <td role="cell" class="account">{{ freeze.account }}<p class="muted">{{ BANK_NAMES[freeze.bank] }}</p></td>
              <td role="cell" class="status"><StatusText :labels="FREEZE_STATUS" :value="freeze.status" /><p class="muted">{{ labelOf(FREEZE_KIND, freeze.kind).text }}</p></td>
              <td role="cell" class="needs" :class="{ none: !freeze.needs?.length }"><span class="on-phone muted">Still needed: </span>{{ freeze.needs?.map(humanise).join(', ') || NONE }}</td>
              <td role="cell" class="rule"><RouterLink class="above" :to="documentPath(freeze.basis)">{{ freeze.basis }}</RouterLink><p class="muted">{{ freeze.freeze_id }}</p></td>
              <td role="cell" class="case"><RouterLink class="row-link" :to="casePath(freeze.case_id)">Open case</RouterLink></td>
            </tr>
          </tbody>
        </table>
        <ListPager v-bind="{ total: data.total, limit: data.limit, offset: data.offset }" @move="setOffset" />
      </template>
    </DataState>
  </div>
</template>

<style scoped>
.next { display: grid; gap: var(--space-8); font-size: var(--size-reading); }
.hero { font-size: var(--size-hero); font-weight: 600; letter-spacing: -0.03em; line-height: 1.05; font-variant-numeric: tabular-nums; }
.hero.soon { color: var(--accent); }
.hero.bad { color: var(--critical); }
.hero.muted { color: var(--text); }
.left :deep(.status) { font-size: var(--size-reading); font-weight: 600; }
.amount strong { font-size: var(--size-reading); }
.on-phone { display: none; }
@container page (max-width: 899px) {
  tr { grid-template: 'left amount' auto 'account status' auto 'needs needs' auto 'rule case' auto / 1fr auto; }
  .left { grid-area: left; } .amount { grid-area: amount; } .account { grid-area: account; }
  .status { grid-area: status; text-align: right; } .needs { grid-area: needs; } .rule { grid-area: rule; } .case { grid-area: case; align-self: end; text-align: right; }
  .needs.none { display: none; }
  .rule p { display: none; }
  .on-phone { display: inline; }
}
</style>
