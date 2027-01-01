<script setup lang="ts">
import { computed } from 'vue'
import MoneyBar from './MoneyBar.vue'
import { taka } from '@/lib/format'
import { sharesOf, type MoneyPart } from '@/lib/moneyLine'

const props = defineProps<{ parts: MoneyPart[] }>()
const shares = computed(() => sharesOf(props.parts.map((part) => part.amount)))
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
.line { --bar-height-money: 28px; display: grid; gap: var(--space-12); }
dl { display: flex; flex-wrap: wrap; gap: var(--space-8) var(--space-32); }
dt { display: flex; align-items: center; gap: var(--space-8); color: var(--muted); font-size: var(--size-small); }
dt .fate { width: 12px; height: 12px; }
dd { font-size: var(--size-reading); font-weight: 600; white-space: nowrap; }
dd .muted { font-size: var(--size-small); font-weight: 400; }
@media (max-width: 639px) {
  dl { display: grid; gap: var(--space-4); }
  dl > div { display: flex; justify-content: space-between; align-items: baseline; gap: var(--space-12); }
  dd { flex: none; font-size: var(--size-data); }
}
</style>
