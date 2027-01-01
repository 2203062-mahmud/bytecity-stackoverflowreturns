<script setup lang="ts">
import { computed } from 'vue'
import SelectMenu from './SelectMenu.vue'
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
const options = computed(() => [
  { value: '', text: 'Latest run' },
  ...(props.runs.data?.items ?? []).map((one) => ({
    value: one.run_id, text: `Run ${one.city_run_id}`, hint: `${one.starts_at ? `${dateTime(one.starts_at)}, ` : ''}${labelOf(RUN_STATUS, one.status).text.toLowerCase()}`,
  })),
])
const clock = computed(() => (run.value ? clockOf(run.value, run.value.city_now) : null))
const note = computed(() => {
  if (!run.value || !clock.value) return 'The clock starts with the first run.'
  if (clock.value.state === 'over') return `Run ${run.value.city_run_id} is over`
  if (clock.value.state === 'before') return run.value.starts_at ? `Run ${run.value.city_run_id} starts at ${timeOnly(run.value.starts_at)}` : `Run ${run.value.city_run_id} hasn't started yet`
  return `${clock.value.minutesLeft} min left in run ${run.value.city_run_id}`
})
</script>

<template>
  <div class="tile">
    <p class="label">City time</p>
    <p class="time"><time v-if="run?.city_now" :datetime="run.city_now">{{ timeOnly(run.city_now) }}</time><template v-else>--:--</template></p>
    <!-- The sun goes from the left end to the right end while the run lasts. -->
    <div class="horizon" aria-hidden="true">
      <span class="passed" :style="{ width: `${(clock?.progress ?? 0) * 100}%` }" />
      <SunMark v-if="clock && clock.state !== 'over'" class="sun" :size="14" :style="{ left: `${clock.progress * 100}%` }" />
    </div>
    <p class="label">{{ note }}</p>
    <SelectMenu class="runs" label="Run" :options="options" :model-value="runId ?? ''" @update:model-value="selectRun($event || null)" />
  </div>
</template>

<style scoped>
.tile { display: grid; padding: var(--space-16); }
.label { color: var(--muted); font-size: var(--size-small); }
.time { font-size: var(--size-statement); font-weight: 600; letter-spacing: -0.02em; line-height: 1.2; }
.horizon { position: relative; height: 2px; margin: var(--space-12) 7px; background: var(--outline); }
.passed { display: block; height: 100%; margin-left: -7px; background: var(--scene-sun); }
.sun { position: absolute; top: -6px; translate: -50% 0; transition: left 1s linear; }
.runs { margin-top: var(--space-12); }
</style>
