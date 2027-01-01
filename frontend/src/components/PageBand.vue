<script setup lang="ts">
/** `lap` leaves room for a card that starts on the band. */
defineProps<{ title: string; note?: string; lap?: boolean }>()
defineSlots<{
  /** Beside the title, such as the page's main button */
  actions?(): unknown
  /** The one fact this page leads with */
  default?(): unknown
}>()
</script>

<template>
  <header class="band" :class="{ lap }">
    <div class="top">
      <div>
        <h1>{{ title }}</h1>
        <p v-if="note" class="muted">{{ note }}</p>
      </div>
      <slot name="actions" />
    </div>
    <slot />
  </header>
</template>

<style scoped>
.band { display: grid; gap: var(--space-24); padding: var(--space-24) var(--gutter); background: var(--band); border-bottom: 1px solid var(--border); }
.band.lap { padding-bottom: 4rem; border-bottom: 0; }
.top { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-12) var(--space-32); }
.top p { max-width: 54rem; margin-top: var(--space-4); text-wrap: pretty; }
</style>
