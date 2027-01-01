<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import BankMarks from '@/components/BankMarks.vue'
import type { Column } from '@/components/DataTable.vue'
import EmptyState from '@/components/EmptyState.vue'
import FilterBar from '@/components/FilterBar.vue'
import FilterSelect from '@/components/FilterSelect.vue'
import MoneyBar from '@/components/MoneyBar.vue'
import PageBand from '@/components/PageBand.vue'
import StatusText from '@/components/StatusText.vue'
import TableCard from '@/components/TableCard.vue'
import { useCases } from '@/composables/useCases'
import { useListQuery } from '@/composables/useListQuery'
import { usePanel } from '@/composables/usePanel'
import type { CaseFilters } from '@/lib/api'
import { ATTENTION, BANK_OPTIONS, CASE_KIND, CASE_STATE, CASE_STATE_FILTER, OUTCOME, labelOf } from '@/lib/domain'
import { count, dayOnly, taka, timeOnly } from '@/lib/format'
import { frozenShare } from '@/lib/moneyLine'
import type { CaseSummary } from '@/lib/types'

const { isAdmin, casePath } = usePanel()
const { filters, params, setFilter, setOffset } = useListQuery<CaseFilters>(['state', 'attention', 'outcome', 'bank'])
const cases = useCases(params)
const router = useRouter()
const isFiltered = computed(() => Object.keys(filters.value).length > 0)
const clear = () => router.replace({ query: {} })

const COLUMNS: Column[] = [
  { key: 'case', label: 'Case', narrow: 'title' },
  { key: 'attention', label: 'Needs attention', width: '30%', narrow: 'line' },
  { key: 'state', label: 'State', narrow: 'corner' },
  { key: 'money', label: 'Money frozen', width: '18%', narrow: 'line' },
  { key: 'banks', label: 'Banks' },
  { key: 'opened', label: 'Opened', align: 'end' },
]
const linkOf = (item: CaseSummary) => ({ to: casePath(item.case_id), text: `Open case ${item.city_case_id}` })
</script>

<template>
  <div class="on-board">
    <PageBand title="Cases" note="Every report the AI works on, and where its money stands." lap />
    <TableCard label="Cases" :resource="cases" :columns="COLUMNS" :row-key="(item) => item.case_id" :row-link="linkOf" :noun="['case', 'cases']" @move="setOffset">
      <template #filters>
        <FilterBar :is-filtered="isFiltered" @clear="clear">
          <FilterSelect name="Attention" :options="ATTENTION" :value="filters.attention" @change="setFilter('attention', $event)" />
          <FilterSelect name="State" :options="CASE_STATE_FILTER" :value="filters.state" @change="setFilter('state', $event)" />
          <FilterSelect name="Outcome" :options="OUTCOME" :value="filters.outcome" @change="setFilter('outcome', $event)" />
          <FilterSelect v-if="isAdmin" name="Bank" :options="BANK_OPTIONS" :value="filters.bank" @change="setFilter('bank', $event)" />
        </FilterBar>
      </template>
      <template #empty>
        <EmptyState v-if="isFiltered" title="No case matches your filters" text="Try fewer filters, or another run." />
        <EmptyState v-else title="No cases yet" text="A case appears here as soon as a customer writes about stolen or frozen money." />
      </template>

      <template #cell-case="{ row }"><strong class="id">{{ row.city_case_id }}</strong><p class="muted">{{ labelOf(CASE_KIND, row.kind).text }}</p></template>
      <template #cell-attention="{ row }">
        <template v-if="row.attention.length || row.attention_reason">
          <StatusText v-for="flag in row.attention" :key="flag" class="flag" :labels="ATTENTION" :value="flag" />
          <p class="reason">{{ row.attention_reason }}</p>
        </template>
      </template>
      <template #cell-state="{ row }"><StatusText v-if="row.outcome" chip :labels="OUTCOME" :value="row.outcome" /><StatusText v-else chip :labels="CASE_STATE" :value="row.state" /></template>
      <template #cell-money="{ row }">
        <div v-if="row.amount_stolen > 0" class="money"><p><strong>{{ count(row.amount_frozen) }}</strong> <span class="muted">of {{ taka(row.amount_stolen) }}</span></p><MoneyBar :parts="frozenShare(row)" /></div>
        <span v-else class="muted">No stolen money found</span>
      </template>
      <template #cell-banks="{ row }"><BankMarks :banks="row.banks_involved" /></template>
      <template #cell-opened="{ row }"><span>{{ timeOnly(row.opened_at) }}</span><p class="muted">{{ dayOnly(row.opened_at) }}</p></template>
    </TableCard>
  </div>
</template>

<style scoped>
.id { font-size: var(--size-reading); white-space: nowrap; }
.flag { margin-right: var(--space-12); font-weight: 600; }
.reason { display: -webkit-box; overflow: hidden; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
.money { display: grid; gap: 6px; min-width: 9rem; font-variant-numeric: tabular-nums; }
</style>
