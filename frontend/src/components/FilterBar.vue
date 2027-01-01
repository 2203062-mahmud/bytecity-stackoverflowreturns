<script setup lang="ts">
import AppIcon from './AppIcon.vue'

/** The filters of a list, on the top edge of its table. */
defineProps<{ isFiltered: boolean }>()
defineEmits<{ clear: [] }>()
</script>

<template>
  <div class="filters" role="search" aria-label="Filters">
    <span class="title"><AppIcon name="list-filter" :size="18" />Filters</span>
    <slot />
    <button v-if="isFiltered" type="button" class="quiet" @click="$emit('clear')"><AppIcon name="x" />Clear filters</button>
  </div>
</template>

<style scoped>
.filters { position: relative; z-index: 5; display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-8); padding: var(--space-12) 1.5rem; }
.title { display: inline-flex; align-items: center; gap: var(--space-8); margin-right: var(--space-8); font-weight: 600; }
.title > .icon { color: var(--primary); }
.filters > button { margin-left: auto; color: var(--primary); }
@container page (max-width: 719px) {
  .filters { display: grid; grid-template-columns: 1fr 1fr; padding: var(--space-16); }
  .title { grid-column: 1 / -1; grid-row: 1; min-height: 2rem; }
  .filters > button { grid-column: 2; grid-row: 1; justify-self: end; min-height: 2rem; padding-inline: var(--space-4); }
  .filters > :deep(.wide) { grid-column: 1 / -1; }
}
</style>
