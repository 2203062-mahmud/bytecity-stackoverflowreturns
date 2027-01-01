<script setup lang="ts">
import { computed } from 'vue'
import SunMark from './SunMark.vue'
import type { Resource } from '@/composables/useResource'
import { useSelectedRun } from '@/composables/useRuns'
import { RUN_STATUS, labelOf } from '@/lib/domain'
import { dateTime, timeOnly } from '@/lib/format'
import { clockOf } from '@/lib/runClock'
import type { Page, Run } from '@/lib/types'

/** The city's clock for the chosen run, and the way to choose another one. */
const props = defineProps<{ runs: Resource<Page<Run>> }>()
const { runId, selectRun } = useSelectedRun()

const run = computed(() => props.runs.data?.items.find((one) => runId.value === null || one.run_id === runId.value))
const clock = computed(() => (run.value ? clockOf(run.value, run.value.city_now) : null))
const note = computed(() => {
  if (!run.value || !clock.value) return 'The clock starts with the first run.'
  if (clock.value.state === 'over') return `Run ${run.value.city_run_id} is over`
  if (clock.value.state === 'before') return `Run ${run.value.city_run_id} starts at ${timeOnly(run.value.starts_at)}`
  return `${clock.value.minutesLeft} min left in run ${run.value.city_run_id}`
})
</script>

<template>
  <div class="tile">
    <p class="label">City time</p>
    <p class="time"><time v-if="run" :datetime="run.city_now">{{ timeOnly(run.city_now) }}</time><template v-else>–</template></p>
    <!-- The sun goes from the left end to the right end while the run lasts. -->
    <div class="horizon" aria-hidden="true">
      <span class="passed" :style="{ width: `${(clock?.progress ?? 0) * 100}%` }" />
      <SunMark v-if="clock && clock.state !== 'over'" class="sun" :size="14" :style="{ left: `${clock.progress * 100}%` }" />
    </div>
    <p class="label">{{ note }}</p>
    <select aria-label="Run" :value="runId ?? ''" @change="selectRun(($event.target as HTMLSelectElement).value || null)">
      <option value="">Latest run</option>
      <option v-for="one in runs.data?.items" :key="one.run_id" :value="one.run_id">
        {{ one.city_run_id }}, {{ dateTime(one.starts_at) }} ({{ labelOf(RUN_STATUS, one.status).text }})
      </option>
    </select>
  </div>
</template>

<style scoped>
.tile { display: grid; padding: var(--space-16); }
.label { color: var(--muted); font-size: var(--size-small); }
.time { font-size: var(--size-statement); font-weight: 600; letter-spacing: -0.02em; line-height: 1.2; }
.horizon { position: relative; height: 2px; margin: var(--space-12) 7px; background: var(--outline); }
.passed { display: block; height: 100%; margin-left: -7px; background: var(--scene-sun); }
.sun { position: absolute; top: -6px; translate: -50% 0; transition: left 1s linear; }
select { width: 100%; margin-top: var(--space-12); }
</style>
