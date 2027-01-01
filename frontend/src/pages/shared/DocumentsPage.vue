<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from '@/components/AppIcon.vue'
import DataState from '@/components/DataState.vue'
import EmptyState from '@/components/EmptyState.vue'
import FilterSelect from '@/components/FilterSelect.vue'
import FilterTabs from '@/components/FilterTabs.vue'
import ListPager from '@/components/ListPager.vue'
import ListSkeleton from '@/components/ListSkeleton.vue'
import PageBand from '@/components/PageBand.vue'
import StatusText from '@/components/StatusText.vue'
import { useDocuments } from '@/composables/useDocuments'
import { useListQuery } from '@/composables/useListQuery'
import { usePanel } from '@/composables/usePanel'
import type { DocumentFilters } from '@/lib/api'
import { DOCUMENT_PROBLEM, ISSUER_NAMES, type Label } from '@/lib/domain'
import { dateOnly } from '@/lib/format'

const { filters, params, setFilter, setOffset } = useListQuery<DocumentFilters>(['issuer', 'in_force', 'q'])
const documents = useDocuments(params)
const { documentPath } = usePanel()
const router = useRouter()

const isFiltered = computed(() => Object.keys(filters.value).length > 0)
const issuerOptions: Record<string, Label> = Object.fromEntries(
  Object.entries(ISSUER_NAMES).map(([id, text]) => [id, { text, tone: 'muted' }]),
)
const inForceOptions: Record<string, Label> = {
  true: { text: 'In force', tone: 'good' },
  false: { text: 'Not in force', tone: 'muted' },
}
</script>

<template>
  <div>
    <PageBand title="Bank documents" note="The rules the AI works by. They can be read here, but not changed.">
      <template #tools>
        <FilterTabs name="Status" :options="inForceOptions" :value="filters.in_force" @change="setFilter('in_force', $event)" />
        <div class="selects">
          <span class="search">
            <AppIcon name="search" />
            <input type="search" aria-label="Search documents" placeholder="Title or number" :value="filters.q" @change="setFilter('q', ($event.target as HTMLInputElement).value.trim())" />
          </span>
          <FilterSelect name="Issuer" :options="issuerOptions" :value="filters.issuer" @change="setFilter('issuer', $event)" />
          <button v-if="isFiltered" type="button" class="quiet" @click="router.replace({ query: {} })">Clear filters</button>
        </div>
      </template>
    </PageBand>
    <DataState :resource="documents" edge :is-empty="(page) => page.total === 0">
      <template #loading><ListSkeleton /></template>
      <template #empty>
        <EmptyState v-if="isFiltered" title="No document matches" text="Check the spelling, or search by number, such as NB-C14.">
          <button type="button" @click="router.replace({ query: {} })">Clear filters</button>
        </EmptyState>
        <EmptyState v-else title="No documents in this run" text="Banks send their circulars and rules when a run starts." />
      </template>
      <template #default="{ data }">
        <table class="sheet" role="table">
          <thead role="rowgroup">
            <tr role="row"><th role="columnheader">Document</th><th role="columnheader">Number</th><th role="columnheader">Issuer</th><th role="columnheader">In force from</th><th role="columnheader">Status</th></tr>
          </thead>
          <tbody role="rowgroup">
            <tr v-for="document in data.items" :key="document.id" role="row">
              <td role="cell" class="title"><RouterLink class="row-link" :to="documentPath(document.id)">{{ document.title }}</RouterLink></td>
              <td role="cell" class="number-of">{{ document.id }}</td>
              <td role="cell" class="issuer">{{ ISSUER_NAMES[document.issuer] ?? document.issuer }}</td>
              <td role="cell" class="from muted"><span class="on-phone">From </span>{{ dateOnly(document.effective) }}</td>
              <td role="cell" class="status">
                <StatusText v-if="document.why_not" :labels="DOCUMENT_PROBLEM" :value="document.why_not" />
                <StatusText v-else :value="inForceOptions[String(document.in_force)]!" />
              </td>
            </tr>
          </tbody>
        </table>
        <ListPager v-bind="{ total: data.total, limit: data.limit, offset: data.offset }" @move="setOffset" />
      </template>
    </DataState>
  </div>
</template>

<style scoped>
.search { position: relative; display: inline-block; }
.search > .icon { position: absolute; top: 50%; left: var(--space-12); color: var(--muted); translate: 0 -50%; }
.search > input { width: 15rem; padding-left: 2.25rem; }
.title { width: 42%; }
.number-of { white-space: nowrap; }
.on-phone { display: none; }
@container page (max-width: 899px) {
  tr { grid-template: 'title title' auto 'number status' auto 'issuer from' auto / 1fr auto; }
  .title { grid-area: title; width: auto; font-size: var(--size-reading); } .number-of { grid-area: number; } .status { grid-area: status; } .issuer { grid-area: issuer; color: var(--muted); } .from { grid-area: from; }
  .on-phone { display: inline; }
}
@container page (max-width: 719px) { .search, .search > input { width: 100%; } }
</style>
