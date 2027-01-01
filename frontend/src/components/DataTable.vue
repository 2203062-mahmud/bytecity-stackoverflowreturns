<script lang="ts">
export interface Column {
  key: string
  label: string
  align?: 'end'
  /** A share of the table, such as '30%'. Leave it out to fit the content. */
  width?: string
  /**
   * Where it goes when there is no room for columns and each row becomes a block: the title on the left,
   * the corner on the right, a full line, or a line with its label. A line with a label is the default.
   */
  narrow?: 'title' | 'corner' | 'line'
}
</script>

<script setup lang="ts" generic="Row">
import { computed, useTemplateRef } from 'vue'
import AppIcon from './AppIcon.vue'
import { useWidth } from '@/composables/useWidth'

/** The least room a column needs, in pixels. With less, each row becomes a block. */
const COLUMN = 160

/** Every table in the app. What a column shows goes in the slot `cell-<key>`. */
const props = defineProps<{
  label: string
  columns: Column[]
  rows: Row[]
  rowKey: (row: Row) => string
  /** Where a click anywhere in the row leads, and how to say that in words */
  rowLink?: (row: Row) => { to: string; text: string } | null
  loading?: boolean
}>()
defineSlots<{ [cell: `cell-${string}`]: (props: { row: Row }) => unknown }>()

const space = useTemplateRef<HTMLElement>('space')
const width = useWidth(space)
const isBlocks = computed(() => width.value !== null && width.value < props.columns.length * COLUMN)
</script>

<template>
  <div ref="space">
    <!-- The roles keep this a table for screen readers when the rows become blocks. -->
    <table role="table" :class="{ blocks: isBlocks }" :aria-label="label" :aria-busy="loading">
      <thead role="rowgroup">
        <tr role="row">
          <th v-for="column in columns" :key="column.key" role="columnheader" :class="column.align" :style="{ width: column.width }">{{ column.label }}</th>
          <th v-if="rowLink" role="columnheader" class="go"><span class="unseen">Open</span></th>
        </tr>
      </thead>
      <tbody v-if="loading" role="rowgroup" class="blank">
        <tr v-for="row in 6" :key="row" role="row">
          <td v-for="(column, index) in columns" :key="column.key" role="cell"><i :style="{ width: `${45 + ((row * 13 + index * 29) % 45)}%` }" /></td>
          <td v-if="rowLink" role="cell" class="go" />
        </tr>
      </tbody>
      <tbody v-else role="rowgroup">
        <tr v-for="row in rows" :key="rowKey(row)" role="row" :class="{ opens: rowLink?.(row) }">
          <td v-for="column in columns" :key="column.key" role="cell" :class="[column.align, column.narrow ?? 'pair']">
            <span v-if="!column.narrow" class="narrow-label">{{ column.label }}</span>
            <div class="cell"><slot :name="`cell-${column.key}`" :row="row" /></div>
          </td>
          <td v-if="rowLink" role="cell" class="go">
            <RouterLink v-if="rowLink(row)" class="row-link" :to="rowLink(row)!.to" :aria-label="rowLink(row)!.text"><AppIcon name="chevron-right" :size="20" /></RouterLink>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
table { width: 100%; border-collapse: separate; border-spacing: 0; }
th { position: sticky; z-index: 2; top: 0; height: 2.75rem; padding: 0 var(--space-16); background: var(--table-head); border-block: 1px solid var(--border); color: var(--text); font-size: var(--size-small); font-weight: 600; text-align: left; white-space: nowrap; }
td { padding: var(--space-16); border-bottom: 1px solid var(--border); vertical-align: middle; }
:is(th, td):first-child { padding-left: 1.5rem; }
:is(th, td):last-child { padding-right: 1.5rem; }
.end { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.cell:empty::before { content: '–'; color: var(--muted); }
.narrow-label { display: none; }

tbody tr { position: relative; transition: background-color var(--motion); }
tbody tr:last-child > td { border-bottom: 0; }
tbody tr.opens:hover { background: var(--selected); }
/* A mark on the row under the pointer. Not a ::before of the row, because that would count as a cell. */
tbody tr.opens > td:first-child { box-shadow: inset 0 0 var(--primary); transition: box-shadow var(--motion); }
tbody tr.opens:hover > td:first-child { box-shadow: inset 3px 0 var(--primary); }
.go { width: 1%; padding-left: 0; }
.row-link { display: grid; color: var(--muted); transition: translate var(--motion), color var(--motion); }
tr:hover .row-link > .icon { color: var(--primary); translate: 3px 0; }
.row-link > .icon { transition: translate var(--motion); }

/* How the slots look: one strong line, and a quieter one below it */
.cell :deep(strong) { font-variant-numeric: tabular-nums; }
.cell :deep(p.muted) { font-size: var(--size-small); }

.blank i { display: block; height: 0.875rem; background: var(--border); border-radius: 3px; animation: wait 1.2s ease-in-out infinite alternate; }
@keyframes wait { to { opacity: 0.45; } }

/* Blocks, when there is no room for columns */
.blocks, .blocks tbody { display: block; }
.blocks thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.blocks tbody { border-top: 1px solid var(--border); }
.blocks tbody tr { display: grid; grid-template-columns: 1fr auto; align-items: center; gap: var(--space-8) var(--space-16); padding: var(--space-16) 1.25rem; border-bottom: 1px solid var(--border); }
.blocks tbody tr:last-child { border-bottom: 0; }
.blocks tbody tr > td { grid-column: 1 / -1; padding: 0; border: 0; box-shadow: none; text-align: left; }
.blocks tbody tr > td.title { order: -2; grid-column: 1; }
.blocks tbody tr > td.corner { order: -1; grid-column: 2; text-align: right; }
.blocks tbody tr > td.pair { display: flex; align-items: baseline; justify-content: space-between; gap: var(--space-16); }
.blocks td.pair > .cell { text-align: right; white-space: normal; }
.blocks tbody tr > td:has(> .cell:empty) { display: none; }
.blocks .narrow-label { display: inline; flex: none; color: var(--muted); font-size: var(--size-small); }
.blocks .go .icon { display: none; }
.blocks tbody tr > td.go { height: 0; margin-top: calc(-1 * var(--space-8)); }
</style>
