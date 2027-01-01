<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import type { Column } from '@/components/DataTable.vue'
import EmptyState from '@/components/EmptyState.vue'
import FilterBar from '@/components/FilterBar.vue'
import FilterSelect from '@/components/FilterSelect.vue'
import PageBand from '@/components/PageBand.vue'
import StatusText from '@/components/StatusText.vue'
import TableCard from '@/components/TableCard.vue'
import { useFreezes } from '@/composables/useCases'
import { useListQuery } from '@/composables/useListQuery'
import { usePanel } from '@/composables/usePanel'
import { useCityNow } from '@/composables/useRuns'
import type { FreezeFilters } from '@/lib/api'
import { endingFirst, nextToEnd, timeLeft } from '@/lib/countdown'
import { BANK_NAMES, FREEZE_KIND, FREEZE_STATUS, humanise, labelOf } from '@/lib/domain'
import { taka, timeOnly } from '@/lib/format'
import type { Freeze } from '@/lib/types'

const { filters, params, setFilter, setOffset } = useListQuery<FreezeFilters>(['status'])
const freezes = useFreezes(params)
const cityNow = useCityNow()
const { casePath, documentPath } = usePanel()

const next = computed(() => nextToEnd(freezes.data?.items ?? [], cityNow.value))
const nextLeft = computed(() => (next.value ? timeLeft(next.value, cityNow.value) : null))
const COLUMNS: Column[] = [
  { key: 'left', label: 'Time left', narrow: 'title' },
  { key: 'amount', label: 'Amount', align: 'end', narrow: 'corner' },
  { key: 'account', label: 'Account' },
  { key: 'status', label: 'Status' },
  { key: 'needs', label: 'Still needed', width: '22%' },
  { key: 'rule', label: 'Rule' },
]
const linkOf = (freeze: Freeze) => ({ to: casePath(freeze.case_id), text: `Open the case of freeze ${freeze.freeze_id}` })
</script>

<template>
  <div class="on-board">
    <PageBand title="Freezes" note="Money that banks hold for us. The one that ends first is on top." lap>
      <template v-if="next && nextLeft" #actions>
        <div class="next">
          <p class="time" :class="nextLeft.tone"><AppIcon name="clock" :size="22" />{{ nextLeft.text }}</p>
          <p class="muted">
            {{ taka(next.amount) }} at {{ BANK_NAMES[next.bank] }} ends first, at {{ timeOnly(next.expires_at) }}
            <template v-if="next.needs?.length">Still needed: {{ next.needs.map(humanise).join(', ').toLowerCase() }}.</template>
          </p>
        </div>
      </template>
    </PageBand>
    <TableCard
      label="Freezes" :resource="freezes" :columns="COLUMNS" :row-key="(freeze) => `${freeze.case_id} ${freeze.freeze_id}`" :row-link="linkOf"
      :arrange="(rows) => endingFirst(rows, cityNow)" :noun="['freeze', 'freezes']" @move="setOffset"
    >
      <template #filters>
        <FilterBar :is-filtered="!!filters.status" @clear="setFilter('status', '')">
          <FilterSelect name="Status" :options="FREEZE_STATUS" :value="filters.status" @change="setFilter('status', $event)" />
        </FilterBar>
      </template>
      <template #empty>
        <EmptyState v-if="filters.status" title="No freeze has this status" text="Choose another status, or clear the filter." />
        <EmptyState v-else title="No freezes yet" text="A freeze appears here when the AI asks a bank to hold stolen money." />
      </template>

      <template #cell-left="{ row }">
        <StatusText v-if="timeLeft(row, cityNow)" class="left" :value="timeLeft(row, cityNow)!" />
        <span v-else-if="!row.expires_at" class="muted">No end</span>
        <p v-if="row.expires_at" class="muted">{{ timeLeft(row, cityNow) ? 'Ends' : 'End was' }} {{ timeOnly(row.expires_at) }}</p>
      </template>
      <template #cell-amount="{ row }"><strong class="amount">{{ taka(row.amount) }}</strong></template>
      <template #cell-account="{ row }"><strong>{{ row.account }}</strong><p class="muted">{{ BANK_NAMES[row.bank] }}</p></template>
      <template #cell-status="{ row }"><StatusText chip :labels="FREEZE_STATUS" :value="row.status" /><p class="muted kind">{{ labelOf(FREEZE_KIND, row.kind).text }}</p></template>
      <template #cell-needs="{ row }"><span v-if="row.needs?.length">{{ row.needs.map(humanise).join(', ') }}</span></template>
      <template #cell-rule="{ row }"><RouterLink class="above" :to="documentPath(row.basis)">{{ row.basis }}</RouterLink><p class="muted">{{ row.freeze_id }}</p></template>
    </TableCard>
  </div>
</template>

<style scoped>
.next { text-align: right; }
.time { display: flex; align-items: center; justify-content: flex-end; gap: var(--space-8); font-size: var(--size-statement); font-weight: 600; letter-spacing: -0.01em; line-height: 1.2; font-variant-numeric: tabular-nums; }
.time.soon { color: var(--accent); }
.time.bad { color: var(--critical); }
@container page (max-width: 719px) { .next { text-align: left; } .time { justify-content: flex-start; font-size: var(--size-title); } }
.left, .amount { font-size: var(--size-reading); font-weight: 600; white-space: nowrap; }
.kind { margin-top: 2px; }
.above { white-space: nowrap; }
</style>
