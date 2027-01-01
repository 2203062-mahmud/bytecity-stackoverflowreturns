<script setup lang="ts">
import { computed } from 'vue'
import { count } from '@/lib/format'

const props = defineProps<{ open: number; closed: number }>()

const RADIUS = 52
const LENGTH = 2 * Math.PI * RADIUS
const GAP = 4
const total = computed(() => props.open + props.closed)
const openLength = computed(() => (total.value ? (LENGTH * props.open) / total.value : 0))
/** A gap between the two parts, unless there is only one of them. */
const gap = computed(() => (props.open && props.closed ? GAP : 0))
</script>

<template>
  <div class="ring">
    <svg viewBox="0 0 120 120" role="img" :aria-label="`${count(open)} open and ${count(closed)} closed`">
      <circle class="track" cx="60" cy="60" :r="RADIUS" />
      <circle v-if="closed" class="closed" cx="60" cy="60" :r="RADIUS" :stroke-dasharray="`${LENGTH - openLength - gap} ${LENGTH}`" :stroke-dashoffset="-(openLength + gap / 2)" />
      <circle v-if="open" class="open" cx="60" cy="60" :r="RADIUS" :stroke-dasharray="`${openLength - gap} ${LENGTH}`" :stroke-dashoffset="-gap / 2" />
    </svg>
    <p aria-hidden="true"><strong>{{ count(total) }}</strong>{{ total === 1 ? 'case' : 'cases' }}</p>
  </div>
</template>

<style scoped>
.ring { position: relative; flex: none; width: 9rem; height: 9rem; }
svg { width: 100%; height: 100%; rotate: -90deg; }
circle { fill: none; stroke-width: 14; transition: stroke-dasharray 300ms ease-out; }
.track { stroke: var(--border); }
.open { stroke: var(--primary); }
.closed { stroke: var(--outline); }
p { position: absolute; inset: 0; display: grid; place-content: center; text-align: center; color: var(--muted); font-size: var(--size-small); line-height: 1.2; }
strong { color: var(--text); font-size: var(--size-statement); letter-spacing: -0.02em; line-height: 1.1; }
</style>
