<script setup lang="ts">
import { computed, useTemplateRef } from 'vue'
import MoneyDrawing from './MoneyDrawing.vue'
import MoneyTrail from './MoneyTrail.vue'
import { useWidth } from '@/composables/useWidth'
import { BANK_NAMES } from '@/lib/domain'
import { taka, timeOnly } from '@/lib/format'
import { drawMoneyMap } from '@/lib/moneyMap'
import type { MoneyMap } from '@/lib/types'

/** From this width on, a long trail scrolls sideways. Below it, the trail runs from top to bottom instead. */
const WIDE = 1100

const props = defineProps<{ map: MoneyMap }>()
const box = useTemplateRef<HTMLElement>('box')
const width = useWidth(box)
const drawing = computed(() => drawMoneyMap(props.map, width.value ?? 0))
const isDrawn = computed(() => width.value === null || width.value >= WIDE || drawing.value.width <= width.value)

const nodes = computed(() => new Map(props.map.nodes.map((node) => [node.id, node])))
function describe(id: string): string {
  const node = nodes.value.get(id)
  if (!node) return 'Unknown account'
  return node.bank ? `${node.label}, ${BANK_NAMES[node.bank]}` : node.label
}
</script>

<template>
  <div ref="box" class="view">
    <MoneyDrawing v-if="isDrawn" :drawing="drawing" :is-scrolled="width !== null && drawing.width > width" />
    <MoneyTrail v-else :drawing="drawing" />
    <details>
      <summary>{{ map.edges.length === 1 ? 'The transfer' : `All ${map.edges.length} transfers` }}</summary>
      <!-- The roles keep this a table for screen readers when a phone shows each row as a small block. -->
      <table role="table">
        <thead role="rowgroup">
          <tr role="row">
            <th role="columnheader">Time</th><th role="columnheader">From</th><th role="columnheader">To</th>
            <th role="columnheader">Transfer</th>
            <th role="columnheader" class="number">Amount</th><th role="columnheader" class="number">Stolen part</th>
          </tr>
        </thead>
        <tbody role="rowgroup">
          <tr v-for="edge in map.edges" :key="edge.transfer" role="row">
            <td role="cell" class="muted">{{ timeOnly(edge.at) }}</td>
            <td role="cell"><span class="on-phone muted">From </span>{{ describe(edge.from) }}</td>
            <td role="cell"><span class="on-phone muted">To </span>{{ describe(edge.to) }}</td>
            <td role="cell" class="muted">{{ edge.transfer }}</td>
            <td role="cell" class="number">{{ taka(edge.amount) }}</td>
            <td role="cell" class="number"><span class="on-phone muted">Stolen part </span>{{ taka(edge.stolen_part) }}</td>
          </tr>
        </tbody>
      </table>
    </details>
  </div>
</template>

<style scoped>
.view { display: grid; gap: var(--space-16); }
table { margin-top: var(--space-12); }
.on-phone { display: none; }
@media (max-width: 639px) {
  table, tbody { display: block; }
  thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  tr { display: grid; grid-template-columns: 1fr auto; padding-block: var(--space-8); border-bottom: 1px solid var(--border); }
  td { padding: 0; border: 0; }
  td:nth-child(1) { order: -2; }
  td:nth-child(4) { order: -1; }
  td:nth-child(2), td:nth-child(3) { grid-column: 1 / -1; }
  td:nth-child(5) { order: 1; text-align: left; font-weight: 600; }
  td:nth-child(6) { order: 1; }
  .on-phone { display: inline; }
}
</style>
