<script setup lang="ts">
import StatusBadge from './StatusBadge.vue'
import { STEP_STATUS, STEP_TYPE, humanise } from '@/lib/domain'
import { timeOnly } from '@/lib/format'
import type { TimelineStep } from '@/lib/types'

defineProps<{ steps: TimelineStep[] }>()

const show = (value: unknown): string =>
  Array.isArray(value) ? value.join(', ') : typeof value === 'object' ? JSON.stringify(value) : String(value)
</script>

<template>
  <ol class="steps">
    <li v-for="step in steps" :key="step.seq">
      <time class="soft" :datetime="step.at">{{ timeOnly(step.at) }}</time>
      <div class="stack" style="gap: 0.35rem">
        <div class="row">
          <StatusBadge :labels="STEP_TYPE" :value="step.type" />
          <strong>{{ step.title }}</strong>
          <StatusBadge v-if="step.status !== 'DONE'" :labels="STEP_STATUS" :value="step.status" />
        </div>
        <p v-if="step.result">
          {{ step.result }}
          <span v-if="step.finished_at" class="soft">at {{ timeOnly(step.finished_at) }}</span>
        </p>
        <details v-if="step.detail">
          <summary class="soft">Details</summary>
          <p v-for="(value, name) in step.detail" :key="name" class="text">{{ humanise(String(name)) }}: {{ show(value) }}</p>
        </details>
      </div>
    </li>
  </ol>
</template>
