<script setup lang="ts">
import { computed } from 'vue'
import DataState from '@/components/DataState.vue'
import EmptyState from '@/components/EmptyState.vue'
import FilterTabs from '@/components/FilterTabs.vue'
import ListPager from '@/components/ListPager.vue'
import ListSkeleton from '@/components/ListSkeleton.vue'
import PageBand from '@/components/PageBand.vue'
import StatusText from '@/components/StatusText.vue'
import { useFailures } from '@/composables/useAdmin'
import { useListQuery } from '@/composables/useListQuery'
import { usePanel } from '@/composables/usePanel'
import type { FailureFilters } from '@/lib/api'
import { BANK_NAMES, FAILURE_TYPE, labelOf } from '@/lib/domain'
import { NONE, count, timeOnly } from '@/lib/format'

const { filters, params, setFilter, setOffset } = useListQuery<FailureFilters>(['type'])
const failures = useFailures(params)
const { casePath } = usePanel()
const note = computed(() => {
  const total = failures.data?.total
  return total === undefined ? '\u00a0' : `${count(total)} ${total === 1 ? 'failure' : 'failures'} ${filters.value.type ? 'of this kind' : 'in this run'}`
})
</script>

<template>
  <div>
    <PageBand title="Failures" :note="note">
      <template #tools><FilterTabs name="Type" :options="FAILURE_TYPE" :value="filters.type" @change="setFilter('type', $event)" /></template>
    </PageBand>
    <DataState :resource="failures" edge :is-empty="(page) => page.total === 0">
      <template #loading><ListSkeleton /></template>
      <template #empty>
        <EmptyState v-if="filters.type" title="No failure of this kind"><button type="button" @click="setFilter('type', '')">Show all failures</button></EmptyState>
        <EmptyState v-else title="Nothing has failed" text="If a bank doesn't answer or the AI breaks down, you see here what happened and how it was solved." />
      </template>
      <template #default="{ data }">
        <table class="sheet" role="table">
          <thead role="rowgroup">
            <tr role="row"><th role="columnheader">Time</th><th role="columnheader">What happened</th><th role="columnheader">Bank</th><th role="columnheader">Solved?</th><th role="columnheader">Case</th></tr>
          </thead>
          <tbody role="rowgroup">
            <tr v-for="failure in data.items" :key="failure.id" role="row">
              <td role="cell" class="time muted">{{ timeOnly(failure.at) }}</td>
              <td role="cell" class="what"><strong>{{ failure.summary }}</strong><p class="muted">{{ labelOf(FAILURE_TYPE, failure.type).text }}</p></td>
              <td role="cell" class="bank">{{ failure.bank ? BANK_NAMES[failure.bank] : NONE }}</td>
              <td role="cell" class="solved">
                <StatusText :value="failure.recovered ? { text: 'Solved', tone: 'good' } : { text: 'Not solved', tone: 'bad' }" />
                <p v-if="failure.recovery" class="muted">{{ failure.recovery }}</p>
              </td>
              <td role="cell" class="case"><RouterLink v-if="failure.case_id" class="row-link" :to="casePath(failure.case_id)">Open case</RouterLink><span v-else class="muted">No case</span></td>
            </tr>
          </tbody>
        </table>
        <ListPager v-bind="{ total: data.total, limit: data.limit, offset: data.offset }" @move="setOffset" />
      </template>
    </DataState>
  </div>
</template>

<style scoped>
.time, .case { white-space: nowrap; }
.what { width: 38%; }
.solved { width: 30%; }
@container page (max-width: 899px) {
  tr { grid-template: 'time bank' auto 'what what' auto 'solved solved' auto 'case case' auto / 1fr auto; }
  .time { grid-area: time; } .bank { grid-area: bank; } .what { grid-area: what; width: auto; } .solved { grid-area: solved; width: auto; } .case { grid-area: case; }
}
</style>
