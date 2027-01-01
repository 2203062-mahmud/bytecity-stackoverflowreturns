<script setup lang="ts">
/** A thin bar behind a number, to compare rows at a glance. The number itself is always written next to it. */
defineProps<{ value: number; max: number }>()
</script>

<template>
  <span class="share" aria-hidden="true"><i v-if="value > 0" :style="{ width: `${Math.max(2, (100 * value) / (max || 1))}%` }" /></span>
</template>

<style scoped>
.share { display: block; height: 4px; margin-top: var(--space-4); background: var(--border); }
i { display: block; height: 100%; background: var(--primary); }
</style>
