<script setup lang="ts">
defineProps<{ title: string; note?: string }>()
defineSlots<{
  /** Beside the title, such as the page's main button */
  actions?(): unknown
  /** The one fact this page leads with */
  default?(): unknown
  /** Filters, on the lower edge */
  tools?(): unknown
}>()
</script>

<template>
  <header class="band">
    <div class="top">
      <div>
        <h1>{{ title }}</h1>
        <p v-if="note" class="muted">{{ note }}</p>
      </div>
      <slot name="actions" />
    </div>
    <slot />
    <div v-if="$slots.tools" class="tools"><slot name="tools" /></div>
  </header>
</template>

<style scoped>
.band { display: grid; gap: var(--space-24); padding: var(--space-24) var(--gutter); background: var(--band); border-bottom: 1px solid var(--border); }
.band:has(.tools) { padding-bottom: 0; }
.top { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-12) var(--space-32); }
.top p { max-width: 54rem; text-wrap: pretty; margin-top: var(--space-4); }
.tools { display: flex; flex-wrap: wrap; align-items: end; justify-content: space-between; gap: 0 var(--space-24); }
.tools > :deep(.selects) { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-8); padding-bottom: var(--space-12); }
@container page (max-width: 719px) { .tools > :deep(.tabs) { width: 100cqi; } .tools > :deep(.selects) { padding-top: var(--space-12); } }
</style>
