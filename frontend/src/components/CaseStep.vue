<script setup lang="ts">
import { computed } from 'vue'
import StatusText from './StatusText.vue'
import { STEP_STATUS, humanise } from '@/lib/domain'
import { timeOnly } from '@/lib/format'
import type { TimelineStep } from '@/lib/types'

const props = defineProps<{ step: TimelineStep }>()

/** Shown only when the answer came later than the question. */
const answeredAt = computed(() => {
  const end = timeOnly(props.step.finished_at)
  return props.step.finished_at && end !== timeOnly(props.step.at) ? end : null
})
const show = (value: unknown): string =>
  Array.isArray(value) ? value.join(', ') : typeof value === 'object' ? JSON.stringify(value) : String(value)
</script>

<template>
  <div class="step">
    <p>
      {{ step.title }}
      <StatusText v-if="step.status !== 'DONE'" class="state" :labels="STEP_STATUS" :value="step.status" />
    </p>
    <p v-if="step.result" class="muted">{{ step.result }}<template v-if="answeredAt">, {{ answeredAt }}</template></p>
    <details v-if="step.detail">
      <summary>Details</summary>
      <dl>
        <div v-for="(value, name) in step.detail" :key="name"><dt>{{ humanise(String(name)) }}</dt><dd>{{ show(value) }}</dd></div>
      </dl>
    </details>
  </div>
</template>

<style scoped>
.step { overflow-wrap: anywhere; }
.state { margin-left: var(--space-8); }
summary { font-size: var(--size-small); }
dl { padding-block: var(--space-4); }
dl > div { display: grid; grid-template-columns: 8rem 1fr; gap: var(--space-16); }
dt { color: var(--muted); }
</style>
