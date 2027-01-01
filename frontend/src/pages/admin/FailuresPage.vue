<script setup lang="ts">
import DataState from '@/components/DataState.vue'
import FilterSelect from '@/components/FilterSelect.vue'
import ListPager from '@/components/ListPager.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { useFailures } from '@/composables/useAdmin'
import { useListQuery } from '@/composables/useListQuery'
import { usePanel } from '@/composables/usePanel'
import type { FailureFilters } from '@/lib/api'
import { BANK_NAMES, FAILURE_TYPE } from '@/lib/domain'
import { NONE, dateTime } from '@/lib/format'

const { filters, params, setFilter, setOffset } = useListQuery<FailureFilters>(['type'])
const failures = useFailures(params)
const { casePath } = usePanel()
</script>

<template>
  <div class="stack">
    <h1>Failures</h1>
    <FilterSelect name="Type" :options="FAILURE_TYPE" :value="filters.type" @change="setFilter('type', $event)" />
    <DataState v-slot="{ data }" :resource="failures" :is-empty="(page) => page.total === 0" empty="Nothing has failed.">
      <div class="box scroll">
        <table>
          <thead><tr><th>Time</th><th>Type</th><th>Bank</th><th>What happened</th><th>Recovery</th><th>Case</th></tr></thead>
          <tbody>
            <tr v-for="failure in data.items" :key="failure.id">
              <td>{{ dateTime(failure.at) }}</td>
              <td><StatusBadge :labels="FAILURE_TYPE" :value="failure.type" /></td>
              <td>{{ failure.bank ? BANK_NAMES[failure.bank] : NONE }}</td>
              <td>{{ failure.summary }}</td>
              <td>{{ failure.recovered ? (failure.recovery ?? 'Recovered') : 'Not recovered' }}</td>
              <td><RouterLink v-if="failure.case_id" :to="casePath(failure.case_id)">Open case</RouterLink></td>
            </tr>
          </tbody>
        </table>
      </div>
      <ListPager v-bind="{ total: data.total, limit: data.limit, offset: data.offset }" @move="setOffset" />
    </DataState>
  </div>
</template>
