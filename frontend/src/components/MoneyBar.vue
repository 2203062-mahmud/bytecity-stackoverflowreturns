<script setup lang="ts">
import type { MoneyPart } from '@/lib/moneyLine'

/** Only the drawing. Whoever uses it also writes the amounts as text. */
defineProps<{ parts: MoneyPart[] }>()
</script>

<template>
  <div class="bar" aria-hidden="true">
    <span v-for="part in parts" :key="part.fate" class="fate" :class="part.fate" :style="{ flexGrow: part.amount }" />
  </div>
</template>

<style scoped>
.bar { display: flex; gap: 2px; height: var(--bar-height-money, 8px); }
.fate { flex: 0 1 0%; min-width: 6px; transition: flex-grow var(--motion); }
</style>
