<script setup lang="ts">
import AppIcon from './AppIcon.vue'

/** One subject on a board of cards, with the way to all of it. Lists inside reach both edges. */
defineProps<{ title: string; to?: string; action?: string }>()
</script>

<template>
  <section class="card">
    <header>
      <h2>{{ title }}</h2>
      <RouterLink v-if="to" :to="to">{{ action }}<AppIcon name="chevron-right" /></RouterLink>
    </header>
    <slot />
  </section>
</template>

<style scoped>
.card { --gutter: 1.5rem; display: flex; flex-direction: column; overflow: hidden; background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-card); }
header { display: flex; align-items: center; justify-content: space-between; gap: var(--space-16); padding: var(--space-16) var(--gutter); }
h2 { font-size: var(--size-reading); }
a { display: inline-flex; align-items: center; gap: 2px; font-size: var(--size-small); font-weight: 600; text-decoration: none; white-space: nowrap; }
a:hover { text-decoration: underline; }
</style>
