<script setup lang="ts">
import { computed } from 'vue'
import MoneyBar from './MoneyBar.vue'
import { taka } from '@/lib/format'
import { partsOfTotals, sharesOf } from '@/lib/moneyLine'
import type { MoneyMap } from '@/lib/types'

const props = defineProps<{ totals: MoneyMap['totals'] }>()
const parts = computed(() => partsOfTotals(props.totals))
const shares = computed(() => sharesOf(parts.value.map((part) => part.amount)))
</script>

<template>
  <div class="line">
    <MoneyBar :parts="parts" />
    <dl>
      <div v-for="(part, index) in parts" :key="part.fate">
        <dt><span class="fate" :class="part.fate" />{{ part.text }}</dt>
        <dd>{{ taka(part.amount) }} <span class="muted">{{ shares[index] }}%</span></dd>
      </div>
    </dl>
  </div>
</template>

<style scoped>
.line { --bar-height: 20px; display: grid; gap: var(--space-12); }
dl { display: flex; flex-wrap: wrap; gap: var(--space-8) var(--space-32); }
dt { display: flex; align-items: center; gap: var(--space-8); color: var(--muted); font-size: var(--size-small); }
dt .fate { width: 12px; height: 12px; }
dd { font-size: var(--size-reading); font-weight: 600; }
dd .muted { font-size: var(--size-small); font-weight: 400; }
@media (max-width: 639px) {
  dl { display: grid; gap: var(--space-4); }
  dl > div { display: flex; justify-content: space-between; align-items: baseline; }
  dd { font-size: var(--size-data); }
}
</style>
