<script setup lang="ts">
import { computed } from 'vue'
import StatusText from './StatusText.vue'
import { OUTCOME, STEP_STATUS, humanise } from '@/lib/domain'
import { timeOnly } from '@/lib/format'
import { plainWords } from '@/lib/plainWords'
import type { TimelineStep } from '@/lib/types'

const props = defineProps<{ step: TimelineStep; title?: string }>()
const title = computed(() => {
  const { title: own, type } = props.step
  if (props.title) return props.title
  if (type === 'CLOSE' && Object.hasOwn(OUTCOME, own)) return `Closed the case: ${OUTCOME[own as keyof typeof OUTCOME].text.toLowerCase()}`
  return plainWords(own)
})
/** What the title already says isn't said again. */
const result = computed(() => (props.title || !props.step.result || props.step.result === props.step.title ? null : plainWords(props.step.result)))
const details = computed(() => Object.entries(props.step.detail ?? {}).filter(([, value]) => value !== null && value !== undefined && value !== ''))

/** Shown only when the answer came later than the question. */
const answeredAt = computed(() => {
  const end = timeOnly(props.step.finished_at)
  return props.step.finished_at && end !== timeOnly(props.step.at) ? end : null
})
const show = (value: unknown): string =>
  Array.isArray(value) ? value.join(', ') : typeof value === 'object' ? JSON.stringify(value) : plainWords(String(value))
</script>

<template>
  <div class="step">
    <p>
      {{ title }}
      <StatusText v-if="step.status !== 'DONE'" class="state" :labels="STEP_STATUS" :value="step.status" />
    </p>
    <p v-if="result" class="muted">{{ result }}<template v-if="answeredAt">, {{ answeredAt }}</template></p>
    <details v-if="details.length">
      <summary>Details</summary>
      <dl>
        <div v-for="[name, value] in details" :key="name"><dt>{{ humanise(name) }}</dt><dd>{{ show(value) }}</dd></div>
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
