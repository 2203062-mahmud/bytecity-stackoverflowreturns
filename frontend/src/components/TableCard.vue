<script setup lang="ts" generic="Row">
import { computed } from 'vue'
import DataState from './DataState.vue'
import DataTable, { type Column } from './DataTable.vue'
import EmptyState from './EmptyState.vue'
import ListPager from './ListPager.vue'
import type { Resource } from '@/composables/useResource'
import type { Page } from '@/lib/types'

/** A list page's card: the filters, the table, and the pages below it. All list pages use it, so they look and work the same. */
const props = defineProps<{
  label: string
  resource: Resource<Page<Row>>
  columns: Column[]
  rowKey: (row: Row) => string
  rowLink?: (row: Row) => { to: string; text: string } | null
  /** Changes the order within the page */
  arrange?: (rows: Row[]) => Row[]
  /** What the rows are, for one and for many */
  noun: [one: string, many: string]
}>()
const emit = defineEmits<{ move: [offset: number] }>()
defineSlots<{ [cell: `cell-${string}`]: (props: { row: Row }) => unknown; filters?: () => unknown; empty?: () => unknown }>()

const rows = computed(() => {
  const items = props.resource.data?.items ?? []
  return props.arrange ? props.arrange(items) : items
})
</script>

<template>
  <div class="board">
    <div v-if="$slots.filters" class="card filters-card"><slot name="filters" /></div>
    <div class="card table-card">
      <DataState :resource="resource" edge :is-empty="(page) => (page.total ?? page.items.length) === 0">
        <template #missing><slot name="empty" /></template>
        <template #loading><DataTable :label="label" :columns="columns" :rows="[]" :row-key="rowKey" :row-link="rowLink" loading /></template>
        <template #empty><slot name="empty" /></template>
        <template #missing><EmptyState title="No run yet" text="This list fills as soon as the city starts a run." /></template>
        <template #default="{ data }">
          <DataTable :label="label" :columns="columns" :rows="rows" :row-key="rowKey" :row-link="rowLink">
            <template v-for="column in columns" #[`cell-${column.key}`]="{ row }" :key="column.key"><slot :name="`cell-${column.key}`" :row="row" /></template>
          </DataTable>
          <ListPager v-bind="{ total: data.total, limit: data.limit, offset: data.offset, noun }" @move="emit('move', $event)" />
        </template>
      </DataState>
    </div>
  </div>
</template>

<style scoped>
/* The card starts on the band above it, which ties the two together. */
.board { position: relative; margin-top: -2.5rem; padding: 0 1.25rem 1.25rem; }
/* Not clipped, because the filters open over its edge. */
.card { --gutter: 1.5rem; background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-card); box-shadow: 0 2px 10px color-mix(in srgb, var(--shadow) 45%, transparent); }
/* Above the table, so that the open lists cover it. */
.filters-card { position: relative; z-index: 6; margin-bottom: var(--space-16); }
.table-card :deep(th) { border-top: 0; }
.table-card :deep(th:first-child) { border-top-left-radius: 11px; }
.table-card :deep(th:last-child) { border-top-right-radius: 11px; }
.table-card :deep(.blocks tbody) { border-top: 0; }
@container page (max-width: 719px) { .board { padding: 0 var(--space-12) var(--space-12); } }
</style>
