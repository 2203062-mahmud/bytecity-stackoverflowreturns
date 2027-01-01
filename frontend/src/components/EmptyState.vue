<script setup lang="ts">
/** Why there is nothing here, and what to do next. */
defineProps<{ title: string; text?: string }>()
</script>

<template>
  <div class="empty">
    <h2>{{ title }}</h2>
    <p v-if="text" class="muted">{{ text }}</p>
    <div v-if="$slots.default"><slot /></div>
  </div>
</template>

<style scoped>
.empty { display: grid; justify-items: start; gap: var(--space-8); max-width: 34rem; padding: var(--space-48) var(--gutter); }
h2 { font-size: var(--size-title); }
.empty > div { margin-top: var(--space-8); }
</style>
