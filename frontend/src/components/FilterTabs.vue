<script setup lang="ts">
import type { Label } from '@/lib/domain'

/** For a filter with a few choices: all of them stay in sight. */
defineProps<{ name: string; options: Record<string, Label>; value: string | undefined }>()
const emit = defineEmits<{ change: [value: string] }>()
</script>

<template>
  <div class="tabs" role="group" :aria-label="name">
    <button type="button" :aria-pressed="!value" @click="emit('change', '')">All</button>
    <button v-for="(label, option) in options" :key="option" type="button" :aria-pressed="value === option" @click="emit('change', String(option))">
      {{ label.text }}
    </button>
  </div>
</template>

<style scoped>
.tabs { display: flex; gap: var(--space-24); overflow-x: auto; scrollbar-width: none; }
button { flex: none; min-height: 2.75rem; padding: 0; background: none !important; border: 0; border-bottom: 2px solid transparent; border-radius: 0; color: var(--muted); font-weight: 400; }
button:hover { color: var(--text); }
button[aria-pressed='true'] { border-bottom-color: var(--primary); color: var(--text); font-weight: 600; }
button:focus-visible { outline-offset: -2px; }
@container page (max-width: 719px) { .tabs { margin-inline: calc(-1 * var(--gutter)); padding-inline: var(--gutter); } }
</style>
