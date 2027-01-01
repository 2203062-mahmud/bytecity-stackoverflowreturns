<script setup lang="ts">
import DataState from '@/components/DataState.vue'
import FilterSelect from '@/components/FilterSelect.vue'
import ListPager from '@/components/ListPager.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { useDocuments } from '@/composables/useDocuments'
import { useListQuery } from '@/composables/useListQuery'
import { usePanel } from '@/composables/usePanel'
import type { DocumentFilters } from '@/lib/api'
import { BANK_NAMES, DOCUMENT_PROBLEM, type Label } from '@/lib/domain'
import { dateOnly } from '@/lib/format'

const { filters, params, setFilter, setOffset } = useListQuery<DocumentFilters>(['issuer', 'in_force', 'q'])
const documents = useDocuments(params)
const { documentPath } = usePanel()

const issuerNames: Record<string, string> = { ...BANK_NAMES, CITY: 'City Banking Office' }
const issuerOptions: Record<string, Label> = Object.fromEntries(
  Object.entries(issuerNames).map(([id, text]) => [id, { text, tone: 'muted' }]),
)
const inForceOptions: Record<string, Label> = {
  true: { text: 'In force', tone: 'good' },
  false: { text: 'Not in force', tone: 'muted' },
}
</script>

<template>
  <div class="stack">
    <h1>Bank documents</h1>
    <p class="soft">The rules the AI works by. They can be read here, but not changed.</p>
    <div class="row">
      <label class="row">
        <span class="soft">Search</span>
        <input type="search" :value="filters.q" @change="setFilter('q', ($event.target as HTMLInputElement).value.trim())" />
      </label>
      <FilterSelect name="Issuer" :options="issuerOptions" :value="filters.issuer" @change="setFilter('issuer', $event)" />
      <FilterSelect name="Status" :options="inForceOptions" :value="filters.in_force" @change="setFilter('in_force', $event)" />
    </div>
    <DataState v-slot="{ data }" :resource="documents" :is-empty="(page) => page.total === 0" empty="No documents match.">
      <div class="box scroll">
        <table>
          <thead><tr><th>Document</th><th>Title</th><th>Issuer</th><th>In force from</th><th>Status</th></tr></thead>
          <tbody>
            <tr v-for="document in data.items" :key="document.id">
              <td><RouterLink :to="documentPath(document.id)">{{ document.id }}</RouterLink></td>
              <td>{{ document.title }}</td>
              <td>{{ issuerNames[document.issuer] ?? document.issuer }}</td>
              <td>{{ dateOnly(document.effective) }}</td>
              <td>
                <StatusBadge v-if="document.why_not" :labels="DOCUMENT_PROBLEM" :value="document.why_not" />
                <template v-else>{{ document.in_force ? 'In force' : 'Not in force' }}</template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <ListPager v-bind="{ total: data.total, limit: data.limit, offset: data.offset }" @move="setOffset" />
    </DataState>
  </div>
</template>
