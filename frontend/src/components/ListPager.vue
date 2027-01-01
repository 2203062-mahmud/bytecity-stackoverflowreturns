<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from './AppIcon.vue'
import { count } from '@/lib/format'

const props = defineProps<{ total: number; limit: number; offset: number }>()
const emit = defineEmits<{ move: [offset: number] }>()

const last = computed(() => Math.min(props.offset + props.limit, props.total))
</script>

<template>
  <nav v-if="total > limit || offset > 0" aria-label="Pages">
    <span class="muted">{{ count(offset + 1) }} to {{ count(last) }} of {{ count(total) }}</span>
    <button type="button" :disabled="offset === 0" @click="emit('move', Math.max(0, offset - limit))"><AppIcon name="chevron-left" />Previous</button>
    <button type="button" :disabled="last >= total" @click="emit('move', offset + limit)">Next<AppIcon name="chevron-right" /></button>
  </nav>
</template>

<style scoped>
nav { display: flex; align-items: center; gap: var(--space-8); padding: var(--space-16) var(--gutter); }
span { margin-right: auto; }
</style>
