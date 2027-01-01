<script setup lang="ts">
import BankMarks from '@/components/BankMarks.vue'
import type { Column } from '@/components/DataTable.vue'
import EmptyState from '@/components/EmptyState.vue'
import FilterBar from '@/components/FilterBar.vue'
import FilterSelect from '@/components/FilterSelect.vue'
import PageBand from '@/components/PageBand.vue'
import StatusText from '@/components/StatusText.vue'
import TableCard from '@/components/TableCard.vue'
import { useFailures } from '@/composables/useAdmin'
import { useListQuery } from '@/composables/useListQuery'
import { usePanel } from '@/composables/usePanel'
import type { FailureFilters } from '@/lib/api'
import { FAILURE_TYPE, labelOf } from '@/lib/domain'
import { timeOnly } from '@/lib/format'
import { plainWords } from '@/lib/plainWords'
import type { Failure } from '@/lib/types'

const { filters, params, setFilter, setOffset } = useListQuery<FailureFilters>(['type'])
const failures = useFailures(params)
const { casePath } = usePanel()

const COLUMNS: Column[] = [
  { key: 'what', label: 'What happened', width: '34%', narrow: 'title' },
  { key: 'solved', label: 'Solved?', narrow: 'corner' },
  { key: 'recovery', label: 'How', width: '28%' },
  { key: 'bank', label: 'Bank' },
  { key: 'time', label: 'Time', align: 'end' },
]
/** "REQUEST_FREEZE ended as FAILED" becomes "Request freeze ended as failed". */
const failureText = (text: string) => {
  const words = plainWords(text).replace(/ended as [A-Z]+$/, (end) => end.toLowerCase())
  return words.charAt(0).toUpperCase() + words.slice(1)
}
const linkOf = (failure: Failure) => (failure.case_id ? { to: casePath(failure.case_id), text: 'Open the case of this failure' } : null)
</script>

<template>
  <div class="on-board">
    <PageBand title="Failures" note="What broke in this run, and how the system dealt with it." lap />
    <TableCard label="Failures" :resource="failures" :columns="COLUMNS" :row-key="(failure) => failure.id" :row-link="linkOf" :noun="['failure', 'failures']" @move="setOffset">
      <template #filters>
        <FilterBar :is-filtered="!!filters.type" @clear="setFilter('type', '')">
          <FilterSelect name="Kind" :options="FAILURE_TYPE" :value="filters.type" @change="setFilter('type', $event)" />
        </FilterBar>
      </template>
      <template #empty>
        <EmptyState v-if="filters.type" title="No failure of this kind" text="Choose another kind, or clear the filter." />
        <EmptyState v-else title="Nothing has failed" text="If a bank doesn't answer or the AI breaks down, you see here what happened and how it was solved." />
      </template>

      <template #cell-what="{ row }"><strong>{{ failureText(row.summary) }}</strong><p class="muted">{{ labelOf(FAILURE_TYPE, row.type).text }}</p></template>
      <template #cell-solved="{ row }"><StatusText chip :value="row.recovered ? { text: 'Solved', tone: 'good' } : { text: 'Not solved', tone: 'bad' }" /></template>
      <template #cell-recovery="{ row }"><span v-if="row.recovery">{{ row.recovery }}</span></template>
      <template #cell-bank="{ row }"><BankMarks v-if="row.bank" :banks="[row.bank]" /></template>
      <template #cell-time="{ row }"><span class="muted">{{ timeOnly(row.at) }}</span></template>
    </TableCard>
  </div>
</template>
