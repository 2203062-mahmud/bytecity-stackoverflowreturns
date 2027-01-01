<script setup lang="ts">
import DataState from '@/components/DataState.vue'
import FilterSelect from '@/components/FilterSelect.vue'
import ListPager from '@/components/ListPager.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { useCases } from '@/composables/useCases'
import { useListQuery } from '@/composables/useListQuery'
import { usePanel } from '@/composables/usePanel'
import type { CaseFilters } from '@/lib/api'
import { ATTENTION, BANK_NAMES, CASE_KIND, CASE_STATE, CASE_STATE_FILTER, OUTCOME, labelOf, type Label } from '@/lib/domain'
import { dateTime, taka } from '@/lib/format'

const { isAdmin, casePath } = usePanel()
const { filters, params, setFilter, setOffset } = useListQuery<CaseFilters>(['state', 'attention', 'outcome', 'bank'])
const cases = useCases(params)

const bankOptions: Record<string, Label> = Object.fromEntries(
  Object.entries(BANK_NAMES).map(([id, text]) => [id, { text, tone: 'muted' }]),
)
</script>

<template>
  <div class="stack">
    <h1>Cases</h1>
    <div class="row">
      <FilterSelect name="Attention" :options="ATTENTION" :value="filters.attention" @change="setFilter('attention', $event)" />
      <FilterSelect name="State" :options="CASE_STATE_FILTER" :value="filters.state" @change="setFilter('state', $event)" />
      <FilterSelect name="Outcome" :options="OUTCOME" :value="filters.outcome" @change="setFilter('outcome', $event)" />
      <FilterSelect v-if="isAdmin" name="Bank" :options="bankOptions" :value="filters.bank" @change="setFilter('bank', $event)" />
    </div>
    <DataState v-slot="{ data }" :resource="cases" :is-empty="(page) => page.total === 0" empty="No cases match.">
      <div class="box scroll">
        <table>
          <thead>
            <tr>
              <th>Case</th><th>Needs attention</th><th>State</th><th>Banks</th>
              <th class="number">Stolen</th><th class="number">Frozen</th><th>Opened</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in data.items" :key="item.case_id">
              <td>
                <RouterLink :to="casePath(item.case_id)">{{ item.city_case_id }}</RouterLink>
                <p class="soft">{{ labelOf(CASE_KIND, item.kind).text }}</p>
              </td>
              <td>
                <span class="row"><StatusBadge v-for="flag in item.attention" :key="flag" :labels="ATTENTION" :value="flag" /></span>
                <p>{{ item.attention_reason }}</p>
              </td>
              <td>
                <StatusBadge v-if="item.outcome" :labels="OUTCOME" :value="item.outcome" />
                <StatusBadge v-else :labels="CASE_STATE" :value="item.state" />
              </td>
              <td>{{ item.banks_involved.map((bank) => BANK_NAMES[bank]).join(', ') }}</td>
              <td class="number">{{ taka(item.amount_stolen) }}</td>
              <td class="number">{{ taka(item.amount_frozen) }}</td>
              <td>{{ dateTime(item.opened_at) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <ListPager v-bind="{ total: data.total, limit: data.limit, offset: data.offset }" @move="setOffset" />
    </DataState>
  </div>
</template>
