<script setup lang="ts">
import { computed } from 'vue'
import MoneyDrawing from './MoneyDrawing.vue'
import { BANK_NAMES } from '@/lib/domain'
import { taka, timeOnly } from '@/lib/format'
import type { MoneyMap, MoneyNode } from '@/lib/types'

const props = defineProps<{ map: MoneyMap }>()

const nodes = computed(() => new Map(props.map.nodes.map((node) => [node.id, node])))
const describe = (node: MoneyNode | undefined) =>
  !node ? 'Unknown' : node.bank ? `${node.label}, ${BANK_NAMES[node.bank]}` : node.label
</script>

<template>
  <dl class="figures">
    <div><dt>Stolen</dt><dd>{{ taka(map.totals.stolen) }}</dd></div>
    <div><dt>Frozen</dt><dd>{{ taka(map.totals.frozen) }}</dd></div>
    <div><dt>Cashed out</dt><dd>{{ taka(map.totals.cashed_out) }}</dd></div>
    <div><dt>At honest shops</dt><dd>{{ taka(map.totals.at_merchants) }}</dd></div>
    <div><dt>Not frozen</dt><dd>{{ taka(map.totals.not_frozen) }}</dd></div>
  </dl>
  <MoneyDrawing :map="map" />
  <div class="scroll">
    <table>
      <thead>
        <tr><th>Time</th><th>From</th><th>To</th><th class="number">Transfer</th><th class="number">Stolen part</th></tr>
      </thead>
      <tbody>
        <tr v-for="edge in map.edges" :key="edge.transfer">
          <td>{{ timeOnly(edge.at) }}</td>
          <td>{{ describe(nodes.get(edge.from)) }}</td>
          <td>{{ describe(nodes.get(edge.to)) }}</td>
          <td class="number">{{ taka(edge.amount) }}</td>
          <td class="number">{{ taka(edge.stolen_part) }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
