<script setup lang="ts">
import { computed } from 'vue'
import MoneyStop from './MoneyStop.vue'
import { BANK_NAMES } from '@/lib/domain'
import { taka } from '@/lib/format'
import type { MoneyDrawing, PlacedNode } from '@/lib/moneyMap'

/** The money map for narrow screens, from top to bottom. */
const props = defineProps<{ drawing: MoneyDrawing }>()

const stops = computed(() => {
  const nodes = [...props.drawing.nodes].sort((a, b) => a.x - b.x || a.y - b.y)
  return nodes.map((node, index) => ({
    node,
    arrivals: props.drawing.links.filter((link) => link.to === node.id).map(({ from, amount }, _, all) => {
      const payer = nodes.find((one) => one.id === from)!
      // A single payment from the account right above needs no name.
      return { from, amount, payer: all.length === 1 && nodes[index - 1]?.id === from ? null : nameOf(payer) }
    }),
  }))
})
const nameOf = ({ label, bank }: PlacedNode) => (bank ? `${label}, ${BANK_NAMES[bank]}` : label)
</script>

<template>
  <ol class="money-map">
    <li v-for="{ node, arrivals } in stops" :key="node.id">
      <p v-for="arrival in arrivals" :key="arrival.from" class="arrival">
        <strong>{{ taka(arrival.amount) }}</strong> <span v-if="arrival.payer" class="muted">from {{ arrival.payer }}</span>
      </p>
      <MoneyStop :node="node" />
    </li>
  </ol>
</template>

<style scoped>
.money-map { max-width: 30rem; }
.arrival { position: relative; margin-left: var(--space-8); padding: var(--space-4) 0 var(--space-4) var(--space-16); border-left: 2px solid var(--outline); font-variant-numeric: tabular-nums; }
.arrival:first-child { margin-top: var(--space-12); padding-top: var(--space-8); }
.arrival:last-of-type { padding-bottom: var(--space-16); }
.arrival:last-of-type::after { content: ''; position: absolute; bottom: 0; left: -7px; border: 6px solid transparent; border-top: 8px solid var(--outline); border-bottom: 0; }
</style>
