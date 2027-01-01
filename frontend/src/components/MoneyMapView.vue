<script setup lang="ts">
import { computed, useTemplateRef } from 'vue'
import DataTable, { type Column } from './DataTable.vue'
import MoneyDrawing from './MoneyDrawing.vue'
import MoneyTrail from './MoneyTrail.vue'
import { useSession } from '@/composables/useSession'
import { useWidth } from '@/composables/useWidth'
import { BANK_NAMES } from '@/lib/domain'
import { taka, timeOnly } from '@/lib/format'
import { drawMoneyMap } from '@/lib/moneyMap'
import { completeMap } from '@/lib/repair'
import type { MoneyMap } from '@/lib/types'

/** From this width on, a long trail scrolls sideways. Below it, the trail runs from top to bottom instead. */
const WIDE = 1100

const COLUMNS: Column[] = [
  { key: 'time', label: 'Time', narrow: 'title' },
  { key: 'from', label: 'From' },
  { key: 'to', label: 'To' },
  { key: 'transfer', label: 'Transfer', narrow: 'corner' },
  { key: 'amount', label: 'Amount', align: 'end' },
  { key: 'stolen', label: 'Stolen part', align: 'end' },
]

const props = defineProps<{ map: MoneyMap }>()
const { user } = useSession()
const whole = computed(() => completeMap(props.map, user.value?.bank ?? null))
const box = useTemplateRef<HTMLElement>('box')
const width = useWidth(box)
const drawing = computed(() => drawMoneyMap(whole.value, width.value ?? 0))
const isDrawn = computed(() => width.value === null || width.value >= WIDE || drawing.value.width <= width.value)

const nodes = computed(() => new Map(whole.value.nodes.map((node) => [node.id, node])))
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
      <DataTable class="transfers" label="Transfers" :columns="COLUMNS" :rows="map.edges" :row-key="(edge) => edge.transfer">
        <template #cell-time="{ row }"><span class="muted">{{ timeOnly(row.at) }}</span></template>
        <template #cell-from="{ row }"><span>{{ describe(row.from) }}</span></template>
        <template #cell-to="{ row }"><span>{{ describe(row.to) }}</span></template>
        <template #cell-transfer="{ row }"><span class="muted">{{ row.transfer }}</span></template>
        <template #cell-amount="{ row }"><span>{{ taka(row.amount) }}</span></template>
        <template #cell-stolen="{ row }"><strong>{{ taka(row.stolen_part) }}</strong></template>
      </DataTable>
    </details>
  </div>
</template>

<style scoped>
.view { display: grid; gap: var(--space-16); }
.transfers { margin-top: var(--space-12); overflow: clip; border: 1px solid var(--border); border-radius: var(--radius-card); }
</style>
