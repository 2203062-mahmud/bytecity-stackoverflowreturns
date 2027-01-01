<script setup lang="ts">
import DataState from '@/components/DataState.vue'
import FilterSelect from '@/components/FilterSelect.vue'
import FreezeTable from '@/components/FreezeTable.vue'
import ListPager from '@/components/ListPager.vue'
import { useFreezes } from '@/composables/useCases'
import { useListQuery } from '@/composables/useListQuery'
import { useCityNow } from '@/composables/useRuns'
import type { FreezeFilters } from '@/lib/api'
import { FREEZE_STATUS } from '@/lib/domain'
import { timeOnly } from '@/lib/format'

const { filters, params, setFilter, setOffset } = useListQuery<FreezeFilters>(['status'])
const freezes = useFreezes(params)
const cityNow = useCityNow()
</script>

<template>
  <div class="stack">
    <h1>Freezes</h1>
    <p v-if="cityNow" class="soft">City time {{ timeOnly(cityNow) }}</p>
    <FilterSelect name="Status" :options="FREEZE_STATUS" :value="filters.status" @change="setFilter('status', $event)" />
    <DataState v-slot="{ data }" :resource="freezes" :is-empty="(page) => page.total === 0" empty="No freezes match.">
      <FreezeTable :freezes="data.items" :city-now="cityNow" show-case />
      <ListPager v-bind="{ total: data.total, limit: data.limit, offset: data.offset }" @move="setOffset" />
    </DataState>
  </div>
</template>
