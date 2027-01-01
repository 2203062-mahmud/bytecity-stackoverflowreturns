<script setup lang="ts">
const { rows = 6 } = defineProps<{ rows?: number }>()
</script>

<template>
  <!-- The same rhythm as the list that follows, so nothing jumps. -->
  <ul aria-hidden="true">
    <li v-for="row in rows" :key="row"><i style="width: 4rem" /><i :style="{ width: `${24 + ((row * 17) % 30)}%` }" /><i style="width: 6rem; margin-left: auto" /></li>
  </ul>
</template>

<style scoped>
li { display: flex; align-items: center; gap: var(--space-32); height: 3.75rem; padding-inline: var(--gutter); border-bottom: 1px solid var(--border); }
i { height: 0.875rem; background: var(--border); border-radius: 2px; animation: wait 1.2s ease-in-out infinite alternate; }
@keyframes wait { to { opacity: 0.45; } }
</style>
