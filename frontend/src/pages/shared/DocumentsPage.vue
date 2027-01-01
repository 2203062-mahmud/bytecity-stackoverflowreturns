<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import type { Column } from '@/components/DataTable.vue'
import EmptyState from '@/components/EmptyState.vue'
import FilterBar from '@/components/FilterBar.vue'
import FilterSelect from '@/components/FilterSelect.vue'
import PageBand from '@/components/PageBand.vue'
import SearchField from '@/components/SearchField.vue'
import StatusText from '@/components/StatusText.vue'
import TableCard from '@/components/TableCard.vue'
import { useDocuments } from '@/composables/useDocuments'
import { useListQuery } from '@/composables/useListQuery'
import { usePanel } from '@/composables/usePanel'
import type { DocumentFilters } from '@/lib/api'
import { DOCUMENT_PROBLEM, ISSUER_NAMES, type Label } from '@/lib/domain'
import { dateOnly } from '@/lib/format'
import type { BankDocument } from '@/lib/types'

const { filters, params, setFilter, setOffset } = useListQuery<DocumentFilters>(['issuer', 'in_force', 'q'])
const documents = useDocuments(params)
const { documentPath } = usePanel()
const router = useRouter()

const isFiltered = computed(() => Object.keys(filters.value).length > 0)
const issuerOptions: Record<string, Label> = Object.fromEntries(
  Object.entries(ISSUER_NAMES).map(([id, text]) => [id, { text, tone: 'muted' }]),
)
const IN_FORCE: Record<string, Label> = {
  true: { text: 'In force', tone: 'good' },
  false: { text: 'Not in force', tone: 'muted' },
}
const COLUMNS: Column[] = [
  { key: 'title', label: 'Document', width: '40%', narrow: 'title' },
  { key: 'issuer', label: 'Issuer' },
  { key: 'from', label: 'In force from', align: 'end' },
  { key: 'status', label: 'Status' },
]
const linkOf = (document: BankDocument) => ({ to: documentPath(document.id), text: `Open ${document.title}` })
</script>

<template>
  <div class="on-board">
    <PageBand title="Bank documents" note="The rules the AI works by. They can be read here, but not changed." lap />
    <TableCard label="Bank documents" :resource="documents" :columns="COLUMNS" :row-key="(document) => document.id" :row-link="linkOf" :noun="['document', 'documents']" @move="setOffset">
      <template #filters>
        <FilterBar :is-filtered="isFiltered" @clear="router.replace({ query: {} })">
          <SearchField class="wide" label="Search documents" placeholder="Title or number" :value="filters.q" @change="setFilter('q', $event)" />
          <FilterSelect name="Status" :options="IN_FORCE" :value="filters.in_force" @change="setFilter('in_force', $event)" />
          <FilterSelect name="Issuer" :options="issuerOptions" :value="filters.issuer" @change="setFilter('issuer', $event)" />
        </FilterBar>
      </template>
      <template #empty>
        <EmptyState v-if="isFiltered" title="No document matches" text="Check the spelling, or search by number, such as NB-C14." />
        <EmptyState v-else title="No documents in this run" text="Banks send their circulars and rules when a run starts." />
      </template>

      <template #cell-title="{ row }"><strong>{{ row.title }}</strong><p class="muted">{{ row.id }}</p></template>
      <template #cell-issuer="{ row }"><span>{{ ISSUER_NAMES[row.issuer] ?? row.issuer }}</span></template>
      <template #cell-from="{ row }"><span class="muted">{{ dateOnly(row.effective) }}</span></template>
      <template #cell-status="{ row }"><StatusText v-if="row.why_not" chip :labels="DOCUMENT_PROBLEM" :value="row.why_not" /><StatusText v-else chip :value="IN_FORCE[String(row.in_force)]!" /></template>
    </TableCard>
  </div>
</template>
