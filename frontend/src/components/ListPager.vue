<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from './AppIcon.vue'
import { count } from '@/lib/format'

const props = withDefaults(defineProps<{ total: number; limit: number; offset: number; noun?: [string, string] }>(), { noun: () => ['item', 'items'] })
const emit = defineEmits<{ move: [offset: number] }>()

const last = computed(() => Math.min(props.offset + props.limit, props.total))
const hasPages = computed(() => props.total > props.limit || props.offset > 0)
const words = computed(() => props.noun[props.total === 1 ? 0 : 1])
</script>

<template>
  <nav aria-label="Pages">
    <p class="muted"><template v-if="hasPages"><strong>{{ count(offset + 1) }} to {{ count(last) }}</strong> of </template><strong>{{ count(total) }}</strong> {{ words }}</p>
    <template v-if="hasPages">
      <span class="muted page">Page {{ count(Math.floor(offset / limit) + 1) }} of {{ count(Math.ceil(total / limit)) }}</span>
      <button type="button" :disabled="offset === 0" @click="emit('move', Math.max(0, offset - limit))"><AppIcon name="chevron-left" />Previous</button>
      <button type="button" :disabled="last >= total" @click="emit('move', offset + limit)">Next<AppIcon name="chevron-right" /></button>
    </template>
  </nav>
</template>

<style scoped>
nav { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-8); min-height: 3.75rem; padding: var(--space-8) var(--gutter); border-top: 1px solid var(--border); font-size: var(--size-small); font-variant-numeric: tabular-nums; }
p { margin-right: auto; }
strong { color: var(--text); }
.page { margin-right: var(--space-8); }
button { border-radius: 8px; }
@container page (max-width: 719px) { .page { display: none; } p { width: 100%; } button { flex: 1; } }
</style>
