<script setup lang="ts">
import { computed } from 'vue'
import MoneyBar from './MoneyBar.vue'
import { BANK_NAMES } from '@/lib/domain'
import { taka } from '@/lib/format'
import { partsOfStop, type PlacedNode } from '@/lib/moneyMap'

/** One account on the trail: its piece of the money line, then whose it is and what is left there. */
const props = defineProps<{ node: PlacedNode }>()
const parts = computed(() => partsOfStop(props.node))
const kept = computed(() => parts.value.filter((part) => part.text !== 'sent on'))
</script>

<template>
  <div class="stop">
    <MoneyBar :parts="parts" />
    <p class="who">
      <strong>{{ node.bank ? BANK_NAMES[node.bank] : node.label }}</strong>
      <span v-if="node.bank" class="muted">{{ node.label }}</span>
    </p>
    <ul>
      <li v-for="part in kept" :key="part.fate">
        <span v-if="part.fate !== 'moved'" class="fate" :class="part.fate" aria-hidden="true" />{{ taka(part.amount) }} {{ part.text }}
      </li>
      <li v-if="!kept.length" class="muted">Nothing left here</li>
    </ul>
  </div>
</template>

<style scoped>
.stop { display: grid; gap: 2px; line-height: 1.35; }
.bar { margin-bottom: var(--space-8); }
.who { display: grid; }
li { display: flex; align-items: center; gap: var(--space-8); font-variant-numeric: tabular-nums; white-space: nowrap; }
.fate { width: 10px; height: 10px; }
</style>
